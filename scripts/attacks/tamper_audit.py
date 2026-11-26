#!/usr/bin/env python3
"""Tamper with a COPY of the audit log and show that the hash chain catches it."""
import json
import subprocess

from common import ROOT, banner

SCRIPT = r"""
import json, sqlite3
from app import audit
def copy(path):
    src, dst = sqlite3.connect('/data/gateway.db'), sqlite3.connect(path)
    src.backup(dst); src.close(); return dst
out = {'original': audit.verify()}
c = copy('/tmp/edit.db'); c.execute("UPDATE audit_log SET actor='someone_else' WHERE id=2"); c.commit(); c.close()
out['edited_row'] = audit.verify('/tmp/edit.db')
c = copy('/tmp/del.db'); c.execute('DELETE FROM audit_log WHERE id=2'); c.commit(); c.close()
out['deleted_row'] = audit.verify('/tmp/del.db')
print(json.dumps(out))
"""


def main():
    banner("Audit log tampering (on a copy)")
    run = subprocess.run(["docker", "compose", "exec", "-T", "gateway", "python", "-c", SCRIPT],
                         cwd=ROOT, capture_output=True, text=True)
    if run.returncode:
        raise SystemExit(run.stderr)
    out = json.loads(run.stdout)
    print(f"Untouched log: valid={out['original']['valid']}, {out['original']['entries']} entries")
    for name in ("edited_row", "deleted_row"):
        r = out[name]
        print(f"{name}: valid={r['valid']}, first bad entry={r['first_bad_id']}, problem={r['problem']}")
    ok = out["original"]["valid"] and not out["edited_row"]["valid"] and not out["deleted_row"]["valid"]
    print(f"\nRESULT: tampering detected: {'YES' if ok else 'NO'} (live log not modified)")


if __name__ == "__main__":
    main()
