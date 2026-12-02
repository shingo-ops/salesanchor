#!/usr/bin/env bash
# put-keys.sh — 守衛の鍵と Discord の webhook を置く（PO 本人が自分の端末で `sudo bash put-keys.sh` を流し、見えない入力に貼る）
# 形は docs/handoff/ai-ops-247/trial-install/03b-put-discord-keys.sh に倣う。
# 鍵の値は表示しない・記録に出さない。set -x は使わない。
set -euo pipefail

if [ "$(id -u)" -ne 0 ]; then
  echo "NG: root で流してください（sudo bash put-keys.sh）" >&2
  exit 1
fi
if ! id ops-relay >/dev/null 2>&1; then
  echo "NG: 利用者 ops-relay がありません。install.sh を先に流してください。" >&2
  exit 1
fi

D=/home/ops-relay
if [ -L "${D}" ]; then
  echo "NG: ${D} がシンボリックリンクです。止めます。" >&2
  exit 1
fi

read -rs -p "守衛の鍵を貼って Enter（画面に出ません）: " TOKEN
echo
TOKEN="${TOKEN#"${TOKEN%%[![:space:]]*}"}"
TOKEN="${TOKEN%"${TOKEN##*[![:space:]]}"}"
if [[ "${TOKEN}" =~ [[:space:]] ]]; then
  echo "NG: 値の中に空白があります。止めます。" >&2
  exit 1
fi
if [ -z "${TOKEN}" ]; then
  echo "NG: 守衛の鍵が空です。止めます。" >&2
  exit 1
fi
read -rs -p "Discord の webhook を貼って Enter（画面に出ません）: " HOOK
echo
HOOK="${HOOK#"${HOOK%%[![:space:]]*}"}"
HOOK="${HOOK%"${HOOK##*[![:space:]]}"}"
if [[ "${HOOK}" =~ [[:space:]] ]]; then
  echo "NG: 値の中に空白があります。止めます。" >&2
  exit 1
fi
if [ -z "${HOOK}" ]; then
  echo "NG: webhook が空です。止めます。" >&2
  exit 1
fi

for f in "${D}/guard-token" "${D}/discord-webhook"; do
  if [ -L "${f}" ]; then
    echo "NG: ${f} がシンボリックリンクです。止めます。" >&2
    exit 1
  fi
done

umask 077
TMP_T="$(mktemp "${D}/.tmp.XXXXXX")"
TMP_H="$(mktemp "${D}/.tmp.XXXXXX")"
trap 'rm -f "${TMP_T}" "${TMP_H}"' EXIT
printf '%s\n' "${TOKEN}" > "${TMP_T}"
printf '%s\n' "${HOOK}" > "${TMP_H}"
chown ops-relay:ops-relay "${TMP_T}" "${TMP_H}"
chmod 600 "${TMP_T}" "${TMP_H}"
mv -fT "${TMP_T}" "${D}/guard-token"
mv -fT "${TMP_H}" "${D}/discord-webhook"

unset TOKEN HOOK
echo "置きました（持ち主と権限だけ表示。中身は出しません）:"
ls -l "${D}/guard-token" "${D}/discord-webhook"
