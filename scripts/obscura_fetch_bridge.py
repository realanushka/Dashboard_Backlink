"""Tiny Windows-host HTTP bridge: Docker Agent 1 calls this, we run obscura.exe fetch.

Listen: http://127.0.0.1:9333
  GET  /health
  POST /fetch  JSON {"url": "https://...", "timeout": 25}  -> {"ok", "html", "error", "via"}

Run beside Obscura serve (see start-obscura.ps1).
"""
from __future__ import annotations

import json
import subprocess
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

EXE = Path(r"D:\Market\Obscura\dist\bin\obscura.exe")
HOST = "0.0.0.0"
PORT = 9333


def obscura_fetch(url: str, timeout: int = 25) -> dict:
    if not EXE.is_file():
        return {"ok": False, "html": "", "error": f"missing {EXE}", "via": "fetch_cli"}
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return {"ok": False, "html": "", "error": "invalid url", "via": "fetch_cli"}
    try:
        proc = subprocess.run(
            [
                str(EXE),
                "fetch",
                url,
                "--dump",
                "html",
                "--timeout",
                str(max(5, int(timeout))),
                "-q",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=max(20, int(timeout) + 15),
            check=False,
        )
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "html": "", "error": f"{type(exc).__name__}: {exc}", "via": "fetch_cli"}
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "obscura fetch failed").strip()[:2000]
        return {"ok": False, "html": "", "error": err, "via": "fetch_cli"}
    html = proc.stdout or ""
    return {"ok": True, "html": html, "error": "", "via": "fetch_cli", "status": 200 if html else None}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args) -> None:
        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))

    def _json(self, code: int, payload: dict) -> None:
        raw = json.dumps(payload).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self) -> None:  # noqa: N802
        if self.path.rstrip("/") == "/health":
            self._json(200, {"ok": True, "obscura_exe": str(EXE), "exists": EXE.is_file()})
            return
        self._json(404, {"ok": False, "error": "not found"})

    def do_POST(self) -> None:  # noqa: N802
        if self.path.rstrip("/") != "/fetch":
            self._json(404, {"ok": False, "error": "not found"})
            return
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length else b"{}"
        try:
            data = json.loads(body.decode("utf-8") or "{}")
        except json.JSONDecodeError:
            self._json(400, {"ok": False, "error": "invalid json"})
            return
        url = str(data.get("url") or "").strip()
        timeout = int(data.get("timeout") or 25)
        if not url:
            self._json(400, {"ok": False, "error": "url required"})
            return
        self._json(200, obscura_fetch(url, timeout=timeout))


def main() -> None:
    if not EXE.is_file():
        print(f"ERROR: {EXE} not found", file=sys.stderr)
        sys.exit(1)
    print(f"Obscura fetch bridge on http://127.0.0.1:{PORT}  (exe={EXE})")
    print("Docker Agent 1 should use OBSCURA_FETCH_URL=http://host.docker.internal:9333")
    ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()


if __name__ == "__main__":
    main()
