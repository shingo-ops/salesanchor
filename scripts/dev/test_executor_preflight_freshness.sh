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

# フェッチを失敗させる(独立審査(4回目)H-1対応)。
# 共有 .git で refs/remotes/origin/main.lock が握られている状態(他セッションのfetch中に
# 実際に起きる。この端末は25本のworktreeが1つの.gitを共有)を、.lockファイルを先に
# 作ることで再現する(install_fakes()と同じ「実環境に近い型」。偽gitを置く型より現物に近い)。
# 実測: refs/remotes/origin/mainが既に最新(更新不要)のときは.lockがあってもgitが
# ref更新自体を試みないためfetchはrc=0のまま通ってしまう。make_behind()でupstreamを
# 先に進め、fetchがref更新を必要とする状態にしてから.lockを置く必要がある(実測確認済み)。
# ロックしても既存のrefs/remotes/origin/main自体は残る(push時に自動更新された古い参照の
# ままになる)ため、fetchはrc!=0で失敗するが、rev-listは古い参照のままなら成功する
# (実環境の「fetch rc=1 / ls-remote rc=0」の組み合わせと同じ形)。
make_fetch_fail() {
  local gitdir
  gitdir="$(git -C "$WORK" rev-parse --absolute-git-dir)"
  mkdir -p "${gitdir}/refs/remotes/origin"
  : > "${gitdir}/refs/remotes/origin/main.lock"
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

# T8 既定: git fetch が失敗しても止めない(exit 0)が、取得失敗の警告は必ず出る(独立審査(4回目)H-1対応)
setup; make_behind 1; make_fetch_fail; run
check "T8 既定: fetch失敗でも exit 0" test "$RC" -eq 0
check "T8 既定: fetch失敗の警告が出る" has_re '\[warn\].*fetch.*失敗'

# T9 --for-recon: git fetch が失敗したら理由の件数に関わらず赤になり、
# 嘘の[OK] … origin/mainと同じ、を絶対に出さない(独立審査(4回目)H-1・最重要対応)
setup; make_behind 1; make_fetch_fail; run --for-recon
check "T9 --for-recon: fetch失敗でも exit 1" test "$RC" -ne 0
check "T9 --for-recon: fetch失敗の警告が出る" has_re '\[warn\].*fetch.*失敗'
check "T9 --for-recon: 嘘のOK行を出さない" lacks "[OK]   --for-recon: 作業ツリーは origin/main と同じ"
check "T9 --for-recon: PREFLIGHT FAILになる" has "PREFLIGHT FAIL"

# T10 --check(確認のみ): 共有 .git の refs/remotes/origin/main を書き換えない(独立審査(4回目)L-3対応)
# upstream側だけを先に進め(WORKはまだfetchしていない=ref は古いまま)、--check実行の前後で
# refs/remotes/origin/main が書き換わらない(=fetchしていない)ことを確認する。
setup; make_behind 2
before_ref="$(git -C "$WORK" rev-parse origin/main 2>/dev/null)"
run --check
after_ref="$(git -C "$WORK" rev-parse origin/main 2>/dev/null)"
check "T10 --check: refs/remotes/origin/mainを書き換えない(fetchしない)" test "$before_ref" = "$after_ref"
check "T10 --check: 取得せず手元のref基準と明示する" has "（--check のため取得せず、表示は手元の ref 基準）"
check "T10 --check: 古い手元refのまま遅れ0を表示する(実際は2遅れているが未fetch)" has "HEAD は origin/main より 0 コミット遅れ"

# T11 --check --for-recon: 従来どおりfetchする(既定とfor-reconではfetchを続ける。T5の非衝突確認の裏取り)
setup; make_behind 2
run --check --for-recon
check "T11 --check --for-recon: fetchした結果(遅れ2件)を表示する" has "HEAD は origin/main より 2 コミット遅れ"
check "T11 --check --for-recon: 取得せず、の文言は出ない" lacks "（--check のため取得せず、表示は手元の ref 基準）"

# T12 --for-recon: 同名タグ origin/main があっても無力化されない(独立審査(5回目)M-2対応)。
# 短縮名 origin/main は refs/tags/origin/main を refs/remotes/origin/main より先に解決するため、
# `git tag origin/main HEAD` を作るだけで「遅れ0・先行0」の嘘の緑を返せた(Plannerが実測。
# 遅れ3の作業ツリーで [OK] …origin/mainと同じ / PREFLIGHT OK / rc=0)。完全修飾
# refs/remotes/origin/main に直した後は、同じタグがあっても実際の遅れ3件を検出する。
setup; make_behind 3
git -C "$WORK" tag origin/main HEAD
run --for-recon
check "T12 同名タグがあっても実際の遅れ3件を検出する" has "HEAD は origin/main より 3 コミット遅れ"
check "T12 同名タグがあっても --for-recon は exit 1" test "$RC" -ne 0
check "T12 同名タグがあってもPREFLIGHT FAILになる" has "PREFLIGHT FAIL"
check "T12 同名タグがあっても嘘のOK行を出さない" lacks "[OK]   --for-recon: 作業ツリーは origin/main と同じ"

# T13 --for-recon: refs/remotes/origin/main が存在しないクローン
# (`git clone --single-branch --branch <枝名>`。ls-remoteは通るがこの参照は作られない)では
# 「判定できず」の分岐に入り赤になる(独立審査(5回目)M-1対応。既存34件のどの試験もこの分岐を
# 通っていなかった。実測: この構成では git fetch origin main はrc=0で成功するが
# refs/remotes/origin/mainは作られず、rev-listがrc=128で失敗するためbehind_head/ahead_headが
# 空になりこの分岐に入る。mutation bad->warnを当てるとPREFLIGHT OK / rc=0の偽の緑になることを実測済み)。
setup
git -C "$WORK" checkout -q -b feature
git -C "$WORK" commit -q --allow-empty -m "feature commit"
git -C "$WORK" push -q origin feature
WORK2="${T:?}/work2"
rm -rf "$WORK2"
git clone -q --single-branch --branch feature "$UPSTREAM" "$WORK2"
git -C "$WORK2" config user.name shingo-cc
git -C "$WORK2" config user.email shingo-cc@example.com
_WORK_SAVED="$WORK"
WORK="$WORK2"
run --for-recon
WORK="$_WORK_SAVED"
check "T13 refs/remotes/origin/mainが無いと[INFO]判定できずの行が出る(okに変わっていない)" has "[INFO] HEAD が origin/main から何コミット遅れているか判定できず"
check "T13 refs/remotes/origin/mainが無いと --for-recon は exit 1(赤)" test "$RC" -ne 0
check "T13 refs/remotes/origin/mainが無いとPREFLIGHT FAILになる" has "PREFLIGHT FAIL"
check "T13 refs/remotes/origin/mainが無くても嘘のOK行を出さない" lacks "[OK]   --for-recon: 作業ツリーは origin/main と同じ"

# 独立審査L-1対応: 期待件数(SSOT)はここ1か所だけに置く。ワークフロー側は
# grep -q "PASS n/n" のハードコードをやめ、この終了コードだけに任せる(二重管理の解消)。
# 件数を増減したときは、この行を直すだけでよい。
EXPECTED_N=42
echo "PASS $PASS/$N"
if [ "$N" -ne "$EXPECTED_N" ]; then
  echo "FAIL 試験の総数が${N}件で、期待(${EXPECTED_N}件)と一致しません(checkを消す/増やす変異の検知用)"
  FAIL=$((FAIL + 1))
fi
[ "$FAIL" -eq 0 ]
