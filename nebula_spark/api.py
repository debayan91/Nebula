import os
import json
import time
import math
import threading
import urllib.parse
from http.server import HTTPServer, BaseHTTPRequestHandler
import requests
from datetime import datetime, timezone

from nebula_spark import config
from nebula_spark.sensor import check_health, check_secondary_health
from nebula_spark.state import state

data_lock = threading.Lock()
current_data = {
    "last_check": None,
    "secondary_check": None,
    "buffer": None,
    "rtt_stats": {"meanrttms": None, "stdrttms": None, "windowsize": 0},
    "adaptive_timeout": config.HEALTH_CHECK_TIMEOUT,
    "check_interval": config.CHECK_INTERVAL_SECONDS,
    "last_rto": None,
    "last_rpo": None,
    "writes_recovered": None
}
new_logs = []
log_seq = 0
rtt_window = []

def append_log(phase, message):
    global log_seq, new_logs
    with data_lock:
        log_seq += 1
        new_logs.append({
            "seq": log_seq,
            "timestamp": datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z'),
            "phase": phase,
            "message": message
        })
        if len(new_logs) > 1000:
            new_logs = new_logs[-1000:]

def background_loop():
    while True:
        try:
            # 1. Primary check
            primary = check_health(config.PRIMARY_HEALTH_URL, config.PRIMARY_DB_URL, timeout=config.HEALTH_CHECK_TIMEOUT)
            
            # 2. Secondary check
            sec_url = f"http://{config.AZURE_PUBLIC_IP}:8080/health"
            secondary = check_secondary_health(sec_url, config.SECONDARY_DB_URL, timeout=config.HEALTH_CHECK_TIMEOUT)
            
            # 3. Buffer check
            buffer_data = None
            try:
                buf_url = f"https://{config.CF_DOMAIN}/nebula-status"
                resp = requests.get(buf_url, timeout=4.0)
                if resp.status_code == 200:
                    buffer_data = resp.json()
            except Exception:
                pass
            
            # 4. RTT Window
            dur = primary.get("check_duration_ms")
            if dur is not None:
                rtt_window.append(dur)
                if len(rtt_window) > 10:
                    rtt_window.pop(0)
            
            mean_rtt = None
            std_rtt = None
            if len(rtt_window) > 0:
                mean_rtt = sum(rtt_window) / len(rtt_window)
                if len(rtt_window) > 1:
                    variance = sum((x - mean_rtt) ** 2 for x in rtt_window) / len(rtt_window)
                    std_rtt = math.sqrt(variance)
                else:
                    std_rtt = 0.0

            lag = primary.get('replication_lag_seconds')
            lag_str = f"{lag:.2f}" if lag is not None else "None"
            dur_val = primary.get('total_duration_ms', 0)
            status = primary.get('status', 'down')
            api_ok = primary.get('checks', {}).get('api', False)
            db_ok = primary.get('checks', {}).get('db', False)
            append_log("OBSERVE", f"Health check complete — status={status} api={str(api_ok).lower()} db={str(db_ok).lower()} lag={lag_str}s dur={dur_val:.0f}ms")

            st = state.get()
            last_rto = None
            last_rpo = None
            writes_recovered = None
            if st.get("failovercompletedat"):
                try:
                    if os.path.exists("failover_report.json"):
                        with open("failover_report.json", "r") as f:
                            report = json.load(f)
                            last_rto = report.get("last_rto")
                            last_rpo = report.get("last_rpo")
                            writes_recovered = report.get("writes_recovered")
                except Exception:
                    pass

            with data_lock:
                current_data["last_check"] = primary
                current_data["secondary_check"] = secondary
                current_data["buffer"] = buffer_data
                current_data["rtt_stats"]["meanrttms"] = mean_rtt
                current_data["rtt_stats"]["stdrttms"] = std_rtt
                current_data["rtt_stats"]["windowsize"] = len(rtt_window)
                current_data["last_rto"] = last_rto
                current_data["last_rpo"] = last_rpo
                current_data["writes_recovered"] = writes_recovered

        except Exception as e:
            append_log("SYSTEM", f"API background loop error: {str(e)}")
            
        time.sleep(config.CHECK_INTERVAL_SECONDS)

class Handler(BaseHTTPRequestHandler):
    def send_cors_headers(self):
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')

    def do_OPTIONS(self):
        self.send_response(200, "ok")
        self.send_cors_headers()
        self.end_headers()

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/api/state":
            qs = urllib.parse.parse_qs(parsed.query)
            since_str = qs.get("since", ["0"])[0]
            try:
                since = int(since_str)
            except ValueError:
                since = 0

            with data_lock:
                filtered_logs = [log for log in new_logs if log["seq"] > since]
                current_seq = log_seq
                
                resp = {
                    "state": state.get(),
                    "last_check": current_data["last_check"],
                    "secondary_check": current_data["secondary_check"],
                    "buffer": current_data["buffer"],
                    "rtt_stats": current_data["rtt_stats"],
                    "adaptive_timeout": current_data["adaptive_timeout"],
                    "check_interval": current_data["check_interval"],
                    "last_rto": current_data["last_rto"],
                    "last_rpo": current_data["last_rpo"],
                    "writes_recovered": current_data["writes_recovered"],
                    "new_logs": filtered_logs,
                    "log_seq": current_seq
                }

            self.send_response(200)
            self.send_cors_headers()
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            try:
                self.wfile.write(json.dumps(resp).encode('utf-8'))
            except BrokenPipeError:
                pass
        elif parsed.path == "/db-status":
            import psycopg2
            from concurrent.futures import ThreadPoolExecutor

            def query_db(db_url, cloud_label):
                try:
                    conn = psycopg2.connect(db_url, connect_timeout=3)
                    cur = conn.cursor()
                    cur.execute("SELECT id, message, created_at FROM events ORDER BY id DESC LIMIT 20")
                    rows = cur.fetchall()
                    cur.close()
                    conn.close()
                    events = [
                        {"id": r[0], "message": r[1], "created_at": r[2].isoformat() if r[2] else None}
                        for r in rows
                    ]
                    return {"online": True, "events": events, "count": len(events), "cloud": cloud_label}
                except Exception:
                    return {"online": False, "events": [], "count": 0, "cloud": cloud_label}

            with ThreadPoolExecutor(max_workers=2) as executor:
                primary_future = executor.submit(query_db, config.PRIMARY_DB_URL, "aws")
                secondary_future = executor.submit(query_db, config.SECONDARY_DB_URL, "azure")
                resp = {
                    "primary": primary_future.result(),
                    "secondary": secondary_future.result(),
                }
            self.send_response(200)
            self.send_cors_headers()
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            try:
                self.wfile.write(json.dumps(resp).encode('utf-8'))
            except BrokenPipeError:
                pass
        else:
            self.send_response(404)
            self.send_cors_headers()
            self.end_headers()
            try:
                self.wfile.write(b"Not Found")
            except BrokenPipeError:
                pass

    def log_message(self, format, *args):
        pass

if __name__ == "__main__":
    t = threading.Thread(target=background_loop, daemon=True)
    t.start()
    print("Nebula API running on http://localhost:9000")
    HTTPServer(("localhost", 9000), Handler).serve_forever()
