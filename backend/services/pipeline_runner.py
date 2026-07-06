import logging
from backend.core.state_store import StateStore
from backend.core.model_router import ModelRouter

from backend.services.research_service import ResearchService
from backend.services.script_service import ScriptService
from backend.services.image_service import ImageService
from backend.services.motion_service import MotionService
from backend.services.tts_service import TTSService
from backend.services.assembly_service import AssemblyService

logger = logging.getLogger("PipelineRunner")

class PipelineRunner:
    def __init__(
        self,
        model_router: ModelRouter,
        state_store: StateStore,
        research_service: ResearchService,
        script_service: ScriptService,
        image_service: ImageService,
        motion_service: MotionService,
        tts_service: TTSService,
        assembly_service: AssemblyService
    ):
        self.model_router = model_router
        self.state_store = state_store
        self.research_service = research_service
        self.script_service = script_service
        self.image_service = image_service
        self.motion_service = motion_service
        self.tts_service = tts_service
        self.assembly_service = assembly_service

    async def execute_pipeline(self, project_id: str):
        logger.info(f"Pipeline runner started for project: {project_id}")
        
        # Stages in sequence. Audio runs BEFORE motion so each motion clip can
        # match the real narration duration (otherwise -shortest in assembly
        # truncates the voiceover mid-sentence).
        stages = ["research", "script", "images", "audio", "motion", "assembly"]
        
        for stage in stages:
            state = self.state_store.get_project(project_id)
            if not state:
                raise ValueError(f"Project {project_id} state missing during execution.")
            
            # Check if this stage is already completed
            if state["stage_status"].get(stage) == "completed":
                logger.info(f"Stage '{stage}' is already marked completed. Skipping.")
                continue
            
            # Update stage to running
            state["stage_status"][stage] = "running"
            state["current_stage"] = stage
            self.state_store.update_project(project_id, state)
            
            # Run the appropriate service
            try:
                if stage == "research":
                    await self.research_service.run(project_id)
                elif stage == "script":
                    await self.script_service.run(project_id)
                elif stage == "images":
                    await self.image_service.run(project_id)
                elif stage == "motion":
                    await self.motion_service.run(project_id)
                elif stage == "audio":
                    await self.tts_service.run(project_id)
                elif stage == "assembly":
                    await self.assembly_service.run(project_id)
            except Exception as e:
                # Mark stage as failed in state
                state = self.state_store.get_project(project_id)
                if state:
                    state["stage_status"][stage] = "failed"
                    self.state_store.update_project(project_id, state)
                raise e

        # Final finish
        state = self.state_store.get_project(project_id)
        if state:
            state["status"] = "completed"
            state["current_stage"] = "completed"
            self.state_store.update_project(project_id, state)
            logger.info(f"Pipeline execution completed successfully for project {project_id}!")
