import os
from pathlib import Path
from datetime import datetime

b_dir = Path('backups')
if b_dir.exists():
    files = []
    for f in b_dir.glob('*.db'):
        mtime = datetime.fromtimestamp(f.stat().st_mtime)
        files.append((f.name, f.stat().st_size, mtime))
    files.sort(key=lambda x: x[2])
    print(f'Total backups: {len(files)}')
    for name, size, mtime in files:
        print(f'{mtime.strftime("%Y-%m-%d %H:%M:%S")} | {size:>10} bytes | {name}')
else:
    print('backups folder not found')
