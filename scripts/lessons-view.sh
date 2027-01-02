#!/bin/bash
# lessons-view.sh — 教訓の束ね表示: design-partner.md §6本文＋lessons.d/ を連結表示
# 使い方: bash scripts/lessons-view.sh
# 設計: docs/specs/lessons-guard/design.md §1（KGI-L3の実体）
set -u
# 読み先は「いま実行している作業ツリー」(本店ではない)。
# scripts/ledger-*.sh の「本店固定」の型(git-common-dirの親を本店とみなす)を流用したのは写し間違い。
# 台帳(ledger)は本店にしか無い共有1枚だが、教訓(lessons.d/)はリポジトリの中身なので、
# 作業ツリーから読むのが正しい(本店から実行すれば従来どおり本店が読める。退行なし)。
REPO_ROOT="$(git rev-parse --show-toplevel 2>/dev/null)"
DP_FILE="${REPO_ROOT}/docs/ai-agents/design-partner.md"
LESSONS_DIR="${REPO_ROOT}/docs/ai-agents/lessons.d"
N_BODY=0; N_POST=0
echo "===== §6 本文（design-partner.md） ====="
if [ -f "${DP_FILE}" ]; then
  while IFS= read -r row; do echo "${row}"; N_BODY=$((N_BODY+1)); done < <(
    awk '/^## 6\. /{s=1} /^## 7\. /{s=0} s' "${DP_FILE}")
fi
echo ""
echo "===== 未清書ポスト（lessons.d/） ====="
for tag in 6-1 6-2 6-3 6-4 6-5; do
  for f in "${LESSONS_DIR}"/*.md; do
    [ -e "$f" ] || continue
    case "$f" in */archive/*) continue;; esac
    if grep -q "^分類: ${tag}" "$f"; then
      echo "--- $(basename "$f") ---"; cat "$f"; echo ""
      N_POST=$((N_POST+1))
    fi
  done
done
for f in "${LESSONS_DIR}"/*.md; do
  [ -e "$f" ] || continue
  case "$f" in */archive/*) continue;; esac
  if ! grep -q "^分類: 6-" "$f"; then
    echo "--- $(basename "$f")（分類タグなし） ---"; cat "$f"; echo ""
    N_POST=$((N_POST+1))
  fi
done
echo "（§6本文 ${N_BODY} 行 ＋ ポスト ${N_POST} 枚）"
if [ "${N_POST}" -gt 20 ]; then
  echo "⚠️ ポストが20枚を超えています。清書便（本体§6への逐語移植）を計画してください。"
fi
