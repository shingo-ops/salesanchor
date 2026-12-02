#!/usr/bin/env bash
# build-on-github 便2（docs/handoff/build-on-github/design.md §12 便2 9.・§26）。
# prod1 で .env の必須の 5 つの指紋と、在れば secretary-codex の指紋を倉庫から受け取る。組み立てはしない。箱には触らない。
# 使い方（deploy.yml の Step 3 から）: GHCR_USER と GHCR_PULL_TOKEN を env で渡して bash scripts/deploy/pull-images.sh
set -euo pipefail
cd "${REPO_DIR:-/home/ubuntu/salesanchor}"
docker compose version
# 守り（K1・§26-1 5.）: 本番の compose に build: が 1 つも無いこと
_nb="$(docker compose config --format json | python3 -c 'import json,sys;print(sum(1 for s in json.load(sys.stdin)["services"].values() if "build" in s))')"
if [ "${_nb}" != "0" ]; then
  echo "❌ compose に build: を持つサービスが ${_nb} 個ある（本番では 0 のはず。override が読まれていないか確かめる）"
  exit 1
fi
_refs=()
for _k in BACKEND_IMAGE FRONTEND_IMAGE GEMINI_EGRESS_IMAGE GHA_EXPORTER_IMAGE SECRETARY_AGENT_IMAGE; do
  _v="$(grep -m1 "^${_k}=" .env | cut -d= -f2- || true)"
  if ! [[ "${_v}" =~ ^ghcr\.io/[a-z0-9-]+/salesanchor-[a-z0-9-]+@sha256:[0-9a-f]{64}$ ]]; then
    echo "❌ .env の ${_k} の形が違う"
    exit 1
  fi
  _refs+=("${_v}")
done
if [ -z "${GHCR_PULL_TOKEN:-}" ] || [ -z "${GHCR_USER:-}" ]; then
  echo "❌ GHCR_PULL_TOKEN か GHCR_USER が空（GitHub の secret と Variables を確かめる）"
  exit 1
fi
# 鍵は受け取りの間だけ置く（design.md §23・§26-1 7.）
trap 'docker logout ghcr.io >/dev/null 2>&1 || true' EXIT
printf '%s' "${GHCR_PULL_TOKEN}" | docker login ghcr.io -u "${GHCR_USER}" --password-stdin >/dev/null
for _r in "${_refs[@]}"; do
  _ok=false
  for _a in 1 2 3; do
    if docker pull -q "${_r}" >/dev/null; then _ok=true; break; fi
    echo "pull attempt ${_a} failed (${_r##*/}). 15秒後にリトライ..."
    sleep "${PULL_RETRY_SLEEP:-15}"
  done
  if [ "${_ok}" != "true" ]; then
    echo "❌ ${_r##*/} を 3 回受け取れませんでした"
    exit 1
  fi
  echo "pulled ${_r##*/}"
done
echo "pull ok (5 images)"
# secretary-codex（付け足しの機能・design.md §26-8）: 行が在れば受け取る。受け取れなくても本体は止めない。
# 受け取れなかった指紋を .env に残さない（§26-1 3.）: その 1 行だけ控えの行に戻す（控えに無ければ消すだけ）。
_sc="$(grep -m1 '^SECRETARY_CODEX_IMAGE=' .env | cut -d= -f2- || true)"
if [ -n "${_sc}" ]; then
  _sc_ok=false
  if [[ "${_sc}" =~ ^ghcr\.io/[a-z0-9-]+/salesanchor-secretary-codex@sha256:[0-9a-f]{64}$ ]]; then
    for _a in 1 2 3; do
      if docker pull -q "${_sc}" >/dev/null; then _sc_ok=true; break; fi
      echo "pull attempt ${_a} failed (secretary-codex). 15秒後にリトライ..."
      sleep "${PULL_RETRY_SLEEP:-15}"
    done
  fi
  if [ "${_sc_ok}" = "true" ]; then
    echo "pulled ${_sc##*/}"
  else
    echo "::warning::secretary-codex の完成品を受け取れませんでした（本体の反映は続けます。.env のその行は控えに戻します）"
    sed -i '/^SECRETARY_CODEX_IMAGE=/d' .env
    grep '^SECRETARY_CODEX_IMAGE=' .deploy_prev_images.env >> .env 2>/dev/null || true
  fi
fi

# 電話秘書の受付（ADR-1094 第2段）: 中身は組織の非公開リポジトリへ移したので、
# 専用の完成品を倉庫から受け取る。居場所は環境変数 PHONE_SECRETARY_IMAGE
# （deploy.yml が GitHub の変数から渡す。決め打ちは書かない）。
#
# ここで受け取る理由（#5863 の実測で分かったこと）: 倉庫の鍵は「受け取りの間だけ」
# 置く作法で、この処理が終わると必ずログアウトする。だから受付を起こす段で
# docker pull しても**ログインしていない**ので必ず失敗する。鍵をもう1か所に
# 渡すのではなく、ログインしているこの段でまとめて受け取る。
#
# 付け足しの機能なので、受け取れなくても本体の反映は止めない（secretary-codex と同じ作法）。
# 受け取れなかったときは、受付を起こす段が従来の完成品（BACKEND_IMAGE）で起こす。
if [ -n "${PHONE_SECRETARY_IMAGE:-}" ]; then
  _ps_ok=false
  for _a in 1 2 3; do
    if _err="$(docker pull -q "${PHONE_SECRETARY_IMAGE}" 2>&1)"; then
      _ps_ok=true
      break
    fi
    # 失敗の理由を必ず残す（握りつぶすと原因が分からない＝#5863 で踏んだ）。
    echo "pull attempt ${_a} failed (phone-secretary): ${_err}"
    sleep "${PULL_RETRY_SLEEP:-15}"
  done
  if [ "${_ps_ok}" = "true" ]; then
    echo "pulled phone-secretary の完成品"
  else
    echo "::warning::電話秘書の専用の完成品を受け取れませんでした（受付は従来の完成品で起こします。本体の反映は続けます）"
  fi
fi

# 開発の依頼口（devreception）: ChatGPT から Claude Code への開発依頼を受ける受付。
# 中身は組織の非公開リポジトリ GEN-RYU-System/phone-secretary の devreception/。
# 居場所は環境変数 PHONE_SECRETARY_DEVRECEPTION_IMAGE（deploy.yml が GitHub の
# 変数から渡す。決め打ちは書かない）。
#
# 電話秘書の受付と同じ理由でここで受け取る: 倉庫の鍵は「受け取りの間だけ」置く
# 作法なので、容器を起こす段で docker pull してもログインしておらず必ず失敗する。
#
# 付け足しの機能なので、受け取れなくても本体の反映は止めない。受け取れなかった
# ときは、起こす段が警告を出して何もしない（開発の依頼が使えないだけで、本体の
# アプリと電話秘書には影響しない）。
if [ -n "${PHONE_SECRETARY_DEVRECEPTION_IMAGE:-}" ]; then
  _dr_ok=false
  for _a in 1 2 3; do
    if _err="$(docker pull -q "${PHONE_SECRETARY_DEVRECEPTION_IMAGE}" 2>&1)"; then
      _dr_ok=true
      break
    fi
    # 失敗の理由を必ず残す（握りつぶすと原因が分からない）。
    echo "pull attempt ${_a} failed (devreception): ${_err}"
    sleep "${PULL_RETRY_SLEEP:-15}"
  done
  if [ "${_dr_ok}" = "true" ]; then
    echo "pulled devreception の完成品"
  else
    echo "::warning::開発の依頼口の完成品を受け取れませんでした（開発の依頼は使えませんが、本体の反映と電話秘書は続けます）"
  fi
fi
exit 0
