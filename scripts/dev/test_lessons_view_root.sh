#!/usr/bin/env bash
# scripts/lessons-view.sh の読み先（いまの作業ツリー／本店どちらから読むか）の試験。
# 偽の「本店＋そこから生やした作業ツリー」(git worktree add)だけを使う。本物の repo には触れない。
# 設計: Planner実測（本店が13,881コミット遅れ・lessons.d が20件 vs 22件で不一致）への対応。
set -u
SELF_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SCRIPT="$(cd "$SELF_DIR/../.." && pwd)/scripts/lessons-view.sh"
T="$(mktemp -d)"
trap 'rm -rf "${T:?}"' EXIT

PASS=0; FAIL=0; N=0
check() {
  local name="$1"; shift
  N=$((N+1))
  if "$@"; then PASS=$((PASS+1)); echo "PASS $name"; else FAIL=$((FAIL+1)); echo "FAIL $name"; fi
}
has() { printf '%s\n' "$OUT" | grep -qF -- "$1"; }
lacks() { ! printf '%s\n' "$OUT" | grep -qF -- "$1"; }

HONTEN="${T:?}/honten"
WORK="${T:?}/work"

# 本店(honten)に古い教訓だけをコミットし、そこから作業ツリー(work)を生やす。
# work 側にだけ新しい教訓を(未コミットのまま)置く。本物の「委譲元が遅れている」状況の最小再現。
setup() {
  rm -rf "${T:?}/honten" "${T:?}/work"
  git init -q -b main "$HONTEN"
  git -C "$HONTEN" config user.name tester
  git -C "$HONTEN" config user.email tester@example.com
  mkdir -p "$HONTEN/docs/ai-agents/lessons.d"
  printf '%s\n' '分類: 6-1' '出所: （古い記録）' '- 古い教訓' > "$HONTEN/docs/ai-agents/lessons.d/old.md"
  git -C "$HONTEN" add docs/ai-agents/lessons.d/old.md
  git -C "$HONTEN" commit -q -m "old lesson"

  git -C "$HONTEN" worktree add -q -b feature "$WORK" main
  mkdir -p "$WORK/docs/ai-agents/lessons.d"
  printf '%s\n' '分類: 6-3' '出所: （新しい記録）' '- 新しい教訓' > "$WORK/docs/ai-agents/lessons.d/new.md"
}

run_from() {
  local dir="$1"
  OUT="$(cd "$dir" && bash "$SCRIPT" 2>&1)"
  RC=$?
}

setup

# T1〜T2: 作業ツリー(work)から実行 -> 新しい教訓(new.md)が出ること・古い教訓(old.md)も出ること
run_from "$WORK"
check "T1 作業ツリーから実行すると新しい教訓(new.md)が出る" has "new.md"
check "T2 作業ツリーから実行すると古い教訓(old.md, mainから継承)も出る" has "old.md"

# T3〜T4: 本店(honten)から実行 -> 従来どおり(honten自身のlessons.dのみ)出ること。退行なし
run_from "$HONTEN"
check "T3 本店から実行すると古い教訓(old.md)が出る(退行なし)" has "old.md"
check "T4 本店から実行すると work だけの新しい教訓(new.md)は出ない(本店には無いファイルなので)" lacks "new.md"

# 独立審査L-1対応: 期待件数(SSOT)はここ1か所だけに置く。ワークフロー側は
# grep -q "PASS n/n" のハードコードをやめ、この終了コードだけに任せる(二重管理の解消)。
# 件数を増減したときは、この行を直すだけでよい。
EXPECTED_N=4
echo "PASS $PASS/$N"
if [ "$N" -ne "$EXPECTED_N" ]; then
  echo "FAIL 試験の総数が${N}件で、期待(${EXPECTED_N}件)と一致しません(checkを消す/増やす変異の検知用)"
  FAIL=$((FAIL + 1))
fi
[ "$FAIL" -eq 0 ]
