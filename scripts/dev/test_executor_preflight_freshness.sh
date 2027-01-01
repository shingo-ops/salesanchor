#!/usr/bin/env bash
# executor-preflight.sh の「作業ツリーの鮮度」機能の試験（design.md §5 守り手 #5〜#7）。
# 偽の origin（bare リポジトリ）と偽の作業ツリーだけを使う。本物の repo には触れない。
# 設計: docs/handoff/agent-mistake-guards/design.md 判断2。
set -u
SELF_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SCRIPT="$SELF_DIR/executor-preflight.sh"
T="$(mktemp -d)"
trap 'rm -rf "${T:?}"' EXIT

PASS=0; FAIL=0; N=0
check() {
  local name="$1"; shift
  N=$((N+1))
  if "$@"; then PASS=$((PASS+1)); echo "PASS $name"; else FAIL=$((FAIL+1)); echo "FAIL $name"; fi
}
has() { printf '%s\n' "$OUT" | grep -qF -- "$1"; }
has_re() { printf '%s\n' "$OUT" | grep -qE -- "$1"; }

UPSTREAM="${T:?}/upstream.git"
WORK="${T:?}/work"

# 偽の origin（main ブランチに数コミット積んだ bare リポジトリ）と、
# それを origin に持つ作業ツリーを作り直す。
setup() {
  rm -rf "${T:?}/upstream.git" "${T:?}/work"
  git init --bare -q -b main "$UPSTREAM"

  git init -q -b main "$WORK"
  git -C "$WORK" config user.name shingo-cc
  git -C "$WORK" config user.email shingo-cc@example.com
  git -C "$WORK" commit -q --allow-empty -m "c1"
  git -C "$WORK" remote add origin "$UPSTREAM"
  git -C "$WORK" push -q origin main
}

# 作業ツリーはそのまま(遅れ0)で、origin だけに追加のコミットを積む。
make_behind() {
  local n="$1"
  local OTHER="${T:?}/other"
  rm -rf "$OTHER"
  git clone -q "$UPSTREAM" "$OTHER"
  git -C "$OTHER" config user.name shingo-cc
  git -C "$OTHER" config user.email shingo-cc@example.com
  for i in $(seq 1 "$n"); do
    git -C "$OTHER" commit -q --allow-empty -m "extra $i"
  done
  git -C "$OTHER" push -q origin main
}

run() {
  OUT="$(cd "$WORK" && bash "$SCRIPT" "$@" 2>&1)"
  RC=$?
}

# T1 既定(引数なし): 遅れを表示する。最新(遅れ0)でも INFO 行が出る
setup; run
check "T1 既定でも遅れ0のINFO行が出る" has "HEAD は origin/main より 0 コミット遅れ"
check "T1 既定は exit 0" test "$RC" -eq 0

# T2 既定: 3コミット遅れていても表示するだけで止めない(#5)
setup; make_behind 3; run
check "T2 遅れ3件を表示する(#5)" has "HEAD は origin/main より 3 コミット遅れ"
check "T2 既定では止めない(exit 0)" test "$RC" -eq 0
check "T2 PREFLIGHT OK のまま" has "PREFLIGHT OK — 作業続行可"

# T3 --for-recon: 1コミットでも遅れていたら赤になる(#6)
setup; make_behind 1; run --for-recon
check "T3 --for-recon で遅れ1件を表示する" has "HEAD は origin/main より 1 コミット遅れ"
check "T3 --for-recon は exit 1(#6)" test "$RC" -eq 1
check "T3 PREFLIGHT FAIL" has "PREFLIGHT FAIL"
check "T3 FAIL行に理由が出る" has_re '\[FAIL\].*--for-recon.*遅れ'

# T4 --for-recon: 最新(遅れ0)なら緑になる(#7)
setup; run --for-recon
check "T4 --for-recon で遅れ0を表示する" has "HEAD は origin/main より 0 コミット遅れ"
check "T4 --for-recon かつ最新は exit 0(#7)" test "$RC" -eq 0
check "T4 PREFLIGHT OK" has "PREFLIGHT OK — 作業続行可"
check "T4 OK行が出る" has "[OK]   --for-recon: 作業ツリーは origin/main と同じ(遅れ0)"

# T5 --for-recon と --check の併用でも鮮度判定は効く(既存 --check モードとの非衝突確認)
setup; make_behind 2; run --check --for-recon
check "T5 --check --for-recon でも遅れを検出して exit 1" test "$RC" -eq 1
check "T5 --check --for-recon の遅れ表示" has "HEAD は origin/main より 2 コミット遅れ"

echo "PASS $PASS/$N"
[ "$FAIL" -eq 0 ]
