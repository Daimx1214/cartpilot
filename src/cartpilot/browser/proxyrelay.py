"""Local proxy relay for environments behind an authenticated,
TLS-intercepting egress proxy.

Why this exists (measured on the build VM, Nov 29 2026): the VM's
egress proxy answers CONNECT fine for curl and raw sockets, but
Chromium's own proxy path fails against it - the CONNECT is refused
(net_error -111 / ERR_TUNNEL_CONNECTION_FAILED), and once a tunnel
does open, the proxy intercepts TLS with its own CA, which the OS
trusts (curl works) but Chromium's bundled root store does not
(ERR_CERT_AUTHORITY_INVALID). Neither problem is in CartPilot's code;
both are in the Chromium<->proxy interaction.

The workaround is a tiny relay on 127.0.0.1: Chromium talks plain,
unauthenticated proxy protocol to the relay (which it does happily),
and the relay - a plain socket program, like curl - performs the
authenticated CONNECT upstream and pipes bytes. The upstream
credentials are read from the standard *_PROXY environment variables
at runtime, are used only to build the Proxy-Authorization header,
and are never logged, printed or written anywhere.

The relay is started ONLY when a run actually leaves localhost (the
controller decides: any supplier whose host is not local). Sandbox
runs never touch it. Because the upstream proxy intercepts TLS,
external runs also need the browser context's ignore_https_errors -
that trade-off is the operator's, is confined to runs that use the
relay, and is documented in the README's real-world section. The
safety spine is unaffected: the gate, the domain allowlist and the
network-level payment block all operate on requests exactly as
before, relay or no relay.
"""
from __future__ import annotations

import base64
import os
import socket
import threading
from urllib.parse import unquote, urlparse


def env_proxy_url() -> str | None:
    """The environment's egress proxy URL, if one is configured."""
    for key in ("HTTPS_PROXY", "https_proxy", "HTTP_PROXY", "http_proxy"):
        value = os.environ.get(key)
        if value:
            return value
    return None


def _read_headers(sock: socket.socket) -> bytes:
    buf = b""
    while b"\r\n\r\n" not in buf and len(buf) < 65536:
        chunk = sock.recv(4096)
        if not chunk:
            break
        buf += chunk
    return buf


def _pipe(a: socket.socket, b: socket.socket) -> None:
    try:
        while True:
            data = a.recv(65536)
            if not data:
                break
            b.sendall(data)
    except OSError:
        pass
    finally:
        for s in (a, b):
            try:
                s.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass


class ProxyRelay:
    """A localhost forward proxy that injects the egress proxy's
    credentials upstream. Binds 127.0.0.1 only, on an ephemeral port."""

    def __init__(self, upstream_url: str):
        parsed = urlparse(upstream_url)
        self._host = parsed.hostname or ""
        self._port = parsed.port or 3128
        cred = ""
        if parsed.username:
            cred = base64.b64encode(
                f"{unquote(parsed.username)}:"
                f"{unquote(parsed.password or '')}".encode()).decode()
        self._auth = cred
        self._server: socket.socket | None = None
        self._thread: threading.Thread | None = None
        self._stopped = False
        self.port = 0

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    def start(self) -> "ProxyRelay":
        server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server.bind(("127.0.0.1", 0))
        server.listen(50)
        server.settimeout(0.5)  # so stop() is observed promptly
        self._server = server
        self.port = server.getsockname()[1]
        self._thread = threading.Thread(target=self._serve, daemon=True)
        self._thread.start()
        return self

    def stop(self) -> None:
        self._stopped = True
        if self._server is not None:
            try:
                self._server.close()
            except OSError:
                pass
            self._server = None

    def _serve(self) -> None:
        server = self._server
        while not self._stopped and server is not None:
            try:
                client, _ = server.accept()
            except socket.timeout:
                continue
            except OSError:
                return  # closed by stop()
            threading.Thread(target=self._handle, args=(client,),
                             daemon=True).start()

    def _handle(self, client: socket.socket) -> None:
        try:
            raw = _read_headers(client)
            if not raw:
                client.close()
                return
            first = raw.split(b"\r\n", 1)[0].decode("latin1")
            method, target, _ = first.split(" ", 2)
            upstream = socket.create_connection((self._host, self._port),
                                                timeout=20)
            if method.upper() == "CONNECT":
                req = (f"CONNECT {target} HTTP/1.1\r\n"
                       f"Host: {target}\r\n")
                if self._auth:
                    req += f"Proxy-Authorization: Basic {self._auth}\r\n"
                req += "Proxy-Connection: Keep-Alive\r\n\r\n"
                upstream.sendall(req.encode())
                resp = _read_headers(upstream)
                client.sendall(resp)
                if b" 200 " not in resp.split(b"\r\n", 1)[0]:
                    upstream.close()
                    client.close()
                    return
            else:
                # Plain HTTP: forward the request verbatim (it already
                # carries the absolute URI), adding the auth header.
                lines = raw.split(b"\r\n")
                if self._auth:
                    lines.insert(
                        1, f"Proxy-Authorization: Basic "
                           f"{self._auth}".encode())
                upstream.sendall(b"\r\n".join(lines))
            thread = threading.Thread(target=_pipe, args=(client, upstream),
                                      daemon=True)
            thread.start()
            _pipe(upstream, client)
        except Exception:
            try:
                client.close()
            except OSError:
                pass


def start_env_relay() -> ProxyRelay | None:
    """Start a relay for the environment's configured proxy, or None
    when no proxy is configured (direct connections then apply)."""
    url = env_proxy_url()
    if not url:
        return None
    return ProxyRelay(url).start()
