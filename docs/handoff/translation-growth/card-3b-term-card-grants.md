---
mode: handoff
---
# 実装カード PR3b: 用語カードの行を消す許可を、アプリの役割から外す

親: `docs/specs/inbox/translation-glossary/design.md` §2-2・§4・§8／現状の記録: `docs/handoff/translation-growth/recon.md`／決定: ADR-1101／前のカード: `docs/handoff/translation-growth/card-3-term-card-tables.md` §3-4

- 状態: カード作成済み（2027-01-01 Opus）・PO 実装承認済み（2026-12-31 チャットで「1」。段1を作り、テストして本番に出すところまで）。
- 担当: クラウドの Sonnet（実装）。Opus は審査・GO・マージ判断。
- 本カードの許可・禁止は、過去のカードの禁止条項をすべて上書きする。
- 区分: A（`migrations/` と `scripts/` を触るため。ADR-1015）。

## 0. カード発行前チェック（docs/ai-agents/design-partner.md §5.5 の照合結果）

| 番号 | 項目 | 結果 |
|---|---|---|
| 1 | 記号はバッククォートで囲む | ○ |
| 2 | PR は ready で作ると明記 | ○（§6。PR は Opus が作る） |
| 3 | 報告の宛先 | ○（§7） |
| 4 | 1つのPRに1つの目的 | ○（許可を1つ外すだけ） |
| 5 | 起点の明示（枝と取り込み元） | ○（§5 手順1） |
| 6 | PR 欄の書式 | ○（§6） |
| 7 | 合格基準を出力まで縛る | ○（§5 手順4・5） |
| 8 | 件数の停止には名前を出す手順を対で置く | ○（§5 手順5） |
| 9 | 出力量に上限のないコマンドを使わない | ○ |
| 10 | 報告様式3点 | ○（§7） |
| 11 | 行番号を停止条件にしない | ○（行番号は目印。前後の文で探す） |
| 12 | 停止は不可逆・本番影響のものだけ | ○（§4） |
| 13 | 委任文の定型4点 | ○（§4） |

読んだ節（docs/handoff/design-partner-card-ops/guards/）: 00-common.md・04-worktree.md・05-pr.md・07-migration.md。

基準: origin/main e9854ebe7。

## 1. 目的

- 前のカード §3-4 は「カードを消す許可は作らない」と決めた。本番では、アプリの役割 `salesanchor_app` にその許可が付いていた（2027-01-01 の読み取りで確認）。
- 原因: `migrations/20260605_030000_create_salesanchor_app_role.sql` が、新しい表に4つの許可を自動で付ける。表を作る移行は、足す文だけで外す文が無かった。
- 今も行は消せない（消す方針が無く、RLS が止める）。許可も外して、守りを2重にする。
- 試験の土台には自動の許可が無く、違いを見つけられなかった。土台を本番と同じにする。

## 2. 触るファイル（これ以外は触らない）

| ファイル | 何をする |
|---|---|
| migrations/20270101_210000_revoke_translation_term_cards_app_delete.sql（新規） | 許可を1つ外す |
| `scripts/run_all_migrations.sh` | `run_sql` の並びの最後に1行足す |
| `backend/tests/test_translation_term_tables_pg.py` | 土台に自動の許可を入れ、許可の試験を1つ足す |
| `backend/tests/test_shared_db_cleanup_lock_guard.py` | 新しい試験を登録（この試験が求めた時だけ） |

触らないもの: 流し終えた移行（`migrations/20270101_200000_create_translation_term_tables.sql` を含む）・アプリのコード（`backend/app/` 全部）・画面・自動で許可を付ける仕組みそのもの・ほかの表の許可・`deploy.yml`・ADR と仕様書・本番のデータ。

## 3. 作るものの決まり

### 3-1. 移行

- 手本: `migrations/20261223_100000_create_ai_job_tenant_assignments.sql` の末尾の「権限」の部分。
- `BEGIN`〜`COMMIT`。`salesanchor_app` がある時だけ、`public.translation_term_cards` の DELETE の許可を外す文を1つ流す。ほかの文は書かない。
- 表・列・行・方針は変えない。語の表 `translation_term_words` の許可も変えない（語は消せる決まり）。
- 冒頭の注釈に、なぜ（自動で4つ付く）、設計の場所、何度流しても同じこと、戻し方（同じ許可を付け直す1文）を書く。戻し用のファイルは作らない。
- 登録は `20270101_200000_create_translation_term_tables.sql` の行の次。「実行済みの記録の集計」より上。注釈は `# translation-growth PR3b: …` の1行。

### 3-2. 試験

- `_setup` で、表を作る移行を流す前に、`public` に作る表へ4つの許可が `salesanchor_app` に自動で付く設定を入れる。文の形は `backend/tests/ops/test_ai_job_assignments_db.py` の、新しい表に自動で付く状態の試験にそろえる。役割は作らない（この試験では既にある）。この設定は使い捨ての DB の中だけに効く。
- `_setup` は、表を作る移行を2回流した後に、新しい移行も2回流す。
- 新しい試験 `test_app_role_cannot_delete_cards_even_with_default_privileges` を足す。確かめること:
  1. 前提: 自動の許可の登録に4つがある（手本と同じ読み方）。
  2. `has_table_privilege` で、カードは読む・足す・直すが真、消すが偽。語は4つとも真。
  3. `salesanchor_app` でつなぎ、自社のカードを消そうとすると `42501` で断られる。
  4. 表を作る移行をもう一度流しても、2の結果が変わらない。
- 既存の試験の期待値は変えない。落ちる物があれば、名前と理由を報告に書く。

## 4. 作業の決まり

- 止まるのは、取り消せない操作・本番に影響する操作が要る時、設計と違う作りが要る時だけ。数や行番号の食い違いは記録して続ける。
- フックや権限に止められたら、言い換えや別の道具で通さない。止まって報告する。
- 長い待ち（sleep）と、入力待ちになる命令は使わない。ファイルは Write / Edit で書く。
- 消す命令は使わない。掃除は不要。Python は python3.12 を使う。
- SQL は試験の中だけで流す。データベースを作らない・立ち上げない。PostgreSQL の試験は skipped でよい（GitHub の自動確認で確かめる）。
- PR は作らない。active-work.d のファイルは commit しない。
- 推測で決めない。分からない時は `NEEDS_DECISION:` で終える。

## 5. 手順

手順1 作業場所を作る
    cd "$(git rev-parse --show-toplevel)" && git fetch origin
    cd "$(git rev-parse --show-toplevel)" && bash scripts/new-worktree.sh release/translation-term-grants --claude
    cd 作業場所 && git merge origin/release/translation-term-grants
    期待する出力: 作られた作業場所の絶対パス。以後「作業場所」はこのパスに読み替える。末尾の `Input must be provided` のエラーは無害。

手順2 前の点検
    cd 作業場所 && ./scripts/dev/executor-preflight.sh
    期待する出力: 失敗が GitHub API と `gh` だけなら、記録して続ける。

手順3 §3-1 と §3-2 を作る。

手順4 試験を流す

- 下の4行は1行ずつ別々の呼び出しで流す。「作業場所」は絶対パスの文字をそのまま書き、変数を使わない。Python の見張りは、3.12 の置き場が先に出来ていて、場所が文字で書かれている時だけ通す（`scripts/agent-hooks/cloud/python_version_guard.py`）。
- `backend/.venv` は git の対象外。commit に入れない。

    cd 作業場所/backend && python3.12 -m venv 作業場所/backend/.venv
    cd 作業場所/backend && 作業場所/backend/.venv/bin/python -m pip install -q -r requirements.txt -r requirements-dev.txt
    cd 作業場所/backend && 作業場所/backend/.venv/bin/python -m pytest tests/test_translation_term_tables_pg.py tests/test_shared_db_cleanup_lock_guard.py -q
    cd 作業場所 && python3.12 scripts/check_test_schema_dup.py
    期待する出力: 失敗0件。skipped は数と理由を報告に書いて続ける。最後の行は exit 0。この形でも見張りに止められたら、そこで止まって報告する。

手順5 commit して、差分を点検する
    cd 作業場所 && git add -A
    commit 文は Write でファイルに書き（1行目は `fix: 用語カードの行を消す許可をアプリの役割から外す`。末尾に `Co-Authored-By: Claude Sonnet 5.6 <noreply@anthropic.com>`）、`git commit -F` で流す。
    cd 作業場所 && git log -1 --stat
    期待する出力: §2 の表のファイルだけ。表に無いファイルがあれば、名前と理由を報告に書く。
    cd 作業場所 && python3.12 scripts/check-migration-value-writes.py diff origin/main HEAD --check 7
    cd 作業場所 && python3.12 scripts/check-migration-value-writes.py diff origin/main HEAD --check 8
    cd 作業場所 && python3.12 scripts/check-migration-value-writes.py repo
    期待する出力: 3つとも exit 0。

手順6 push（PR は作らない）
    cd 作業場所 && git push -u origin HEAD
    cd 作業場所 && git ls-remote origin release/translation-term-grants
    期待する出力: 手順5 の commit と同じ番号。

## 6. 受入条件

| 基準 | 検証方法 |
|---|---|
| 自動の許可がある DB でも、アプリの役割にカードを消す許可が無い | 本物の PostgreSQL の試験（§3-2 の2・3） |
| カードの読む・足す・直すと、語の4つの許可は残る | 同じ試験の2と、既存の見え方の試験 |
| 何度流しても同じ | 試験の2回流し＋§3-2 の4 |
| 本番で許可が外れている | 反映の後に Opus が本番の許可を読む |

PR について（Opus が作る。実装役は作らない）:

- ready（Draft にしない）で作る。本文は `scripts/dev/validate-pr-body.sh` に標準入力で渡して合格を確かめる。
- 欄の良い例: `触るファイル: scripts/run_all_migrations.sh, backend/tests/test_translation_term_tables_pg.py`（1行・カンマ区切り）。禁止形: 箇条書き／ファイル名の後ろの注記。
- `migrations/` を含むので、マージは GO の記録まで待つ（ADR-136・ADR-1003）。

## 7. 報告

- 受領確認: 受け取ったら最初に「カード PR3b を受領」と1行書く。
- 報告の冒頭に「本報告はカード PR3b（消す許可を外す）の実行結果である」と書く。
- 最後の答えは2000字以内。大事な物から書く: push した commit の番号、試験の結果の数、§6 の各行をどの試験で確かめたか、決まりと違った点。
- 止まったときは「止まった手順の番号／最後に実行したコマンド／止まった理由」と生出力を書いて終える。
- 最後の行に `DONE`、止まったら `BLOCKED: 理由`、判断が要るなら `NEEDS_DECISION: 内容` と書く。

END OF CARD
