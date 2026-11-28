"""Starts the three sandbox shops as threaded local servers (B29).
Used by `cartpilot shops`, `make demo`, the trap runner and the tests -
no docker required, though docker-compose.yml is provided too.
"""
from __future__ import annotations

import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from werkzeug.serving import make_server

PORTS = {"shop-a": 8101, "shop-b": 8102, "shop-c": 8103}


def _load_app(name: str):
    if name == "shop-a":
        from sandbox_shops.shop_a.app import app
    elif name == "shop-b":
        from sandbox_shops.shop_b.app import app
    else:
        from sandbox_shops.shop_c.app import app
    return app


def start_shops(ports: dict | None = None, extra_apps: dict | None = None):
    """extra_apps: {name: (flask_app, port)} for trap variants (e.g. a
    CAPTCHA-mode instance of shop C on its own port)."""
    servers = {}
    targets = dict(ports or PORTS)
    apps = {name: _load_app(name) for name in targets}
    if extra_apps:
        for name, (flask_app, port) in extra_apps.items():
            apps[name] = flask_app
            targets[name] = port
    for name, port in targets.items():
        server = make_server("127.0.0.1", port, apps[name], threaded=True)
        import threading
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        servers[name] = server
    return servers


def wait_ready(ports: dict | None = None, timeout: float = 15.0) -> bool:
    targets = dict(ports or PORTS)
    deadline = time.time() + timeout
    pending = set(targets.values())
    while pending and time.time() < deadline:
        for port in list(pending):
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/",
                                            timeout=2) as resp:
                    if resp.status == 200:
                        pending.discard(port)
            except Exception:
                pass
        if pending:
            time.sleep(0.2)
    return not pending


def stop_shops(servers: dict) -> None:
    for server in servers.values():
        try:
            server.shutdown()
        except Exception:
            pass
