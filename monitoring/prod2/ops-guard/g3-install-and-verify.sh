#!/usr/bin/env bash
# g3-install-and-verify.sh — PO が流す 1 本（root）。置く → 中継の置き直し → 確かめ V1〜V6。
# enable しない・鍵は使わない。出力は自分の場所の 1 つ上の v-out.txt にも追記する。
set -uo pipefail

HERE="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")" && pwd)"
TOP="$(dirname "${HERE}")"
OUT="${TOP}/v-out.txt"

stage() { # stage <名前> <命令...>
  local name="$1"
  shift
  echo "== ${name} =="
  "$@"
  local rc=$?
  echo "rc=${rc}"
  return "${rc}"
}

run_all() {
  stage install bash "${HERE}/install.sh" || { echo "stopped_at=install"; return 1; }
  stage relay-install bash "${TOP}/ops-relay/install.sh" || { echo "stopped_at=relay-install"; return 1; }
  stage g3-verify bash "${HERE}/g3-verify.sh"
}

run_all 2>&1 | tee -a "${OUT}"
exit "${PIPESTATUS[0]}"
