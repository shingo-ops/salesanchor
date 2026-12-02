#!/usr/bin/env bash
# install.sh — prod2 に中継を「置く」（動かさない・enable しない・鍵に触らない）
# root で流す。何度流しても同じ結果。正本: monitoring/prod2/ops-relay/（このファイルのあるところ）
# 設計: docs/handoff/ai-ops-247/card-guard-g2.md §2-6
set -euo pipefail

if [ "$(id -u)" -ne 0 ]; then
  echo "NG: root で流してください（sudo bash install.sh）" >&2
  exit 1
fi
if ! id ops-agent >/dev/null 2>&1; then
  echo "NG: 利用者 ops-agent がありません。止めます。" >&2
  exit 1
fi

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
for f in ops_relay.py ops-relay.service; do
  if [ ! -f "${SRC}/${f}" ]; then
    echo "NG: ${SRC}/${f} がありません。止めます。" >&2
    exit 1
  fi
done

getent group ops-guard-sock >/dev/null || groupadd --system ops-guard-sock
if ! id ops-relay >/dev/null 2>&1; then
  useradd --system --user-group --create-home --home-dir /home/ops-relay --shell /usr/sbin/nologin ops-relay
fi
chmod 0700 /home/ops-relay

usermod -aG ops-guard-sock ops-agent

install -d -o root -g root -m 0755 /opt/ops-relay
install -o root -g root -m 0644 "${SRC}/ops_relay.py" /opt/ops-relay/ops_relay.py
install -o root -g root -m 0644 "${SRC}/ops-relay.service" /etc/systemd/system/ops-relay.service
systemctl daemon-reload

echo "置きました（enable も start もしていません）:"
echo -n "is-enabled: "; systemctl is-enabled ops-relay || true
echo -n "is-active: "; systemctl is-active ops-relay || true
id ops-relay
getent group ops-guard-sock
ls -l /opt/ops-relay/ops_relay.py /etc/systemd/system/ops-relay.service
