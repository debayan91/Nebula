from dotenv import load_dotenv
import os, webbrowser

load_dotenv()
aws_base = os.getenv("PRIMARY_HEALTH_URL", "").replace("/health", "").rstrip("/")
azure_base = "http://4.193.207.72:8080"
url = f"file://{os.path.abspath('db_status.html')}?aws={aws_base}&azure={azure_base}"
webbrowser.open(url)
print(f"Opened: {url}")
