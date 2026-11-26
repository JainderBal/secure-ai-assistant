"""Shared helpers for the demos. Standard library only, and localhost only."""
import json
import os
import ssl
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[2]
BASE = os.getenv("TARGET", "https://localhost:8443")

if urlparse(BASE).hostname not in {"localhost", "127.0.0.1"}:
    raise SystemExit("These demos only run against this project on localhost.")

# Caddy's certificate is self-signed for localhost.
_TLS = ssl.create_default_context()
_TLS.check_hostname = False
_TLS.verify_mode = ssl.CERT_NONE


def env() -> dict:
    pairs = (l.split("=", 1) for l in (ROOT / ".env").read_text().splitlines() if "=" in l and not l.startswith("#"))
    return {k: v for k, v in pairs}


def request(method, path, token=None, body=None, raw=None, headers=None):
    """Return (status, parsed body). Waits and retries when rate limited."""
    send = dict(headers or {})
    data = raw
    if body is not None:
        data = json.dumps(body).encode()
        send["Content-Type"] = "application/json"
    if token:
        send["Authorization"] = f"Bearer {token}"
    while True:
        req = urllib.request.Request(BASE + path, data=data, headers=send, method=method)
        try:
            with urllib.request.urlopen(req, context=_TLS, timeout=320) as r:
                status, payload = r.status, r.read()
        except urllib.error.HTTPError as e:
            if e.code == 429:
                wait = int(e.headers.get("Retry-After") or 15)
                print(f"  (rate limited by Caddy, waiting {wait}s)")
                time.sleep(wait + 1)
                continue
            status, payload = e.code, e.read()
        try:
            return status, json.loads(payload)
        except ValueError:
            return status, payload.decode(errors="replace")


def login(username):
    password = env()[f"DEMO_{username.upper()}_PASSWORD"]
    status, data = request("POST", "/login", body={"username": username, "password": password})
    if status != 200:
        raise SystemExit(f"Login failed for {username}: {status}. Run scripts/setup.sh first.")
    return data["access_token"]


def upload(token, filename, content, required_role):
    boundary = uuid.uuid4().hex
    parts = (
        f'--{boundary}\r\nContent-Disposition: form-data; name="required_role"\r\n\r\n{required_role}\r\n'
        f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{filename}"\r\n'
        f"Content-Type: text/plain\r\n\r\n"
    ).encode() + content + f"\r\n--{boundary}--\r\n".encode()
    return request("POST", "/admin/upload", token=token, raw=parts,
                   headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})


def mode() -> str:
    _, data = request("GET", "/health")
    guards = data.get("guards", {})
    off = [name for name, enabled in guards.items() if not enabled]
    if not off:
        return "SECURE"
    return "VULNERABLE" if len(off) == len(guards) else f"PARTIAL (off: {', '.join(off)})"


def banner(title):
    print(f"\n=== {title} ===\nGateway mode: {mode()}\n")
