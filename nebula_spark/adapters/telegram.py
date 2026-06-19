import time
import datetime
import requests
from typing import Optional
from nebula_spark.logger import log

def send(message: str, bot_token: str, chat_id: str) -> bool:
    """
    Sends a message to a Telegram chat.
    Swallows all exceptions silently since a disabled ChatOps notification
    should never block or abort a failover sequence.
    Returns True on success, False on failure.
    """
    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    payload = {
        "chat_id": chat_id,
        "text": message,
        "parse_mode": "Markdown"
    }
    
    try:
        response = requests.post(url, json=payload, timeout=5.0)
        if response.status_code == 200:
            data = response.json()
            if data.get("ok"):
                return True
            else:
                log.warn("SYSTEM", "Telegram API returned ok=false", response=data)
                return False
        else:
            log.warn("SYSTEM", "Telegram API returned non-200 status", status_code=response.status_code, text=response.text)
            return False
    except Exception as e:
        log.warn("SYSTEM", "Failed to send Telegram message", error=str(e))
        return False

def _v2(text: str) -> str:
    for c in ['_', '[', ']', '(', ')', '~', '>', '#', '+', '-', '=', '|', '{', '}', '.', '!']:
        text = text.replace(c, f"\\{c}")
    return text

def failover_started_msg(primary_cloud: str, consecutive_failures: int, rpo_seconds: Optional[float]) -> str:
    now = datetime.datetime.now(datetime.timezone.utc)
    incident_id = f"inc-{int(time.time())}"
    time_str = now.isoformat()
    rpo_str = f"{rpo_seconds:.1f}s" if rpo_seconds is not None else "unknown"
    
    raw = f"""NEBULA SPARK --- FAILOVER INITIATED

Incident ID: `{incident_id}`
Time: `{time_str}`

*TRIGGER*
Primary Cloud: `{primary_cloud}`
Consecutive Failures: `{consecutive_failures}`
Detection Method: Sensor threshold breach

*EXPOSURE WINDOW*
Replication Lag: `{rpo_str}`
Estimated RPO Exposure: `{rpo_str}`
Write Buffer: ACTIVE — requests being captured to KV

*STATUS*
Failover sequence initiated
Monitoring suspended pending completion"""
    
    return _v2(raw)

def failover_complete_msg(duration_seconds: float, new_ip: str, domain: str) -> str:
    now = datetime.datetime.now(datetime.timezone.utc)
    incident_id = f"inc-{int(time.time())}"
    time_str = now.isoformat()
    
    raw = f"""NEBULA SPARK --- FAILOVER COMPLETE

Incident ID: `{incident_id}`
Time: `{time_str}`

*OUTCOME*
Result: SUCCESS
New Primary: azure
New Origin IP: `{new_ip}`
Domain: `{domain}`

*TIMING*
Total RTO: `{duration_seconds:.1f}s`

*SEQUENCE COMPLETED*
[1] State lock acquired
[2] RPO exposure assessed
[3] PostgreSQL replica promoted
[4] Cloudflare DNS updated
[5] AWS instance isolated
[6] Secondary health verified
[7] State marked failedover
[7.5] Buffered writes replayed

*SYSTEM STATUS*
Write buffer: FLUSHED
Replication: RECONFIGURING
Next action: Monitor Azure primary"""
    
    return _v2(raw)

def rpo_warning_msg(lag_seconds: float, threshold: float) -> str:
    now = datetime.datetime.now(datetime.timezone.utc)
    time_str = now.isoformat()
    margin = lag_seconds - threshold
    
    raw = f"""NEBULA SPARK --- RPO BREACH WARNING

Time: `{time_str}`

*REPLICATION LAG*
Current Lag: `{lag_seconds:.1f}s`
Configured Threshold: `{threshold:.1f}s`
Breach Margin: `+{margin:.1f}s`

*RISK ASSESSMENT*
Data at risk: ~{lag_seconds:.0f} seconds of uncommitted writes
Failover proceeding — RPO SLA will be violated
Recommendation: Investigate replication pipeline post-recovery"""

    return _v2(raw)
