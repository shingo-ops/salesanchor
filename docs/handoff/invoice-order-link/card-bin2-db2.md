---
mode: handoff
---

# カード 便2-DB2 — 注文にトラブルの理由を残す列を足す

- 枝: `release/invoice-order-link-bin2-db2`（作成済み。このカードを含む commit が先頭にある）
- 設計: `docs/handoff/invoice-order-link/design.md` の §4-2・§4-4・§5
- 目的: 注文をトラブルにした時の理由を、注文の行に残せるようにする
- 状態: PO 実装承認済み（2026-12-28 チャット「1,今までの内容はすべて合意する、」「PRマージ、デプロイまで完走させてくれ。」）
- 始める条件: `migrations/20261229_110000_add_order_item_allocations.sql` が main にあること
- 担当: クラウドの Sonnet（実装）。Opus は審査・PR 作成・マージ。実装役は push で終わる
- この便は列1つと守り1つだけ。受け口・画面・権限は作らない。権限の行は移行に書かない（ADR-1007）。別のデータ変更の手順で足す

読んだ節（docs/handoff/design-partner-card-ops/guards/）: 00-common.md・02-db.md・04-worktree.md・07-migration.md・10-executor.md。
照合結果: 命令は cd で始める・1手順の命令は1つずつ流す・移行は一覧に登録する・push は -u を付ける。どれもこのカードに入れた。
「作業場所」は、依頼文の手順で作った場所のフルパスに置き換える。

## 1. 直してよいファイル（これ以外は触らない）

1. `migrations/20261229_120000_add_orders_trouble_reason.sql`（新規。main に同じか後の番号があれば、最後の番号より後に付け直して報告に書く）
2. `scripts/run_all_migrations.sh`（登録の行だけ）
3. `backend/app/services/tenant.py`（`orders` の表の定義と、列の説明だけ）
4. `migrations/20261024_100300_create_ai_cloud_views.sql`（分類の1行と、3行目の行数の注記）
5. `docs/handoff/cloud-case-ai/stage1-column-class.tsv`（分類の1行）
6. `scripts/migration-guard/reference-allowlist.tsv`（20261024_100300 の1行だけ）
7. `backend/tests/ops/test_ai_cloud_views.py`（行数の期待だけ）
8. `backend/tests/test_tenant_loop_migration_guard.py`（`_REVIEWED` に新しい試験の1件だけ）
9. `backend/tests/test_orders_trouble_reason_migration_pg.py`（新規）

## 2. 変更

### 2-1. 移行

- 形は `migrations/20261229_110000_add_order_item_allocations.sql` の1節に合わせる。`tenant_数字` の部屋を全部回し、`orders` が無い部屋は飛ばす。
- 列: `orders.trouble_reason` は `TEXT`、空可、既定値なし。
- 守り: `chk_orders_trouble_reason` は `CHECK (trouble_reason IS NULL OR (btrim(trouble_reason) <> '' AND char_length(trouble_reason) <= 1000))`。
- 列と守りは、無い時だけ足す。説明（COMMENT）も、無い時だけ付ける。
- 列の説明の文: 「注文をトラブルにした理由。解決しても消さない」
- データは入れない・直さない。戻し用の移行は作らない。

### 2-2. 登録

`scripts/run_all_migrations.sh` の、便2-DB の登録のすぐ次に、説明の1行と `run_sql` を足す。

### 2-3. 新しい会社の作り方（`tenant.py`）

- `orders` の表の定義の中に、`reservation_timing` の次に同じ列と守りを書く。
- 列の説明は、便2-DB が `orders.reservation_timing` の説明を付けている所の並びに足す。文は移行と1文字も違えない。
- 役割と権限の一覧は変えない。

### 2-4. AI 用の窓の分類（D47）

- `orders` の `trouble_reason` を `mask` で1行足す。理由は「社外へ出さない値（D47）」。形は同じファイルの今の行に合わせる。
- 行数は main の今の値に1を足す（1203 → 1204）。違う値なら実物を数えて合わせ、報告に書く。
- 3行目の注記・`test_ai_cloud_views.py` の期待・tsv も同じにする。
- 書き終えた後、`reference-allowlist.tsv` のその行の sha256 を新しい中身の値に直し、decision_ref の末尾に ` / invoice-order-link card-bin2-db2（分類1行追加）` を足す。

## 3. 試験（今ある試験は消さない・弱めない）

`backend/tests/test_orders_trouble_reason_migration_pg.py`。使い捨ての DB を作る形は `backend/tests/test_order_allocations_migration_pg.py` に合わせる。部屋の番号は `tenant_975` から使う。

- (a) 移行を2回流してもエラーにならない。新しい会社の作り方だけの部屋と、列を外してから移行を流した部屋で、`orders` の列・守り・説明の差が0件。列の並び順は比べない。
- (b) 移行の前に入れた注文が、件数も値も移行の後と同じ。`trouble_reason` は空。
- (c) 1文字と1000文字は入る。空の文字・空白だけ・1001文字は断られる。空（NULL）は入る。
- (d) `orders` の無い部屋を飛ばして最後まで流れる。

(c) は、守りを一時的に外すと落ちることを1回確かめ、戻して記録する。
`test_tenant_loop_migration_guard.py` の `_REVIEWED` に `own_database` として1件足す。流す部屋の番号を理由に全部書く。

## 4. 停止条件と禁止

- 「始める条件」の移行が無ければ `BLOCKED: 便2-DB の移行が main に無い` で終える。
- このカードに無い変更が要る・行の中身がカードと合わない時は、直さずに `NEEDS_DECISION:` で終える。行番号のずれは記録して続ける。
- 今ある試験の期待は、分類の行数だけ直してよい。
- PR を作らない。マージしない。main を取り込まない。本番に接続しない。台帳（active-work.d）を commit しない。
- Bash に psql の語を書かない。検索の文字列に、行や表を消す SQL の語を書かない。
- commit 文は Write でファイルに書いて `git commit -F` で流す。git は1命令ずつ流す。
- 1つの発言は600文字以内にする。

## 5. 手順

手順1 始める条件を見る
    cd 作業場所 && ls migrations/20261229_110000_add_order_item_allocations.sql
    期待する出力: その名前が1行。

手順2 §2 と §3 を作る。

手順3 使い捨ての PostgreSQL（localhost）で流す
    準備: `.github/workflows/test.yml` を Read で開き「Create non-superuser role for RLS tests」と同じ形で、DB `jarvis_test_db`、管理の役 `jarvis`、アプリの役 `salesanchor_app` を作る。
    環境変数: `GITHUB_ACTIONS=true`、`ENVIRONMENT=test`、`RLS_ADMIN_DATABASE_URL`、`RLS_TEST_DATABASE_URL`、`PGHOST`、`PGPORT`、`PGUSER`、`PGPASSWORD`。
    cd 作業場所/backend && python -m pytest tests/test_orders_trouble_reason_migration_pg.py tests/test_order_allocations_migration_pg.py tests/test_item_sources_migration_pg.py -q --no-cov
    cd 作業場所/backend && python -m pytest tests/test_tenant_loop_migration_guard.py tests/test_shared_db_cleanup_lock_guard.py tests/test_check_tenant_template_shape.py tests/ops/test_ai_cloud_views.py -q --no-cov
    期待する出力: どちらも exit 0、skipped 0。

手順4 移行の検査
    cd 作業場所 && python3 scripts/check-migration-value-writes.py repo
    期待する出力: exit 0。

手順5 commit と push
    §1 のファイルだけを git add で足し、commit する。1行目は `feat: add trouble reason to orders`、末尾は Co-Authored-By の行（Claude Sonnet 5.6、noreply@anthropic.com）。
    cd 作業場所 && git diff origin/main --numstat
    cd 作業場所 && git push -u origin release/invoice-order-link-bin2-db2
    cd 作業場所 && git ls-remote origin release/invoice-order-link-bin2-db2
    期待する出力: push 先の番号が手元の HEAD と同じ。

## 6. 報告

受領確認: 読んだ後、返事の1行目に「カード 便2-DB2 を受領」と書く。

1. 変えたファイルの一覧と、足した行数・消した行数
2. 試験の結果（合格・失敗・skip の数。(a)〜(d) ごと）
3. 守りを外すと落ちることを確かめた記録
4. カードと実物が違った所
5. 最後の行は `DONE`、`BLOCKED:` 理由、`NEEDS_DECISION:` 内容 のどれか

END OF CARD
