---
mode: handoff
---
# 実装カード 便1: ロールを全社1か所に置く表を6つ作る

親: `docs/handoff/role-shared-master/design.md`／現状の記録: `docs/handoff/role-shared-master/recon.md`／決定: ADR-1104

- 状態: カード作成済み（2027-01-02 Opus）・PO 実装承認済み（2027-01-02。原文は design.md「PO の言葉」の最後）。
- 担当: クラウドの Sonnet（実装）。Opus は審査・GO・マージ判断。
- 本カードの許可・禁止は、過去のカードの禁止条項をすべて上書きする。
- 区分: A（`migrations/` と `scripts/` を触るため。ADR-1015）。

## 0. カード発行前チェック（docs/ai-agents/design-partner.md §5.5 の照合結果）

| 番号 | 項目 | 結果 |
|---|---|---|
| 1 | 記号はバッククォートで囲む | ○ |
| 2 | PR は ready で作ると明記 | ○（§6。PR は Opus が作る） |
| 3 | 報告の宛先 | ○（§7） |
| 4 | 1つのPRに1つの目的 | ○（表と標準の値の元だけ。読み書きの切り替えは次の便） |
| 5 | 起点の明示（枝と取り込み元） | ○（§5 手順1） |
| 6 | PR 欄の書式 | ○（§6） |
| 7 | 合格基準を出力まで縛る | ○（§5 手順5） |
| 8 | 件数の停止には名前を出す手順を対で置く | ○（§5 手順5） |
| 9 | 出力量に上限のないコマンドを使わない | ○ |
| 10 | 報告様式3点 | ○（§7） |
| 11 | 行番号を停止条件にしない | ○（行番号は目印。前後の文で探す） |
| 12 | 停止は不可逆・本番影響のものだけ | ○（§4） |
| 13 | 委任文の定型4点 | ○（§4） |

読む節（docs/handoff/design-partner-card-ops/guards/）: 00-common.md・02-db.md・04-worktree.md・07-migration.md・10-executor.md。

## 1. 目的

- ロール・ロールの権限・人の割当を、会社ごとの写しから全社1か所の表へ移すための置き場を作る。
- この便では表と、標準の値の元のファイルだけを作る。画面も権限の動きも、今と変わらない。
- 他社の行が見えないこと、他社のロールを付けられないことを、DB が守る。

## 2. 触るファイル（これ以外は触らない）

| ファイル | 何をする |
|---|---|
| migrations/20270102_200000_create_shared_role_tables.sql（新規） | 表6つ・決まり・行の見え方・引き金・許可。値は0行 |
| scripts/db/seed_shared_roles.sql（新規） | 標準の値の元（§3-5） |
| `scripts/run_all_migrations.sh` | `run_sql` の並びの最後に、注釈1行と1行を足す |
| `.github/workflows/migration-guard.yml` | `PUBLIC_TABLES` に6つの表の名前を足す |
| `scripts/migration-guard/protected-tables.txt` | 6つの表の名前を足す（経緯の注釈は customer_statuses の時と同じ形） |
| `migrations/20261024_100300_create_ai_cloud_views.sql` | 分類を6列分足す・行数の注釈を直す |
| `scripts/migration-guard/reference-allowlist.tsv` | 上のファイルの sha256 と decision_ref を直す |
| `docs/handoff/cloud-case-ai/stage1-column-class.tsv` | 同じ分類を6行足す |
| `backend/tests/ops/test_ai_cloud_views.py` | 直書きの行数を足した分だけ増やす・分類の試験を1つ足す |
| backend/tests/test_shared_role_tables_pg.py（新規） | 表と標準の値の元の試験 |
| `backend/tests/test_shared_db_cleanup_lock_guard.py` | 新しい試験を登録（この試験が求めた時だけ） |
| `scripts/tests/test_migration_value_writes.py` | 6表への値の書き込みが落ちる試験を足す。表の数の直書きがあれば直す |

触らないもの: アプリのコード（`backend/app/` 全部）・画面・会社の区画の `roles` などの表・`deploy.yml`・ADR と design.md・本番のデータ。

## 3. 作るものの決まり

### 3-1. 移行の形

- 文の元: `docs/handoff/role-shared-master/proof/01-tables.sql`（手元の PostgreSQL 16 で合格済み）。表・列・一意・守り・引き金の中身はこれに合わせる。違う作りが要ると分かったら `NEEDS_DECISION:` で止まる。
- 書き方の手本: `migrations/20270101_200000_create_translation_term_tables.sql`。次の点を文の元から直す。
  1. 方針は `DO` の繰り返しでなく、表ごとに静的に書く。`DROP POLICY IF EXISTS` の後に `CREATE POLICY`。名前は `表の名前_select` など。
  2. 引き金は `DROP TRIGGER IF EXISTS` の後に `CREATE TRIGGER`。名前は4表とも `trg_role_usable`。
  3. 6表と全部の列に日本語の COMMENT を書く。
  4. `salesanchor_app` がある時だけ、6表に SELECT・INSERT・UPDATE・DELETE、連番3つに USAGE と SELECT を許す。
  5. `public.tenants(id)` への外部キーは6表とも `ON DELETE CASCADE`（会社を消す受け口が途中で止まらないため。用語カードと同じ）。
  6. 一意と CHECK には名前を付ける（`uq_…`・`ck_…`）。`user_roles` は会社と人の組で引く。一意 `(tenant_id, user_id, role_id)` がその索引を兼ねる。`role_id` だけの索引を `user_roles` に1つ足す。
- 何度流しても同じ結果になる。値は1行も入れない。表や列を消す文を書かない。
- 登録は `run_sql` の並びの最後。「実行済みの記録の集計」より上。注釈は `# role-shared-master 便1: …` の1行。

### 3-2. 6つの表の守り

| 表 | 読む | 足す・直す・消す |
|---|---|---|
| `roles`・`role_permissions` | 会社の番号が空の行と自社の行 | 空の行は運営の印がある時だけ。番号のある行は自社だけ |
| `role_permission_customizations`・`user_roles`・`role_discord_links` | 自社の行 | 自社の行 |
| `role_allowed_tenants` | 全部 | 運営の印がある時だけ |

6表とも `ENABLE` と `FORCE ROW LEVEL SECURITY`。

### 3-3. 守る表の一覧と点検

`protected-tables.txt` に足した後、`repo` の点検は違反0件のまま（手元で確かめ済み）。数が変わる試験や文書の直書きがあれば、数だけ直す。

### 3-4. 分類（`ai_cloud`）

| 表（public） | 列 | 分類 | 理由の欄 |
|---|---|---|---|
| roles | code・name・color・description・system_key | mask | 空 |
| role_discord_links | discord_role_id | mask | 空 |

`migrations/20261024_100300_create_ai_cloud_views.sql` の `('public', …)` の並びの、表の名前の順に合う所へ足す。ほかの列も分類が要ると試験が示したら、既にある `tenant_*` の同じ列の分類にそろえ、行数も合わせる。`reference-allowlist.tsv` は、直した後の sha256 を2列目に入れ、4列目の末尾に ` / role-shared-master 便1（分類の追加: roles・role_discord_links）` を足す。

### 3-5. 標準の値の元 `scripts/db/seed_shared_roles.sql`

- 全部を1つの `DO $$ … $$;` にまとめる（プログラムからも1回の実行で流せるように）。`BEGIN` と `COMMIT` は書かない。
- 最初に、会社の番号が空のロールが1件でもあれば `RAISE NOTICE` して何もせず終える。画面で直した標準を上書きしないため。`ON CONFLICT … DO UPDATE` は使わない。
- 運営の印は `set_config('app.is_operator', 'true', true)` で付け、終わりに元の値へ戻す。
- 入れる物は3つ。値は `backend/app/services/tenant.py` の `DEFAULT_ROLES` と1字も違わないこと。
  1. 共通のロール7件（名前・色・順位・説明・is_system・system_key）。code は オーナー=owner、システム管理者=admin、マネージャー=manager、営業=sales、CS=cs、仕入れ=purchasing、発送=shipping。
  2. 標準の権限。オーナーは `public.permissions` の全部、システム管理者は `system.manage` 以外の全部、ほかの5つは `DEFAULT_ROLES` の鍵の一覧。権限は鍵で引いて番号にする。
  3. システム管理者を使える会社2行（会社1と会社4）。`public.tenants` にその会社がある時だけ入れる。
- 一覧の鍵が `public.permissions` に無い時は、無い鍵を `RAISE WARNING` で全部出し、ある分だけを入れる。
- 最後に、入れた数（ロール・権限・使える会社）を `RAISE NOTICE` で出す。
- 冒頭の注釈に、次の3つを書く: 標準の値の元はこのファイルだけ／最初の1回だけ効く／更新の自動の流れ（`run_all_migrations.sh`・`deploy.yml`）から呼ばない。

### 3-6. 試験

手本: `backend/tests/test_translation_term_tables_pg.py`（`needs_ci_pg`・`pg`・`_app_conn`・`_setup` の形）。表の定義を試験に写さず、本物の移行を流す。見え方は必ず `salesanchor_app` でつないで確かめる。

1. 移行を2回流しても通り、列・一意・索引・方針・引き金の数が変わらず、6表とも0行。
2. 会社A・会社B・共通で、読む・足す・直す・消すが §3-2 の表どおり。他社の行は0件（K9）。
3. 会社の番号も運営の印も無い時、共通の行だけが見え、会社の行は0件。足すことはできない。
4. 他社のロール・使えない会社のシステム管理者を、`user_roles`・`role_permissions`・`role_permission_customizations`・`role_discord_links` に付けると断られる。会社1ならシステム管理者を付けられる（K8 の表の分）。
5. 共通のロールと会社のロールの一意。共通どうしの同じ名前・同じ会社の同じ名前は断られ、別の会社の同じ名前は通る。code の無い共通ロールと、code のある会社のロールは断られる。
6. `role_permissions` は、標準どうしの同じ組も断られる（空どうしを同じとみなす）。
7. 会社を消すと、その会社の行だけが消え、共通の行は残る。
8. 標準の値の元を流す。7件・会社2行が入り、ロールごとの名前・色・順位・説明・is_system・system_key・権限の鍵の組が `DEFAULT_ROLES` と全部一致する（`public.permissions` にある鍵の範囲で）。足りない鍵があれば、試験の中で `public.permissions` に足してから比べる。
9. 標準の権限を1件消し、色を1つ変えてから、もう1度流しても、消した物が戻らず、変えた色も戻らない。
10. design.md「権限の決まり方」の SQL（`docs/handoff/role-shared-master/proof/03-effective.sql`）で、標準に権限を1件足すと印の無い会社の人に効き、印のある会社の人には効かない（K4）。印を付けて権限を0件にすると0件のまま。印と自社の行を消すと標準に戻る（K5 の表の分）。
11. 6表が RLS の点検の対象に入る。1つずつ RLS を外すと点検が失敗し、戻すと通る。
12. `scripts/run_all_migrations.sh` と `.github/workflows/deploy.yml` の中に `seed_shared_roles` の文字が無い。

`backend/tests/ops/test_ai_cloud_views.py`: `test_t10_translation_term_columns_are_classified_on_bootstrapped_db` と同じ形で、新しい列に分類の行があり漏れが0件の試験を足す。
`scripts/tests/test_migration_value_writes.py`: 6表のそれぞれへ値を書く移行の例が、確認7で落ちる（K12）。

## 4. 作業の決まり

- 止まるのは、取り消せない操作・本番に影響する操作が要る時、設計と違う作りが要る時だけ。数や行番号の食い違いは記録して続ける。
- フックや権限に止められたら、言い換えや別の道具で通さない。止まって報告する。
- 長い待ちと、入力待ちになる命令は使わない。ファイルは Read・Edit・Write だけで書く。
- 消す命令は使わない。掃除は不要。
- SQL は試験の中だけで流す。データベースを立ち上げない。PostgreSQL の試験は skipped でよい（GitHub の自動確認で確かめる）。
- PR は作らない。active-work.d のファイルは commit しない。--no-verify は使わない。
- 推測で決めない。分からない時は `NEEDS_DECISION:` で終える。
- 1つの発言は600文字以内。

## 5. 手順

手順1 作業場所を作る
    cd "$(git rev-parse --show-toplevel)" && git fetch origin
    cd "$(git rev-parse --show-toplevel)" && bash scripts/new-worktree.sh release/role-shared-master-design
    cd 作業場所 && git merge --no-edit origin/release/role-shared-master-design
    期待する出力: 作られた作業場所の絶対パス。以後「作業場所」はこのパスに読み替える。

手順2 前の点検
    cd 作業場所 && ./scripts/dev/executor-preflight.sh
    期待する出力: 失敗が GitHub API と `gh` だけなら、記録して続ける。

手順3 §3-1 から §3-6 を作る。

手順4 試験を流す（Python の置き場は、作業場所の外の /tmp/venv-role1 に作る）
    cd 作業場所 && uv venv --python 3.12 /tmp/venv-role1
    cd 作業場所 && uv pip install --python /tmp/venv-role1/bin/python -r backend/requirements.txt -r backend/requirements-dev.txt
    cd 作業場所/backend && /tmp/venv-role1/bin/python -m pytest tests/test_shared_role_tables_pg.py tests/test_shared_db_cleanup_lock_guard.py tests/ops/test_ai_cloud_views.py ../scripts/tests/test_migration_value_writes.py -q
    cd 作業場所 && /tmp/venv-role1/bin/python scripts/check_test_schema_dup.py
    期待する出力: 失敗0件。skipped は数と理由を報告に書いて続ける。2つ目は exit 0。

手順5 commit して、差分を点検する
    触ったファイルの名前を1つずつ指定して `git add` する。scripts/db/seed_shared_roles.sql だけは `.gitignore` の `*.sql` に当たるので、`git add -f` でこの1本を指定する（許可済み。`docs/handoff/` の SQL と同じ扱い）。`.gitignore` は直さない。
    commit 文は Write でファイルに書く。1行目は `feat: ロールを全社1か所に置く表を6つ作る`、末尾は `Co-Authored-By: Claude Sonnet 5.6 <noreply@anthropic.com>`。`git commit -F` で流す。
    cd 作業場所 && git show --numstat --format=%H HEAD
    期待する出力: §2 の表のファイルだけ。表に無いファイルがあれば、名前と理由を報告に書く。
    cd 作業場所 && /tmp/venv-role1/bin/python scripts/check-migration-value-writes.py diff origin/main HEAD --check 7
    cd 作業場所 && /tmp/venv-role1/bin/python scripts/check-migration-value-writes.py diff origin/main HEAD --check 8
    cd 作業場所 && /tmp/venv-role1/bin/python scripts/check-migration-value-writes.py repo
    期待する出力: 7 と repo は exit 0。8 は、新しい移行が6表の名前を書くので当たることがある。当たったら、出た行と、`ALLOW_PATTERN` が通す形を報告し、customer_statuses を作った移行がどう通ったかに合わせて `reference-allowlist.tsv` に1行足す（4列目は `ADR-1104 / docs/handoff/role-shared-master/design.md`）。

手順6 push（PR は作らない）
    cd 作業場所 && git push -u origin HEAD
    cd 作業場所 && git ls-remote origin release/role-shared-master-design
    期待する出力: 手順5 の commit と同じ番号。

## 6. 受入条件

| 基準 | 検証方法 |
|---|---|
| 他社の行が0件見える。他社のロールを付けられない（K9 の表の分） | 本物の PostgreSQL の試験 2〜4 |
| システム管理者は会社1と4だけ（K8 の表の分） | 本物の PostgreSQL の試験 4 |
| 標準の変更が、印の無い会社だけに届く（K4）。0件にしても戻らず、標準に戻せる（K5 の表の分） | 本物の PostgreSQL の試験 10 |
| 標準の値が今の定数と全部同じ。2度目は何もしない | 本物の PostgreSQL の試験 8・9 |
| 移行の文で6表へ値を書くと落ちる（K12） | 点検の試験 |
| 本番の画面と権限は変わらない | `backend/app/` の差分0件。反映後に本番の読み取りで6表が0行 |

PR について（Opus が作る。実装役は作らない）: ready で作る。`migrations/` を含むので、マージは GO の記録まで待つ（ADR-136・ADR-1003）。

## 7. 報告

- 受領確認: 受け取ったら最初に「カード 便1 を受領」と、目的を1行で書く。
- 次の行に「照合結果: 」と書き、読む節のどれを読み、このカードと食い違いがあったかを1行で書く。
- 最後の答えは2000字以内。大事な物から書く: push した commit の番号、試験の結果の数、§6 の各行をどの試験で確かめたか、決まりと違った点。
- 止まったときは「止まった手順の番号／最後に実行したコマンド／止まった理由」と生出力を書いて終える。
- 最後の行に `DONE`、止まったら `BLOCKED: 理由`、判断が要るなら `NEEDS_DECISION: 内容` と書く。

END OF CARD
