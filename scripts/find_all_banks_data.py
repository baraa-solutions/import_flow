import sqlite3

for db_name in ["backups/manual_prod_backup_before_replace_20261105_005303.db", "sorour_logistics_OLD.db.db"]:
    conn = sqlite3.connect(f"file:{db_name}?mode=ro", uri=True)
    cur = conn.cursor()
    print("=" * 60)
    print("CHECKING:", db_name)
    print("=" * 60)
    
    # Check all tables for any columns containing 'bank'
    cur.execute("SELECT name FROM sqlite_master WHERE type='table'")
    tables = [r[0] for r in cur.fetchall()]
    for t in tables:
        cur.execute(f"PRAGMA table_info({t})")
        cols = [c[1] for c in cur.fetchall()]
        bank_cols = [c for c in cols if 'bank' in c.lower()]
        if bank_cols:
            cur.execute(f"SELECT count(*) FROM {t}")
            cnt = cur.fetchone()[0]
            if cnt > 0:
                print(f"Table {t} ({cnt} rows) has bank columns: {bank_cols}")
                # check if bank_cols are not null
                for bc in bank_cols:
                    cur.execute(f"SELECT distinct {bc} FROM {t} WHERE {bc} is not null and {bc} != ''")
                    vals = [v[0] for v in cur.fetchall()]
                    if vals:
                        print(f"   Column {bc}: {vals}")

    conn.close()
