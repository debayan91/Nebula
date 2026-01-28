import os
from contextlib import asynccontextmanager
from fastapi import FastAPI, status
from fastapi.responses import JSONResponse

from demo_app.database import (
    init_db,
    init_schema,
    get_conn,
    release_conn,
    insert_event,
    get_recent_events
)

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Application startup
    init_db()
    init_schema()
    yield
    # Application shutdown (optional pool closing goes here)

app = FastAPI(lifespan=lifespan)

from fastapi.middleware.cors import CORSMiddleware
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

def _get_cloud_label() -> str:
    return os.environ.get("CLOUD_LABEL", "unknown")

@app.get("/health")
def health_endpoint():
    conn = None
    try:
        conn = get_conn()
        with conn.cursor() as cur:
            # Set a 3 second statement timeout for the health check
            cur.execute("SET statement_timeout = 3000")
            cur.execute("SELECT 1 FROM events LIMIT 1")
            cur.fetchone()
            
        return {
            "status": "ok",
            "db": "connected",
            "cloud": _get_cloud_label()
        }
    except Exception as e:
        return JSONResponse(
            status_code=503,
            content={
                "status": "degraded",
                "db": "unreachable",
                "cloud": _get_cloud_label()
            }
        )
    finally:
        if conn:
            try:
                conn.rollback()
            except:
                pass
            release_conn(conn)

@app.post("/write", status_code=status.HTTP_201_CREATED)
def write_event(msg: str = "ping"):
    try:
        event = insert_event(msg)
        return {
            "written": True,
            "event": event
        }
    except Exception as e:
        return JSONResponse(
            status_code=503,
            content={"status": "error", "detail": str(e)}
        )

@app.get("/reads")
def read_events():
    try:
        events = get_recent_events(10)
        return {
            "events": events,
            "count": len(events),
            "cloud": _get_cloud_label()
        }
    except Exception as e:
        return JSONResponse(
            status_code=503,
            content={"status": "error", "detail": str(e)}
        )

@app.get("/")
def root_endpoint():
    return {
        "service": "nebula-demo",
        "version": "1.0.0",
        "cloud": _get_cloud_label()
    }
