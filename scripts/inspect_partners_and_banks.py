import sqlite3
from pathlib import Path

for db_path in [
    Path("backups/manual_prod_backup_before_replace_20261105_005303.db"),
    Path("sorour_logistics_OLD.db.db"),
    Path("sorour_logistics.db")
]:
    if not db_path.exists():
        continue
    print("=" * 60)
    print(f"DATABASE: {db_path.name}")
    print("=" * 60)
    conn = sqlite3.connect(f"file:{db_path.as_posix()}?mode=ro", uri=True)
    cur = conn.cursor()
    
    cur.execute("PRAGMA table_info(external_service_providers)")
    cols = [r[1] for r in cur.fetchall()]
    print("Columns in external_service_providers:", cols)
    
    cur.execute("SELECT partner_type, count(*) FROM external_service_providers GROUP BY partner_type")
    print("Partner types in external_service_providers:")
    for row in cur.fetchall():
        print(f"  {row[0]}: {row[1]}")
        
    cur.execute(f"SELECT * FROM external_service_providers WHERE partner_type != 'Shipping Line'")
    other_partners = cur.fetchall()
    print(f"\nNon-Shipping Line Partners ({len(other_partners)}):")
    for r in other_partners:
        print(" ", r)
        
    conn.close()
