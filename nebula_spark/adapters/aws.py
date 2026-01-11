import boto3
from botocore.exceptions import ClientError
from nebula_spark.logger import log

def stop_instance(instance_id: str, region: str) -> bool:
    """
    Stops the AWS EC2 primary instance after failover to prevent split-brain.
    If the instance is already stopped or terminated, logs and skips.
    Swallows all exceptions and returns False so the actuator does not abort.
    """
    try:
        ec2 = boto3.client('ec2', region_name=region)
        response = ec2.describe_instances(InstanceIds=[instance_id])
        
        reservations = response.get('Reservations', [])
        if not reservations:
            log.warn("ACT", "Instance not found — may already be terminated")
            return True
            
        instances = reservations[0].get('Instances', [])
        if not instances:
            log.warn("ACT", "Instance not found — may already be terminated")
            return True
            
        state = instances[0]['State']['Name']
        
        if state in ("stopped", "stopping", "terminated"):
            log.info("ACT", "Instance already inactive, skipping stop", state=state)
            return True
            
        if state in ("running", "pending"):
            ec2.stop_instances(InstanceIds=[instance_id])
            log.info("ACT", "Stopping instance", instance_id=instance_id, previous_state=state)
            return True
            
        # Catch-all for any other weird states like 'shutting-down'
        log.info("ACT", "Instance not in a running state, skipping stop", state=state)
        return True
        
    except IndexError:
        log.warn("ACT", "Instance not found — may already be terminated")
        return True
    except ClientError as e:
        if e.response.get('Error', {}).get('Code') == 'InvalidInstanceID.NotFound':
            log.warn("ACT", "Instance not found — may already be terminated")
            return True
        log.error("ACT", f"ClientError while stopping instance: {str(e)}")
        return False
    except Exception as e:
        log.error("ACT", f"Exception while stopping instance: {str(e)}")
        return False
