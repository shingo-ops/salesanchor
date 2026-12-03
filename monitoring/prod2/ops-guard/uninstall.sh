#!/usr/bin/env bash
# uninstall.sh — prod2 から守衛を外す（root で流す）。ops-agent の家には触らない。
set -euo pipefail

if [ "$(id -u)" -ne 0 ]; then
  echo "NG: root で流してください（sudo bash uninstall.sh）" >&2
  exit 1
fi

systemctl disable --now ops-guard 2>/dev/null || true
rm -f /etc/systemd/system/ops-guard.service
rm -r -- /opt/ops-guard 2>/dev/null || true
rm -r -- /etc/ops-guard 2>/dev/null || true
rm -r -- /var/lib/ops-guard 2>/dev/null || true
systemctl daemon-reload
echo "外しました。確認:"
systemctl is-enabled ops-guard 2>&1 || true
