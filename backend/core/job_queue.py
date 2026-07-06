import asyncio
import traceback
import logging
from typing import Dict, Optional, Set
from backend.core.state_store import StateStore
from backend.core.model_router import ModelExhaustedError

logger = logging.getLogger("JobQueue")
logger.setLevel(logging.INFO)

class JobQueue:
    def __init__(self, state_store: StateStore, pipeline_runner=None):
        self.state_store = state_store
        self.pipeline_runner = pipeline_runner
        self.queue: asyncio.Queue[str] = asyncio.Queue()
        self.active_jobs: Set[str] = set()
        self.worker_task: Optional[asyncio.Task] = None
        self.running = False

    def start(self):
        if not self.running:
            self.running = True
            self.worker_task = asyncio.create_task(self._worker_loop())
            logger.info("Background job queue worker started.")

    async def stop(self):
        self.running = False
        if self.worker_task:
            self.queue.put_nowait("") # Unblock the queue
            await self.worker_task
            logger.info("Background job queue worker stopped.")

    async def add_job(self, project_id: str) -> bool:
        if project_id in self.active_jobs:
            logger.warning(f"Project {project_id} is already in the queue or running.")
            return False
        
        state = self.state_store.get_project(project_id)
        if not state:
            return False

        # Mark state as queued
        state["status"] = "queued"
        self.state_store.update_project(project_id, state)
        
        self.active_jobs.add(project_id)
        await self.queue.put(project_id)
        logger.info(f"Added project {project_id} to job queue.")
        return True

    def is_job_active(self, project_id: str) -> bool:
        return project_id in self.active_jobs

    async def _worker_loop(self):
        while self.running:
            try:
                project_id = await self.queue.get()
                if not project_id or not self.running:
                    self.queue.task_done()
                    break

                logger.info(f"Starting execution of project: {project_id}")
                await self._run_job(project_id)
                self.queue.task_done()
            except Exception as e:
                logger.error(f"Uncaught exception in worker loop: {e}")
                await asyncio.sleep(1)

    async def _run_job(self, project_id: str):
        try:
            if not self.pipeline_runner:
                raise ValueError("Pipeline runner not registered in JobQueue.")

            # Update status to running
            state = self.state_store.get_project(project_id)
            if state:
                state["status"] = "running"
                state["error_reason"] = None
                state["resume_time"] = None
                self.state_store.update_project(project_id, state)

            # Delegate execution to the pipeline runner
            await self.pipeline_runner.execute_pipeline(project_id)

        except ModelExhaustedError as mee:
            logger.error(f"Job {project_id} paused due to model exhaustion: {mee}")
            state = self.state_store.get_project(project_id)
            if state:
                state["status"] = "paused"
                state["error_reason"] = str(mee)
                # Set reset time based on US Pacific reset
                if hasattr(self.pipeline_runner, "model_router"):
                    state["resume_time"] = self.pipeline_runner.model_router.get_earliest_reset_time()
                self.state_store.update_project(project_id, state)

        except Exception as e:
            logger.error(f"Job {project_id} failed with error: {e}\n{traceback.format_exc()}")
            state = self.state_store.get_project(project_id)
            if state:
                state["status"] = "failed"
                state["error_reason"] = str(e)
                self.state_store.update_project(project_id, state)
        finally:
            self.active_jobs.discard(project_id)
            logger.info(f"Finished processing job: {project_id}")
