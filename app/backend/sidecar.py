"""JSON-lines sidecar for the Tauri front end.

The Tauri app starts this process and sends one request per line:

    {"id": 1, "method": "GET", "path": "/api/status", "body": null}

The sidecar reuses the existing Flask app through its test client, so the
same pages/logic run without opening a localhost HTTP server.
"""

from __future__ import annotations

import json
import os
import sys
import threading
from pathlib import Path

# When run from source, add this folder so the backend modules are importable.
sys.path.insert(0, str(Path(__file__).resolve().parent))

# Keep the real stdout for protocol frames; everything else goes to stderr.
PROTOCOL = os.fdopen(
    os.dup(sys.stdout.fileno()), "w", encoding="utf-8", buffering=1
)
sys.stdout = sys.stderr
try:
    sys.stdin.reconfigure(encoding="utf-8")
except Exception:
    pass

import gearless  # noqa: E402
import history_store  # noqa: E402

history_store.init_db()
threading.Thread(
    target=history_store.backfill_stored_results, daemon=True
).start()
gearless.email_monitor.MONITOR.configure_login_callback(
    gearless._start_email_monitor_login,
    gearless._email_monitor_login_status,
)
gearless.email_monitor.MONITOR.start_if_enabled()


def handle(request):
    path = str(request.get("path") or "")
    method = str(request.get("method") or "GET").upper()
    body = request.get("body")
    with gearless.app.test_client() as client:
        response = client.open(
            path,
            method=method,
            json=body,
            headers={"X-App-Key": gearless.APP_KEY},
        )
        data = response.get_json(silent=True)
        if data is None:
            data = {"text": response.get_data(as_text=True)}
        return response.status_code, data


def main():
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        request_id = None
        try:
            request = json.loads(line)
            request_id = request.get("id")
            status, data = handle(request)
        except Exception as exc:
            status = 500
            data = {"error": str(exc) or exc.__class__.__name__}
        PROTOCOL.write(
            json.dumps(
                {"id": request_id, "status": status, "data": data},
                ensure_ascii=False,
            )
            + "\n"
        )


if __name__ == "__main__":
    main()
