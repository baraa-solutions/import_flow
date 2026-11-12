import sqlite3
import glob
import os

print("Checking backup databases for master data counts...")
backups = sorted(glob.glob('backups/*.db'), key=os.path.getmtime, reverse=True)

for b in backups[:5]:
    try:
        conn = sqlite3.connect(b)
        cur = conn.cursor()
        print(f"\n--- {b} ({os.path.getsize(b)} bytes) ---")
        for tbl in ['import_companies', 'suppliers', 'external_service_providers', 'transport_locations', 'currencies', 'customs_tariffs', 'incoterms', 'expense_catalog', 'import_files']:
            try:
                cur.execute(f"SELECT count(*) FROM {tbl}")
                print(f"  {tbl:26}: {cur.fetchone()[0]}")
            except Exception as e:
                print(f"  {tbl:26}: missing")
        conn.close()
    except Exception as e:
        print(f"Error reading {b}: {e}")
