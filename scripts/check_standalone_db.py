import sqlite3

conn = sqlite3.connect('dist/Sorour_Logistics_Standalone/sorour_logistics.db')
cur = conn.cursor()

print('=== Master Reference Tables ===')
for t in ['transport_locations', 'customs_tariffs', 'preferential_agreements', 'currencies', 'exchange_rates', 'incoterms', 'package_types', 'units_of_measure', 'roles', 'permissions']:
    cur.execute(f'SELECT count(*) FROM {t}')
    print(f' - {t}: {cur.fetchone()[0]}')

print('\n=== Operational / Transactional Tables (MUST BE 0) ===')
for t in ['projects', 'import_companies', 'suppliers', 'purchase_orders', 'import_files', 'smart_tasks', 'system_notifications', 'cargo_shipping_records']:
    cur.execute(f'SELECT count(*) FROM {t}')
    cnt = cur.fetchone()[0]
    status = '[OK - EMPTY]' if cnt == 0 else '[ERROR - NOT EMPTY]'
    print(f' - {t}: {cnt} {status}')

conn.close()
