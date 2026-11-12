import sqlite3
from pathlib import Path

db_path = Path("backups/manual_prod_backup_before_replace_20261105_005303.db")
conn = sqlite3.connect(f"file:{db_path.as_posix()}?mode=ro", uri=True)
cur = conn.cursor()

# Find all tables
cur.execute("SELECT name, sql FROM sqlite_master WHERE type='table'")
rows = cur.fetchall()

print("Tables with 'bank' in name or schema:")
for name, sql in rows:
    if 'bank' in name.lower() or (sql and 'bank' in sql.lower()):
        print(f"\nTABLE: {name}")
        cur.execute(f"PRAGMA table_info({name})")
        cols = [c[1] for c in cur.fetchall()]
        print(f"  Columns: {cols}")
        cur.execute(f"SELECT count(*) FROM {name}")
        print(f"  Count: {cur.fetchone()[0]}")

conn.close()
