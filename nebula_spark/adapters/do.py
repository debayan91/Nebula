import requests
from nebula_spark.logger import log

def stop_instance(droplet_id: str, api_token: str) -> bool:
    url = f"https://api.digitalocean.com/v2/droplets/{droplet_id}/actions"
    payload = {"type": "shutdown"}
    headers = {
        "Authorization": f"Bearer {api_token}"
    }

    try:
        response = requests.post(url, json=payload, headers=headers, timeout=20)
        if response.status_code == 201:
            log.info("ACT", "DigitalOcean Droplet shutdown requested successfully.")
            return True
        elif response.status_code == 422:
            log.warn("ACT", "DigitalOcean Droplet already off or cannot be shutdown gracefully.")
            return True
        else:
            log.error("ACT", f"DigitalOcean API returned error {response.status_code}", response_body=response.text)
            return False
    except requests.Timeout:
        log.error("ACT", "DigitalOcean API stop request timed out after 20s")
        return False
    except Exception as e:
        log.error("ACT", f"Exception while stopping DO droplet: {str(e)}")
        return False
