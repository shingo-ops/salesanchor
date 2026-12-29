---
mode: handoff
---

# カード 便2-API の追加その2 — 見積の保管と復元の直しと、役割の初めの値（サーバー側）

- 枝: `release/invoice-order-link-bin2-api`（カード A・B・b2・b3 の上に重ねる。新しい枝は作らない）
- 設計（先に読む）: `docs/handoff/invoice-order-link/design.md` の D26・D63・D64 と Q1（決定）
- 目的: 見積の保管と復元が、商品の行も含めて正しく通るようにする。新しく作る会社の役割に、仕入れの確定と仕入れ値の閲覧の権限が最初から付くようにする。
- 状態: PO 実装承認済み（保管と復元は 2026-12-29 チャット「これも次便で直す」、役割は同日「1」）
- 担当: クラウドの Sonnet（実装）。Opus は審査・PR 作成・マージ。実装役は push で終わる。

読んだ節（docs/handoff/design-partner-card-ops/guards/）: 00-common.md・02-db.md・04-worktree.md・10-executor.md。
照合結果: 命令は cd で始める・1手順の命令は1つずつ流す・push は -u を付ける。どれもこのカードに入れた。

受領確認: END OF CARD まで読んだ後、返事の1行目に「カード 便2-API の追加その2を受領」と書く。

「作業場所」は、依頼文の手順で作った場所のフルパスに置き換える。

## 1. 直してよいファイル（これ以外は触らない）

| ファイル | すること |
|---|---|
| `backend/app/routers/archives.py` | §2-1〜2-3 |
| `backend/app/services/tenant.py` | §2-4。`DEFAULT_ROLES` の「マネージャー」と「仕入れ」の権限の一覧だけ |
| `backend/tests/test_item_sources_pg.py` | §3 の (p)。使わなくなった import も外す |
| `backend/tests/test_archives_pg.py`（新規） | §3 の (a)〜(h) |
| `backend/tests/test_system_roles.py` | §3 の (i) |
| `backend/tests/test_api_error_reason_sync.py` | 合言葉 `archive_parent_missing` を足す |
| `backend/tests/test_shared_db_cleanup_lock_guard.py`・`backend/tests/test_tenant_loop_migration_guard.py` | 新しい試験ファイルの登録が要ると出た時だけ、その1行 |
| `frontend/src/lib/apiErrorReason.ts` と `.test.ts` | §2-3 の合言葉を1つ足す。個数の期待値も合わせる |
| `frontend/src/locales/ja.json`・`en.json` | §2-3 の文を1つずつ |
| openapi と型の生成物 | リポジトリの生成の命令で作り直した物だけ。手で書かない |

## 2. 変更

### 2-1. 応答の型

`ArchiveResponse` の `archived_at` を `datetime`、`restored_at` を `datetime | None` にする。画面が受け取る JSON は今と同じ文字列なので、画面は直さない。

### 2-2. 見積の保管

1. 元の行を読む時に、その行へ鍵を付ける（PostgreSQL の `FOR UPDATE`）。
2. 見積は、次のどれかに当たれば 409 `archive_not_supported`。仕入元の控えがある（今の判定）／その見積を指す請求書がある（取り消し済みも含む）。注文は請求書から作られるので、注文の判定は足さない。
3. 見積は、`quote_items` の行も番号順に全部読み、控えの JSON に `_items` という名前の配列で入れる。商品の行が無い見積は空の配列。
4. 元の行を消す所・監査の記録・権限・commit の場所は変えない。

### 2-3. 復元

1. 控えの行を読む時に鍵を付ける。2つ同時に押されても、復元は1回だけ通る。
2. `leads`・`quotes` 以外の種類の控えは 409 `archive_not_supported`（`_UNSUPPORTED_TABLES` の判定を、`ARCHIVABLE_TABLES` に無い物を断る形にまとめてよい）。
3. 控えから `_items` を取り出す。残りの列を、元の番号（`id`）も含めて元の表へ入れる。
4. 値の型は PostgreSQL に任せる。`INSERT INTO` に `SELECT 列の並び FROM jsonb_populate_record(NULL::quotes, CAST(:data AS JSONB))` をつなげる形にする（リードの時は `quotes` の所が `leads`）。列は控えにある列だけを並べる（後から増えた列は、表の初めの値が入る）。表の名前は `ARCHIVABLE_TABLES` の物だけを使う。
5. 列の名前は控えの中身をそのまま文に入れない。元の表に今ある列の名前と照らし、ある物だけを使う。
6. 商品の行も同じ形で、元の番号のまま `quote_items` へ入れる。
7. 入れる時に結び付きの守り（外部キー）で断られたら、409 `archive_parent_missing` を返す。控えは復元済みにしない。外部キー以外の失敗は握りつぶさず、そのまま上げる。
8. 番号の連番は進めない（元の番号は一度使われた物なので、連番はもう先にある）。

`archive_parent_missing` の文:
- ja: 「この記録につながる会社や連絡先などが見つからないため、復元できません。先に登録を確認してください。」
- en: "This record can't be restored because its company, contact, or lead no longer exists. Please check those records first."

### 2-4. 役割の初めの値

- 「マネージャー」に `orders.confirm_purchase` と `orders.view_cost` を足す。
- 「仕入れ」に `orders.view`・`orders.confirm_purchase`・`orders.view_cost` を足す。
- ほかの役割は変えない。今ある会社へは Opus がデータ変更で入れるので、移行のファイルは作らない。

## 3. 試験（先に書き、落ちることを確かめてから直す）

`test_archives_pg.py` は、`test_item_sources_pg.py` と同じ準備の道具を使い、使い捨ての本物の PostgreSQL で流す。

- (a) 商品2行の見積を保管すると 201。応答に `archived_at` がある。見積と商品の行は元の表から無くなり、控えに商品2行が入る。
- (b) その控えを復元すると 200。見積も商品の行も、保管の前と全部の列が同じ値で、番号も同じ。日付・小数・空の値・社内用の備考を必ず含める。
- (c) 復元の後に新しい見積と商品の行を作ると、番号がぶつからずに通る。
- (d) 請求書がある見積の保管は 409 `archive_not_supported`。見積・商品の行・控えの数は変わらない。取り消した請求書でも同じ。
- (e) 同じ控えの2回目の復元は 400。2つ同時に復元すると、1つだけ通り、見積は1件のまま。
- (f) 保管の後に連絡先を消した見積の復元は 409 `archive_parent_missing`。控えは未復元のまま、見積も商品の行も増えない。
- (g) 保管の一覧が 200 で、復元の前と後の両方の行を返す。
- (h) 結び付く物の無いリードの保管が 201、復元が 200 で、番号も同じ。

今ある試験:

- (p) `test_p_archive_and_restore` の `suppress(ValidationError)` と、その上の3行の注記を外す。保管は 201 で通ることを確かめる。ほかの確かめは変えない。
- (i) `test_system_roles.py`: マネージャーと仕入れが §2-4 の権限を持つ。営業・CS・発送は `orders.confirm_purchase` と `orders.view_cost` を持たない。

## 4. 停止条件

- 表に無いファイルの変更が要る、今の試験の意味を変えないと通らない、設計と実物が食い違う: `NEEDS_DECISION:` で止まる。
- 命令が見張りに止められた: 別の書き方で通さず、止められた命令と文を書いて `BLOCKED:` で止まる。
- 本番・本番の DB には触らない。PR は作らない。

## 5. 手順

1. §3 の試験を書き、落ちることを確かめる。落ちた理由を控える。
2. §2 を直し、`test_archives_pg.py`・`test_item_sources_pg.py`・`test_system_roles.py`・`test_api_error_reason_sync.py` を流す。
3. openapi と型を作り直す。ruff、`tsc --noEmit`、`apiErrorReason.test.ts`、画面側の `check:error-text-next-action` を流す。
4. commit して push する。
5. `backend/tests` の全部を、`PATH=/tmp/venv312/bin:$PATH` を付けて流す。落ちた物があれば名前と理由を報告に書く。

## 6. 報告

HEAD の全桁、変更したファイルの一覧、直す前に落ちた試験の数、合格数と skip の数、確かめていないこと。最後の行は `DONE`・`BLOCKED:`・`NEEDS_DECISION:` のどれか。

END OF CARD
