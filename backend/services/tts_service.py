import os
import logging
import asyncio
import re
from pathlib import Path
from typing import Dict, Any, Tuple
import edge_tts

from backend.core.model_router import ModelRouter
from backend.core.state_store import StateStore
from backend.core.media_tools import get_ffmpeg_exe, get_media_duration
from backend.config import PROJECTS_DIR, DEFAULT_VOICE, GOOGLE_API_KEY

logger = logging.getLogger("TTSService")

class TTSService:
    def __init__(self, model_router: ModelRouter, state_store: StateStore):
        self.model_router = model_router
        self.state_store = state_store

    async def run(self, project_id: str) -> bool:
        state = self.state_store.get_project(project_id)
        if not state:
            raise ValueError(f"Project {project_id} not found.")

        scenes = state.get("scenes", [])
        if not scenes:
            raise ValueError(f"No scenes found in project {project_id}. Run scripting stage first.")

        project_dir = PROJECTS_DIR / project_id
        project_dir.mkdir(parents=True, exist_ok=True)

        voice = state.get("voice", DEFAULT_VOICE)
        # Determine if we should use Gemini TTS
        use_gemini_tts = state.get("use_gemini_tts", False)

        logger.info(f"Running TTS stage for project {project_id} (Voice: {voice}, Gemini TTS: {use_gemini_tts})")

        # Iterate over scenes
        for idx, scene in enumerate(scenes):
            # Checkpoint: skip if audio exists
            if scene.get("audio_path") and os.path.exists(scene.get("audio_path")):
                logger.info(f"Audio for scene {idx} already exists at {scene['audio_path']}. Skipping.")
                continue

            text = scene.get("narration", "")
            audio_path = project_dir / f"scene_{idx}.mp3"
            ass_path = project_dir / f"scene_{idx}.ass"

            logger.info(f"Synthesizing audio for scene {idx}: '{text[:40]}...'")
            duration = await self._synthesize_audio(text, voice, use_gemini_tts, audio_path, ass_path)
            
            # Post-process with faster-whisper to generate karaoke .ass file
            await self._generate_karaoke_captions(audio_path, ass_path)

            # Update scene state
            scene["audio_path"] = str(audio_path)
            scene["audio_duration"] = duration
            scene["ass_path"] = str(ass_path)
            scene["srt_path"] = str(ass_path) # backward compatibility
            self.state_store.update_project(project_id, state)

        # Update stage status
        state["stage_status"]["audio"] = "completed"
        state["current_stage"] = "motion"
        self.state_store.update_project(project_id, state)
        logger.info(f"TTS stage completed for project {project_id}.")
        return True

    async def regenerate_scene_audio(self, project_id: str, scene_idx: int) -> Tuple[str, float]:
        state = self.state_store.get_project(project_id)
        if not state:
            raise ValueError(f"Project {project_id} not found.")

        scenes = state.get("scenes", [])
        if scene_idx < 0 or scene_idx >= len(scenes):
            raise ValueError(f"Scene index {scene_idx} out of range.")

        scene = scenes[scene_idx]
        text = scene.get("narration", "")
        voice = state.get("voice", DEFAULT_VOICE)
        use_gemini_tts = state.get("use_gemini_tts", False)

        project_dir = PROJECTS_DIR / project_id
        audio_path = project_dir / f"scene_{scene_idx}.mp3"
        ass_path = project_dir / f"scene_{scene_idx}.ass"

        logger.info(f"Regenerating audio for scene {scene_idx} (Gemini TTS: {use_gemini_tts})...")
        duration = await self._synthesize_audio(text, voice, use_gemini_tts, audio_path, ass_path)
        
        await self._generate_karaoke_captions(audio_path, ass_path)

        scene["audio_path"] = str(audio_path)
        scene["audio_duration"] = duration
        scene["ass_path"] = str(ass_path)
        scene["srt_path"] = str(ass_path) # backward compatibility

        # Force regeneration of motion video for this scene too, since duration might have changed!
        scene["video_path"] = None

        self.state_store.update_project(project_id, state)
        return str(audio_path), duration

    async def _synthesize_audio(self, text: str, voice: str, use_gemini_tts: bool, audio_path: Path, srt_path: Path) -> float:
        last_error = None
        # Gemini TTS is impossible without a key; use the free engines directly
        if use_gemini_tts and not GOOGLE_API_KEY:
            logger.info("Gemini TTS requested but no GOOGLE_API_KEY set. Using edge-tts.")
            use_gemini_tts = False

        if use_gemini_tts:
            try:
                return await self._synthesize_gemini_tts(text, voice, audio_path, srt_path)
            except Exception as e:
                logger.error(f"Gemini TTS failed: {e}. Falling back to edge-tts.")
                last_error = e
                try:
                    return await self._synthesize_edge_tts(text, voice, audio_path, srt_path)
                except Exception as e2:
                    logger.error(f"edge-tts failed: {e2}. Falling back to gTTS.")
                    try:
                        return await self._synthesize_gtts(text, voice, audio_path, srt_path)
                    except Exception as e3:
                        raise RuntimeError(f"All TTS engines failed. Gemini err: {last_error} | edge-tts err: {e2} | gTTS err: {e3}")
        else:
            try:
                return await self._synthesize_edge_tts(text, voice, audio_path, srt_path)
            except Exception as e:
                logger.error(f"edge-tts failed: {e}. Falling back to next engine.")
                last_error = e
                if GOOGLE_API_KEY:
                    try:
                        return await self._synthesize_gemini_tts(text, voice, audio_path, srt_path)
                    except Exception as e2:
                        logger.error(f"Gemini TTS failed: {e2}. Falling back to gTTS.")
                        last_error = e2
                try:
                    return await self._synthesize_gtts(text, voice, audio_path, srt_path)
                except Exception as e3:
                    raise RuntimeError(f"All TTS engines failed. Last err: {last_error} | gTTS err: {e3}")

    async def _synthesize_gtts(self, text: str, voice: str, audio_path: Path, srt_path: Path) -> float:
        from gtts import gTTS
        lang = "hi" if "Hindi" in voice or "hi-IN" in voice else "en"
        
        def generate():
            tts = gTTS(text=text, lang=lang, slow=False)
            tts.save(str(audio_path))
            
        await asyncio.to_thread(generate)
        
        duration = await self.get_audio_duration(audio_path)
        self._create_mock_srt(text, duration, srt_path)
        return duration

    async def _synthesize_gemini_tts(self, text: str, voice: str, audio_path: Path, srt_path: Path) -> float:
        gemini_voice = "Puck"
        if "Swara" in voice or "Madhur" in voice:
            gemini_voice = "Kore"

        model_used = "gemini-2.5-flash-preview-tts"
        if self.model_router.check_rpd_exhausted(model_used):
            raise RuntimeError("Gemini TTS models exhausted and cannot take failover.")

        bucket = self.model_router.buckets.get(model_used)
        if bucket:
            await bucket.acquire(300.0)

        audio_bytes = await self.model_router.call_gemini_tts(text, model_used, gemini_voice)
        
        # Gemini returns raw little-endian 16-bit PCM (audio/l16) at 24kHz.
        # Save to a temporary raw file and use ffmpeg to transcode it to a compliant MP3.
        temp_raw_path = audio_path.with_suffix(".raw")
        with open(temp_raw_path, "wb") as f:
            f.write(audio_bytes)
            
        transcode_cmd = [
            get_ffmpeg_exe(), "-y",
            "-f", "s16le",
            "-ar", "24000",
            "-ac", "1",
            "-i", str(temp_raw_path),
            "-c:a", "libmp3lame",
            str(audio_path)
        ]
        
        process = await asyncio.create_subprocess_exec(
            *transcode_cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE
        )
        _, stderr = await process.communicate()
        
        # Clean up temporary raw data file
        if os.path.exists(temp_raw_path):
            os.remove(temp_raw_path)
            
        if process.returncode != 0:
            raise RuntimeError(f"Failed to transcode raw Gemini PCM to MP3 container: {stderr.decode()}")
            
        self.model_router.state_store.increment_quota(model_used, self.model_router.get_pacific_date_str())
        
        duration = await self.get_audio_duration(audio_path)
        self._create_mock_srt(text, duration, srt_path)
        return duration



    async def _synthesize_edge_tts(self, text: str, voice: str, audio_path: Path, srt_path: Path) -> float:
        # boundary="WordBoundary" required on edge-tts 7.x for word timings
        communicate = edge_tts.Communicate(text, voice, boundary="WordBoundary")
        submaker = edge_tts.SubMaker()
        
        audio_data = b""
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                audio_data += chunk["data"]
            elif chunk["type"] == "WordBoundary":
                submaker.feed(chunk)

        with open(audio_path, "wb") as f:
            f.write(audio_data)

        # Write SRT
        srt_content = submaker.get_srt()
        with open(srt_path, "w", encoding="utf-8") as f:
            f.write(srt_content)

        # Read actual audio duration
        return await self.get_audio_duration(audio_path)

    def _create_mock_srt(self, text: str, duration: float, srt_path: Path):
        # Creates chunked cues for Gemini TTS fallback
        def format_time(seconds: float) -> str:
            ms = int((seconds - int(seconds)) * 1000)
            s = int(seconds) % 60
            m = int(seconds // 60) % 60
            h = int(seconds // 3600)
            return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"

        words = text.split()
        chunk_size = 4
        chunks = [" ".join(words[i:i + chunk_size]) for i in range(0, len(words), chunk_size)]
        
        chunk_duration = duration / len(chunks) if chunks else 0
        srt_content = ""
        current_time = 0.0
        
        for i, chunk in enumerate(chunks):
            start = current_time
            end = current_time + chunk_duration
            srt_content += f"{i+1}\n{format_time(start)} --> {format_time(end)}\n{chunk}\n\n"
            current_time = end

        with open(srt_path, "w", encoding="utf-8") as f:
            f.write(srt_content)

    async def get_audio_duration(self, file_path: Path) -> float:
        # Works even without ffprobe on PATH (parses ffmpeg output as fallback)
        return await get_media_duration(file_path)

    async def _generate_karaoke_captions(self, audio_path: Path, ass_path: Path):
        """Runs faster-whisper to extract word-level timestamps and formats into .ass file.

        Non-fatal: on any failure the caption file keeps the SRT content already
        written by the TTS engine, which the assembly stage can parse directly.
        """
        try:
            await asyncio.to_thread(self._build_karaoke_ass, audio_path, ass_path)
        except Exception as e:
            logger.warning(f"Karaoke caption generation failed ({e}). Keeping plain SRT captions.")

    def _build_karaoke_ass(self, audio_path: Path, ass_path: Path):
        from faster_whisper import WhisperModel

        logger.info(f"Extracting word timestamps for {audio_path.name}...")
        # Load model (tiny is fast enough for clean TTS)
        model = WhisperModel("tiny", device="cpu", compute_type="int8")
        segments, info = model.transcribe(str(audio_path), word_timestamps=True)
        
        words = []
        for segment in segments:
            if segment.words is not None:
                for word in segment.words:
                    words.append(word)
                
        # ASS Header
        ass_content = [
            "[Script Info]",
            "ScriptType: v4.00+",
            "PlayResX: 1080",
            "PlayResY: 1920",
            "WrapStyle: 1",
            "",
            "[V4+ Styles]",
            "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
            # Base style: White text, black outline, alignment 2 (bottom center)
            "Style: Default,Montserrat ExtraBold,50,&H00FFFFFF,&H000000FF,&H80000000,&H00000000,-1,0,0,0,100,100,0,0,3,4,0,2,30,30,120,1",
            "",
            "[Events]",
            "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"
        ]

        def format_ass_time(seconds: float) -> str:
            cs = int(round((seconds - int(seconds)) * 100))
            s = int(seconds) % 60
            m = int(seconds // 60) % 60
            h = int(seconds // 3600)
            return f"{h}:{m:02d}:{s:02d}.{cs:02d}"

        # Chunk into groups of 3 words
        chunk_size = 3
        chunks = [words[i:i + chunk_size] for i in range(0, len(words), chunk_size)]
        
        for chunk in chunks:
            if not chunk: continue
            
            # For each word in the chunk, we emit a dialogue line active during that word's duration
            for active_idx, active_word in enumerate(chunk):
                line_start = format_ass_time(active_word.start)
                line_end = format_ass_time(active_word.end)
                
                formatted_words = []
                for j, w in enumerate(chunk):
                    word_text = w.word.strip()
                    if j == active_idx:
                        # Highlight active word in Gold/Yellow (&H0000D7FF) and scale up to 120%
                        formatted_words.append(r"{\c&H0000D7FF&\fscx120\fscy120}" + word_text + r"{\c&H00FFFFFF&\fscx100\fscy100}")
                    else:
                        formatted_words.append(word_text)
                
                joined_text = " ".join(formatted_words)
                ass_content.append(f"Dialogue: 0,{line_start},{line_end},Default,,0,0,0,,{joined_text}")
                
            # Fill the gaps between words in the same chunk with plain text
            for j in range(len(chunk) - 1):
                gap_start = chunk[j].end
                gap_end = chunk[j+1].start
                if gap_end - gap_start > 0.05:
                    plain_text = " ".join([w.word.strip() for w in chunk])
                    ass_content.append(f"Dialogue: 0,{format_ass_time(gap_start)},{format_ass_time(gap_end)},Default,,0,0,0,,{plain_text}")

        with open(ass_path, "w", encoding="utf-8") as f:
            f.write("\n".join(ass_content))
        
        logger.info(f"Generated ASS karaoke captions: {ass_path}")
