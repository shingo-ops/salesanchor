---
mode: handoff
---
# 実装カード 便2a: 会社ごとの担当の表を足す（DB だけ）

親: [design.md](./design.md) §3-1・§4（便2a の行）・§6（K4・K8）

- 状態: カード作成済み（2026-12-23 Opus）。
- PO の承認: 2026-12-23 の「離席するので、このセッションだけで最後まで完結させる」「PRマージ、デプロイまで完走させてくれ」。範囲は承認済みの設計 第8版の便2a。
- マージ: `backend/app/ops/tenant_rls_allowlist.py` を変えるので、PO 本人の「GO #番号 先頭の SHA」が要る。委任では代われない。便1の本番での確かめが済むまでマージしない。
- 担当: クラウドの Sonnet（実装）。Opus は審査・PR・マージ判断。
- 本カードの許可・禁止は、過去便の禁止条項をすべて上書きする。
- 区分: A（`migrations/`・`scripts/`・`.github/` を触るため）。

## 0. カード発行前チェック（docs/ai-agents/design-partner.md §5.5 の照合結果）

| 番号 | 項目 | 結果 |
|---|---|---|
| 1 | 記号はバッククォートで囲む | ○ |
| 2 | PR は ready で作る（`--draft` を付けない）と明記 | ○（§5。PR は Opus が作る） |
| 3 | 報告の宛先（完了報告の本文に生出力を全文） | ○（§7） |
| 4 | 1便1目的（表と最初の行だけ。読む側のコードは便2b） | ○ |
| 5 | 起点の明示 | ○（§5 手順1） |
| 6 | PR 欄の書式を良い例と禁止形で示す | 該当なし（実装役は PR を作らない） |
| 7 | 合格基準を出力まで縛る | ○（§6） |
| 8 | 件数の停止には名前を出す手順を対で置く | ○（§5 手順4） |
| 9 | 出力量に上限のないコマンドを使わない | ○ |
| 10 | 報告様式3点 | ○（§7） |
| 11 | 行番号を停止条件にしない（前後の文で探す） | ○ |
| 12 | 停止は不可逆・本番影響のものだけ | ○（§4） |
| 13 | 委任文の定型4点 | ○（§4） |

読んだ節（docs/handoff/design-partner-card-ops/guards/）: 02-db.md・03-file.md・04-worktree.md・05-pr.md・07-migration.md。

基準: origin/main 159380d66（2026-12-23）。

## 1. 目的（便2a で変わること）

- 会社ごとに「翻訳をどの AI に頼むか」を置ける表が1つ増える。
- テナント1と4の行を、今の全社の担当と同じ Gemini で入れる。
- 読む側のコードは変えない。翻訳と秘書の動きは変わらない。

## 2. 触るファイル（これ以外は触らない）

| ファイル | 何をする |
|---|---|
| `migrations/20261223_100000_create_ai_job_tenant_assignments.sql`（新規） | §3-1 |
| `scripts/run_all_migrations.sh` | 上の手順を `run_sql` で登録する。場所は `# 実行済みの記録の集計（段5 5-3）` のコメントのすぐ上 |
| `migrations/20261024_100300_create_ai_cloud_views.sql` | 分類を1行足す（§3-2） |
| `scripts/migration-guard/reference-allowlist.tsv` | 上のファイルの sha256 と理由の欄を直す（§3-2） |
| `.github/workflows/migration-guard.yml` | `PUBLIC_TABLES` に `ai_job_tenant_assignments` を足す |
| `.github/workflows/migration-test.yml` | 前提の手順を先に流す step を1つ足す（§3-3） |
| `backend/app/ops/tenant_rls_allowlist.py` | `PUBLIC_TABLES_WITHOUT_RLS` に2つ足す（§3-4） |
| `backend/tests/ops/test_ai_job_assignments_db.py` | 試験を足す（§3-5） |
| `backend/tests/ops/test_ai_cloud_views.py` | 新しい表を試験に足す（§3-5） |
| `backend/tests/test_shared_db_cleanup_lock_guard.py` | 後片付けの文を書く新しい試験を `_REVIEWED` に登録する |

触らないもの: 今ある `migrations/`（分類表の1本を除く）・`backend/app/services/ai_assignment.py`・ほかの `backend/app/`・`frontend/`・`secretary-codex/`・`docker-compose.yml`・`deploy.yml`・設計文書。

## 3. 作るものの決まり（design.md が正。食い違えば design.md に従い、報告する）

### 3-1. 手順のファイル

冒頭に、目的・設計の場所・流し直しても壊れない理由・戻し方をコメントで書く。形は `migrations/20261103_120000_create_ai_job_assignments.sql` に合わせる。全体を `BEGIN;` と `COMMIT;` で囲む。中身は次の順。

1. 表 `public.ai_job_tenant_assignments`（`CREATE TABLE IF NOT EXISTS`）

| 列・決まり | 中身 |
|---|---|
| `tenant_id` | `INTEGER NOT NULL REFERENCES public.tenants(id) ON DELETE CASCADE` |
| `job_key` | `TEXT NOT NULL` |
| `choice_id` | `INTEGER NOT NULL` |
| `updated_by` | `INTEGER NULL REFERENCES public.users(id) ON DELETE SET NULL` |
| `updated_at` | `TIMESTAMPTZ NOT NULL DEFAULT now()` |
| 主キー | `(tenant_id, job_key)` |
| `ai_job_tenant_assignments_job_key_check` | `job_key` は `translation_inbound`・`translation_inbound_escalation`・`translation_outbound` だけ |
| `ai_job_tenant_assignments_choice_fkey` | `(choice_id, job_key)` → `public.ai_job_choices (id, job_key)` |

2. `public.ai_job_assignment_history` に `tenant_id INTEGER NULL` を足す（`ADD COLUMN IF NOT EXISTS`）。外部キーは付けない。空は全社。理由をコメントに書く（付けると、追記だけの見張りが会社の削除を止める）。
3. `public.ai_job_assignment_history_guard()` を `CREATE OR REPLACE` する。今の中身に `AND NEW.tenant_id IS NOT DISTINCT FROM OLD.tenant_id` を足すだけ。例外の文は変えない。トリガーは作り直さない。
4. 選択肢を3件足す: 翻訳の3つの `job_key` × `codex` / `gpt-5.6-terra`。`ON CONFLICT DO NOTHING`。
5. 会社の行を足す。`public.tenants` と `public.ai_job_assignments` をつないだ `INSERT … SELECT` にする。会社は 1 と 4、`job_key` は翻訳の3つ。`choice_id` は全社の行の値を写す。AI やモデルの名前は書かない。`ON CONFLICT (tenant_id, job_key) DO NOTHING`。
6. 権限。`salesanchor_app` がある時だけ動く `DO` の塊に入れる。`GRANT SELECT, INSERT, UPDATE` のあとに `REVOKE DELETE`。

戻し方のコメントに書くこと: 先に便2b のコードを戻す。会社の行が ChatGPT を指していても、表を外せば全社の行（Gemini）に戻る。流すのは PO。履歴の列 `tenant_id` と `codex` の選択肢は残してよい。

### 3-2. AI 相談係の分類表

- `('public','ai_job_choices',ARRAY['provider'],…)` の行のすぐ後に、次の1行を足す。
  `('public','ai_job_tenant_assignments',ARRAY['job_key'],'allow','値の決まり ai_job_tenant_assignments_job_key_check で値が限られる'),`
- 同じファイルに件数や一覧の写しがあれば、それも合わせる。
- `scripts/migration-guard/reference-allowlist.tsv` のこのファイルの行だけを直す。sha256 は直した後のファイルを測った値。最後の欄の末尾に ` / inbox-translation-chatgpt card-bin2a（分類1行追加: ai_job_tenant_assignments.job_key）` を足す。区切りはタブのまま。

### 3-3. `migration-test.yml`

- 同じファイルの「変更 SQL の前提の移行を先に実行（ai_cloud_meta・ai_reader_cloud）」の step と同じ形で、1つ足す。
- 条件は、変えた手順に `migrations/20261223_100000_create_ai_job_tenant_assignments.sql` が入っている時。
- 先に流すのは `migrations/20260930_150000_create_llm_usage_events.sql`、次に `migrations/20261103_120000_create_ai_job_assignments.sql`。
- この2本がさらに前提を要する時は、実物を読んで足し、報告に書く。

### 3-4. `tenant_rls_allowlist.py`

`PUBLIC_TABLES_WITHOUT_RLS` に2つ足す。理由に書いてよいのは次の事実だけ。

- `ai_job_tenant_assignments`: 会社ごとの AI の担当。書くのはスーパー管理者の口だけ、読むのは `get_ai_assignment` とスーパー管理者の口だけにする設計（ADR-1058 の追記）。会社の画面からは読み書きしない。
- `ai_job_assignment_history`: 担当を変えた記録。`tenant_id` が空の行は全社の担当。スーパー管理者の口だけが読み書きする。

### 3-5. 試験

今ある試験の期待の数（17 と 20）は変えない。`test_ai_job_assignments_db.py` に次を足す。流す順は、段1a → 秘書の選択肢 → 新しい手順。

| 番号 | 確かめること |
|---|---|
| i | 会社 1・4 と、対象でない会社（例: 2）がある DB で、選択肢 23 件・会社の行 6 件。6行の `choice_id` は全社の行と同じ。対象でない会社の行は 0。全社の担当5つは変わらない。もう一度流しても同じ |
| j | 会社の行を `codex` に変えてから流し直しても、`codex` のまま |
| k | 会社が無い DB で流しても落ちず、会社の行は 0 |
| l | `secretary_intent` の行は入らない。`job_key` が違う選択肢の番号も入らない |
| m | 履歴の `tenant_id` を書き換えられない（値→別の値・値→空・空→値）。`users` を消した時の `changed_by` の NULL 化は通る。その時 `tenant_id` は残る |
| n | 会社を消すと会社の行は消え、履歴の行と `tenant_id` は残る |
| o | 役 `salesanchor_app` がある時、SELECT・INSERT・UPDATE はでき、DELETE の権限が無い。先に既定の権限で4つ付く状態を作って確かめる（`has_table_privilege`） |

- 役はクラスタ全体で1つなので、作り方と消さない決まりは `backend/tests/ops/test_ops_case_db.py` の前例に合わせる。
- `test_ai_cloud_views.py` は、`_AI_JOB_CLASSIFIED` に `("ai_job_tenant_assignments", "job_key")` を足して数を 8 にする。`new_tables` に表の名前を足し、新しい手順も2回流す。docstring の数も直す。
- `_REVIEWED` の分類と理由は、同じファイルの既存の行に合わせる。

## 4. 守ること

- 本番・テスト場・外のサービスに触らない。鍵やお客さんの情報を読まない・書かない。
- 試験を弱めない。スキップの印を足さない。`--no-verify` を使わない。
- 見張りに止められたら、言い換えや別の道具で回り込まない。止めた文と操作を報告する。
- 続行してよい時: 行番号のずれ、書式の直し、このカードに書いた範囲の試験の直し。
- 止まって聞く時: §2 の表に無いファイルを変えないと通らない、設計と実物が食い違う、今ある表や行を消す・書き換える必要が出た。
- 別の担当を起動しない。Haiku を使わない。PR を作らない。マージしない。

## 5. 手順

1. 枝 `release/inbox-translation-bin2a-db` を取得し、`scripts/new-worktree.sh` で作業場所を作る。clone のままの場所で commit しない。
2. `./scripts/dev/executor-preflight.sh` を流す。期待: 終了コード 0。
3. §2・§3 のとおりに書く。
4. 試験を流す。落ちた時は、落ちた試験の名前を全部出す。
   - `backend/tests/ops/test_ai_job_assignments_db.py`・`backend/tests/ops/test_ai_cloud_views.py`・`backend/tests/test_shared_db_cleanup_lock_guard.py`（本物の PostgreSQL が要る。`RLS_ADMIN_DATABASE_URL` は使い捨ての DB に向ける）
   - `python3 scripts/check-migration-value-writes.py diff origin/main HEAD --check all`
   - `python3 -m unittest scripts.tests.test_migration_value_writes`
   - `ruff check` と `ruff format --check`（変えた Python だけ。版は CI と同じ物）
   - `bash -n scripts/run_all_migrations.sh`
   - `git diff --check origin/main...HEAD`
5. PostgreSQL を用意できない時は、できなかった操作と出力を書き、「DB の試験は未実行」と報告する。飛ばされた試験を合格と書かない。
6. commit して push する。PR は Opus が ready で作る。

## 6. 受入条件

| 基準 | 検証方法 | 担当 |
|---|---|---|
| 選択肢 23 件・会社の行 6 件・全社の担当5つは不変 | 試験 i | 実装役・CI |
| 流し直しで会社の担当が戻らない | 試験 j | 実装役・CI |
| 会社の無い DB で落ちない | 試験 k と CI の migration-test | 実装役・CI |
| 履歴の会社の番号を書き換えられない | 試験 m | 実装役・CI |
| 会社の削除が止まらない | 試験 n | 実装役・CI |
| アプリの役に DELETE が無い | 試験 o | 実装役・CI |
| 変えたファイルが §2 の表の 10 個とこのカード・作業台帳だけ | `git diff --name-only origin/main...HEAD` | Opus |
| 本番に6行・全社の担当は不変 | 反映の後の読み取り | Opus |

## 7. 報告

- 受領確認: 受け取ったら最初に「カード 便2a を受領」と1行書く。
- 1行目に「便2a の報告」と書き、次の行を `DONE`・`BLOCKED:`・`NEEDS_DECISION:` のどれかで始める。
- 書くこと: 先頭の SHA、変えたファイルの一覧、手順4の命令ごとの生出力と終了コード、設計と違えた所、未確認のこと。
- 最後の行は「報告おわり」。

END OF CARD
