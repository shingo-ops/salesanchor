# recon — エージェントの作業ミスを機械で止める（環境・AI を問わず）

**仕事名**: エージェントの作業ミスを機械で止める
**日付**: 2027-01-02
**対象ADR**: ADR-1015
**担当**: architect

---

## §0 なぜこの仕事か

2026-12-29〜2027-01-01 の受信箱の障害対応（PR #6040・#6044・#6074・#6098・#6117）の中で、
**設計担当（Claude Opus）が8件の誤りを犯した**。PO の指示は
「**PC でも Android でも、どの AI を使っても再発しないようにする**」。

重要な前提: **個々のエージェントの記憶（`~/.claude/` 配下など）では届かない。**
片方の端末・片方の AI でしか読まれないため。**repo の中に置く必要がある。**

### 犯した誤りの全数（原因の型つき）

| # | 誤り | 原因の型 | いつ |
|---|---|---|---|
| 1 | 参照用の作業ツリーが**170コミット遅れた**まま調査役に読ませた | 手順（鮮度を `HEAD` で確認していなかった） | 2026-12-31 |
| 2 | 計測の道具の性質を誤解（`performance` の記録は**完了した通信しか載らない**） | 確認不足 | 2026-12-31 |
| 3 | 設計文に「画面検査は期限の丸めが効いている証拠」と誤記（**測れないものを測ったと書いた**） | 確認不足 | 2026-12-30 |
| 4 | 内訳の足し算を**2回**間違えた（**模型の値と実測を混ぜ**、1項目を数え落とした） | 確認不足 | 2026-12-30〜31 |
| 5 | 画面検査の赤を「スマホ幅だけ」と誤認（**実際は3幅すべて**） | 確認不足（ログの一部だけ見た） | 2026-12-30 |
| 6 | 「配線されていない検査が2本」と誤報（**1本は CI で実際に走っていた**） | 確認不足（`frontend/package.json` だけ見て `.github/workflows/` を見ず） | 2027-01-01 |
| 7 | **`git add -A` で、審査役が変異試験中に壊したコードを本番用としてコミット**した | 手順（並行作業の危険を軽視） | 2027-01-01 |
| 8 | **本番を測らずに「完了」と報告**した（2回。直したものは実在の改善だったが、症状の主因ではなかった） | 過去の自分の結論を引きずった | 2026-12-30〜31 |

---

## §1 この repo に既にある仕組み（現物で確認）

**新しい型を作らない。** 既にあるものに足す。

| 仕組み | 実体 | いま何をしているか | 効く範囲 |
|---|---|---|---|
| **全 AI 共通の入口** | `AGENTS.md` | 冒頭に「全 AI（Claude Code・Codex ほか）共通の入口。決まりの本文はここが正本」と明記 | どの AI も読む |
| **失敗の記録** | `docs/ai-agents/lessons.d/`（**21件**） | `分類:` と `出所:`（実測の根拠）を持つ短い記録。`bash scripts/lessons-view.sh` で束ねて読める。設計書もある（`docs/specs/lessons-guard/design.md`） | どの AI・どの端末でも |
| **作業開始前の点検** | `scripts/dev/executor-preflight.sh` | **3項目のみ**: ①ネット到達 ②`gh` の名義が `shingo-cc` ③`git config user.name`。`AGENTS.md`「作業の型」で「実行役は作業開始前に必ず実行する」と決められている | どの AI でも（叩く決まり） |
| **commit 時の関所** | `core.hooksPath` = `frontend/.husky`（`pre-commit`・`pre-push` の2本） | `pre-commit` は「作業場の外からのコミット」等を止める。ADR-067 の色規約・`CLAUDE.md` のサイズ検査も走る | **git の仕組みなので、どの AI・どの端末でも必ず効く** |

### 重要な欠落（本便で埋める）

- **`scripts/dev/executor-preflight.sh` は「作業ツリーの鮮度」を見ていない**（誤り #1 の抜け穴）
- **`commit-msg` フックが存在しない**（`frontend/.husky` には `pre-commit` と `pre-push` のみ）。
  `pre-commit` は**コミットメッセージを読めない**ので、誤り #7 はここでは止められない

---

## §2 誤り #7 が機械で止められることの実証（現物）

事故のコミットは、**`docs(...)` と名乗りながら画面のコードを含んでいた**。

```
82f6f579a docs(sse-jitter-and-guard): バッククォート内をリポジトリrootからの完全なパスに揃える
 docs/handoff/sse-jitter-and-guard/design.md      | 14 +++++++-------
 docs/handoff/sse-jitter-and-guard/measurement.md | 24 ++++++++++++------------
 docs/handoff/sse-jitter-and-guard/recon.md       |  2 +-
 frontend/src/hooks/useSSE.ts                     |  2 +-   ← コード
 frontend/src/lib/realtime/RealtimeProvider.tsx   |  2 +-   ← コード
```

**「`docs` を名乗るコミットに、記録以外のファイルが入っている」は機械で確実に判定できる。**
誤判定の余地が無い（コードを変えるなら `docs` と名乗らなければよいだけ）。

この1件が本便で**いちばん効く**。理由:
- 当時の守り手16件は**この壊れ方でも全部緑**だった（審査役が実測）
- 気づけたのは**審査役が強制終了される直前に残した警告**による。**偶然に近い**
- git の仕組みなので、**PC でも Android でも、Claude でも Codex でも必ず通る**

---

## §3 誤り #1 の抜け穴（現物）

`scripts/dev/executor-preflight.sh` が見ているのは3項目だけで、
**いま居る作業ツリーが `origin/main` からどれだけ遅れているか**は見ていない。

事故の実際:
- 参照用の作業ツリー `/root/sa-main-ro` が **`26b6fd070`（PR #5869 時点）**のまま
- `origin/main` は **`2884036db`**＝**約170コミット**の差
- **`git fetch` しても作業ツリーは進まない**。鮮度の確認を「`origin/main` の位置」で済ませ、
  **`HEAD` と突き合わせていなかった**
- その状態で調査役2名に読ませ、**両方が誤った報告**をした
  （うち1名は「自分には鮮度を確かめる手段がない」と正直に申告し、それで気づけた）

---

## §4 不明点リスト

| # | 不明点 | 解消方法 | 状態 |
|---|-------|---------|------|
| 1 | 全 AI 共通の入口はどれか | `AGENTS.md` の冒頭を読む | ✅ 解消済み（`AGENTS.md` が正本と明記されている） |
| 2 | 失敗の記録の仕組みと書式 | `docs/ai-agents/lessons.d/` の現物と `scripts/lessons-view.sh` | ✅ 解消済み（21件・`分類:`/`出所:` 形式・閲覧コマンドあり） |
| 3 | 作業開始前の点検は何を見ているか | `scripts/dev/executor-preflight.sh` を読む | ✅ 解消済み（**3項目のみ。鮮度は見ていない**） |
| 4 | commit 時の関所はどこにあるか | `git config core.hooksPath` と実体 | ✅ 解消済み（`frontend/.husky`・`pre-commit` と `pre-push` のみ。**`commit-msg` は無い**） |
| 5 | 誤り #7 は機械で判定できるか | 事故のコミットを現物で確認 | ✅ 解消済み（**`docs` を名乗ってコードを含む**＝確実に判定できる） |
| 6 | `AGENTS.md` に行数の上限があるか | `frontend/scripts/check-claude-size.js` を読む | ✅ 解消済み（**80行・現状46行＝余白34行**。§6-1） |
| 7 | `commit-msg` フックは実際に動くか | `core.hooksPath` だけを取り出して実測 | ✅ 解消済み（**動く。止めた回はコミットが作られない**。§6-2） |

---

## §5 未確認（実装前に確かめること）

- **`AGENTS.md` に行数・サイズの上限検査があるか。** `CLAUDE.md` には `check:claude-size` があり、
  commit 時に走っている（実測でメッセージを確認）。`AGENTS.md` にも同種の制限があるなら、
  追記する分量を抑える必要がある。**実装役が最初に確認し、あれば報告すること。**
- **`commit-msg` フックを足しても、既存の `pre-commit`・`pre-push` と衝突しないか。**
  `core.hooksPath` が `frontend/.husky` を指しているので、同じ場所に置けば git が拾うはずだが、
  **実際に動くことを実測して確かめる**（推測で進めない）。

---

## §6 §5 の未確認2点の解消（2027-01-02 実測）

### 6-1 `AGENTS.md` に行数の上限はあるか → **ある（80行）**

`frontend/scripts/check-claude-size.js` の `LIMITS` に登録されている。

```
  { path: 'AGENTS.md', limit: 80 },
  { path: 'CLAUDE.md', limit: 10 },
  { path: 'docs/INDEX.md', limit: 60 },
```

現状の実測:

```
$ wc -l -c AGENTS.md CLAUDE.md
  46 4894 AGENTS.md
  10  482 CLAUDE.md
```

→ **余白は34行。** 本便で `AGENTS.md` に足すのは**数行**なので上限に当たらない。
ただし commit 時に `pre-commit` から走るので、**足したあとに `node frontend/scripts/check-claude-size.js` を回して確かめる**。

### 6-2 `frontend/.husky/commit-msg` は実際に動くか → **動く（実測）**

`core.hooksPath` の仕組みだけを取り出した検証用のリポジトリで実測した
（本番の枝に壊れたコミットを作らないため）。

```
=== 直す前（commit-msg フック無し） ===
RESULT: 通った（＝止められない）
8cac274 docs(x): 記録だけのはず
docs/a.md
frontend/src/b.ts          ← docs を名乗りながらコードが入ったまま通った

=== commit-msg フックを置いて同じことをする ===
HOOK-FIRED msgfile=.git/COMMIT_EDITMSG
RESULT: 止まった（期待どおり）
--- commit は増えていないか ---
1                          ← 1件のまま＝止まった回はコミットが作られていない
```

分かったこと3つ:

1. **`commit-msg` は `frontend/.husky` に置けば git が拾う**（`pre-commit`・`pre-push` と同じ場所でよい）
2. **コミットメッセージの実体は第1引数で渡る**（`$1` = `.git/COMMIT_EDITMSG`）
3. **止めた回はコミットが作られない**＝**後片付けが要らない**。
   よって本物の作業ツリーでも「止まること」の実測は安全に行える（`git reset --hard` は不要）

→ **§4 の不明点6、§5 の2点とも解消。不透明なまま進める箇所は無い。**

---

## §7 訂正と追加の発見（2027-01-02・Planner が検証で発見）

**原文を消さずに訂正を足す**（誤り#3「測れないものを測ったと書いた」の再発を避けるため、
間違えた記述をそのまま残し、何がどう違ったかを書く）。

### 7-1 【訂正】「鮮度を見ていない」は不正確だった

§1 と §3 に「`scripts/dev/executor-preflight.sh` は作業ツリーの鮮度を見ていない」と書いた。
**これは不正確。** 実際には **G2.2 という鮮度の確認が以前から入っていた**（本便の変更前から存在）。

```
$ git show fce2e1e5f:scripts/dev/executor-preflight.sh | grep -n "G2.2"
79:# --- G2.2: 本店鮮度検査（警告のみ・停止しない。設計: docs/specs/ledger-guard/design-g2.md §G2.2） ---
```

ただし**事故は防げない**。理由は3つで、すべて実測した:

1. **警告だけで止めない。** 閾値を下げて必ず警告が出る状態にしても **exit 0**:
   ```
   $ G22_THRESHOLD=-1 bash scripts/dev/executor-preflight.sh
   [G2.2 WARN] 本店(/root/projects/salesanchor)が origin/main より 13881 コミット遅れています
   [G2.2 WARN] 本店に台帳以外の未保存 888 件あり — ff-pull不能の可能性。本店掃除便を検討してください
   PREFLIGHT OK — 作業続行可
   実際のexit=0
   ```
2. **閾値が30コミット。** 30以下の遅れは何も出ない。
3. **見ているのが「本店」であって「いま居る作業ツリーの HEAD」ではない。**
   事故の `/root/sa-main-ro` は**それ自体が別のリポジトリ**（`git -C /root/sa-main-ro rev-parse
   --show-toplevel` = `/root/sa-main-ro`）なので、他所から点検を叩いても**そのツリーは視界に入らない**。

→ 本便で足したのは **①いま居る `HEAD` 自身の遅れを必ず表示 ②`--for-recon` では0コミット以外を赤**。
§1・§3 の記述は「**鮮度を見ていない**」ではなく「**警告どまりで、見ている対象も違う**」が正しい。

### 7-2 【追加の発見】教訓の束ね表示が13,881コミット前のものを見せていた

本便の設計の**半分（機械で守れない6件を記録に残す）が、このままでは届かない**ことが分かった。

`scripts/lessons-view.sh:6-9` は読み先を**本店**に固定している。実測:

```
$ git -C /root/projects/salesanchor log --oneline -1
b16a42241 Merge pull request #3427 from shingo-ops/release/frontend-icon-contract
$ git -C /root/projects/salesanchor rev-list --count HEAD..origin/main
13881
$ ls /root/projects/salesanchor/docs/ai-agents/lessons.d/ | wc -l
20
$ ls docs/ai-agents/lessons.d/ | wc -l
22
$ diff <(ls /root/projects/salesanchor/docs/ai-agents/lessons.d/) <(ls docs/ai-agents/lessons.d/)
20a21,22
> 20261015-go-record-delegated-issuer.md
> 20270102-agent-mistake-guards-recap.md
```

**`bash scripts/lessons-view.sh`（`AGENTS.md`・`docs/INDEX.md` が全 AI に案内しているコマンド）は、
2026-10-15 の教訓も、本便で足した教訓も表示しない。**

`docs/specs/lessons-guard/design.md` §3 は
「束ね表示を経由しない読み方だとポストを見落とす。対策: L4で読み動線を正本に固定」と書いており、
**この束ね表示こそが正本の読み動線**。それが黙って古いものを見せていた。

本店読みは同 §1 の「`scripts/ledger-view.sh` の型を流用」に由来する**写し間違い**で、設計上の要件ではない
（§1〜§5 の全文を確認したが、本店から読めという記述は無い）。台帳は本店にしか無い共有1枚なので
本店読みが正しいが、**教訓はリポジトリの中身なので、いま作業しているツリーから読むのが正しい**。

→ **本便の範囲に追加**（設計の前提が崩れるため。design.md 判断4）。

### 7-3 守り手が本物であることの実証（変異試験・Planner 実施）

| 壊し方 | 結果 |
|---|---|
| `blocked: offending.length > 0` → `blocked: false` | 試験 **8件中2件が赤** |
| `DOCS_TYPE_PATTERN` を一致しない式に置換 | 試験 **8件中5件が赤** |
| `--for-recon` の閾値 `-gt 0` → `-gt 999999` | 試験 **15件中4件が赤** |
| 遅れの表示行を削除 | 試験 **15件中5件が赤** |
| 元に戻す | **8/8・15/15 とも緑**、`git status` も空 |

さらに**本物の作業ツリーで、事故と同じ形のコミットを実際に試みた**:

```
$ git add frontend/src/hooks/useSSE.ts
$ git commit -m "docs(sse-jitter-and-guard): バッククォート内をリポジトリrootからの完全なパスに揃える"
❌ commit-msg: docs を名乗るコミットに記録以外のファイルが含まれています
   （docs/ 配下でも *.md でもないファイル）:
   - frontend/src/hooks/useSSE.ts
COMMIT_RC=1
before=20522 after=20522  HEAD一致=yes
```

**事故のコミットメッセージそのもの・事故のファイルそのもので止まり、コミットは1件も増えなかった。**
後片付けは `git restore --staged` と `git checkout --` のみ（`git reset --hard` は不使用）。

---

## §8 数え方の明示（誤り#4 の再発防止をこの文書自身に適用する）

教訓の枚数について**2つの違う数**が出たので、出どころを明示する（どちらも実測・どちらも正しい）。

| 数 | 何を数えたか | 直す前 | 直した後 |
|---|---|---|---|
| **ファイル数** | `find docs/ai-agents/lessons.d -maxdepth 1 -name '*.md' \| wc -l` | 20（本店） | **22**（作業ツリー） |
| **ポスト枚数** | `bash scripts/lessons-view.sh` の末尾が報告する数 | 26 | **28** |

**差6枚の理由（実測で特定）**: `scripts/lessons-view.sh` は `分類:` のタグごとにファイルを印字するため、
**1つのファイルに `分類:` が複数あると、その回数だけ全文が印字される**。

```
$ for f in docs/ai-agents/lessons.d/*.md; do n=$(grep -c "^分類: 6-" "$f"); [ "$n" -gt 1 ] && echo "$f: $n"; done
docs/ai-agents/lessons.d/20260721-server-resource-lessons.md: 2
docs/ai-agents/lessons.d/20260724-guard-drill-verification.md: 3
docs/ai-agents/lessons.d/20260724-merge-gate-mechanics.md: 3
docs/ai-agents/lessons.d/20260725-merge-waits.md: 2
```

22 + (2-1) + (3-1) + (3-1) + (2-1) = **28**。計算が合う。

→ この重複印字は**本便では直さない**（読めること自体は壊れていないため）。design.md の継続 I1.5 に記録。

---

## §9 もう1つの穴（判断5・検証中に発覚）

判断1 の試験8件は**判定関数しか見ていない**。`frontend/.husky/commit-msg` を消しても8件は緑のまま。

```
$ node --test frontend/scripts/test-docs-commit-scope.js | grep "^ok "
ok 1 - #1 docs(x): … commit containing frontend/src/useSSE.ts is blocked
…（8件すべて judge 関数への直接入力。フックの実体も core.hooksPath も登場しない）
```

**前便 B-2（検査を作ったが対象0件でも通った）・事故当時「守り手16件が全部緑」と同じ壊れ方。**
→ 通し試験を足す（design.md 判断5）。

配線そのものは現物で確認済み（直す必要なし）:

```
$ python3 -c "import json;d=json.load(open('frontend/package.json'))['scripts'];print(d['test:scripts']);print('test:scripts' in d['check:all'])"
node --test scripts/test-*.js
True
$ grep -rn "check:all" .github/workflows/
.github/workflows/frontend-check.yml:54:        run: npm run check:all
.github/workflows/e2e.yml:91:        run: npm run check:all
```

frontend/.husky/** は `.github/workflows/frontend-check.yml` の paths filter frontend/** に入るので PR で必ず起動する。

---

## §10 独立審査への回答（2027-01-02・CHANGES_REQUESTED → 対応）

独立審査が **B=0 / H=3 / M=3 / L=6 の12件**を指摘した。**すべて実測で再現を確認**してから対応した。

### 直したもの（9件）

| 指摘 | 実測した事実 | 対応 |
|---|---|---|
| **H-1** `--amend`・`rebase reword`・`cherry-pick`・`--no-verify` で docs 名義のコードコミットが成立 | 4通りすべて審査が実証 | `frontend/.husky/pre-push` に後段の関所を新設（`check-pushed-docs-commits.js`）。**`git push --no-verify` は塞げないので追わない**（§11） |
| **H-2** 試験の skip 条件を常に真にすると、フックを骨抜きにしても全件緑 | `# pass 9 / # fail 0 / # skipped 2` で exit 0 を実証 | Windows 以外は skip せず `assert.fail()` で赤にする。実体の照合を「コメントでない実行行」に絞る |
| **H-3(b)** `docs/` 分岐に試験が1件も無く、変異が生き残る | `'docs/'`→`'zzz-docs/'` で **11/11 緑のまま**（Planner も再現） | 試験を追加。変異を当てて**4件赤**になることを実測 |
| **M-4** 非ASCIIファイル名で**記録だけのコミットが止まる**（案内まで誤り） | `"docs/\350\250\255…"` で RC=1 | `git -c core.quotePath=false … -z` に変更 |
| **M-5** `--for-recon` が先行・未保存を見ず「origin/main と同じ」と嘘をつく | 先行3＋未保存ありで `[OK] … 遅れ0` / RC=0 | 遅れ0 **かつ** 先行0 **かつ** 未保存0 のときだけ OK。試験2件追加（23/23） |
| **M-6** 鮮度と教訓の守り手が必須チェック外＝赤でもマージできる | 必須17本に `Executor Preflight Test` が無いことを `gh api` で実証 | `frontend/scripts/test-repo-guards.js` を新設し、必須の `check:all` 経由で2本のシェル試験を実行（**L-7 の「最終判定行を消すと rc 0」も同時に塞がる**）。`check:all` への追加時間は **+4.4秒**（5.2s→9.6s） |
| **L-8** measurement.md の「20ファイル」は誤り（実際は3ファイル・20テスト） | `ls -1 frontend/scripts/test-*.js \| wc -l` → **3** | 訂正し、何を数えたかを明記 |
| **L-10** node 不在時に静かに素通り | `commit-msg:10-13` | 型の判定だけシェルで行い、**docs 型のときだけ**赤にする |
| **L-11** `Docs(x):`・`DOCS:`・`docs(x)!:`・`docs (x):` がすり抜け（`docs(x)!:` は正規の docs 型） | 全部 PASSED_THROUGH | `/^\s*docs\s*(\([^)]*\))?\s*!?\s*:/i` に変更 |

### 審査の指摘が誤っていたもの（1件）

- **L-12「枝に別便のコミットが混ざっている」**: 審査は古い基準 `fce2e1e5f` と比べていた。
  `git diff origin/main...HEAD --stat` で比べると**本便のファイルだけ**。欠陥ではない。

### 追わないと判断したもの（2件。§11 に理由）

- **H-3(a)** docs/** の実行ファイルを記録から外す
- **M-6 の必須チェック登録**（PO 判断が要る。代わりに必須の経路へ載せ替えた）

### 審査が「問題なし」として列挙したもの（そのまま受け入れ）

`git commit -a`／部分コミット（pathspec）／モード変更のみ／merge コミット／1000ファイル／深い階層からの commit
／docs/img/a.png（例） のみ／`.gitkeep` のみ／空白入りファイル名／絵文字＋改行入りメッセージ。
フック単体の実行時間 **237〜244ms**（1000ファイルでも同じ＝node 起動が支配的）。

---

## §11 追わないと決めたこと（数字で判断した）

### 11-1 docs/** の実行ファイル（審査 H-3(a)）

審査は「CI が実DBに流す SQL が `docs/` 配下にあり、`docs(...)` 名義で無検査に通る」と指摘した。
**実行拡張子（`.sql .sh .py .js …`）を記録から外す**案を一度実装し、**実在の履歴3000件に当てて数えた**:

```
docs型 1170 件中 35 件が止まる（3.0%）
拡張子の内訳: .sh 38 / .py 26 / .sql 13 / .tsx 11 / .ts 9 / .yml 3 / .astro 2 / .txt 1
```

中身が**2種類にはっきり分かれた**:

- **(A) 止めるのが正しい 7件** — 本番に出るコードを docs 名義にしていたもの
- **(B) 止めてはいけない 約25件** — docs/handoff/** の測定台本・データ修正SQL
  （設計書と同じ場所に置くのが**この repo の確立した運用**）

→ **`docs/` の中は拡張子を問わず記録とみなす**と決めた。理由3つ（すべて現物で確認）:

1. この関所が守るのは**コミットの名乗りの正直さ**であって、SQL の実行は止めていない
   （どの型で commit しても `.github/workflows/schema-check.yml` はその SQL を流す）
2. `.github/workflows/schema-check.yml` は**必須チェック**なので、SQL が壊れれば CI が赤になる
3. 止めると**確立した運用の約2.1%を誤って止める**。design.md §4「誤判定の多い検査は、無いより危険」に反する

**決めた後の再走査（Planner と実装役が独立に同じ結果）**:

```
docs型 1170 件中 9 件が止まる
  (A) 止めるのが正しい 7件:
    82f6f579a docs(sse-jitter-and-guard): …  → frontend/src/hooks/useSSE.ts ほか1  ← 本便の発端の事故
    b7fa56582 docs: fix the stale note on …  → frontend/src/pages/inbox/useInboxState.ts
    b6c84adce docs(inbox): 再審査の記録差し戻し… → frontend/src/pages/inbox/…test.tsx
    ae79f4610 docs(lp): プライバシーポリシーの… → lp/src/pages/privacy.astro
    579b0ed88 docs(lp): 個人情報のページに …    → lp/src/pages/privacy.astro
    df5fee1c6 docs(phone-secretary): ADR-1094 … → .github/workflows/deploy.yml + backend/app/… + backend/tests/…
    ec30f35ff docs: 顧客転換テーマの ADR 番号を… → backend/app/routers/… ほか計21ファイル
  許容 2件:
    aa81db50b monitoring/log-archive/recipients.txt （docs/ 外の .txt）
    e9f1b4887 docker-compose.ai-*.yml （コメントのみ）
```

**`ec30f35ff` は `docs:` と名乗って本番のコード21ファイルを変えている。
`df5fee1c6` は `docs(...)` と名乗って配備設定 `.github/workflows/deploy.yml` を変えている。**
見張りの必要性は、この repo の実際の履歴が証明している。

### 11-2 `git push --no-verify`（審査 H-1 の残り）

フックは `--no-verify` で飛ばせる。**塞ぐ手段が無い**（CI 側に同じ検査を置くしかないが、
それは必須チェックの追加＝PO 判断）。**「必ず通る」とは書かず、塞げないことを明記する**。

### 11-3 `Executor Preflight Test` の必須チェック登録（審査 M-6）

必須チェックの増減は Branch Protection の変更で **PO 確認が必要**（AGENTS.md「不可逆操作」）。
代わりに**既に必須である経路（`check:all`）へ載せ替えた**ので、実害は解消している。
必須チェックとしての二重化は継続課題。

### 11-4 `core.hooksPath` についての設計文の誤り（審査 L-9）

design.md 判断1 に「`core.hooksPath` は repo の設定なので…どの端末でも必ず通る」と書いたが**誤り**。

```
$ grep -n '"prepare"' frontend/package.json
52:    "prepare": "git --git-dir=../.git config core.hooksPath frontend/.husky || exit 0",
```

**実際はローカル設定**で、`npm install` が走って初めて設定される（git 公式どおりフックは clone されない）。
`npm install` 前のクローンでは関所は存在しない。→ design.md を訂正した。

---

## §12 PR 前の最終確認（2027-01-02・Planner が実測）

### 12-1 `--for-recon` は作業枝では赤になる（仕様どおり・文言を訂正）

```
$ bash scripts/dev/executor-preflight.sh --for-recon
[fresh] HEAD -> origin/main
  [INFO] HEAD は origin/main より 0 コミット遅れ
  [INFO] HEAD は origin/main より 28 コミット先行
  [INFO] 未保存の変更 0 件
  [FAIL] --for-recon: 作業ツリーが origin/main と一致していません(先行28件 )。…
$ bash scripts/dev/executor-preflight.sh --for-recon >/dev/null 2>&1; echo $?
1
$ bash scripts/dev/executor-preflight.sh >/dev/null 2>&1; echo $?     # 既定は止めない
0
```

**これは仕様どおり**（`--for-recon` は「参照用の作業ツリーを main のいまの姿として渡す」ときだけ使う）。
ただし `AGENTS.md` の文言が「作業ツリーを」「遅れていれば赤」のままで**現物と食い違っていた**ので訂正した:

- 「**参照用の**作業ツリーを『**main の**いまの姿』として読ませる前に」
- 「遅れ・**先行・未保存**のどれかがあれば赤。**自分の作業枝の中身を読ませるときは不要**」
- `docs` の行にも `pre-push` が後段で止めることを追記

**訂正した理由**: 文言が不正確なままだと、作業枝で必ず赤になって
「この確認は当てにならない」と**誰も見なくなる**（design.md §4 の弊害そのもの）。

### 12-2 誤り#1 の現場が、いま実際に再現している

```
$ cd /root/sa-main-ro && git fetch origin main --quiet
$ echo "遅れ=$(git rev-list --count HEAD..origin/main) 先行=$(git rev-list --count origin/main..HEAD) 未保存=$(git status --porcelain | wc -l)"
遅れ=46 先行=0 未保存=0
```

事故のときの `/root/sa-main-ro` は170コミット遅れだった。**いまも46コミット遅れている**。
本便の `--for-recon` は、まさにこの状態を赤にする。

**ただし重要な制約（実測で判明）**: `/root/sa-main-ro` で `scripts/dev/executor-preflight.sh --for-recon`
を叩いても**鮮度の行が1行も出ない**。そのツリーには**まだ新しい版が無い**ため（46コミット遅れ＝本便が未到達）。
→ **この守り手は、そのツリーが新しい版を取り込んで初めて効く。** design.md の「塞げない経路」の表と同じ性質。

### 12-3 本便が触った範囲（origin/main との差分・全数）

```
A  .github/workflows/executor-preflight-test.yml     M  AGENTS.md
A  docs/ai-agents/lessons.d/20270102-agent-mistake-guards-recap.md
A  docs/handoff/agent-mistake-guards/{design,measurement,recon}.md
A  frontend/.husky/commit-msg                        M  frontend/.husky/pre-push
A  frontend/scripts/check-docs-commit-scope.js       A  frontend/scripts/check-pushed-docs-commits.js
A  frontend/scripts/test-docs-commit-scope.js        A  frontend/scripts/test-repo-guards.js
M  scripts/dev/executor-preflight.sh                 A  scripts/dev/test_executor_preflight_freshness.sh
A  scripts/dev/test_lessons_view_root.sh             M  scripts/lessons-view.sh
```

**画面・サーバー・DB・デザインには触れていないことの実測**:

```
frontend/src:  0 件      backend:    0 件      migrations: 0 件
CSS/トークン:  0 件      deploy.yml: 0 件
```

→ **デザイントークン・デザインシステム・金型（ハードコード）の論点は発生しない**（画面の部品を1つも作っていない）。
**DB の正本も増えていない**（サーバーもマイグレーションも触らない）。
教訓の置き場も `docs/ai-agents/lessons.d/` の**1か所のみ**（§6 の SSOT 確認）。

---

## §13 独立審査（2回目）への回答（2027-01-02・CHANGES_REQUESTED → 対応）

**1回目の9件の直しは本物だった**ことを2回目の審査が再現で確認した
（1回目に生き残った壊し方が、今回はすべて赤になる）。
**ただし1回目の対応で新しい欠陥が2件入った。** Planner も全件を自分で再現した。

### 13-1 【H-1】push の範囲の決め方（本番の開発を止める誤判定）

新しい枝の push（`remote_sha` が全0）で範囲を `origin/main..<sha>` と決めていたため、
**局所の `origin/main` が古いと、すでに main に入っている他人のコミットまで走査対象に入り、
直しようのない理由で push が止まる**。

**Planner の実測（閾値まで特定）**:

```
$ git rev-list --count --first-parent 82f6f579a..origin/main
23                           ← 事故コミットは origin/main から 23 PR 前

origin/main~5  分古い … rc=0
origin/main~20 分古い … rc=0
origin/main~23 分古い … rc=1  走査数=191  → 82f6f579a を理由に拒否  ← ここから誤判定
origin/main~40 分古い … rc=1  走査数=295
```

main は20〜30分で進むので、**半日〜1日 fetch しないだけで新しい枝の初回 push が必ず落ちる**。
示されるのは**他人がマージ済みのコミット**で、`git rebase -i` では直せない。逃げ道は `--no-verify` だけ。
→ design.md §4「誤判定の多い検査は、無いより危険」に真正面から反する。

**直した**: 範囲（`A..B`）ではなく「この sha から、リモート追跡 ref に無いものだけ」を渡す形にした
（`--tip <sha> --not-remotes` ＝ 内部で `git rev-list <sha> --not --remotes`）。
自分が merge したコミットは必ず fetch 済み＝いずれかの origin/* から辿れるので除外される。
局所 `origin/main` が古くても、そこから生やした枝に他人のコミットは入らない。

**直した後の実測（Planner）**:

```
--- origin/main~23 ---  旧形式(範囲): rc=1   新形式(--tip --not-remotes): rc=0
--- origin/main~40 ---  旧形式(範囲): rc=1   新形式(--tip --not-remotes): rc=0
```

**過剰に直していないこと（＝本物の違反は今も捕まること）の実証**。
使い捨ての bare リポジトリで「新しい枝＋`--amend` で docs 名義にしたコードコミット」を作り、
`remote_sha` が全0 の経路（`--tip --not-remotes`）を通した:

```
件名: docs(x): 記録だけのつもり
frontend/src/evil.ts
$ git push origin feature/x
   14fcde261 docs(x): 記録だけのつもり
     - frontend/src/evil.ts
error: failed to push some refs to '…/up.git'
push rc=1
$ git ls-remote origin 'refs/heads/feature/x' | wc -l
0                            ← リモートに枝はできていない
```

### 13-2 【H-2】範囲が解決できないとき無言で通る

```
（直す前）$ node frontend/scripts/check-pushed-docs-commits.js 'origin/nonexistent..HEAD'
fatal: ambiguous argument … unknown revision or path not in the working tree.
rc=0                         ← 0＝通している
```

審査は**本物の push で、悪いコミットがリモートに到達すること**まで実証した
（refs/remotes/origin/main が無い＝まだ fetch していない枝・初回 push）。
→ design.md §4「逃げ道を作らない。作れば必ず使われる」に反する。

**直した**（`catch { return [] }` をやめ、失敗を「違反0件」と区別する）。Planner の実測:

```
（直した後）❌ pre-push: push する範囲を解決できませんでした（違反0件ではありません）
rc=1
```

### 13-3 【M-1】必須チェックへの載せ替えが効いていなかった（**前回の記述を撤回**）

`frontend/scripts/test-repo-guards.js` は `check:all` に載ったが、
`.github/workflows/e2e.yml` の `lint-run` は `detect-changes.outputs.frontend == 'true'` のときだけ走る。
**鮮度・教訓の守り手の4ファイルは、どのフィルタにも一致しない**（審査の実測: 一致0件）。

→ **§10 の「必須の `check:all` 経由で…実害は解消している」は誤り。撤回する。**

**直した**: `.github/workflows/e2e.yml` の `frontend:` フィルタに**4行だけ**足した
（`.github/workflows/e2e.yml` が `scripts/guard-files-gate.js` の保護ファイル一覧に**入っていないこと**を先に確認済み＝実測0件）。

### 13-4 【M-2】skip の穴が半分しか塞がっていなかった

`process.platform === 'win32'` を1トークン改変すると、また skip で exit 0 になった。
→ **別の出どころ（`node:os` の `platform()`）で skip 件数を照合する試験**を両方の試験ファイルに足した。
判定の式を使い回すと1トークンで両方同時に壊れるため。

**Planner の実測（2か所同時に壊す攻撃も捕まえる）**:

```
A. HOOKS_OK だけ false（1回目の攻撃）           → # pass 26 / # fail 11
B. HOOKS_OK=false ＋ win32判定も true（2回目）  → not ok 37 - M-2: no E2E test was silently skipped…
                                                  # pass 25 / # fail 1 / # skipped 11
元に戻す                                        → # pass 37 / # fail 0 / # skipped 0
```

### 13-5 その他（L-4・L-3・L-1・M-4）

| 指摘 | 対応 |
|---|---|
| **L-4** 新設節がタグ push を除外していない | 隣の既存節と同じ扱いにした（`refs/tags/*) continue`） |
| **L-3** 4経路のうち試験は `--amend` だけ | `rebase reword`・`cherry-pick`・`commit --no-verify` の push 通し試験を追加（計37件） |
| **L-1** シェルの型判定と JS の正規表現が等価でない（U+00A0） | **コメントの「同じ正規表現」という断定を訂正**。シェル側のロジックは変えない（node 不在かつ NBSP の二重条件のため、複雑化が割に合わない） |
| **M-4** 新設節の実行時間を測っていない | H-1 を直して範囲が縮んだうえで再測: **10件=941ms / 50件=3,000ms / 150件=8,612ms**（約57〜94ms/コミット）。`commit-msg` の 237〜507ms とは別の行に記録 |

### 13-6 審査が「妥当」と認めたもの

- **H-3(a) を追わない判断**: 3000件の走査を審査が独立に再実行し、
  **止まる9件の SHA が §11 と1件違わず一致**。根拠も現物で確認
  （`.github/workflows/schema-check.yml` は必須チェックを出し `:174` で docs/** の SQL を実DBに流す／
  *.md の実行経路は `frontend/src` の import・`frontend/vite.config.ts`・CI のいずれにも無し）
- **`git push --no-verify` を追わない判断**: 実測で素通りを確認。正直に明記されており妥当
- **SSOT**: 判定の本体は `checkDocsCommitScope()` の1か所。`pre-push` も再利用
  （`findBlockedCommits`→`[]` の変異で試験が赤になることで配線も確認）。
  scripts/ledger-*.sh は無変更で本店読みのまま。教訓の置き場は1つ

### 13-7 審査の指摘が古い版を見ていたもの（1件）

**M-3「AGENTS.md の1行が用途を限定していない」** は、審査開始前に Planner が訂正済みだった（§12-1）。
現物は「**参照用の**作業ツリーを『**main の**いまの姿』として読ませる前に…
**自分の作業枝の中身を読ませるときは不要**」となっている。

---

## §14 独立審査（3回目）への回答（2027-01-02・CHANGES_REQUESTED → 対応）

**「直しが新しい未検査の経路を生む」型が、これで3度目**（1回目 H-1→2回目 H-1/H-2→3回目 H-1）。
Planner も全件を自分で再現した。

### 14-1 【H-1】新しい枝の経路に「止まることを確かめる試験」が1本も無かった

2回目の H-1 で足した `--tip <sha> --not-remotes` という**新しい分岐**に対し、
37件の試験のうちその分岐を通るのは**「rc が 0 であること」の確認1本だけ**だった。
E2E の push 試験4本はすべて `git push origin main`＝`remote_sha` 非0＝`A..B` 経路を通る。
**つまり「止まること」は誰も確かめていなかった。**

**Planner の再現（2通りとも 37/37 緑のまま守り手が死ぬ）**:

```
# 1トークン（--max-count=0）を足すだけ
sed -i "s|return ['rev-list', spec.tip, '--not', '--remotes'];|return ['rev-list', '--max-count=0', spec.tip, '--not', '--remotes'];|" \
  frontend/scripts/check-pushed-docs-commits.js
→ # pass 37  # fail 0  # skipped 0

# frontend/.husky/pre-push の新しい枝の行を潰す
sed -i 's|\*) node "$DOCS_GUARD_SCRIPT" --tip "$DG_LSHA" --not-remotes .*|*) : ;;|' frontend/.husky/pre-push
→ # pass 37  # fail 0  # skipped 0
```

審査は**本物の git push で違反が origin に到達すること**も実証した（`--no-verify` 不使用）。

→ **新しい枝の経路で「止まること」を確かめる試験を2本足した**（§14-5 に実測）。

### 14-2 【H-2】`--not --remotes` の過剰除外（本物の違反を取りこぼす）

**Planner の実測（本物の repo）**:

```
リモート追跡 ref の本数: 4936
git rev-list HEAD --not --remotes    →  0 件   ← 新しい枝として push すると走査対象ゼロ
git rev-list HEAD --not origin/main  → 38 件
```

**一度どこかのリモート ref に乗ったコミットは、以後すべての新しい枝の push で永久に無検査**になる
（審査が実証: `--no-verify` で featX に通した違反が、featY の push では無検査で通る）。
成立の前提は `--no-verify` だけでなく、**フック未導入（`npm ci` 前のクローン）**でも同じ
（§13 の rules.yml A017 が自認している経路）。

**§13-1 に書いた根拠の片面しか測っていなかった**。
「自分が merge した他人のコミットは除外される」は正しいが、
**「自分の違反も、どこかの `origin/*` にあれば除外される」という裏面**を書いていなかった。

→ **除外を統合枝（`origin/main`・`origin/develop`）だけに絞り**、どちらも無いときだけ `--not --remotes` に落とし、
**走査件数に上限を設けて超えたら明示して止める**（無言で通さない）。

**実測で判明した落とし穴**: `--remotes=origin/main` は使えない
（git がグロブ文字の無いパターンに `/*` を補うため、何も除外しなかった）。`--not origin/main` の形を使う。

### 14-3 【M-1】「測った」と書いた時間が本番の条件で測られていなかった

§13-5 に書いた「10件=941ms / 50件=3,000ms / 150件=8,612ms（約57〜94ms/コミット）」は
**使い捨て repo の数字**だった。審査が本物の repo（20,685コミット）で測ると:

| 測った場所 | 1コミットあたり | 150コミット |
|---|---|---|
| 使い捨て repo（§13-5 に書いた数字） | 57〜94ms | 8.6秒 |
| **本物の repo** | **334〜435ms** | **65秒** |

**5〜7倍ずれていた。** これは本便が防ごうとしている誤り#3（測れないものを測ったと書く）の型そのもの。
→ **本物の repo で測り直し、「使い捨て repo / 本物の repo」を別の行で記録する**。

### 14-4 【M-3】守り手自身が、もう一方の経路の監視範囲の外にあった

```
$ grep -c "test-repo-guards" .github/workflows/executor-preflight-test.yml
0
```

`frontend/scripts/test-repo-guards.js` **だけ**を壊す PR では `executor-preflight-test.yml` が起動しない。
→ その `paths:` に守り手の試験2ファイルを足した。

### 14-5 【L-1】期待件数が3か所に散っていた（SSOT 違反）

`.github/workflows/executor-preflight-test.yml` が `grep -q "PASS 23/23"` とハードコードし、
シェル試験側は `N` を動的に数え、`frontend/scripts/test-repo-guards.js` は **n==n しか見ない**。
→ シェル試験の `check` 行を削っても必須チェック経路は緑のままだった
（2回目の L-7 で塞いだのは「最終行を消す」壊し方だけ）。
→ **期待件数をシェル試験のスクリプト側に1か所だけ持たせ、workflow の `grep` は外した**。

### 14-6 審査が「持ちこたえた」と確認したもの

- **誤判定は7形試して0件**: 浅いクローン（`--depth 1`）・`git init` 直後の初回 push・削除 push・
  タグ push・detached HEAD・**複数 ref の同時 push（両方走査され stdin も消費されていない）**・
  手元に無いリモート tip への force push（これは**止まるのが正しい**。案内も具体的）
- **引数の片落ち8通り**（`--tip` のみ／`--not-remotes` のみ／順序逆／空 等）は**全て rc≠0 で閉じる**
- **`process.platform === 'win32'` の1トークン変異耐性は本物**（`!==` にすると M-2 試験が赤）
- `.github/workflows/workflow-lint.yml` の2ルールを手元で再現 → `no_paths`・`has_aggregator_pattern` とも合格
- `scripts/guard-files-gate.js` の保護33件 × 変更18ファイル = **積集合0件**
- `scripts/ci/check_rule_registry.py` → 合格（警告0）。5つの `anchor` はすべて参照先に逐語で1件ずつ存在
- 範囲外への波及: `frontend/src` 0 / `backend` 0 / `migrations` 0 / CSS 0 /
  `.github/workflows/deploy.yml` 0 / `scripts/ledger-*` 0
- パス展開コミットを1行ずつ照合 → **記述の意味の変化なし**

### 14-7 審査の指摘のうち文書で対応したもの

| 指摘 | 対応 |
|---|---|
| **M-2** `.github/workflows/e2e.yml` のフィルタは `lint-run` 以外に `unit-run`・`visual-language-run` も制御する | design.md の「必須チェックの扱い」に明記（行き詰まりは起きないことを審査が確認済み） |
| **L-2** タグ push は走査しないので、違反を含むタグはリモートに到達する | design.md の「塞げない経路」の表に1行追加 |
| **L-4** 審査依頼に書いたファイル数が17件だったが実物は**18件** | `docs/specs/rule-enforcement/rules.yml` を足したため。本 §14 の時点では**さらに増える** |
| グロブ表記のバッククォートの不揃い | `scripts/dev/validate-pr-body.sh` がバッククォート内を全てパスとして実在確認するための措置。不揃いは承知のうえで残す（外さないと関所が赤になる） |

---

## §15 この PR の CI では M-1 の直しは検証できない（測れないものを測ったと書かない）

PR #6144 の `.github/workflows/e2e.yml` の実行で、`detect-changes`（フロントエンド変更検出）が成功し、
`Lint & Dark Mode Check（内部）`・`Frontend unit tests（内部）`・`画面検査（内部）` の3つが
（skipped ではなく）起動した。

**しかしこれは M-1 の直し（フィルタに守り手4ファイルを足したこと）の証拠にはならない。**
本便は `frontend/.husky/commit-msg` など **`frontend/**` 配下のファイルも触っている**ので、
**足した4行が無くても `frontend == 'true'` になる**。

M-1 の直しを実地で確かめるには、**`scripts/dev/executor-preflight.sh` など frontend 配下でない
ファイルだけを変える PR** が必要で、本便では作れない。

現時点で言えるのは次の3つだけ:

1. 書式は `dorny/paths-filter@v4` として正しい（既存の `backend/app/routers/*.py` の行と同じ形。
   3回目の独立審査が現物で照合）
2. `.github/workflows/workflow-lint.yml` の2ルールに通る（審査が手元で再現。`no_paths`・
   `has_aggregator_pattern` とも合格）
3. 足したパスは実在する4ファイルと一致する

**「本番で効くことを確認した」とは書かない。** 次に frontend 配下を触らない PR が出たときに
確かめる（継続 I1.7 に併記）。

---

## §16 実行時間の3つの測定値が食い違う（出どころを明示する。誤り#4 の型を繰り返さない）

`frontend/scripts/check-pushed-docs-commits.js` の実行時間について、**3者が別々に測って食い違った**。
**どれが正しいかを断定せず、出どころと条件を明示する。**

| 測った者 | 条件 | 1コミットあたり | 備考 |
|---|---|---|---|
| 実装役（1回目） | **使い捨ての小さな repo** | 57〜94ms | 10件=941ms / 50件=3,000ms / 150件=8,612ms |
| 独立審査（3回目） | 本物の repo（20,685コミット）・**統合枝の除外を入れる前** | **334〜435ms** | 30件=10,544ms / 150件=65,394ms |
| **Planner** | 本物の repo（20,759コミット）・**統合枝の除外を入れる前**（§14-1 で rc=1 になった計測と同一ラン） | **73〜106ms** | 10件=1,063ms / 30件=2,617ms / **480件=35,057ms** |
| 実装役（2回目） | 本物の repo・統合枝の除外を入れた後 | 70〜81ms | 上限到達時は155ms（ループ前に打ち切るため） |

**分かること**:

1. **Planner と実装役（2回目）の測定は一致する**（73〜106ms と 70〜81ms）
2. **独立審査の値（334〜435ms）だけが4〜5倍大きい。** 条件の違い（統合枝の除外が入る前＝
   走査対象がもっと多い／実行機の負荷）が考えられるが、**断定できる根拠を持っていない**
3. **審査の指摘の本質は正しかった**: 「使い捨て repo の数字を、本番の条件として書いていた」。
   実際、本物の repo では**走査件数が増えやすく、480コミットで35秒**かかる

### 【訂正】2027-01-02・独立審査（4回目）H-2 の指摘による

**上の表の Planner 行の条件を「入れた後」と書いたのは誤りだった。** 480件/35,057ms は
**統合枝の除外を `A..B` 経路に入れる前**の計測（§14-1 で rc=1 になったのと同じラン）である。
出荷するコードでは、同じ範囲で走査されるのは**46件だけ**になる。Planner が実測し直した:

```
$ git rev-list HEAD~150..HEAD | wc -l                                  → 875（範囲の生の件数）
$ git rev-list HEAD~150..HEAD --not origin/main origin/develop | wc -l → 46（実際に走査される件数）
$ 出荷コードでの実測                                                    → 3,509ms rc=0
（測定時点の origin/main = 26baabc5147a54d9e06ecf07c7fd5e5b74bc88ce。**件数も時間も時点値**で、
 main が進むと変わる。独立審査5回目の再測は 51件・3,308ms＝同じ趣旨。審査5回目 L-3 の指摘で追記）
```

**つまり「480コミットで35秒」は出荷コードの性質ではない。同じ範囲は 3.5 秒。**

**また、外れ値（独立審査3回目の 334〜435ms）の説明として「統合枝の除外が入る前＝走査対象が
もっと多い」と書いたのも誤り**（審査4回目の指摘）。除外を外すと増えるのは**走査する件数**であって、
**1コミットあたりの時間ではない**。件数の話を単価の説明に使っていた＝**カテゴリ違い**。
外れ値の理由は**いまも特定できていない**（実行機の負荷などが考えられるが、根拠を持っていない）。

**訂正後の結論**:
- **1コミットあたり 69〜106ms**。4者のうち3者（Planner・実装役・独立審査4回目の 69〜85ms）が一致し、
  **独立審査3回目の 334〜435ms が外れ値**であることは確定した（理由は不明のまま）
- **出荷コードでは、`git push` が止まる時間は走査件数で決まる**。
  統合枝に乗っていないコミットが多い枝ほど長くなり、**上限 `MAX_SCAN = 1000` 件で打ち切られる**
- **§13-5 の「約57〜94ms/コミット」を本番の条件と区別せずに書いた記述が不正確だった**、
  という審査3回目の指摘自体は正しい

**この訂正を残す理由**: §16 は「数字の出どころを書く」ための節として書いたのに、
**その節自身が、直す前のコードの数字を『直した後』として載せていた**。
誤り#3（測れないものを測ったと書く）・誤り#4（出どころを取り違える）の**両方**を、
その再発防止を書いた文書の中で犯した。原文を消さずに訂正を残す。

**この節を書いた理由**: 誤り#4（模型の値と実測を混ぜて足す・出どころを書かない）は、
今回の8件のうち**機械では守れない6件**に入っている。
同じ誤りを、その再発防止を書いた文書の中で繰り返さないために、**3者の値を全部残して条件を添える**。

---

## §17 独立審査（4回目）への回答（2027-01-02・CHANGES_REQUESTED → 対応）

**4回目で初めて、関所の本体が持ちこたえた**（審査が20通りの壊し方を試し、15通りが赤）。
残る指摘は**箇所が分散**している（鮮度の守り手・Planner の記録・ref の解決）。

### 17-1 【H-1】`--for-recon` が `git fetch` 失敗時に「嘘の緑」を返していた

**Planner の再現（共有 `.git` の ref ロックを使う。この端末は25本の worktree が1つの `.git` を共有）**:

```
fetch rc=1        ← 失敗して ref を更新しない
ls-remote rc=0    ← 読み取りは通る

  [INFO] HEAD は origin/main より 0 コミット遅れ
  [OK]   --for-recon: 作業ツリーは origin/main と同じ(遅れ0・先行0・未保存0)
PREFLIGHT OK — 作業続行可     実際の rc=0

真の origin tip: 64939b2      ← 実際は5コミット遅れ
局所 origin/main: 694867a
```

**誤り#1 の再発防止そのものが fail-open していた。**
コードには「判定できなければ赤」の分岐が既にあったが、**fetch 失敗はその分岐に入らない**
（古い ref に対して `rev-list` が成功してしまうため）。

**直した後（Planner が同じ手順で実測）**:

```
  [warn] git fetch origin main に失敗しました(終了コード 1)。以下に表示する遅れ・先行・未保存は
         取得できなかった時点の古い情報の可能性があります。
  [FAIL] --for-recon: git fetch に失敗しました(終了コード 1)。origin/main が最新かどうか保証できないため、
         表示した遅れ・先行・未保存の数値を信用せず、取得をやり直してから再実行してください。
rc=1
```

### 17-2 【H-2】§16 の訂正（**Planner 自身の記録の誤り**）

§16 の訂正節に記載。要点のみ:
**「480コミットで35秒」は統合枝の除外を入れる前の数字**で、出荷コードでは同じ範囲が**3.5秒**（走査46件）。
外れ値の説明として書いた「除外前は走査対象が多い」も**カテゴリ違い**（件数の話を単価の説明に使った）。
**§16 は「数字の出どころを書く」ための節なのに、その節自身が誤り#3・#4 の両方を犯した。**

### 17-3 【M-3】`origin/main` という名のタグ／ローカル枝で関所が無力化された

`git rev-parse --verify origin/main` は `refs/tags/origin/main` を
`refs/remotes/origin/main` より**先に解決する**。**Planner の再現**:

```
--- タグ無し ---                             rc=1（正しく止まる）
--- origin/main という名のタグを作った後 ---  rc=0（新形式）／rc=0（旧形式）＝両経路とも無力化
```

→ `INTEGRATION_REFS` を**完全修飾**（`refs/remotes/origin/main`・`refs/remotes/origin/develop`）にした。
**直した後（Planner が実測）**: 同じタグを作っても **新形式 rc=1・旧形式 rc=1**。

**この経路は H-2（3回目）の直しで新しく生まれた**（それ以前は `--not --remotes`＝`refs/remotes/**` 限定だった）。

### 17-4 その他（M-1・M-2・L-1・L-2・L-4）

| 指摘 | 対応 |
|---|---|
| **M-1** `revListArgsFor` の4つ目の分岐（legacy かつ統合枝が無い）に試験が無い | 試験を追加（49件に増加） |
| **M-2** design.md の「`frontend/scripts/test-repo-guards.js` が件数を照合」は**事実でなかった**／「37件」も実数と違った | `frontend/scripts/test-repo-guards.js` がシェル試験の `EXPECTED_N` を読んで突き合わせるようにし、design.md を訂正 |
| **L-1** `MAX_SCAN` の適用範囲がコメントと違う／案内文が的外れ／境界が未検査 | コメントと案内文を実装に合わせ、境界（1000件で通る・1001件で止まる）の試験を追加 |
| **L-2** ワークフローが失敗時にログを1行も残さない（`bash -e` のため `cat` に到達しない） | `|| { cat out; exit 1; }` に直した |
| **L-4** 維持の仕組み表に今回の直しの行が無い | #20〜#24 を追加 |

### 17-5 【L-3】`--check`（確認のみ）が共有 `.git` の ref を書き換えていた

鮮度の節が `MODE` を見ずに無条件で `git fetch` していた。

**実装役が自分の判断で範囲を1つ広げ、それを申告した**（Planner が現物で確認して承認）:
`scripts/dev/executor-preflight.sh` には**もう1つ無条件の `git fetch`** があった
（G2.2 本店鮮度検査。別の設計書 `docs/specs/ledger-guard/design-g2.md` の管轄）。
**鮮度の節だけ直しても `--check` の「確認のみ」は成立しない**ため、同じ条件を G2.2 側にも適用した。

**Planner の実測（直した後）**:

```
$ before=$(git rev-parse origin/main); bash scripts/dev/executor-preflight.sh --check >/dev/null 2>&1; after=$(git rev-parse origin/main)
前: f81ce6ba1a20ec6e9a5ee46d4468fcbc20ee37b7
後: f81ce6ba1a20ec6e9a5ee46d4468fcbc20ee37b7
→ 書き換えなし
```

**実装役が勝手に決めずに申告した点を評価して記録する**（「推測で自身で判断したり不透明なまま進めることは禁止」の実践例）。

### 17-6 審査が確認した設計判断（そのまま受け入れ）

- **`MAX_SCAN` の境界は仕様どおり**（999→rc0 / 1000→rc0 / 1001→rc1）。`ScanTooLargeError` は
  ループ前に throw され握り潰されていない
- **`A..B` への除外追加で本物の違反を取りこぼさない**。枝自身が作った違反は `origin/main` から辿れないので残る
- **`docs/specs/rule-enforcement/rules.yml` の A017 を `review`（gate候補）にした判断は正しい**。
  台帳の定義上 `gate` は `check` に**必須チェックの名前**を書く必要があるが、
  本件を止めるのは手元の git フックで必須チェックには無いため
- **`guard-authoring/evaluation` が main 取り込みで解消する**という主張を、審査が現物で検証して正しいと確認
  （`validate()` は本便の18ファイルが `managed()` に1つも当たらないため `outside-scope` を返す）
- **空コミット0件・`docs` を名乗ってコードを含むコミット0件**を、審査が全数で確認

### 17-7 審査が指摘した重要な前提

**CI は、4回目の審査対象のコードを一度も流していない**（PR の head は7コミット前）。
→ **最新 main を取り込んで push し直し、CI を通してから判断する**（§18）。

---

## §18 独立審査（5回目・最終）の結果と、残った指摘の扱い（2027-01-02）

**APPROVE。H 以上の指摘 0件**（M 3件・L 3件）。

### 18-1 審査が壊して試した件数（APPROVE の根拠）

| 対象 | 変異の数 | 赤になった数 |
|---|---|---|
| `scripts/dev/executor-preflight.sh`（鮮度節＋G2.2） | 21通り | 18通り |
| `frontend/scripts/check-pushed-docs-commits.js` | 14通り | 12通り |
| 環境の形（origin 無し・到達不可・浅いクローン・`--single-branch`・同名タグ・同名ローカル枝・非origin のリモート名・worktree 配下 など） | 16通り | **誤判定0件** |
| 日常の `git commit` 7型（feat+コード／docs+README.md／docs+docs配下／docs+コード＝止まる／fix+コード／Merge／chore） | 7型 | **すべて期待どおり** |

CI: **必須17本すべて緑**。check-run 58件のうち success 50・skipped 8・**failure 0**。
`guard-authoring/evaluation` も `"Guard evaluation matches reviewed files and evidence"` で成功
（main 取り込みで解消するという主張が本番で裏付けられた）。

### 18-2 【M-2】本便で直した（4回目 M-3 と同じ攻撃が、別の守り手に残っていた）

`scripts/dev/executor-preflight.sh` は `origin/main` を**短縮名のまま**使っていたため、
`git tag origin/main HEAD` を作るだけで無力化できた。**Planner の実測**:

```
直す前（遅れ3コミットの作業ツリー）:
  [INFO] HEAD は origin/main より 0 コミット遅れ
  [OK]   --for-recon: 作業ツリーは origin/main と同じ(遅れ0・先行0・未保存0)
  PREFLIGHT OK — 作業続行可     rc=0     ← 嘘の緑

直した後（3か所を refs/remotes/origin/main に）:
  [INFO] HEAD は origin/main より 3 コミット遅れ
  [FAIL] --for-recon: 作業ツリーが origin/main と一致していません(遅れ3件 )
  PREFLIGHT FAIL                rc=1
```

**守り手（T12）を足し、Planner が変異試験で確認**:

```
完全修飾 → 短縮名に戻す（＝直す前）: 赤になった件数 4 / PASS 38/42
元に戻す                           : PASS 42/42（git status も空）
```

### 18-3 【M-1】本便で直した（「鮮度を判定できず」の分岐に試験が無かった）

審査の実測では `bad` → `warn` の1トークン変異で**偽の `PREFLIGHT OK`（rc=0）**になるのに 34/34 緑だった。
到達条件は `git clone --single-branch --branch <枝名>`（`refs/remotes/origin/main` が存在しないクローン）。
→ **守り手（T13）を足した**。実装役の実測: `bad`→`warn` の変異で**2件赤（40/42）**、
`[INFO] … 判定できず` を `ok` に変える変異で**1件赤（41/42）**。

### 18-4 【M-3】次便に送る（理由を数字で示す）

`--check` で G2.2 の fetch を飛ばすようにしたため、**共有 `refs/remotes/origin/main` が古い状態では
本店の遅れの警告が0件になる**（審査が偽の本店で実証）。
`docs/specs/ledger-guard/design-g2.md` §G2.2 の受け入れ基準に関わる。

**次便に送る根拠（審査が本番で実測）**:

```
本物の repo での --check 実行:
  [G2.2 WARN] 本店(/root/projects/salesanchor)が origin/main より 14037 コミット遅れています
```

→ **本番では25本の worktree が共有する ref が他セッションの fetch で新鮮に保たれるため、
`--check` でも警告は出る**。G2.2 は**警告のみで終了コードを変えない**ので、関所の強度は落ちていない。
**継続 I1.8** として記録し、`design-g2.md` の受け入れ基準の追記と合わせて別便で扱う。

### 18-5 L の3件（記録に残して進む）

| 指摘 | 内容 | 扱い |
|---|---|---|
| **L-1** | `remote.origin.fetch` が未設定・絞られていると、fetch が rc=0 でも ref を更新せず偽緑になる（非既定の設定が要る） | **継続 I1.9**。直すなら fetch 後に `ls-remote` の値と照合する |
| **L-2** | design.md #22 行の「変異 → 赤になる試験」の対応が交差している | **継続 I1.10**（表の表現のみ） |
| **L-3** | §16 の「46件・3,509ms」に測った時点の `origin/main` の SHA が無い（main が進むと変わる時点値） | 下で訂正 |

**L-3 の訂正**: §16 の Planner 行の測定時点は `origin/main` = `26baabc5147a54d9e06ecf07c7fd5e5b74bc88ce`
（PR #6137 マージ時点）。審査の再測は 51件・3,308ms（64ms/件）で、**件数の違いは main が進んだため**。
**時点値であることを明記する。**

### 18-6 本番に出して問題が起きうる点（審査の最終確認・そのまま受け入れ）

- **日常操作の退行なし**: `pre-commit` は無変更。`commit-msg` は新設（main に存在しなかった）。
  `pre-commit` は既に `node … check-claude-size.js || exit 1` を無条件実行しているので、
  `commit-msg` の node 依存は**新しい依存ではない**
- **`git push` の待ち時間**: 本物の repo で走査51件 = 3.3秒。上限1000件に遠く届かない
- **共有 `.git` への副作用**: `--check` は ref を書き換えない（本番実測で確認）
- **切り戻し**: 18ファイル中 新規12・変更6・削除0。マイグレーション・データ移行・本番コードの変更が
  一切ないため **revert 1回で足りる**。revert 後に `commit-msg` が消えても git は欠けたフックを黙って飛ばすだけ
