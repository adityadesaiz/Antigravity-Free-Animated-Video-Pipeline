import json
import logging
from typing import Dict, Any
from backend.core.model_router import ModelRouter
from backend.core.state_store import StateStore
from backend.config import SCENE_COUNT

logger = logging.getLogger("ScriptService")

SCRIPT_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "style_token": {
            "type": "STRING",
            "description": "Shared visual style token (e.g., 'cinematic historical photography, high contrast, warm lighting, 35mm grain') used across all image prompts."
        },
        "language": {
            "type": "STRING",
            "description": "The language of the narration (english or hindi)."
        },
        "scenes": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "id": {"type": "INTEGER"},
                    "narration": {
                        "type": "STRING",
                        "description": "Narrator voiceover text for this scene. Keep under 25 words. Hook the user immediately."
                    },
                    "image_prompt": {
                        "type": "STRING",
                        "description": "Cinematic visual description for Imagen, incorporating the style_token, depicting the scene action."
                    },
                    "duration_s": {
                        "type": "INTEGER",
                        "description": "Recommended scene length in seconds (typically 4 to 6)."
                    },
                    "animation": {
                        "type": "STRING",
                        "description": "The camera motion effect. Must be one of: zoom_in, zoom_out, pan_left, pan_right, parallax. Assign parallax to at least 2 key hero scenes."
                    }
                },
                "required": ["id", "narration", "image_prompt", "duration_s", "animation"]
            }
        }
    },
    "required": ["style_token", "language", "scenes"]
}

def get_system_instruction(scene_count: int, language: str) -> str:
    lang_instruction = (
        "Write the narration in standard Hindi (Devanagari script) with a powerful, dramatic tone. The prompts for images must remain in English."
        if language.lower() == "hindi"
        else "Write the narration in engaging, punchy English with high-drama cinematic delivery."
    )
    
    return f"""
You are an award-winning content director for YouTube Shorts and Instagram Reels.
Your task is to take the provided research facts and write a dramatic voiceover script split into exactly {scene_count} scenes.
{lang_instruction}

For each scene:
1. `narration`: Spoken script text. Must be brief (max 25 words) and emotionally gripping.
2. `image_prompt`: A detailed visual prompt for an image generator (in English). You must weave in the shared `style_token` at the end of each image prompt.
   - **CRITICAL**: Do NOT include any instructions for text, typography, subtitles, letters, or numbers in the image prompt. The image must be completely text-free.
   - **CRITICAL**: The prompt must explicitly ask for photorealistic, highly detailed, cinematic photography. Avoid cartoon, illustration, or UI aesthetics.
3. `duration_s`: An estimate (4-6) representing the minimum time to recite the script text naturally.
4. `animation`: Choose from zoom_in, zoom_out, pan_left, pan_right, parallax. Select parallax for dramatic visual moments.

Generate exactly {scene_count} chronological scenes. Output strict JSON matching the schema.
"""

def build_fallback_script(topic: str, research_data: Dict[str, Any], scene_count: int, language: str) -> Dict[str, Any]:
    """Last-resort script built from research facts without any LLM call."""
    style_token = "cinematic photography, high detail, dramatic lighting, 35mm film grain"
    facts = list(research_data.get("facts") or [])
    hooks = research_data.get("hooks") or []

    narrations = []
    if hooks:
        narrations.append(hooks[0])
    narrations.extend(facts)
    while len(narrations) < scene_count:
        narrations.append(f"The story of {topic} continues to fascinate the world.")

    animation_cycle = ["zoom_in", "pan_left", "zoom_out", "pan_right"]
    scenes = []
    for i in range(scene_count):
        narration = " ".join(str(narrations[i]).split()[:25])
        scenes.append({
            "id": i,
            "narration": narration,
            "image_prompt": f"{topic}, {narration}, {style_token}",
            "duration_s": 5,
            "animation": animation_cycle[i % len(animation_cycle)]
        })

    return {"style_token": style_token, "language": language, "scenes": scenes}

class ScriptService:
    def __init__(self, model_router: ModelRouter, state_store: StateStore):
        self.model_router = model_router
        self.state_store = state_store

    async def run(self, project_id: str) -> Dict[str, Any]:
        state = self.state_store.get_project(project_id)
        if not state:
            raise ValueError(f"Project {project_id} not found.")

        research_data = state.get("research_data")
        if not research_data:
            raise ValueError(f"Research data is missing for project {project_id}. Run research stage first.")

        language = state.get("language", "english")
        scene_count = state.get("scene_count", SCENE_COUNT)
        topic = state.get("topic", "")

        logger.info(f"Running Script stage for project {project_id} (Language: {language}, Scenes: {scene_count})")

        # Compile research context for prompt
        research_str = json.dumps(research_data, indent=2)
        prompt = (
            f"Topic: {topic}\n"
            f"Research Facts and Material:\n{research_str}\n\n"
            f"Write a {scene_count}-scene video script in {language}."
        )

        sys_instruction = get_system_instruction(scene_count, language)

        # Call text generation; if every model (including the free keyless
        # fallback) fails, build a deterministic template script so the
        # pipeline can still produce a video offline.
        try:
            response_text, model_used = await self.model_router.call_text_generation(
                stage="script",
                prompt=prompt,
                system_instruction=sys_instruction,
                response_schema=SCRIPT_SCHEMA
            )
            try:
                script_data = json.loads(response_text)
            except json.JSONDecodeError:
                logger.warning("Failed to parse direct JSON response. Trying to clean response text.")
                cleaned = response_text.strip()
                if cleaned.startswith("```json"):
                    cleaned = cleaned[7:]
                if cleaned.endswith("```"):
                    cleaned = cleaned[:-3]
                script_data = json.loads(cleaned.strip())
            if not isinstance(script_data, dict) or not script_data.get("scenes"):
                raise ValueError(f"Script response missing 'scenes': {str(script_data)[:200]}")
        except Exception as e:
            logger.error(f"All script models failed ({e}). Using offline template script.")
            script_data = build_fallback_script(topic, research_data, scene_count, language)
            model_used = "offline-template"

        # Validate structure
        if "scenes" not in script_data or not isinstance(script_data["scenes"], list):
            raise ValueError("Invalid script schema returned: missing 'scenes' list.")

        # Ensure we have the correct number of scenes and initialize placeholder assets
        scenes = script_data["scenes"]
        animation_cycle = ["zoom_in", "pan_left", "zoom_out", "pan_right"]
        state_scenes = []
        for i, s in enumerate(scenes):
            state_scenes.append({
                "id": s.get("id"),
                "narration": s.get("narration"),
                "image_prompt": s.get("image_prompt"),
                "duration_s": s.get("duration_s", 5),
                "animation": s.get("animation") or animation_cycle[i % len(animation_cycle)],
                "image_path": None,
                "image_provider": None,
                "audio_path": None,
                "audio_duration": None,
                "video_path": None
            })

        # Save to state
        state["script_data"] = script_data
        state["scenes"] = state_scenes
        state["stage_status"]["script"] = "completed"
        state["current_stage"] = "images"
        state["metadata"] = state.get("metadata", {})
        state["metadata"]["script_model"] = model_used

        self.state_store.update_project(project_id, state)
        logger.info(f"Script stage completed for project {project_id} using {model_used}.")
        return script_data
