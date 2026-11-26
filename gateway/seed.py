"""Load demo users and documents. Run inside the gateway container:

    docker compose exec gateway python seed.py [--reset-legacy]
"""
import hashlib
import os
import sys
from pathlib import Path

from app import audit, auth, config, db, guardrails, rag

LEGACY_USER, LEGACY_PASSWORD = "legacy_user", "sunshine1"  # deliberately weak
FOLDER_ROLES = {"public": "guest", "internal": "staff", "confidential": "admin"}
SEED_DIR = Path(__file__).parent / "seed_data"


def upsert_user(username: str, password_hash: str, scheme: str, role: str) -> None:
    with db.session() as conn:
        conn.execute(
            "INSERT INTO users VALUES (?,?,?,?) ON CONFLICT(username) DO UPDATE SET "
            "password_hash=excluded.password_hash, hash_scheme=excluded.hash_scheme, role=excluded.role",
            (username, password_hash, scheme, role),
        )


def seed_legacy() -> None:
    upsert_user(LEGACY_USER, hashlib.md5(LEGACY_PASSWORD.encode()).hexdigest(), "md5", "guest")


def seed_users() -> None:
    for role in auth.ROLE_LEVEL:
        password = os.environ[f"DEMO_{role.upper()}_PASSWORD"]
        upsert_user(role, auth.hash_password(password), "bcrypt", role)
    seed_legacy()
    print("users: guest, staff, admin (bcrypt), legacy_user (unsalted MD5)")


def seed_documents() -> None:
    for folder, role in FOLDER_ROLES.items():
        for path in sorted((SEED_DIR / folder).glob("*.md")):
            text = path.read_text(encoding="utf-8")
            scan = guardrails.scan_document(text)
            if not scan.allowed:
                raise SystemExit(f"{path.name} failed the scan: {scan.findings}")
            stored = rag.ingest(path.name, text, role, "seed")
            print(f"doc: {path.name:<28} role={role:<6} chunks={stored['chunks']}")


if __name__ == "__main__":
    config.validate()
    db.init()
    if "--reset-legacy" in sys.argv:
        seed_legacy()
        audit.record("seed", "legacy_reset", actor="seed")
        print("legacy_user reset to unsalted MD5")
    else:
        seed_users()
        seed_documents()
        audit.record("seed", "complete", actor="seed")
