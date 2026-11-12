import sqlite3

for path in ['sorour_logistics.db', r'backups\daily_backup_20261109_192616.db']:
    conn = sqlite3.connect(path)
    cur = conn.cursor()
    cur.execute("SELECT version_num FROM alembic_version;")
    ver = cur.fetchone()[0]
    conn.close()
    print(f"{path}: alembic_version = {ver}")
