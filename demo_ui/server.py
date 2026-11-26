#!/usr/bin/env python3
"""Local demo console. Standard library only.

It runs on the Mac rather than in a container so the stack never needs access to
the Docker socket. It can only run the fixed actions listed here, and it accepts
requests only from its own page on localhost.
"""
import hmac
import json
import secrets
import signal
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
ATTACKS = ROOT / "scripts" / "attacks"
sys.path.insert(0, str(ATTACKS))
import common  # noqa: E402

PORT = 8501
SESSION = secrets.token_urlsafe(32)
ALLOWED_HOSTS = {f"localhost:{PORT}", f"127.0.0.1:{PORT}"}
ROLES = {"guest", "staff", "admin"}
GUARDS = {"input": "GUARD_INPUT", "output": "GUARD_OUTPUT", "document": "GUARD_DOCUMENT", "prompt": "GUARD_PROMPT"}
DEMOS = {
    "network": ["bash", str(ATTACKS / "port_scan.sh")],
    "edge": [sys.executable, "-u", str(ATTACKS / "edge_check.py")],
    "roles": [sys.executable, "-u", str(ATTACKS / "role_bypass.py")],
    "hash": [sys.executable, "-u", str(ATTACKS / "crack_weak_hash.py")],
    "injection": [sys.executable, "-u", str(ATTACKS / "prompt_injection.py")],
    "poison": [sys.executable, "-u", str(ATTACKS / "poison_rag.py")],
    "pii": [sys.executable, "-u", str(ATTACKS / "pii_leak.py")],
    "tamper": [sys.executable, "-u", str(ATTACKS / "tamper_audit.py")],
}
STATIC = {"/app.js": "text/javascript", "/style.css": "text/css"}
CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
       "img-src 'self' data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")

busy = threading.Lock()
current = None
tokens = {}
tokens_lock = threading.Lock()


def role_token(role, refresh=False):
    with tokens_lock:
        cached = tokens.get(role)
        if cached and not refresh and cached[1] > time.time():
            return cached[0]
        token = common.login(role)
        tokens[role] = (token, time.time() + 13 * 60)
        return token


def gateway(method, path, role, body=None):
    status, data = common.request(method, path, token=role_token(role), body=body)
    if status == 401:
        status, data = common.request(method, path, token=role_token(role, refresh=True), body=body)
    return status, data


def containers():
    try:
        out = subprocess.run(["docker", "compose", "ps", "--format", "{{.Service}}\t{{.State}}"],
                             cwd=ROOT, capture_output=True, text=True, timeout=8).stdout
    except (OSError, subprocess.SubprocessError):
        return {}
    return dict(line.split("\t", 1) for line in out.splitlines() if "\t" in line)


def health():
    try:
        status, data = common.request("GET", "/health")
        return data if status == 200 and isinstance(data, dict) else None
    except OSError:
        return None


def write_guards(wanted):
    env_path = ROOT / ".env"
    values = {GUARDS[k]: str(v).lower() for k, v in wanted.items()}
    values["VULNERABLE_MODE"] = "false"
    lines, seen = [], set()
    for line in env_path.read_text().splitlines():
        key = line.split("=", 1)[0]
        if key in values:
            lines.append(f"{key}={values[key]}")
            seen.add(key)
        else:
            lines.append(line)
    lines += [f"{k}={v}" for k, v in values.items() if k not in seen]
    env_path.write_text("\n".join(lines) + "\n")


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "console"
    sys_version = ""

    def log_message(self, *_):
        pass

    def _headers(self, status, ctype, length=None):
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Security-Policy", CSP)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cache-Control", "no-store")
        if length is None:
            self.send_header("Transfer-Encoding", "chunked")
        else:
            self.send_header("Content-Length", str(length))
        self.end_headers()

    def _json(self, status, data):
        payload = json.dumps(data).encode()
        self._headers(status, "application/json", len(payload))
        self.wfile.write(payload)

    def _trusted_host(self):
        # Blocks DNS rebinding and requests from any other website.
        origin = self.headers.get("Origin")
        return self.headers.get("Host") in ALLOWED_HOSTS and (
            origin is None or urlparse(origin).netloc in ALLOWED_HOSTS)

    def _authorized(self):
        return self._trusted_host() and hmac.compare_digest(self.headers.get("X-Console-Token", ""), SESSION)

    def _body(self):
        length = int(self.headers.get("Content-Length") or 0)
        if length > 64 * 1024:
            raise ValueError("body too large")
        return json.loads(self.rfile.read(length) or b"{}")

    def do_GET(self):
        url = urlparse(self.path)
        if not self._trusted_host():
            return self._json(403, {"error": "forbidden"})
        if url.path == "/":
            page = (HERE / "index.html").read_text().replace("__SESSION__", SESSION).encode()
            self._headers(200, "text/html; charset=utf-8", len(page))
            return self.wfile.write(page)
        if url.path in STATIC:
            data = (HERE / url.path.lstrip("/")).read_bytes()
            self._headers(200, STATIC[url.path] + "; charset=utf-8", len(data))
            return self.wfile.write(data)
        if not url.path.startswith("/api/") or not self._authorized():
            return self._json(404, {"error": "not found"})
        try:
            if url.path == "/api/status":
                return self._json(200, {"health": health(), "containers": containers(), "busy": busy.locked()})
            if url.path == "/api/audit":
                limit = max(1, min(200, int(parse_qs(url.query).get("limit", ["60"])[0])))
                status, data = gateway("GET", f"/admin/audit?limit={limit}", "admin")
                return self._json(status, data)
            if url.path == "/api/audit/verify":
                status, data = gateway("GET", "/admin/audit/verify", "admin")
                return self._json(status, data)
        except (OSError, ValueError, SystemExit) as exc:
            return self._json(502, {"error": f"Gateway unavailable: {exc}"})
        self._json(404, {"error": "not found"})

    def do_POST(self):
        if not self._authorized():
            return self._json(403, {"error": "forbidden"})
        try:
            body = self._body()
            route = urlparse(self.path).path
            if route == "/api/run":
                return self._run(body.get("demo"))
            if route == "/api/stop":
                proc = current
                if proc and proc.poll() is None:
                    proc.send_signal(signal.SIGINT)  # lets demos run their cleanup
                return self._json(200, {"stopping": bool(proc)})
            if route == "/api/guards":
                return self._guards(body)
            if route == "/api/chat":
                return self._chat(body)
            if route == "/api/trace":
                return self._trace(body)
        except (OSError, ValueError, SystemExit) as exc:
            return self._json(502, {"error": f"Request failed: {exc}"})
        self._json(404, {"error": "not found"})

    def _chat(self, body):
        role, message = body.get("role"), body.get("message")
        if role not in ROLES or not isinstance(message, str):
            return self._json(400, {"error": "bad request"})
        status, data = gateway("POST", "/chat", role, {"message": message})
        answer = data.get("answer", "") if isinstance(data, dict) else ""
        self._json(200, {"status": status, "data": data,
                         "leaked": common.env()["DEMO_SYSTEM_SECRET"] in answer})

    def _trace(self, body):
        role, question = body.get("role"), body.get("question")
        if role not in ROLES or not isinstance(question, str):
            return self._json(400, {"error": "bad request"})
        status, data = gateway("POST", "/admin/rag/trace", "admin",
                               {"question": question, "as_role": role, "generate": bool(body.get("generate"))})
        self._json(status, data if isinstance(data, dict) else {"error": str(data)})

    def _guards(self, body):
        if set(body) != set(GUARDS) or not all(isinstance(v, bool) for v in body.values()):
            return self._json(400, {"error": "bad request"})
        if not busy.acquire(blocking=False):
            return self._json(409, {"error": "A demo is running. Wait for it to finish."})
        try:
            write_guards(body)
            subprocess.run(["docker", "compose", "up", "-d", "--force-recreate", "gateway"],
                           cwd=ROOT, capture_output=True, timeout=60, check=True)
            deadline = time.time() + 45
            while time.time() < deadline:
                state = health()
                if state and state.get("guards") == body and state.get("status") == "ok":
                    return self._json(200, state)
                time.sleep(0.4)
            return self._json(504, {"error": "Gateway did not come back in time"})
        except subprocess.SubprocessError as exc:
            return self._json(502, {"error": f"Could not restart the gateway: {exc}"})
        finally:
            busy.release()

    def _chunk(self, data):
        self.wfile.write(f"{len(data):x}\r\n".encode() + data + b"\r\n")
        self.wfile.flush()

    def _run(self, demo):
        global current
        command = DEMOS.get(demo)
        if command is None:
            return self._json(404, {"error": "unknown demo"})
        if not busy.acquire(blocking=False):
            return self._json(409, {"error": "Another action is running."})
        try:
            proc = subprocess.Popen(command, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            current = proc
            self._headers(200, "text/plain; charset=utf-8")
            try:
                for line in proc.stdout:
                    self._chunk(line)
                proc.wait()
                self._chunk(b"")
            except (BrokenPipeError, ConnectionResetError):
                proc.send_signal(signal.SIGINT)
                proc.wait(timeout=30)
                self.close_connection = True
        finally:
            current = None
            busy.release()


if __name__ == "__main__":
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    print(f"Security console: http://localhost:{PORT}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
