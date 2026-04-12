from dotenv import load_dotenv
import os, psycopg2, time

load_dotenv()

db_url = os.getenv("PRIMARY_DB_URL")

conn = psycopg2.connect(db_url)
conn.autocommit = True
cur = conn.cursor()

print("Interactive Data Filler (type 'q' to quit)")
i = 1
while True:
    try:
        val = input("Enter an integer: ")
        if val.lower() in ('q', 'quit', 'exit'):
            break
        
        n = int(val)
        cur.execute(
            "INSERT INTO events (message) VALUES (%s) RETURNING id, created_at",
            (f"user_{n}",)
        )
        row = cur.fetchone()
        print(f"[{i}] Written: user_{n}  (id={row[0]}, at={row[1]})")
        i += 1
    except ValueError:
        print("Please enter a valid integer.")
    except KeyboardInterrupt:
        print("\nExiting...")
        break
    except Exception as e:
        print(f"Database error: {e}")

cur.close()
conn.close()
print("Done filling user data.")
