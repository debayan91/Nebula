import json
import os
import threading
from typing import Dict, Any, Optional
from datetime import datetime, timezone

from nebula_spark import config
from nebula_spark.logger import log

DEFAULT_STATE = {
    "status": "healthy",
    "failover_in_progress": False,
    "consecutive_failures": 0,
    "last_failure_ts": None,
    "primary_cloud": "aws",
    "failover_completed_at": None
}

class StateManager:
    def __init__(self, file_path: str):
        self._file_path = file_path
        self._lock = threading.Lock()
        self._state: Dict[str, Any] = {}
        self._load()

    def _load(self):
        with self._lock:
            tmp_path = self._file_path + ".tmp"
            if os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass
                    
            if os.path.exists(self._file_path):
                try:
                    with open(self._file_path, "r", encoding="utf-8") as f:
                        data = json.load(f)
                        self._state = {**DEFAULT_STATE, **data}
                except (json.JSONDecodeError, FileNotFoundError, IOError) as e:
                    log.warn("SYSTEM", "State file load failed or corrupted, loading defaults.", error=str(e))
                    self._state = DEFAULT_STATE.copy()
            else:
                self._state = DEFAULT_STATE.copy()
                self._save_locked()

    def _save_locked(self):
        tmp_path = self._file_path + ".tmp"
        try:
            with open(tmp_path, "w", encoding="utf-8") as f:
                json.dump(self._state, f, indent=2)
            os.replace(tmp_path, self._file_path)
        except IOError as e:
            log.error("SYSTEM", "State file save failed", error=str(e))

    def get(self) -> Dict[str, Any]:
        with self._lock:
            return self._state.copy()

    def set_status(self, s: str):
        with self._lock:
            self._state["status"] = s
            self._save_locked()

    def set_failover_in_progress(self, b: bool):
        with self._lock:
            self._state["failover_in_progress"] = b
            self._save_locked()

    def increment_failures(self):
        with self._lock:
            self._state["consecutive_failures"] += 1
            self._state["last_failure_ts"] = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
            self._save_locked()

    def reset_failures(self):
        with self._lock:
            self._state["consecutive_failures"] = 0
            self._state["last_failure_ts"] = None
            self._save_locked()

    def mark_failover_complete(self):
        with self._lock:
            self._state["status"] = "failed_over"
            self._state["primary_cloud"] = "azure"
            self._state["failover_completed_at"] = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
            self._state["failover_in_progress"] = False
            self._save_locked()

    def reset(self):
        with self._lock:
            self._state = DEFAULT_STATE.copy()
            self._save_locked()

state = StateManager(config.STATE_FILE_PATH)
