import os
from typing import Optional
from dotenv import load_dotenv

load_dotenv()

def _get_required(key: str) -> str:
    value = os.getenv(key)
    if value is None:
        raise EnvironmentError(f"Missing required environment variable: {key}")
    return value

# AWS
AWS_ACCESS_KEY_ID: str = _get_required("AWS_ACCESS_KEY_ID")
AWS_SECRET_ACCESS_KEY: str = _get_required("AWS_SECRET_ACCESS_KEY")
AWS_REGION: str = _get_required("AWS_REGION")
AWS_INSTANCE_ID: str = _get_required("AWS_INSTANCE_ID")

AZURE_SUBSCRIPTION_ID = os.environ.get("AZURE_SUBSCRIPTION_ID", "")
AZURE_RESOURCE_GROUP  = os.environ.get("AZURE_RESOURCE_GROUP", "")
AZURE_VM_NAME         = os.environ.get("AZURE_VM_NAME", "")
AZURE_ACCESS_TOKEN    = os.environ.get("AZURE_ACCESS_TOKEN", "")
AZURE_PUBLIC_IP       = os.environ.get("AZURE_PUBLIC_IP", "")

# Cloudflare
CF_API_TOKEN: str = _get_required("CF_API_TOKEN")
CF_ZONE_ID: str = _get_required("CF_ZONE_ID")
CF_RECORD_ID: str = _get_required("CF_RECORD_ID")
CF_DOMAIN: str = _get_required("CF_DOMAIN")

# Database
PRIMARY_DB_URL: str = _get_required("PRIMARY_DB_URL")
SECONDARY_DB_URL: str = _get_required("SECONDARY_DB_URL")

# Application health endpoint
PRIMARY_HEALTH_URL: str = _get_required("PRIMARY_HEALTH_URL")

# Telegram
TELEGRAM_BOT_TOKEN: str = _get_required("TELEGRAM_BOT_TOKEN")
TELEGRAM_CHAT_ID: str = _get_required("TELEGRAM_CHAT_ID")

# Tuning params (all have safe defaults)
FAILURE_THRESHOLD: int = int(os.getenv("FAILURE_THRESHOLD", "3"))
CHECK_INTERVAL_SECONDS: float = float(os.getenv("CHECK_INTERVAL_SECONDS", "5.0"))
HEALTH_CHECK_TIMEOUT: float = float(os.getenv("HEALTH_CHECK_TIMEOUT", "4.0"))
RPO_WARNING_THRESHOLD: float = float(os.getenv("RPO_WARNING_THRESHOLD", "30.0"))
DYNATUNE_ALPHA: float = float(os.getenv("DYNATUNE_ALPHA", "2.0"))
DYNATUNE_BETA: float = float(os.getenv("DYNATUNE_BETA", "4.0"))
WIREGUARD_PRIMARY_IP: str = os.getenv("WIREGUARD_PRIMARY_IP", "10.0.0.1")
WIREGUARD_SECONDARY_IP: str = os.getenv("WIREGUARD_SECONDARY_IP", "10.0.0.2")
STATE_FILE_PATH: str = os.getenv("STATE_FILE_PATH", "nebula_state.json")

NEBULA_REPLAY_URL   = os.environ.get("NEBULA_REPLAY_URL")
NEBULA_REPLAY_TOKEN = os.environ.get("NEBULA_REPLAY_TOKEN")

# VALIDATION: Safe import-time guard against explicitly empty strings
REQUIRED = [
    "PRIMARY_HEALTH_URL", "PRIMARY_DB_URL", "SECONDARY_DB_URL", "AZURE_PUBLIC_IP",
    "AZURE_SUBSCRIPTION_ID", "AZURE_RESOURCE_GROUP", "AZURE_VM_NAME",
    "CF_ZONE_ID", "CF_RECORD_ID", "CF_API_TOKEN", "CF_DOMAIN",
    "AWS_INSTANCE_ID", "AWS_REGION",
    "TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID"
]

missing = [k for k in REQUIRED if not globals().get(k)]
if missing:
    raise RuntimeError(f"Missing required config: {missing}")
