import subprocess
from nebula_spark.logger import log

def stop_instance(project: str, zone: str, instance_name: str) -> bool:
    """
    Stops the GCP secondary VM using the gcloud CLI.
    Uses --no-wait to execute asynchronously without blocking the sequence.
    Swallows all exceptions and returns False on failure.
    """
    cmd = [
        "gcloud", "compute", "instances", "stop",
        instance_name,
        f"--zone={zone}",
        f"--project={project}",
        "--quiet",
        "--no-wait"
    ]
    
    log.info("ACT", "Issuing gcloud stop command", instance_name=instance_name, zone=zone)
    
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=20
        )
        
        if result.returncode == 0:
            log.info("ACT", "Stop command issued successfully")
            return True
        else:
            log.warn("ACT", "gcloud stop returned non-zero", stderr=result.stderr, returncode=result.returncode)
            return False
            
    except subprocess.TimeoutExpired:
        log.warn("ACT", "gcloud stop timed out after 20s")
        return False
    except FileNotFoundError:
        log.error("ACT", "gcloud CLI not found — is it installed?")
        return False
    except Exception as e:
        log.error("ACT", f"Exception while running gcloud stop: {str(e)}")
        return False
