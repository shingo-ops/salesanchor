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

本店読みは同 §1 の「`ledger-view.sh` の型を流用」に由来する**写し間違い**で、設計上の要件ではない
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

**差6枚の理由（実測で特定）**: `lessons-view.sh` は `分類:` のタグごとにファイルを印字するため、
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

`frontend/.husky/**` は `frontend-check.yml` の paths filter `frontend/**` に入るので PR で必ず起動する。
