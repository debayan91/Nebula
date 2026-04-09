import time
from urllib.parse import urlparse, urlunparse

from nebula_spark.logger import log
from nebula_spark.state import state
from nebula_spark import config
from nebula_spark import sensor
from nebula_spark.adapters import db, aws, cloudflare, telegram, secondary

def _build_secondary_health_url(primary_url: str, secondary_ip: str) -> str:
    """
    Replaces the hostname in primary_url with secondary_ip.
    """
    parsed = urlparse(primary_url)
    if ":" in parsed.netloc:
        port = parsed.netloc.split(":", 1)[1]
        new_netloc = f"{secondary_ip}:{port}"
    else:
        new_netloc = secondary_ip
        
    new_parsed = parsed._replace(netloc=new_netloc)
    return urlunparse(new_parsed)


def execute_failover(sensor_output: dict) -> bool:
    """
    Executes the failover sequence in 7 strict steps.
    Returns True if failover completed successfully, False if aborted.
    """
    start_time = time.monotonic()
    
    # STEP 1 — STATE LOCK (FATAL)
    try:
        log.info("ACT", "Failover lock acquired. Sequence initiated.")
        state.set_failover_in_progress(True)
        state.set_status("failing_over")
        
        telegram.send(
            telegram.failover_started_msg(
                primary_cloud="aws",
                consecutive_failures=state.get().get("consecutive_failures", 0),
                rpo_seconds=sensor_output.get("replication_lag_seconds")
            ),
            bot_token=config.TELEGRAM_BOT_TOKEN,
            chat_id=config.TELEGRAM_CHAT_ID
        )
    except Exception as e:
        log.error("ACT", "Step 1 (State Lock) failed", error=str(e))
        return False
        
    # STEP 2 — RPO WARNING CHECK (NON-FATAL)
    try:
        lag = sensor_output.get("replication_lag_seconds")
        if lag is not None and lag > config.RPO_WARNING_THRESHOLD:
            log.warn("ORIENT", "RPO breach likely", lag_seconds=lag, threshold=config.RPO_WARNING_THRESHOLD)
            telegram.send(
                telegram.rpo_warning_msg(lag, config.RPO_WARNING_THRESHOLD),
                bot_token=config.TELEGRAM_BOT_TOKEN,
                chat_id=config.TELEGRAM_CHAT_ID
            )
    except Exception as e:
        log.warn("ORIENT", "Step 2 (RPO Check) failed", error=str(e))

    # STEP 3 — DATABASE PROMOTION (FATAL)
    try:
        log.info("ACT", "Promoting Azure PostgreSQL replica to primary")
        db.promote_replica(config.SECONDARY_DB_URL, timeout=30.0)
        log.info("ACT", "PostgreSQL promotion successful")
    except Exception as e:
        log.error("ACT", "Database promotion failed — aborting failover", error=str(e))
        state.set_failover_in_progress(False)
        state.set_status("healthy")
        return False

    # STEP 4 — DNS SWITCH (FATAL)
    try:
        log.info("ACT", "Updating Cloudflare DNS to Azure IP")
        cloudflare.update_dns(
            zone_id=config.CF_ZONE_ID,
            record_id=config.CF_RECORD_ID,
            new_ip=config.AZURE_PUBLIC_IP,
            api_token=config.CF_API_TOKEN,
            domain=config.CF_DOMAIN
        )
        log.info("ACT", "DNS updated", domain=config.CF_DOMAIN, new_ip=config.AZURE_PUBLIC_IP)
    except Exception as e:
        log.error("ACT", "DNS update failed — aborting failover", error=str(e))
        state.set_failover_in_progress(False)
        state.set_status("healthy")
        return False

    # STEP 5 — AWS ISOLATION (NON-FATAL)
    try:
        log.info("ACT", "Isolating AWS primary instance")
        success = aws.stop_instance(config.AWS_INSTANCE_ID, config.AWS_REGION)
        if success:
            log.info("ACT", "AWS instance isolation issued")
        else:
            log.warn("ACT", "AWS isolation failed — split-brain risk elevated")
            
    except Exception as e:
        log.warn("ACT", "AWS isolation failed — split-brain risk elevated", error=str(e))

    # STEP 6 — POST-FAILOVER VERIFICATION (NON-FATAL)
    try:
        secondary_health_url = _build_secondary_health_url(config.PRIMARY_HEALTH_URL, config.AZURE_PUBLIC_IP)
        sec_health = sensor.check_secondary_health(secondary_health_url, config.SECONDARY_DB_URL)
        
        is_writable = db.verify_writable(config.SECONDARY_DB_URL)
        
        log.info("OBSERVE", "Post-failover verification", status=sec_health.get("status"), writable=is_writable)
        
        if sec_health.get("status") != "healthy" or not is_writable:
            log.warn("OBSERVE", "Secondary verification incomplete — monitor manually")
    except Exception as e:
        log.warn("OBSERVE", "Step 6 (Verification) failed", error=str(e))

    # STEP 7 — STATE UPDATE (FATAL)
    try:
        state.mark_failover_complete()
        log.info("ACT", "Failover complete. Primary is now Azure.")

        # STEP 7.5 — BUFFER REPLAY (NON-FATAL)
        if config.NEBULA_REPLAY_URL and config.NEBULA_REPLAY_TOKEN:
            try:
                import requests as _requests
                replay_resp = _requests.post(
                    config.NEBULA_REPLAY_URL,
                    headers={"X-Nebula-Token": config.NEBULA_REPLAY_TOKEN},
                    timeout=30
                )
                replay_data = replay_resp.json()
                replayed_count = replay_data.get("replayed", 0)
                log.info("ACT", "Buffered writes replayed", count=replayed_count)
            except Exception as exc:
                log.warn("ACT", "Buffered write replay failed — manual drain may be needed", error=str(exc))
        else:
            log.warn("ACT", "NEBULA_REPLAY_URL or NEBULA_REPLAY_TOKEN not set — skipping buffer replay")

        total_duration_seconds = time.monotonic() - start_time
        
        telegram.send(
            telegram.failover_complete_msg(
                duration_seconds=total_duration_seconds,
                new_ip=config.AZURE_PUBLIC_IP,
                domain=config.CF_DOMAIN
            ),
            bot_token=config.TELEGRAM_BOT_TOKEN,
            chat_id=config.TELEGRAM_CHAT_ID
        )
    except Exception as e:
        log.error("ACT", "State write failed but failover did complete.", error=str(e))
        return True

    return True
