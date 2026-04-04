import sys
import json
from datetime import datetime, timezone
from enum import Enum

class Logger:
    def _log(self, level: str, phase: str, message: str, **kwargs):
        log_entry = {
            "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            "level": level,
            "phase": phase,
            "message": message,
        }
        log_entry.update(kwargs)
        
        sys.stdout.write(json.dumps(log_entry) + "\n")
        sys.stdout.flush()

    def info(self, phase: str, message: str, **kwargs):
        self._log("INFO", phase, message, **kwargs)

    def warn(self, phase: str, message: str, **kwargs):
        self._log("WARN", phase, message, **kwargs)

    def error(self, phase: str, message: str, **kwargs):
        self._log("ERROR", phase, message, **kwargs)

log = Logger()
