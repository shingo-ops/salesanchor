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
#
# 独立審査(4回目)H-1対応: 上の仕組み（誤り#1の再発防止そのもの）が、fetch失敗時に
# fail-openしていた。この端末は25本のworktreeが1つの .git を共有しており、
# 他セッションのfetch中は refs/remotes/origin/main.lock が握られて fetch が失敗する
# (rc!=0)が、ls-remote等の読み取りは通るため気づきにくい。fetchが失敗しても
# 古いローカルのorigin/main参照でrev-listは成功してしまうため、終了コードを
# 見ずに進むと「取得できなかった」ことを見逃したまま「origin/mainと同じ」という
# 嘘の[OK]を返してしまう(Plannerが.lockで実証)。
# → git fetch の終了コードを記録し、失敗時は(1)既定でも必ず警告を表示する
#   (2)--for-reconのときは理由(遅れ・先行・未保存)に関わらず赤にする
#   (3)[OK] … origin/mainと同じ、を絶対に出さない。
#
# 独立審査(4回目)L-3対応: 「--check(確認のみ・修復しない)」と謳いながら、この節は
# MODEを見ずに無条件でgit fetchしており、25本のworktreeが共有するrefs/remotes/origin/mainを
# 書き換えてしまっていた(--checkの説明と矛盾・他セッションへの副作用)。
# --checkかつ--for-reconでないときだけfetchを飛ばし、手元のref基準であることを明示する。
# 既定（引数なし）と --for-recon のときは、従来どおりfetchする。
echo "[fresh] HEAD -> origin/main"
if [ "$MODE" = "check" ] && [ "$FOR_RECON" -ne 1 ]; then
  echo "  [INFO] （--check のため取得せず、表示は手元の ref 基準）"
  fetch_rc=0
else
  git fetch origin main --quiet 2>/dev/null
  fetch_rc=$?
  if [ "$fetch_rc" -ne 0 ]; then
    warn "git fetch origin main に失敗しました(終了コード ${fetch_rc})。以下に表示する遅れ・先行・未保存は取得できなかった時点の古い情報の可能性があります。"
  fi
fi
# 独立審査(5回目)M-2対応: 短縮名 origin/main は refs/tags/origin/main を
# refs/remotes/origin/main より先に解決するため、`git tag origin/main HEAD` を作るだけで
# 「遅れ0・先行0」と嘘の緑を返せた(Plannerが実測。遅れ3の作業ツリーで PREFLIGHT OK / rc=0)。
# これは4回目の審査M-3（frontend/scripts/check-pushed-docs-commits.js 側で実証された同じ攻撃）と
# 同一の型で、そちらは完全修飾 refs/remotes/origin/* に直してある。ここも完全修飾にそろえる。
behind_head="$(git rev-list --count HEAD..refs/remotes/origin/main 2>/dev/null || true)"
ahead_head="$(git rev-list --count refs/remotes/origin/main..HEAD 2>/dev/null || true)"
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
    if [ "$fetch_rc" -ne 0 ]; then
      # 取得できていないので「origin/mainと同じ」とは断定できない。嘘の緑を返さない
      # (独立審査(4回目)H-1対応。理由の件数に関わらず、fetch失敗自体で赤にする)。
      bad "--for-recon: git fetch に失敗しました(終了コード ${fetch_rc})。origin/main が最新かどうか保証できないため、表示した遅れ・先行・未保存の数値を信用せず、取得をやり直してから再実行してください。"
    else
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
fi

echo "=============================================="
if [ "$fail" -eq 0 ]; then
# --- G2.2: 本店鮮度検査（警告のみ・停止しない。設計: docs/specs/ledger-guard/design-g2.md §G2.2） ---
GIT_COMMON_DIR="$(git rev-parse --git-common-dir 2>/dev/null)"
if [[ "${GIT_COMMON_DIR}" = /* ]]; then HONTEN="$(dirname "${GIT_COMMON_DIR}")"; else HONTEN="$(git rev-parse --show-toplevel 2>/dev/null)"; fi
# 独立審査(4回目)L-3対応: このfetchもMODEを見ずに無条件で実行しており、worktreeが
# 共有するHONTEN側のrefs/remotes/origin/mainを--check実行時にも書き換えてしまっていた
# (上の[fresh]節だけを直しても、こちらが無条件のままだと--checkの「確認のみ」が成立しない)。
# [fresh]節と同じ条件でfetchを飛ばす。
if [ "$MODE" = "check" ] && [ "$FOR_RECON" -ne 1 ]; then
  :
else
  git -C "${HONTEN}" fetch --prune --quiet 2>/dev/null || true
fi
# 同上（独立審査(5回目)M-2対応）。本店側も完全修飾にそろえる。
BEHIND="$(git -C "${HONTEN}" rev-list --count HEAD..refs/remotes/origin/main 2>/dev/null || echo 0)"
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
