from dotenv import load_dotenv
import os, psycopg2, time
load_dotenv()

db_url = os.getenv("PRIMARY_DB_URL")
fibs = [1, 1, 2, 3, 5, 8, 13, 21, 34, 55]

conn = psycopg2.connect(db_url)
conn.autocommit = True
cur = conn.cursor()
for i, n in enumerate(fibs, 1):
    cur.execute(
        "INSERT INTO events (message) VALUES (%s) RETURNING id, created_at",
        (f"fib_{n}",)
    )
    row = cur.fetchone()
    print(f"[{i}/10] Written: fib_{n}  (id={row[0]}, at={row[1]})")
    time.sleep(2)
cur.close()
conn.close()
print("Done. 10 Fibonacci values written to AWS.")
