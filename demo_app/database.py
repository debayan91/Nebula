import os
import psycopg2
from psycopg2.pool import SimpleConnectionPool

# Module-level connection pool
pool = None

def init_db():
    global pool
    db_url = os.environ.get("APP_DB_URL")
    if not db_url:
        raise EnvironmentError("APP_DB_URL environment variable is missing")
    
    if pool is None:
        pool = SimpleConnectionPool(
            minconn=1,
            maxconn=5,
            dsn=db_url
        )

def get_conn():
    if pool is None:
        raise RuntimeError("Database pool not initialized. Call init_db() first.")
    return pool.getconn()

def release_conn(conn):
    if pool is not None:
        pool.putconn(conn)

def init_schema():
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("""
                CREATE TABLE IF NOT EXISTS events (
                    id SERIAL PRIMARY KEY,
                    message TEXT NOT NULL,
                    created_at TIMESTAMPTZ DEFAULT now()
                )
            """)
        conn.commit()
    except Exception as e:
        conn.rollback()
        raise e
    finally:
        release_conn(conn)

def insert_event(message: str) -> dict:
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO events (message) VALUES (%s) RETURNING id, message, created_at",
                (message,)
            )
            row = cur.fetchone()
        conn.commit()
        return {
            "id": row[0],
            "message": row[1],
            "created_at": row[2].isoformat() if row[2] else None
        }
    except Exception as e:
        conn.rollback()
        raise e
    finally:
        release_conn(conn)

def get_recent_events(limit: int = 10) -> list[dict]:
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, message, created_at FROM events ORDER BY created_at DESC LIMIT %s",
                (limit,)
            )
            rows = cur.fetchall()
            return [
                {
                    "id": row[0],
                    "message": row[1],
                    "created_at": row[2].isoformat() if row[2] else None
                }
                for row in rows
            ]
    except Exception as e:
        conn.rollback()
        raise e
    finally:
        release_conn(conn)
