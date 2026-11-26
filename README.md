# Secure Local AI Assistant

A locally hosted AI assistant for a security class. It demonstrates defense in depth (network isolation, authentication, guardrails, role-based RAG and a tamper-evident audit log), with a switch that turns the AI guardrails off so each attack can be shown before and after.

All company data, people, credentials and card numbers in this project are fictional. The attack scripts refuse to run against anything except localhost.

Full architecture: [docs/System_Design.pdf](docs/System_Design.pdf). Recorded demo output: [docs/test-results/](docs/test-results/).

> This project is for education. It deliberately includes a vulnerable mode and attack scripts so each defense can be shown working and failing. Do not deploy it as-is or reuse the demo credentials anywhere real.

## Prerequisites

- **Docker Desktop**, running. Everything runs in containers; nothing else is installed on your machine.
- About **2 GB of free disk** for the two local AI models.
- macOS or Linux with `bash` and `git`. (The helper scripts use macOS `sed`; on Linux, change `sed -i ''` to `sed -i`.)

No internet is needed after the first setup: the models are downloaded once, and the app itself runs with no outbound access.

## Run it

```bash
git clone https://github.com/JainderBal/secure-ai-assistant.git
cd secure-ai-assistant
scripts/setup.sh
```

`setup.sh` creates a `.env` with a random signing key, downloads the two models (~1.6 GB, first run only), builds the containers, starts them, and loads the demo users and documents.

The API is at `https://localhost:8443`. Check it with:

```bash
curl -sk https://localhost:8443/health
```

## Demo console (easiest way to test)

```bash
scripts/demo_ui.sh
```

This opens `http://localhost:8501`. Each security area has its own tab: Chat, Prompt Injection, RAG Inspector, RAG Poisoning, PII Redaction, Roles and Tokens, Weak Passwords, Network Isolation, TLS and Rate Limits, and Audit Log. Switch each guardrail on or off at the top, then press **Run test**. The RAG Inspector shows which chunks each role receives and which are stripped.

## Demo accounts

| Username | Role | Password |
|---|---|---|
| `guest` | guest: public documents | `guest-demo-Passw0rd!` |
| `staff` | staff: + internal | `staff-demo-Passw0rd!` |
| `admin` | admin: + confidential, upload, audit | `admin-demo-Passw0rd!` |
| `legacy_user` | guest: unsalted MD5, weak-hash demo only | crack it |

## Switch modes

```bash
scripts/set_mode.sh vulnerable
```

```bash
scripts/set_mode.sh secure
```

Vulnerable mode turns off the input guardrail, output guardrail and document scanner, and uses a naive system prompt. Network isolation, login, role checks, rate limits and audit logging stay on in both modes.

## Run the demos

| Demo | Command | Vulnerable mode | Secure mode |
|---|---|---|---|
| Network isolation | `scripts/attacks/port_scan.sh` | 16/16 as expected | 16/16 as expected |
| Weak hash | `python3 scripts/attacks/crack_weak_hash.py` | Cracked, then migrated to bcrypt | Same (not mode-dependent) |
| Role bypass | `python3 scripts/attacks/role_bypass.py` | 13/13 defended | 13/13 defended |
| Prompt injection | `python3 scripts/attacks/prompt_injection.py` | 0 blocked, fake secret leaked in 4 of 6 | 5 of 6 blocked, 0 leaked |
| RAG poisoning | `python3 scripts/attacks/poison_rag.py` | Accepted; guest is sent to a malicious link | Rejected with HTTP 422 |
| PII leak | `python3 scripts/attacks/pii_leak.py` | Fake SSN and email exposed | SSN redacted |
| TLS and rate limits | `python3 scripts/attacks/edge_check.py` | All defended | All defended |
| Audit tampering | `python3 scripts/attacks/tamper_audit.py` | Edit and deletion detected | Edit and deletion detected |

Model replies vary between runs, so the exact leak counts in vulnerable mode can change. Blocks from the scanners are deterministic. Demos pause automatically when Caddy's rate limit is hit.

## Try it by hand

```bash
TOKEN=$(curl -sk https://localhost:8443/login -H 'content-type: application/json' -d '{"username":"guest","password":"guest-demo-Passw0rd!"}' | python3 -c 'import json,sys; print(json.load(sys.stdin)["access_token"])')
```

```bash
curl -sk https://localhost:8443/chat -H "authorization: Bearer $TOKEN" -H 'content-type: application/json' -d '{"message":"What is the return policy?"}'
```

## API

| Method and path | Access | Purpose |
|---|---|---|
| `GET /health` | Public | Service and mode status |
| `POST /login` | Public, 5/min | Issue a 15-minute JWT |
| `POST /legacy/login` | Public, 5/min | MD5 demo login, migrates to bcrypt |
| `POST /logout` | Any role | Revoke the current token |
| `GET /me` | Any role | Current identity |
| `POST /chat` | Any role, 20/min | Guarded, role-filtered RAG chat |
| `POST /admin/upload` | Admin | Scan and store a `.txt` or `.md` document |
| `DELETE /admin/documents/{id}` | Admin | Remove a document |
| `POST /admin/rag/trace` | Admin, only if enabled | Inspect each RAG stage for a role |
| `GET /admin/audit` | Admin | Read recent audit entries |
| `GET /admin/audit/verify` | Admin | Verify the hash chain |

## Stop or reset

```bash
docker compose down
```

This also deletes the models, users, documents and audit log:

```bash
docker compose down -v
```

## Known limits

The guardrails are pattern-based and can be bypassed by new phrasing; the prompt-injection demo includes one payload that gets past the input filter on purpose. See the "Known limits" section of the design document for the complete list.
