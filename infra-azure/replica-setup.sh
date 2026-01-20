#!/bin/bash
set -e

AWS_IP="16.112.189.64"
REPL_PASSWORD="YourReplPass456"

echo "==> Installing PostgreSQL and Python..."
sudo apt update && sudo apt install -y postgresql postgresql-contrib python3-pip python3-venv

echo "==> Stopping PostgreSQL before clone..."
sudo systemctl stop postgresql

echo "==> Cloning from AWS primary..."
sudo -u postgres rm -rf /var/lib/postgresql/14/main
sudo -u postgres bash -c "PGPASSWORD='$REPL_PASSWORD' pg_basebackup \
  -h $AWS_IP -U replicator \
  -D /var/lib/postgresql/14/main -P -Xs -R"

echo "==> Starting PostgreSQL..."
sudo systemctl start postgresql
sudo systemctl enable postgresql

echo "==> Verifying replication..."
sudo -u postgres psql -c "SELECT pg_is_in_recovery();"
sudo -u postgres psql -c "SELECT EXTRACT(EPOCH FROM (now() - pg_last_xact_replay_timestamp())) AS lag_seconds;"

echo "==> Deploying Flask app..."
mkdir -p ~/nebula-app && cd ~/nebula-app
python3 -m venv venv && source venv/bin/activate
pip install flask

cat > ~/nebula-app/app.py << 'PYEOF'
from flask import Flask, jsonify
app = Flask(__name__)

@app.route("/health")
def health():
    return jsonify({"status": "ok", "source": "azure-secondary"}), 200

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8080)
PYEOF

cat > /tmp/nebula-app.service << 'SVCEOF'
[Unit]
Description=Nebula Spark Demo App
After=network.target

[Service]
User=azureuser
WorkingDirectory=/home/azureuser/nebula-app
ExecStart=/home/azureuser/nebula-app/venv/bin/python app.py
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
SVCEOF

sudo mv /tmp/nebula-app.service /etc/systemd/system/nebula-app.service
sudo systemctl daemon-reload
sudo systemctl enable nebula-app
sudo systemctl start nebula-app

echo "==> Verifying Flask..."
curl http://localhost:8080/health
echo ""
echo "==> ALL DONE."
