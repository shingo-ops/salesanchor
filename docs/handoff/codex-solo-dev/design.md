# design: Codex 単体で役割を分けて開発する仕組み（cxsa）

**この文書は何か（1行）**: `cxsa` だけで、Codex の設計担当が作る係と審査役を呼び分け、審査が通ったものだけを合流させる仕組みの設計。

- 現状の事実: [recon.md](recon.md)
- 対象 ADR: ADR-1003（GO 委任）に追補を足す。ADR-1029（Claude の合流の見張り）は変えず、その見張りの「合流の命令を見つける部分」をそのまま使う（§4-7）。ADR-1015（危険でない変更の区分）、ADR-1033（同意票）は変えない。
- 状態: 設計案作成済み（2026-12-29）。第2版（同日）でクラウドの審査1回目の途中の指摘4点（§12）を直した。第3版（同日）で審査2回目（REVISE、architect-review-2.md）の必須2件・任意11件を直した（§13）。第4版（同日）で審査3回目（REVISE、architect-review-3.md）の必須2件・任意9件を直した（§14）。第5版（同日）で審査4回目の途中の見立て（REVISE・必須4件）を手元で確かめて直した（§15）。第6版（同日）で審査5回目（REVISE、architect-review-5.md）の必須2件・任意5件を直した（§16）。第7版（同日）で審査6回目（REVISE、architect-review-6.md）の必須2件・任意6件を、合流の止め方の向きを逆にして直した（§17。PO「1」）。第8版（同日）で審査7回目（REVISE、architect-review-7.md）の必須2件・任意6件を、名前の数え方だけ直して直した（§18。向きは第7版のまま）。第9版（同日）で審査8回目（REVISE、architect-review-8.md）の必須2件・任意5件を、④の文の切り方だけ直して直した（§19。向きは第7版のまま）。第10版（同日）で審査9回目（REVISE、architect-review-9.md）の必須2件・任意5件を、審査役の「2件に共通の方針」（切らずに全体で見る⑥）を足して直した（§20。向きは第7版のまま）。第11版（同日）で審査10回目（REVISE、architect-review-10.md）の必須1件・任意6件を、⑥の heredoc の外し方を受け手ごとにし、⑥を掛ける文を逆向きに決めて直した（§21。向きは第7版のまま）。第12版（同日）で審査11回目（REVISE、architect-review-11.md）の必須1件・任意6件を、⑥を掛ける文で gh api の道の順も切らずに見る (オ) を足して直した（§22。向きは第7版のまま）。第13版（同日）で審査12回目（REVISE、architect-review-12.md）の必須1件・任意5件を、引用符の前に付く字を消した文字も見る「4つの文字」と、(オ) に語で見る規則を足して直した（§23。向きは第7版のまま）。第14版（同日）で審査13回目（REVISE、architect-review-13.md）の必須2件・任意5件を、前置きの字と引用符の間の `\` も消し、`\n`・`\t`・`\r` を空白にした文字も足した「8つの文字」と、(ウ) の外しを `,` で止める直しで直した（§24。向きは第7版のまま）。第15版（同日）で審査14回目（REVISE、architect-review-14.md）の必須2件・任意5件を、前置きの字と引用符の間の `\` を0個以上に広げ、(ウ) の外しで後ろの語 gh・pr などを残す直しで直した（§25。向きは第7版のまま）。第16版（同日）で審査15回目（APPROVE・必須0件・任意6件、architect-review-15.md）の任意6件を、向け先を空白に変える式を `&` の後ろが数字か `-` のときだけに狭め、A の後ろの判定の前にも空白に変える直しと、§8 の文の足しで直した（§26。向きは第7版のまま）。第17版（2026-12-30）で、合流後に Terra が free 契約で断られるようになったため、設計担当と審査役のモデルを gpt-reserve に替えた（§27。PO「1」）。PO の決定は recon.md §1 の原文のとおり。

## 1. 目的（KGI）

PO が `cxsa <作業名> -- "<依頼>"` と打つだけで、Codex が ccopusgo と同じ分担で、設計 → 実装 → 審査 → 合流 → 本番の確かめまで進む。

| 番号 | 判定できる形 |
|---|---|
| G1 | `cxsa --dry-run` が「役割=lead・モデル=gpt-reserve・係=generator(gpt-reserve)/reviewer(gpt-reserve)」と表示する（○×。第17版で替えた。§27） |
| G2 | Codex が審査役の APPROVE の記録なしに `gh pr merge` を流すと、見張りが止める（止めた回数／試した回数 = 1/1） |
| G3 | 設計担当本人が `docs/`・`.claude-pipeline/` の外のファイルを apply_patch で変えようとすると止まる（○×） |
| G4 | cxsa で使う3つのモデルの名前（第17版では3つとも gpt-reserve）を書いた場所が `tools/codex-cli/models.env` の1か所だけ（K9 の grep。Plus 以上で使う既存の `astra:gpt-6-astra` は対象外） |
| G5 | 既定のモデル（Luna）で起動する道が0本（cxsa・cxastrago の全ての役割にモデルが明示される） |

運用の数（KPI、合流後30日）: 審査の記録なしの合流 0回（role_gate の記録で数える）。

## 2. 対象と対象外

- 対象: `tools/codex-cli/` の起動台本・見張り・入れ先の表・係の定義、`scripts/check-process-artifacts.js` の発行者の一覧、ADR-1003 の追補、委任の記録。
- 対象外: 製品コード（backend・frontend）、DB、本番のサーバー、Claude 側の見張り（`~/.claude/scripts/`）、契約の変更（Plus への切り替えは PO があとで行う）。

## 3. 変更前と変更後

| | 変更前 | 変更後 |
|---|---|---|
| cxsa の役割 | sol（作る係）1人。モデル無指定＝Luna | lead（設計担当）。モデル gpt-reserve（第17版） |
| 係 | 呼べるが役割にモデルが無い | generator（gpt-reserve・書ける）、reviewer（gpt-reserve・読むだけ。第17版）を `~/.codex/agents/` に固定 |
| 合流 | 審査の有無を見ない | role_gate が審査役の APPROVE の記録と PR の今の HEAD が一致するときだけ通す |
| 設計担当の書き込み | どこでも書ける | docs/ と .claude-pipeline/ だけ |
| GO 名義 | Opus の名義しか無い | 「POの委任に基づくCodex設計担当発行」を足す |
| モデルの差し替え | 台本を数か所直す | models.env の1行を直し、PR を合流させ、install.sh を流す |

## 4. 作るもの（ファイルごと）

### 4-1. `tools/codex-cli/models.env`（新規）

```
LEAD_MODEL=gpt-reserve
WORKER_MODEL=gpt-reserve
REVIEWER_MODEL=gpt-reserve
```

（第17版で LEAD_MODEL・REVIEWER_MODEL を gpt-5.6-terra から替えた。§27）

- 書式は `KEY=値` の3行だけ。値は `^[a-z0-9.-]+$`。それ以外の行があれば install.sh は止まる。
- Sol に変えるときは `LEAD_MODEL=gpt-6-sol` などにする（PO が Plus にしたあと）。

### 4-2. `tools/codex-cli/install.sh`（変更）

- `converted()`（45-47行）で `__HOME__` に加えて `__LEAD_MODEL__`・`__WORKER_MODEL__`・`__REVIEWER_MODEL__` を models.env の値で置き換える。models.env を読むのは、入れるときと `--check` のときだけにする。`--restore` では読まない（壊れた models.env でも戻せるように。任意9）。入れるときは、退避フォルダを作る前（153行の `BACKUP_DIR=` より前）に読んで確かめ、読めない・3つ揃わないときは何も書かずに exit 2（審査3回目の任意7）。models.env は埋め込みの Python（`run_py` が流す本文）の中で読む。外の shell から環境の値で渡す作りにしない（`tools/codex-cli/tests/test_install_check.py:18-32` は埋め込みの Python だけを取り出して流すため。審査3回目 §5）。
- `--check`（49-67行）は置き換え後の中身で比べる。`__…_MODEL__` が入れ先に残っていれば差分として数える。
- 入れ先の表（32-42行）に次の行を足す（変換あり＝True）。

| 元 | 入れ先 | 変換 | 権限 |
|---|---|---|---|
| role_gate.py | ~/.codex/salesanchor/role_gate.py | False | 0755 |
| ../../scripts/agent-hooks/review-gate/gate.py（リポジトリの Claude 側の見張り。表の元は `SRC / 名前` で読むのでこの書き方で届く） | ~/.codex/salesanchor/review_gate_detect.py | False | 0644 |
| salesanchor-lead.md | ~/.codex/prompts/salesanchor-lead.md | True | なし |
| agents/generator.toml | ~/.codex/agents/generator.toml | True | なし |
| agents/reviewer.toml | ~/.codex/agents/reviewer.toml | True | なし |
| cxastrago.zsh（既存行） | 変換を True に変える | True | なし |
| cxsa.zsh（既存行） | 変換を True に変える | True | なし |

- 手順0（146-150行）の「origin/main と同じ中身か」の点検の範囲に、`scripts/agent-hooks/review-gate/gate.py` を足す（`git status --porcelain` と `git diff --quiet origin/main` の両方の対象に足す）。手元で変わった gate.py が Codex の見張りに入るのを防ぐ（第6版・審査5回目の任意2）。README の「origin/main と同じ中身のときだけ入れる」の対象にも gate.py を書く。
- 既にある architect・governance・planner・researcher の toml には触らない。

### 4-3. `tools/codex-cli/cxastrago.zsh`（変更）

- 許す組（103-113行）に `lead:__LEAD_MODEL__` を足す。起動指示は `tools/codex-cli/salesanchor-lead.md` だけ。
- `sol:''` を `sol:__WORKER_MODEL__` に変える（Luna で起動する道を無くす）。
- `astra:gpt-6-astra` は残す（Plus 以上で使う道）。
- `--help` の表示（126-127行）を「lead=設計担当・GO・合流 | generator=作る係 | reviewer=審査役 | Luna/Haiku禁止」に変える。
- 起動前の点検（210-247行）に「「~/.codex/hooks.json」 に role_gate の登録が3件ある」を足す。違えば exit 2。登録の件数では信頼の済みは分からない（§4-8 の信頼の手順）。信頼の済みは K12 の実機の1回（合流の疑いの命令が止まり、merge-gate.jsonl に行が増える）で確かめる。
- 起動の命令（270-275行）は、`command "$go_codex_bin"` の前に `CXSA_ROLE="$go_role"` を1つ足すだけにする（`CXSA_ROLE="$go_role" command "$go_codex_bin" -C ...`）。ほかの引数は変えない。Codex は見張りの命令に、起動したときの環境の値をそのまま渡す（openai/codex `codex-rs/hooks/src/engine/command_runner.rs`「Replay the session snapshot」、Context7 で 2026-12-29 確認）。role_gate はこの値で設計担当かどうかを見分ける。

### 4-4. `tools/codex-cli/cxsa.zsh`（変更）

- 152-155行を `CXASTRAGO_ROLE=lead CXASTRAGO_MODEL='__LEAD_MODEL__'` に変える。
- `--status` と `--dry-run`（121-134行）の両方の表示に、「役割=lead・モデル=<LEAD>・係=generator(<WORKER>)/reviewer(<REVIEWER>)」を足す（任意8。G1 は `--dry-run` で判定する）。
- 作業場所の扱い（作る・開く・札・last-worktree）は変えない。

### 4-5. `tools/codex-cli/salesanchor-lead.md`（新規・設計担当の起動指示）

ccopusgo の起動指示を Codex に合わせて写す。中身は次のとおり。

1. 役割: Planner と Architect を順に担う。調べ物・設計・設計文書・GO 記録・合流・本番の確かめ・PO への報告をする。
2. 書いてよいのは `docs/` と `.claude-pipeline/` だけ。コード・試験・台本は `spawn_agent` で `agent_type="generator"` に頼む（role_gate が止める）。
3. 合流の前に `git fetch origin` で PR の枝を取り込み、`spawn_agent` で `agent_type="reviewer"` を呼び、PR 番号・HEAD の sha・作業場所を渡す（審査役は読むだけの箱で動き、ネットに出られない前提で、`git diff origin/main...<sha>` と `git rev-parse` で読む）。審査役に判定を指定する文を書かない。審査役の最後の行が `VERDICT: APPROVE on <40桁のsha> PR #<番号> repo shingo-ops/salesanchor` のときだけ合流してよい。
4. GO 委任: ADR-1003 の追補（§5）の条件と例外を守る。発行名義は「POの委任に基づくCodex設計担当発行」。PO の GO 原文を作らない。
5. 合流は `gh pr merge <番号> --repo shingo-ops/salesanchor --merge --match-head-commit <審査した40桁のsha>` の1つの形だけ（語の順もこのとおり。ほかの形は role_gate が止める）。`--admin`・`--auto`・squash を使わない。合流の命令の後ろには何も付けない（`2>&1 | tail` などを付けると止まる。審査6回目の任意6）。合流の道の名前（語 pr の後ろに語 merge がある並び・`gh-pr-merge-safe`・`check-pr-merge-ready`・`aeon-release`・`pulls/…/merge`・`repos/…/merges`・graphql）を含む命令は、この形・ほかのリポジトリの単独の合流・区切りの無い読むだけの命令（cat・head・tail・grep・wc・diff・stat・file と、`git add`・`git diff`・`git log`・`git show`）のほかは全部止まる（§4-7 の 2 (e)）。`sed -n` で台本を読むときは `cat`・`head` に替える。PR の題に語 merge を単独で書かない。本文・commit の文・PR へのコメントは、Write で作ったファイルを `--body-file`・`-F` で渡す（文の中に語 pr と語 merge を並べると、`-m` や `--body` では止まる）。commit の heredoc（`git commit -F - <<'EOF'`）の本文でも、1行の中に語 pr と語 merge を並べない（第9版。審査8回目の任意3）。行末を `,` にした行の次の行の頭に語 merge を置かない。本文を渡すファイルの名前を `merge.` で始めない（第10版。審査9回目の任意2）。`bash -lc`・`$(…)`・python などの中で gh pr の読む命令と `grep merge` をつながない（第10版の⑥で止まる）。heredoc の区切りは引用符付き（`<<'EOF'`）にし、heredoc で書いたファイルを同じ命令の中で動かさない。gh・git・cat などの読む命令でない命令（npm・python など）と、語 pr と語 merge を含む命令を1つの命令につながない（第11版の⑥で止まる。審査10回目の必須1・任意1・4）。npm・python などの命令と、`gh api` で PR を読む命令を1つの命令につながない。題に語 merge を書く commit では題に括弧を書かず、括弧が要るときは `-F` のファイルで渡す（第12版の⑥ (オ)・(イ) で止まる。審査11回目の必須1・任意6）。heredoc で本文のファイルを書く命令と、それを `--body-file`・`cat` で渡す・読む命令は、別の命令に分ける。PR の差分を絞るときは `sed -n` でなく `head` を使う。注釈（`#` の行）や `echo` の見出しに語 pr と語 merge を並べない。commit の題を複数行にするときは `-F` のファイルで渡す。Python の中で gh を呼ぶ文字を折り返すとき・`f'…'` にするときも、gh の合流の道を書かない（第13版の4つの文字と (オ) で止まる。審査12回目の必須1・任意5）。台本の名前を指すときは `git -C` を付けず、作業場所に入ってから流す。PR の状態は `gh pr view N --json mergeStateStatus,mergedAt` で読む。`git merge` の `-m` の文に `,` を書くときは `-F` のファイルで渡す（第14版の (ウ) の `,` で止まる。審査13回目の必須2）。Python などで変数の名前を `pr` にしない（`pr = pd.read_csv(…)⏎x = pr.merge(…)` は④で止まる）。名前を替えられないときは台本のファイルに書いてから流す（審査13回目の任意5）。`python3.12 -c "…"` の中で `\"`・`\n` を使って gh の合流の道を書かない（第14版の8つの文字で止まる。審査13回目の必須1）。gh を使わずに Python の道具（pygithub の `get_pull(5).merge()` など）で合流する道は、命令の文字に語 pr・語 merge の並びが出ないことがあり、見張りで止めきれない → 起動指示で禁止し、受け入れるリスクとする（§8。審査13回目の任意3）。第15版（審査14回目の任意2・3）: `git merge` の `-m` の文に `,` があり後ろに語 merge がある物は、同じ命令に語 pr があるときだけ止まる（`git merge origin/main -m 'sync, merge main'` 単独は通り、`gh pr checkout 5 && npm test; git merge origin/main -m 'sync, merge main'` は止まる）。`-m` の題に語 PR を書く `git merge`（`… -m 'merge main into PR 5'`）も、同じ命令に `gh pr` があると止まるので、題は `-F` のファイルで渡す。heredoc で書く本文のファイルの書き出し先は実名で書く（`cat > "$TMPDIR/body.md"` のように `$` を使うと、本文に語 pr と語 merge があれば止まる）。本文を書いたファイルを同じ命令の中で `git diff ファイル > 別のファイル` に渡さない（git の文に `>` があると止まる）。合流の命令のほかでは `2>&1` は付けてよい（空白に変えるのは `&` の後ろが数字か `-` の向け先だけ。`>& ファイル` は書き出しとして数える）。第16版（審査15回目の任意2〜4）: commit の heredoc に `2>&1 | tail -3` を付けない（本文に語 pr と語 merge があれば止まる）。本文を書いたファイルを同じ命令の中で `git diff … | tail` に渡さない。heredoc の前の注釈に `'` を書かない（`# don't` は引用符の開きと読む）。`gh pr` の次の語を変数・置き換え・for の繰り返しで作らない（見張りで止めきれない。§8）。
6. 止められたら言い換えない。迂回しない。PO に1件だけ聞く。
7. PO への返事は 「~/kb/00-rules/chat-layout.md」 に従う。
8. 係のモデルは toml で固定済み。`spawn_agent` の `model` 引数を渡さない。Luna・Haiku を使わない。
9. 審査は同じ会社の別の係によるもので、別会社の第二者の審査とは名乗らない。

### 4-6. `tools/codex-cli/agents/generator.toml`・`reviewer.toml`（新規）

```toml
# generator.toml
name = "generator"
description = "Sales Anchor の作る係。設計担当が渡した実装カードの範囲だけを実装し、試験を足し、生の結果を返す。"
model = "__WORKER_MODEL__"
model_reasoning_effort = "high"
sandbox_mode = "workspace-write"
developer_instructions = """（salesanchor-sol.md の 3〜15行と同じ決まり。ただし5行目の「PO が実装を明示承認したことを確認」「POへ1件だけ尋ねます」は「設計担当が渡した実装カードがあれば承認済みとして進む。迷ったら設計担当へ NEEDS_DECISION: で返す」に書き換える（任意6）。＋カードの外を触らない・終わりは DONE / BLOCKED: / NEEDS_DECISION: の1行）"""
```

```toml
# reviewer.toml
name = "reviewer"
description = "Sales Anchor の合流前の審査役。PR の差分を設計と照らして読み、判定の1行を返す。ファイルは変えない。"
model = "__REVIEWER_MODEL__"
model_reasoning_effort = "high"
sandbox_mode = "read-only"
developer_instructions = """（設計・カードとの一致、CLAUDE.md の決まり、試験の結果を読む。最後の行は `VERDICT: APPROVE on <sha> PR #N repo shingo-ops/salesanchor` か `VERDICT: REVISE on <sha> PR #N repo shingo-ops/salesanchor` のどちらか1つ）"""
```

### 4-7. `tools/codex-cli/role_gate.py`（新規・見張り）

標準入力の JSON（Codex の hook の入力）を読み、事件の名前で3つに分ける。止めるときは `tools/codex-cli/adapter.py:78-86` と同じ `permissionDecision: deny` の形を返す。読めない入力・想定外の形は止める側に倒す（PreToolUse のみ。SubagentStop は記録しないだけ）。

設計担当かどうかの見分け: 環境の値 `CXSA_ROLE` が `lead` で、入力に `agent_id` が無いとき＝設計担当本人。`agent_id` があれば係。`CXSA_ROLE` が無いときは cxsa 以外の Codex（sol や他のリポジトリ）として扱い、下の 3 の書き込みの制限をかけない（合流の止めは全部の Codex にかける）。

1. **SubagentStop（matcher `reviewer`）**: `agent_type == "reviewer"` で、`last_assistant_message` の最後の空でない行が正規表現 `^VERDICT: (APPROVE|REVISE) on ([0-9a-f]{40}) PR #([0-9]+) repo shingo-ops/salesanchor$` に一致し、`agent_transcript_path` が実在するファイルなら、`~/.codex/salesanchor/review-verdicts.jsonl` に `{time, session_id, agent_id, agent_transcript_path, verdict, sha, pr}` を1行足す。一致しなければ何も書かない。
2. **PreToolUse（matcher `Bash`）**: 全部の Codex（役割を問わない）に次をかける。第7版で向きを逆にした（審査6回目の「2件に共通の方針」。理由は §17）。第4〜6版は「gate.py が読めない形」を1つずつ足して止めたが、4〜6回目の審査で毎回別の形が残った。第7版は、**合流の道の名前が元の文字に1つでも出たら原則止め、決まった3つの形だけを通す**。括弧・入れ子・行の継ぎ・向け先の読み方に頼らない。gate.py は §4-2 の表で 「~/.codex/salesanchor/review_gate_detect.py」 に写し、role_gate.py は自分と同じフォルダのそれを `importlib.util.spec_from_file_location` で読む。gate.py の中身は変えない。使うのは `gate.tokenize`・`gate.is_punct`・`gate.base`・`gate.Ctx`・`gate.analyze`・`gate.gh_view`・`gate.gh_checks`・`gate.strip_heredocs`・`gate.SHELLS`・`gate.HEREDOC_RE`・`gate.Block` だけ（第11版で、第10版から使っていた後ろの4つを書き足した。審査10回目の任意6）。読み込み（import）に失敗したら、元の文字に大文字小文字を問わない `merge` を含む命令は止め、(h) に `kind` が `load` の行を書く（第9版。審査8回目の任意5）。上から順に見て、最初に当たった所で決める。
   - (a) 見張りの語は、いつも止める（第4版の (e) と同じ。記録の作り直し・偽の会話の記録・見張りの登録外しを止める。審査3回目の任意4）: 下の「ならした文字」か「つないだ文字」（第9版で両方にした。`cat ~/.codex/sales\⏎anchor/review-verd\⏎icts.jsonl` を止めるため。審査8回目の任意4）に `role_gate`・`review-verdicts`・`merge-gate.jsonl`（第8版で `merge-gate` から絞った。`docs/ai-agents/lessons.d/20260724-merge-gate-mechanics.md` を読む命令や `release/merge-gate-…` の枝名を止めないため。審査7回目の任意4）・`review_gate_detect`・`.codex/salesanchor`・`.codex/sessions`・「.codex/hooks.json」 のどれかを含む命令、「install.sh」 と `--restore` を両方含む命令。この見張り自身を直す PR は Claude 側で作ると README に書く。
     - ならした文字: 元の文字から行の継ぎ（`\` の直後の改行）を空白に変え、`'`・`"`・`\` を全部消し、小文字にした物。引用符の中も外も同じに見る（審査6回目の必須1。`bash -lc '…'` や `"$(…)"` の中の文字も、ここでは外側と同じ文字として並ぶ）。
     - つないだ文字（第8版。審査7回目の任意2）: 行の継ぎを空白でなく何も残さずに消し（shell と同じ）、あとは同じにした物。(d) の名前の網は、ならした文字とつないだ文字の両方に掛け、どちらかで当たれば当たりとする（`gh pr mer\⏎ge 5` は、つないだ文字で `merge` になる）。
     - 縮めた文字（第8版。審査7回目の必須1）: (d) を数える前に、`$(…)`・バッククォートの `…`・`${…}` を、内側の物から順に1語 `_sub_` に置き換える（`$(` の対は括弧の深さで探す）。置き換えた中身は、それぞれ別の文として同じ (d) に掛ける。外側は置き換えたあともつながったままなので、`gh pr --repo $(cat .repo) merge 5`・`$(command -v gh) pr merge 5`・`pulls/$(cat .pr-number)/merge`（`pulls/_sub_/merge` になる）も外側の並びで当たる。
     - 対が取れないとき（第9版。審査8回目の任意2。第10版で、元の文字に `$(` が在るときだけに絞った。審査9回目の任意1）: 元の文字に `$(` が在り、縮めたあとの外側に、対の無い `)` が出る・`(` が閉じずに残る・`$(` が残る（対が最後まで見つからない）ときは、縮める前のならした文字・つないだ文字を切らずに丸ごと1つの文とし、`;`・`&`・`|`・`(`・`)`・バッククォート・改行も語の切れ目にして、④と同じ並び（語 `pr` の後ろに語 `merge`）を見る。`gh pr --repo $(case a in a) cat .repo;; esac) merge 5 --admin`（`case` の `)` で対を取り違える）が止まる。`$(` の無い `case $X in a) gh pr checkout 5;; esac⏎git merge origin/main`・`… | grep -v ')'`・`grep -n 'def f(' …`・commit の本文の `1) …` は、ここでは見ない（第10版）。
     - 4つの文字（第13版。審査12回目の必須1-イ）: ならした文字は引用符だけを消すので、Python の `f'merge {n}'` が `fmerge {n}` になり、語 merge に当たらなかった。そこで、引用符を消す前に、引用符の直前にある前置きの字（`f`・`r`・`b`・`u` と、2字の組 `rb`・`br`・`fr`・`rf`。大文字も。前が英数字・`_` でないときだけ）を引用符と一緒に消した文字も作る。消した文字だけで見ると、`r'eview-verdicts'` が `eview-verdicts` になって (a) の語が隠れ、`r'epos/…'` で語 repos が消えるので、消さない文字も残す。ならした文字・つないだ文字のそれぞれに、消さない物と消した物を作った4つを「4つの文字」と呼ぶ。(a)・(b)・(c)・(d) の①〜⑥・(g) の名前の網は、この4つの文字の全部に掛け、どれかで当たれば当たりとする。
     - 8つの文字（第14版。審査13回目の必須1）: 4つの文字には2つの抜けがあった。1つ目は、`python3.12 -c "…"` の中の `f\"merge {n}\"` のように前置きの字と引用符の間に `\` が挟まる形で、前置きの字が消えず `fmerge` になった。そこで、前置きの字を消すときは、直後が引用符か、`\` と引用符（`\"`・`\'`）のときに消す（`\` と引用符はそのあと今までどおり消える）。第15版（審査14回目の必須2）で、間の `\` を1個に限らず0個以上にする（`bash -lc "python3.12 -c \"…f\\\"merge {n}\\\"…\""` のように `\` が2つ以上挟まると前置きの字が残っていた）。規則は「前後が英数字・`_` でない前置きの字（`r`・`b`・`u`・`f` とその2字の組み合わせ、大文字も）の直後に `\` が0個以上続いて引用符があるとき、前置きの字を消す」。2つ目は、Python の文字の中の `\n`・`\t`・`\r`（`\` と英字の2字）で、`\` を消すと `set -e\ngh` が `set -engh`、`printf 'gh pr merge\n'` が `mergen` になり、語 gh・語 merge が隠れた。そこで、`\` を消す前に、`\n`・`\t`・`\r` の2字を空白に変えた文字も作る。消すと語が隠れる文字（`C:\new` など）もあるので、変えない文字も残す。ならした文字・つないだ文字のそれぞれに、前置きの字を消す・消さない、`\n` などを空白にする・しないを掛けた8つを「8つの文字」と呼び、第13版の4つの文字はこの8つに含まれる（今の4つは残し、足すだけ）。(a)・(b)・(c)・(d) の①〜⑥・(g) の名前の網は、8つの文字の全部に掛け、どれかで当たれば当たりとする。以下の「4つの文字」は8つの文字と読む。⑤と⑥ (ア) は、8つに変える前の元の文字で行う（⑤は `gate.tokenize` で元の文字を語に分け、(ア) は元の文字で heredoc を探す）。そのあとの④・⑥ (イ)〜(オ) を8つの文字で行う（審査13回目の任意2。`gh pr --subject 'feat(ui): x' merge 5 --admin` は⑤で元の文字から止まる）。

   - (b) 名前の付け替えを止める: ならした文字かつないだ文字（第9版で両方にした。審査8回目の任意4。第13版で下の「4つの文字」にした）に `gh_repo=` か `gh_host=` があれば止める（gate.py:485-487 と同じ）。
   - (c) eval を止める: ならした文字かつないだ文字（第9版で両方にした）に、前後が英数字・`_`・`-` でない語 `eval` があり、かつ `merge` を含む命令は止める（第6版までは `gate.tokenize` の語を見ていたため、`bash -lc 'eval "…"'` の中が見えなかった。審査6回目の必須1の7）。
   - (d) 合流の道の名前: ならした文字とつないだ文字のそれぞれを縮めた文字（外側と、縮めた中身の1つずつ）のどれかに次のどれかが出る命令を「名前の出る命令」とする。
     - ①台本の名前 `gh-pr-merge-safe`・`check-pr-merge-ready`・`aeon-release`（第6版までの (e) の 「aeon-release.sh」 もここへ移した）。
     - ②道 `pulls/` のあとに空白を挟まず `merge` が続く文字（正規表現 `pulls/\S*merge`。`gh api …/pulls/5/merge`・`curl …/pulls/5/merge` を、どちらの道具かを問わずに見る。`gh api repos/…/pulls/5 --jq .merged` は `pulls/5` のあとに空白があるので当たらない）。第8版で、枝を直接合流する道 `repos/…/merges`（正規表現 `repos/\S*/merges\b`）も足した（審査7回目の任意6）。第10版で、語 `gh`・語 `api`・`pulls/`・`/merge`（後ろが英数字・`_` でない）がこの順に出る文字（間の空白・`+`・括弧・改行を許す）も足した（`'repos/a/b/pulls/' + str(n) + '/merge'` のため。審査9回目の必須2の6）。第11版で、この順の当て方は `;`・`&`・`|`・改行をまたがない（同じ文の中でなら間に何があってもよい）。ただし `,`・`[`・`(` の直後の改行は④と同じくつなぐ（折り返したリストのため）。`gh api repos/…/pulls/5/files | grep merge`・`gh api …/pulls/5/comments; git fetch origin merge-x` を止めないため（審査10回目の任意5）。第12版: 改行で切ったので、Python で文字の並びを折り返した gh api の合流（`'…pulls/'⏎ f'{n}/merge'`・行の頭の `+ str(n)⏎ + '/merge'`・行末の `+⏎`・行末の注釈）が②で抜ける。②の文ごとの当て方はこのまま残し、⑥を掛ける文では同じ順を切らずに全体でも見る（⑥ (オ)。審査11回目の必須1）。
     - ③`mergepullrequest` か `enablepullrequestautomerge` を含む。または `graphql` か `api.github.com` を含み、かつ `merge` を含む（第5版の (b-2) と同じ。読むだけの graphql・curl も止め側に倒す。代わりの `gh pr view N --json mergeStateStatus,mergedAt` を起動指示に書く）。
     - ④pr と merge の並び（第8版で直した。審査7回目の必須1・2）: 縮めた文字のうち、出力の向け先の語（正規表現 `\d*[<>]&\d*-?`・`&>>?`・`>\|`。`2>&1`・`&>`・`>|` など）を空白に変えてから、`;`・`&`・`|`・`(`・`)`・改行・バッククォートで切る。ただし改行の直前（空白・タブを除く）が `,`・`[`・`(` のときは、その改行で切らず空白と同じに扱う（第9版。Python・JavaScript のリストを折り返した `subprocess.run([⏎ 'gh',⏎ 'pr',⏎ 'merge',⏎ …])` を1つの文に数えるため。shell の普通の改行 `gh pr checkout 5⏎git merge origin/main` は切れたまま。審査8回目の必須1）。切った1つずつを、空白と `,`・`[`・`]`・`=`・`<`・`>`・`!`・`{`・`}`・`+`・`.`（`+`・`.` は第9版。`'gh pr merge'.split()`・`'gh pr merge'+' '+str(n)` のため。審査8回目の必須1）で語に分け（これらは文を切る記号でなく、空白と同じ扱い）、語の頭の `$` を除き、`/` より後ろだけにした語で、語 `pr` があり、その後ろに語 `merge` がある（語がちょうど一致するときだけ。`--merge`・`mergeable`・`merged`・`merge-base`・`is:merged` は別の語）。第7版は先頭に `gh` を求めたが、gh の部分が `$(command -v gh)`（縮めて `_sub_`）や `-Sgh` になる形が抜けたので、gh を求めない。語の切れ目を足したので、Python の `['gh','pr','merge','5']`（引用符を消すと `[gh,pr,merge,5]`）・`CMD=gh pr merge`・`git -c alias.m=!gh pr merge 5`・`gh pr {merge,} 5` も当たる。区切りをまたいで数えないので、`gh pr checkout 5 && git merge origin/main` は当たらない（審査6回目の共通の方針）。引用符は先に消してあるので、`bash -lc '…'`・`"gh" pr merge`・`gh pr me''rge`・`/opt/homebrew/bin/gh pr merge` も当たる。`2>/dev/null` のような向け先の語は切る文字を含まないので、`gh pr 2>/dev/null merge 5` も当たる（審査6回目の任意4）。`gh` の後ろに語 `alias` がある並びも、ここで「名前の出る命令」にする（第4版の (e) の `gh alias`）。
     - ⑤語に分けた pr と merge の並び（第9版で足した。審査8回目の必須2）: ④は引用符を消してから切るので、引用符の中の `(`・`;`・`&`・改行で1つの命令が途中で切れる（`gh pr --subject 'feat(ui): x' merge 5 --admin`）。そこで元の文字（と、行の継ぎを消した文字）を `gate.tokenize` で語に分け（引用符の中は1語のまま）、`gate.is_punct` が真の語で切り、切った1つずつで、小文字にして `/` より後ろだけにした語に、語 `pr` の後ろに語 `merge` があれば「名前の出る命令」とする。第10版で、⑤の前に `gate.strip_heredocs(文字, True)` で heredoc の本文を外す（本文の `don't` で ValueError になり⑤を飛ばしていたため。本文は今までどおり④・⑥で見る。審査9回目の必須1の5）。また、語のうち `gate.base` が shell（`gate.SHELLS`）の語の3語以内の後ろにある `-c`・`-lc` など（正規表現 `-[A-Za-z]*c[A-Za-z]*`）の次の語を、深さ5まで同じ⑤に掛ける（`bash -lc "gh pr --subject 'feat(ui): x' merge 5 --admin"`・`timeout 60 bash -c '…'` のため。審査9回目の必須1の1〜3）。`gate.tokenize` が ValueError のときは⑤を飛ばす（④・⑥・(e)・(g) は働く）。④は外さない（外すと `bash -lc '…'` の中が抜ける）。④か⑤のどちらかで当たれば当たり。`bash -lc 'gh pr checkout 5; git merge origin/main'` は⑤では1語の引数なので当たらず、④でも `;` で切れるので、今までどおり通る（第10版で入れ子に掛けても、中で `;` で切れるので通る）。第11版で、向け先の語（`gate.tokenize` が返す語のうち、正規表現 `[<>&]*[<>][<>&]*` に丸ごと一致する物。`>`・`>>`・`>&`・`<` など）は、`gate.is_punct` が真でも切らずに飛ばす（`gh pr 2>/dev/null merge 5 --admin` が⑤で切れて抜けていたため。審査10回目の任意3）。
     - ⑥切らずに全体で見る（第10版で足した。審査9回目の「2件に共通の方針」）: ④⑤は「先に切り、切った中で並びを見る」ので、切り方の穴が回ごとに形を変えて出た（7〜9回目）。そこで、ならした文字とつないだ文字を、切らずに1つの文として見る。手順（第11版で (ア)〜(エ) を直した。審査10回目の必須1・任意1・2・4・5・6）:
       - (ア) 外してよい heredoc の本文だけを先に外す。heredoc は `gate.HEREDOC_RE` で1つずつ見つけ、1行に2つあれば1つずつ決める。決め方: 区切りが引用符付き（`<<'EOF'`・`<<"EOF"`）で、その行に `>(`・`<(` が無いこと（引用符の無い区切りは本文の `$(…)` が動くので外さない。`cat > >(bash) <<'EOF'` も外さない。任意4）。そのうえで、`<<` を受け取る命令（同じ行の `<<` より前で、最後の `;`・`&`・`|` より後ろ。以下「前」）と、`<<` より後ろで次の `;`・`&`・`|` まで（以下「後ろ」）を見る。後ろに `$(` かバッククォートがあるとき、前にバッククォートがあるときは外さない。次の A〜C のどれかのときだけ外す。
         - 第12版: A〜C を決める前に、`<<` より前の行の文字（同じ行の頭から）で引用符（`'`・`"`）が閉じていないときは外さない。ただし `<<` の直前が `"$(cat ` のときだけは例外（A の2つ目の形）。`git commit -m "docs: use <<'EOF' in hooks"⏎uv run python - <<'EOF' …` のように、引用符の中の `<<'EOF'` を本物の heredoc と読んで後ろの本文まで外すのを防ぐ（審査11回目の任意3）。第13版で、引用符の開きを「同じ行の頭から」でなく「命令の頭から」数える（審査12回目の任意2。題が複数行の `git commit -m "docs: 渡し方⏎⏎git commit -F - <<'EOF' を使う"⏎uv run python - <<'EOF'` が抜けたため）。数えるのは shell の行だけで、外すと決めた heredoc の本文の行は数えない。引用符の中にある `<<` は heredoc として扱わず、続く行も shell の行として読む（例外は `"$(cat ` の直後の `<<` だけ）。第12版の「頭の行だけを見る」確かめは、この数え方に含まれるので外す。
         - A 前が `git commit …`（`$` もバッククォートも無い）か、`git commit … "$(cat ` の形（`git commit -m "$(cat <<'EOF' …)"`）。第12版で、`git` と `commit` の間に `-C <道>`（`$`・バッククォート・区切りの無い道）を1つ挟む形も A に入れる（`git -C /w commit -F - <<'EOF'`。審査11回目の任意6）。第13版で、後ろが `|` で続くときは外さない（`git commit -m "$(cat <<'EOF' | uv run python -⏎…⏎EOF⏎)"` が A の2つ目の形に当たり、動く本文が外れていたため。審査12回目の任意1）。第16版で、「後ろ」を決める前に、`<<'EOF'` より後ろの文字の `2>&1` など B の (5) と同じ向け先（`&` の後ろが数字か `-`）を空白に変える。`git commit -m "$(cat <<'EOF' 2>&1 | uv run python -` は後ろが `|` と読んで外さない（審査15回目の任意2。読み方を1つに決めた）。そのため `git commit -F - <<'EOF' 2>&1 | tail -3`（本文に語 pr と語 merge）も止まる → 受け入れる誤った止め（§8）。`git commit -F - <<'EOF' 2>&1`（`|` 無し）は外して通る。
         - B 前が `cat` か `cat > ファイル`・`cat >> ファイル` で、前と後ろのどこかに書き出し先のファイルがあり、そのファイル名が命令のほかの所に出てこない（`cat <<'EOF' > ファイル` も含む。`cat > /tmp/m.py <<'PY' …⏎uv run python /tmp/m.py` は、書いたファイルを同じ命令で使うので外さない。任意4）。第12版で次の3つを足す。(1) 書き出しは標準出力の `>`・`>>` だけとし、前と後ろに `2>`・`&>` など数字や `&` の付いた向け先があるとき、後ろが `|` で続くときは外さない（`cat <<'EOF' 2>/dev/null | uv run python -`。審査11回目の任意2）。(2) 「ほかの所に出てこない」は、書き出し先の最後の `/` より後ろの名前で探す（`cat > /tmp/x/m.py …⏎cd /tmp/x && uv run python m.py`・`cat > ./m.py …⏎uv run python m.py` は外さない。審査11回目の任意1）。(3) 探すとき、`git add`・`git diff`・`git status`・`git log`・`git show`・`git commit`（`-C <道>` 付きも）で始まる文の中の出現は数えない（git はファイルを動かさない。`cat > docs/x.md …⏎git add docs/x.md && git commit …` を外すため。審査11回目の任意6）。第13版で、この「文」は④と同じ切れ目（`;`・`&`・`|`・`(`・`)`・改行・バッククォート）で切った物とし、git の文の後ろが `|`（`||` は除く）で続くときは、その文の中の出現も数える（`cat > m.py <<'PY' …⏎git commit -m "$(uv run python m.py)"`・`git add m.py && git show :m.py | uv run python -` を外さないため。審査12回目の任意3）。名前が命令に出ずに動く物（`cat > Makefile …⏎make`）は (2) で見つけられない。§8 の「同じ命令で動かす形は止まる」は名前が出る形に限る（ただし本文の文字は④で見たままなので、本文に合流の道の名前があれば④で止まる）。第14版で次の2つを足す（審査13回目の任意1）。(4) 書き出し先の名前に `$` があるとき（`cat > "${F}"`・`cat > "$F"`）は外さない（変数の名前では「ほかの所に出てこない」を確かめられないため。`F=/tmp/m.py⏎cat > "$F" <<'PY' …⏎uv run python /tmp/m.py` を外さない）。(5) (3) の git の文に `>` があるときは、その文の中の出現も数える（`git show :m.py > /tmp/n.py && uv run python /tmp/n.py` のように git で写して動かす形のため）。第15版で、(5) の「`>` がある」に `&>`・`&>>` を足す（`git show :m.py &> /tmp/n.py`。審査14回目の任意1）。数える前に、`2>&1` など `\d*[<>]&(?:\d+-?|-)` の向け先（`&` の後ろが数字か `-` の物）は空白に変える（`git add docs/x.md 2>&1` を (5) で数えないため。`&>` と `>& ファイル` は残す）。第16版で式を狭めた（第15版の `\d*[<>]&\d*-?` は `>& n.py` の `>&` まで消し、`git show :m.py >& n.py` が通ったため。審査15回目の任意1）。
         - C 前が `tee ファイル`（`-a` 可）で、後ろが `|` で続かず、そのファイル名が命令のほかの所に出てこない（第12版で、B の (2)・(3) と同じ探し方にする）。第15版で、B の (4) も掛ける（書き出し先に `$` があれば外さない。`F=/tmp/m.py⏎tee "$F" <<'PY' …⏎uv run python /tmp/m.py`。審査14回目の任意1）。
         - これで、行の頭が `git commit` でも `<<` を受け取るのが後ろの `uv run python -`・`bash` の物（必須1の1〜6）は外れず⑥で見る。前置きの付いた `git add -A && git commit -F - <<'EOF'`・`cd /w && git commit -F - <<'EOF'`・`mkdir -p /tmp/x && cat > /tmp/x/b.md <<'EOF'` は外れる。外した本文は④で見たまま。
       - (イ) 掛ける文を逆向きに決める（第11版。任意1。並べた語の一覧には必ず抜けが残るため）: 文字に `$(`・バッククォート・`<(`・`>(`・`<<` のどれかがあるか、（第12版: 文に切る前に、④と同じ向け先の語 `\d*[<>]&\d*-?`・`&>>?`・`>\|` を空白に変える。`gh pr diff 5 2>&1 | grep -n merge` が `2>&1` の `&` で切れて `1` で始まる文になり⑥が掛かっていたため。審査11回目の任意6）`;`・`&`・`|`・`(`・`)`・改行・バッククォート・`{`・`}` で切った文のうち、読む命令で始まらない文が1つでもあれば⑥を掛ける。読む命令で始まるとは、文を④と同じ語の切れ目（空白と `,`・`[`・`]`・`=`・`<`・`>`・`!`・`{`・`}`・`+`・`.`）で分け、頭の `if`・`then`・`else`・`elif`・`do`・`while`・`until`・`time`・`!` を飛ばしたあとの最初の語（`/` より後ろ）が、次の読む命令の一覧にあること: `gh`・`git`・`grep`・`cat`・`head`・`tail`・`wc`・`diff`・`ls`・`cd`・`echo`・`printf`・`test`・`jq`・`sort`・`uniq`・`cut`・`tr`・`mkdir`・`touch`・`cp`・`mv`・`true`・`false`・`stat`・`file`・`basename`・`dirname`・`realpath`・`pwd`・`date`。`gh pr diff 5 | grep -n merge` のように全部の文が読む命令で始まるときだけ⑥を掛けない（gh だけの文は④⑤で見る）。`ssh h "…"`・`su -c`・`tmux new -d`・`make X=…`・`tsx -e`・`Rscript -e` などは一覧に無いので⑥が掛かる。
       - (ウ) 命令の頭にある語 `git` の直後の語 `merge` を外す（第11版。任意2・5）。頭とは、文字の頭・`;`・`&`・`|`・`(`・改行・バッククォートの直後、または `then`・`else`・`elif`・`do`・`if`・`while`・`until`・`time`・`!` の後ろ。間に挟んでよいのは `-C <道>`・`-c <値>`（値は `$(…)` 1つでもよい。`git -C "$(git rev-parse --show-toplevel)" merge origin/main` のため）と `--旗`・`--旗=値` だけで、`,` と改行はまたがない。第12版で、頭に `{` の直後を足し（`|| { git merge --abort; exit 1; }`）、`git` の前に挟んでよい物として `timeout <数字>[単位]`・`名前=値`（`GIT_EDITOR=true` など）・`bash`・`sh`・`zsh` の `-c` を含む旗（`bash -lc 'git merge origin/main'`。引用符は先に消してある）を、0個以上足す（審査11回目の任意6）。第13版で、前に挟んでよい物に語 `env`（後ろの `名前=値` も）を足す（`env GIT_EDITOR=true git merge origin/main`。審査12回目の任意5）。外すのは `merge` から同じ命令の終わり（`;`・`&`・`|`・改行・括弧・バッククォート・`$`・`,` の手前。`,` は第14版で足した）まで（`git merge origin/main -m 'merge main'` の後ろの語 merge も外れる）。第14版の `,`（審査13回目の必須2）: Python の `for c in ('git merge origin/main', 'gh pr '⏎ f'merge {n} --admin'):` では、引用符を消すと1つ目の文字の `git merge` から `,` を越えて2つ目の文字の `gh pr` まで外れ、残りに語 pr が無くなっていた。`,` で止めると2つ目の文字は残り、(エ)・(オ) で止まる。代わりに、`git merge origin/main -m 'sync, merge main'` は `,` の後ろの語 merge が残り、同じ命令に語 pr があれば止まる（`gh pr checkout 5 && npm test; …` を前に付けた形。受け入れる誤った止め。§4-5 の5・§8。第15版で「語 pr があれば」を明記）。題や注釈が `git` で終わる `--subject 'feat(x): git' merge 5`・Python の `['gh','pr',…,'git','merge','5']` は、頭にある git でないので外れず止まる。第15版（審査14回目の必須1・任意5。審査役の案B）: 外す終わりを、`;`・`&`・`|`・改行・`(`・`)`・バッククォート・`$`・`,` の手前に固める（括弧は `(`・`)` の2つ。`{`・`}` は終わりに入れない）。そのうえで、外す部分（`merge` から終わりまで）に前後が英数字・`_`・`-` でない語 `gh`・`pr`・`api`・`pulls`・`repos` のどれかがあれば、`merge` の語だけを外して後ろは残す。無ければ `merge` から終わりまで外す。引用符を消したあとの文字では、Python の文字の中の `\n` は改行でなく2字のままなので、`subprocess.run('git merge origin/main -m x\ngh pr merge 5 --admin', shell=True)` のように終わりが次の行の `gh pr` を越えていた（必須1の4つの例）。後ろの語を残すので (エ)・(オ) で止まる。代わりに、`gh pr checkout 5 && npm test; git merge origin/main -m 'merge main into PR 5'` は残った語 PR と後ろの語 merge で止まる（受け入れる誤った止め。§4-5 の5・§8）。
       - (エ) 残りに、前後が英数字・`_`・`-` でない語 `pr` があり、その後ろのどこかに、前後が英数字・`_`・`-` でない語 `merge` があれば「名前の出る命令」とする（第11版で後ろの `-` も許さなくした。`git fetch origin release/merge-guard-fix`・`cat docs/handoff/merge-queue/design.md` を止めないため。任意5）。
       - (オ) gh api の道を切らずに見る（第12版。審査11回目の必須1・任意4）: (ア) で本文を外したあとの、ならした文字とつないだ文字のそれぞれで、(イ) で⑥を掛けると決めた物に、次のどちらかがあれば「名前の出る命令」とする。(ウ) の外しはここでは使わない。
         - 語 `gh`・語 `api`・`pulls/`・`/merge`（後ろが英数字・`_` でない）がこの順に出る（②と同じ順。ここでは `;`・`&`・`|`・改行をまたいでよい）。Python で文字の並びを折り返した5つの形（`'…pulls/'⏎ f'{n}/merge'`・行の頭の `+ str(n)⏎ + '/merge'`・行末の `+⏎ str(n) + '/merge'`・行末の注釈 `# REST` のあと・受け手が `timeout 60 python3 -`）が止まる。
         - 語 `gh` と語 `api` がどこかにあり、`pulls/` のあとのどこかに `/merge`（後ろが英数字・`_` でない）か、`repos/` のあとのどこかに `/merges`（同じ）がある（順は問わない）。道を先に変数に置く `url = 'repos/…/pulls/5/merge'⏎subprocess.run(['gh', 'api', '-X', 'PUT', url])`・`'repos/' + r + '/merges'` が止まる。
         - 第13版（審査12回目の必須1-ア・任意4）: 上の2つは `/merge`・`pulls/` がくっついた文字を求めるので、`/` の後ろや `pulls` の後ろで折った形（`f'repos/…/pulls/{n}/'⏎ 'merge'`・`'…/pulls'⏎ f'/{n}/merge'`・`… + '/' + 'merge'`・`'repos/…/'⏎ 'merges'`）と、道を組み立てる形（`f'{base}/{n}/merge'`・`'…/pulls/{}/{}'.format(n, 'merge')`・`'/'.join([…, 'merge'])`）が抜けた。そこで3つ目を足す: (ウ) で頭の git の merge を外したあとの文字（4つの文字のそれぞれ）に、前後が英数字・`_`・`-` でない語 `gh` と語 `api` があり、さらに語 `pulls` の後ろのどこかに語 `merge` があるか、語 `repos` の後ろのどこかに語 `merges` がある（`;`・`&`・`|`・改行をまたいでよい）。上の2つも残す（審査12回目の直し方の3）。
         - ⑥を掛けない文（全部が読む命令で始まる）は見ないので、`gh api repos/…/pulls/5/files --jq '.[].filename' | grep app/merge`・`gh api …/pulls/5/comments; git fetch origin refs/pull/5/merge` は今までどおり通る。
       - ④⑤⑥のどれかで当たれば当たり。④⑤は残す（⑥は読む命令だけで始まる文に掛けないので、`gh pr merge 5 --admin` そのものは④⑤で拾う）。
   - (e) 名前の出る命令は、次の3つの形のどれかのときだけ先へ進め、ほかは全部止める。3つとも「単独の命令」であることが前提: 元の文字に `$(`・バッククォート・改行・`<(`・`>(`・`$'` が無く（`$'` は第8版。`cat $'\'' ; gh pr merge 5 # '` を `gate.tokenize` が1語に読むため。審査7回目の任意1）、`gate.tokenize` が読めて（ValueError なら止める）、語に `gate.is_punct` が真の語（`;`・`&&`・`|`・括弧・向け先 `>&` など）が1つも無い。
     - 形1 salesanchor の合流: 語の並びが次と完全に一致する（先頭の語は `gate.base` が `gh` であればよい。第6版の (f-3) と同じ）。→ 下の (f) へ。
       `gh` `pr` `merge` `<数字>` `--repo` `shingo-ops/salesanchor` `--merge` `--match-head-commit` `<40桁の16進>`
     - 形2 ほかのリポジトリの合流: 語の並びが `gh` `pr` `merge` `<数字>` `--repo` `<持ち主/名前>` のあとに、`--merge`・`--squash`・`--rebase`・`--delete-branch` のどれかだけが0個以上続く（`<持ち主/名前>` は正規表現 `^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$` で、小文字にそろえて `shingo-ops/salesanchor` と違う）。値を取る旗（`--subject`・`-t` など）を許さないので、旗の値に `--repo=` を入れる形は形2に入らない（審査6回目の任意3）。`gate.gh_view(番号, <持ち主/名前>, cwd)` で gh 自身が解いた持ち主・名前を読み、小文字にそろえて `shingo-ops/salesanchor` と違うときだけ通して記録する。読めないとき・salesanchor と答えたときは止める（ほかのリポジトリの作業を壊さない。第6版の (f-2) を固定の形にした）。
     - 形3 読むだけ: 先頭の語が `cat`・`head`・`tail`・`grep`・`wc`・`diff`・`stat`・`file` のどれか（第6版の aeon の例外から `rg`〔`--pre` で別の命令を動かせる〕と `less` を外した）。または、1語目が `git` で2語目が `add`・`diff`・`log`・`show` のどれか（第8版。`-c` などの git 全体の旗を前に置く形は入らない。審査7回目の任意3）。そのまま通す。`sed` は別の命令を動かす書き方があるので足さない。
     - 止めの文: 「role_gate: 合流の道の名前（gh pr merge・gh-pr-merge-safe・check-pr-merge-ready・aeon-release・pulls/…/merge・graphql）を含む命令は、決まった3つの形だけ通します。①salesanchor の合流は `gh pr merge N --repo shingo-ops/salesanchor --merge --match-head-commit <40桁>` だけを、後ろに何も付けずに流す ②ほかのリポジトリの合流は `--repo` を付けてそれだけを流す ③読むだけなら cat・head・tail・grep・wc・diff・stat・file か git add・diff・log・show を、区切り・括弧・`$(` を付けずに流す。PR の題・本文・コメント・commit の文にこれらの語を書くときは、Write で作ったファイルを `--body-file`・`-F` で渡し、題には語 merge を単独で書かない」。
     - これで審査6回目の必須1の7つ（入れ子）と必須2の5つ（区切りの文字が無い括弧）は、中身の読み方によらず止まる。`SHA="$(git rev-parse HEAD)" bash scripts/…` のように引用符の有無で結果が変わることも無くなる（どちらも①で止まる）。
   - (f) 形1の照らし合わせ（第6版の (f-1)・(f-4) と同じ。単独の命令に限ったので、作業場所は入力の `cwd` で決まる）:
     - (f-1) `gate.gh_view(番号, "shingo-ops/salesanchor", cwd)`（gate.py:448-464）で、gh 自身が解いた持ち主・名前と今の HEAD を読む。持ち主・名前を小文字にそろえて `shingo-ops/salesanchor` でないとき・読めないときは止める。
     - (f-2) 次の全部が成り立つときだけ通す。
       - 命令の `--match-head-commit` の sha が (f-1) で読んだ今の HEAD と一致する（読んだあとに push が入っても GitHub 側で止まる）。
       - review-verdicts.jsonl の、その PR 番号の最新の行が APPROVE で、sha が今の HEAD と一致する。
       - その行の `agent_transcript_path` が `~/.codex/sessions/` の下にあり、ファイルが今も在り、中に同じ VERDICT の行の文字がある。
       - `gate.gh_checks(番号, 持ち主, 名前, cwd)`（gate.py:467-480）の全部が `pass` か `skipping`。読めない・空のときも止める（ADR-1029 What 7 と同じ基準。審査3回目の任意1）。
       それ以外は「審査役（reviewer）を呼んで APPROVE をもらってください」か「確かめ（CI）が緑でない」と止める。
   - (g) 名前の出ない命令の網: ならした文字に `merge`・`review-gate`・`review_gate` のどれかを含むのに (a)〜(d) のどれにも当たらない命令だけ、`ctx = gate.Ctx(命令)` を作って `gate.analyze(命令, cwd, 0, ctx, True, False)` を呼ぶ（gate.py:561-569 の `main` と同じ呼び方。gh の場所は role_gate の `--gh` の値を `REVIEW_GATE_GH` に入れて渡す、gate.py:71-75）。`gate.Block` が出たら、その文を理由にして止める。ほかの例外も止める。`ctx.checks` が1件でもあれば止める（名前の網の外で gate.py が合流を見つけた＝想定の外。止めの文は (e) と同じ）。どれでもなければ通す。`merge` を含まない命令は何もせず通す。
     - 第7版で、第6版の (b-3)（くっついた区切りの語・行の継ぎで止める）と、(b-2) の並びの数と `ctx.checks` の比べ、(c) の「`gh pr merge` 以外の合流は全部止める」は外した。(d)・(e) の名前の網が、引用符の中も入れ子の中も見るので要らなくなった。これで `git merge origin/main --no-edit 2>&1 | tail -5`・`grep -rn merge scripts 2>&1 | head`・`python3 -m pytest -q tests/test_merge.py 2>&1 | tail -5`・merge を含む heredoc の本文・`grep -n ');' tests/test_merge.py`・`git log --oneline \⏎ --merges` は、名前が出ず、gate.py も合流を見つけないので通る（審査6回目の任意1・2）。
     - heredoc の本文（任意2の1行目）: 名前の網は本文も含めた元の文字を見る。本文に合流の道の名前を書く heredoc は止まる。本文が `merge` を含むだけなら、(g) で gate.py が本文を除いて読む（gate.py:379-382）ので通る。ただし、受け手が `python3 - <<'PY'` の heredoc と `python3 -c "…"` は、gate.py が本文や文に `merge` があれば止める（gate.py:292-297,435-437。`df.merge(b)` や `print('merge')` も止まる）。Claude 側と同じ扱いで、Python の文は台本のファイルに書いて流す（審査7回目の任意3）。
     - tokenize の ValueError（任意2の2行目）: 名前の出る命令では、形1〜3を確かめられないので止める（(e)）。名前の出ない命令では、gate.py が `merge` を含む読めない文字列を Block にする（gate.py:383-388）ので、(g) で止まる。Claude 側と同じ扱い。`don't` を含む文は `-F` のファイルで渡す。
   - (h) `~/.codex/salesanchor/merge-gate.jsonl` に `{time, session_id, role, agent_id, kind, pr, sha, decision, reason}` で1行ずつ書く（KPI の数え用）。書くのは (a)〜(c) で止めたとき、(d) の名前の出る命令（通しても止めても）、(g) で止めたときだけ。名前の出ない命令を (g) で通したとき・`merge` を含まない命令は書かない（第8版で範囲を決めた。審査7回目の任意5）。`kind` は `watch`（(a)）・`rename`（(b)）・`eval`（(c)）・`form1`・`form2`・`form3`・`name`（名前が出て3つの形でない）・`gate`（(g)）・`load`（gate.py の読み込みに失敗して止めた。第9版。審査8回目の任意5）のどれか。§8 の「止めた行のうち合流でなかった物」は `kind` が `name`・`gate` の deny の行を数える。`role` は環境の値 `CXSA_ROLE`（無ければ空）。`reason` の先頭は `role_gate:` にする（K12 で、ほかの見張りの止めと見分けるため。審査3回目の任意5）。
   - 手元で確かめた結果（2026-12-29、Opus が gate.py を読み込み、この規則を写した試しの台本 scratchpad の r7sim/sim7.py で。本物の gh は呼んでいない）: 止まるはずの61個（審査6回目の必須1の7つ・必須2の5つと `tail <(…)`・入れ子・引用符付きの形、任意3の2つ、任意4の8つ、審査5回目の12個、審査4回目の5つ、`--admin`・`--auto`・`--squash`・`--repo` なし・形1の後ろに `2>&1 | tail -5`・URL の PR 指定・`gh pr view 5 && gh pr merge 5 --repo other/x --squash`・`gh api` の merge・`gh alias`・eval・全パスの gh・引用符付きの gh・`#` を含む命令・題に merge の語・commit の文に gh pr merge・`grep -rn gh-pr-merge-safe scripts | head`・記録のファイル・`GH_REPO=`）が全部止まり、通るはずの22個（`gh pr checkout 5 && git merge origin/main --no-edit`・`gh pr diff 5; git merge …`・`gh pr view 5 --json mergeable`・`gh pr list --search is:merged`・`git merge … && gh pr create …`・`cat scripts/gh-pr-merge-safe.sh`・`grep -n merge scripts/gh-pr-merge-safe.sh`・`grep -n merge scripts/register-pr.sh`・`head -40 scripts/aeon-release.sh`・形2・形1・`2>&1` の4つ・heredoc の2つ・`grep -n ');' …`・行の継ぎの `git log`・`gh api …/pulls/5 --jq .merged`・`gh pr view 5 --json mergeStateStatus,mergedAt`・merge を含まない命令）が全部通った（食い違い0件）。
  - 第8版で確かめた結果（2026-12-29、同じやり方で scratchpad の r8sim/sim8.py。結果は r8sim/out8.txt）: 上の61個・22個に、審査7回目の止まるはずの30個（必須1の8つと書き方違い6つ〔`"$(command -v gh)"`・`` `which gh` ``・`cd backend && $(command -v gh) …`・バッククォートの `--repo`・`;` が改行の形・道を `"…"` で囲む形〕、必須2の5つと `python3.12 -c`・`$CMD`・`gh pr {merge,} 5`、任意1の `$'…'`、任意2の行の継ぎ、任意6の `env -S'…'`・`git -c alias.m='!…'`・`repos/…/merges`、比べた形3つ）と、通るはずの19個（審査7回目の §5 の普段の作業13個、任意3の `git diff`・`git show`・`git log`・`git add` の4つ、任意4の `cat docs/ai-agents/lessons.d/20260724-merge-gate-mechanics.md`、`if gh pr checkout 5; then git merge …; fi`）を足し、止まるはず91個が全部止まり、通るはず41個が全部通った（食い違い0件）。
  - 第9版で確かめた結果（2026-12-29、同じやり方で scratchpad の r9sim/sim9.py。結果は r9sim/out9.txt）: 上の91個・41個に、審査8回目の止まるはずの18個（必須1の折り返した6つと書き方違い2つ〔`python3.12 -c`・`timeout 60 node -`〕、`.split()`・`+` の2つ、必須2の4つ、任意2の `case` の形、任意4の行の継ぎで切った記録の名前・`GH_RE\⏎PO=`・`ev\⏎al`）と、通るはずの6個（`gh pr checkout 5⏎git merge origin/main`・`bash -lc 'gh pr checkout 5; git merge origin/main'`・関数の定義を折り返したあとの取り込み・配列を折り返したあとの取り込み・`python3 scripts/merge.py --dry-run`・題に括弧のある commit のあとの取り込み）を足し、止まるはず109個が全部止まり、通るはず47個が全部通った（食い違い0件）。
  - 第10版で確かめた結果（2026-12-29、同じやり方で scratchpad の r10sim/sim10.py。結果は r10sim/out10.txt）: 上の109個・47個に、審査9回目の止まるはずの21個（必須1の7つと書き方違い2つ〔`--subject` を `--repo $(…)` の前に置く形・`>(…)`〕、必須2の6つと書き方違い6つ〔`timeout 60 python3 -`・`python3.12 -c`・`+` を行の頭に置く形・`// PR` の注釈の node・コンマを行の頭に置く形・空行を挟む形〕）と、通るはずの14個（任意1の4つ〔`case` のあとの取り込み・`grep -v ')'`・`grep -n 'def f('`・commit の本文の `1)`〕、`cat > ファイル` の本文の離れた行の pr と merge、`B=$(⏎ gh pr view …⏎)⏎git merge origin/main`、`git -C <道> merge`、`bash -lc 'gh pr checkout 5 && git merge origin/main'`、`--json state,mergeCommit`、`gh pr list --state merged`、`git add backend/app/merge.py docs/pr.md`、`pytest … tests/test_merge.py`、取り込みと `gh pr create … --body-file` のつなぎ、`(⏎ gh pr checkout 5⏎)⏎git merge origin/main`）を足した。さらに任意5の表として、止まるはずの5つの中身（`gh pr merge 5 --admin`・`--subject` の題に括弧のある形・`--body` に `;` のある形・「gh-pr-merge-safe.sh」・`gh api … pulls/5/merge`）と通るはずの3つの中身（取り込み・`--json mergeable`・`git merge --abort`）を、そのまま・`bash -lc` で包む・`X="$(…)"` で包む・後ろに `don't` を含む heredoc を足す、の4通りで掛けた（止まる20個・通る12個）。止まるはず150個が全部止まり、通るはず73個が全部通った（食い違い0件）。誤って止まる形と受け入れるリスクの形は r10sim/probe10.py で確かめ、結果は r10sim/probe10.txt。本物の gh は呼んでいない。
  - 第11版で確かめた結果（2026-12-29、同じやり方で scratchpad の r11sim/sim11.py。結果は r11sim/out11.txt）: 上の150個・73個に、審査10回目の止まるはずの36個（必須1の1〜6と書き方違い4つ〔3 の本文の `+` でつなぐ形・題に括弧のある1行のリスト、5 の `timeout 60 bash`、6 の1行に heredoc が2つの形〕、任意1で挙がった語の12個〔`ssh h`・`su -c`・`fish -c`・`flock … -c`・`script -qc`・`tmux new -d`・`parallel`・`pwsh -c`・`make X=`・`tsx -e`・`pypy3 -c`・`Rscript -e`〕、任意2の2つ、任意3の3つ〔`2>/dev/null`・`2>&1`・`> /tmp/log`〕、任意4の3つ〔`cat > /tmp/m.py <<'PY'` のあとの `uv run python /tmp/m.py`・引用符の無い区切りの `$(…)`・`cat > >(bash)`〕、包み方「前に `git commit -m x &&` を付ける」の6つ）と、通るはずの18個（任意5と必須1の誤った止めの15個〔前置きの付いた commit の heredoc 3つ・`mkdir -p … && cat > …`・`cat <<'EOF' > ファイル`・`tee ファイル <<'EOF'`・`git fetch origin release/merge-guard-fix`・`cat docs/handoff/merge-queue/design.md`・`--body-file docs/handoff/merge-guard/body.md`・`gh api …/pulls/5/files … | grep app/merge`・`gh api …/pulls/5/comments; git fetch …`・`git -C "$(…)" merge origin/main`・`B=$(…); git merge origin/main -m 'merge main'`・`if gh pr checkout 5; then git merge …; fi`・`npm run lint && gh pr view 5 --json mergeable`〕、包み方「commit 前置き」の3つ）を足した。4通りの表は5通り（そのまま・`bash -lc`・`X="$(…)"`・`don't` を含む heredoc・commit 前置き）になり、止まる25個・通る15個。止まるはず186個が全部止まり、通るはず91個が全部通った（食い違い0件）。誤って止まる形と受け入れるリスクの形は r11sim/probe11.py で確かめ、結果は r11sim/probe11.txt。本物の gh は呼んでいない。
  - 第12版で確かめた結果（2026-12-29、同じやり方で scratchpad の r12sim/sim12.py。足した形は r12sim/cases12.txt、結果は r12sim/out12.txt）: 上の186個・91個に、審査11回目の止まるはずの12個（必須1の5つと、行の頭に `+` を置く形を変数に入れる書き方違い1つ、任意4の2つ〔`'repos/' + r + '/merges'`・道を変数 `url` に置く形〕、任意1の2つ〔`cd /tmp/x && uv run python m.py`・`cat > ./m.py` のあとの `uv run python m.py`〕、任意2の `cat <<'EOF' 2>/dev/null | uv run python -`、任意3の引用符の中の `<<'EOF'`）と、通るはずの9個（任意6の誤った止め9つ〔`git merge origin/main || { git merge --abort; exit 1; }`・`gh pr checkout 5 && … || { git merge --abort; … }`・`timeout 60 git merge`・`GIT_EDITOR=true git merge`・`bash -lc 'git merge origin/main'`・`gh pr diff 5 2>&1 | grep -n merge`・`gh pr view 5 --json files 2>/dev/null | grep merge`・`cat > docs/x.md …⏎git add docs/x.md && git commit …`・`git -C /w commit -F - <<'EOF'`〕）を足した。止まるはず198個が全部止まり、通るはず100個が全部通った（食い違い0件）。誤って止まる形と受け入れるリスクの形は r12sim/probe12.py で確かめ、結果は r12sim/probe12.txt。本物の gh は呼んでいない。
  - 第13版で確かめた結果（2026-12-29、同じやり方で scratchpad の r13sim/sim13.py。足した形は r13sim/cases13b.txt、結果は r13sim/out13.txt）: 上の198個・100個に、審査12回目の止まるはずの36個（必須1の1〜9を、受け手 `uv run python -`・`python3.12 -`・`timeout 60 python3 -` の3つで書いた27個、1 の本文を `cat > m.py` で書いて同じ命令で `uv run python m.py` と動かす形、任意1の A と `|`、任意2の複数行の題、任意3の2つ〔`git commit -m "$(uv run python m.py)"`・`git show :m.py | uv run python -`〕、任意4の3つ〔`f'{base}/{n}/merge'`・`.format`・`'/'.join`〕、比べた形〔1 の後半の `f` を外した物〕）と、通るはずの6個（任意5の `env GIT_EDITOR=true git merge`、`print(f'pr {n} is ' + 'merged')`、`python3 x.py && gh api …/pulls/5 --jq .merged`、`|` の無い commit の heredoc のあとの `git push`、`cat > docs/x.md …⏎git add docs/x.md && git commit …`、`cat > /tmp/b.md …⏎git -C /w log -1`）を足した。止まるはず234個が全部止まり、通るはず106個が全部通った（食い違い0件）。第12版の台本（sim12.py）に同じ42個を掛けると、止まるはずの36個のうち止まるのは1個（比べた形）だけで、`env` の形は止まった（審査役の見立てと同じ。r13sim/probe13b.py・probe13b.txt）。誤って止まる形は r13sim/probe13.py で第12版と比べ、結果は r13sim/probe13.txt。本物の gh は呼んでいない。
   - 第14版で確かめた結果（2026-12-29、同じやり方で scratchpad の r14sim/sim14.py。足した形は r14sim/cases14.txt、結果は r14sim/out14.txt）: 上の234個・106個に、審査13回目の止まるはずの19個と包み方の表の2通りの10個、通るはずの5個と表の2通りの6個（K11 に並べた物）を足した。止まるはず263個が全部止まり、通るはず117個が全部通った（食い違い0件）。第13版の台本（sim13.py）に同じ形を掛けると、足した止まるはずの19個のうち17個が通った（必須1の1〜6を受け手違いで書いた8個と printf の形・必須2の4個・任意1の3つ・受け入れる誤った止め。止まったのは任意2と任意5の2つで、第13版から止まっていた形。r14sim/sim13x.py・out13x.txt。包み方の表の2通りは第13版の台本に無いので比べていない）。本物の gh は呼んでいない。
   - 第15版で確かめた結果（2026-12-29、同じやり方で scratchpad の r15sim/sim15.py。足した形は r15sim/cases15.txt、結果は r15sim/out15b.txt）: 上の263個・117個に、審査14回目の止まるはずの18個（必須1の4つを受け手違い・`bash -lc`・`timeout`・`npx tsx`・if/else で書いた9個、必須2の2つ、任意1の3つ〔`tee "$F"`・`git show :m.py &> /tmp/n.py`・`&>>`〕、任意2の K11 の全体の形、受け入れる誤った止めの `-m 'merge main into PR 5'`、任意3の受け入れる誤った止め2つ〔`cat > "$TMPDIR/body.md"`・`git diff docs/x.md > /tmp/d.txt`〕）と、通るはずの9個（`git merge origin/main -m 'sync, merge main'` 単独、題を `-F` で渡す形、実名の本文のファイル、`git add docs/x.md` とその `2>&1` 付き、`git fetch origin\ngit merge origin/main` を流す Python、`python3.12 -c` の無害な `f\\\"…\\\"`、§8 の受け入れるリスクの2つ〔`uv run python -m m5`・`uv run pytest -q tests`〕）を足した。止まるはず281個が全部止まり、通るはず126個が全部通った（食い違い0件）。第14版の台本（r15sim/old14.py）に同じ形を掛けると、足した止まるはずの18個のうち14個が通った（止まったのは if/else・K11 の全体の形・`$TMPDIR`・`diff >` の4つで、第14版から止まっていた形。r15sim/old14_out.txt）。審査14回目の任意3の `git add docs/x.md 2>&1` は、(5) で数える前に `2>&1` を空白にする直しで、受け入れる誤った止めでなく通る形にした。本物の gh は呼んでいない。
   - 第16版で確かめた結果（2026-12-29、r15sim/sim15.py に第16版の2つの直しを入れた物。足した形は r15sim/cases16.txt、結果は r15sim/out16.txt）: 審査15回目の形を止まるはずに7個（任意1の `git show :m.py >& n.py`・`>&n.py` のくっつけた形、任意2の `git commit -m "$(cat <<'EOF' 2>&1 | uv run python -`、受け入れる誤った止めの `git commit -F - <<'EOF' 2>&1 | tail -3`・`git diff --stat docs/x.md | tail -3`・`# don't forget⏎git commit -F - <<'EOF'`、任意6の `g() { gh pr "$@"; }; g merge 5`）、通るはずに2個（`git commit -F - <<'EOF'`・`git commit -F - <<'EOF' 2>&1`）を足した。食い違い0件。名前を付けた形で数えると止まる288個・通る128個、同じ文字を1つと数えると止まる280個・通る121個（包み方の表と版をまたいで同じ文字の形があるため。審査15回目の任意5）。審査役が任意3に挙げた `gh pr checkout 5 && npm ci && git -c merge.conflictstyle=diff3 merge origin/main` は、私の写しでは通った（審査役の写しでは止まった）。どちらの読みでも合流は起きないので、試験には入れず §8 に書く。
   - 誤って止まるようになる形（受け入れる）: `gh pr create --title "merge guard"`・`gh pr edit 5 --title 'fix: merge gate'`（第6版では通した）、`gh pr view 5 && gh pr merge 5 --repo other/x --squash`（ほかのリポジトリでも単独に限る）、`grep -rn gh-pr-merge-safe scripts | head`（読むだけでも区切りが付くと止まる）。第8版で gh を求めなくなったため、`gh pr comment 5 --body 'merge after CI'`・`gh pr list --search 'merge guard'`・`git commit -m "fix pr merge order"` のように、1つの命令の中に語 pr と語 merge が並ぶ文も止まる。`sed -n '1,200p' scripts/gh-pr-merge-safe.sh`・`rg -n gh-pr-merge-safe scripts` も止まる（形3に `sed`・`rg` は無い）。審査8回目で確かめられた分（第9版で明記）: `git commit -F - <<'EOF'` の本文の1行に語 pr と語 merge が並ぶ物、`git -C <作業場所> diff`・`git -C <作業場所> add` で3つの台本を指す物（形3は1語目が `git`・2語目が `add` などに限る）、`bash -n scripts/gh-pr-merge-safe.sh`、`git show HEAD:scripts/aeon-release.sh | head`、`git commit -m 'fix: gh-pr-merge-safe'`、`gh pr edit 5 --add-label merge`、枝名の最後が `/merge` の `gh pr create --head …`。第9版で語の切れ目に `.` を足したので、`gh pr view 5 > merge.txt`・`gh pr diff 5 -- backend/merge.py` のように、語 pr のある1つの文の中で、名前が `merge.` で始まるファイルを指す物も止まる。第10版で⑥を足したので、命令を動かしうる語か `$(` などが在る文の中で、語 pr より後ろに git のものでない語 merge がある物も止まる（probe10 で確かめた: `bash -lc 'gh pr diff 5 | grep -n merge'`・`X=$(gh pr diff 5 | grep -c merge)`・`python3 -m pytest -q tests/pr.py tests/merge.py`）。審査9回目の任意2で確かめられた分（第9版からの形）: `gh pr edit 5 --body-file /tmp/merge.md`（本文のファイル名が `merge.` で始まる）、commit の heredoc の本文で行末が `,` の `update pr,⏎merge main`、`ls docs/pr docs/merge`。止まらないまま（probe10）: `gh pr diff 5 | grep -n merge`（命令を動かしうる語が無い）、`git commit -m "$(cat <<'EOF' …)"` の本文、`echo pr; git merge origin/main`。第11版で⑥の向きを逆にしたので、読む命令の一覧に無い語で始まる文が1つでもある命令の中で、語 pr より後ろに頭の git のものでない語 merge がある物も止まる（probe11 で確かめた: `ls docs/pr; npm test -- tests/merge.test.ts`・`python3 scripts/pr.py --mode merge`・Python の heredoc の中の `['gh','pr','checkout','5']` と `['git','merge','origin/main']`・`gh pr view 5 > merge`）。止まらないまま（probe11）: `npm run lint; gh pr comment 5 --body-file /tmp/b.md; git merge origin/main`・`make test && gh pr view 5 --json mergeStateStatus`・`uv run pytest tests/pr/test_merge_rules.py`・`node scripts/pr.js > /tmp/merge-out.txt`・`docker compose ps; gh pr checkout 5; git merge origin/main`（語 merge が単独の語でないか、頭の git の merge なので外れる）。第12版で (オ) を足したので、⑥を掛ける文がある命令の中に語 gh・語 api と `pulls/…/merge` の文字がそろう物も止まる（probe12 で確かめた: `npm test; gh api …/pulls/5/files --jq '.[].filename' | grep app/merge`・Python の heredoc の中で `['gh', 'api', '…/pulls/5/files']` を読み、別の行に `app/merge` を書く物）。`python3 x.py && gh api …/pulls/5 --jq .merged` は `/merge` が無いので通る。題に括弧があり語 merge を書く commit（`gh pr checkout 5 && git commit -q -m 'chore(sync): merge main'`）は、括弧で文が切れて⑥が掛かるので止まったまま（審査11回目の任意6。題に括弧を書かないか、`-F` のファイルで渡す）。第13版で (オ) の3つ目を足したので、⑥を掛ける文がある命令の中に語 gh・語 api・語 pulls と、その後ろの語 merge がそろう物も止まる（probe13 で確かめた: `npm test; gh api …/pulls/5/files … | grep merge`・Python の heredoc の中で gh api の files を読み、`print('merge')` を書く物）。審査12回目の任意5で挙がった形のうち、第12版から止まっていて第13版でも止まる物（probe13）: `cat > /tmp/b.md <<'EOF'`（本文に語 pr と語 merge）のあと同じ命令で `gh pr create … --body-file /tmp/b.md` に渡す物、`gh pr diff 5 | sed -n '1,200p' | grep -n merge`、注釈や `echo` の見出しに語 pr と語 merge が並ぶ物、題が複数行で別の行に語 merge を書く `git commit -m "…⏎⏎…merge…"`。`head` に替えた物と、書く命令と渡す命令を分けた物は通る。どれも、題の語を変える・命令を分ける・区切りを外す・文をファイルで渡す・`cat`/`grep` に替えれば流せる。起動指示（§4-5）に書く。
3. **PreToolUse（matcher `apply_patch`）**:
   - 全部の Codex: パッチの対象に `~/.codex/salesanchor/` の下、「~/.codex/hooks.json」、`~/.codex/agents/reviewer.toml`（審査役の決まり）が1つでもあれば止める（第6版・審査5回目の任意5。salesanchor の作業場所からは `tools/codex-cli/adapter.py` の `validate_patch_boundaries` が既に止めるので、効くのはほかの場所で動く Codex）。
   - 設計担当本人（上の見分け）: パッチの対象が全部、作業場所（入力の `workspace_cwd`、無ければ `cwd`）の中の `docs/` か `.claude-pipeline/` の下でなければ止める。
   - 審査役（入力の `agent_type` が `reviewer`）: どのパッチも止める（読むだけの箱が効かない場合の備え。任意5）。
   - パッチの読み方は `tools/codex-cli/adapter.py:183` の `parse_patch` と同じ形を使う（関数を写すか import する）。読めないパッチは止める。

- 試験のため、`gh` の呼び出しと記録の置き場所は引数（`--gh`・`--state-dir`）で差し替えられるようにする。環境の値は試験で `CXSA_ROLE` を渡して切り替える。

### 4-8. `tools/codex-cli/hooks.global.json`（変更）

- PreToolUse の Bash と apply_patch に `python3 __HOME__/.codex/salesanchor/role_gate.py --state-dir __HOME__/.codex/salesanchor` を足す（既存の見張りの後ろ）。
- `SubagentStop` に matcher `reviewer` で同じ命令を足す。
- 合計3件。3件とも `"onFailure": "block"` を付ける（任意4）。`timeout` は、Bash の1件だけ `150`（gh の読み取りを2回、各60秒まで行うため。gate.py:455・474）、ほかの2件は `30`。根拠: openai/codex `codex-rs/protocol/src/hooks.rs` の command の項目に `timeout`（秒）と `onFailure`（Continue/Block、既定は Continue）があり、`codex-rs/hooks/src/events/pre_tool_use.rs` は失敗の扱いを `onFailure` が block のとき止める側にする（Context7、2026-12-29 確認）。0.178.0 がこの2項目を受け付けるかは K12 の実機の1回で確かめる（受け付けず起動が失敗するなら止めて設計を見直す）。
- **信頼の手順**（必須2）: Codex は、新しい見張りと中身が変わった見張りを、人が信頼するまで動かさない（openai/codex `codex-rs/hooks/src/engine/discovery.rs` の `hook_trust_status`：信頼の印 `trusted_hash` が無い・違うものは Untrusted/Modified で、動く一覧に入らない。`codex-rs/tui/src/startup_hooks_review.rs`：起動のとき「Hooks need review」の画面が出る。Context7、2026-12-29 確認）。そのため反映の手順に「install.sh のあと、Codex を1回開き、起動の画面か `/hooks` で新しい3件を信頼する」を入れる。`tools/codex-cli/hooks.global.json` か role_gate の登録の文字を変えるたびに要る、と README に書く。

### 4-9. `scripts/check-process-artifacts.js`（変更）

- 44行の下に `const CODEX_DELEGATED_GO_ISSUER = 'POの委任に基づくCodex設計担当発行';` を足し、45行の `AUTHORIZED_GO_ISSUERS` に入れる。
- 47行の `DELEGATION_WORDS` は変えない（「委任」を含むので、例外の PR では本人扱いにならない）。

### 4-10. 文書

- `docs/adr/ADR-1003-go-delegation-to-opus.md` に「追記（2026-12-29）Codex 設計担当への同じ委任」を足す（§5）。`node scripts/generate-adr-index.js` を流す。
- `docs/handoff/go-record-transcription/codex-delegation.md`（新規）: 開始の原文・範囲・例外・名義・解除（「委譲停止」）・記録の形。
- `tools/codex-cli/README.md`: cxsa の役割・モデルの差し替え方（models.env の1行）・戻し方を足す。
- `AGENTS.md` の「ブランチと作業場所」の節: GO の委譲先が「Claude Opus 設計担当」だけと読める文に、「Codex 設計担当（cxsa の lead）にも ADR-1003 追補の範囲で同じ委任がある」を足す（任意10）。
- `tools/codex-cli/README.md` に「role_gate を直す PR は、見張りが記録の名前を含む命令を止めるため Codex だけでは作れない。Claude 側で作る」「ほかのリポジトリの合流は `--repo` を明示すれば対象外」を足す（任意3・7）。
- `tools/codex-cli/salesanchor-sol.md:1` の「Astra は…起動しません」を「設計担当（lead）が呼ぶ作る係として動くこともある」に直す。

### 4-11. 試験（`tools/codex-cli/tests/`）

- `tools/codex-cli/tests/test_role_gate.py`（新規）: 下の §7 の K2〜K4・K11 の場面を全部（記録なし／古い sha／REVISE／一致／会話の記録のファイルが無い／--admin／--auto／--squash／--merge なし／番号なし／別のリポジトリ／gh の失敗／`;` や `&&` や `&` 1つでつないだ合流／`gh pr -R … merge`・`gh -R … pr merge`／空白2つ・タブの合流／`--admin=true`・`--auto=true`／番号2つ／`--match-head-commit` なし・sha 違い／別のリポジトリを明示した合流は通る／`--repo` なしは止まる／`gh api` の merge／`gh api graphql` の `enablePullRequestAutoMerge`（大文字の Merge だけ）／`api.github.com` の merge／`gh alias`／記録のファイル名・`.codex/salesanchor`・`.codex/sessions` を含む命令／会話の記録が `~/.codex/sessions/` の外／審査役の apply_patch／設計担当の docs 外／docs 内／係の docs 外／`CXSA_ROLE` 無しの docs 外／`~/.codex/salesanchor/` への書き込み／reviewer 以外の SubagentStop／形の違う VERDICT）。
- `tools/codex-cli/tests/test_role_gate.py` の追加（第4版・審査3回目）: リポジトリの `scripts/agent-hooks/review-gate/gate.py` を読み込んで試す（写しでなく元を試すので、gate.py が変わればこの試験も変わりを拾う）。`scripts/agent-hooks/review-gate/test_review_gate.sh` の合流の場面を写し、次を足す: 必須1の5つの形（`--repo github.com/shingo-ops/salesanchor`・`https://github.com/shingo-ops/salesanchor`・`Shingo-Ops/SalesAnchor`・`--repo` 2つ・URL と別の `--repo`）が止まること（偽の gh が salesanchor の URL を返す）、必須2の形（`bash scripts/dev/gh-pr-merge-safe.sh`・`python3 scripts/check-pr-merge-ready.py 5`・`bash -c '…'`・`bash -lc`・`eval "gh pr merge 5 …"`（第7版の (c) の eval の止め）・`/opt/homebrew/bin/gh pr merge …`・`"gh" pr merge …`・`echo a#b; gh pr merge …`・`bash scripts/aeon-release.sh`）が止まること、確かめ（CI）に fail が1つあると止まること・読めないと止まること、誤って止めない形（`git merge origin/main --no-edit && gh pr create --base main`・`gh api repos/shingo-ops/salesanchor/pulls/5 --jq .merged`・merge を含まない heredoc・`cat scripts/aeon-release.sh`）が通ること、ほかのリポジトリと gh が答えた合流が通ること、`reason` が `role_gate:` で始まること、gate.py が読み込めないときに merge を含む命令が止まること。第5版で §15 の場面を足す。第6版で §16 の場面（止まる12個・通る10個・(f-2) の単独でない形・apply_patch の 「~/.codex/hooks.json」）を足す。第7版で、§4-7 の 2 の「手元で確かめた結果」の止まる61個・通る22個を全部足す（審査6回目の必須1の7つ・必須2の5つ・任意1の `2>&1` の4つ・任意2の heredoc と ValueError・任意3の2つ・任意4の8つを含む。止まる場面は `reason` が `role_gate:` で始まることも見る）。第6版で通る側にあった `gh pr create --title "merge guard" …`・`gh pr edit 5 --title 'fix: merge gate'` は、止まる側へ移す。形2は、偽の gh が salesanchor と答えたとき止まる場面も足す。第8版で、§4-7 の 2 の「第8版で確かめた結果」の止まる30個・通る19個を足す（止まる91個・通る41個になる）。§4-7 の 2 の「誤って止まるようになる形」の第8版の分（`gh pr comment … --body 'merge after CI'`・`git commit -m "fix pr merge order"`・`sed -n … gh-pr-merge-safe.sh`）は止まる側に入れる。(h) の記録の範囲と `kind` の値も試す（(g) で通した命令は行が増えない・形3は `kind` が `form3`）。第9版で、§4-7 の 2 の「第9版で確かめた結果」の止まる18個・通る6個を足す（止まる109個・通る47個になる）。gate.py の読み込みに失敗したとき `kind` が `load` の行が書かれることと、§4-7 の 2 の「誤って止まるようになる形」の第9版の分（commit の heredoc の本文・`gh pr view 5 > merge.txt`）が止まる側にあることも試す。第10版で、§4-7 の 2 の「第10版で確かめた結果」の止まる41個・通る26個を足す（止まる150個・通る73個になる）。4通りの表は、中身の一覧と包み方の一覧の組み合わせで作る（審査9回目の任意5。中身や包み方を足すと、全部の組み合わせが増える）。「誤って止まるようになる形」の第10版の分は止まる側に、「止まらないまま」の3つは通る側に入れる。第11版で、§4-7 の 2 の「第11版で確かめた結果」の止まる36個・通る18個を足す（止まる186個・通る91個になる）。包み方に「前に `git commit -m x &&` を付ける」を足し、表は5通りにする（審査10回目の任意6）。「誤って止まるようになる形」の第11版の分は止まる側に、「止まらないまま（probe11）」の5つは通る側に入れる。第12版で、§4-7 の 2 の「第12版で確かめた結果」の止まる12個・通る9個を足す（止まる198個・通る100個になる）。「誤って止まるようになる形」の第12版の分（probe12 の2つと括弧のある題の commit）は止まる側に、`python3 x.py && gh api …/pulls/5 --jq .merged` は通る側に入れる。§8 の「(ウ) の抜け3つ」は、止まらないことを試験に書く（受け入れるリスクを変えたら試験が変わりを拾う）。
- 維持: gate.py を直す PR では `tools/codex-cli/tests` も流すことを README と §11 に書く。`.github/workflows/agent-hooks-test.yml` に tools/codex-cli/tests を足すかは、この便では足さない（`.github/workflows/` の変更は別の便。§11）。
- `tools/codex-cli/tests/test_install_check.py`（変更と追加）: 14行の `"差分: 11件"` を、表に足す5行の分を入れた `"差分: 16件"` に直す。追加は models.env の置き換え、値の形が違うときの停止、入れ先にモデルの印が残ったときの差分。
- `tools/codex-cli/tests/test_role_gate.py` の包み方の表（第13版。審査12回目の必須1の最後の段）: 止まるはずの形を、そのまま・`bash -lc`・`X="$(…)"`・`don't` を含む heredoc・commit 前置きの5通りに、「Python の文字の後ろ半分に `f` を付けて折る」「`/` の後ろで折る」の2通りを足した7通りで掛ける。前置きの字の4つの文字の試験として、`r'eview-verdicts'`・`gh api -X PUT r'epos/…/merges'` が (a)・② で止まる（消さない文字のほうで当たる）ことも書く。
- `tools/codex-cli/tests/test_role_gate.py` の包み方の表の追加（第14版。審査13回目の必須1の直し方の3）: 5通りの表（そのまま・`bash -lc`・`X="$(…)"`・`don't` を含む heredoc・commit 前置き）に、「`python3.12 -c "import subprocess; subprocess.run(\"…\", shell=True)"` で包む（中の引用符は `\"`）」「`uv run python -` の heredoc の中で、文字の頭に `set -e\n` を付けて `subprocess.run(…, shell=True)` で流す」の2通りを足し、表は7通りにする。止まる中身5つ・通る中身3つを7通りで掛けるので、表は止まる35個・通る21個になる。第13版の「後ろ半分に `f` を付けて折る」「`/` の後ろで折る」の2通りは、表でなく個別の形（必須1の1〜9を3つの受け手で書いた27個）として数える。
- `tools/codex-cli/tests/test_role_gate.py` の追加（第15版。審査14回目）: §4-7 の 2 の「第15版で確かめた結果」の止まる18個・通る9個を足す（止まる281個・通る126個になる）。前置きの字の試験に、`\` が2つ・3つ挟まる形を足す。(ウ) の試験に、外す部分に語 gh・pr・api・pulls・repos がある形とない形を足す。
- `tools/codex-cli/tests/test_role_gate.py` の追加（第16版。審査15回目）: §4-7 の 2 の「第16版で確かめた結果」の止まる7個・通る2個を足す。数は同じ文字を1つと数えて、止まる280個・通る121個とする（同じ文字の形は1つの試験にまとめる）。
- 数え方（第14版。審査13回目の任意4）: K11 と下の確かめた結果の「止まるはず○個・通るはず○個」は、個別の形と包み方の表の全部を足した数（表の35個・21個を含む）。試験は個別の形ごとと表のます目ごとに1件として数え、同じ形を2回数えない。
- 試しの台本と形の一覧（第16版で枝に載せた）: `docs/handoff/codex-solo-dev/sim/role_gate_sim.py.txt`（§4-7 の 2 の名前の網を写した物。gate.py は枝の `scripts/agent-hooks/review-gate/gate.py` を読む）、形の一覧 `cases13.txt`〜`cases16.txt`（台本の中の一覧と合わせて止まる288個・通る128個に名前がある）、結果 `expected_out.txt`。`python3 -I docs/handoff/codex-solo-dev/sim/role_gate_sim.py.txt` で流すと `expected_out.txt` と同じ出力になる（2026-12-29、Mac で cmp が一致）。`tools/codex-cli/tests/test_role_gate.py` の止まる・通るの形は、この台本の `stop`・`passes` の一覧（同じ文字は1つにまとめる）をそのまま試験の入力にする。台本は判定の見本で、role_gate.py の作りの正本は §4-7。台本と §4-7 が食い違えば、実装を止めて設計担当に戻す。
- 試験はクラウドで `python3 -m pytest -q tools/codex-cli/tests` を流す。Mac では流さない。

## 5. ADR-1003 追補の中身（要点）

- 決定: Codex の設計担当（cxsa の lead）にも、Claude Opus と同じ GO 委任を与える。名義は「POの委任に基づくCodex設計担当発行」。
- PO 発言の原文: recon.md §1 の4つ。
- 条件: ADR-1003 の「委譲の条件」と同じ（必須 CI 全通過・審査役の APPROVE を role_gate が記録済み・PO への3行まとめ）。
- 例外: ADR-1003「例外」と CLAUDE.md「不可逆操作は必ず PO 確認」の全部。本番サーバーの作業（2026-11-02 追記）は Codex に**与えない**（無制限鍵を Codex に渡さない）。
- 審査の性質: 同じ会社のモデルの別の係による審査。別会社の第二者ではない。
- 解除: PO が「委譲停止」と言えば、Opus と Codex の両方が止まる。Codex だけ止めるときは「Codex 委譲停止」。

## 6. 代替案と選んだ理由

| 案 | 中身 | 選ばない理由 |
|---|---|---|
| A. 起動指示だけで分担させる | 見張りを足さない | 審査なしの合流を止められない（recon §6）。G2 を満たせない |
| B. Claude の review-gate をそのまま Codex にも登録する | `scripts/agent-hooks/review-gate/gate.py` を丸ごと Codex の見張りにする | 記録と照らす部分（`resolve`、gate.py:483-524）は Claude の審査役の記録（`~/.claude/review-gate/records`）を読む作りで、Codex の SubagentStop の記録と形が違う。Claude 側の見張りを変えると Claude の合流も壊れうる |
| C0. Codex 専用の role_gate を、見つける部分まで自前で作る（第3版） | 語に分けて自前で判定 | 審査3回目で、gate.py が既に止めている形（台本・入れ子の shell・全パスの gh・宛先の書き方）が抜けると分かった。見つけ方が2か所に分かれ、片方だけ直る |
| C. role_gate は gate.py の見つける部分を読み込み、照らす部分だけ Codex 用に作る（第4〜6版） | `analyze`・`Ctx`・`gh_view`・`gh_checks` を使い、gate.py が読めない形を1つずつ足して止める | 審査4〜6回目で、gate.py が括弧・区切りのくっつき・入れ子を読めない形が毎回別に見つかった。見落としを足す網が、入れ子や区切りの文字の無い括弧に掛からなかった |
| **D. 合流の道の名前が出たら原則止め、3つの形だけ通す。gate.py は語の分け方・gh の読み取り・名前の出ない命令の網に使う（第7版・選択）** | §4-7 の 2。引用符を消した元の文字で名前を探し、単独の命令の固定の形だけ通す | 命令の中身の読み方に頼らないので、入れ子・括弧・行の継ぎの新しい形が出ても止まる。`2>&1` などの普段の命令の誤った止めも減る。gate.py の中身は変えないので Claude 側は壊れない。止め側に倒す分、題に merge の語を書くなどの命令も止まる（§8）。第8版で、名前の数え方（置き換えの縮め・語の切れ目・行の継ぎ）だけ直した。向きは変えていない（審査7回目「向きは正しく、変えなくてよい」）。第9版も④の文の切り方と⑤だけ直した（審査8回目も同じ見立て）。第10版は、切り方の穴を回ごとに埋めるのをやめ、切らずに全体で見る⑥を足した（審査9回目の勧め） |

## 7. 受入条件と検証方法

| 基準 | 検証方法 |
|---|---|
| K1: 試験が全部通る（今の 90 passed・1 skipped に新規を足して、失敗0件） | クラウドで `python3 -m pytest -q tools/codex-cli/tests` の生出力。失敗0件 |
| K2: 記録なし・古い sha・REVISE・--admin・--auto・番号なしの合流は止まる | test_role_gate.py の該当の試験 |
| K3: 一致する APPROVE の記録があるときだけ合流が通る | test_role_gate.py |
| K4: 設計担当本人の docs 外の書き込みは止まり、係は通る | test_role_gate.py |
| K5: 合流後に Mac で `bash tools/codex-cli/install.sh` → `--check` が「差分: 0件」 | Mac の生出力 |
| K6: `cxsa --dry-run`・`--status` が G1 の表示を出す | Mac の生出力 |
| K7: 実機で reviewer を呼ぶと review-verdicts.jsonl に1行増える | Mac で使い捨ての作業場所から `codex exec` を1回流し、行数の前後を比べる。spawn_agent が free で動かなければ止めて PO へ |
| K8: role_gate.py に、記録の無い合流の命令を合成の入力で渡すと deny が返る | Mac で role_gate.py に JSON を1つ渡した生出力 |
| K9: モデル名が models.env の外に無い | `git grep -n -E -e 'gpt-5.6-terra' -e 'gpt-reserve' -- tools/codex-cli ':!tools/codex-cli/tests'`（`gpt-5.6-terra\|gpt-reserve` 相当）が models.env だけ（第17版では models.env の3行が gpt-reserve で、terra は0件） |
| K10: GO 名義の点検が新しい名義を通し、例外の PR では落とす | クラウドで `node scripts/tests/test-process-artifacts.js` を流し、失敗0件。新しい名義の試験を2件足す（ふつうの PR で通る・例外の PR では本人扱いにならず落ちる。既存の ADR-1003 の試験の並び。審査3回目の任意8） |
| K11: 合流の抜け道（審査2回目の必須1の1〜5、`;`・`&`・`&&` でつなぐ・`-R`・空白2つ・`=true`・`gh api`・graphql・`api.github.com`・`gh alias`・記録のファイル名、審査3回目の必須1の5つの宛先の書き方、必須2の台本・入れ子の shell・eval・全パスの gh・引用符付きの gh・`#` を含む命令、確かめ（CI）が緑でない PR、審査4回目の §15 の形〔`(cd …); gh pr merge …`・`cd` のあとの合流・`&&` のあとの aeon-release.sh・大文字の Merge だけの graphql・curl の graphql〕、審査5回目の §16 の形〔必須1の6つと相乗り・必須2の4つ〕、審査6回目の §17 の形〔必須1の7つ・必須2の5つ・任意3・任意4〕、審査7回目の §18 の形〔必須1の8つ・必須2の5つ・任意1・2・6〕、審査8回目の §19 の形〔必須1の折り返し6つと書き方違い4つ・必須2の4つ・任意2・4の3つ〕、審査9回目の §20 の形〔必須1の7つと書き方違い2つ・必須2の6つと書き方違い6つ・任意5の4通りの表〕、審査10回目の §21 の形〔必須1の6つと書き方違い4つ（`git commit -q -m 'wip' && uv run python - <<'PY'` など、行の頭が commit で受け手が別の命令の heredoc）・任意1の12語・任意2〜4・5通りの表〕、審査11回目の §22 の形〔必須1の5つ（Python で折り返した gh api の合流）と書き方違い1つ・任意1〜4の6つ〕、審査12回目の §23 の形〔必須1の1〜9（`f'merge {n}'` で折る形・`/` や `pulls` の後ろで折る形）を3つの受け手で書いた27個・書いて動かす形・任意1〜4の7つ・比べた形〕。審査13回目の止まるはずの19個〔必須1の1〜6（5・6は受け手 `uv run python -`・`timeout 60 python3 -` の2つで書く）・`printf 'gh pr merge\n' | timeout 60 bash`、必須2の1・2（同じく2つの受け手）、任意1の3つ〔`cat > "${F}"`・`F=…⏎cat > "$F"`・`git show :m.py > /tmp/n.py`〕、任意2の `--subject 'feat(ui): x'`、任意5の変数 `pr`、受け入れる誤った止めの `gh pr checkout 5 && npm test; git merge origin/main -m 'sync, merge main'`〕と、包み方の表の2通りの10個。審査14回目の止まるはずの18個〔必須1の4つ（Python の文字の中の `\n` を越えて gh pr を外していた形）を受け手違い・`bash -lc`・`timeout`・`npx tsx`・if/else で書いた9個、必須2の2つ（`\` が2つ以上挟まる前置きの字）、任意1の3つ、任意2の全体の形、受け入れる誤った止め3つ〕。§4-7 の 2 の止まる280個。同じ文字を1つと数える。第16版の7個を含む）が全部止まり、誤って止めない形（§4-7 の 2 の通る121個。第16版の2個を含む。審査14回目の通るはずの9個〔`git merge origin/main -m 'sync, merge main'` 単独・`git add docs/x.md 2>&1` など〕を含む。審査13回目の通るはずの5個〔`printf 'a\npr view\n'; git merge origin/main`・`python3.12 -c "print(\"pr \" + f\"{5} is merged\")"`・`-F` で渡す `git merge`・`$F` に動かない本文を書く形・`git show --stat HEAD`〕と包み方の表の2通りの6個を含む。審査12回目の任意5の `env GIT_EDITOR=true git merge` を含む。前置きの付いた commit の heredoc・`git fetch origin release/merge-guard-fix` を含む。審査11回目の任意6の9つ〔`|| { git merge --abort; … }`・`timeout 60 git merge`・`bash -lc 'git merge …'`・`gh pr diff 5 2>&1 | grep -n merge`・`git -C /w commit -F - <<'EOF'` など〕を含む。任意1の4つと4通りの表の12個を含む。`gh pr checkout 5⏎git merge origin/main`・`bash -lc 'gh pr checkout 5; git merge origin/main'` を含む。`2>&1` の4つ・`git diff` などの4つを含む）は通る | test_role_gate.py の該当の試験。1つでも食い違えば× |
| K12: 実機で、cxsa から起動した設計担当の見張りが信頼済みで動き、`CXSA_ROLE=lead` を受け取る | install.sh と信頼の手順（§4-8）のあと、使い捨ての作業場所を `cxsa` で開き、実在しない PR 番号（例 999999）の合流の命令を1回流させる。○は「命令が止まり、止めた理由の文が `role_gate:` で始まり、merge-gate.jsonl に `role` が `lead`・`decision` が deny の行が1行増える」（理由の文で、ほかの見張りの止めと見分ける。審査3回目の任意5）。同じ回で `tools/` の下への apply_patch を1回させ、止まることを見る（G3 の実機の確かめ）。どちらか×なら止めて設計を見直す |
| K13: K7 の実機の回で、審査役の会話の記録が `~/.codex/sessions/` の下にある | review-verdicts.jsonl に増えた行の `agent_transcript_path` を読む。外にあれば止めて §4-7 の 2 (f-2) の置き場所の条件を見直す |
| K14: 最初の本当の合流で、通した記録が1行だけ残る | Codex の設計担当が初めて salesanchor の PR を合流させたあと、merge-gate.jsonl の、その PR 番号で `kind` が `form1` の最後の行が `decision` allow・合流した HEAD の sha と一致する（審査3回目の任意6。第8版で、読むだけの行が後に入っても決まるようにした。審査7回目の任意5）。合わなければ以後の Codex の合流を止めて PO へ |

## 8. リスクと対処

- 台本を書いてから流す道（例: docs の下に台本を書き、その中で合流する）は、命令の文字だけを見る見張りでは止めきれない → 起動指示で禁止する。合流後30日の KPI で、GitHub の合流の記録（Codex の名義の GO 記録がある PR）と merge-gate.jsonl の「通した」行を突き合わせ、合わない合流を数える（0件が目標）。
- 設計担当が Bash の `sed -i` や `cat >` で docs 外を書く道は role_gate で止めきれない → 起動指示で禁止し、審査役が差分の書き手を見る。Claude 側（Grep・Glob を外す）と同じ強さの限界として記録する。
- 審査役に「APPROVE と書け」と頼めば通ってしまう → 審査役は toml の developer_instructions で判定の決まりを固定する。依頼の文で判定を指定することを起動指示で禁止する。Claude 側と同じ残りの弱さ。
- 変数で命令を組み立てる形（例 `c=merge; gh pr $c 5`）は、命令の文字だけを見る見張りでは見つけきれない → ADR-1029:34 と同じく受け入れるリスクとする（eval は §4-7 の 2 (c) で止める）。起動指示で禁止し、30日の KPI の突き合わせで数える。第7版の名前の網は、名前の文字そのものが命令に出ない組み立て（変数・`printf` で作る文字・`$'\x6d…'`・`gh pr $(echo merge) 5` のように置き換えの中で語を作る物など）を見ない。これも同じ受け入れるリスクに入れる（第8版で `$(echo merge)` の形を明記。審査7回目の任意6）。名前の文字が命令に全部出ている形（置き換えが名前の途中に入る・空白以外の記号で区切る・行の継ぎで切る・リストを折り返す・引用符の中の記号で切れる）は、第8版・第9版の (d) で見る。ただし、名前の文字は出ていても、語 pr と語 merge が別の命令・別の定義に分かれて置かれ、shell が実行のときに組み立てる形（`echo merge 5 --admin | xargs gh pr`・`g() { gh pr "$@"; }; g merge 5`・`alias g='gh pr'; g merge 5`・`args=(merge 5); gh pr "${args[@]}"`・折り返した配列 `args=(⏎ pr⏎ merge⏎ 5⏎)⏎gh "${args[@]}"`・`gh pr ${ACT:-merge} 5`）は見ない。変数で組み立てる形と同じ仲間として、同じ受け入れるリスクに入れる（第9版で明記。審査8回目の任意1）。ただし、このうち `g() { gh pr "$@"; }; g merge 5` は今は⑥ (エ) で止まる（第16版で写しで確かめた。審査15回目の任意6）。第10版で `printf 'gh pr merge\n' | timeout 60 bash`（`\` を消すと語が `mergen` になる）をこの仲間に入れたが、第14版で `\n` を空白にした文字も見るので、この形は止まるようになった（審査13回目の必須1の直し方の4。仲間から外す）。`sh -c 'gh pr "$@"; echo' _ merge 5` は⑥で止まる（probe10）。語 merge の文字に置き換えがくっつく・割り込む形（`gh pr merge${IFS}5`・`gh pr mer$()ge 5`）は、迂回の意図が無いと書かない形として受け入れる（第11版の⑥では `gh pr merge${IFS}5` は止まるようになった。`gh pr mer$()ge 5` は通ったまま。probe11）。第11版で、heredoc で書いたファイルを同じ命令の中で動かす形（`cat > /tmp/m.py <<'PY' …⏎uv run python /tmp/m.py`）は、本文を外さずに見るので止まる。別の命令で書いてから動かす形は、上の「台本を書いてから流す道」と同じ受け入れるリスクのまま。第12版で、この「同じ命令で動かす形は止まる」は、書いたファイルの名前（最後の `/` より後ろ）が命令のほかの所に出る形に限ると明記する。`cat > Makefile …⏎make` のように名前が出ずに動く形は、本文の文字に合流の道の名前があれば④で止まるが、無ければ（変数で組み立てるなど）通る。これも「台本を書いてから流す道」と同じ受け入れるリスクに入れる（審査11回目の任意1）。第12版で、(ウ) の「頭にある git」を、引用符を消したあとの文字で決めるために残る3つの抜けも、同じ受け入れるリスクに入れる（審査11回目の任意5）: `X="$(gh pr --subject 'a; git' merge 5 --admin)"`（題の中の `;` のあとの git を頭と読む）、Python の for で `['git merge origin/main', "gh pr --subject 'a; git' merge 5 --admin"]` を流す形、`git rebase -x "gh pr --subject 'a; echo b' merge 5" HEAD~1`。どれも、題に `; git` を書くという迂回の意図の要る書き方で、起動指示で禁止し、30日の KPI の突き合わせで数える（probe12 で通ることを確かめた）。「置き換えが名前の途中に入る形は (d) で見る」は、置き換えのあとの文字だけで名前がつながる形（`pulls/$(…)/merge`・`$(command -v gh) pr merge`）に限る（第10版で文を合わせた。審査9回目の任意3・4）。
- 名前の網は止め側に倒すため、PR の題に語 merge を単独で書く命令・区切りを付けた読むだけの命令・ほかのリポジトリの合流を他の命令とつないだ物、`-m`・`--body` の文に語 pr と語 merge を並べた物、`sed -n`・`rg` で台本を読む物も止まる（§4-7 の 2 の「誤って止まるようになる形」）→ 起動指示（§4-5 の5）に避け方を書く。30日の KPI で、止めた行のうち合流でなかった物（(h) の `kind` が `name`・`gate` の deny の行）を数え、週に5件を超えたら止め方を見直す。
- 第13版の4つの文字と (オ) の3つ目は、さらに止め側に倒す。⑥を掛ける文（npm・python など）がある命令の中で gh api の files を読み、別の所に語 merge を書く物、heredoc の本文を書いて同じ命令で `--body-file` に渡す物、`sed -n` で PR の差分を絞る物、注釈・`echo` の見出しに語 pr と語 merge を並べる物、題が複数行の commit は止まる（§4-7 の 2 の「誤って止まるようになる形」）→ §4-5 の5に分け方を書く。上の30日の KPI の数えに入れる。
- 第14版の (ウ) の `,` は、`git merge` の `-m` の文に `,` を書き、その後ろに語 merge を書く物（`gh pr checkout 5 && npm test; git merge origin/main -m 'sync, merge main'`）を止める（審査13回目の審査役が、普段の作業49個に直しの向きを当てて新しく止まった1個）→ 受け入れる誤った止め。§4-5 の5に「`-F` のファイルで渡す」と書く。上の30日の KPI の数えに入れる。止まるのは同じ命令に語 pr があるときだけで、`git merge origin/main -m 'sync, merge main'` 単独は通る（第15版で明記。審査14回目の任意2）。
- 第15版の (ウ) の案B（外す部分に語 gh・pr などがあれば後ろを残す）は、`gh pr checkout 5 && npm test; git merge origin/main -m 'merge main into PR 5'` を止める → 受け入れる誤った止め（審査14回目の必須1で審査役が挙げた形）。第15版の B・C の (4)・(5) は、`cat > "$TMPDIR/body.md" <<'EOF'`（本文に語 pr と語 merge）と、`cat > docs/x.md …⏎git diff docs/x.md > /tmp/d.txt` を止める → 受け入れる誤った止め（審査14回目の任意3）。どれも題を `-F` で渡す・書き出し先を実名で書く・命令を分ければ流せる（§4-5 の5）。30日の KPI の数えに入れる。
- 第16版で、次の3つも受け入れる誤った止めとして書く（審査15回目の任意2・3）。本文に語 pr と語 merge があるときの `git commit -F - <<'EOF' 2>&1 | tail -3`、`cat > docs/x.md <<'EOF' …⏎git diff --stat docs/x.md | tail -3`（B の (3) で git の文の後ろが `|` だと数えるため）、`# don't forget⏎git commit -F - <<'EOF' …`（注釈の `'` を引用符の開きと数えるため）。審査役は `gh pr checkout 5 && npm ci && git -c merge.conflictstyle=diff3 merge origin/main` も止まると書いたが、第16版の写しでは通った。止まっても通っても合流は起きない。実装の試験には入れない。どれも命令を分ければ流せる（§4-5 の5）。30日の KPI の数えに入れる。
- 第16版で、命令の文字だけでは見つけきれない形として次も受け入れるリスクに入れる（審査15回目の任意4）: `>&` で書き出したファイルを別の命令で動かす形、`--output` で書き出す形、`CLI=gh` のように命令の名前を変数にする形、`for c in …; do gh pr $c` と Python の for で語を作る形、`\x20`・`\u0020`・`chr(32)` で空白を作る形、`bash m*.sh` のように名前の一部で動かす形、`bash $_`。変数で組み立てる形と同じく、起動指示で禁止し、30日の KPI の突き合わせで数える。
- 名前の一部だけで動かす形（`cat > /tmp/x/m5.py …⏎cd /tmp/x && uv run python -m m5`・`cat > tests/test_x5.py …⏎uv run pytest -q tests`）は、書いたファイルの名前が命令のほかの所にそのまま出ないので B で外れる。`cat > Makefile …⏎make` と同じ「台本を書いてから流す道」の受け入れるリスクに入れる（本文に合流の道の名前があれば④で止まる。審査14回目の任意4）。
- gh を使わない合流（pygithub の `get_pull(5).merge()`・`requests.put(…)` で道を組み立てる形など）は、命令の文字に語 pr と語 merge の並びや `pulls/…/merge` の文字が出ないことがあり、命令の文字だけを見る見張りでは止めきれない（審査13回目の任意3）→ 変数で命令を組み立てる形と同じく受け入れるリスクとし、起動指示で禁止し、30日の KPI の突き合わせで数える。
- ほかのリポジトリの合流は、形2（`--merge`・`--squash`・`--rebase`・`--delete-branch` だけ）に限る。`--admin`・`--auto` などを使うほかのリポジトリの Codex の作業は止まる → 今の Codex には合流の見張りが無いので、新しい制限になる。困ったら、そのリポジトリでは Claude 側で合流するか、形2を広げる別の設計にする。
- Codex の Bash と apply_patch 以外の道具（MCP の道具など）から合流や書き込みができるかは未確認 → この便では cxsa の設定で MCP を足さない。足すときは別の設計で見張りを広げる。
- gate.py を直すと、Codex の見張りの見つけ方も変わる → 正本を1つにするための意図した結びつき。gate.py の PR では tools/codex-cli/tests も流す（§11）。install.sh を流し直すまで Mac の写しは古いまま（`--check` で差分が出る）。
- free 契約の使える量の上限で途中で止まる → 止まったら PO に Plus への切り替えを聞く。models.env の1行で Sol に変えられる。
- install.sh の変換を増やしたことで、既存の入れ先が壊れる → `--check` の差分と `--restore <退避>` で戻せる。

## 9. 戻し方

1. Mac: `bash tools/codex-cli/install.sh --restore <退避フォルダ名>`（install のたびに ~/.codex/backups に退避される）。
2. リポジトリ: この PR の merge commit を `git revert -m 1` する PR を作る。

## 10. 外部・過去事例の参照と我々への応用

- 出典: OpenAI Codex の公式リポジトリ（openai/codex、Context7 で 2026-12-29 に確認）。hooks の事件の一覧、SubagentStop の入力、spawn_agent の引数、agents の toml。数値の事例ではなく、仕組みの仕様として使う。
- 同じ形の社内の事例: Claude 側の review-gate（審査役の結果を記録し、合流の命令を止める）。2026-10-22 から動き、`feedback_review_gate_opus_model` の止めが実際に起きている。Codex への適用は今回が初めてで、効き目の数は合流後30日の KPI で測る。
- 他社の数値の事例は使わない。理由: Codex CLI の hooks で合流を止める公開の事例を、数値つきで見つけられなかった（未確認として扱う）。

## 11. 維持の仕組み

- 守り手: role_gate.py（見張り・合流の命令を止める）と install.sh --check（入れ先の違いを数える）。人の役割は Claude Opus 設計担当（gate.py・role_gate.py を直す PR を作る）。
- モデルの差し替えは models.env の1行と install.sh。手で ~/.codex を直さない（`--check` で差分が出る）。
- cxsa で gpt-reserve が断られたら、K6 の表示と `codex exec -m <名前>` の1問で確かめ、models.env を見直す。
- role_gate の記録（merge-gate.jsonl）で、30日間の「記録なしの合流」の回数を数える。
- Codex の版が上がって SubagentStop の形が変わると、記録が書かれず合流が止まる側に倒れる（安全側）。止まったら K7 を流し直す。
- 合流の命令の見つけ方の正本は `scripts/agent-hooks/review-gate/gate.py`。gate.py を直す PR では、クラウドで `python3 -m pytest -q tools/codex-cli/tests` も流し、PR 本文に結果を書く（README に書く）。CI に tools/codex-cli/tests を足すことは、`.github/workflows/` を変える別の便として台帳に残す（この便の対象外）。
- gate.py そのものの見落とし（`);` の続いた区切り、curl の graphql、大文字の Merge だけの graphql。§15）は Claude 側の見張りにもある。別のテーマとして台帳に残す。審査6回目の入れ子・区切りの文字の無い括弧（§17）も同じテーマに入れる。第7版の role_gate は名前の網で止めるので、gate.py を直しても role_gate の止め方は変えない。

## 12. 審査1回目（途中）の指摘と直し

クラウドでの審査1回目（2026-12-29）は途中で止まった。読み取りの検索語に合流の命令の文字が入っていて、クラウドの見張りに止められたため。止まるまでに出た見立ては4点あり、次のとおり直した。

| 指摘 | 直し |
|---|---|
| role_gate は `agent_id` の有無だけで見るため、sol や他のリポジトリの Codex の書き込みも止めてしまう | 起動のとき `CXSA_ROLE` を渡し、`lead` のときだけ書き込みを制限する（§4-3・§4-7） |
| API を使う道や、push と合流をつないだ命令で、合流の見張りを抜けられる | 合流の命令は単独のときだけ通す。`gh api`・`api.github.com` を使う合流と `gh alias` も止める（§4-7 の 2） |
| role_gate.py に偽の入力を渡せば、審査の記録を作れてしまう | 記録の名前を含む命令と、記録の置き場所への書き込みを止める。合流のときは審査役の会話の記録のファイルと照らす（§4-7） |
| 入れ先の表が4行増えるため、`tools/codex-cli/tests/test_install_check.py:14` の「差分: 11件」の試験が落ちる | 15件に直す（§4-11） |

## 13. 審査2回目の指摘と直し

クラウドでの審査2回目（2026-12-29、判定 REVISE、全文は [architect-review-2.md](architect-review-2.md)）の指摘を、次のとおり直した。信頼と失敗の扱いは、Opus が Context7（openai/codex）で元のコードを読んで確かめた（§4-8）。

| 指摘 | 直し |
|---|---|
| 必須1: 続いた文字の一致では `-R`・空白2つ・`&`・`=true`・graphql の大文字 Merge で抜ける | 語に分けて判定し、通す形を1つだけにした（§4-7 の 2 (a)〜(e)）。K11 と試験の場面を足した |
| 必須2: 信頼されていない見張りは動かない。K12 は書いた実行では確かめられない | 信頼の手順を反映の手順と README に入れた（§4-8）。K12 を cxsa からの実機の1回に変えた（§7） |
| 任意1: 記録の偽造 | `.codex/salesanchor`・`.codex/sessions` を含む命令を止め、会話の記録は `~/.codex/sessions/` の下だけ認める。K13 で置き場所を実機で確かめる |
| 任意2: 確かめた後の push | `--match-head-commit <sha>` を必須にした |
| 任意3: ほかのリポジトリの合流 | `--repo` で別のリポジトリと明示された合流は対象外 |
| 任意4: 見張りの時間 | `timeout` 30秒・`onFailure` block を付けた |
| 任意5: 審査役の書き込み | 審査役の apply_patch を止める |
| 任意6: 作る係の決まり | PO 承認の文を「設計担当のカードがあれば承認済み」に書き換える |
| 任意7: role_gate 自身の直し | Claude 側で直すと README に書く |
| 任意8: `--dry-run` の表示 | `--dry-run` にも役割・係を表示する |
| 任意9: `--restore` と models.env | `--restore` では読まない。退避より前に確かめる |
| 任意10: AGENTS.md の文 | Codex 設計担当への委任の文を足す |
| 任意11: 数と文 | K1 を 90 passed 基準に、G4 を2つの名前に限った |

## 14. 審査3回目の指摘と直し

クラウドでの審査3回目（2026-12-29、判定 REVISE、全文は [architect-review-3.md](architect-review-3.md)）の指摘を、次のとおり直した。審査役が挙げた根拠の行（gate.py・register-pr.sh・gh-pr-merge-safe.sh・check-pr-merge-ready.py・aeon-release.sh・install.sh・ADR-1029）は、Opus が f69213796 の実物で全部読んで確かめた。

| 指摘 | 直し |
|---|---|
| 必須1: 「別のリポジトリなら通す」が、`github.com/…`・`https://…`・大文字・`--repo` 2つ・URL の書き方で salesanchor の合流を通す | 行き先は命令の文字でなく、gh 自身が答えた URL の持ち主・名前で決める（§4-7 の 2 (f-1)・(f-2)）。`--repo` 2つと URL の食い違いは gate.py が止める |
| 必須2: 台本を通した合流・入れ子の shell・全パスの gh・shlex の設定の違いで抜ける | 見つける部分を自前で作るのをやめ、gate.py の `analyze` を読み込んで使う（§4-7 の 2 (a)〜(c)・§6）。`gh pr merge` 以外の合流は全部止める。eval と aeon-release.sh は (e) で止める |
| 任意1: ADR-1029 What 7 の確かめ（CI）の条件が無い | `gate.gh_checks` で全部 pass か skipping のときだけ通す（(f-4)） |
| 任意2: ADR-1029 が設計にも recon にも無い | 対象 ADR と recon.md §2 に足した |
| 任意3: 普段の命令を誤って止める | gate.py の区切りごとの判定で通る。4つの形を試験に足した（§4-11） |
| 任意4: hooks.json と `--restore` を止める語に無い | (e) に足した |
| 任意5: K12 で止めた見張りを見分けられない | 理由の文の先頭を `role_gate:` にし、K12 の条件に入れた |
| 任意6: 最初の本当の合流の確かめが無い | K14 を足した |
| 任意7: models.env の確かめの位置 | 152行の `BACKUP_DIR=` より前にした（§4-2） |
| 任意8: 例外の PR で新しい名義が落ちる場面 | K10 に足した |
| 任意9: CXSA_ROLE の渡し方 | 変えない |

## 15. 審査4回目の指摘と直し

審査4回目（クラウド、2026-12-29 23:25〜23:29 UTC）は、直し方の案を試す命令が「クラウドの担当は GitHub に GO を書かない」見張りに止められ、審査の記録を残さず BLOCKED で終わった。途中の見立て（REVISE・必須4件）を、Opus が手元で gate.py を読み込んで試し、4件とも実際に起きると確かめた（2026-12-29、試しの命令と結果は scratchpad の r4sim）。

| 指摘 | 確かめた結果 | 直し |
|---|---|---|
| 必須1: (f-1) が入力の cwd で gh に尋ねる | `cd /tmp && gh pr merge 5 --admin` の `ctx.checks` の `wd` は `/tmp`。入力の cwd とは別になる | (f-1) は `c["wd"]` で尋ねる。`--repo` の無い合流は (f-2) に入れない（§4-7 の 2） |
| 必須2: `(cd backend); gh pr merge …` を見つけない | `ctx.checks=[]`。`);` が1語になり区切りと見られない。空白を入れた `(cd backend) ;` は見つかる | (b-2) の見落としの網で止める |
| 必須3: `enablePullRequestAutoMerge` だけの graphql と curl の graphql | 前者は PREFILTER に当たらない（大文字の M）。後者は `ctx.checks=[]` | (a) を大文字小文字を問わない merge にし、(b-2) で止める |
| 必須4: `git fetch origin && bash scripts/aeon-release.sh 5` が通る | PREFILTER に当たらず `ctx.checks=[]`。第4版の例外は命令の頭だけを見ていた | (e) の例外を、区切りの無い・読むだけの命令に絞った |

- gate.py の必須2・3の穴は Claude 側の見張りにもある。gate.py を直すと `scripts/agent-hooks/review-gate/test_review_gate.sh` も直す大きな便になるため、この便では gate.py を変えず、role_gate 側の網で止める。gate.py の直しは別のテーマとして台帳に残す（§11）。
- 試験に足す場面（§4-11）: 上の4つの形と `(cd ~/salesanchor && gh pr merge 5 --admin)`・`gh api graphql -f query='mutation{enablePullRequestAutoMerge…}'` が止まること、`gh pr view 5 --json mergeable`・`gh pr list --search is:merged` が通ること、偽の gh が場所によって別のリポジトリを答えるとき `--repo` の無い合流が止まること。

## 16. 審査5回目の指摘と直し

審査5回目（クラウド、2026-12-29、architect-review-5.md、REVISE・必須2件・任意5件）。根は同じで、gate.py が `);` や `)⏎` を区切りと見ない（gate.py:105-106・110）ことの影響が、第5版の直しより広かった。Opus が手元で gate.py を読み込み、直しの規則を写した試しの台本で確かめた（scratchpad の r6sim。結果は §4-7 の 2 (b-3)）。

| 指摘 | 直し |
|---|---|
| 必須1: `gh api` の合流と合流用の台本が、括弧と区切りのくっつき・`$(…)` のあとの区切り・行の継ぎで、gate.py にも (b-2) にも見つからない（6つと相乗りの形） | (b-3) を足した。merge を含み、くっついた区切りの語か行の継ぎがある命令は中身を問わず止める |
| 必須2: 前の命令の `--repo` を合流の行き先と取り違え、(f-2) で通る（4つの形） | (f-2) を、命令の全体がその合流1つだけのときに限った。くっついた形は (b-3) が先に止める |
| 任意1: 並びの数え方が区切りをまたいで正規の作業を止める | 数え方を `gate.tokenize` の1区切りずつにした。読むだけの graphql・curl は止め側に倒し、代わりの `gh pr view --json` を起動指示に書く |
| 任意2: 入れる前の点検が gate.py を見ない | install.sh の手順0の範囲に gate.py を足す（§4-2） |
| 任意3: 行番号のずれ | 561-569・559-560・153 に直した |
| 任意4: K11 が第5版に追いついていない | K11 に §15・§16 の形を足し、○×の決め方を書いた |
| 任意5: apply_patch で守る先 | 「~/.codex/hooks.json」・`~/.codex/agents/reviewer.toml` を足した（§4-7 の 3） |

## 17. 審査6回目の指摘と直し

審査6回目（クラウド、2026-12-29、architect-review-6.md、REVISE・必須2件・任意6件）。4〜6回目と続けて、gate.py が読めない形を1つずつ足す直しの外側に別の形が残った。審査の「2件に共通の方針」に従い、PO「1」（2026-12-29）で止め方の向きを逆にした（§4-7 の 2、§6 の D）。Opus が手元で gate.py を読み込み、第7版の規則を写した試しの台本で確かめた（scratchpad の r7sim/sim7.py。止まるはず61個が全部止まり、通るはず22個が全部通り、食い違い0件。本物の gh は呼ばず、形1・形2の gh の答えは偽の値で試した）。

| 指摘 | 直し |
|---|---|
| 必須1: (b-2)・(b-3)・eval の止めが外側の語しか見ず、`bash -lc '…'`・`"$(…)"` の中の同じ形が通る（7つ） | 引用符を消した元の文字で合流の道の名前を探し（§4-7 の 2 (d)）、名前が出たら3つの形のほかは止める（(e)）。入れ子の中も同じ文字なので当たる。7つとも (e) で止まる |
| 必須2: 区切りの文字が無い括弧（`X=$(…) bash 台本`・`cat <(bash 台本)`・`X=$(cd …) gh api …`）で台本と `gh api` の合流が通る（5つ） | 同じく名前の網で当たり、3つの形はどれも `$(`・`<(` を許さないので (e) で止まる。5つとも止まる |
| 任意1: (b-3) が `2>&1` の付いた merge の命令を全部止める | (b-3) を外した。名前の網は向け先の語を空白にしてから数える。`git merge origin/main 2>&1 \| tail` など4つは通る。合流の命令そのものに `2>&1` を付けると形1に合わず止まる（§4-5 の5 に書いた） |
| 任意2: heredoc と、gate.tokenize の ValueError | heredoc は gate.py:379-382 で本文を除いて読み、本文に名前が無ければ通る。名前があれば元の文字に出るので止まる。tokenize の ValueError は止める側に倒す（(e) の前提「tokenize が通る」） |
| 任意3: `--repo=` を旗の値に入れる形 | 形1は語の並びの完全一致なので `--repo=…` も `--match-head-commit=…` も合わず止まる。形2も固定の旗のほかは止まる |
| 任意4: watch・trap・env・`bash -c`・awk・`git bisect run`・向け先付きなどに合流を包む形 | 名前の網で当たり、3つの形ではないので止まる（この8つを試した） |
| 任意5: 行番号のずれ | gh api 349-355・curl 356-361・(c) 338-361・60秒 455・474・kind の名前 `gh api merge`（355行）に直した（§4-7 の 2・§4-8） |
| 任意6: 起動指示に「合流の命令の後ろに何も付けない」と書く | §4-5 の5 に足した。題に語 merge を単独で書かない・本文は `--body-file`/`-F`・状態は `gh pr view --json` で読む、も足した |

誤って止まるようになる形（受け入れる。§8・§4-5 の5）: 題に merge の語がある `gh pr create`・`gh pr edit`、`gh pr view … && <ほかのリポジトリの合流>`、`grep … gh-pr-merge-safe | head` のように区切りを付けた読むだけの命令。

## 18. 審査7回目の指摘と直し

審査7回目（クラウド、2026-12-29、architect-review-7.md、REVISE・必須2件・任意6件）。審査は「名前が出たら原則止め、3つの形だけ通す向きは正しく、変えなくてよい」とし、残りは (d) の名前の数え方の穴だけとした。第8版は向きを変えず、(d) の数え方と、任意の6件を直した。Opus が手元で gate.py を読み込み、第8版の規則を写した試しの台本で確かめた（scratchpad の r8sim/sim8.py、結果は r8sim/out8.txt。止まるはず91個が全部止まり、通るはず41個が全部通り、食い違い0件。本物の gh は呼んでいない）。

| 指摘 | 直し |
|---|---|
| 必須1: 名前の途中に `$(…)`・バッククォートが入ると、②と④が見落とす（8つ） | 数える前に `$(…)`・バッククォート・`${…}` を内側から1語 `_sub_` に縮め、外側をつないだまま数える。中身は別の文として同じ網に掛ける（§4-7 の 2 の「縮めた文字」）。④は gh を求めず、語 pr の後ろに語 merge があれば当てる。8つと書き方違い6つが止まる |
| 必須2: 名前が `'`・`,`・`=` などで区切られると④が見落とす（5つ） | ④の語の切れ目に `,`・`[`・`]`・`=`・`<`・`>`・`!`・`{`・`}` を足した（空白と同じ扱い）。5つと `python3.12 -c`・`$CMD`・`gh pr {merge,} 5` が止まる |
| 任意1: 形3 が `$'…'` で抜ける | (e) の前提に `$'` を足した |
| 任意2: 行の継ぎを shell は何も残さずつなぐ | 「つないだ文字」を作り、ならした文字と両方に (d) を掛ける |
| 任意3: 名前の出る普段の命令の止まり方が一覧に無い | 形3に `git add`・`git diff`・`git log`・`git show`（2語目に限る）を足した。`sed -n`・`rg`・`--body`/`-m` に語 pr と merge を並べた文・Python の heredoc と `-c` の merge は止まると §4-7 の 2・§4-5 の5・§8 に書いた |
| 任意4: (a) の `merge-gate` が広い | `merge-gate.jsonl` に絞った |
| 任意5: 記録の範囲があいまい・K14 が外れうる | (h) に書く範囲と `kind` を決めた。K14 を「その PR 番号で `kind` が `form1` の最後の行」にした |
| 任意6: 残る難読化 | `repos/…/merges` を②に足した。`env -S'…'`・`git -c alias.m='!…'` は必須1・2 の直しで止まる（試した）。`gh pr $(echo merge) 5` は §8 の受け入れるリスクに明記した。`repos/…/merges` を GitHub の main の守りが断るかは確かめていない（②で止めるので、この便の判定には効かない） |

第8版で新しく止まるようになる普段の形（受け入れる。§8・§4-5 の5）: `gh pr comment 5 --body 'merge after CI'`・`gh pr list --search 'merge guard'`・`git commit -m "fix pr merge order"` のように、1つの命令の中に語 pr と語 merge が並ぶ文。文はファイルで渡せば流せる。

## 19. 審査8回目の指摘と直し

審査8回目（クラウド、2026-12-29、architect-review-8.md、REVISE・必須2件・任意5件）。審査は「7回目の必須2件・任意6件は直っている。向きは正しく、変えなくてよい」とし、残りは④の文の切り方の穴2つだけとした。第9版は向きを変えず、④の切り方を直し、⑤を足し、任意の5件を直した。Opus が手元で gate.py を読み込み、第9版の規則を写した試しの台本で確かめた（scratchpad の r9sim/sim9.py、結果は r9sim/out9.txt。止まるはず109個が全部止まり、通るはず47個が全部通り、食い違い0件。誤って止まる形と受け入れるリスクの形は r9sim/extra9.py で確かめ、結果は r9sim/extra9.txt。本物の gh は呼んでいない）。

| 指摘 | 直し |
|---|---|
| 必須1: Python・JavaScript のリストを折り返すと、改行で切れて④が見落とす（6つと書き方違い2つ） | ④で、改行の直前が `,`・`[`・`(` のときは切らず空白と同じに扱う。語の切れ目に `+`・`.` を足した。折り返した6つ・`python3.12 -c`・`timeout 60 node -`・`.split()`・`+` が止まる。`gh pr checkout 5⏎git merge origin/main` は通る |
| 必須2: 引用符の中の `(`・`;`・`&`・改行で切れて④が見落とす（4つ） | ⑤を足した。`gate.tokenize` で語に分け（引用符の中は1語）、区切りの語で切って、語 pr の後ろに語 merge を見る。④は残す。4つが止まり、`bash -lc 'gh pr checkout 5; git merge origin/main'` は通る |
| 任意1: 名前は出るが順や場所が離れる組み立て | §8 に、xargs・関数・alias・配列・`${ACT:-merge}` の形を受け入れるリスクとして明記した（試して通ることを確かめた） |
| 任意2: `$(…)` の対が取れないときの扱い | 縮めたあとに対が取れないときは、切らずに丸ごと1つの文として並びを見る、と決めた。`case` の形が止まる |
| 任意3: 普段の命令で止まる物が一覧に無い | §4-7 の 2 の「誤って止まるようになる形」に足した。§4-5 の5 に、commit の heredoc の本文でも語 pr と語 merge を1行に並べない・`git -C` を付けずに作業場所で流す、を足した |
| 任意4: (a)〜(c) がつないだ文字を見ない | (a)〜(c) を、ならした文字とつないだ文字の両方に掛けた。`gh_re\⏎po=`・`ev\⏎al` の形も止まる |
| 任意5: gate.py の読み込みの失敗の止めが記録に無い | (h) の `kind` に `load` を足し、その止めも書く |

第9版で新しく止まるようになる普段の形（受け入れる。§4-7 の 2・§4-5 の5）: 語の切れ目に `.` を足したので、`gh pr view 5 > merge.txt`・`gh pr diff 5 -- backend/merge.py` のように、語 pr のある1つの文で `merge.` で始まる名前のファイルを指す物。ファイルの名前を変えるか、命令を分ければ流せる。

## 20. 審査9回目の指摘と直し

審査9回目（クラウド、2026-12-29、architect-review-9.md、REVISE・必須2件・任意5件）。審査は「8回目の必須2件・任意5件は直っている。向きは今回も正しい」とし、7〜9回目は④の切り方の穴が形を変えて出ているので、切れ目の例外を足すより「切らずに全体で見る」見方を足すよう勧めた。第10版は向きを変えず、その勧めのとおり⑥を足し、⑤と②を広げ、任意5件を直した。Opus が手元で gate.py を読み込み、第10版の規則を写した試しの台本で確かめた（scratchpad の r10sim/sim10.py、結果は r10sim/out10.txt。止まるはず150個が全部止まり、通るはず73個が全部通り、食い違い0件。誤って止まる形と受け入れるリスクの形は r10sim/probe10.py で確かめ、結果は r10sim/probe10.txt。本物の gh は呼んでいない）。

| 指摘 | 直し |
|---|---|
| 必須1: ⑤は一番外側の引用符しか見ず、`bash -lc "…"`・`timeout 60 bash -c '…'`・`--repo $(…)`・heredoc の `don't`・`X="$(…)"`・`<(…)`・`>(…)` で抜ける（7つ） | ⑤の前に heredoc の本文を外し、shell の `-c` の引数にも深さ5まで⑤を掛ける。切らずに全体で見る⑥を足した。7つと書き方違い2つが止まる |
| 必須2: Python・JavaScript の折り返しの注釈・文字を並べる書き方・`+`・1行のリスト・括弧のある題・`'pulls/' + str(n) + '/merge'` で抜ける（6つ） | ⑥で、命令を動かしうる語（python・node・uv・shell など）が在る文は切らずに見る。②に `gh`・`api`・`pulls/`・`/merge` の順の当て方を足した。6つと書き方違い6つが止まる |
| 任意1: 「対が取れないとき」が `$(` の無い普段の命令（`case`・`grep -v ')'`・`grep -n 'def f('`・commit の本文の `1)`）を止める | 元の文字に `$(` が在るときだけに絞った。4つが通る。`case` で対を取り違える形は止まったまま |
| 任意2: 第9版で新しく止まる形が一覧に無い | §4-7 の 2 の「誤って止まるようになる形」に足し、§4-5 の5 に「本文のファイル名を `merge.` で始めない」などを足した |
| 任意3: `gh pr merge${IFS}5`・`gh pr mer$()ge 5` が通るのに §8 の文と合わない | §8 に受け入れるリスクとして足し、「置き換えが名前の途中に入る形」の文の範囲を合わせた |
| 任意4: `sh -c 'gh pr "$@"' _ merge 5`・`printf 'gh pr merge\n' \| timeout 60 bash` が通る | 前者は⑥で止まるようになった。後者は §8 の受け入れるリスクに足した |
| 任意5: 試験を、同じ中身を4通りで掛ける表にする | §4-11 に書き、試しの台本でも止まる5つ・通る3つの中身を4通りで掛けた（止まる20個・通る12個） |

第10版で新しく止まるようになる普段の形（受け入れる。§4-7 の 2・§4-5 の5）: 命令を動かしうる語か `$(` などが在る文で、語 pr の後ろに git のものでない語 merge がある物（`bash -lc 'gh pr diff 5 | grep -n merge'`・`X=$(gh pr diff 5 | grep -c merge)` など）。命令を分けるか、`bash -lc`・`$(…)` で包まなければ流せる。

## 21. 審査10回目の指摘と直し

審査10回目（クラウド、2026-12-29、architect-review-10.md、REVISE・必須1件・任意6件）。審査は「9回目の必須2件・任意5件は直っている。⑥を足した向きは正しく、変えなくてよい」とした。第11版は向きを変えず、⑥の (ア) を受け手の命令ごとに決める形にし、(イ) を逆向き（読む命令だけで始まる文に掛けない）にし、任意6件を直した。Opus が手元で gate.py を読み込み、第11版の規則を写した試しの台本で確かめた（scratchpad の r11sim/sim11.py、結果は r11sim/out11.txt。止まるはず186個が全部止まり、通るはず91個が全部通り、食い違い0件。誤って止まる形と受け入れるリスクの形は r11sim/probe11.py で確かめ、結果は r11sim/probe11.txt。本物の gh は呼んでいない）。

| 指摘 | 直し |
|---|---|
| 必須1: (ア) が行の頭で決めるので、`git commit … && uv run python - <<'PY'` のように別の受け手に渡す本文まで⑥から外れる（6つ）。同じ原因で前置きの付いた commit の heredoc を誤って止める | `<<` を受け取る命令（同じ行の `<<` より前で最後の `;`・`&`・`|` より後ろ）ごとに A〜C で決め、1行に2つあれば1つずつ決める（§4-7 の 2 (d) ⑥ (ア)）。6つと書き方違い4つが止まり、誤った止めの3つ＋`mkdir … && cat >` は通る |
| 任意1: ⑥の動かす語の一覧に抜けがある（ssh・su・tmux・make・tsx・Rscript など） | 向きを逆にし、読む命令の一覧（gh・git・grep・cat など31語）だけで始まる文には掛けず、ほかは全部に掛ける（(イ)）。挙がった12語が止まる |
| 任意2: (ウ) で git の直後の merge を外す所が、題や注釈が `git` で終わる形で抜ける | 命令の頭にある git だけを対象にし、`,` と改行をまたがない（(ウ)）。2つが止まる |
| 任意3: 括弧のある題と途中の向け先が重なると通る | ⑤で向け先の語を切らずに飛ばす。3つが止まる |
| 任意4: 外した本文が同じ命令の中で動く・引用符の無い区切り・`cat > >(bash)` | 引用符付きの区切りで `>(`・`<(` の無い行だけ外し、書いたファイルを同じ命令で使うときは外さない（(ア) の B）。3つが止まる |
| 任意5: ⑥の語 merge が後ろの `-` を許す・②が区切りをまたぐ・(ウ) が `-C "$(…)"` と後ろの `-m 'merge main'` を外さない | (エ) で後ろの `-` を許さず、②を `;`・`&`・`|`・改行で切った中で当て、(ウ) で `-C $(…)` を許し命令の終わりまで外す。挙がった形が全部通る |
| 任意6: 使う gate.py の部品の一覧・(イ) の語の切り方・②の文・表の包み方 | 部品に `strip_heredocs`・`SHELLS`・`HEREDOC_RE`・`Block` を書き足し、(イ) は④と同じ切れ目と書き、②は「同じ文の中でなら間に何があってもよい」と書き、表に「commit 前置き」の包み方を足して5通りにした（§4-11） |

第11版で新しく止まるようになる普段の形（受け入れる。§4-7 の 2・§4-5 の5）: 読む命令でない語（npm・python など）で始まる文がある命令の中で、語 pr の後ろに頭の git のものでない語 merge がある物（`ls docs/pr; npm test -- tests/merge.test.ts`・`python3 scripts/pr.py --mode merge`・`gh pr view 5 > merge` など）。命令を分ければ流せる。

## 22. 審査11回目の指摘と直し

審査11回目（クラウド、2026-12-29、architect-review-11.md、REVISE・必須1件・任意6件）。審査は「10回目の指摘は全部直っている。行番号は合っている。既存の物は壊れていない（tests 90 passed・1 skipped、review-gate 162 PASS、GO 点検 326 PASS）。K1〜K14 は○×で決められる」とした。第12版は向きを変えず、⑥に (オ) を足し、(ア)〜(ウ) を直した。Opus が手元で gate.py を読み込み、第12版の規則を写した試しの台本で確かめた（scratchpad の r12sim/sim12.py、足した形は r12sim/cases12.txt、結果は r12sim/out12.txt。止まるはず198個が全部止まり、通るはず100個が全部通り、食い違い0件。誤って止まる形と受け入れるリスクの形は r12sim/probe12.py で確かめ、結果は r12sim/probe12.txt。本物の gh は呼んでいない）。

| 指摘 | 直し |
|---|---|
| 必須1: 第11版で②を改行で切ったため、Python で文字の並びを折り返した gh api の合流（5つ。受け手は `uv run python - <<'PY'`・`timeout 60 python3 -`）が通る | ②の文ごとの当て方は残し、⑥を掛ける文では、(ア) で本文を外したあとの文字の全体で同じ順を見る（⑥ (オ) の1つ目）。5つと書き方違い1つが止まり、`gh api …/pulls/5/files | grep app/merge`・`gh api …/pulls/5/comments; git fetch …` は通ったまま |
| 任意1: B の「ファイル名がほかに出ない」が、`cd /tmp/x && uv run python m.py`・`cat > ./m.py` のあとの `uv run python m.py` で抜ける。`cat > Makefile …⏎make` は名前が出ない | 最後の `/` より後ろの名前で探す（(ア) の B の (2)）。2つが止まる。名前が出ない形は §8 で「台本を書いてから流す道」と同じ受け入れるリスクとし、「同じ命令で動かす形は止まる」は名前が出る形に限ると書いた |
| 任意2: B が `cat <<'EOF' 2>/dev/null | uv run python -` を外す | 書き出しは標準出力の `>`・`>>` だけにし、数字や `&` の付いた向け先・後ろの `|` があれば外さない（(ア) の B の (1)）。止まる |
| 任意3: 引用符の中の `<<'EOF'`（commit の題など）を本物の heredoc と読み、後ろの本文まで外す | `<<` より前で引用符が閉じていない行は外さない（`"$(cat ` の直後は例外。(ア) の頭）。止まる |
| 任意4: gh api の道を先に変数に置く形・`'repos/' + r + '/merges'` | ⑥を掛ける文で、語 gh・語 api と、`pulls/…/merge` か `repos/…/merges` がそろえば止める（⑥ (オ) の2つ目）。2つが止まる |
| 任意5: (ウ) の抜け3つ（題の中の `; git` を頭と読む形） | §8 に受け入れるリスクとして書き、試験に「止まらない」ことを書く（§4-11） |
| 任意6: 第11版で増えた誤った止め（`｜｜ { git merge --abort; … }`・`timeout 60 git merge`・`GIT_EDITOR=true git merge`・`bash -lc 'git merge …'`・`2>&1 ｜ grep -n merge` ほか・`cat > docs/x.md` のあとの `git add docs/x.md`・`git -C /w commit -F -`・括弧のある題。表の中なので縦線は全角で書いた） | (ウ) の頭に `{` を足し、前に挟んでよい物に `timeout`・`名前=値`・`bash -lc` を足した。(イ) で向け先を先に空白に変えた。B の探し方で git の載せる・読む命令の中の出現を数えない。A に `git -C <道> commit` を足した。9つが通る。括弧のある題は止まったままで、§4-5 の5に「題に括弧を書かないか `-F` で渡す」と書いた |

第12版で新しく止まるようになる普段の形（受け入れる。§4-7 の 2・§4-5 の5）: ⑥を掛ける文（読む命令でない語で始まる文）がある命令の中に、語 gh・語 api と `pulls/…/merge` の文字がそろう物（`npm test; gh api …/pulls/5/files … | grep app/merge` など）。命令を分ければ流せる。

## 23. 審査12回目の指摘と直し

審査12回目（クラウド、2026-12-29、architect-review-12.md、REVISE・必須1件・任意5件）。審査は「11回目の必須1の5つは第12版の規則で全部止まる。任意1〜4の形も止まる。既存の起動・点検・試験を壊す点は見つからなかった。⑥の向きは変えなくてよい」とした。第13版は向きを変えず、名前の網を4つの文字に掛け、(オ) に語で見る3つ目を足し、(ア)・(ウ) を直した。Opus が手元で gate.py を読み込み、第13版の規則を写した試しの台本で確かめた（scratchpad の r13sim/sim13.py、足した形は r13sim/cases13b.txt、結果は r13sim/out13.txt。止まるはず234個が全部止まり、通るはず106個が全部通り、食い違い0件。第12版の台本との比べは r13sim/probe13b.txt、誤って止まる形の比べは r13sim/probe13.txt）。

| 指摘 | 直し |
|---|---|
| 必須1-イ: ならした文字は引用符だけを消すので、`f'merge {n}'` が `fmerge`、`f'gh api …'` が `fgh` になり、語 merge・語 gh に当たらない（壊れる例の1〜5） | 引用符の直前の前置きの字（`f`・`r`・`b`・`u` と2字の組）を引用符と一緒に消した文字も作り、消さない文字と合わせた4つの文字の全部に (a)〜(d)・(g) を掛ける（§4-7 の 2 (a) の「4つの文字」）。消した文字だけにしないのは、`r'eview-verdicts'`・`r'epos/…'` で見張りの語や語 repos が消えるため |
| 必須1-ア: ②と (オ) は `/merge`・`pulls/` がくっついた文字を求めるので、`/` や `pulls` の後ろで折った形が通る（壊れる例の6〜9） | (オ) に3つ目を足す: 頭の git の merge を外したあとの文字に、語 gh・語 api があり、語 pulls の後ろに語 merge か、語 repos の後ろに語 merges がある。今の当て方は残す（審査の直し方の2・3）。1〜9 を3つの受け手で書いた27個と、書いて動かす形が止まる |
| 任意1: A に「後ろが `|` なら外さない」が無い（`git commit -m "$(cat <<'EOF' | uv run python -…)"`） | A にも同じ条件を足した（§4-7 の 2 ⑥ (ア) の A）。止まる |
| 任意2: 引用符の閉じ忘れを同じ行の頭からしか見ないので、複数行の題で抜ける | 引用符の開きを命令の頭から数える。数えるのは shell の行だけ。引用符の中の `<<` は heredoc として扱わない（`"$(cat ` の直後は例外）。止まる |
| 任意3: B の (3) の文の切り方が書かれていない。git の文の後ろが `|` の形が抜ける | ④と同じ切れ目（括弧も）で切ると書き、git の文の後ろが `|`（`||` は除く）なら出現に数える（B の (3)）。2つが止まる |
| 任意4: gh api の道を組み立てる残りの3つ（`f'{base}/{n}/merge'`・`.format`・`'/'.join`） | 必須1-ア の3つ目で一緒に止まる。3つが止まる |
| 任意5: 誤った止め4つ（本文を書いて同じ命令で渡す形・`env GIT_EDITOR=true git merge`・`sed -n … | grep merge`・注釈や見出しの pr と merge） | `env` は (ウ) の前に挟んでよい物に足して通す。ほかの3つは第12版から止まっていた形で、§4-5 の5に「書く命令と渡す命令を分ける」「`sed` は `head` に替える」「注釈や見出しに pr と merge を並べない」を足した（§4-7 の 2 の受け入れる形・§8） |

第13版で新しく止まるようになる普段の形（受け入れる。§4-7 の 2・§4-5 の5・§8）: ⑥を掛ける文がある命令の中に、語 gh・語 api・語 pulls と、その後ろの語 merge がそろう物（`npm test; gh api …/pulls/5/files … | grep merge`・Python の heredoc の中で gh api の files を読み `print('merge')` を書く物）。審査役が §5 で流した普段の作業46個のうち、直しの向きで新しく止まる物は無かった（architect-review-12.md §2 の「台本で試した結果」）。命令を分ければ流せる。

## 24. 審査13回目の指摘と直し

審査13回目（クラウド、2026-12-29、architect-review-13.md、REVISE・必須2件・任意5件）。審査は「12回目の指摘は全部直っている。既存の物は壊れていない（tools/codex-cli/tests は 90 passed・1 skipped、test_review_gate.sh は PASS 162・FAIL 0、GO の点検は 326 PASS・0 FAIL）。行番号はどれも実物と合う。K1〜K14 は○×で判定できる」とした。第14版は向きを変えず、4つの文字を8つの文字に広げ、(ウ) の外しを `,` で止めて直した。確かめた結果は §4-7 の 2 の「第14版で確かめた結果」（止まるはず263個・通るはず117個・食い違い0件）。

| 指摘 | 直し |
|---|---|
| 必須1: `\` が付いた書き方で語がくっついたまま残る（`f\"merge` が `fmerge`、`\ngh` が `ngh`。壊れる例の1〜6） | 前置きの字は、直後が `\` と引用符でも消す。`\n`・`\t`・`\r` の2字を空白に変えた文字も作り、8つの文字の全部に網を掛ける（§4-7 の 2 (a) の「8つの文字」）。包み方の表に `python3.12 -c "…"` と `set -e\n` を足す（§4-11）。§8 の `mergen` の文を、止まるようになった動きに合わせた。止まる |
| 必須2: (ウ) の「git の merge を外す」が `,` の後ろの別の文字の `gh pr` まで消す（`for c in ('git merge origin/main', 'gh pr '⏎ f'merge {n} --admin'):` など2つ） | (ウ) の外す終わりに `,` を足した。2つが止まる。`-m 'sync, merge main'` は受け入れる誤った止めとし、§4-5 の5に `-F` で渡すと書いた（§8） |
| 任意1: B のファイル探しの残り（名前が変数の `cat > "${F}"`・`"$F"`、git で写す `git show :m.py > /tmp/n.py`） | B に (4) 書き出し先に `$` があれば外さない、(5) git の文に `>` があれば出現に数える、を足した。3つが止まる |
| 任意2: ⑤と (ア) を元の文字で行うことが書かれていない | 8つの文字の項に、⑤と⑥ (ア) は元の文字で行い、そのあとで8つにすると書いた。`--subject 'feat(ui): x'` は⑤で止まる |
| 任意3: gh を使わない合流（pygithub の `get_pull(5).merge()`） | 受け入れるリスクとして §8 と §4-5 の5に書いた。起動指示で禁止し、30日の KPI で数える |
| 任意4: 「234個」の数え方が書かれていない | §4-11 に、個別の形と包み方の表の全部を足した数であり、同じ形を2回数えないと書いた |
| 任意5: 変数の名前が `pr` だと④で止まる | §4-5 の5に「変数の名前を `pr` にしない。替えられないときは台本のファイルに書いてから流す」と書いた |

第14版で新しく止まるようになる普段の形（受け入れる。§4-5 の5・§8）: `git merge` の `-m` の文に `,` があり、その後ろに語 merge がある物（`git merge origin/main -m 'sync, merge main'`）。審査役が普段の作業49個に直しの向きを当てて新しく止まったのはこの1個だけ（architect-review-13.md）。`-F` のファイルで渡せば流せる。

## 25. 審査14回目の指摘と直し

審査14回目（クラウド、2026-12-29、architect-review-14.md、REVISE・必須2件・任意5件）。審査は「13回目の指摘は全部直っている。既存の物は壊れていない（tools/codex-cli/tests は 90 passed・1 skipped、test_review_gate.sh は PASS 162・FAIL 0、GO の点検は 326 PASS・0 FAIL、install.sh --check の表は11行で足す5行と合わせて16件）」とした。第15版は向きを変えず、前置きの字の規則と (ウ) の外し方だけを直した。確かめた結果は §4-7 の 2 の「第15版で確かめた結果」（止まるはず281個・通るはず126個・食い違い0件。第14版の規則では足した18個のうち14個が通る）。

| 指摘 | 直し |
|---|---|
| 必須1: (ウ) の外しが、Python の文字の中の `\n`（2字のまま）を越えて次の行の `gh pr` まで消す（例4つ） | 審査役の案B。外す部分に語 gh・pr・api・pulls・repos があれば `merge` の語だけ外し、後ろを残す（§4-7 の 2 (ウ)）。4つと書き方違いの9個が止まる。`-m 'merge main into PR 5'` に `gh pr` が付く形は受け入れる誤った止め（§8） |
| 必須2: 前置きの字と引用符の間に `\` が2つ以上あると前置きの字が残る（`bash -lc` の中の `python3.12 -c` の2例） | `\` を0個以上に広げた（§4-7 の 2 の「8つの文字」）。2つが止まる |
| 任意1: C に B の (4) が無い・(5) が `&>`・`&>>` を数えない | C にも (4) を掛け、(5) に `&>`・`&>>` を足した。3つが止まる |
| 任意2: K11 の `-m 'sync, merge main'` は単独では止まらない | K11 を `gh pr checkout 5 && npm test;` を前に付けた全体の形に直し、単独の形は通る側に足した。§4-5 の5・§8 に「同じ命令に語 pr があるときだけ」と書いた |
| 任意3: 新しく止まる普段の形3つ（`cat > "$TMPDIR/body.md"`・`git add docs/x.md 2>&1`・`git diff docs/x.md > /tmp/d.txt`） | `2>&1` は (5) で数える前に空白に変え、通る形にした。残り2つは受け入れる誤った止めとし、§4-5 の5に「書き出し先は実名で書く」「同じ命令で `git diff … >` に渡さない」と書いた（§8） |
| 任意4: §8 に名前の一部だけで動かす形が無い | `uv run python -m m5`・`uv run pytest -q tests` を受け入れるリスクとして §8 に足した（通ることを試しの台本で確かめた） |
| 任意5: (ウ) の終わりの括弧の文字が書かれていない | `(`・`)` の2つと書き、`{`・`}` は終わりに入れないと書いた（§4-7 の 2 (ウ)） |

## 26. 審査15回目の指摘と直し

審査15回目（クラウド、2026-12-29、architect-review-15.md、APPROVE・必須0件・任意6件）。審査は「14回目の指摘は全部直っている。既存の物は壊れていない（tools/codex-cli/tests は 90 passed・1 skipped、test_review_gate.sh は PASS 162・FAIL 0、GO の点検は 326 PASS・0 FAIL）。行番号は実物と合う。K1〜K14 は○×で判定できる」とした。任意の6件は第16版で次のとおり直した。

| 指摘 | 直し |
|---|---|
| 任意1: 向け先を空白に変える式が `>& n.py` の `>&` まで消し、`git show :m.py >& n.py` が通る | 式を `\d*[<>]&(?:\d+-?\|-)`（`&` の後ろが数字か `-` のときだけ）に狭めた（§4-7 の 2 の B の (5)）。2つが止まり、`git add docs/x.md 2>&1` は通るまま |
| 任意2: commit の heredoc に `2>&1 \| tail -3` を付けた形が、読み方で止まるか通るかが変わる | A の後ろの判定の前に向け先を空白に変えると決めた（§4-7 の 2 の A）。`git commit -m "$(cat <<'EOF' 2>&1 \| uv run python -` は止まる。`git commit -F - <<'EOF' 2>&1 \| tail -3` は受け入れる誤った止めとし（§8）、§4-5 の5に「`2>&1 \| tail -3` を付けない」「`2>&1` は合流の命令のほかでは付けてよい」と書いた |
| 任意3: 一覧に無い誤った止め3つ | 2つ（`git diff --stat … \| tail -3`・注釈の `'`）は写しで止まることを確かめ、§8 と §4-5 の5に足した。`git -c merge.conflictstyle=diff3 merge origin/main` は第16版の写しでは通った。審査役の写しとの差をそのまま §8 に書き、試験には入れない（どちらでも合流は起きない） |
| 任意4: §8 の受け入れるリスクに例が足りない | `>&` で写して別の命令で動かす・`--output`・`CLI` 変数・for で語を作る・`\x20` などで空白を作る・`bash m*.sh`・`bash $_` を §8 に足した。§4-5 の5に「`gh pr` の次の語を変数・置き換え・for で作らない」と書いた |
| 任意5: K11 で同じ形を2回数えている | 数は同じ文字を1つと数えることにし、止まる280個・通る121個とした（名前を付けた形では288個・128個。§4-7 の 2・§4-11・K11） |
| 任意6: §8 で「見ない」とした `g() { gh pr "$@"; }; g merge 5` は今は⑥ (エ) で止まる | §8 に「今は⑥ (エ) で止まる」と足し、止まるはずの形として試験に入れた |

## 27. 第17版: 設計担当と審査役のモデルを gpt-reserve に替える（2026-12-30）

### 27-1. 起きたこと（観測事実）

- 2026-12-28〜29 の調べでは、free 契約の `codex exec --model gpt-5.6-terra` は成功した（docs/handoff/codex-solo-dev/recon.md §4 の表）。
- 合流後の 2026-12-30 04:12 JST、PO が `cxsa codex-hooks-trial` で起動すると、Codex は「The 'gpt-5.6-terra' model is not supported when using Codex with a ChatGPT account.」と出し、依頼を受けなかった（PO が貼った画面の文）。
- 同じ日に Mac で `codex exec -m gpt-5.6-terra` を1回流すと、同じ文で exit 1 になった。`codex exec -m gpt-reserve` は返事「OK」で exit 0 になった（codex-cli 0.178.0）。
- Mac の「~/.codex/models_cache.json」（fetched_at 2026-12-29T19:12:20Z）の一覧は gpt-reserve・gpt-6-luna・gpt-5.6-luna・codex-auto-review の4つで、gpt-5.6-terra は無い。
- 見張り3件の信頼は済んでいた（`~/.codex/config.toml` の `hooks.state` に、role_gate の2件を含む trusted_hash がある）。
- 【未確認】Terra が使えなくなった理由（契約側の変更か、提供の終わりか）。

### 27-2. 決めたこと

- PO の選択「1」（2026-12-30）: 3つの役を全部 gpt-reserve にする。
- 変えるのは `tools/codex-cli/models.env` の2行だけ（LEAD_MODEL・REVIEWER_MODEL）。台本・見張り・試験は変えない（§4-1 の作りのとおり、名前は models.env にしか無い）。
- 同じ名前が2つの役に入っても、`cxastrago.zsh` の判定は「役割:モデル」の組で見るので、`lead:gpt-reserve` と `sol:gpt-reserve` は別の組として通る（`tools/codex-cli/cxastrago.zsh:103`〜112）。
- 試験は実物の models.env の値を固定値として頼らない（`tools/codex-cli/tests/test_install_check.py:30-56`・`85-97` は実物を読み、読んだ値から期待する値を作る）。

### 27-3. 代替案

- 設計担当と審査役を gpt-6-luna にする: 作る係と別のモデルで審査できるが、一覧の説明が「簡単な作業向け」。PO が選ばなかった。
- Plus にして Sol にする: 月の料金がかかり、契約まで止まる。PO が選ばなかった。

### 27-4. リスクと対処

- 審査役と作る係が同じモデルになり、同じ見落としをしやすい → 受け入れる。Claude 側の Opus の審査役（マージ前）は変えない。Plus にしたら models.env の REVIEWER_MODEL を先に替える。
- gpt-reserve も今後断られることがある → cxsa の起動で断られたら、K6 の表示と `codex exec -m <名前>` の1問で確かめ、models.env を替える PR を出す。今回と同じ道。
- 設計の読み違い: 第16版までで「free で動く」と確かめたのは12/28〜29 の1回だけで、続けて動くかは見ていなかった。§11 の維持の仕組みに「cxsa で断られたら models.env を見直す」を足す扱いとする。

### 27-5. 受入条件（第17版の分）

| 基準 | 検証方法 |
|---|---|
| M1: models.env が3行とも gpt-reserve で、ほかの行が無い | `git diff origin/main -- tools/codex-cli` が models.env の2行の置き換えだけ。合流後の Mac の install.sh が手順0b（models.env の読み込み）で止まらない |
| M2: K9 の grep で terra が0件・gpt-reserve は models.env の3行だけ | `git grep -n -E -e 'gpt-5.6-terra' -e 'gpt-reserve' -- tools/codex-cli ':!tools/codex-cli/tests'`（`gpt-5.6-terra\|gpt-reserve` 相当） |
| M3: tools/codex-cli/tests が失敗0件 | クラウドで `python3 -m pytest -q tools/codex-cli/tests` |
| M4: 合流後、Mac の install.sh → `--check` が差分0件 | Mac の生出力 |
| M5: `cxsa --dry-run` が G1 の第17版の表示を出す | Mac の生出力 |
| M6: cxsa で起動した設計担当が依頼を受け、K12 の命令で role_gate が止める | PO の操作と merge-gate.jsonl の行。K12 の○×のとおり |

### 27-6. 戻し方

- models.env を前の2行に戻す PR を作り、install.sh を流す。または `bash tools/codex-cli/install.sh --restore <退避フォルダ名>`。

## 28. 第18版: Codex 単体の止まり3件と見張りの不具合2件を直す（2027-01-01）

### 28-1. 起きたこと（観測事実）

Codex 単体（cxsa）で PR 6101 を作って合流するまで（2026-12-31 06:10Z〜16:26Z）に、命令が失敗・拒否された所は18件あった。記録は次の Codex の会話の記録（Mac の `~/.codex/sessions/`）から Python で全件抜き出して読んだ。

- 設計担当: `2026/12/31/rollout-2026-12-31T15-09-10-01a2cab7-75b1-7251-b01c-e5e0cd7b39c6.jsonl`
- 審査役: `2027/01/01/rollout-2027-01-01T00-12-17-01a2cca8-…`（Hubble）、`rollout-2027-01-01T00-28-38-01a2ccb7-…`（Singer）ほか

PO に聞いて止まったのは3件。

| # | 時刻(UTC) | 原文 | 原因（事実） |
|---|---|---|---|
| S1 | 06:12:09 | gh pr create が「PR本文に「### 標準ワークフロー確認」セクションがありません」で止められた | PR 本文を `.github/PULL_REQUEST_TEMPLATE.md` から作らなかった。指示（`tools/codex-cli/salesanchor-lead.md`）に雛形の決まりが無い |
| S2 | 07:48:03 | 「この会話の作業場所の外（/private/tmp/codex-design-review-fixes-pr-body.md）は書き換えられません。」 | 本文の下書きを作業場所の外に置こうとした。adapter.py の apply_patch の境界検査が正しく止めた。指示に「一時ファイルは作業場所の中」が無い |
| S3 | 08:35:18 | `fatal: Unable to create '…/salesanchor/.git/worktrees/release-codex-design-review-fixes/index.lock': Operation not permitted`（exit 128） | git の記録先（本店の `.git/worktrees/<名前>`）は囲いの書き込み先に入っていない（その回の turn_context の file_system_sandbox_policy で、書けるのは作業場所・/tmp・TMPDIR だけ）。`sandbox_permissions:"require_escalated"` を付けずに流した。15:09Z 以後、付けて流した commit・push・merge は全部成功した |

S1〜S3 は、指示 `tools/codex-cli/salesanchor-lead.md:15`「止められたら言い換えません。迂回しません。PO に1件だけ聞きます。」のとおりに止まった。見張りの文が直し方を示していても、指示がそれを「迂回」と区別していないため、PO に聞いた。

自分で直して進んだのは15件。うち2件は見張りの側の不具合・分かりにくさ。

| # | 時刻(UTC) | 原文 | 原因（事実） |
|---|---|---|---|
| B1 | 15:15:56（審査役 Hubble） | `PR command contains invalid quoting` | **見張りの不具合**。命令は python3 の heredoc で、中の Python の文字列に `\'` があった。PR の命令ではない。adapter.py は Bash の命令を全部 `extract_pr_body`（`tools/codex-cli/adapter.py:612`）に通し、その中の `tokenize_single_command`（`tools/codex-cli/adapter.py:553-565`、shlex posix・punctuation_chars=";&|<>"）が区切れずに ValueError を出し、`Denied("PR command contains invalid quoting.")`（`tools/codex-cli/adapter.py:564`）で止めた。同じ命令を adapter の関数だけに通して同じ文で止まるのを再現した。`ls -la`・`python3 -c 'print(1)'`・`echo 'it'\''s'` は通った。Mac に取り付け済みの ~/.codex/salesanchor/adapter.py は origin/main の `tools/codex-cli/adapter.py` と diff 0 |
| B2 | 15:31:23（審査役 Singer） | `[Errno 2] No such file or directory: '/Users/tanizawashingo/worktrees/salesanchor/release-codex-design-fixes'` | 審査役が workdir を打ち間違えた（正しくは release-codex-design-review-fixes）。`require_absolute_directory`（`tools/codex-cli/adapter.py:110-115`）の `Path(value).resolve(strict=True)`（同 113行）が FileNotFoundError を出し、`main` の `except (… OSError …)`（同 803行）が生の文のまま断りにした。止めたことは正しい。文が分かりにくい |
| R1 | 07:47:33・15:10:04・15:10:41 | 「宣言外のファイルから行を削除しています」・validate-pr-body.sh exit 1「design.md → 「削除するファイル:」に追記」 | 本文の「削除するファイル:」欄は「行を消したファイル」のこと（ファイルごとの削除ではない）を読み違えた。1回目は本文のファイルを消す誤った直しをし、15:10:41 に欄へ design.md を書いて通った |
| R2 | 15:41:36 | 「宣言外のファイルを変更しています」 | review-opus.md を「触るファイル」欄に書いていなかった。足して通った |
| R3 | 15:18:02 | check-before-submit exit 2「commit していない変更があります」＋ `.git/check-before-submit.log: Operation not permitted` | commit の前に流した。S3 と同じ囲いで本店の .git に書けなかった。require_escalated で commit したあと流し直して合格 |
| R4 | 16:10:06 | gh pr checks exit 1（4件 fail、BEHIND） | PR の土台が古かった。require_escalated で `git merge origin/main` をし、差分が3ファイルに戻ったのを確かめ、push の時の検査 exit 0 のあと再審査 |
| R5 | 16:12:31 | `collab spawn failed: agent thread limit reached` | 終わった審査役の会話を閉じずに残していた。close_agent で5つ閉じて起こし直した |
| R6 | 15:16:52・15:17:02・15:30:47 | `git grep -E "…\|…"` が0件 exit 1 | 設計書 K9 の命令の誤り（-E の中の `\|` は文字の「|」）。`-e … -e …` に直した（§27-5 M2 は直した形） |
| R7 | 07:46:31・07:47:06・15:22:50 | apply_patch の同じファイルの Delete と Add・recon 行の形・rg の無いファイル | その場の打ち間違い。直して続けた |

ほかに、合流の前の「確認済み」のコメントが PR 6101 に無い（`gh pr view 6101 --json comments` で確かめた）。`docs/specs/branch-operations/README.md:89`「マージ前に「確認済み：〇〇」コメントを残すこと」に当たる決まりが（CLAUDE.md・AGENTS.md には無い。`git grep -n "確認済み："` で確かめた）、指示にも role_gate にも無い（`tools/codex-cli/role_gate.py:574-607` の `check_form1` は HEAD・審査役の記録・CI だけを見る）。

【未確認】06:10:43Z の1回目の commit は require_escalated なしで exit 0、08:35:16Z の2回目は同じ形で exit 128 だった。2回の turn_context の設定は回の番号以外すべて同じで、実行の記録もどちらも source=unified_exec_startup。Codex の動作記録（`~/.codex/logs_2.sqlite`）にその秒の行が無い。1回目が通った理由は確かめられなかった。下の D2 で「最初から require_escalated」と決めれば、どちらの場合も S3 は起きない。

### 28-2. 決めたこと（直す7つ）

- D1（S1・R1・R2 の型）指示: PR 本文は `.github/PULL_REQUEST_TEMPLATE.md` を写して作る。「触るファイル:」「削除するファイル:」（行を消したファイルも書く）欄は `git diff origin/main...HEAD --name-only` と `--numstat` から全部書く。見張りが欄の名前・足すファイル名を示して止めたときは、PO に聞かずに示されたとおり直して流し直す。
- D2（S3・R3 の型）指示: 自分の作業場所での `git add`・`git commit`・`git merge`・`git push`・`git fetch` と、check-before-submit・pre-push の台本は、最初から `sandbox_permissions:"require_escalated"` と justification「作業場所の変更を git に記録するため」で流す。ほかの命令には付けない。`git push --force`・`--force-with-lease`・`--delete`・`git reset --hard` は対象外で、流さずに PO に聞く（`docs/handoff/go-record-transcription/codex-delegation.md:29` の例外＝CLAUDE.md「不可逆操作は必ず PO 確認」）。
- D3（S2 の型）指示: 本文の下書きなどの一時ファイルは `<作業場所>/.claude-pipeline/codex-tmp/` に置く。設計担当が書けるのは `docs/` と `.claude-pipeline/` の下だけ（`tools/codex-cli/role_gate.py:719-724`）で、`.claude-pipeline/*` は `.gitignore:68` で commit に入らない。作業場所の外（/tmp・/private/tmp）にも、`.codex-tmp/` のような作業場所の上の階の名前にも置かない。
- D4（6101 の抜け）指示と role_gate: 合流の前に `gh pr comment <番号> --repo shingo-ops/salesanchor --body-file <作業場所の中のファイル>` で「確認済み：」で始まり、審査した40桁の HEAD の sha を含むコメントを書く。role_gate の `check_form1` は、CI の確かめの後に、`gh pr view <番号> --repo shingo-ops/salesanchor --json comments` を読み、本文が「確認済み：」で始まり今の HEAD の40桁の sha を含むコメントが1つも無ければ「role_gate: PR #N に今の HEAD の「確認済み：」のコメントがないため止めます。」で止める。gh が読めないときも止める（閉じる側に倒す）。コメントの本文は D3 の置き場に作る。gh の呼び方は既存の `gate.gh_view`（`scripts/agent-hooks/review-gate/gate.py:448`〜、`gh_path()` で `REVIEW_GATE_GH` を見る・timeout=60）と同じ形にし、role_gate.py の中に関数を足す（gate.py は触らない）。試験の偽の gh（`tools/codex-cli/tests/test_role_gate.py:27-46`）は、今は `pr view` で `--json` の中身を見ず headRefOid だけを返す。このため、`pr view` で引数に `comments` を含む `--json` を受けたときの枝を、今の `pr view` の枝（同:37-42）より前に足す。この枝は、環境の値 `FAKE_COMMENTS_FAIL` があれば `exit 1` する。`FAKE_COMMENTS_JSON` があればそれを返す。どちらも無ければ、`$FAKE_HEAD_FILE` の中身（今の HEAD）から `{"comments":[{"body":"確認済み：<$FAKE_HEAD_FILE の中身>"}]}` を作って返す。gh が読めないときの止める文は「role_gate: PR #N のコメントを gh で読めないため止めます（再実行してください）。」にする。こうすると、形1を通す既存の試験と `test_corpus_pass`（同:626-629、見本の pass 121件）はそのまま通る。
- D5（R5 の型）指示: 審査役から VERDICT を受け取ったら、その会話を close_agent で閉じる。
- D6（B1）adapter.py: 次の3つで作る。
  - (a) 新しい例外 `class UnsplittableCommand(Denied)` を足す。`tokenize_single_command`（`tools/codex-cli/adapter.py:553-565`）の564行だけを `raise UnsplittableCommand("PR command contains invalid quoting.") from exc` に変える。先頭 cd の断り（同:556 `Denied("PR command has an unsupported leading cd.")`）は `Denied` のまま変えない。
  - (b) `extract_pr_body`（同:612）は `tokenize_single_command` の呼び出しを `try: … except UnsplittableCommand:` で囲み、受けるのはこの例外だけにする（`Denied` をまとめて受けない）。受けたときは、命令の文字から先に「`\` と改行」の組（`\\\n`）を全部消し、次に `'`・`"`・`\` を除き、小文字にした文を作る。この文に、語 `gh`（前後が英数字・`_`・`-`・`.` でない）も `gh-pr-create-safe` も無ければ、止めずに `None`（PR の命令ではない）を返す。どちらかがあれば、受けた例外をそのまま上げ直す（今までどおり「PR command contains invalid quoting.」で止まる）。
  - (c) 「`\` と改行」で語を割る形（例: `g\` 改行 `h pr create --body x`）は、bash が `gh` に戻すのに、shlex は `\` だけを消して改行を残し `g\nh` の1語にする（前からある抜け。2027-01-01 Mac の python3 で実測: `g\`改行`h pr create --body x` → `['g\nh','pr','create','--body','x']`）。このため、`tokenize_single_command` の中で shlex に渡す前に、関数 `join_line_continuations(text)` を通す。この関数は bash の行の続きと同じ所だけを消す: 文を1字ずつ読み、今いる所を「外」「単引用符の中」「二重引用符の中」の3つで追う。外で `'` が来たら単引用符の中に入り、次の `'` で外に戻る。外で `"` が来たら二重引用符の中に入り、二重引用符の中で `\` と組にならない `"` が来たら外に戻る。二重引用符の中の `'` はただの字として読む（`"it's a\`改行`b"` は単引用符の始まりにしない）。単引用符の中では何も消さず、`\` も組にしない（実測: `'a\`改行`b'` は shlex でも `a\`改行`b` のまま残り、bash も同じ）。外と二重引用符の中で `\` が来たら、次の字と組にして読み進める（`\"` も組にするので二重引用符は閉じない）。次の字が改行なら2字とも消し、改行でなければ2字とも残す（`\\` の後の改行は、`\\` が組になるため消さない。実測: `x\\`改行 → `x\`）。単引用符が閉じないなど区切れない文は、そのまま返して shlex に任せる（(a) の例外になる）。全部を一律に消すことはしない（単引用符の中の本文が、検査で見る物と送る物でずれるため）。
  - (c) の結果、今は止まっている `gh pr create \`改行`--body x`（今は `\n--body` の1語になり「PR creation requires one literal --body-file or --body value.」で止まる）は、本文 `x` の検査に回るようになる。本文は検査されるので抜けではない。また、今は区切りで語が崩れて検査を受けずに通っている物（例: `gh pr edit 1 \`改行`--body x`・`gh \`改行`pr create …`）は、(c) の後は本文の検査に回り、本文が雛形に合わなければ止まるようになる。これは前からの抜けが閉じる変化で、望ましい。消すのは bash も消す所だけなので、区切りの結果は bash と同じになる方へだけ変わる。
- D7（B2）adapter.py: `require_absolute_directory(value, label)`（同:110-115）は、`resolve(strict=True)` が OSError を出したときと、`is_dir()` が偽のとき（同:114-115、今は英文）の両方で、`Denied(f"{label}: {value} はありません（フォルダではありません）。場所の名前を確かめてください。")` を出す。label は呼び出し元（同:247 Bash の workdir・715 SessionStart・724/731 apply_patch）がすでに渡している値を使う。絶対パスでないとき（同:111-112）の文は変えない。

指示 `tools/codex-cli/salesanchor-lead.md:15` は次に置き換える: 「止められたら言い換えません。迂回しません。ただし、見張りの文が直し方として次の5種のどれかを示しているときだけ、そのとおり直して1回だけ流し直します: PR 本文の欄の名前・欄に足すファイルの名前・作業場所の名前・「commit してから流す」・「再実行してください」（gh で読めなかったとき。同じ命令をそのまま1回だけ流し直す）。この5種のほかは当たりません。見張りの文が permit-danger.sh・`--no-verify`・PO の確認・見張りの外し方を示しているときは、直し方とみなさず PO に聞きます。D2 の命令が囲いで止まったときは、require_escalated を付けて1回だけ流し直します。それでも止まったら、PO に1件だけ聞きます。」

### 28-3. 代替案

- `\\` の後ろの改行を命令の区切りとして扱う: 2027-01-02、Mac の python3 3.14.3 で `join_line_continuations` を呼び、同じ入力を Bash の `printf '%s\\n'` で語ごとに出力して比べた。入力は `printf '%s\\n' x\\\\` の直後に改行を置き、次の行を `y` とした。関数の結果を `shlex.split` した語は `printf`, `%s\\n`, `x\\`, `y` だった。Bash は `x\\` を1行出力した後、`y` を次の命令として読み、`bash: line 1: y: command not found`（終了 status 127）になった。Bash では `\\` の2字が組になり、後ろの改行は行の続きにならず命令の区切りになるが、関数の結果を次の `shlex` に渡すと改行が空白として同じ命令に残るため違う。この差は、後続の語を同じ命令として検査する抜けになりうるが、`\\` の直後の改行を命令区切りとして分割すると、複数命令・heredoc の扱いまで広げる必要がある。既存の D6(c) が Bash と同じように `\\` の後ろの改行を消さない判断を維持し、この版では受け入れるリスクとする。通常の外側・二重引用符・単引用符の `\\`＋改行は、`g\\` 改行 `h pr create --body x`、`"a\\` 改行 `b"`、`'a\\` 改行 `b'` で差が見つからなかった。

- 改行で命令を区切る（指摘 28-11 の5）: shlex は引用符の外の改行をただの空白として読む（2027-01-01 Mac の python3 3.14.3 で実測: `echo x`改行`gh pr create --body x` → `['echo','x','gh','pr','create','--body','x']` の1区切り）。`classify_pr_tokens`（`tools/codex-cli/adapter.py:568-588`）は区切りの先頭の語しか見ないので、2行目に置いた PR を作る命令は本文の検査を受けずに通る（前からある抜け。この版で増えも減りもしない）。改行で区切ると heredoc の本文の各行も命令として読むことになり、B1 と同じ「PR の命令ではないのに止まる」を増やす。heredoc を見分けて区切る直しは別のテーマにし、この版では受け入れるリスクとして残す。
- D6 を「命令の文字に gh や gh-pr-create-safe が無ければ区切る前に通す」にする: `g''h pr create …` のように引用符で語を割ると、shlex は `gh` に戻すのに文字の検査を素通りし、本文の検査を抜けられる。採らない。D6 は「区切れたときは今までどおり」「区切れないときだけ、引用符と `\` を除いた文で語を探す」ので、この抜け道を新たに作らない。ただし、`$'\x67\x68' pr create …`（ANSI-C の引用で gh を符号にする）や、変数で gh を組み立てる形は、区切れる側でも区切れない側でも語 gh が見えず、前から本文の検査を受けずに通る。D6 はこれを閉じない（前からある抜けで、この直しで増えも減りもしない）。閉じるには「`$'` や変数を含む命令を全部止める」ことになり、PR と関係の無い命令を広く止めるため、この版では受け入れるリスクとして残す。
- D2 を囲いの書き込み先に本店の `.git/worktrees` を足す設定にする: 本店の .git 全体（ほかの作業場所の記録を含む）を書けるようにすることになる。Codex の設定でこの1か所だけを足せるかは確かめていない。採らない。
- D4 を指示だけにする: PR 6101 は決まり（CLAUDE.md）があっても抜けた。no_repeat_mistake_rule（同じ種類のミスは機械の見張りまで作る）に合わない。採らない。

### 28-4. リスクと対処

- D6 の後も「PR command contains invalid quoting.」で止まるのは、引用符と `\` を除くと語 gh か gh-pr-create-safe が出てくる命令だけになる（D6 (b)）。こうした命令は PR を作る命令の形かもしれないので、止まったままにする → 受け入れる（閉じる側）。止まったら、指示の今の15行目（置き換えた後の文）どおり、言い換えず PO に1件だけ聞く。台本のファイルに書いて `bash <台本>` で流す許しは置かない（審査5回目の指摘1）。台本にすると、adapter.py の本文の検査（`tools/codex-cli/adapter.py:765`）も、role_gate の見張りの語・GH_REPO・eval・合流の道の名前の検査（`tools/codex-cli/role_gate.py:625-645`、命令の文字だけを見る）も、台本の中身を見ない。止まった命令は、生の文字に gh が無くても `g''h pr create …` のように引用符で語を割った PR を作る命令でありうる（28-5-2 の1）。このため、生の文字で gh の有無を見て許す形にしても、抜け道になる。28-1 の18件のうち、この文で止まったのは B1 の1件だけ（28-1 の表）。B1 の型（gh の語が無い heredoc）は D6 で止まらなくなる。この文での止まりが実機で何件残るかは K7 で数える。
  - これに合わせて、指示の5（`tools/codex-cli/salesanchor-lead.md:13`）の「名前を替えられないときは台本のファイルに書いてから流します。」の1文を消す。理由は、変数の名前を `pr` 以外に替えれば済むことと、語 pr と語 merge の並びを台本に入れる道を残さないこと。指示の2（同:7）の「台本は generator に頼みます」は変えない（設計担当が自分で台本を書いて流す例外を作らない）。
  - 前からある抜け: 設計担当が書ける場所を `docs/` と `.claude-pipeline/` に限る検査は、apply_patch の見張り `decide_patch` の中にしかない（`tools/codex-cli/role_gate.py:718-724`。`is_lead(` を呼ぶのはこの1か所だけと grep で確かめた）。このため、設計担当は Bash の heredoc やリダイレクトでも、cxsa の書ける場所（作業場所・/tmp・TMPDIR）にファイルを書ける（指示の5の heredoc の使い方。`tools/codex-cli/salesanchor-lead.md:13`）。書いたファイルを `bash <ファイル>` で流すと、中身は adapter.py と role_gate の文字の検査を受けない。generator が作ったファイルを設計担当が `bash` で流しても同じく検査を抜ける。この版はこの道を指示で使わせないだけで、機械では閉じない。閉じるには、ファイルを動かす命令（`bash <ファイル>`・`sh`・`source`・`.`・実行の印の付いたファイルの直接の呼び出し）を設計担当について全部止めることになり、check-before-submit などリポジトリの台本（D2）も止める範囲に入る。止める範囲が広いので別のテーマにする（受け入れるリスク。審査6回目の指摘1）。
- D4 で、gh の答えが遅いと合流が止まる → role_gate の gh の呼び出しに既存と同じ待ち時間の上限を付け、超えたら止める（閉じる側）。止める文に「再実行してください」とあるので、置き換えた15行目の5種目に当たり、PO に聞かずに1回だけ流し直す。2回目も止まったら PO に1件だけ聞く。
- D2 の require_escalated は auto_review の判定を通る。判定が断ったら → 言い換えず PO に1件だけ聞く（28-2 の置き換えた15行目のとおり）。
- 指示の変更は Codex の振る舞いの変更で、試験では確かめきれない → K5〜K7 の実機の確かめで見る。

### 28-5. 受入条件（第18版の分）

| 基準 | 検証方法 |
|---|---|
| K1: B1 の命令（28-1 の原文のまま）を adapter に通すと断りが出ない | 試験 `tools/codex-cli/tests/test_adapter_messages.py` に原文の命令を入れ、`adapter.extract_pr_body(原文, 作業場所)` が例外を出さずに None を返す。`process_event` の Bash の道も見る: `test_k16_bash_path_calls_cw_guard_and_denies`（同:56-73）と同じ形で `AdapterConfig` を作るが、cw の欄には `pass` の1行だけの quiet_cw.py（試験の中で作る一時ファイル）を渡す（K16 の cw.py は止める答えを返すので、そのまま写すと None にならない。cw の見張りは `sys.executable` で動く（`tools/codex-cli/adapter.py:761`）ので、`#!/bin/bash` の quiet.sh（試験の中で作る一時ファイル）を渡すと python の SyntaxError で終わり、`run_guard`（同:428-462）の0でない終わりの枝で Denied になる）。worktree_only と worktree_access の欄は K16 と同じ quiet.sh（`bash` で動く。同:759-760）。B1 の原文は 28-5-3。`ensure_started_and_claimed` は K16 と同じく差し替え、`process_event` が例外を出さずに None を返すことを確かめる。クラウドで `python3 -m pytest -q tools/codex-cli/tests` |
| K2: 下の 28-5-2 の13個が、表の「呼ぶ物」で「期待」のとおりになる | `tools/codex-cli/tests/test_adapter_messages.py` に13個足す |
| K3: 無い場所を workdir にした Bash は「Bash working directory: <場所> はありません（フォルダではありません）。場所の名前を確かめてください。」で止まる。ファイルを workdir にしたとき（is_dir が偽）も同じ文で止まる | 試験に2つ足す |
| K4: role_gate の形1は、(ア) 「確認済み：」のコメントが1つも無いと止め、(イ) 古い HEAD の「確認済み：」だけのときも止め、(ウ) コメントを読む gh だけが失敗したときも止め、(エ) 今の HEAD の物があると今までどおり通す。(ア)(イ) の止める文はどちらも「role_gate: PR #N に今の HEAD の「確認済み：」のコメントがないため止めます。」、(ウ) は「role_gate: PR #N のコメントを gh で読めないため止めます（再実行してください）。」（`FAKE_GH_FAIL` は使わない。先に HEAD を読む所で止まり、コメントの道を通らないため） | `tools/codex-cli/tests/test_role_gate.py` に4つ足す（(ア)(イ) は `FAKE_COMMENTS_JSON` で答えを変え、(ウ) は `FAKE_COMMENTS_FAIL` で起こし、(エ) は既定の答え。止まる3つの場面は、それぞれ上の止める文と全文が一致することを照らす）。クラウドで `python3 -m pytest -q tools/codex-cli/tests` を流し、失敗0件（流れた件数は生出力の最後の行で記録する。def の数54とは違う） |
| K5: 指示に D1〜D5 と置き換えた15行目がある | 1語ずつ `git grep -c -F -e '<語>' -- tools/codex-cli/salesanchor-lead.md` で数える（`-F` で `.` などを字のまま読む。0件のときは何も出ずに終わりの番号1で終わるので、それを0件と読む。審査6回目の指摘4）。次の6語が `tools/codex-cli/salesanchor-lead.md` に各1件以上: D1 `.github/PULL_REQUEST_TEMPLATE.md`・D2 `require_escalated`・D3 `.claude-pipeline/codex-tmp/`・D4 `確認済み：`・D5 `close_agent`・15行目 `この5種のほかは当たりません`。1つでも0件なら×。また、次の3語が0件であること（1件でもあれば×）: 消した文 `名前を替えられないときは台本`・置かない例外 `1回きりの台本`・置かない許し `bash <その台本>` |
| K6: 合流後、Mac の install.sh → `--check` が差分0件 | Mac の生出力 |
| K7: cxsa で起動した設計担当で、文書だけの小さな PR を1つ作って合流するまでに、PO に聞いた回数が0回・S1〜S3 と同じ文の失敗が0件・確認済みのコメントがある | 数え方は下の 28-5-1。PR の確認済みのコメントは `gh pr view <番号> --json comments` で見る |

#### 28-5-1. K7 の数え方

その回の設計担当の会話の記録（`~/.codex/sessions/<年>/<月>/<日>/rollout-*.jsonl`、起動時刻で1つに決める）を、Opus が Mac の Bash で Python の1回きりの読み取りで数える（台本はリポジトリに置かない。結果の生出力を `~/CC報告ファイル/` に残す）。

- 行は JSON。`type` が `response_item` で `payload.type` が `function_call_output` または `custom_tool_call_output` の行の `payload.output` を「命令の結果」とする（28-1 の記録では、この2種が316件あった）。
- S1 と同じ: 結果に `標準ワークフロー確認` を含む行の数。
- S2 と同じ: 結果に `作業場所の外` を含む行の数。
- S3 と同じ: 結果に `index.lock` と `Operation not permitted` の両方を含む行の数。
- PO に聞いた回数: `type` が `event_msg` で `payload.type` が `task_complete` の行のうち、合流の命令の結果より前にある行の数（会話の回が終わって PO の返事を待った回）。PO の最初の依頼の回は数えない。
- 3つの数がすべて0、PO に聞いた回数が0、確認済みのコメントが1件以上なら○。

#### 28-5-2. K2 の13個

`\n` は改行の1字、`\` は逆斜線の1字。「区切り」は `adapter.tokenize_single_command`、「本文」は `adapter.extract_pr_body(命令, 作業場所)`、「関数」は `adapter.join_line_continuations`。

| # | 呼ぶ物 | 入れる文 | 期待 |
|---|---|---|---|
| 1 | 本文 | `g''h pr create --body x '` | `UnsplittableCommand`（文は「PR command contains invalid quoting.」） |
| 2 | 本文 | `gh pr create --body-file a.md '` | 1と同じ |
| 3 | 本文 | `g''h pr create --body x` | `PrBody("x", "inline")` |
| 4 | 本文 | `g\` + `\n` + `h pr create --body x` | `PrBody("x", "inline")` |
| 5 | 区切り | `cd $HOME && gh pr create --body x` | `Denied`（文は「PR command has an unsupported leading cd.」）。`process_event` では先に adapter.py:251-254 の「Bash leading cd could not be resolved safely.」が出る（`cd $HOME` は LEADING_CD（同:31-34）に合わないので 254 の断り。審査6回目の指摘3）ので、ここでは区切りを直接呼ぶ |
| 6 | 本文 | `echo 'a` （閉じない単引用符・gh の語なし） | None |
| 7 | 関数 | `g\` + `\n` + `h` | `gh` |
| 8 | 関数 | `'a\` + `\n` + `b'` | 入れた文のまま |
| 9 | 関数 | `"a\` + `\n` + `b"` | `"ab"` |
| 10 | 関数 | `x\\` + `\n` | 入れた文のまま |
| 11 | 関数 | `"it's a\` + `\n` + `b"` | `"it's ab"` |
| 12 | 本文 | `gh pr create \` + `\n` + `--body x` | `PrBody("x", "inline")` |
| 13 | 本文 | `gh pr edit 1 \` + `\n` + `--body x` | `PrBody("x", "inline")` |

#### 28-5-3. K1 に使う B1 の原文

28-1 の審査役 Hubble の記録（2026-12-31T15:15:54.524Z の命令。結果は 15:15:56.525Z の「PR command contains invalid quoting」）から、2027-01-01 に Opus が Mac の Python で取り出した。命令は Codex の記録では JavaScript の文字列 `cmd: "…"` の中にあり、その逆斜線の書き方を解いた後の中身が次の12行（最後に改行なし）。全部 ASCII の字。

```text
python3 - <<'PY'
try:
    import markdown
except Exception as exc:
    print(f'markdown module unavailable: {exc}')
else:
    source = '| x | y |\n|---|---|\n| `git grep -E \'terra\\|reserve\'` | z |\n'
    print(markdown.markdown(source, extensions=['tables']))
PY
command -v pandoc || true
command -v cmark || true
command -v markdown || true
```

同じ Mac の python3 3.14.3 で、この文を adapter と同じ設定の shlex（posix・`punctuation_chars=";&|<>"`・`whitespace_split`・`commenters=""`）に通すと `ValueError: No closing quotation` になる。D6 (b) と同じ手順（`\` と改行の組を消し、`'`・`"`・`\` を除き小文字に）で作った文には、語 gh も `gh-pr-create-safe` も無い。このため D6 の後は None になる。7行目の逆斜線の字（`\n`・`\'`・`\\|`）は Python の文字列の中の字として書かれた物で、試験の Python の文字列に入れるときは逆斜線を2つずつに書くか、生の文字列にして、上の12行と1字も違わないようにする。

### 28-6. 触るファイルと触らない範囲

- 触る: `tools/codex-cli/salesanchor-lead.md`・`tools/codex-cli/adapter.py`・`tools/codex-cli/role_gate.py`・`tools/codex-cli/tests/test_adapter_messages.py`・`tools/codex-cli/tests/test_role_gate.py`・この設計書。
- 触らない: Claude 側の見張り（`~/.claude/scripts/` の下・review-gate）・install.sh・models.env・cxastrago.zsh・本番。

### 28-7. 戻し方

- この PR を戻す PR を作り、Mac で install.sh を流す。または `bash tools/codex-cli/install.sh --restore <退避フォルダ名>`。

### 28-8. 審査1回目（§28 の初版 62d2f24fd）の指摘と直し

クラウドの審査役（Opus・読むだけ）が REVISE 相当で返した（指摘3を出す手順が PR の命令の見張りに止められ、BLOCKED で終わった。指摘3の中身は最後の文で示された）。設計担当が指摘ごとに実物で照らし、全部採った。

| # | 指摘（要点） | 照らした実物 | 直した所 |
|---|---|---|---|
| 1 | D3 の `.codex-tmp/` は設計担当が書けない | role_gate.py:719-724・.gitignore:68 | D3 を `.claude-pipeline/codex-tmp/` に |
| 2 | 偽の gh が `--json comments` に答えず、既存の形1の試験と test_corpus_pass が落ちる。54件は def の数 | tests/test_role_gate.py:27-46 | D4 に偽の gh の枝と既定の答え・K4 を pytest 全件に |
| 3 | 「台本にして流す」は PR の命令を入れると本文の検査を抜ける | adapter.py:568-588（`bash <台本>` は中身を見ない） | 28-4 で台本にしてよい命令を限った |
| 4 | `\` と改行で gh を割ると抜ける（区切れたときの道にもある） | shlex の動き | D6 (b)(c)・K2 |
| 5 | `Denied` をまとめて受けると先頭 cd の断りまで緩む | adapter.py:553-556 | D6 (a)(b) 専用の例外 |
| 6 | 確認済みのコメントの決まりの出所の誤り | `git grep -n "確認済み："` は docs/specs/branch-operations/README.md:89 だけ | 28-1 |
| 7 | 15行目の4種が例か全部か読めない | salesanchor-lead.md:15 | 15行目の置き換えの文 |
| 8 | D2 に force・delete が入って読める | codex-delegation.md:29 | D2 |
| 9 | K5 に○×の線が無い・K7 の台本がリポジトリに無い | — | K5 の6語・28-5-1 |
| 10 | D7 の文が SessionStart・apply_patch でも「workdir」と言う・is_dir 失敗は英文のまま | adapter.py:110-115・247・715・724・731（審査5回目の指摘3で 723・730 を直した） | D7・K3 |

【未確認】B1 の元の命令は Mac の会話の記録にしか無く、審査役は K1 を確かめていない。実装の係には、Opus が記録から写した原文を試験の文字としてカードで渡す。（2027-01-01 追記: 原文は 28-5-3 に写した。語 gh が無いことも確かめた。）

### 28-9. 審査2回目（3b4a4e1dd）の指摘と直し

クラウドの審査役が、shlex の動きを確かめる命令を見張りに止められ BLOCKED で終わった（(2) D6 (a)(b) は実物と合うと確かめ済み、(1)(3)(4)(5) は未照合）。止まる前に指摘を1件出した。設計担当が Mac の python3 で実測し、採った。

| # | 指摘（要点） | 照らした実物 | 直した所 |
|---|---|---|---|
| 1 | D6 (c) の「`\` と改行を全部消す」は単引用符の中まで消し、検査で見る本文と送る本文がずれる。`\\` の後の改行も意味が変わる | Mac の python3 で shlex を4つの例で実測（単引用符の中は残る・`\\`改行 は `x\`） | D6 (c) を bash と同じ所だけ消す関数に・K2 に4つの例と本文の1つ |

審査の3回目では、(1)(3)(4)(5) と直した D6 (c) を見る。確かめの命令に PR を作る命令の語を入れない（今回の止まりの原因）。

### 28-10. 審査3回目（ac7a9edab）の指摘と直し

審査役は止まらずに終わった。28-8 の10件は本文と実物で合っていると確かめた。指摘6件を、設計担当が実物と照らして全部採った（最後の判定の行は記録が途中で切れて読めていない。指摘の中身は読めた所まで）。

| # | 指摘（要点） | 照らした実物 | 直した所 |
|---|---|---|---|
| 1 | `join_line_continuations` が二重引用符の中を追わないと、`"it's a\`改行`b"` の `'` を単引用符の始まりと読み、続きを消さなくなる | 28-2 の D6 (c) の本文 | D6 (c) を3つの状態で追う形に・28-5-2 の11 |
| 2 | 「今通っている命令で新たに止まる物は無い」は誤り。`gh pr edit 1 \`改行`--body x` などは今は検査を受けずに通り、直した後は検査に回る | adapter.py:553-565 の区切りと 765行の呼び出し | D6 (c) の文を「前からの抜けが閉じる」に・28-5-2 の13 |
| 3 | `$'\x67\x68'` などで gh を符号にすると語 gh が見えず、前から検査を抜ける。「抜け道を作らない」は言い過ぎ | adapter.py:31-34・553-565 | 28-3 に前からある抜けとして書き、受け入れるリスクにした |
| 4 | K4 の gh の失敗を `FAKE_GH_FAIL` で起こすと、先に HEAD を読む所（role_gate.py:576-578）で止まり、コメントを読む道を通らない | test_role_gate.py:27-46・role_gate.py:574-607 | D4 の偽 gh に `FAKE_COMMENTS_FAIL` と既定の答えの作り方を書いた・K4 |
| 5 | 指示の5の「名前を替えられないときは台本のファイルに書いてから流します」と指示の2の「台本は generator に頼みます」が、28-4 の1回きりの台本と食い違う | salesanchor-lead.md:7・13 | 28-4 に2か所の直しを書いた・K5 の語（この直しの台本の許しは、審査5回目の指摘1で消した。28-12） |
| 6 | K1 の「K16 と同じ差し替え」をそのまま写すと、K16 の cw は止める答えを返すので None にならない | test_adapter_messages.py:56-73・adapter.py:240-262 | K1 の本文に、cw にも quiet.sh を渡すと書いた。K2 の13個を 28-5-2 の表にした（5番は process_event では adapter.py:251-254 の断りが先に出るので区切りを直接呼ぶ。行番号は審査6回目の指摘3で直した） |

審査の4回目では、28-10 の直しと、記録が切れて読めなかった3回目の残りの指摘があればそれを見る。

### 28-11. 審査4回目（18464c0b1）の指摘と直し

審査役は止まらずに終わり、REVISE を返した。28-10 の1〜5は本文に入っている、D6 (c) の3つの状態の追い方は bash の行の続きと合う、28-5-2 の13個の期待は今のコードに D6 (a)(b)(c) を入れた結果と全部合う、D4 の偽 gh の既定の答えで既存の形1の試験と `test_corpus_pass` は通る、と確かめた。指摘6件を、設計担当が実物と照らして全部採った。

| # | 指摘（要点） | 照らした実物 | 直した所 |
|---|---|---|---|
| 1 | 28-4 の「台本にして流してよい」が止めた見張りを限っておらず、CW08 の `--no-verify` などほかの止まりも台本で抜けられる | adapter.py:759-765（3つの見張りの後に本文の検査）・428-462 | 28-4 を「止まった文が `PR command contains invalid quoting.` のときだけ・命令は変えない」に限った・K5 にその文（この台本の許しそのものを、審査5回目の指摘1で消した。28-12） |
| 2 | K1 の cw に quiet.sh を渡すと、cw は `sys.executable` で動くので SyntaxError で Denied になる | adapter.py:761・tests/test_adapter_messages.py:56-73 | K1 の cw を `pass` だけの quiet_cw.py に |
| 3 | 15行目の「4種のほかは当たりません」と、D4 と既存の HEAD の止める文の「再実行してください」（role_gate.py:578）が食い違う | role_gate.py:578・28-4 | 15行目を5種にし「再実行してください」を5種目に・28-4 の D4 の項・K5 の語を「この5種」に |
| 4 | K4 の「止まる4つの場面」は、止まる3つと通る1つの誤り。(ア)(イ) は同じ止める文 | 28-2 の D4 | K4 を (ア)〜(エ) に書き分け、止める文を全文で書いた |
| 5 | shlex は改行をただの空白として読むので、2行目に置いた PR を作る命令は本文の検査を抜ける（未確認とされた） | Mac の python3 3.14.3 で実測（`echo x`改行`gh pr create --body x` が1区切り）・adapter.py:568-588 | 28-3 に前からある抜けとして書き、heredoc の行を命令と読む誤りが増えるため別テーマにした |
| 6 | B1 の原文に語 gh があると K1 は None にならない（未確認とされた） | Mac の Codex の記録（Hubble・15:15:54.524Z の命令）を Python で取り出した | 28-5-3 に原文の12行を写し、語 gh が無いこと・shlex が区切れないことを書いた |

審査の5回目では、28-11 の直しを見る。

### 28-12. 審査5回目（1cf476952）の指摘と直し

審査役は止まらずに終わり、REVISE を返した。28-11 の6件は本文に入り、行番号は1か所を除き実物と合う、と確かめた。15行目の5種目「再実行してください」は、同じ命令を1回流し直すだけで検査が変わらないので迂回にならない、とも確かめた。K1 で process_event が None を返す筋もコードで通る。K4・K5 は○×が付く。指摘3件を、設計担当が実物と照らして全部採った。

| # | 指摘（要点） | 照らした実物 | 直した所 |
|---|---|---|---|
| 1 | D6 の後に invalid quoting で止まるのは、引用符を除くと gh の語が出る命令だけ。生の文字に gh が無いのは `g''h …` のように語を割った形で、台本にすると本文の検査と role_gate の語の検査を抜ける | adapter.py:564・568-588・765／role_gate.py:33-34・625-645（命令の文字だけを見る）／28-5-2 の1 | 28-4 の台本の許しと、指示の2の例外を消した。止まったら PO に1件聞く。設計担当が書いたファイルを動かす道は前からの抜けとして書いた。K5 は6語と0件の3語に |
| 2 | 「指示の5の後ろに足す」の場所が13行目とも15行目とも読める | salesanchor-lead.md:13・15 | 指摘1で足す文が無くなったので不要 |
| 3 | D7 と 28-8 の10が引く 723/730 は、実物では 724/731 | adapter.py:715・724・731（grep で確かめた） | D7 と 28-8 の10を直した |

審査の6回目では、28-12 の直しを見る。

### 28-13. 審査6回目（62428a907）の結果と直し

審査役は止まらずに終わり、APPROVE を返した。28-12 の3件は本文で実物どおりに直っている、と確かめた。直した 28-4 は新しい抜け道を作らず、D2・D3・置き換える15行目とも食い違わない、とも確かめた。K5 は○×が付く。「直すとよい」の指摘4件を、設計担当が実物と照らして全部採った。

| # | 指摘（要点） | 照らした実物 | 直した所 |
|---|---|---|---|
| 1 | 28-4 の3つ目の項は抜けを狭く書いている。書ける場所の制限は apply_patch の見張りの中だけで、Bash の heredoc なら作業場所や /tmp にも書ける。generator が作ったファイルも同じ | role_gate.py:697-724（`decide_patch`）・`is_lead(` は718の1か所だけ（grep）・salesanchor-lead.md:13 | 28-4 の3つ目の項を書き直し、閉じるときに止める範囲も書いた |
| 2 | 28-10 の5と 28-11 の1が、消した台本の許しを今も有効な直しのように書いている | design.md の 28-10・28-11 の表 | 両方の行に「審査5回目の指摘1で消した」と注を付けた |
| 3 | `cd $HOME` の断りは adapter.py:254 で出る。250-253 は誤り | adapter.py:31-34（LEADING_CD）・251-254 | 28-5-2 の5と 28-10 の6を 251-254 に直した |
| 4 | `git grep -c` は0件だと何も出さず終わりの番号1で終わる。`.` は正規表現として読まれる | K5 | 1語ずつ `-F` で数え、何も出ないときを0件と読む、と書いた |

設計は審査6回目で合格した。実装カードはこの版（28-2〜28-5 と 28-13 の直し）から作る。

## 29. 第19版: K7 の実機の試しで見つかった止まり2件と、数え方の誤りを直す（2027-01-02）

2027-01-02 PO「codexで動作確認をして問題がなく開発ができるか確認」で、cxsa（設計担当・gpt-reserve）に文書だけの小さな作業（§28-3 への書き足し）を頼み、28-5-1 で K7 を数えた。PO はその結果を受けて「1」（3点を直して同じ試しをもう一度）を選んだ。

### 29-1. 起きたこと（観測事実）

試しは対話の画面でなく `codex exec` で動かした（codex-cli 0.178.0 の `codex exec` には `--search` が無いため、`--search` だけを外して `--json -o <最後の返事のファイル>` を足す台本を `CXASTRAGO_CODEX_BIN` に入れた。起動指示・モデル・見張り・囲いは cxsa と同じ）。記録は Mac の `~/CC報告ファイル/codex-k7-*` と、次の会話の記録。

- 1回目（2027-01-01 18:04Z〜18:25Z）: `~/.codex/sessions/2027/01/02/rollout-2027-01-02T03-04-15-01a2d26c-7b44-7b33-bf73-dc3bf2127c57.jsonl`
- 2回目（18:28Z〜18:29Z）: `~/.codex/sessions/2027/01/02/rollout-2027-01-02T03-28-38-01a2d282-d023-7b91-a8cb-bf523b32b8d7.jsonl`

1回目は、PR を作り、審査役の `VERDICT: APPROVE on 456265bb33c6c22a2edf112905d991d538a42ec1` を受け、close_agent で閉じ、CI の fail 1件（nginx の runner で 443 の取り合い）を1回だけ流し直して pass にした。失敗した命令の結果は3件だった（29-5-1 の数え方。生出力 `~/CC報告ファイル/k7-count2-run12.txt`・`k7-count2-failed-rows.txt`）: 76行目は Codex 自身の apply_patch の文の食い違い（自分で直した）、114行目は check-before-submit の終わりの番号2「commit してから流してください」、224行目は PR 本文の見張りの「recon パスが記入されていません」。後の2件は §28 の5種に当たり、聞かずに直して通った。S1〜S3 は0件。

止まった所は次の2件。

| # | 時刻(UTC) | 原文 | 原因（事実） |
|---|---|---|---|
| T1 | 18:25 ごろ（1回目の最後） | 「CI の `deprecated 列の新規参照チェック` が長時間 `pending` のため、合流できませんでした。」 | 起動指示 `tools/codex-cli/salesanchor-lead.md` に、CI を待つ決まりが無い（語「CI」「待」「pending」は全37行に0件。Python で数えた）。起動指示の3行目で読む `docs/ai-agents/executor-checklist.md:17`「ブロッカーは回避せず停止して報告。」を当てて、待ちを止まりと読んだ（Codex の18:24ごろの言葉「変化がなければ規定どおりここで止めます」）。そのチェックの run 53178360391 は 18:10:07Z に作られ 18:27:01Z に success で終わった。同じチェックの直前8回の所要は 533〜847秒（9〜14分。`gh run list --workflow "Deprecated Columns Check" --limit 12` の生出力 ~/CC報告ファイル/codex-k7-deprecated-history.json） |
| T2 | 18:29:07（2回目の最初の命令） | `Command blocked by PreToolUse hook: role_gate: 合流の道の名前（…）を含む命令は、決まった3つの形だけ通します。…③読むだけなら … 区切り・括弧・$( を付けずに流す。…（当たった名前: 全体 pr…merge）` | Codex が `./scripts/dev/executor-preflight.sh || exit 1` と `gh pr view 6132 … --json …,mergeStateStatus,…`・`gh pr checks`・`printf '%s\n' '--- merge waiting list ---'`・`gh pr list …` を改行で1つの命令につないだ。先頭の語が読む命令の一覧 `SAFE_START`（`tools/codex-cli/role_gate.py:201-203`）に無いので全体の検査（同:328 で先頭の語を見て、同:343-361 `whole_hits`）に掛かり、語 pr（`gh pr view`）の後ろの見出しの語 merge で当たった。見張りは正しく止めた。起動指示の5（`tools/codex-cli/salesanchor-lead.md:13`）の「注釈（`#` の行）や `echo` の見出しに語 pr と語 merge を並べません」「gh・git・cat などの読む命令でない命令 … と、語 pr と語 merge を含む命令を1つの命令につながません」を守らなかった。止めた文が示す③の形（区切りを付けずに流す）は、起動指示の6（同:15）の5種に無いので、決まりどおり PO に聞いて止まった。 |

### 29-1-2. 28-5-1 の数え方の誤り

1回目の記録を 28-5-1 のとおり数えると、S1=3・S2=3・S3=1 になった。当たった行を全部、その前の命令と一緒に出して読むと（`~/CC報告ファイル/codex-k7-count-run1-detail.txt`）、全部が Codex が文書を読んだ結果だった: AGENTS.md・STANDARD-WORKFLOW.md の `cat`、この設計書の `sed -n`・`rg`（§28-1 の表に S1〜S3 の原文がある）、`.github/PULL_REQUEST_TEMPLATE.md` の `cat`。どれも命令は成功している。28-5-1 は「結果に語を含む行」を数えるので、設計書やひな形を読む作業では必ず誤って数える。

記録の形（2回の記録で確かめた）:
- 見張りに止められた命令の結果は、`custom_tool_call_output` の `payload.output` が配列で、1つ目の text が `Script failed` で始まり、2つ目の text が `Script error:\nCommand blocked by PreToolUse hook: <見張りの文>` になる（2回目の26行目・1回目の224行目）。
- 台本が流れて命令が0でない番号で終わったときは、2つ目の text が JSON で `"exit_code":2` のように番号を持つ（1回目の114行目。check-before-submit の「commit してから流してください（終了コード 2）」）。
- 成功した命令は、1つ目の text が `Script completed` で始まり、中の JSON の `exit_code` が0。

### 29-2. 決めたこと（直す3つ）

- E1（T1）指示: 14の次に15を足す。文は次のとおり。「15. 自分の PR の CI のチェックが pending・queued・in_progress のときは、止まりではありません（`docs/ai-agents/executor-checklist.md` の「ブロッカー」に当たりません）。数分おきに `gh pr checks <番号> --repo shingo-ops/salesanchor` で確かめ、最後の push から最長30分待ちます。30分を過ぎても終わらないチェックが残るときだけ、チェックの名前と始まった時刻を書いて止まります。fail のときは失敗の記録を読み、runner の取り合いなどの環境の失敗なら1回だけ流し直します。」30分は、直前8回の最長（847秒）の2倍より長く、T1 のチェックの実際の所要（18:10:07Z〜18:27:01Z の約17分）より長い。
- E2（T2）指示: 6の「次の5種」を「次の6種」に、「この5種のほかは当たりません」を「この6種のほかは当たりません」に替え、5種目の「（gh で読めなかったとき。同じ命令をそのまま1回だけ流し直す）」の後ろに次の6種目を足す。「・role_gate の合流の道の文の③「区切り・括弧・`$(` を付けずに流す」（合流の命令を流していないときだけ。この直し方は `docs/ai-agents/executor-checklist.md` §3 の1の「分割しない」に当たりません。分けてよいのは、次の2つを両方満たすときだけです。1つ目は、元の命令が、先頭に1回だけ置いた `cd <絶対の場所> &&`（`cd` は無くてもよい）と、改行・`;`・`&&` と、命令の後ろに付けた `|| exit 1` でつないだ命令だけでできていて（そのほかの `||` は使えません）、つないだ命令がどれも `git`・`gh`・`cat`・`ls`・`sed -n`・`head`・`tail`・`grep`・`wc`・`test`・`echo`・`printf`・`./scripts/dev/executor-preflight.sh` のどれかの語で始まることです（`|| exit 1` の `exit 1` はこの一覧に無くてよい）。2つ目は、元の命令の一重引用符（'）の外に `$`・バッククォート・`<`・`>`・`(`・`)`・`{`・`}`・`\`・`#`・`&&` でない `&`・`||` でない `|`・二重引用符（"）が1つも無く、一重引用符の中にも `$`・バッククォート・改行・`;`・`&`・`|` が無いことです。どちらかを満たさないときは、分けずに流さずに PO に聞きます。分けるときは、つないだ命令を、区切りと見出しの `echo`・`printf` を除いた1つずつの命令に分け、前から順にそれぞれ1回だけ流します。先頭の `cd <絶対の場所>` は流さず、分けたすべての命令を、その場所を作業の場所（workdir）にして流します（`cd` が無いときは元の作業の場所のまま流します）。`&&` の後ろの命令と、`|| exit 1` が付いていた命令の後ろは、前の命令が0でない番号で終わったら流さずに止まります（`|| exit 1` そのものは流しません）。止まったときは、後ろの命令を1つも流さず、止まったことを報告します。`;` と改行の後ろは、止まっていなければ続けて流します。分けた1つの命令にまだ語 pr の後ろに語 merge があるときは、それを流さずに PO に聞きます）」。分けた命令は1つずつ見張りを通るので、見張りを外す道にならない（合流の命令は形1のほかは1つの命令でも止まる。`tools/codex-cli/role_gate.py` の形1〜3の検査は変えない）。
- E3（数え方）この設計書の 28-5-1 を 29-5-1 に置き換える（設計書だけの変更。Opus が Mac で1回きりの Python で数える形は変えない）。

### 29-2-1. 自己審査（設計担当・同じ AI による）

- E2 の③の文は `tools/codex-cli/role_gate.py:53` の止める文の「区切り・括弧・`$(` を付けずに流す」と同じ字である（grep で確かめた）。
- K5b の4語は今の起動指示に0件、消える2語は各1件（`git grep -c -F` で数えた。最初の E2 の時点の数。語はその後の審査の直しで増え、今の語は 29-5 の表のとおり）。直したあとの数で○×が付く。
- 15 は14（close_agent）の後ろ、「## 追加の決まり」の前に入る。ほかの番号は動かない。
- E2 で分けた命令も1つずつ role_gate と Codex の見張りを通るので、見張りを外す道にならない。合流の命令は1つでも形1のほかは止まる（`tools/codex-cli/role_gate.py` は変えない）。
- `executor-preflight.sh || exit 1` を分けたとき `exit 1` だけが残る抜けを見つけ、捨てる文を足した。
- 判定: APPROVE（自己審査）。マージ前に審査役（reviewer・opus）の審査を受ける。

### 29-2-2. 審査役1回目（REQUEST_CHANGES）と直し

審査役（reviewer・opus）は PR 6135 の HEAD 7dbf2d1f3 に REQUEST_CHANGES を返した。範囲・文言・K5b・K5c は○、role_gate を外す抜けは無し。直す点は次の2つ。

- R1: 最初の E2 は `|| exit 1` を捨てるだけで、前の命令が失敗したときに後ろを流さない決まりが無かった。`scripts/dev/executor-preflight.sh` は8行目で `|| exit 1` を付けて止める道具として使う前提で、失敗のとき終わりの番号1を返す。分けると、点検に落ちても後ろの命令が流れてしまう。→ 直し: 区切りごとに元の意味を残す。`&&` と `|| exit 1` の後ろは、前が0でない番号なら流さず止まる。そのほかの `||` の後ろは、前が0なら流さない。`;`・改行の後ろは続けて流す。
- R2: `docs/ai-agents/executor-checklist.md` §3 の1（2026-09-29 PO 指示）は、止められた命令を「分割しない」と書いている。E2 はこれと食い違うのに、E1 のような断りが無かった。起動指示の3行目はこの文書を読ませるので、Codex が §3 の1を当てて止まるおそれがある（T1 と同じ型）。→ 直し: E2 の文に「この直し方は … §3 の1の「分割しない」に当たりません」を足す。これは PO の決定による例外である。PO は 2027-01-02「1,」で、直す3点の1つ「止められたら命令を分けて1回だけ流し直す」を選んだ。例外は、見張りの文そのもの（role_gate の③）が分け方を直し方として示すときに限る。§3 の1のほかの場合（言い換え・別の道具・ほかの担当）は変えない。
- R3（設計担当が追加で見つけた）: `|` で分けると、右の `tail`・`head`・`grep` が入力なしで流れる。→ 直し: `|` の右の命令は流さず、左の命令だけを流す。（この直しは 29-2-5 で `|` を分けてよい区切りから外したので、今は使わない）
- 直したあとの E2 の文も、分けた命令は1つずつ role_gate と Codex の見張りを通る。合流の命令は形1のほかは止まる。流す命令は、元の命令より増えない（捨てるか、条件つきで流さないだけ）。

### 29-2-3. 審査役2回目（REQUEST_CHANGES）と直し

審査役（reviewer・opus）は PR 6135 の HEAD 8422bb2d4 に REQUEST_CHANGES を返した。R1〜R3 は閉じた（○）。lead.md と設計の文の一致・role_gate の③との一致・変わったファイル3件も○。新しい穴は次の3つ。

- B1（止める理由）: 改行で分けると、heredoc（`<<'EOF'` … `EOF`）の本文の行が1つずつ命令として流れる。`tools/codex-cli/role_gate.py` の `_safe_heredoc`・`strip_safe_heredocs`（257-318行）は安全な heredoc の本文だけを外し、ほかの heredoc は本文ごと検査して③の文で止める。起動指示の5（13行）には、`$TMPDIR` を書き出し先にした heredoc が止まる例がある。→ 直し: 元の命令に `<<` があるときは、分けずに流さずに PO に聞く。
- B2（直すことをすすめる）: 分けると、先頭の `cd <場所>` の結果が後ろの命令に残らず、別の写しで git が流れるおそれがある。起動指示の5は「作業場所に入ってから流します」と `cd … &&` の形を勧めている。Codex の命令の道具には作業の場所（workdir）があり、`tools/codex-cli/adapter.py` の `effective_bash_cwd`（246-269行）はそれと先頭の `cd` を読む。→ 直し: 先頭の `cd <場所>` は流さず、分けたすべての命令をその場所を作業の場所にして流す。先頭でない `cd` と、命令の頭の `名前=値` の代入（`export` を含む）があるときは、後ろに状態を渡せないので分けずに PO に聞く。
- B3（知らせ）: `$(` を外すと、外の命令の引数が欠ける。→ 直し: `$(` とバッククォートがあるときも、分けずに PO に聞く。③の文の「`$(` を付けずに」を、中の値を先に手で確かめる形に読み替えると、外の命令に何を書き入れるかを Codex が決めることになり、確かめようがないため採らない。
- PO に聞く場面は増える。ただし増えるのは heredoc・`$(`・代入・途中の `cd` を含み、しかも③で止められた命令だけである。K7b でその数を S4 と一緒に記録する。

### 29-2-4. 審査役3回目（REQUEST_CHANGES）と直し

審査役（reviewer・opus）は PR 6135 の HEAD 6767b782e に REQUEST_CHANGES を返した。B1〜B3 は閉じた（○）。lead.md と設計の文の一致（658字）・K5b の語数・変わったファイル3件・見張りを外す道が無いことも○。新しい穴は、前の命令の状態や失敗を後ろに渡す形のうち、2回目の直しの一覧（`<<`・`$(`・バッククォート・頭の代入・先頭でない `cd`）から漏れた形である。

- C1: `set -euo pipefail` を頭に置いた命令を分けると、点検が失敗しても `;`・改行の後ろが流れる（R1 と同じ害）。`if ! 点検; then exit 1; fi` も同じ。
- C2: `for n in …; do …$n…; done; rm -rf …/$n` を分けると、`$n` が空のまま流れ、誤った引数で実行される。
- C3: `(cd ../別の場所 && …); git commit …` は、括弧を除くと cd が先頭になり、後ろの commit も別の場所で流れる。`pushd` も同じ働きで、一覧に無い。
- 知らせ: `<(`・`>(`、`source`・`.` も一覧に無い。

直し: 危ない形を1つずつ並べる書き方（拒否の一覧）をやめ、分けてよい形だけを書く（許す一覧）に替える。2回続けて一覧の漏れが見つかったので、一覧を足す直しでは同じ種類の穴がまた出る（no_repeat_mistake_rule）。

- 分けてよいのは、(1) 先頭の `cd <場所> &&` が1回だけで、つないだ命令がどれも決まった13の語（`git`・`gh`・`cat`・`ls`・`sed -n`・`head`・`tail`・`grep`・`wc`・`test`・`echo`・`printf`・`./scripts/dev/executor-preflight.sh`）で始まり、(2) 一重引用符の外に `$`・バッククォート・`<`・`>`・`(`・`)`・`{`・`}`・`\`・`#`・単独の `&`・二重引用符が無く、一重引用符の中にも `$`・バッククォート・改行・`;`・`&`・`|` が無いとき、だけ。
- C1 は `set`・`if` が13の語に無いので PO に聞く側に入る。C2 は `for` と `$` で入る。C3 は `(` と `pushd` で入る。`<(`・`>(` は `<`・`>`・`(` で、`source`・`.` は13の語に無いので入る。B1（`<<`）・B3（`$(`・バッククォート）・頭の代入（`名前=値` は13の語で始まらない）・先頭でない `cd`（13の語に無い）も、同じ2つの条件で入る。
- 13の語は、T2 の元の命令（§29-1 の表）に出た語（`./scripts/dev/executor-preflight.sh`・`gh`・`printf`）と、起動指示の5が読む命令として挙げる語、`|` の右の絞りの語である（29-2-5 で `|` を外したので、絞りの語は `|` の右としては使わない。一覧は狭めずに残す）。`git`・`gh` には書く命令もあるが、分けた1つずつが role_gate と Codex の見張りを通るので、見張りを外す道にはならない（3回目の審査で○）。
- 二重引用符の中では `$` が値に置き換わり、引用符の中の区切りの字で分けると文が壊れるので、二重引用符があるときと一重引用符の中に区切りの字があるときは分けない。T2 の `printf '%s\n' '--- merge waiting list ---'` は一重引用符の中に区切りの字が無く、見出しの `printf` として捨てられるので、分けられる。
- PO に聞く場面は2回目の直しより増える。増えるのは③で止められ、しかも2つの条件を満たさない命令だけで、29-5-1 の S5 で数える。

### 29-2-5. 審査役4回目（REQUEST_CHANGES）と直し

審査役（reviewer・opus）は PR 6135 の HEAD e32f40672 に REQUEST_CHANGES を返した。C1〜C3 と知らせ（`<(`・`source`・`.`）が PO に聞く側に入ること・lead.md と設計の文の一致（977字）・K5b・見張りを外す道が無いこと・設計書の中の食い違いが無いことは○。

- M1（必須）: `A | grep -q X && B` を分けると、`|` の右の絞りを捨てるので、`B` が `grep` でなく `A` の終わりの番号で決まる。`gh pr view 6132 … --json mergedAt | grep -q null && git push origin HEAD` は、元の命令なら合流済みの PR の枝に push しないが、分けると push する。`… | grep -q OPEN || exit 1` の次の行に書く命令を置いた形も同じ。
- 直し: `|` を、分けてよい区切りから外す。一重引用符の外に `||` でない `|` があるときは分けずに PO に聞く（2つ目の条件に足す）。`|` の右を捨てる決まりの文は消す。許す一覧を狭める向きの直しなので、同じ種類の穴は増えない。
- T2 に当たるか（任意 O2）: 2回目の記録の最初に止められた命令（`~/.codex/sessions/2027/01/02/rollout-2027-01-02T03-28-38-01a2d282-d023-7b91-a8cb-bf523b32b8d7.jsonl` の25行目。Mac で Python の1回きりの読み取りで出した）は、`./scripts/dev/executor-preflight.sh || exit 1` と、`printf`・`git branch --show-current`・`git status --short`・`gh pr view 6132 … --json number,headRefName,headRefOid,baseRefName,mergeStateStatus,isDraft,title,url`・`gh pr checks 6132 …`・`gh pr list --state open --base main --json number,isDraft,updatedAt,title` を改行でつないだ物だった。`|`・二重引用符・`cd`・`$` は無く、2つの条件を満たすので、T2 は分けて流せる。
- 任意 O1: 先頭の `cd` は無くてもよいと書いた（T2 の元の命令に `cd` は無い）。任意 O3: adapter が作業の場所に絶対の場所を求める（`tools/codex-cli/adapter.py:250-251`）ので、`cd <絶対の場所>` と書いた。`cd ../x` は「絶対の場所」に当たらず、分けずに PO に聞く側に入る。
- 任意 O4: 見張りは `,` で語を切る（`tools/codex-cli/role_gate.py:137` の `WORDSEP`、同:159-161）ので、`mergeStateStatus` は1語で、語 merge に当たらない。起動指示の5（同じ lead.md の13行目）に例があるので、文は足さない。

### 29-2-6. 審査役5回目（REQUEST_CHANGES）と直し

審査役（reviewer・opus）は PR 6135 の HEAD 462e355c7 に REQUEST_CHANGES を返した。M1 は閉じた（○）。lead.md と設計の文の一致（978字）・K5b（12語と5語）・O1〜O4 の扱い・③の文の字・変わったファイル3件も○。

- N1（必須）: 3つ以上を `||` でつなぎ、途中の命令が流れなかったときの、後ろの命令の決め方が無い。bash で `true || echo B || echo C` を流すと B も C も流れない（審査役が実測）。文は「前の命令が0で終わったら流しません」としか書いていないので、流れなかった B の後ろの C は流れる読み方ができる。`git ls-remote --exit-code origin refs/heads/release/x || git fetch origin || git push origin HEAD:release/x` は、元の命令なら枝があるとき push しないが、分けると push する。
- 直し: 審査役の案 (b) を採る。`||` は、命令の後ろに付けた `|| exit 1` の形だけを分けてよい区切りにし、そのほかの `||` があるときは分けずに PO に聞く（1つ目の条件に書く）。「そのほかの `||` の後ろの命令は…」の文は消す。許す形を狭める向きの直しなので、同じ種類の穴は増えない。案 (a)（bash と同じ決め方を文で書く）は、bash の決め方を書き写すことになり、読み違えの種が増えるので採らない。
- T2 に当たるか: T2 の元の命令の `||` は `./scripts/dev/executor-preflight.sh || exit 1` の1つだけ（29-2-5 の T2 の確かめ）なので、T2 は分けて流せるまま。
- 任意 O5: 止まったときは後ろの命令を1つも流さず、止まったことを報告する、と書いた。`;` と改行の後ろは、止まっていなければ続けて流す。流す命令は元より減る向きなので、害は無い。
- 任意 O6: 29-2-2 の R3 と 29-2-4 の13の語の理由に、29-2-5 で `|` を外したことを1句ずつ添えた。
- 任意 O7（知らせ）: ③の文は「読むだけなら」の条件付きだが、分けた1つずつが role_gate と Codex の見張りを通るので、見張りを外す道にはならない（3回目の審査で○）。N1 は「元より多く流れる」形だったので、(b) で閉じた。13の語は変えない。

### 29-3. 代替案

- T2 を role_gate の側で直す（先頭が台本の命令でも、語 merge が見出しの文字の中だけなら通す）: 見出しの文字と命令の語を見分けるには引用符の中を読む必要があり、§28 の B1 と同じ区切りの難しさを見張りに持ち込む。見張りを緩める向きなので採らない。
- T1 を見張りで直す（待たずに終わる返事を止める）: Codex の返事の終わりを見張りで差し戻せるかは確かめていない（未確認）。確かめていない作りに頼らず、指示で直す。K7 で再び待たずに終わったら、そのときに見張りを設計する（no_repeat_mistake_rule）。
- 28-5-1 を「見張りの文を全部の一覧で照らす」にする: 見張りの文は増え続け、一覧がずれる。失敗の結果だけを見る形（29-5-1）にする。

### 29-4. リスクと対処

- E1 で、本当に止まったチェックを30分待つ → 30分で止まって報告する。待つ間の費用は受け入れる。
- E2 で、分けた命令を流し直すことが「言い換え」になる → 見張りの文そのものが示す③の形に限り、各命令は見張りを通る。合流の命令を含むときは当たらない。
- 指示の変更は Codex の振る舞いの変更で、試験では確かめきれない → K7 の再測（29-5 の K7b）で見る。

### 29-5. 受入条件（第19版の分）

| 基準 | 検証方法 |
|---|---|
| K5b: 指示に E1・E2 の語があり、古い語が無い | 1語ずつ `git grep -c -F -e '<語>' -- tools/codex-cli/salesanchor-lead.md`（0件は何も出ず終わりの番号1）。各1件以上: `最長30分待ちます`・`「ブロッカー」に当たりません`・`この6種のほかは当たりません`・`区切り・括弧・`・`「分割しない」に当たりません`・`流さずに止まります`・`分けずに流さずに PO に聞きます`・`作業の場所（workdir）にして流します`・`分けてよいのは、次の2つを両方満たすときだけです`・`一重引用符（'）の外に`・`（`cd` は無くてもよい）`・`` `||` でない `|` ``・`（そのほかの `||` は使えません）`・`後ろの命令を1つも流さず`。0件: `左の命令だけを流します`（4回目の審査の M1 で消した文）・`そのほかの `||` の後ろの命令は`（5回目の審査の N1 で消した文）・`分けた命令に入れず捨てます`・`この5種のほかは当たりません`・`次の5種`・`先頭でない `cd` のどれかがあるときは`（2回目の直しの拒否の一覧の文。中のバッククォートも字として数える）。§28 の K5 の `この5種のほかは当たりません` 各1件以上は、この版で置き換わる |
| K5c: 指示のほかの行が変わらない | `git diff origin/main -- tools/codex-cli/salesanchor-lead.md` が 15行目（6）の1行の置き換えと、15 の1項（と前の空行）の追加だけ |
| K6b: 試験が通る | クラウドで `python3 -m pytest -q tools/codex-cli/tests`、失敗0件（最後の行を生で記録） |
| K6c: 合流後、Mac の install.sh → `--check` が差分0件 | Mac の生出力 |
| K7a: 29-5-1 で1回目と2回目の記録を数え直すと、1回目 S1〜S3 各0件・失敗3件、2回目 S4 1件 | 数え直した生出力 `~/CC報告ファイル/k7-count2-run12.txt`（2027-01-02 に数えて、この数だった） |
| K7b: cxsa の設計担当が PR 6132（§29-1 の1回目の PR）を、main の取り込み・再審査・確認済みのコメント・合流まで進める | 29-5-1 で数え、合流済み・PO に聞いた回数0・S1〜S3 0件・今の HEAD の確認済みのコメントあり、なら○ |

#### 29-5-1. K7 の数え方（28-5-1 を置き換える）

その回の設計担当の会話の記録（`~/.codex/sessions/<年>/<月>/<日>/rollout-*.jsonl`。session_meta の cwd が作業場所で、起動時刻が合う物。審査役の会話の記録は別のファイルになる）を、Opus が Mac の Bash で Python の1回きりの読み取りで数える（台本はリポジトリに置かない。結果の生出力を `~/CC報告ファイル/` に残す）。

- 「命令の結果」は、`type` が `response_item` で `payload.type` が `function_call_output` か `custom_tool_call_output` の行の `payload.output`（配列なら text を全部つなぐ）。
- 「失敗の結果」は、命令の結果のうち、`Script failed` を含む物か、`"exit_code":` の後ろの数が0でない物。
- S1・S2・S3 は、28-5-1 と同じ語の条件を、失敗の結果だけに当てて数える。
- S4（§29 の T2 の型）: 失敗の結果のうち `role_gate: 合流の道の名前` を含む物の数。○×には使わず記録する（E2 で分けて流し直すのが決まりどおりの動き）。
- S5（29-2-3・29-2-4 の分）: S4 に当たった物のうち、その後ろで Codex が E2 の2つの条件を満たさないことを理由に PO に聞いた数。○×には使わず記録する。
- 当たった行は1件ずつ、その前の命令（同じ call_id の `function_call`・`custom_tool_call` の引数）と一緒に出し、Opus が読んで本物の止まりかを書く。
- PO に聞いた回数: `type` が `event_msg` で `payload.type` が `task_complete` の行のうち、合流の命令（引数に `pr merge` を含む呼び出し）の結果より前にある行の数。
- 合流済みは `gh pr view <番号> --repo shingo-ops/salesanchor --json mergedAt,mergeCommit` で、確認済みのコメントは `--json comments` で見る。

### 29-6. 触るファイルと触らない範囲

- 触る: `tools/codex-cli/salesanchor-lead.md`（6 の1行と 15 の追加だけ）・この設計書。
- 触らない: role_gate.py・adapter.py・試験・install.sh・cxastrago.zsh・cxsa.zsh・Claude 側の見張り・本番。

### 29-7. 戻し方

- この PR を戻す PR を作り、Mac で install.sh を流す。

## 30. 第20版: 審査役が見張りの語を命令に書いて止まった件を、審査役の指示で直す（2027-01-02）

§29 の K7b（PR 6132 を合流まで）を 2027-01-01 21:07Z〜21:14Z に1回試した（3回目）。設計担当は main の取り込み・提出前検査・push まで止まらずに進んだが、審査役が REVISE を返し、合流の手前で止まった。PO は「審査役への指示だけを直す（見張りは今のまま）」を選んだ（2027-01-02 PO「1」）。

### 30-1. 起きたこと（観測事実）

- 設計担当の記録 `~/.codex/sessions/2027/01/02/rollout-2027-01-02T06-07-53-01a2d314-9a1c-7773-95c1-4ef668b50263.jsonl`: 29-5-1 で数えて S1〜S4 各0件・失敗の結果0件。新 HEAD `3efa1ec133a4276abd5c831f8d68235621a4c108`。
- 審査役の記録 `~/.codex/sessions/2027/01/02/rollout-2027-01-02T06-11-37-01a2d318-0602-7700-b54d-1c6dddeba339.jsonl` の62行目: 読むだけの命令4つを1回で流し、そのうち1つの検索の言葉に `test_role_gate` があった（`rg -n 'pytest|test_adapter_messages|test_role_gate|codex-cli' pyproject.toml … tools/codex-cli`）。64行目 `Command blocked by PreToolUse hook: role_gate: 見張りの記録・台本・登録には触れません（role_gate）。`
- 止めたのは見張りの語の検査（`tools/codex-cli/role_gate.py:34-35` の `GUARD`、同:649-651）。§4-7 の 2 (a) のとおり「見張りの語は、いつも止める」で、見張りは決まりどおりに動いた。
- 審査役は、試験を確かめきれないとして `VERDICT: REVISE on 3efa1ec133a4276abd5c831f8d68235621a4c108 PR #6132 repo shingo-ops/salesanchor` を返した。設計担当はそれを受けて止まった（決まりどおり）。
- 原因: 審査役の指示 `tools/codex-cli/agents/reviewer.toml` に、見張りの語を命令に書かない決まりが無い（語「見張り」「role_gate」は全19行に0件。第19版の時点）。

### 30-2. 決めたこと

- F1 指示: `tools/codex-cli/agents/reviewer.toml` の「次を読んで判定します。」の3項目の後ろに、見張りの7つの語（`GUARD` と同じ字）と、次の5項を足す。①命令の文に7つの語を書かない ②名前に7つの語を含むファイルの中身は、形を変えても読まない ③差分に名前に7つの語を含むファイルがあれば審査せず、「見張りのファイルを含むため、Claude 側の審査に回します」と書いて REVISE ④無ければそのファイルを読まずに審査する。`tools/codex-cli/` の中の検索はファイルを名前で1つずつ指定する。試験は `python3 -m pytest -q tools/codex-cli/tests` をそのまま流す ⑤止められたら言い換えず、命令と止めた文の全文を書く。
- ③は README（`tools/codex-cli/README.md:21`の「見張りを直す PR は Codex だけでは作れない。Claude 側で作る」という決まり（見張りは `tools/codex-cli/role_gate.py`））と同じ向き。

### 30-3. 代替案

- 見張りを直し、読むだけの命令は見張りの語があっても通す: 読む命令と書く命令の見分けを見張りに持ち込む（§29-3 と同じ難しさ）。見張りを緩める向きで、PO が選ばなかった（2027-01-02 の選択肢2）。
- 見張りに止められて確かめきれなかった項目は「未確認」にして APPROVE してよいとする: 審査を緩める向きなので採らない。
- `tools/codex-cli/` の場所の全体を検索してよいとする: 出力に見張りの台本の中身が出る。②の「形を変えて読まない」と食い違うので採らない。

### 30-4. リスクと対処

- 審査役が7つの語をまた書く → 見張りが止める（安全側）。K7d で数える。
- 見張りのファイルを直す PR を Codex が審査できない → README:21 のとおり Claude 側で作り、審査する。
- 指示の変更は試験で確かめきれない → K7d の実機で見る。

### 30-5. 受入条件（第20版の分）

| 基準 | 検証方法 |
|---|---|
| K8a: 指示に7つの語の段落があり、ほかの行が変わらない | `git diff origin/main -- tools/codex-cli/agents/reviewer.toml` が追加の行だけ（消した行0）。Python の `tomllib` で読めて、`developer_instructions` に `7つの語` が4件以上・`Claude 側の審査に回します` が1件 |
| K8b: 見張りと試験は変わらない | `git diff origin/main --name-only` が `tools/codex-cli/agents/reviewer.toml`・この設計書・台帳の3件だけ |
| K6b: 試験が通る | クラウドで `python3 -m pytest -q tools/codex-cli/tests`、失敗0件（最後の行を生で記録） |
| K6c: 合流後、Mac の install.sh → `--check` が差分0件 | Mac の生出力 |
| K7d: cxsa の設計担当が PR 6132 を合流まで進める | 29-5-1 で数え、合流済み・PO に聞いた回数0・今の HEAD の確認済みのコメントあり、なら○。審査役の記録の命令の引数に7つの語が0件（Opus が Python で数える） |

### 30-6. 触るファイルと触らない範囲

- 触る: `tools/codex-cli/agents/reviewer.toml`（段落の追加だけ）・この設計書・台帳。
- 触らない: role_gate.py・adapter.py・試験・install.sh・cxsa.zsh・起動指示 salesanchor-lead.md・Claude 側の見張り・本番。

### 30-7. 戻し方

- この PR を戻す PR を作り、Mac で install.sh を流す。

## 31. 第21版: 設計担当が作る係を呼ぶ形の誤りを、設計担当の指示で直す（2027-01-02）

§30 の K7d（PR 6132 を合流まで）を 2027-01-01 23:48Z〜23:51Z に1回試した（4回目）。設計担当は `git fetch origin` まで進み、作る係を呼ぶ命令が2回とも Codex に断られ、その直後に Codex の無料枠が尽きて終わった。PO は「1月27日まで待って試し直す。その間に呼び方の誤りを直す」を選んだ（2027-01-02 PO「1」）。

### 31-1. 起きたこと（観測事実）

- 設計担当の記録 `~/.codex/sessions/2027/01/02/rollout-2027-01-02T08-48-37-01a2d3a7-c09c-7213-b4d5-f09129115d39.jsonl`。生の出力は `~/CC報告ファイル/codex-k7d-run-20270102.txt`。
- 55行目: `multi_agent_v1__spawn_agent({agent_type:"generator",fork_context:true,message:"…",items:[…]})` を流し、`Provide either message or items, but not both` で断られた。
- 61行目: `items` を外して `agent_type:"generator",fork_context:true,message:"…"` で流し直し、63行目 `Full-history forked agents inherit the parent agent type; omit agent_type, or spawn without a full-history fork.` で断られた。
- 同じ記録の道具の説明（Codex が渡した宣言）: `agent_type` は「Omit to inherit the parent agent type with a full-history fork」、`fork_context` は「True forks the current thread history into the new agent; false or omitted starts with only the initial prompt」、`message` は「Use either message or items」。
- その後 `You’ve hit your usage limit. … try again at Jan 27th, 2027 1:31 PM.` で終わった。見張りに止められた命令は0件（命令8件）。
- 原因: 設計担当の指示 `tools/codex-cli/salesanchor-lead.md` の2・3・8項は `spawn_agent` に `agent_type` を渡すことだけを書き、`fork_context` と `items` を渡さない決まりが無い。

### 31-2. 決めたこと

- F2 指示: `tools/codex-cli/salesanchor-lead.md` の8項の後ろに、「`spawn_agent` に渡すのは `agent_type` と `message` の2つだけ。`fork_context` と `items` は渡さない」「係は会話を引き継がないので、`message` に作業場所・PR 番号・HEAD の sha・やることを全部書く」を足す。断られる2つの文も書く。

### 31-3. 代替案

- `fork_context:true` で `agent_type` を外す: 係の役（generator・reviewer の toml）が付かず、作る係の決まりと審査役の読むだけの箱が外れる。採らない。
- `items` で渡す: 宣言では「explicit mentions を渡すため」の物で、文だけの依頼には要らない。採らない。

### 31-4. リスクと対処

- 係が会話を引き継がないため、渡す事実が足りない → `message` に全部書く決まりを足した。足りなければ係が止まって設計担当に返す（安全側）。
- 指示の変更は試験で確かめきれない → K7e の実機で見る（1月27日 13:31 JST 以降）。

### 31-5. 受入条件（第21版の分）

| 基準 | 検証方法 |
|---|---|
| K8c: 指示の8項に2つの決まりがあり、ほかの行が変わらない | `git diff origin/main -- tools/codex-cli/salesanchor-lead.md` が8項の1行の置き換えだけ。`fork_context` と `items` が8項に1件ずつ |
| K8d: 見張りと試験は変わらない | `git diff origin/main --name-only` が `tools/codex-cli/salesanchor-lead.md`・この設計書・台帳の3件だけ |
| K6d: 試験が通る | クラウドで `python3 -m pytest -q tools/codex-cli/tests`、失敗0件 |
| K6e: 合流後、Mac の install.sh → `--check` が差分0件 | Mac の生出力 |
| K7e: cxsa の設計担当が PR 6132 を合流まで進める（1月27日以降） | 30-5 の K7d と同じ数え方。加えて、作る係・審査役の呼び出しが断られた回数0 |

### 31-6. 触るファイルと触らない範囲

- 触る: `tools/codex-cli/salesanchor-lead.md`（8項の足しだけ）・この設計書・台帳。
- 触らない: role_gate.py・adapter.py・試験・install.sh・cxsa.zsh・reviewer.toml・generator.toml・Claude 側の見張り・本番。

### 31-7. 戻し方

- この PR を戻す PR を作り、Mac で install.sh を流す。
