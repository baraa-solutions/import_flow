"""The desktop launcher must rely on protected backend startup, including reuse."""
import json
from pathlib import Path
from unittest.mock import Mock

import pytest

from scripts import wait_for_backend as readiness


def test_launcher_waits_for_health_before_opening_client():
    script = (Path(__file__).resolve().parents[2] / "Launch_SorourLogistics_Live.bat").read_text().lower()
    assert "alembic" not in script and "database schema verified" not in script
    check = script.index('python -m scripts.wait_for_backend --port "%port%"')
    assert script.index("uvicorn main:app") < check < script.index("if errorlevel 1", check)
    assert script.index("exit /b 1", check) < script.index('if "%use_release_exe%"')


@pytest.mark.parametrize("maintenance,connected,expected", [
    (False, True, 0), (True, True, 1), (None, True, 1), (False, False, 1),
])
def test_health_must_confirm_connected_and_out_of_maintenance(monkeypatch, maintenance, connected, expected):
    connection = Mock()
    response = connection.getresponse.return_value
    response.status = 200
    response.read.return_value = json.dumps({
        "system": "Sorour Logistics ERP", "status": "OK", "maintenance_mode": maintenance,
        "database": {"connected": connected},
    })
    monkeypatch.setattr(readiness, "HTTPConnection", lambda *a, **kw: connection)
    monkeypatch.setattr(readiness, "time", Mock(monotonic=Mock(side_effect=[0, 1, 121])))
    assert readiness.wait_for_backend(28090) == expected
    connection.request.assert_called_once_with("GET", "/api/v1/health")
    connection.close.assert_called_once()
