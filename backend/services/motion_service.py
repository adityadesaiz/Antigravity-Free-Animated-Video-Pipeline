import os
import logging
import asyncio
import asyncio
import httpx
from typing import Dict, Optional
from pathlib import Path
from backend.core.state_store import StateStore
from backend.config import PROJECTS_DIR, VEO_ENABLED, REPLICATE_API_TOKEN, USE_AI_VIDEO

logger = logging.getLogger("MotionService")

class VeoProvider:
    def __init__(self, api_key: str):
        self.api_key = api_key

    async def generate_video(self, prompt: str) -> bytes:
        # Placeholder / scaffolded for future enablement
        raise NotImplementedError("Veo 3 generation is currently disabled (VEO_ENABLED=false).")

class MotionService:
    def __init__(self, state_store: StateStore):
        self.state_store = state_store

    def _get_ffmpeg_exe(self) -> str:
        custom_path = "/Users/Aditya/Antigravity/backend/bin/ffmpeg"
        if os.path.exists(custom_path):
            return custom_path
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()

    async def run(self, project_id: str) -> bool:
        state = self.state_store.get_project(project_id)
        if not state:
            raise ValueError(f"Project {project_id} not found.")

        scenes = state.get("scenes", [])
        if not scenes:
            raise ValueError(f"No scenes found in project {project_id}. Run image generation stage first.")

        project_dir = PROJECTS_DIR / project_id
        project_dir.mkdir(parents=True, exist_ok=True)

        logger.info(f"Running Motion stage for project {project_id}...")

        # Process each scene
        for idx, scene in enumerate(scenes):
            # Checkpoint: skip if motion clip already exists
            if scene.get("video_path") and os.path.exists(scene.get("video_path")):
                logger.info(f"Motion video for scene {idx} already exists at {scene['video_path']}. Skipping.")
                continue

            # Determine duration
            # Use actual audio duration if audio stage was run first, otherwise script duration
            duration = scene.get("audio_duration")
            if not duration:
                duration = scene.get("duration_s", 5)

            image_path = scene.get("image_path")
            if not image_path or not os.path.exists(image_path):
                raise ValueError(f"Image for scene {idx} is missing. Run image generation first.")

            output_clip_path = project_dir / f"scene_motion_{idx}.mp4"

            # Generate video clip
            if USE_AI_VIDEO and REPLICATE_API_TOKEN:
                try:
                    await self._generate_ai_video_clip(image_path, scene.get("image_prompt", ""), output_clip_path)
                except Exception as e:
                    logger.warning(f"AI Video Generation failed, falling back to Ken Burns: {e}")
                    await self._generate_local_clip(image_path, idx, duration, output_clip_path, scene.get("animation", "zoom_in"))
            else:
                await self._generate_local_clip(image_path, idx, duration, output_clip_path, scene.get("animation", "zoom_in"))

            # Update scene state
            scene["video_path"] = str(output_clip_path)
            self.state_store.update_project(project_id, state)

        # Update stage status
        state["stage_status"]["motion"] = "completed"
        state["current_stage"] = "audio"
        self.state_store.update_project(project_id, state)
        logger.info(f"Motion stage completed for project {project_id}.")
        return True

    async def regenerate_scene_motion(self, project_id: str, scene_idx: int) -> str:
        state = self.state_store.get_project(project_id)
        if not state:
            raise ValueError(f"Project {project_id} not found.")

        scenes = state.get("scenes", [])
        if scene_idx < 0 or scene_idx >= len(scenes):
            raise ValueError(f"Scene index {scene_idx} out of range.")

        scene = scenes[scene_idx]
        image_path = scene.get("image_path")
        if not image_path or not os.path.exists(image_path):
            raise ValueError(f"Image for scene {scene_idx} is missing. Generate image first.")

        project_dir = PROJECTS_DIR / project_id
        output_clip_path = project_dir / f"scene_motion_{scene_idx}.mp4"

        # Determine duration
        duration = scene.get("audio_duration")
        if not duration:
            duration = scene.get("duration_s", 5)

        logger.info(f"Regenerating motion video for scene {scene_idx} (Duration: {duration}s)...")
        if USE_AI_VIDEO and REPLICATE_API_TOKEN:
            try:
                await self._generate_ai_video_clip(image_path, scene.get("image_prompt", ""), output_clip_path)
            except Exception as e:
                logger.warning(f"AI Video Generation failed, falling back to Ken Burns: {e}")
                await self._generate_local_clip(image_path, scene_idx, duration, output_clip_path, scene.get("animation", "zoom_in"))
        else:
            await self._generate_local_clip(image_path, scene_idx, duration, output_clip_path, scene.get("animation", "zoom_in"))

        scene["video_path"] = str(output_clip_path)
        self.state_store.update_project(project_id, state)
        return str(output_clip_path)

    async def _generate_ai_video_clip(self, image_path: str, prompt: str, output_path: Path):
        import replicate
        import httpx
        logger.info(f"Generating AI video with Replicate (Minimax) for {image_path}...")
        
        def run_replicate():
            client = replicate.Client(api_token=REPLICATE_API_TOKEN, timeout=httpx.Timeout(600.0))
            with open(image_path, "rb") as f:
                return client.run(
                    "minimax/video-01",
                    input={
                        "prompt": prompt + ", high quality, photorealistic, cinematic movement",
                        "first_frame_image": f,
                        "prompt_optimizer": True
                    }
                )
        
        output = await asyncio.to_thread(run_replicate)
        
        if isinstance(output, list) and len(output) > 0:
            video_url = str(output[0])
        else:
            video_url = str(output)
            
        logger.info(f"Downloading generated video from {video_url}...")
        async with httpx.AsyncClient(timeout=300.0) as http_client:
            resp = await http_client.get(video_url)
            resp.raise_for_status()
            with open(output_path, "wb") as out_f:
                out_f.write(resp.content)

    async def _generate_ken_burns_clip(self, image_path: str, scene_idx: int, duration: float, output_path: Path):
        fps = 30
        total_frames = int(duration * fps)

        # Define 4 types of Ken Burns movements based on index
        move_type = scene_idx % 4
        
        if move_type == 0:
            # Zoom In
            filter_expr = f"scale=2160:3840,zoompan=z='min(zoom+0.001,1.3)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={total_frames}:s=1080x1920:fps={fps}"
        elif move_type == 1:
            # Zoom Out
            filter_expr = f"scale=2160:3840,zoompan=z='max(1.3-0.001*on,1.0)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={total_frames}:s=1080x1920:fps={fps}"
        elif move_type == 2:
            # Pan Left to Right (slightly zoomed in)
            filter_expr = f"scale=2160:3840,zoompan=z=1.3:x='(iw-iw/zoom)*(on/{total_frames})':y='ih/2-ih/zoom/2':d={total_frames}:s=1080x1920:fps={fps}"
        else:
            # Pan Right to Left
            filter_expr = f"scale=2160:3840,zoompan=z=1.3:x='(iw-iw/zoom)*(1-on/{total_frames})':y='ih/2-ih/zoom/2':d={total_frames}:s=1080x1920:fps={fps}"

        ffmpeg_exe = self._get_ffmpeg_exe()
        # Construct FFmpeg command
        cmd = [
            ffmpeg_exe, "-y",
            "-loop", "1",
            "-i", str(image_path),
            "-vf", filter_expr,
            "-c:v", "libx264",
            "-pix_fmt", "yuv420p",
            "-t", str(duration),
            "-r", str(fps),
            str(output_path)
        ]

        logger.info(f"Running FFmpeg: {' '.join(cmd)}")
        process = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE
        )
        stdout, stderr = await process.communicate()

        if process.returncode != 0:
            err_msg = stderr.decode()
            logger.error(f"FFmpeg error: {err_msg}")
            raise RuntimeError(f"FFmpeg zoompan failed: {err_msg}")

    async def _generate_local_clip(self, image_path: str, scene_idx: int, duration: float, output_path: Path, animation_style: str):
        if animation_style == "parallax":
            try:
                await self._generate_parallax_clip(image_path, scene_idx, duration, output_path)
            except Exception as e:
                logger.error(f"Parallax failed for scene {scene_idx}, falling back to Ken Burns: {e}")
                await self._generate_ken_burns_clip(image_path, scene_idx, duration, output_path)
        else:
            await self._generate_ken_burns_clip(image_path, scene_idx, duration, output_path)

    async def _generate_parallax_clip(self, image_path: str, scene_idx: int, duration: float, output_path: Path):
        logger.info(f"Generating Parallax clip for scene {scene_idx}...")
        
        def run_parallax():
            import os
            import imageio_ffmpeg
            os.environ["IMAGEIO_FFMPEG_EXE"] = imageio_ffmpeg.get_ffmpeg_exe()
            
            import numpy as np
            import io
            from rembg import remove
            from PIL import Image, ImageFilter
            import moviepy.editor as mp
            
            # 1. Background removal
            with open(image_path, 'rb') as f:
                input_image_bytes = f.read()
            fg_bytes = remove(input_image_bytes)
            
            img = Image.open(image_path).convert("RGBA")
            fg = Image.open(io.BytesIO(fg_bytes)).convert("RGBA")
            bg = img.filter(ImageFilter.GaussianBlur(15))
            
            # 2. Moviepy composition
            def bg_pos(t):
                # slow pan left
                return (-20 * t, 0)
                
            bg_clip = mp.ImageClip(np.array(bg)).set_duration(duration).set_position(bg_pos)
            
            def fg_pos(t):
                # slow pan right
                return (15 * t, 0)
                
            def fg_resize(t):
                return 1.0 + 0.02 * t
                
            fg_clip = mp.ImageClip(np.array(fg)).set_duration(duration).resize(fg_resize).set_position(fg_pos)
            
            final = mp.CompositeVideoClip([bg_clip, fg_clip], size=(img.width, img.height))
            
            # Write out
            final.write_videofile(
                str(output_path),
                fps=30,
                codec="libx264",
                audio=False,
                preset="fast",
                logger=None
            )
            
            final.close()
            bg_clip.close()
            fg_clip.close()
            
        await asyncio.to_thread(run_parallax)
