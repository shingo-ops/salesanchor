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
lacks() { ! has "$1"; }

UPSTREAM="${T:?}/upstream.git"
WORK="${T:?}/work"
FAKE_HOME="${T:?}/home"
BIN_DIR="${T:?}/bin"

# executor-preflight.sh の検査1(ネット到達)・検査2(gh認証)は、この試験の対象(鮮度)とは無関係。
# 本物の curl・gh をそのまま使うと、ネット不通やgh未認証の環境(CIのランナー含む)で
# 検査1・2が先に [FAIL] になり、鮮度が正しくても PREFLIGHT は常に赤になってしまう
# (executor-preflight.sh 本体には逃げ道[環境変数での飛ばし]を足さない方針のため、試験側で
# 環境を作る。design.md §4「逃げ道を作らない」)。
# 偽の curl・gh を PATH の先頭に置き、常にネット到達・shingo-cc認証済みとして応答させる。
install_fakes() {
  rm -rf "$BIN_DIR"
  mkdir -p "$BIN_DIR"
  cat > "$BIN_DIR/curl" <<'EOF'
#!/usr/bin/env bash
# 偽curl: 何を渡されても成功扱い(execution-preflight.shのネット到達チェック用)
exit 0
EOF
  cat > "$BIN_DIR/gh" <<'EOF'
#!/usr/bin/env bash
# 偽gh: auth status --active には shingo-cc でログイン済みと応答する
case "${1:-} ${2:-}" in
  "auth status") echo "  ✓ Logged in to github.com account shingo-cc (fake)"; exit 0 ;;
  *) exit 0 ;;
esac
EOF
  chmod +x "$BIN_DIR/curl" "$BIN_DIR/gh"
}

# 偽の origin（main ブランチに数コミット積んだ bare リポジトリ）と、
# それを origin に持つ作業ツリーを作り直す。
setup() {
  rm -rf "${T:?}/upstream.git" "${T:?}/work" "${T:?}/home"
  mkdir -p "$FAKE_HOME"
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
  # PATH の先頭に偽curl・偽ghを置き、HOME を使い捨てディレクトリに向ける
  # (グローバルな ~/.gitconfig 等の影響を消す。鮮度とは無関係な検査1・2を常に通すため)。
  OUT="$(cd "$WORK" && PATH="$BIN_DIR:$PATH" HOME="$FAKE_HOME" bash "$SCRIPT" "$@" 2>&1)"
  RC=$?
}

install_fakes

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

# T4 --for-recon: 最新(遅れ0・先行0・未保存0)なら緑になる(#7)
setup; run --for-recon
check "T4 --for-recon で遅れ0を表示する" has "HEAD は origin/main より 0 コミット遅れ"
check "T4 --for-recon かつ最新は exit 0(#7)" test "$RC" -eq 0
check "T4 PREFLIGHT OK" has "PREFLIGHT OK — 作業続行可"
check "T4 OK行が出る" has "[OK]   --for-recon: 作業ツリーは origin/main と同じ(遅れ0・先行0・未保存0)"

# T5 --for-recon と --check の併用でも鮮度判定は効く(既存 --check モードとの非衝突確認)
setup; make_behind 2; run --check --for-recon
check "T5 --check --for-recon でも遅れを検出して exit 1" test "$RC" -eq 1
check "T5 --check --for-recon の遅れ表示" has "HEAD は origin/main より 2 コミット遅れ"

# T6 --for-recon: 作業ツリーが origin/main より先行しているときも赤になる(独立審査M-5)
# (遅れは0でも、未pushのローカルコミットがあるのに「同じ」と言ってしまうのを防ぐ)
setup
git -C "$WORK" commit -q --allow-empty -m "local only, not pushed"
run --for-recon
check "T6 --for-recon で先行1件を表示する" has "HEAD は origin/main より 1 コミット先行"
check "T6 --for-recon は先行があると exit 1" test "$RC" -eq 1
check "T6 理由に先行が出る" has_re '\[FAIL\].*先行'
check "T6 OK行は出ない" lacks "[OK]   --for-recon: 作業ツリーは origin/main と同じ"

# T7 --for-recon: 未保存の変更があるときも赤になる(独立審査M-5)
setup
echo "dirty" > "$WORK/untracked.txt"
run --for-recon
check "T7 --for-recon で未保存1件を表示する" has "未保存の変更 1 件"
check "T7 --for-recon は未保存があると exit 1" test "$RC" -eq 1
check "T7 理由に未保存が出る" has_re '\[FAIL\].*未保存'
check "T7 OK行は出ない" lacks "[OK]   --for-recon: 作業ツリーは origin/main と同じ"

# 独立審査L-1対応: 期待件数(SSOT)はここ1か所だけに置く。ワークフロー側は
# grep -q "PASS n/n" のハードコードをやめ、この終了コードだけに任せる(二重管理の解消)。
# 件数を増減したときは、この行を直すだけでよい。
EXPECTED_N=23
echo "PASS $PASS/$N"
if [ "$N" -ne "$EXPECTED_N" ]; then
  echo "FAIL 試験の総数が${N}件で、期待(${EXPECTED_N}件)と一致しません(checkを消す/増やす変異の検知用)"
  FAIL=$((FAIL + 1))
fi
[ "$FAIL" -eq 0 ]
