import os
import sys
import paramiko
from dotenv import load_dotenv

load_dotenv()

# Parse primary IP from PRIMARY_HEALTH_URL (e.g. http://18.61.27.155:8080/health)
primary_health_url = os.environ.get("PRIMARY_HEALTH_URL", "")
try:
    primary_ip = primary_health_url.split("//")[1].split(":")[0]
    if not primary_ip:
        raise ValueError
except (IndexError, ValueError):
    print(f"Error: Could not parse IP from PRIMARY_HEALTH_URL={primary_health_url!r}")
    sys.exit(1)

ssh_key_path = os.environ.get("SSH_KEY_PATH", "~/.ssh/id_rsa")
ssh_key_path = os.path.expanduser(ssh_key_path)

ssh = paramiko.SSHClient()
ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
try:
    ssh.connect(hostname=primary_ip, username="ubuntu", key_filename=ssh_key_path)
except Exception as e:
    print(f"Failed to connect to {primary_ip}: {e}")
    sys.exit(1)

steps = [
    ("[1/3] Stopping PostgreSQL...",        "sudo systemctl stop postgresql"),
    ("[2/3] Stopping demo app...",          "sudo systemctl stop nebula-app.service"),
    ("[3/3] Disabling demo app service...", "sudo systemctl disable nebula-app.service"),
]

for msg, cmd in steps:
    print(msg)
    try:
        stdin, stdout, stderr = ssh.exec_command(cmd)
        stdout.channel.recv_exit_status()
    except Exception as e:
        print(f"  Warning: command error: {e}")

ssh.close()
print("Done. AWS is down.")
