import os
import logging
import asyncio
from pathlib import Path
from backend.core.model_router import ModelRouter
from backend.core.state_store import StateStore
from backend.config import PROJECTS_DIR

logger = logging.getLogger("ImageService")

TARGET_W, TARGET_H = 1080, 1920

class ImageService:
    def __init__(self, model_router: ModelRouter, state_store: StateStore):
        self.model_router = model_router
        self.state_store = state_store

    def _normalize_image(self, file_path):
        """Cover-fit the image to 1080x1920 — free providers may return
        smaller sizes, which would otherwise shrink the final video."""
        from PIL import Image
        img = Image.open(file_path).convert("RGB")
        if img.size != (TARGET_W, TARGET_H):
            scale = max(TARGET_W / img.width, TARGET_H / img.height)
            nw, nh = round(img.width * scale), round(img.height * scale)
            img = img.resize((nw, nh), Image.LANCZOS)
            left, top = (nw - TARGET_W) // 2, (nh - TARGET_H) // 2
            img = img.crop((left, top, left + TARGET_W, top + TARGET_H))
        img.save(file_path)

    async def run(self, project_id: str) -> bool:
        state = self.state_store.get_project(project_id)
        if not state:
            raise ValueError(f"Project {project_id} not found.")

        scenes = state.get("scenes", [])
        if not scenes:
            raise ValueError(f"No scenes found in project {project_id}. Run scripting stage first.")

        project_dir = PROJECTS_DIR / project_id
        project_dir.mkdir(parents=True, exist_ok=True)

        logger.info(f"Running Image stage for project {project_id} (Generating {len(scenes)} scene images)")

        # Iterate over scenes
        for idx, scene in enumerate(scenes):
            # Skip if image already exists (incremental checkpointing)
            if scene.get("image_path") and os.path.exists(scene.get("image_path")):
                logger.info(f"Image for scene {idx} already exists at {scene['image_path']}. Skipping.")
                continue

            prompt = scene.get("image_prompt", "")
            logger.info(f"Generating image for scene {idx} with prompt: '{prompt[:60]}...'")

            # Call Model Router
            image_bytes, provider = await self.model_router.call_image_generation(prompt, idx)

            # Save file
            filename = f"scene_{idx}.png"
            file_path = project_dir / filename
            with open(file_path, "wb") as f:
                f.write(image_bytes)
            self._normalize_image(file_path)

            # Update scene state
            scene["image_path"] = str(file_path)
            scene["image_provider"] = provider
            self.state_store.update_project(project_id, state)

            # Spacing sleep to avoid rate limits
            if idx < len(scenes) - 1:
                logger.info("Sleeping 3 seconds to avoid rate limits...")
                await asyncio.sleep(3.0)

        # Update stage status
        state["stage_status"]["images"] = "completed"
        state["current_stage"] = "audio"
        self.state_store.update_project(project_id, state)
        logger.info(f"Image generation stage completed for project {project_id}.")
        return True

    async def regenerate_scene_image(self, project_id: str, scene_idx: int) -> str:
        state = self.state_store.get_project(project_id)
        if not state:
            raise ValueError(f"Project {project_id} not found.")

        scenes = state.get("scenes", [])
        if scene_idx < 0 or scene_idx >= len(scenes):
            raise ValueError(f"Scene index {scene_idx} out of range.")

        scene = scenes[scene_idx]
        prompt = scene.get("image_prompt", "")
        project_dir = PROJECTS_DIR / project_id
        project_dir.mkdir(parents=True, exist_ok=True)

        logger.info(f"Regenerating image for scene {scene_idx} in project {project_id}...")

        # Call Model Router
        image_bytes, provider = await self.model_router.call_image_generation(prompt, scene_idx)

        # Save file
        filename = f"scene_{scene_idx}.png"
        file_path = project_dir / filename
        with open(file_path, "wb") as f:
            f.write(image_bytes)
        self._normalize_image(file_path)

        # Update scene details
        scene["image_path"] = str(file_path)
        scene["image_provider"] = provider
        self.state_store.update_project(project_id, state)

        logger.info(f"Regeneration of image {scene_idx} complete. Provider: {provider}.")
        return str(file_path)
