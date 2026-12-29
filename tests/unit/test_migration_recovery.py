"""End-to-end recovery rehearsal. All targets and revisions are private to tmp_path."""
import json
import os
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path

from database import migration_runner
from utils.db_safety import sha256_file

ROOT = Path(__file__).resolve().parents[2]


def _run(target, *args):
    env = dict(
        os.environ, DATABASE_PATH=str(target), DATABASE_URL=f"sqlite:///{target.as_posix()}",
        IMPORTFLOW_TEST_MODE="1", OPENBLAS_NUM_THREADS="1",
    )
    return subprocess.run([sys.executable, *args], cwd=ROOT, env=env, check=False,
                          capture_output=True, text=True, timeout=300)


def _check_copy(path, revision, rows):
    with closing(sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True)) as db:
        assert db.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []
        assert db.execute("SELECT version_num FROM alembic_version").fetchall() == [(revision,)]
        assert db.execute("SELECT id, memo FROM drill_notes ORDER BY id").fetchall() == rows


def test_manual_recovery_after_partial_migration_and_maintenance(tmp_path):
    head = migration_runner.get_head_revision()
    path = tmp_path / "isolated.db"
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("CREATE TABLE alembic_version (version_num TEXT PRIMARY KEY)")
        db.execute("INSERT INTO alembic_version VALUES (?)", (head,))
        db.execute("CREATE TABLE drill_notes (id INTEGER PRIMARY KEY, memo TEXT)")
        db.execute("INSERT INTO drill_notes VALUES (1, 'original')")

    # Simulate a faulty future build without altering the real migration directory.
    scripts = tmp_path / "drill"
    revisions = scripts / "versions"
    revisions.mkdir(parents=True)
    (scripts / "env.py").write_bytes((ROOT / "alembic" / "env.py").read_bytes())
    for revision, previous, body in (
        (head, None, "pass"),
        ("aa1000000001", head, """op.execute("INSERT INTO drill_notes VALUES (2, 'partial')")"""),
        ("aa1000000002", "aa1000000001", "raise RuntimeError('simulated drill failure')"),
    ):
        (revisions / f"{revision}.py").write_text(
            f"from alembic import op\nrevision = {revision!r}\ndown_revision = {previous!r}\n"
            f"def upgrade():\n    {body}\n", encoding="utf-8",
        )

    failed = _run(path, "-c", """
from database import migration_runner
from pathlib import Path
import sys
migration_runner.alembic_script_location = lambda: Path(sys.argv[1])
import main
from fastapi.testclient import TestClient
from utils.db_safety import maintenance_reason
with TestClient(main.app) as client:
    assert client.get('/api/v1/health').json()['maintenance_mode'] is True
    assert 'simulated drill failure' in maintenance_reason()
    assert client.post('/api/v1/__recovery_probe__').status_code == 503
print('MAINTENANCE_CONFIRMED')
""", str(scripts))
    assert failed.returncode == 0 and "MAINTENANCE_CONFIRMED" in failed.stdout, failed.stderr[-1500:]
    original = [(1, "original")]
    partial = original + [(2, "partial")]
    _check_copy(path, "aa1000000001", partial)
    backup, = (tmp_path / "backups").glob("pre_migration_*.db")
    receipt = json.loads(backup.with_suffix(".db.json").read_text(encoding="utf-8"))
    assert receipt["database"] == path.name and receipt["backup"] == backup.name
    assert receipt["integrity"] == "ok" and receipt["size_bytes"] == backup.stat().st_size
    assert receipt["sha256"] == sha256_file(backup)
    assert receipt["from_revision"] == head and receipt["to_revision"] == "aa1000000002"
    _check_copy(backup, head, original)

    # The failed app process is gone. Exercise the actual operator command, including the safety backup.
    command = ("-m", "scripts.restore_database", "--backup", str(backup), "--db", str(path))
    refused = _run(path, *command)
    assert refused.returncode == 2
    _check_copy(path, "aa1000000001", partial)
    restored = _run(path, *command, "--confirm")
    assert restored.returncode == 0, restored.stdout[-1000:] + restored.stderr[-500:]
    aside, = (tmp_path / "backups").glob("pre_restore_*.db")
    _check_copy(aside, "aa1000000001", partial)
    _check_copy(path, head, original)

    # Cold restart with the real, compatible revision tree. Never clear maintenance in-process.
    restarted = _run(path, "-c", """
import main
from fastapi.testclient import TestClient
with TestClient(main.app) as client:
    health = client.get('/api/v1/health').json()
    assert health['maintenance_mode'] is False and health['database']['connected'] is True
    assert client.post('/api/v1/__recovery_probe__').status_code == 404
print('RECOVERY_CONFIRMED')
""")
    assert restarted.returncode == 0 and "RECOVERY_CONFIRMED" in restarted.stdout, restarted.stderr[-1500:]
    _check_copy(path, head, original)
    assert sha256_file(backup) == receipt["sha256"]
