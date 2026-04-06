import requests
from nebula_spark.logger import log

def stop_instance(subscription_id: str, resource_group: str,
                  vm_name: str, access_token: str) -> bool:
    url = f"https://management.azure.com/subscriptions/{subscription_id}/resourceGroups/{resource_group}/providers/Microsoft.Compute/virtualMachines/{vm_name}/deallocate?api-version=2023-03-01"
    headers = {
        "Authorization": f"Bearer {access_token}"
    }

    try:
        response = requests.post(url, headers=headers, timeout=30)
        if response.status_code == 202:
            log.info("ACT", "Deallocate accepted")
            return True
        elif response.status_code == 200:
            log.info("ACT", "Deallocate complete")
            return True
        else:
            log.error("ACT", f"Azure API returned error {response.status_code}", response_body=response.text)
            return False
    except requests.Timeout:
        log.error("ACT", "Azure API stop request timed out after 30s")
        return False
    except Exception as e:
        log.error("ACT", f"Exception while stopping Azure VM: {str(e)}")
        return False
