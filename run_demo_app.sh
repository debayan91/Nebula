#!/bin/bash
set -e

echo "Starting Nebula demo application..."
source venv/bin/activate
uvicorn demo_app.main:app --host 0.0.0.0 --port 80
