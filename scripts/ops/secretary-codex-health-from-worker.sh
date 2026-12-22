#!/usr/bin/env bash
# 受信箱の翻訳 便1: celery-worker の容器から secretary-codex の /health に届くかを読む。
# PO が手元で `!` で流す。AI は流さない。読むだけ。
# 出すのは ready の1行だけ。届かない時は exit 1。
# 接続先・鍵は scripts/ops/secretary-codex-login.sh と同じ（AGENTS.md「VPS 直作業禁止」）。
set -euo pipefail

SSH_OPTS=(-F /dev/null -i "$HOME/.ssh/manual-only/id_ed25519" -o IdentitiesOnly=yes)
HOST="ubuntu@49.212.137.46"

ssh "${SSH_OPTS[@]}" "$HOST" 'bash -s' <<'EOF'
set -euo pipefail
ids="$(docker ps -q --filter label=com.docker.compose.service=celery-worker)"
n="$(printf '%s' "$ids" | grep -c . || true)"
if [ "$n" -ne 1 ]; then
  echo "celery-worker の容器が1つでない: $n" >&2
  exit 1
fi
docker exec "$ids" python -c 'import json, urllib.request; r = urllib.request.urlopen("http://secretary-codex:8090/health", timeout=10); print("ready=" + str(json.load(r)["ready"]).lower())'
EOF
