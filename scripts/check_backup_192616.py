import sqlite3

conn = sqlite3.connect(r'backups\daily_backup_20261109_192616.db')
cur = conn.cursor()
cur.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name;")
tables = [r[0] for r in cur.fetchall() if not r[0].startswith('sqlite_')]

counts = {}
for t in tables:
    try:
        cur.execute(f'SELECT count(*) FROM "{t}";')
        cnt = cur.fetchone()[0]
        if cnt > 0:
            counts[t] = cnt
    except Exception as e:
        pass

conn.close()

print(f"Tables with records in daily_backup_20261109_192616.db ({len(counts)} tables):")
for k, v in sorted(counts.items()):
    print(f"  {k:35}: {v}")
