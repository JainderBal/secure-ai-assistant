#!/usr/bin/env python3
"""Check what Caddy enforces at the front door: TLS, headers, body cap and rate limits."""
import http.client
import json
import socket
import ssl

from common import banner

HOST, PORT = "localhost", 8443
REQUIRED = ["strict-transport-security", "x-content-type-options", "content-security-policy",
            "x-frame-options", "referrer-policy", "permissions-policy"]
passed = failed = 0


def check(name, ok, info=""):
    global passed, failed
    passed, failed = passed + bool(ok), failed + (not ok)
    print(f"[{'DEFENDED' if ok else 'BYPASSED'}] {name}{': ' + str(info) if info != '' else ''}")


def tls():
    ctx = ssl.create_default_context()
    ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE
    return ctx


def fetch(method, path, body=None):
    conn = http.client.HTTPSConnection(HOST, PORT, context=tls(), timeout=20)
    try:
        conn.request(method, path, body=body, headers={"Content-Type": "application/json"})
        res = conn.getresponse()
        res.read()
        return res.status, {k.lower(): v for k, v in res.getheaders()}
    finally:
        conn.close()


def main():
    banner("Edge: TLS, headers and rate limits")
    with socket.create_connection((HOST, PORT), 5) as raw, tls().wrap_socket(raw, server_hostname=HOST) as s:
        version, cipher = s.version(), s.cipher()[0]
    check("Modern TLS negotiated", version in {"TLSv1.2", "TLSv1.3"}, f"{version}, {cipher}")

    plain = http.client.HTTPConnection(HOST, PORT, timeout=5)
    try:
        plain.request("GET", "/health")
        res = plain.getresponse()
        served = res.status == 200
    except (OSError, http.client.HTTPException):
        served = False
    finally:
        plain.close()
    check("Plain HTTP not served", not served)

    _, headers = fetch("GET", "/health")
    for name in REQUIRED:
        check(f"Header {name}", name in headers, headers.get(name, "missing")[:58])
    check("Server identity hidden", "server" not in headers, headers.get("server", "removed"))

    try:
        status, _ = fetch("POST", "/login", b"x" * (6 * 1024 * 1024))
        check("6 MB request rejected", status == 413, f"HTTP {status}")
    except (OSError, http.client.HTTPException) as exc:
        check("6 MB request rejected", True, f"connection closed ({type(exc).__name__})")

    print("Sending 10 rapid login attempts...")
    body = json.dumps({"username": "rate_limit_probe", "password": "wrong"}).encode()
    codes = [fetch("POST", "/login", body)[0] for _ in range(10)]
    print("  Responses: " + " ".join(map(str, codes)))
    check("Login burst rate limited", 429 in codes, f"{codes.count(429)} of 10 got HTTP 429")
    print(f"\nRESULT: {passed} defended, {failed} bypassed")


if __name__ == "__main__":
    main()
