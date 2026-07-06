import sqlite3
import json
import time
from typing import Dict, List, Optional
from backend.config import DB_PATH

class StateStore:
    def __init__(self, db_path: str = DB_PATH):
        self.db_path = db_path
        self._init_db()

    def _init_db(self):
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS projects (
                    id TEXT PRIMARY KEY,
                    name TEXT,
                    topic TEXT,
                    state TEXT,
                    created_at REAL,
                    updated_at REAL
                )
            """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS quota_usage (
                    model TEXT,
                    date TEXT,
                    count INTEGER,
                    PRIMARY KEY (model, date)
                )
            """)
            conn.commit()

    def create_project(self, project_id: str, name: str, topic: str, initial_state: Dict) -> Dict:
        now = time.time()
        initial_state["created_at"] = now
        initial_state["updated_at"] = now
        state_str = json.dumps(initial_state)
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO projects (id, name, topic, state, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
                (project_id, name, topic, state_str, now, now)
            )
            conn.commit()
        return initial_state

    def get_project(self, project_id: str) -> Optional[Dict]:
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT state FROM projects WHERE id = ?", (project_id,))
            row = cursor.fetchone()
            if row:
                return json.loads(row[0])
        return None

    def update_project(self, project_id: str, state: Dict) -> Dict:
        now = time.time()
        state["updated_at"] = now
        state_str = json.dumps(state)
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute(
                "UPDATE projects SET state = ?, updated_at = ? WHERE id = ?",
                (state_str, now, project_id)
            )
            conn.commit()
        return state

    def list_projects(self) -> List[Dict]:
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT state FROM projects ORDER BY updated_at DESC")
            rows = cursor.fetchall()
            return [json.loads(row[0]) for row in rows]

    def delete_project(self, project_id: str) -> bool:
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM projects WHERE id = ?", (project_id,))
            conn.commit()
            return cursor.rowcount > 0

    # Quota management
    def increment_quota(self, model: str, date_str: str, amount: int = 1):
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT INTO quota_usage (model, date, count)
                VALUES (?, ?, ?)
                ON CONFLICT(model, date) DO UPDATE SET count = count + ?
                """,
                (model, date_str, amount, amount)
            )
            conn.commit()

    def get_quota_usage(self, model: str, date_str: str) -> int:
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT count FROM quota_usage WHERE model = ? AND date = ?",
                (model, date_str)
            )
            row = cursor.fetchone()
            return row[0] if row else 0

    def get_all_quota_usage(self, date_str: str) -> Dict[str, int]:
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT model, count FROM quota_usage WHERE date = ?", (date_str,))
            rows = cursor.fetchall()
            return {model: count for model, count in rows}
