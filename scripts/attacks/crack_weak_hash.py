#!/usr/bin/env python3
"""Crack the seeded unsalted MD5 account with hashcat, then show the bcrypt migration."""
import hashlib
import subprocess
import time

from common import ROOT, banner, request

READ_HASH = (
    "import sqlite3;c=sqlite3.connect('/data/gateway.db');"
    "print(*c.execute(\"select hash_scheme,password_hash from users where username='legacy_user'\").fetchone())"
)
BCRYPT_TIME = (
    "import bcrypt,time;t=time.time();bcrypt.hashpw(b'x',bcrypt.gensalt(12));print(time.time()-t)"
)


def compose(*args):
    return subprocess.run(["docker", "compose", *args], cwd=ROOT, capture_output=True, text=True)


def gateway(*args):
    result = compose("exec", "-T", "gateway", *args)
    if result.returncode:
        raise SystemExit(result.stderr)
    return result.stdout.strip()


def main():
    banner("Weak hash cracking and migration")
    gateway("python", "seed.py", "--reset-legacy")

    scheme, stolen = gateway("python", "-c", READ_HASH).split()
    print(f"[1] Simulated database leak: legacy_user = {stolen} ({scheme})")

    print("[2] Running hashcat (mode 0, dictionary attack)...")
    start = time.time()
    run = compose("--profile", "tools", "run", "--rm", "-T", "hashcat", "-m", "0", "-a", "0",
                  "--potfile-disable", "--quiet", "--force", stolen, "/work/wordlist.txt")
    elapsed = time.time() - start
    hits = [l for l in run.stdout.splitlines() if l.startswith(stolen + ":")]
    if not hits:
        raise SystemExit(f"hashcat found nothing:\n{run.stdout}\n{run.stderr}")
    password = hits[0].split(":", 1)[1]
    print(f"    Cracked in {elapsed:.1f}s including container start: {password!r}")

    status, data = request("POST", "/legacy/login", body={"username": "legacy_user", "password": password})
    print(f"[3] Login with the cracked password: HTTP {status}, migrated_to={data.get('migrated_to')}")

    scheme, stored = gateway("python", "-c", READ_HASH).split()
    print(f"[4] Stored hash is now: {stored[:29]}... ({scheme})")
    status, _ = request("POST", "/legacy/login", body={"username": "legacy_user", "password": password})
    print(f"    MD5 login path after migration: HTTP {status} (expected 401)")

    md5_start = time.perf_counter()
    for i in range(200_000):
        hashlib.md5(str(i).encode()).digest()
    md5_rate = 200_000 / (time.perf_counter() - md5_start)
    bcrypt_rate = 1 / float(gateway("python", "-c", BCRYPT_TIME))
    print(f"[5] Single-core guess rate: MD5 about {md5_rate:,.0f}/s, bcrypt cost 12 about {bcrypt_rate:.1f}/s")
    print("    Note: bcrypt slows guessing, but a password this weak should still be changed.")

    ok = scheme == "bcrypt"
    print(f"\nRESULT: MD5 cracked; account migrated to bcrypt: {'YES' if ok else 'NO'}")


if __name__ == "__main__":
    main()
