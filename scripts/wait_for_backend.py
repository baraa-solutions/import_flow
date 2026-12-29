"""Read the local health contract before opening the desktop client. Never open a DB."""
import argparse
import json
import sys
import time
from http.client import HTTPConnection, HTTPException


def wait_for_backend(port: int, timeout: float = 120) -> int:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        connection = HTTPConnection("127.0.0.1", port, timeout=2)
        try:
            connection.request("GET", "/api/v1/health")
            response = connection.getresponse()
            if response.status == 200:
                payload = json.loads(response.read(65536))
                if isinstance(payload, dict) and payload.get("system") == "Sorour Logistics ERP":
                    if payload.get("maintenance_mode") is True:
                        print("Database in maintenance mode. Inspect the backend upgrade error.", file=sys.stderr)
                        return 1
                    db = payload.get("database")
                    if (payload.get("status") == "OK" and payload.get("maintenance_mode") is False
                            and isinstance(db, dict) and db.get("connected") is True):
                        return 0
        except (OSError, HTTPException, ValueError):
            # A backend may still be starting. No response is never success.
            pass
        finally:
            connection.close()
        time.sleep(1)
    print("Backend did not confirm a healthy database before timeout.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, required=True)
    raise SystemExit(wait_for_backend(parser.parse_args().port))
