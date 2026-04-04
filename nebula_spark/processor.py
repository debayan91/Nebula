import math
from collections import deque
from typing import Dict, Any

from nebula_spark.logger import log
from nebula_spark.state import state
from nebula_spark import config

class Processor:
    def __init__(self,
                 threshold: int,
                 alpha: float,
                 beta: float,
                 rtt_window_size: int = 10):
        self.threshold = threshold
        self.alpha = alpha
        self.beta = beta
        self.rtt_window_size = rtt_window_size
        
        self._rtt_window = deque(maxlen=rtt_window_size)
        self._base_timeout = float(config.HEALTH_CHECK_TIMEOUT)
        self._adaptive_timeout = self._base_timeout

    def process(self, sensor_output: Dict[str, Any]) -> Dict[str, str]:
        """
        Core decision method called on every sensor reading.
        Takes sensor output and decides whether to trigger failover.
        """
        # Step 1 — Concurrency guard
        current_state = state.get()
        if current_state.get("failover_in_progress"):
            return {"action": "none"}
        if current_state.get("status") == "failed_over":
            return {"action": "none"}

        # Step 2 — Update RTT window
        if sensor_output.get("status") != "down":
            check_duration_ms = sensor_output.get("check_duration_ms")
            if check_duration_ms is not None:
                rtt_seconds = check_duration_ms / 1000.0
                self._rtt_window.append(rtt_seconds)
                
                old_timeout = self._adaptive_timeout
                new_timeout = self._compute_adaptive_timeout()
                
                # Log the adaptive timeout change whenever it shifts by more than 10%
                if abs(new_timeout - old_timeout) / old_timeout > 0.1:
                    log.info("ORIENT", "Adaptive timeout shifted significantly",
                             old_timeout=old_timeout,
                             new_timeout=new_timeout)

        # Step 3 — Failure counting
        if sensor_output.get("status") == "down":
            state.increment_failures()
            current_failures = state.get()["consecutive_failures"]
            log.warn("ORIENT", "Primary health check failed",
                     consecutive_failures=current_failures,
                     adaptive_timeout=self._adaptive_timeout)
        elif sensor_output.get("status") == "healthy":
            state.reset_failures()
            log.info("ORIENT", "Primary healthy, failure counter reset")
            return {"action": "none"}
        else:
            # Degraded case
            log.info("ORIENT", "Primary degraded, maintaining failure counter")
            return {"action": "none"}

        # Step 4 — Threshold check
        current_failures = state.get()["consecutive_failures"]
        if current_failures >= self.threshold:
            log.warn("DECIDE", "Failover threshold reached", current_failures=current_failures)
            return {"action": "failover"}
        else:
            log.info("ORIENT", "Failure threshold not yet reached",
                     current_failures=current_failures,
                     threshold_remaining=self.threshold - current_failures)
            return {"action": "none"}

    def _compute_adaptive_timeout(self) -> float:
        """
        Implements Dynatune equation from NebulaResilience paper Section 3.3.
        Et > alpha * mean_RTT + beta * std_RTT
        """
        if len(self._rtt_window) < 3:
            return self._base_timeout
            
        mean_rtt = sum(self._rtt_window) / len(self._rtt_window)
        
        # Population standard deviation
        variance = sum((x - mean_rtt) ** 2 for x in self._rtt_window) / len(self._rtt_window)
        std_rtt = math.sqrt(variance)
        
        adaptive = self.alpha * mean_rtt + self.beta * std_rtt
        
        # Clamp result
        minimum = self._base_timeout * 0.5
        maximum = self._base_timeout * 4.0
        
        self._adaptive_timeout = max(minimum, min(adaptive, maximum))
        
        return self._adaptive_timeout

    def get_adaptive_timeout(self) -> float:
        """
        Returns the current computed adaptive timeout.
        """
        return self._adaptive_timeout

    def get_rtt_stats(self) -> Dict[str, Any]:
        """
        Exposes RTT window stats for logging and the frontend dashboard.
        """
        window_size = len(self._rtt_window)
        if window_size < 3:
            return {
                "window_size": window_size,
                "mean_rtt_ms": None,
                "std_rtt_ms": None,
                "adaptive_timeout_s": self._adaptive_timeout,
                "base_timeout_s": self._base_timeout
            }
            
        mean_rtt = sum(self._rtt_window) / window_size
        variance = sum((x - mean_rtt) ** 2 for x in self._rtt_window) / window_size
        std_rtt = math.sqrt(variance)
        
        return {
            "window_size": window_size,
            "mean_rtt_ms": mean_rtt * 1000.0,
            "std_rtt_ms": std_rtt * 1000.0,
            "adaptive_timeout_s": self._adaptive_timeout,
            "base_timeout_s": self._base_timeout
        }

    def reset(self) -> None:
        """
        Clears internal RTT window and resets adaptive timeout to base.
        """
        self._rtt_window.clear()
        self._adaptive_timeout = self._base_timeout
