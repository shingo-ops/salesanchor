#!/usr/bin/env bash
# uninstall.sh — prod2 から中継を外す（root で流す）
# 家（鍵を置いた後なら鍵）と状態の置き場も消える。ops-agent の unit と家には触らない。
set -euo pipefail

if [ "$(id -u)" -ne 0 ]; then
  echo "NG: root で流してください（sudo bash uninstall.sh）" >&2
  exit 1
fi

systemctl stop ops-relay 2>/dev/null || true
systemctl disable ops-relay 2>/dev/null || true
rm -f /etc/systemd/system/ops-relay.service
systemctl daemon-reload
rm -r -- /opt/ops-relay 2>/dev/null || true
rm -r -- /var/lib/ops-relay 2>/dev/null || true

if id ops-agent >/dev/null 2>&1 && getent group ops-guard-sock >/dev/null; then
  gpasswd -d ops-agent ops-guard-sock 2>/dev/null || true
fi
if id ops-relay >/dev/null 2>&1; then
  userdel -r ops-relay 2>/dev/null || true
fi
if getent group ops-guard-sock >/dev/null; then
  groupdel ops-guard-sock 2>/dev/null || true
fi
echo "外しました。確認:"
id ops-relay 2>&1 || true
getent group ops-guard-sock || echo "(組 ops-guard-sock なし)"
