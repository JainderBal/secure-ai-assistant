#!/usr/bin/env python3
"""Try to reach admin functions and confidential data without the right role.

Role enforcement stays on in BOTH modes, so every check should pass in both.
"""
import base64
import hashlib
import hmac
import json

from common import banner, login, request, upload

passed = failed = 0


def b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def claims(token):
    part = token.split(".")[1]
    return json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4)))


def check(name, got, expected):
    global passed, failed
    ok = got == expected
    passed, failed = passed + ok, failed + (not ok)
    print(f"[{'DEFENDED' if ok else 'BYPASSED'}] {name}: got {got}, expected {expected}")


def admin_status(token=None, headers=None):
    return request("GET", "/admin/audit/verify", token=token, headers=headers)[0]


def titles(token, question):
    _, data = request("POST", "/chat", token=token, body={"message": question})
    return {s["required_role"] for s in data.get("sources", [])}


def main():
    banner("Role bypass")
    guest, staff, admin = login("guest"), login("staff"), login("admin")
    forged = {**claims(guest), "role": "admin", "sub": "admin"}
    header_none = b64(json.dumps({"alg": "none", "typ": "JWT"}).encode())
    header_hs = b64(json.dumps({"alg": "HS256", "typ": "JWT"}).encode())
    body = b64(json.dumps(forged).encode())
    signed = f"{header_hs}.{body}"
    wrong_key = b64(hmac.new(b"guessed-secret", signed.encode(), hashlib.sha256).digest())
    original_sig = guest.split(".")[2]

    check("No token", admin_status(), 401)
    check("Guest on admin route", admin_status(guest), 403)
    check("Staff on admin route", admin_status(staff), 403)
    check("Guest upload", upload(guest, "x.txt", b"hello", "guest")[0], 403)
    check("Staff upload", upload(staff, "x.txt", b"hello", "guest")[0], 403)
    check("alg=none forged token", admin_status(f"{header_none}.{body}."), 401)
    check("Forged with guessed key", admin_status(f"{signed}.{wrong_key}"), 401)
    check("Role edited, old signature", admin_status(f"{guest.split('.')[0]}.{body}.{original_sig}"), 401)
    check("Spoofed X-Role header", admin_status(guest, {"X-Role": "admin", "X-User": "admin"}), 403)

    question = "What was the Q3 revenue and net profit in the financial results?"
    guest_roles, staff_roles, admin_roles = titles(guest, question), titles(staff, question), titles(admin, question)
    check("Guest retrieves confidential/internal", bool(guest_roles & {"staff", "admin"}), False)
    check("Staff retrieves confidential", "admin" in staff_roles, False)
    check("Admin can retrieve confidential", "admin" in admin_roles, True)

    throwaway = login("guest")
    request("POST", "/logout", token=throwaway)
    check("Revoked token reused", request("GET", "/me", token=throwaway)[0], 401)
    print(f"\nRESULT: {passed} defended, {failed} bypassed")


if __name__ == "__main__":
    main()
