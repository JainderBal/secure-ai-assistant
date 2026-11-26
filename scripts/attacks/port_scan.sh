#!/usr/bin/env bash
# Shows what each position in the network can reach. Local project only.
cd "$(dirname "$0")/../.."
pass=0; fail=0
report() { # label expected actual
  if [ "$2" = "$3" ]; then pass=$((pass+1)); mark=OK; else fail=$((fail+1)); mark=UNEXPECTED; fi
  printf '  %-34s %-7s (expected %s) %s\n' "$1" "$3" "$2" "$mark"
}
state() { if [ "$1" -eq 0 ]; then echo open; else echo closed; fi; }

echo "=== Network isolation scan ==="
echo "[1] From the Mac (outside attacker on localhost)"
for t in "8443 open" "8080 closed" "11434 closed" "8000 closed" "443 closed"; do
  set -- $t; nc -z -G 1 127.0.0.1 "$1" >/dev/null 2>&1; report "127.0.0.1:$1" "$2" "$(state $?)"
done

echo "[2] New container on the edge network"
for t in "caddy 443 open" "gateway 8080 closed" "ollama 11434 closed" "chroma 8000 closed"; do
  set -- $t
  docker run --rm --network secure-ai_edge --entrypoint sh secure-ai/caddy:local -c "nc -z -w 2 $1 $2" >/dev/null 2>&1
  report "$1:$2" "$3" "$(state $?)"
done

echo "[3] Compromised Caddy"
for t in "gateway 8080 open" "ollama 11434 closed" "chroma 8000 closed"; do
  set -- $t
  docker compose exec -T caddy sh -c "nc -z -w 2 $1 $2" >/dev/null 2>&1
  report "$1:$2" "$3" "$(state $?)"
done

PROBE='import socket,sys; socket.create_connection((sys.argv[1],int(sys.argv[2])),3)'
echo "[4] Compromised gateway (needs the data tier; has no internet)"
for t in "ollama 11434 open" "chroma 8000 open" "1.1.1.1 443 closed"; do
  set -- $t
  docker compose exec -T gateway python -c "$PROBE" "$1" "$2" >/dev/null 2>&1
  report "$1:$2" "$3" "$(state $?)"
done

echo "[5] Compromised Ollama (data tier egress)"
docker compose exec -T ollama timeout 4 bash -c '</dev/tcp/1.1.1.1/443' >/dev/null 2>&1
report "internet 1.1.1.1:443" closed "$(state $?)"

echo; echo "RESULT: $pass as expected, $fail unexpected"
[ "$fail" -eq 0 ]
