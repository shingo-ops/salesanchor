# design: Codex 単体で役割を分けて開発する仕組み（cxsa）

**この文書は何か（1行）**: `cxsa` だけで、Codex の設計担当が作る係と審査役を呼び分け、審査が通ったものだけを合流させる仕組みの設計。

- 現状の事実: [recon.md](recon.md)
- 対象 ADR: ADR-1003（GO 委任）に追補を足す。ADR-1015（危険でない変更の区分）、ADR-1033（同意票）は変えない。
- 状態: 設計案作成済み（2026-12-29）。第2版（同日）でクラウドの審査1回目の途中の指摘4点（§12）を直した。PO の決定は recon.md §1 の原文のとおり。

## 1. 目的（KGI）

PO が `cxsa <作業名> -- "<依頼>"` と打つだけで、Codex が ccopusgo と同じ分担で、設計 → 実装 → 審査 → 合流 → 本番の確かめまで進む。

| 番号 | 判定できる形 |
|---|---|
| G1 | `cxsa --dry-run` が「役割=lead・モデル=gpt-5.6-terra・係=generator(gpt-reserve)/reviewer(gpt-5.6-terra)」と表示する（○×） |
| G2 | Codex が審査役の APPROVE の記録なしに `gh pr merge` を流すと、見張りが止める（止めた回数／試した回数 = 1/1） |
| G3 | 設計担当本人が `docs/`・`.claude-pipeline/` の外のファイルを apply_patch で変えようとすると止まる（○×） |
| G4 | モデルの名前を書いた場所が `tools/codex-cli/models.env` の1か所だけ（試験以外で grep 0件） |
| G5 | 既定のモデル（Luna）で起動する道が0本（cxsa・cxastrago の全ての役割にモデルが明示される） |

運用の数（KPI、合流後30日）: 審査の記録なしの合流 0回（role_gate の記録で数える）。

## 2. 対象と対象外

- 対象: `tools/codex-cli/` の起動台本・見張り・入れ先の表・係の定義、`scripts/check-process-artifacts.js` の発行者の一覧、ADR-1003 の追補、委任の記録。
- 対象外: 製品コード（backend・frontend）、DB、本番のサーバー、Claude 側の見張り（`~/.claude/scripts/`）、契約の変更（Plus への切り替えは PO があとで行う）。

## 3. 変更前と変更後

| | 変更前 | 変更後 |
|---|---|---|
| cxsa の役割 | sol（作る係）1人。モデル無指定＝Luna | lead（設計担当）。モデル gpt-5.6-terra |
| 係 | 呼べるが役割にモデルが無い | generator（gpt-reserve・書ける）、reviewer（gpt-5.6-terra・読むだけ）を `~/.codex/agents/` に固定 |
| 合流 | 審査の有無を見ない | role_gate が審査役の APPROVE の記録と PR の今の HEAD が一致するときだけ通す |
| 設計担当の書き込み | どこでも書ける | docs/ と .claude-pipeline/ だけ |
| GO 名義 | Opus の名義しか無い | 「POの委任に基づくCodex設計担当発行」を足す |
| モデルの差し替え | 台本を数か所直す | models.env の1行を直し、PR を合流させ、install.sh を流す |

## 4. 作るもの（ファイルごと）

### 4-1. `tools/codex-cli/models.env`（新規）

```
LEAD_MODEL=gpt-5.6-terra
WORKER_MODEL=gpt-reserve
REVIEWER_MODEL=gpt-5.6-terra
```

- 書式は `KEY=値` の3行だけ。値は `^[a-z0-9.-]+$`。それ以外の行があれば install.sh は止まる。
- Sol に変えるときは `LEAD_MODEL=gpt-6-sol` などにする（PO が Plus にしたあと）。

### 4-2. `tools/codex-cli/install.sh`（変更）

- `converted()`（45-47行）で `__HOME__` に加えて `__LEAD_MODEL__`・`__WORKER_MODEL__`・`__REVIEWER_MODEL__` を models.env の値で置き換える。models.env が読めない・3つ揃わないときは何も書かずに exit 2。
- `--check`（49-67行）は置き換え後の中身で比べる。`__…_MODEL__` が入れ先に残っていれば差分として数える。
- 入れ先の表（32-42行）に次の行を足す（変換あり＝True）。

| 元 | 入れ先 | 変換 | 権限 |
|---|---|---|---|
| role_gate.py | ~/.codex/salesanchor/role_gate.py | False | 0755 |
| salesanchor-lead.md | ~/.codex/prompts/salesanchor-lead.md | True | なし |
| agents/generator.toml | ~/.codex/agents/generator.toml | True | なし |
| agents/reviewer.toml | ~/.codex/agents/reviewer.toml | True | なし |
| cxastrago.zsh（既存行） | 変換を True に変える | True | なし |
| cxsa.zsh（既存行） | 変換を True に変える | True | なし |

- 既にある architect・governance・planner・researcher の toml には触らない。

### 4-3. `tools/codex-cli/cxastrago.zsh`（変更）

- 許す組（103-113行）に `lead:__LEAD_MODEL__` を足す。起動指示は `salesanchor-lead.md` だけ。
- `sol:''` を `sol:__WORKER_MODEL__` に変える（Luna で起動する道を無くす）。
- `astra:gpt-6-astra` は残す（Plus 以上で使う道）。
- `--help` の表示（126-127行）を「lead=設計担当・GO・合流 | generator=作る係 | reviewer=審査役 | Luna/Haiku禁止」に変える。
- 起動前の点検（210-247行）に「`~/.codex/hooks.json` に role_gate の登録が3件ある」を足す。違えば exit 2。
- 起動の命令（270-275行）は、`command "$go_codex_bin"` の前に `CXSA_ROLE="$go_role"` を1つ足すだけにする（`CXSA_ROLE="$go_role" command "$go_codex_bin" -C ...`）。ほかの引数は変えない。Codex は見張りの命令に、起動したときの環境の値をそのまま渡す（openai/codex `codex-rs/hooks/src/engine/command_runner.rs`「Replay the session snapshot」、Context7 で 2026-12-29 確認）。role_gate はこの値で設計担当かどうかを見分ける。

### 4-4. `tools/codex-cli/cxsa.zsh`（変更）

- 152-155行を `CXASTRAGO_ROLE=lead CXASTRAGO_MODEL='__LEAD_MODEL__'` に変える。
- `--status` の表示に、3つのモデルの名前を足す。
- 作業場所の扱い（作る・開く・札・last-worktree）は変えない。

### 4-5. `tools/codex-cli/salesanchor-lead.md`（新規・設計担当の起動指示）

ccopusgo の起動指示を Codex に合わせて写す。中身は次のとおり。

1. 役割: Planner と Architect を順に担う。調べ物・設計・設計文書・GO 記録・合流・本番の確かめ・PO への報告をする。
2. 書いてよいのは `docs/` と `.claude-pipeline/` だけ。コード・試験・台本は `spawn_agent` で `agent_type="generator"` に頼む（role_gate が止める）。
3. 合流の前に `git fetch origin` で PR の枝を取り込み、`spawn_agent` で `agent_type="reviewer"` を呼び、PR 番号・HEAD の sha・作業場所を渡す（審査役は読むだけの箱で動き、ネットに出られない前提で、`git diff origin/main...<sha>` と `git rev-parse` で読む）。審査役に判定を指定する文を書かない。審査役の最後の行が `VERDICT: APPROVE on <40桁のsha> PR #<番号> repo shingo-ops/salesanchor` のときだけ合流してよい。
4. GO 委任: ADR-1003 の追補（§5）の条件と例外を守る。発行名義は「POの委任に基づくCodex設計担当発行」。PO の GO 原文を作らない。
5. 合流は `gh pr merge <番号> --repo shingo-ops/salesanchor --merge` だけ。`--admin`・`--auto`・squash を使わない。
6. 止められたら言い換えない。迂回しない。PO に1件だけ聞く。
7. PO への返事は `~/kb/00-rules/chat-layout.md` に従う。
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
developer_instructions = """（salesanchor-sol.md の 3〜15行と同じ決まり＋カードの外を触らない・終わりは DONE / BLOCKED: / NEEDS_DECISION: の1行）"""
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

標準入力の JSON（Codex の hook の入力）を読み、事件の名前で3つに分ける。止めるときは `adapter.py:78-86` と同じ `permissionDecision: deny` の形を返す。読めない入力・想定外の形は止める側に倒す（PreToolUse のみ。SubagentStop は記録しないだけ）。

設計担当かどうかの見分け: 環境の値 `CXSA_ROLE` が `lead` で、入力に `agent_id` が無いとき＝設計担当本人。`agent_id` があれば係。`CXSA_ROLE` が無いときは cxsa 以外の Codex（sol や他のリポジトリ）として扱い、下の 3 の書き込みの制限をかけない（合流の止めは全部の Codex にかける）。

1. **SubagentStop（matcher `reviewer`）**: `agent_type == "reviewer"` で、`last_assistant_message` の最後の空でない行が正規表現 `^VERDICT: (APPROVE|REVISE) on ([0-9a-f]{40}) PR #([0-9]+) repo shingo-ops/salesanchor$` に一致し、`agent_transcript_path` が実在するファイルなら、`~/.codex/salesanchor/review-verdicts.jsonl` に `{time, session_id, agent_id, agent_transcript_path, verdict, sha, pr}` を1行足す。一致しなければ何も書かない。
2. **PreToolUse（matcher `Bash`）**: 全部の Codex（役割を問わない）に次をかける。
   - 抜け道を止める（理由を1行で返して deny）:
     - 命令に `gh api` と `merge` の両方を含む。
     - 命令に `api.github.com` と `merge` の両方を含む（curl・wget など）。
     - 命令に `gh alias` を含む。
     - 命令に `role_gate`・`review-verdicts`・`merge-gate` のどれかを含む（記録の作り直し・書き換えを止める）。
   - 命令に `gh pr merge` を含むとき:
     - 命令の全体が1つの `gh pr merge` だけであること。`;`・`&&`・`||`・`|`・改行・`$(`・バッククォート・`>`・`<` のどれかがあれば止める。shlex で分けた最初の語が `gh` でなければ止める。
     - `--admin`・`--auto`・`--squash`・`--rebase` があれば止める。`--merge` が無ければ止める。
     - PR 番号を1つ読めなければ止める。`--repo shingo-ops/salesanchor` 以外なら止める。
     - `gh pr view <番号> --repo shingo-ops/salesanchor --json headRefOid` で今の HEAD を読む（20秒で打ち切り。失敗なら止める）。
     - review-verdicts.jsonl の、その PR 番号の最新の行が APPROVE で、sha が今の HEAD と一致し、その行の `agent_transcript_path` のファイルが今も在り、中に同じ VERDICT の行の文字があるときだけ通す。それ以外は「審査役（reviewer）を呼んで APPROVE をもらってください」と止める。
   - 通した・止めたを `~/.codex/salesanchor/merge-gate.jsonl` に `{time, session_id, role, agent_id, pr, sha, decision, reason}` で1行ずつ書く（KPI の数え用）。
3. **PreToolUse（matcher `apply_patch`）**:
   - 全部の Codex: パッチの対象に `~/.codex/salesanchor/` の下が1つでもあれば止める。
   - 設計担当本人（上の見分け）: パッチの対象が全部、作業場所（入力の `workspace_cwd`、無ければ `cwd`）の中の `docs/` か `.claude-pipeline/` の下でなければ止める。
   - パッチの読み方は `adapter.py:183` の `parse_patch` と同じ形を使う（関数を写すか import する）。読めないパッチは止める。

- 試験のため、`gh` の呼び出しと記録の置き場所は引数（`--gh`・`--state-dir`）で差し替えられるようにする。環境の値は試験で `CXSA_ROLE` を渡して切り替える。

### 4-8. `tools/codex-cli/hooks.global.json`（変更）

- PreToolUse の Bash と apply_patch に `python3 __HOME__/.codex/salesanchor/role_gate.py --state-dir __HOME__/.codex/salesanchor` を足す（既存の見張りの後ろ）。
- `SubagentStop` に matcher `reviewer` で同じ命令を足す。
- 合計3件（cxastrago の点検と一致）。

### 4-9. `scripts/check-process-artifacts.js`（変更）

- 44行の下に `const CODEX_DELEGATED_GO_ISSUER = 'POの委任に基づくCodex設計担当発行';` を足し、45行の `AUTHORIZED_GO_ISSUERS` に入れる。
- 47行の `DELEGATION_WORDS` は変えない（「委任」を含むので、例外の PR では本人扱いにならない）。

### 4-10. 文書

- `docs/adr/ADR-1003-go-delegation-to-opus.md` に「追記（2026-12-29）Codex 設計担当への同じ委任」を足す（§5）。`node scripts/generate-adr-index.js` を流す。
- `docs/handoff/go-record-transcription/codex-delegation.md`（新規）: 開始の原文・範囲・例外・名義・解除（「委譲停止」）・記録の形。
- `tools/codex-cli/README.md`: cxsa の役割・モデルの差し替え方（models.env の1行）・戻し方を足す。
- `tools/codex-cli/salesanchor-sol.md:1` の「Astra は…起動しません」を「設計担当（lead）が呼ぶ作る係として動くこともある」に直す。

### 4-11. 試験（`tools/codex-cli/tests/`）

- `test_role_gate.py`（新規）: 下の §7 の K2〜K4・K11 の場面を全部（記録なし／古い sha／REVISE／一致／会話の記録のファイルが無い／--admin／--auto／--squash／--merge なし／番号なし／別のリポジトリ／gh の失敗／`;` や `&&` でつないだ合流／`gh api` の merge／`api.github.com` の merge／`gh alias`／記録のファイル名を含む命令／設計担当の docs 外／docs 内／係の docs 外／`CXSA_ROLE` 無しの docs 外／`~/.codex/salesanchor/` への書き込み／reviewer 以外の SubagentStop／形の違う VERDICT）。
- `test_install_check.py`（変更と追加）: 14行の `"差分: 11件"` を、表に足す4行の分を入れた `"差分: 15件"` に直す。追加は models.env の置き換え、値の形が違うときの停止、入れ先にモデルの印が残ったときの差分。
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
| B. Claude の review-gate を Codex にも登録する | `~/.claude/scripts/review-gate/` を流用 | Claude の SubagentHandback の形に合わせて作られていて、Codex の SubagentStop と入力が違う。Claude 側の見張りを変えると Claude の合流も壊れうる |
| **C. Codex 専用の role_gate を足す（選択）** | Codex の hooks の正式な事件だけで記録と止めを作る | Claude 側に触れず、試験を tools/codex-cli/tests に閉じられる |

## 7. 受入条件と検証方法

| 基準 | 検証方法 |
|---|---|
| K1: 試験が全部通る（既存23件＋新規） | クラウドで `python3 -m pytest -q tools/codex-cli/tests` の生出力。失敗0件 |
| K2: 記録なし・古い sha・REVISE・--admin・--auto・番号なしの合流は止まる | test_role_gate.py の該当の試験 |
| K3: 一致する APPROVE の記録があるときだけ合流が通る | test_role_gate.py |
| K4: 設計担当本人の docs 外の書き込みは止まり、係は通る | test_role_gate.py |
| K5: 合流後に Mac で `bash tools/codex-cli/install.sh` → `--check` が「差分: 0件」 | Mac の生出力 |
| K6: `cxsa --dry-run`・`--status` が G1 の表示を出す | Mac の生出力 |
| K7: 実機で reviewer を呼ぶと review-verdicts.jsonl に1行増える | Mac で使い捨ての作業場所から `codex exec` を1回流し、行数の前後を比べる。spawn_agent が free で動かなければ止めて PO へ |
| K8: role_gate.py に、記録の無い合流の命令を合成の入力で渡すと deny が返る | Mac で role_gate.py に JSON を1つ渡した生出力 |
| K9: モデル名が models.env の外に無い | `git grep -n -E 'gpt-5.6-terra|gpt-reserve' -- tools/codex-cli ':!tools/codex-cli/tests'` が models.env だけ |
| K10: GO 名義の点検が新しい名義を通す | クラウドで `node scripts/tests/test-process-artifacts.js` を流し、失敗0件。新しい名義の試験を1件足す（既存の ADR-1003 の試験の並び） |
| K11: 合流の抜け道（`;`・`&&` でつなぐ・`gh api`・`api.github.com`・`gh alias`・記録のファイル名）が全部止まる | test_role_gate.py の該当の試験 |
| K12: 実機で設計担当の見張りが `CXSA_ROLE=lead` を受け取る | K7 と同じ1回の実行で、merge-gate.jsonl か試しの止めの行の role が `lead` になっている。`lead` でなければ止めて設計を見直す |

## 8. リスクと対処

- 台本を書いてから流す道（例: docs の下に台本を書き、その中で合流する）は、命令の文字だけを見る見張りでは止めきれない → 起動指示で禁止する。合流後30日の KPI で、GitHub の合流の記録（Codex の名義の GO 記録がある PR）と merge-gate.jsonl の「通した」行を突き合わせ、合わない合流を数える（0件が目標）。
- 設計担当が Bash の `sed -i` や `cat >` で docs 外を書く道は role_gate で止めきれない → 起動指示で禁止し、審査役が差分の書き手を見る。Claude 側（Grep・Glob を外す）と同じ強さの限界として記録する。
- 審査役に「APPROVE と書け」と頼めば通ってしまう → 審査役は toml の developer_instructions で判定の決まりを固定する。依頼の文で判定を指定することを起動指示で禁止する。Claude 側と同じ残りの弱さ。
- free 契約の使える量の上限で途中で止まる → 止まったら PO に Plus への切り替えを聞く。models.env の1行で Sol に変えられる。
- install.sh の変換を増やしたことで、既存の入れ先が壊れる → `--check` の差分と `--restore <退避>` で戻せる。

## 9. 戻し方

1. Mac: `bash tools/codex-cli/install.sh --restore <退避フォルダ名>`（install のたびに ~/.codex/backups に退避される）。
2. リポジトリ: この PR の merge commit を `git revert -m 1` する PR を作る。

## 10. 外部事例

- 出典: OpenAI Codex の公式リポジトリ（openai/codex、Context7 で 2026-12-29 に確認）。hooks の事件の一覧、SubagentStop の入力、spawn_agent の引数、agents の toml。数値の事例ではなく、仕組みの仕様として使う。
- 同じ形の社内の事例: Claude 側の review-gate（審査役の結果を記録し、合流の命令を止める）。2026-10-22 から動き、`feedback_review_gate_opus_model` の止めが実際に起きている。Codex への適用は今回が初めてで、効き目の数は合流後30日の KPI で測る。
- 他社の数値の事例は使わない。理由: Codex CLI の hooks で合流を止める公開の事例を、数値つきで見つけられなかった（未確認として扱う）。

## 11. 維持の仕組み

- モデルの差し替えは models.env の1行と install.sh。手で ~/.codex を直さない（`--check` で差分が出る）。
- role_gate の記録（merge-gate.jsonl）で、30日間の「記録なしの合流」の回数を数える。
- Codex の版が上がって SubagentStop の形が変わると、記録が書かれず合流が止まる側に倒れる（安全側）。止まったら K7 を流し直す。

## 12. 審査1回目（途中）の指摘と直し

クラウドでの審査1回目（2026-12-29）は途中で止まった。読み取りの検索語に合流の命令の文字が入っていて、クラウドの見張りに止められたため。止まるまでに出た見立ては4点あり、次のとおり直した。

| 指摘 | 直し |
|---|---|
| role_gate は `agent_id` の有無だけで見るため、sol や他のリポジトリの Codex の書き込みも止めてしまう | 起動のとき `CXSA_ROLE` を渡し、`lead` のときだけ書き込みを制限する（§4-3・§4-7） |
| API を使う道や、push と合流をつないだ命令で、合流の見張りを抜けられる | 合流の命令は単独のときだけ通す。`gh api`・`api.github.com` を使う合流と `gh alias` も止める（§4-7 の 2） |
| role_gate.py に偽の入力を渡せば、審査の記録を作れてしまう | 記録の名前を含む命令と、記録の置き場所への書き込みを止める。合流のときは審査役の会話の記録のファイルと照らす（§4-7） |
| 入れ先の表が4行増えるため、`test_install_check.py:14` の「差分: 11件」の試験が落ちる | 15件に直す（§4-11） |
