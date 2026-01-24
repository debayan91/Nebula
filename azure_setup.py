import os
import sys
import time
from dotenv import load_dotenv
import paramiko
from scp import SCPClient

print("[1/6] Environment loaded")
load_dotenv()

required_vars = ["AZURE_PUBLIC_IP", "AWS_PUBLIC_IP", "REPLICATOR_PASSWORD"]
for var in required_vars:
    if not os.environ.get(var):
        print(f"Error: Missing required environment variable {var}")
        sys.exit(1)

azure_public_ip = os.environ["AZURE_PUBLIC_IP"]
aws_public_ip = os.environ["AWS_PUBLIC_IP"]
replicator_password = os.environ["REPLICATOR_PASSWORD"]
azure_ssh_key_path = os.environ.get("AZURE_SSH_KEY_PATH", "~/.ssh/id_rsa")
azure_ssh_key_path = os.path.expanduser(azure_ssh_key_path)

# Initialize SSH
ssh = paramiko.SSHClient()
ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
try:
    ssh.connect(hostname=azure_public_ip, username="azureuser", key_filename=azure_ssh_key_path)
except Exception as e:
    print(f"Failed to connect to Azure VM: {e}")
    sys.exit(1)

# STEP 2
try:
    with SCPClient(ssh.get_transport()) as scp:
        scp.put(".env", "/home/azureuser/.env")
    print("[2/6] Copied .env to Azure")
except Exception as e:
    print(f"Failed to SCP .env to Azure: {e}")
    sys.exit(1)

# STEP 3
try:
    stdin, stdout, stderr = ssh.exec_command("sudo systemctl stop postgresql")
    exit_status = stdout.channel.recv_exit_status()
    if exit_status != 0:
        print(f"Failed to stop postgresql. Error:\n{stderr.read().decode('utf-8')}")
        sys.exit(1)
    print("[3/6] PostgreSQL stopped")
except Exception as e:
    print(f"Error executing stop command: {e}")
    sys.exit(1)

# STEP 4
try:
    cmds = [
        "sudo rm -rf /var/lib/postgresql/14/main",
        "sudo mkdir -p /var/lib/postgresql/14/main",
        "sudo chown postgres:postgres /var/lib/postgresql/14/main",
        "sudo chmod 700 /var/lib/postgresql/14/main"
    ]
    for cmd in cmds:
        stdin, stdout, stderr = ssh.exec_command(cmd)
        if stdout.channel.recv_exit_status() != 0:
            print(f"Failed to execute command '{cmd}'. Error:\n{stderr.read().decode('utf-8')}")
            sys.exit(1)
    print("[4/6] Data directory reset")
except Exception as e:
    print(f"Error resetting data directory: {e}")
    sys.exit(1)

# STEP 5
try:
    cmd = f"sudo -u postgres sh -c \"PGPASSWORD='{replicator_password}' pg_basebackup -h {aws_public_ip} -U replicator -D /var/lib/postgresql/14/main -P -Xs -R\""
    stdin, stdout, stderr = ssh.exec_command(cmd, get_pty=True)
    
    # Stream stdout
    for line in iter(stdout.readline, ""):
        print(line, end="")
    
    exit_status = stdout.channel.recv_exit_status()
    if exit_status != 0:
        print(f"Failed to run pg_basebackup. Error:\n{stderr.read().decode('utf-8')}")
        sys.exit(1)
    print("[5/6] Base backup complete")
except Exception as e:
    print(f"Error during pg_basebackup: {e}")
    sys.exit(1)

# STEP 6
try:
    stdin, stdout, stderr = ssh.exec_command("sudo systemctl start postgresql")
    if stdout.channel.recv_exit_status() != 0:
        print(f"Failed to start postgresql. Error:\n{stderr.read().decode('utf-8')}")
        sys.exit(1)
        
    time.sleep(3)
    
    stdin, stdout, stderr = ssh.exec_command("sudo -u postgres psql -t -c \"SELECT pg_is_in_recovery();\"")
    out = stdout.read().decode('utf-8').strip()
    
    if out != "t":
        print(f"Verification failed. pg_is_in_recovery returned:\n{out}")
        sys.exit(1)
        
    print("[6/6] Azure is in recovery mode — replication active")
except Exception as e:
    print(f"Error verifying replication: {e}")
    sys.exit(1)
finally:
    ssh.close()

print("Done. Azure replica is live.")
