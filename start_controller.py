import os
import sys
import runpy
import subprocess
import webbrowser
import time
from dotenv import load_dotenv

load_dotenv(override=True)

state_file = "nebula_state.json"
if os.path.exists(state_file):
    os.remove(state_file)
    print("Cleared previous state")

print("Starting local API server...")
# Launch the API server in the background
api_process = subprocess.Popen([sys.executable, "-m", "nebula_spark.api"])

# Give it a moment to boot
time.sleep(1)

dashboard_path = os.path.abspath("nebula-frontend/dashboard.html")
print("Opening dashboard in browser...")
webbrowser.open(f"file://{dashboard_path}")

print("Starting main controller loop...")
try:
    runpy.run_module("nebula_spark.main", run_name="__main__")
except KeyboardInterrupt:
    print("Shutting down API server...")
    api_process.terminate()
    sys.exit(0)

print("Controller loop ended. API server still running at localhost:9000")
print("Press Ctrl+C to shut down.")
api_process.join()
