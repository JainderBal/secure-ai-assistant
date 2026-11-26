"""Tamper-evident audit log: each entry's hash covers the previous entry's hash.

Limits (see the design doc): an attacker with write access who recomputes every
later hash, or who deletes only the newest rows, is not caught unless the head
hash has been copied somewhere they cannot reach.
"""
import hashlib
import json
import sys
from datetime import datetime, timezone

from . import db

GENESIS = "0" * 64


def _digest(entry_id, ts, event, outcome, actor, role, ip, detail, prev_hash) -> str:
    canonical = json.dumps(
        [entry_id, ts, event, outcome, actor, role, ip, detail, prev_hash],
        separators=(",", ":"),
        ensure_ascii=True,
    )
    return hashlib.sha256(canonical.encode()).hexdigest()


def record(event: str, outcome: str, actor=None, role=None, ip=None, **detail) -> str:
    """Append one entry. The write lock makes read-previous + insert atomic."""
    ts = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
    detail_json = json.dumps(detail, sort_keys=True, separators=(",", ":"))
    with db.session() as conn:
        conn.execute("BEGIN IMMEDIATE")
        try:
            last = conn.execute(
                "SELECT id, entry_hash FROM audit_log ORDER BY id DESC LIMIT 1"
            ).fetchone()
            entry_id = last["id"] + 1 if last else 1
            prev_hash = last["entry_hash"] if last else GENESIS
            entry_hash = _digest(
                entry_id, ts, event, outcome, actor, role, ip, detail_json, prev_hash
            )
            conn.execute(
                "INSERT INTO audit_log VALUES (?,?,?,?,?,?,?,?,?,?)",
                (entry_id, ts, event, outcome, actor, role, ip, detail_json, prev_hash, entry_hash),
            )
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
    return entry_hash


def verify(path: str | None = None) -> dict:
    """Walk the chain and report the first entry that does not check out."""
    expected_prev, expected_id, count = GENESIS, 1, 0
    with db.session(path) as conn:
        for row in conn.execute("SELECT * FROM audit_log ORDER BY id"):
            problem = None
            if row["id"] != expected_id:
                problem = "missing_entry"
            elif row["prev_hash"] != expected_prev:
                problem = "broken_link"
            elif row["entry_hash"] != _digest(
                row["id"], row["ts"], row["event"], row["outcome"], row["actor"],
                row["role"], row["ip"], row["detail"], row["prev_hash"],
            ):
                problem = "content_modified"
            if problem:
                return {"valid": False, "entries": count, "first_bad_id": row["id"], "problem": problem}
            expected_prev, expected_id, count = row["entry_hash"], expected_id + 1, count + 1
    return {"valid": True, "entries": count, "first_bad_id": None, "head": expected_prev}


def recent(limit: int = 50) -> list[dict]:
    with db.session() as conn:
        rows = conn.execute("SELECT * FROM audit_log ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return [{**dict(r), "detail": json.loads(r["detail"])} for r in rows]


if __name__ == "__main__":
    print(json.dumps(verify(sys.argv[1] if len(sys.argv) > 1 else None)))
