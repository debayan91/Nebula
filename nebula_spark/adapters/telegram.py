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

def failover_started_msg(primary_cloud: str, consecutive_failures: int, rpo_seconds: Optional[float]) -> str:
    rpo_str = f"{rpo_seconds:.1f}s" if rpo_seconds is not None else "Unknown"
    return (
        f"⚠️ *Nebula Alert*\n"
        f"Primary failure confirmed on *{primary_cloud}*\n"
        f"Consecutive failures: {consecutive_failures}\n"
        f"RPO exposure: {rpo_str}\n"
        f"Initiating failover sequence..."
    )

def failover_complete_msg(duration_seconds: float, new_ip: str, domain: str) -> str:
    return (
        f"✅ *Nebula Recovery*\n"
        f"Failover complete in *{duration_seconds:.0f}s*\n"
        f"Traffic routed to: {new_ip}\n"
        f"Domain: {domain}\n"
        f"System status: *operational*"
    )

def rpo_warning_msg(lag_seconds: float, threshold: float) -> str:
    return (
        f"⚠️ *RPO Warning*\n"
        f"Replication lag: *{lag_seconds:.1f}s*\n"
        f"Threshold: {threshold:.0f}s\n"
        f"Proceeding with failover — data loss possible"
    )
