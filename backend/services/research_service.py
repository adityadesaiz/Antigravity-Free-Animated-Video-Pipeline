import json
import logging
from typing import Dict, Any
from backend.core.model_router import ModelRouter
from backend.core.state_store import StateStore

logger = logging.getLogger("ResearchService")

RESEARCH_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "facts": {
            "type": "ARRAY",
            "items": {"type": "STRING"},
            "description": "List of 5-8 verified, interesting facts about the topic."
        },
        "timeline": {
            "type": "ARRAY",
            "items": {"type": "STRING"},
            "description": "Historical timeline, e.g., '1920: Event description'."
        },
        "key_figures": {
            "type": "ARRAY",
            "items": {"type": "STRING"},
            "description": "Important figures associated with the topic."
        },
        "hooks": {
            "type": "ARRAY",
            "items": {"type": "STRING"},
            "description": "3-5 dramatic hook options suitable for starting a Short/Reel."
        }
    },
    "required": ["facts", "timeline", "key_figures", "hooks"]
}

SYSTEM_INSTRUCTION = """
You are an expert fact-finding researcher. Your task is to output a comprehensive, verified research summary about the topic.
Ensure all facts are highly accurate. If you use search grounding, verify details using search results.
If search results or tools are unavailable, do NOT attempt any tool or function calls — answer directly from your own knowledge, state facts conservatively, and flag uncertainty.
You must output strict JSON matching the requested schema.
"""

class ResearchService:
    def __init__(self, model_router: ModelRouter, state_store: StateStore):
        self.model_router = model_router
        self.state_store = state_store

    async def run(self, project_id: str) -> Dict[str, Any]:
        state = self.state_store.get_project(project_id)
        if not state:
            raise ValueError(f"Project {project_id} not found.")

        topic = state.get("topic", "")
        logger.info(f"Running Research stage for project {project_id} on topic: {topic}")

        # Construct prompt
        prompt = f"Perform deep historical/factual research on this topic: {topic}"

        # Execute text call with research route; if every model (including the
        # free keyless fallback) fails, degrade to a topic-only stub so the
        # rest of the pipeline can still run.
        try:
            response_text, model_used = await self.model_router.call_text_generation(
                stage="research",
                prompt=prompt,
                system_instruction=SYSTEM_INSTRUCTION,
                response_schema=RESEARCH_SCHEMA
            )
            try:
                # Parse the JSON response
                research_data = json.loads(response_text)
            except json.JSONDecodeError:
                # Fallback parsing in case model adds surrounding markers
                logger.warning("Failed to parse direct JSON response. Trying to clean response text.")
                cleaned = response_text.strip()
                if cleaned.startswith("```json"):
                    cleaned = cleaned[7:]
                if cleaned.endswith("```"):
                    cleaned = cleaned[:-3]
                research_data = json.loads(cleaned.strip())
            if not isinstance(research_data, dict) or not research_data.get("facts"):
                raise ValueError(f"Research response missing 'facts': {str(research_data)[:200]}")
        except Exception as e:
            logger.error(f"All research models failed ({e}). Using offline topic stub.")
            research_data = {
                "facts": [topic],
                "timeline": [],
                "key_figures": [],
                "hooks": [f"Here is the untold story of {topic}."]
            }
            model_used = "offline-stub"

        # Update project state
        state["research_data"] = research_data
        state["stage_status"]["research"] = "completed"
        state["current_stage"] = "script"
        state["metadata"] = state.get("metadata", {})
        state["metadata"]["research_model"] = model_used

        self.state_store.update_project(project_id, state)
        logger.info(f"Research stage completed for project {project_id} using {model_used}.")
        return research_data
