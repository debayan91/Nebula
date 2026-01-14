import time
import requests
from datetime import datetime, timezone
from typing import Optional

from nebula_spark.logger import log
from nebula_spark.adapters import db

def check_health(health_url: str, db_url: str, timeout: float = 4.0) -> dict:
    """
    Primary health check called by the main loop every interval.
    Checks the application HTTP endpoint and direct DB connectivity.
    Also measures replication lag using db.get_replication_lag().
    """
    start_total = time.monotonic()
    
    # Part A — API check
    api_ok = False
    check_duration_ms = 0.0
    start_api = time.monotonic()
    try:
        response = requests.get(health_url, timeout=timeout)
        api_ok = response.status_code < 400
    except Exception:
        api_ok = False
    finally:
        check_duration_ms = (time.monotonic() - start_api) * 1000.0
        
    # Part B — DB check
    db_ok = False
    replication_lag = None
    in_recovery = None
    
    try:
        db_status = db.get_primary_status(db_url, timeout=timeout)
        db_ok = db_status.get("connected", False)
        replication_lag = db_status.get("replication_lag")
        in_recovery = db_status.get("in_recovery")
    except Exception:
        db_ok = False
        
    # Part C — Status resolution
    if api_ok and db_ok:
        status = "healthy"
    elif api_ok != db_ok: # XOR equivalent since both are booleans
        status = "degraded"
    else:
        status = "down"
        
    # Part D — Timing
    total_duration_ms = (time.monotonic() - start_total) * 1000.0
    
    result = {
        "status": status,
        "checks": {
            "api": bool(api_ok),
            "db": bool(db_ok)
        },
        "replication_lag_seconds": replication_lag,
        "estimated_rpo_seconds": replication_lag,
        "in_recovery": in_recovery,
        "check_duration_ms": float(check_duration_ms),
        "total_duration_ms": float(total_duration_ms),
        "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    }
    
    log.info(
        "OBSERVE", 
        "Health check complete",
        status=result["status"],
        api=result["checks"]["api"],
        db=result["checks"]["db"],
        replication_lag=result["replication_lag_seconds"],
        duration_ms=result["total_duration_ms"]
    )
    
    return result

def check_secondary_health(health_url: str, db_url: str, timeout: float = 4.0) -> dict:
    """
    Called by the Actuator to confirm the secondary system is healthy after promotion.
    Does not measure replication lag since the secondary is now primary.
    """
    start_total = time.monotonic()
    
    # API check
    api_ok = False
    check_duration_ms = 0.0
    start_api = time.monotonic()
    try:
        response = requests.get(health_url, timeout=timeout)
        api_ok = response.status_code < 400
    except Exception:
        api_ok = False
    finally:
        check_duration_ms = (time.monotonic() - start_api) * 1000.0
        
    # DB check
    db_ok = False
    try:
        db_status = db.get_primary_status(db_url, timeout=timeout)
        db_ok = db_status.get("connected", False)
    except Exception:
        db_ok = False
        
    if api_ok and db_ok:
        status = "healthy"
    elif api_ok != db_ok:
        status = "degraded"
    else:
        status = "down"
        
    total_duration_ms = (time.monotonic() - start_total) * 1000.0
    
    result = {
        "status": status,
        "checks": {
            "api": bool(api_ok),
            "db": bool(db_ok)
        },
        "replication_lag_seconds": None,
        "estimated_rpo_seconds": None,
        "in_recovery": False,
        "check_duration_ms": float(check_duration_ms),
        "total_duration_ms": float(total_duration_ms),
        "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    }
    
    log.info(
        "OBSERVE", 
        "Health check complete",
        status=result["status"],
        api=result["checks"]["api"],
        db=result["checks"]["db"],
        replication_lag=result["replication_lag_seconds"],
        duration_ms=result["total_duration_ms"],
        target="secondary"
    )
    
    return result

def measure_rtt(url: str, timeout: float = 4.0) -> Optional[float]:
    """
    Used by Dynatune to build a rolling RTT window.
    Measures pure round-trip time to the primary health endpoint.
    """
    start = time.monotonic()
    try:
        requests.get(url, timeout=timeout)
        return float(time.monotonic() - start)
    except Exception:
        return None
