import time
import psycopg2
from typing import Optional, Dict, Any

from nebula_spark.logger import log

def promote_replica(db_url: str, timeout: float = 10.0) -> bool:
    """
    Promotes the PostgreSQL replica to a primary instance.
    
    Logic:
    - Checks if the instance is in recovery mode (pg_is_in_recovery()).
    - If already primary, logs WARN and returns True.
    - If in recovery, runs pg_promote().
    - Polls for pg_is_in_recovery() to return False.
    
    Returns True on success. 
    Raises TimeoutError if polling times out.
    Any other database exceptions are logged and re-raised to the caller.
    """
    log.info("ACT", "Attempting to promote replica to primary")
    conn = None
    try:
        conn = psycopg2.connect(db_url, options=f"-c statement_timeout={int(timeout * 1000)}")
        conn.autocommit = True
        with conn.cursor() as cur:
            cur.execute("SELECT pg_is_in_recovery();")
            in_recovery = cur.fetchone()[0]
            
            if not in_recovery:
                log.warn("ACT", "Instance is currently not in recovery; already primary")
                return True
                
            log.info("ACT", "Instance is in recovery. Executing pg_promote()")
            cur.execute("SELECT pg_promote();")
            
            start_time = time.monotonic()
            while time.monotonic() - start_time < timeout:
                cur.execute("SELECT pg_is_in_recovery();")
                in_recovery_poll = cur.fetchone()[0]
                if not in_recovery_poll:
                    log.info("ACT", "Promotion successful. Instance is now primary")
                    return True
                time.sleep(0.5)
                
            log.error("ACT", "Promotion polling timed out", timeout=timeout)
            raise TimeoutError(f"Replica did not promote within {timeout}s")
    except Exception as e:
        log.error("ACT", "Exception during replica promotion", error=str(e))
        raise
    finally:
        if conn:
            conn.close()


def get_replication_lag(db_url: str, timeout: float = 5.0) -> Optional[float]:
    """
    Measures the replication lag on the replica instance in seconds.
    
    If the server is no longer a replica (promoted to primary), returns None.
    If the instance has never replayed any transactions (NULL), returns 0.0.
    Returns None on exception.
    """
    conn = None
    try:
        conn = psycopg2.connect(db_url, options=f"-c statement_timeout={int(timeout * 1000)}")
        conn.autocommit = True
        with conn.cursor() as cur:
            cur.execute("SELECT pg_is_in_recovery();")
            in_recovery = cur.fetchone()[0]
            if not in_recovery:
                return None
                
            cur.execute("""
                SELECT EXTRACT(EPOCH FROM (now() - pg_last_xact_replay_timestamp())) AS lag_seconds;
            """)
            row = cur.fetchone()
            if row is None or row[0] is None:
                return 0.0
            return float(row[0])
    except Exception as e:
        log.error("OBSERVE", "Failed to get replication lag", error=str(e))
        return None
    finally:
        if conn:
            conn.close()


def verify_writable(db_url: str, timeout: float = 5.0) -> bool:
    """
    Verifies that the promoted instance is accepting writes via a temporary test table.
    
    Returns True if the write probe succeeds.
    Returns False on any exception.
    """
    conn = None
    try:
        conn = psycopg2.connect(db_url, options=f"-c statement_timeout={int(timeout * 1000)}")
        with conn.cursor() as cur:
            cur.execute("BEGIN;")
            cur.execute("CREATE TEMP TABLE IF NOT EXISTS _nebula_write_probe (ts TIMESTAMPTZ DEFAULT now());")
            cur.execute("INSERT INTO _nebula_write_probe DEFAULT VALUES;")
            cur.execute("ROLLBACK;")
        return True
    except Exception as e:
        log.error("ACT", "Writable verification failed", error=str(e))
        return False
    finally:
        if conn:
            conn.close()


def get_primary_status(db_url: str, timeout: float = 5.0) -> dict:
    """
    Fetches the status of a PostgreSQL instance to check if it's reachable and whether
    it is in recovery mode. Also fetches its replication lag.
    
    Returns a dict with 'connected', 'in_recovery', and 'replication_lag'.
    If the connection fails, returns 'connected': False and None for the others.
    """
    status: Dict[str, Any] = {
        "connected": False,
        "in_recovery": None,
        "replication_lag": None
    }
    
    conn = None
    try:
        conn = psycopg2.connect(db_url, options=f"-c statement_timeout={int(timeout * 1000)}")
        conn.autocommit = True
        status["connected"] = True
        
        with conn.cursor() as cur:
            cur.execute("SELECT pg_is_in_recovery();")
            row = cur.fetchone()
            status["in_recovery"] = row[0] if row else None
            
        status["replication_lag"] = get_replication_lag(db_url, timeout)
    except Exception as e:
        log.error("OBSERVE", "Failed to get primary status/connect", error=str(e))
    finally:
        if conn:
            conn.close()
            
    return status
