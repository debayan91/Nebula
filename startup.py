import os
import sys
import time
import socket
import re
import boto3
import requests
import paramiko
from dotenv import load_dotenv

# Load env vars at the very top
load_dotenv()

required_vars = [
    "AWS_INSTANCE_ID",
    "AWS_REGION",
    "AWS_ACCESS_KEY_ID",
    "AWS_SECRET_ACCESS_KEY",
    "CF_ZONE_ID",
    "CF_RECORD_ID",
    "CF_DOMAIN",
    "CF_API_TOKEN"
]


for var in required_vars:
    if not os.environ.get(var):
        print(f"Error: Missing required environment variable {var}")
        sys.exit(1)

aws_instance_id = os.environ["AWS_INSTANCE_ID"]
aws_region = os.environ["AWS_REGION"]
cf_zone_id = os.environ["CF_ZONE_ID"]
cf_record_id = os.environ["CF_RECORD_ID"]
cf_domain = os.environ["CF_DOMAIN"]
cf_token = os.environ["CF_API_TOKEN"]
ssh_key_path = os.environ.get("SSH_KEY_PATH", "~/.ssh/id_rsa")
ssh_key_path = os.path.expanduser(ssh_key_path)

# STEP 1
print(f"[1/6] Starting EC2 instance {aws_instance_id}...")
try:
    ec2 = boto3.client('ec2', region_name=aws_region)
    resp = ec2.describe_instances(InstanceIds=[aws_instance_id])
    state = resp['Reservations'][0]['Instances'][0]['State']['Name']
    
    if state != 'running':
        ec2.start_instances(InstanceIds=[aws_instance_id])
except Exception as e:
    print(f"Failed to start EC2 instance: {e}")
    sys.exit(1)

# STEP 2
print("[2/6] Instance running. Fetching public IP...")
start_time = time.time()
public_ip = None

while True:
    if time.time() - start_time > 120:
        print("Error: Timed out waiting for instance to be running")
        sys.exit(1)
        
    try:
        resp = ec2.describe_instances(InstanceIds=[aws_instance_id])
        instance = resp['Reservations'][0]['Instances'][0]
        state = instance['State']['Name']
        
        if state == 'running':
            public_ip = instance.get('PublicIpAddress')
            if public_ip:
                break
    except Exception as e:
        print(f"Failed during polling: {e}")
        sys.exit(1)
        
    time.sleep(5)

# STEP 3
print(f"[3/6] Public IP: {public_ip}")

# STEP 4
try:
    with open(".env", "r") as f:
        env_content = f.read()

    # Replace or append AWS_PUBLIC_IP
    if re.search(r"^AWS_PUBLIC_IP=.*$", env_content, flags=re.MULTILINE):
        env_content = re.sub(r"^AWS_PUBLIC_IP=.*$", f"AWS_PUBLIC_IP={public_ip}", env_content, flags=re.MULTILINE)
    else:
        if env_content and not env_content.endswith("\n"):
            env_content += "\n"
        env_content += f"AWS_PUBLIC_IP={public_ip}\n"

    # Auto-update PRIMARY_HEALTH_URL and PRIMARY_DB_URL
    env_content = re.sub(r"^(PRIMARY_HEALTH_URL=.*?)(\d{1,3}(?:\.\d{1,3}){3})(.*)$", r"\g<1>" + public_ip + r"\g<3>", env_content, flags=re.MULTILINE)
    env_content = re.sub(r"^(PRIMARY_DB_URL=.*?)(\d{1,3}(?:\.\d{1,3}){3})(.*)$", r"\g<1>" + public_ip + r"\g<3>", env_content, flags=re.MULTILINE)

    with open(".env", "w") as f:
        f.write(env_content)

    os.environ["AWS_PUBLIC_IP"] = public_ip
    
    match_health = re.search(r"^PRIMARY_HEALTH_URL=(.*)$", env_content, flags=re.MULTILINE)
    if match_health:
        os.environ["PRIMARY_HEALTH_URL"] = match_health.group(1)
        
    match_db = re.search(r"^PRIMARY_DB_URL=(.*)$", env_content, flags=re.MULTILINE)
    if match_db:
        os.environ["PRIMARY_DB_URL"] = match_db.group(1)

    print("[4/6] Updated .env with new IP, PRIMARY_HEALTH_URL, PRIMARY_DB_URL")
except Exception as e:
    print(f"Failed to update .env file: {e}")
    sys.exit(1)

# STEP 5
try:
    url = f"https://api.cloudflare.com/client/v4/zones/{cf_zone_id}/dns_records/{cf_record_id}"
    headers = {
        "Authorization": f"Bearer {cf_token}",
        "Content-Type": "application/json"
    }
    payload = {
        "type": "A",
        "name": cf_domain,
        "content": public_ip,
        "proxied": True
    }
    
    r = requests.patch(url, headers=headers, json=payload)
    if r.status_code != 200:
        print(f"Failed to update Cloudflare DNS. Response body:\n{r.text}")
        sys.exit(1)
        
    print(f"[5/6] Cloudflare DNS updated → {public_ip}")
except Exception as e:
    print(f"Failed during Cloudflare update: {e}")
    sys.exit(1)

# STEP 6
start_ssh_time = time.time()
ssh_ready = False

while True:
    if time.time() - start_ssh_time > 90:
        print("Error: Timed out waiting for SSH port 22")
        sys.exit(1)
        
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(2)
        result = sock.connect_ex((public_ip, 22))
        sock.close()
        
        if result == 0:
            ssh_ready = True
            break
    except Exception:
        pass
        
    time.sleep(5)

try:
    ssh = paramiko.SSHClient()
    ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    ssh.connect(hostname=public_ip, username='ubuntu', key_filename=ssh_key_path)
    
    stdin, stdout, stderr = ssh.exec_command("sudo systemctl start postgresql && sudo systemctl enable nebula-app.service && sudo systemctl start nebula-app.service")
    
    # Wait a moment for command execution to initialize
    time.sleep(1)
    ssh.close()
    print("[6/6] app.py started on remote instance")
except Exception as e:
    print(f"Failed to execute command via SSH: {e}")
    sys.exit(1)

print(f"Done. System is live at https://{cf_domain}")
