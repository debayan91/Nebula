import requests
from nebula_spark.logger import log

def update_dns(zone_id: str, record_id: str, new_ip: str, api_token: str, domain: str) -> dict:
    """
    Updates the DNS A record for the specified domain to point to the new IP.
    This raises on failure since DNS routing is a fatal step in failover.
    """
    url = f"https://api.cloudflare.com/client/v4/zones/{zone_id}/dns_records/{record_id}"
    headers = {
        "Authorization": f"Bearer {api_token}",
        "Content-Type": "application/json"
    }
    payload = {
        "type": "A",
        "name": domain,
        "content": new_ip,
        "ttl": 1,
        "proxied": True
    }
    
    log.info("ACT", "Updating Cloudflare DNS", domain=domain, new_ip=new_ip)
    
    response = requests.patch(url, headers=headers, json=payload, timeout=10.0)
    
    if response.status_code != 200:
        log.error("ACT", f"Cloudflare API returned {response.status_code}: {response.text}")
        raise RuntimeError(f"Cloudflare API returned {response.status_code}: {response.text}")
        
    data = response.json()
    if not data.get("success"):
        errors = data.get("errors", [])
        log.error("ACT", f"Cloudflare update failed: {errors}")
        raise RuntimeError(f"Cloudflare update failed: {errors}")
        
    log.info("ACT", "Cloudflare DNS update successful", domain=domain, new_ip=new_ip)
    return data
