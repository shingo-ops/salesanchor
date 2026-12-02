#!/usr/bin/env bash
# install.sh — prod2 に守衛（起こし役・中継の道具・設定・unit）を「置く」（enable も start もしない）
# root で流す。何度流しても同じ結果。正本: monitoring/prod2/ops-guard/（このファイルのあるところ）
# 設計: docs/handoff/ai-ops-247/card-guard-g3.md §2-7
set -euo pipefail

if [ "$(id -u)" -ne 0 ]; then
  echo "NG: root で流してください（sudo bash install.sh）" >&2
  exit 1
fi
if ! id ops-agent >/dev/null 2>&1; then
  echo "NG: 利用者 ops-agent がありません。止めます。" >&2
  exit 1
fi
if ! getent group ops-guard-sock >/dev/null; then
  echo "NG: 組 ops-guard-sock がありません（便 G2 が先）。止めます。" >&2
  exit 1
fi
if [ ! -f /opt/ops-relay/ops_relay.py ]; then
  echo "NG: /opt/ops-relay/ops_relay.py がありません（便 G2 が先）。止めます。" >&2
  exit 1
fi

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
for f in ops_guard_waker.py relay_mcp.py settings.json ops-guard.service; do
  if [ ! -f "${SRC}/${f}" ]; then
    echo "NG: ${SRC}/${f} がありません。止めます。" >&2
    exit 1
  fi
done

install -d -o root -g root -m 0755 /opt/ops-guard
install -o root -g root -m 0644 "${SRC}/ops_guard_waker.py" /opt/ops-guard/ops_guard_waker.py
install -o root -g root -m 0644 "${SRC}/relay_mcp.py" /opt/ops-guard/relay_mcp.py
install -d -o root -g root -m 0755 /etc/ops-guard
install -o root -g root -m 0644 "${SRC}/settings.json" /etc/ops-guard/settings.json
install -o root -g root -m 0644 "${SRC}/ops-guard.service" /etc/systemd/system/ops-guard.service
systemctl daemon-reload

echo "置きました（enable も start もしていません）:"
echo -n "is-enabled: "; systemctl is-enabled ops-guard || true
echo -n "is-active: "; systemctl is-active ops-guard || true
ls -l /opt/ops-guard /etc/ops-guard/settings.json /etc/systemd/system/ops-guard.service
