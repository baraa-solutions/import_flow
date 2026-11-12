import sqlite3

conn = sqlite3.connect('sorour_logistics.db')
cur = conn.cursor()
cur.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name;")
tables = [r[0] for r in cur.fetchall() if not r[0].startswith('sqlite_')]

print(f"Total tables in sorour_logistics.db: {len(tables)}")
counts = {}
for t in tables:
    try:
        cur.execute(f'SELECT count(*) FROM "{t}";')
        cnt = cur.fetchone()[0]
        counts[t] = cnt
    except Exception as e:
        counts[t] = f"Error: {e}"

conn.close()

with_records = {k: v for k, v in counts.items() if v != 0}
without_records = {k: v for k, v in counts.items() if v == 0}

print(f"\n=== Tables with records (Total: {len(with_records)}) ===")
for k, v in sorted(with_records.items()):
    print(f"  {k:35}: {v}")

print(f"\n=== Tables with 0 records (Total: {len(without_records)}) ===")
for k in sorted(without_records.keys()):
    print(f"  {k}")
