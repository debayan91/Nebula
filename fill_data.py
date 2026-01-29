import time
import requests
from dotenv import load_dotenv
import os

load_dotenv()
aws_base = os.getenv("PRIMARY_HEALTH_URL", "").replace("/health", "").rstrip("/")

fibs = [1, 1, 2, 3, 5, 8, 13, 21, 34, 55]
total = len(fibs)

for i, val in enumerate(fibs, start=1):
    msg = f"fib_{val}"
    try:
        resp = requests.post(f"{aws_base}/write", params={"msg": msg}, timeout=5)
        data = resp.json()
        event = data.get("event", {})
        event_id = event.get("id", "?")
        created_at = event.get("created_at", "?")
        print(f"[{i}/{total}] Written: {msg}  (id={event_id}, at={created_at})")
    except Exception as e:
        print(f"[{i}/{total}] Error writing {msg}: {e}")

    if i < total:
        time.sleep(2)

print(f"Done. {total} Fibonacci values written to AWS.")
