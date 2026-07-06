import os
import sys
import uuid
import logging
from pathlib import Path
from typing import Optional

# Allow running as `python3 main.py` from the backend/ directory
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import edge_tts
from fastapi import FastAPI, UploadFile, File, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from backend.config import PROJECTS_DIR, PORT, DEFAULT_LANGUAGE, DEFAULT_VOICE, GOOGLE_API_KEY
from backend.core.state_store import StateStore
from backend.core.model_router import ModelRouter
from backend.core.job_queue import JobQueue

from backend.services.research_service import ResearchService
from backend.services.script_service import ScriptService
from backend.services.image_service import ImageService
from backend.services.motion_service import MotionService
from backend.services.tts_service import TTSService
from backend.services.assembly_service import AssemblyService
from backend.services.pipeline_runner import PipelineRunner

# Logging config
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)
logger = logging.getLogger("API")

app = FastAPI(title="AI Video Generation Pipeline API")

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"], # In production, restrict this to the frontend origin
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Initialize core database & router
state_store = StateStore()
model_router = ModelRouter(state_store)

# Initialize individual stage services
research_service = ResearchService(model_router, state_store)
script_service = ScriptService(model_router, state_store)
image_service = ImageService(model_router, state_store)
motion_service = MotionService(state_store)
tts_service = TTSService(model_router, state_store)
assembly_service = AssemblyService(state_store)

# Initialize runner and background worker queue
pipeline_runner = PipelineRunner(
    model_router,
    state_store,
    research_service,
    script_service,
    image_service,
    motion_service,
    tts_service,
    assembly_service
)
job_queue = JobQueue(state_store, pipeline_runner)

# Start background queue worker
@app.on_event("startup")
async def startup_event():
    job_queue.start()

@app.on_event("shutdown")
async def shutdown_event():
    await job_queue.stop()

# Static asset serving with Range request support for videos
app.mount("/static", StaticFiles(directory=str(PROJECTS_DIR)), name="static")

# Helper to convert absolute file paths to client-accessible static URLs
def serialize_project_paths(state: dict) -> dict:
    serialized = state.copy()
    
    def to_url(local_path):
        if not local_path:
            return ""
        try:
            rel = Path(local_path).relative_to(PROJECTS_DIR)
            return f"/static/{rel.as_posix()}"
        except ValueError:
            return ""

    if "scenes" in serialized:
        new_scenes = []
        for scene in serialized["scenes"]:
            ns = scene.copy()
            ns["image_url"] = to_url(scene.get("image_path"))
            ns["audio_url"] = to_url(scene.get("audio_path"))
            ns["video_url"] = to_url(scene.get("video_path"))
            new_scenes.append(ns)
        serialized["scenes"] = new_scenes

    serialized["final_video_url"] = to_url(serialized.get("final_video_path"))
    serialized["final_subtitles_url"] = to_url(serialized.get("final_subtitles_path"))
    serialized["thumbnail_url"] = to_url(serialized.get("thumbnail_path"))
    serialized["music_url"] = to_url(serialized.get("music_path"))
    return serialized

# Request Schemas
class ProjectCreate(BaseModel):
    name: str
    topic: str
    language: str = DEFAULT_LANGUAGE
    voice: str = DEFAULT_VOICE
    use_gemini_tts: bool = False
    scene_count: int = 5

class ProjectUpdate(BaseModel):
    name: Optional[str] = None
    topic: Optional[str] = None
    language: Optional[str] = None
    voice: Optional[str] = None
    use_gemini_tts: Optional[bool] = None

# Projects CRUD endpoints
@app.post("/api/projects")
async def create_project(req: ProjectCreate):
    project_id = str(uuid.uuid4())
    initial_state = {
        "id": project_id,
        "name": req.name,
        "topic": req.topic,
        "language": req.language,
        "voice": req.voice,
        "use_gemini_tts": req.use_gemini_tts,
        "scene_count": req.scene_count,
        "status": "draft",
        "current_stage": "none",
        "stage_status": {
            "research": "idle",
            "script": "idle",
            "images": "idle",
            "motion": "idle",
            "audio": "idle",
            "assembly": "idle"
        },
        "research_data": None,
        "script_data": None,
        "scenes": [],
        "music_path": None,
        "final_video_path": None,
        "final_subtitles_path": None,
        "thumbnail_path": None,
        "error_reason": None,
        "resume_time": None
    }
    state = state_store.create_project(project_id, req.name, req.topic, initial_state)
    return serialize_project_paths(state)

@app.get("/api/projects")
async def list_projects():
    projects = state_store.list_projects()
    return [serialize_project_paths(p) for p in projects]

@app.get("/api/projects/{project_id}")
async def get_project(project_id: str):
    state = state_store.get_project(project_id)
    if not state:
        raise HTTPException(status_code=404, detail="Project not found.")
    return serialize_project_paths(state)

@app.put("/api/projects/{project_id}")
async def update_project(project_id: str, req: ProjectUpdate):
    state = state_store.get_project(project_id)
    if not state:
        raise HTTPException(status_code=404, detail="Project not found.")
    
    if req.name is not None: state["name"] = req.name
    if req.topic is not None: state["topic"] = req.topic
    if req.language is not None: state["language"] = req.language
    if req.voice is not None: state["voice"] = req.voice
    if req.use_gemini_tts is not None: state["use_gemini_tts"] = req.use_gemini_tts

    updated = state_store.update_project(project_id, state)
    return serialize_project_paths(updated)

@app.delete("/api/projects/{project_id}")
async def delete_project(project_id: str):
    success = state_store.delete_project(project_id)
    if not success:
        raise HTTPException(status_code=404, detail="Project not found.")
    return {"status": "deleted"}

# Full Run Endpoint
@app.post("/api/projects/{project_id}/run")
async def run_pipeline(project_id: str):
    state = state_store.get_project(project_id)
    if not state:
        raise HTTPException(status_code=404, detail="Project not found.")
    
    if state["status"] == "running" or job_queue.is_job_active(project_id):
        return {"status": "already running", "project": serialize_project_paths(state)}

    success = await job_queue.add_job(project_id)
    if not success:
        raise HTTPException(status_code=400, detail="Failed to add project to execution queue.")
    
    state = state_store.get_project(project_id)
    return {"status": "queued", "project": serialize_project_paths(state)}

# Background music upload
@app.post("/api/projects/{project_id}/upload-music")
async def upload_music(project_id: str, file: UploadFile = File(...)):
    state = state_store.get_project(project_id)
    if not state:
        raise HTTPException(status_code=404, detail="Project not found.")
    
    project_dir = PROJECTS_DIR / project_id
    project_dir.mkdir(parents=True, exist_ok=True)

    # Clean file extension
    ext = os.path.splitext(file.filename)[1]
    if ext.lower() not in [".mp3", ".wav", ".m4a", ".aac"]:
         raise HTTPException(status_code=400, detail="Unsupported audio file format.")

    music_path = project_dir / f"background_music{ext}"
    with open(music_path, "wb") as buffer:
        import shutil
        shutil.copyfileobj(file.file, buffer)

    state["music_path"] = str(music_path)
    # If final assembly is already done, reset it so user can assemble with new music
    if state["stage_status"]["assembly"] == "completed":
        state["stage_status"]["assembly"] = "idle"
        state["final_video_path"] = None

    state_store.update_project(project_id, state)
    return serialize_project_paths(state)

# Quota live limits endpoint
@app.get("/api/quota")
async def get_quota():
    status = await model_router.get_live_status()
    return status

# Individual Stage Endpoints (useful for targeted step runs)
@app.post("/api/projects/{project_id}/research")
async def run_research(project_id: str):
    try:
        data = await research_service.run(project_id)
        return {"status": "completed", "data": data}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/projects/{project_id}/script")
async def run_script(project_id: str):
    try:
        data = await script_service.run(project_id)
        return {"status": "completed", "data": data}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/projects/{project_id}/images")
async def run_images(project_id: str):
    try:
        await image_service.run(project_id)
        return {"status": "completed"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/projects/{project_id}/motion")
async def run_motion(project_id: str):
    try:
        await motion_service.run(project_id)
        return {"status": "completed"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/projects/{project_id}/audio")
async def run_audio(project_id: str):
    try:
        await tts_service.run(project_id)
        return {"status": "completed"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/projects/{project_id}/assemble")
async def run_assemble(project_id: str):
    try:
        await assembly_service.run(project_id)
        return {"status": "completed"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# Single Asset Regeneration
@app.post("/api/projects/{project_id}/scenes/{scene_idx}/regenerate-image")
async def regenerate_image(project_id: str, scene_idx: int):
    try:
        path = await image_service.regenerate_scene_image(project_id, scene_idx)
        state = state_store.get_project(project_id)
        
        # Reset assembly stage so user can rebuild final video
        if state and state["stage_status"]["assembly"] == "completed":
            state["stage_status"]["assembly"] = "idle"
            state["final_video_path"] = None
            state_store.update_project(project_id, state)
            
        return {"status": "regenerated", "url": f"/static/{project_id}/scene_{scene_idx}.png"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/projects/{project_id}/scenes/{scene_idx}/regenerate-audio")
async def regenerate_audio(project_id: str, scene_idx: int):
    try:
        path, duration = await tts_service.regenerate_scene_audio(project_id, scene_idx)
        
        # Update motion clip path to force video regeneration next time
        state = state_store.get_project(project_id)
        if state:
            state["scenes"][scene_idx]["video_path"] = None
            # Also reset assembly
            if state["stage_status"]["assembly"] == "completed":
                state["stage_status"]["assembly"] = "idle"
                state["final_video_path"] = None
            state_store.update_project(project_id, state)
            
        return {"status": "regenerated", "url": f"/static/{project_id}/scene_{scene_idx}.mp3", "duration": duration}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/projects/{project_id}/scenes/{scene_idx}/regenerate-motion")
async def regenerate_motion(project_id: str, scene_idx: int):
    try:
        path = await motion_service.regenerate_scene_motion(project_id, scene_idx)
        state = state_store.get_project(project_id)
        
        # Reset assembly
        if state and state["stage_status"]["assembly"] == "completed":
            state["stage_status"]["assembly"] = "idle"
            state["final_video_path"] = None
            state_store.update_project(project_id, state)
            
        return {"status": "regenerated", "url": f"/static/{project_id}/scene_motion_{scene_idx}.mp4"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# Supported voices info endpoint
@app.get("/api/voices")
async def get_voices():
    return [
        {"id": "hi-IN-MadhurNeural", "name": "Madhur (Hindi - Male)", "lang": "Hindi"},
        {"id": "hi-IN-SwaraNeural", "name": "Swara (Hindi - Female)", "lang": "Hindi"},
        {"id": "en-US-ChristopherNeural", "name": "Christopher (US - Male)", "lang": "English"},
        {"id": "en-IN-NeerjaNeural", "name": "Neerja (India - Female)", "lang": "English"},
        {"id": "en-US-GuyNeural", "name": "Guy (US - Male)", "lang": "English"},
        {"id": "en-US-JennyNeural", "name": "Jenny (US - Female)", "lang": "English"},
    ]

# Voice Preview Endpoint
from fastapi.responses import StreamingResponse
import io

async def _edge_tts_preview_bytes(text: str, voice: str) -> bytes:
    communicate = edge_tts.Communicate(text, voice)
    audio_data = b""
    async for chunk in communicate.stream():
        if chunk["type"] == "audio":
            audio_data += chunk["data"]
    return audio_data

@app.get("/api/voice-preview")
async def voice_preview(voice: str, text: str, use_gemini: bool = False):
    try:
        model_used = "gemini-2.5-flash-preview-tts"
        if use_gemini and GOOGLE_API_KEY and not model_router.check_rpd_exhausted(model_used):
            gemini_voice = "Kore" if ("Swara" in voice or "Madhur" in voice) else "Puck"

            bucket = model_router.buckets.get(model_used)
            if bucket:
                await bucket.acquire(300.0)

            pcm = await model_router.call_gemini_tts(text, model_used, gemini_voice)
            model_router.state_store.increment_quota(model_used, model_router.get_pacific_date_str())
            # Gemini returns raw 24kHz 16-bit mono PCM; wrap in a WAV header so it plays
            import struct
            wav = (
                b"RIFF" + struct.pack("<I", 36 + len(pcm)) + b"WAVEfmt "
                + struct.pack("<IHHIIHH", 16, 1, 1, 24000, 48000, 2, 16)
                + b"data" + struct.pack("<I", len(pcm)) + pcm
            )
            return StreamingResponse(io.BytesIO(wav), media_type="audio/wav")

        # Default / fallback: free edge-tts
        audio_data = await _edge_tts_preview_bytes(text, voice)
        return StreamingResponse(io.BytesIO(audio_data), media_type="audio/mp3")
    except Exception as e:
        logger.error(f"Voice preview failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=PORT)

