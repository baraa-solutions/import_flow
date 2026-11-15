import sqlite3

conn1 = sqlite3.connect('sorour_logistics.db')
cur1 = conn1.cursor()
conn2 = sqlite3.connect(r'backups\daily_backup_20261109_192616.db')
cur2 = conn2.cursor()

cur1.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name;")
t1 = set(r[0] for r in cur1.fetchall() if not r[0].startswith('sqlite_'))
cur2.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name;")
t2 = set(r[0] for r in cur2.fetchall() if not r[0].startswith('sqlite_'))

print(f"Tables in sorour_logistics.db: {len(t1)}")
print(f"Tables in daily_backup_20261109_192616.db: {len(t2)}")
print(f"Diff t1 - t2: {t1 - t2}")
print(f"Diff t2 - t1: {t2 - t1}")

# Compare record counts
print("\nComparing record counts for tables with records in either DB:")
all_tables = sorted(t1 | t2)
diffs = []
for t in all_tables:
    try:
        cur1.execute(f'SELECT count(*) FROM "{t}"')
        c1 = cur1.fetchone()[0]
    except Exception:
        c1 = -1
    try:
        cur2.execute(f'SELECT count(*) FROM "{t}"')
        c2 = cur2.fetchone()[0]
    except Exception:
        c2 = -1
    if c1 != c2 or c1 > 0:
        diffs.append((t, c1, c2))

for t, c1, c2 in diffs:
    mark = " [DIFF]" if c1 != c2 else " [IDENTICAL]"
    print(f"  {t:35}: sorour_logistics.db = {c1:4d} | backup_192616 = {c2:4d}{mark}")

conn1.close()
conn2.close()
