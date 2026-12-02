#!/usr/bin/env bash
# g3-verify.sh — prod2 での確かめ V1〜V6（card-guard-g3.md §5）。root で流す。
# 鍵の値・ファイルの中身は出さない。守衛は enable しない・本番の件は受けない（--probe）。
set -uo pipefail

if [ "$(id -u)" -ne 0 ]; then
  echo "NG: root で流してください" >&2
  exit 1
fi

FAIL=0
res() { # res <番号> <0|1> <詳しさ>
  if [ "$2" -eq 0 ]; then echo "$1 ○ $3"; else echo "$1 × $3"; FAIL=1; fi
}
mode_owner() { stat -c '%a %U:%G' "$1" 2>/dev/null || echo "none"; }

# V1 置けた
en="$(systemctl is-enabled ops-guard 2>/dev/null || true)"
ac="$(systemctl is-active ops-guard 2>/dev/null || true)"
ok=0
[ "${en}" = "disabled" ] && [ "${ac}" = "inactive" ] || ok=1
for f in /opt/ops-guard/ops_guard_waker.py /opt/ops-guard/relay_mcp.py /etc/ops-guard/settings.json; do
  [ "$(mode_owner "${f}")" = "644 root:root" ] || ok=1
done
res V1 "${ok}" "enabled=${en} active=${ac}"

# V2 unit の書き方
vout="$(systemd-analyze verify /etc/systemd/system/ops-guard.service 2>&1)"
vrc=$?
nlines="$(printf '%s\n' "${vout}" | grep -c . || true)"
res V2 "${vrc}" "rc=${vrc} lines=${nlines}"

# V3 本物の守りで確かめる（probe.conf を一時に置いて 1 回だけ流す）
since="$(date '+%Y-%m-%d %H:%M:%S')"
DROP=/run/systemd/system/ops-guard.service.d
mkdir -p "${DROP}"
cat > "${DROP}/probe.conf" <<'PROBE'
[Service]
Restart=no
ExecStart=
ExecStart=/usr/bin/python3 -I /opt/ops-guard/ops_guard_waker.py --probe
PROBE
systemctl daemon-reload
systemctl start ops-guard || true
waited=0
timed_out=0
while :; do
  st="$(systemctl is-active ops-guard 2>/dev/null || true)"
  if [ "${st}" = "inactive" ] || [ "${st}" = "failed" ]; then break; fi
  if [ "${waited}" -ge 300 ]; then
    systemctl stop ops-guard || true
    timed_out=1
    break
  fi
  sleep 1
  waited=$((waited + 1))
done
rm -f "${DROP}/probe.conf"
rmdir "${DROP}" 2>/dev/null || true
systemctl daemon-reload
systemctl reset-failed ops-guard 2>/dev/null || true
probes="$(journalctl -u ops-guard --since "${since}" -o cat --no-pager 2>/dev/null | grep '^probe ' || true)"
printf '%s\n' "${probes}"
# 対として、守りの外（root）では同じ場所が在ることを書く（設計 KG1）
for p in /home/ops-relay /home/ops-agent/.claude/channels/discord/.env; do
  if test -e "${p}"; then echo "root_view ${p} exists=1"; else echo "root_view ${p} exists=0"; fi
done
v3=0
[ "${timed_out}" -eq 0 ] || v3=1
for n in 1 2 3 4 5 6; do
  printf '%s\n' "${probes}" | grep -q "^probe ${n} ○" || v3=1
done
res V3 "${v3}" "waited=${waited}s timed_out=${timed_out}"

# V4 今の担当と中継に影響しない
oa="$(systemctl is-active ops-agent 2>/dev/null || true)"
re="$(systemctl is-enabled ops-relay 2>/dev/null || true)"
ra="$(systemctl is-active ops-relay 2>/dev/null || true)"
ok=0
[ "${oa}" = "active" ] && [ "${re}" = "disabled" ] && [ "${ra}" = "inactive" ] || ok=1
res V4 "${ok}" "ops-agent=${oa} relay_enabled=${re} relay_active=${ra}"

# V5 試しの残り（報告だけ・消さない）
if ls -d /home/ops-agent/guard-trial-runs >/dev/null 2>&1; then
  echo "V5 ○ guard-trial-runs=exists（消していません）"
else
  echo "V5 ○ guard-trial-runs=none"
fi

# V6 後片付け
ok=0
[ ! -e "${DROP}/probe.conf" ] || ok=1
ac="$(systemctl is-active ops-guard 2>/dev/null || true)"
en="$(systemctl is-enabled ops-guard 2>/dev/null || true)"
[ "${ac}" = "inactive" ] && [ "${en}" = "disabled" ] || ok=1
res V6 "${ok}" "active=${ac} enabled=${en}"

exit "${FAIL}"
