#!/usr/bin/env bash
# scripts/dev/executor-preflight.sh
# 実行役(Claude Code / Codex / 将来のエージェント)が作業開始前に必ず1回叩く preflight。
# 目的: 「gh無効」系で深い所で詰まる前に、ネット / gh認証 / git identity を数秒で切り分ける。
# 使い方(リポジトリ root で):
#   ./scripts/dev/executor-preflight.sh             # 確認＋安全な範囲で自動修復
#   ./scripts/dev/executor-preflight.sh --check      # 確認のみ(修復しない)
#   ./scripts/dev/executor-preflight.sh --for-recon  # 上記に加え、作業ツリーが
#                                                     # origin/main から1コミットでも
#                                                     # 遅れていたら赤にする（調査役に
#                                                     # 「いまの姿」として読ませる前に使う）
# タスク先頭で `./scripts/dev/executor-preflight.sh || exit 1` とすればゲートに使える。
# 終了コード: 全OK=0 / 失敗あり=1

set -uo pipefail

EXPECTED_USER="shingo-cc"
MODE="fix"
FOR_RECON=0
for arg in "$@"; do
  case "$arg" in
    --check) MODE="check" ;;
    --for-recon) FOR_RECON=1 ;;
  esac
done

fail=0
ok()   { printf '  [OK]   %s\n' "$1"; }
warn() { printf '  [warn] %s\n' "$1"; }
bad()  { printf '  [FAIL] %s\n' "$1"; fail=1; }

echo "== executor preflight (identity=${EXPECTED_USER}, mode=${MODE}) =="

# 1) ネット到達(実行役サンドボックスの通信遮断を検知)
echo "[1/3] network -> api.github.com"
if curl -sf --max-time 8 -I https://api.github.com >/dev/null 2>&1; then
  ok "GitHub API 到達"
else
  bad "GitHub API に到達不可。Mac回線ではなく実行役サンドボックスの通信OFFが濃厚。"
  echo "       => Codexをネット有効で起動 (信頼repo内: codex --sandbox danger-full-access / または config の network_access=true)"
fi

# 2) gh 認証 = shingo-cc
echo "[2/3] gh auth = ${EXPECTED_USER}"
if gh auth status --active 2>&1 | grep -qF "account ${EXPECTED_USER}"; then
  ok "gh は ${EXPECTED_USER}"
elif [ "$MODE" = "fix" ]; then
  warn "gh の active account が ${EXPECTED_USER} でない。gh auth switch で切り替え試行..."
  # 3アカウント同居環境では、login ではなく active account の明示切替を使う。
  if gh auth switch --hostname github.com --user "${EXPECTED_USER}" >/dev/null 2>&1; then
    if gh auth status --active 2>&1 | grep -qF "account ${EXPECTED_USER}"; then
      ok "gh auth switch 成功: gh は ${EXPECTED_USER}"
    else
      bad "gh auth switch 後も active account が ${EXPECTED_USER} にならず。gh auth status --active を確認。"
    fi
  else
    bad "gh auth switch --hostname github.com --user ${EXPECTED_USER} に失敗。gh auth status --active で現状を確認。"
  fi
else
  bad "gh が ${EXPECTED_USER} でない。対策: gh auth switch --hostname github.com --user ${EXPECTED_USER}"
fi

# 3) git identity = shingo-cc
echo "[3/3] git config user.name = ${EXPECTED_USER}"
git_user="$(git config user.name 2>/dev/null || true)"
if [ "$git_user" = "$EXPECTED_USER" ]; then
  ok "git user.name は ${EXPECTED_USER}"
elif [ "$MODE" = "fix" ]; then
  if git config user.name "$EXPECTED_USER" 2>/dev/null; then
    ok "git user.name を ${EXPECTED_USER} に設定"
  else
    bad "git user.name を設定できず(リポジトリ内で実行しているか確認)。"
  fi
else
  bad "git user.name が ${EXPECTED_USER} でない(現在: ${git_user:-未設定})。"
fi
[ -z "$(git config user.email 2>/dev/null || true)" ] && warn "git user.email 未設定。shingo-cc 対応アドレスを設定推奨。"

# 4) 長命ブランチ(main)の存在確認
echo "[4/4] long-lived branch -> origin/main"
remote_heads="$(git ls-remote --heads origin main 2>/dev/null || true)"
if printf '%s\n' "$remote_heads" | grep -q $'\trefs/heads/main'; then
  ok "origin/main は存在"
else
  bad "origin/main が欠落。main は消失させない運用に戻してから再実行。"
fi

# 5) 作業ツリーの鮮度: いま居る HEAD が origin/main から何コミット遅れているか
# (誤り#1: 参照用の作業ツリーが170コミット遅れたまま調査役に読ませた再発防止。
#  設計: docs/handoff/agent-mistake-guards/design.md 判断2)
# 既定では表示のみで止めない(作業中の枝は遅れていて当たり前なので誤判定になる)。
# --for-recon のときだけ、1コミットでも遅れていたら赤にする
# (調査役に「いまの姿」として読ませる作業ツリーは完全に最新でなければならないため)。
#
# 独立審査M-5対応: 「遅れ」(HEAD..origin/main)だけでは、HEADがorigin/mainより
# 先行している(未pushのローカルコミットがある)場合も未保存の変更がある場合も0のままで、
# 「作業ツリーはorigin/mainと同じ」と事実と違う断定をしてしまう。
# --for-reconでは「遅れ0 かつ 先行0 かつ 未保存0」のときだけOKにする。
echo "[fresh] HEAD -> origin/main"
git fetch origin main --quiet 2>/dev/null
behind_head="$(git rev-list --count HEAD..origin/main 2>/dev/null || true)"
ahead_head="$(git rev-list --count origin/main..HEAD 2>/dev/null || true)"
dirty_count="$(git status --porcelain 2>/dev/null | grep -c . || true)"
[ -z "$dirty_count" ] && dirty_count=0

if [ -z "$behind_head" ] || [ -z "$ahead_head" ]; then
  echo "  [INFO] HEAD が origin/main から何コミット遅れているか判定できず(fetch/rev-list 失敗)"
  [ "$FOR_RECON" -eq 1 ] && bad "--for-recon: 鮮度を判定できないため赤にします。"
else
  echo "  [INFO] HEAD は origin/main より ${behind_head} コミット遅れ"
  echo "  [INFO] HEAD は origin/main より ${ahead_head} コミット先行"
  echo "  [INFO] 未保存の変更 ${dirty_count} 件"
  if [ "$FOR_RECON" -eq 1 ]; then
    reasons=""
    [ "$behind_head" -gt 0 ] && reasons="${reasons}遅れ${behind_head}件 "
    [ "$ahead_head" -gt 0 ] && reasons="${reasons}先行${ahead_head}件 "
    [ "$dirty_count" -gt 0 ] && reasons="${reasons}未保存${dirty_count}件 "
    if [ -n "$reasons" ]; then
      bad "--for-recon: 作業ツリーが origin/main と一致していません(${reasons})。調査役に『いまの姿』として読ませる前に、遅れ・先行を解消し、変更を保存してください。"
    else
      ok "--for-recon: 作業ツリーは origin/main と同じ(遅れ0・先行0・未保存0)"
    fi
  fi
fi

echo "=============================================="
if [ "$fail" -eq 0 ]; then
# --- G2.2: 本店鮮度検査（警告のみ・停止しない。設計: docs/specs/ledger-guard/design-g2.md §G2.2） ---
GIT_COMMON_DIR="$(git rev-parse --git-common-dir 2>/dev/null)"
if [[ "${GIT_COMMON_DIR}" = /* ]]; then HONTEN="$(dirname "${GIT_COMMON_DIR}")"; else HONTEN="$(git rev-parse --show-toplevel 2>/dev/null)"; fi
git -C "${HONTEN}" fetch --prune --quiet 2>/dev/null || true
BEHIND="$(git -C "${HONTEN}" rev-list --count HEAD..origin/main 2>/dev/null || echo 0)"
FRESH_THRESHOLD="${G22_THRESHOLD:-30}"
if [ "${BEHIND}" -gt "${FRESH_THRESHOLD}" ]; then
  echo "[G2.2 WARN] 本店(${HONTEN})が origin/main より ${BEHIND} コミット遅れています"
  DIRTY="$(git -C "${HONTEN}" status --porcelain | grep -vc "active-work" || true)"
  if [ "${DIRTY}" -gt 0 ]; then
    echo "[G2.2 WARN] 本店に台帳以外の未保存 ${DIRTY} 件あり — ff-pull不能の可能性。本店掃除便を検討してください"
  else
    echo "[G2.2 INFO] 未保存は台帳系のみ — 本店で git pull --ff-only origin main で追従可能"
  fi
fi
  echo "PREFLIGHT OK — 作業続行可"
  exit 0
else
  echo "PREFLIGHT FAIL — 上の対策を実施し再実行(深追いしない)"
  exit 1
fi
