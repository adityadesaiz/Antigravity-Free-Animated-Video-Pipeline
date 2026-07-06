import sys
import os
sys.path.insert(0, os.path.abspath(os.path.dirname(__file__)))

from backend.core.state_store import StateStore

def reset():
    store = StateStore()
    project_id = "fb9cabeb-3c93-47b9-acca-1bf378a7b326"
    state = store.get_project(project_id)
    if not state:
        print("Project not found")
    state["status"] = "idle"
    state["stage_status"]["assembly"] = "pending"
    state["current_stage"] = "assembly"
    
    store.update_project(project_id, state)
    print(f"Project {project_id} reset to motion stage.")

if __name__ == "__main__":
    reset()
