import sqlite3
from pathlib import Path

backups_to_check = [
    Path("backups/manual_prod_backup_before_replace_20261105_005303.db"),
    Path("backups/daily_backup_20261105_124656.db"),
    Path("backups/psync_sorour_logistics_manual_dev_20261108_111433.db"),
    Path("backups/auto_pre_upgrade_v2.5.1_20261108_112443.db"),
    Path("sorour_logistics_OLD.db.db"),
]

current_db = Path("sorour_logistics.db")

print("=" * 70)
print("CURRENT DATABASE (sorour_logistics.db):")
print("=" * 70)
conn_curr = sqlite3.connect(f"file:{current_db.as_posix()}?mode=ro", uri=True)
cur_curr = conn_curr.cursor()

for t in ["transport_locations", "external_service_providers", "currencies", "exchange_rates"]:
    try:
        cur_curr.execute(f"SELECT count(*) FROM {t}")
        print(f"  {t:<30}: {cur_curr.fetchone()[0]}")
    except Exception as e:
        print(f"  {t:<30}: {e}")

# Check current partners
cur_curr.execute("SELECT partner_type, count(*) FROM external_service_providers GROUP BY partner_type")
print("  Current partner types:", cur_curr.fetchall())

conn_curr.close()

for bp in backups_to_check:
    if not bp.exists():
        continue
    print("\n" + "=" * 70)
    print(f"BACKUP: {bp.name} ({bp.stat().st_size} bytes)")
    print("=" * 70)
    conn = sqlite3.connect(f"file:{bp.as_posix()}?mode=ro", uri=True)
    cur = conn.cursor()
    for t in ["transport_locations", "external_service_providers", "currencies", "exchange_rates"]:
        try:
            cur.execute(f"SELECT count(*) FROM {t}")
            print(f"  {t:<30}: {cur.fetchone()[0]}")
        except Exception as e:
            print(f"  {t:<30}: {e}")
            
    cur.execute("SELECT partner_type, count(*) FROM external_service_providers GROUP BY partner_type")
    print("  Partner types:", cur.fetchall())
    conn.close()
