import sqlite3

conn = sqlite3.connect('sorour_logistics.db')
cur = conn.cursor()

def dump_table(tbl, max_rows=10):
    print(f"\n=== {tbl} ===")
    cur.execute(f"PRAGMA table_info({tbl});")
    cols = [r[1] for r in cur.fetchall()]
    print(f"Columns: {cols[:8]}")
    cur.execute(f"SELECT * FROM {tbl} LIMIT {max_rows};")
    for row in cur.fetchall():
        print(dict(zip(cols[:8], row[:8])))

dump_table('import_companies')
dump_table('suppliers')
dump_table('external_service_providers', 5)
dump_table('import_files')
dump_table('shipment_bookings')
dump_table('shipment_vessel_trackings')
dump_table('vessels')
dump_table('audit_logs')

conn.close()
