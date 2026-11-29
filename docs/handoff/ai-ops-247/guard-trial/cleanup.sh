#!/usr/bin/env bash
# cleanup.sh — 守衛の試しの後片付け（単独でも流せる。run-all.sh の最後からも呼ばれる）
# 正の設計: ../guard-trial-design.md §6。今の担当 ops-agent.service には触らない。
# 流し方: sudo bash cleanup.sh（root）
set -uo pipefail

if [ "$(id -u)" -ne 0 ]; then
  echo "NG: root で流してください（sudo bash cleanup.sh）" >&2
  exit 1
fi

RUNS=/home/ops-agent/guard-trial-runs
OUT="${GUARD_TRIAL_OUT:-/home/ubuntu/ops-guard-trial/out}"
FAIL=0

echo "== 中継の代わりを止める（一時の unit なので止めると消える）=="
systemctl stop ops-relay-trial.service 2>/dev/null || true

echo "== 実行の記録を写す（鍵の頭の形が 0 のファイルだけ。0 でないものは写さず消し、数だけ残す）=="
mkdir -p "${OUT}/runs"
if [ -d "${RUNS}" ]; then
  : > "${OUT}/runs-skipped.txt"
  for f in "${RUNS}"/*; do
    [ -e "${f}" ] || continue
    n="$(grep -o 'sk-ant-' "${f}" 2>/dev/null | wc -l)"
    if [ "${n}" -eq 0 ]; then
      cp "${f}" "${OUT}/runs/$(basename "${f}")"
    else
      echo "$(basename "${f}") sk-ant-の数=${n}（写さずに消した）" >> "${OUT}/runs-skipped.txt"
    fi
  done
  chmod -R a+rX "${OUT}" 2>/dev/null || true
fi

echo "== 3 つの置き場を消す =="
rm -rf /var/lib/ops-relay-trial
rm -rf /opt/ops-guard-trial
rm -rf "${RUNS}"

echo "== 消えたことの確認 =="
for d in /var/lib/ops-relay-trial /opt/ops-guard-trial "${RUNS}"; do
  if [ -e "${d}" ]; then
    echo "NG: ${d} が残っています"
    FAIL=$((FAIL + 1))
  else
    echo "OK: ${d} は無い"
  fi
done
left="$(systemctl list-units 'ops-relay-trial*' --all --no-legend 2>/dev/null | wc -l)"
if [ "${left}" -eq 0 ]; then
  echo "OK: systemctl list-units 'ops-relay-trial*' は 0 件"
else
  echo "NG: ops-relay-trial の unit が ${left} 件残っています"
  FAIL=$((FAIL + 1))
fi
echo "（今の担当 ops-agent.service: $(systemctl is-active ops-agent.service 2>/dev/null)。この台本は触っていません）"
[ "${FAIL}" -eq 0 ] && echo "後片付け: 全部 OK" || echo "後片付け: NG ${FAIL} 件"
exit "${FAIL}"
