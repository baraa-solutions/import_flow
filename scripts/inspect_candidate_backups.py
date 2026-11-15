import sqlite3
from pathlib import Path

candidates = [
    Path("backups/manual_prod_backup_before_replace_20261105_005303.db"),
    Path("backups/daily_backup_20261105_124656.db"),
    Path("backups/psync_sorour_logistics_manual_dev_20261108_111433.db"),
    Path("backups/auto_pre_upgrade_v2.5.1_20261108_112443.db"),
    Path("sorour_logistics_OLD.db.db"),
    Path("sorour_logistics.db"),
]

for p in candidates:
    if not p.exists():
        continue
    print(f"\n=======================================================")
    print(f"DATABASE: {p.name} ({p.stat().st_size} bytes)")
    print(f"=======================================================")
    conn = sqlite3.connect(f"file:{p.as_posix()}?mode=ro", uri=True)
    cur = conn.cursor()
    cur.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
    tables = [row[0] for row in cur.fetchall()]
    
    # Look for ports, banks, partners, currencies
    matching_tables = [t for t in tables if any(k in t.lower() for k in ['port', 'transport', 'location', 'bank', 'partner', 'provider', 'currency', 'rate'])]
    print("Matching tables:", matching_tables)
    
    for t in matching_tables:
        try:
            cur.execute(f"SELECT count(*) FROM {t}")
            cnt = cur.fetchone()[0]
            print(f"  - {t:<35}: {cnt:>6} rows")
        except Exception as e:
            print(f"  - {t:<35}: ERROR {e}")
    conn.close()
