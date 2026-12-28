---
mode: handoff
---
# 実装カード 便1: 自社在庫に単位とセットの数を足す

親: [design.md](./design.md)（§3・§4-2・§6・§7 K5）・[recon.md](./recon.md)（§3）

- 状態: PO 実装承認済み（2026-12-28 チャット「1」= design §9 を決定・3便で本番まで。「PRマージ、デプロイまで完走させてくれ」）。
- 担当: クラウドの Sonnet（実装）。Opus は審査・PR 作成・マージ判断。

## 0. カード発行前チェック（docs/ai-agents/design-partner.md §5.5）

| 番号 | 項目 | 結果 |
|---|---|---|
| 1 | 記号はバッククォートで囲む | ○ |
| 2 | PR は Opus が作る | ○ |
| 3 | 報告の宛先 | ○（§6） |
| 4 | 1便1目的（自社在庫の2欄だけ。在庫表は便2・まとめは便3） | ○ |
| 5 | 起点の明示 | ○（手順1） |
| 6 | PR 欄の書式（PR は Opus） | ○ |
| 7 | 合格基準を出力まで縛る | ○ |
| 8 | 件数の停止に名前を出す手順を対で置く | ○（手順6） |
| 9 | 出力量に上限のないコマンドを使わない | ○ |
| 10 | 報告様式3点 | ○（§6） |
| 11 | 行番号を停止条件にしない | ○ |
| 12 | 停止は不可逆・本番影響のもの中心 | ○（§4） |
| 13 | 委任文の定型4点 | ○（§4） |

## 1. 目的

自社在庫に「単位」と「セットの数」を持たせる。同じ商品・同じ状態でも、単位かセットの数が違えば別の行で登録できるようにする。在庫表（/inventory）は変えない。

## 2. 触るファイル（これ以外は触らない）

- `migrations/20261228_150000_add_own_inventory_unit_bundle.sql`・`migrations/20261228_150001_add_own_inventory_unit_bundle_down.sql`（新規）
- `scripts/run_all_migrations.sh`
- `backend/app/services/tenant.py`
- `backend/app/services/own_inventory_svc.py`
- `backend/app/routers/own_inventory.py`・`backend/app/schemas/own_inventory.py`
- `backend/tests/test_own_inventory.py`・`backend/tests/test_own_inventory_pg.py`
- `frontend/api-contract/openapi.json`・`frontend/src/api/generated/schema.d.ts`（生成だけ）
- `frontend/src/pages/inventory/OwnInventoryFormFields.tsx`・`frontend/src/pages/inventory/OwnInventoryPage.tsx`・`frontend/src/pages/inventory/OwnInventoryPage.test.tsx`・`frontend/src/pages/inventory/OwnInventoryImportPage.tsx`（列の説明があれば）・`frontend/src/pages/inventory/OwnInventoryImportPage.test.tsx`
- `frontend/src/lib/apiErrorReason.ts`・`frontend/src/locales/ja.json`・`frontend/src/locales/en.json`
- `docs/adr/ADR-099-sa-inventory-model.md`・`docs/adr/README.md`（`node scripts/generate-adr-index.js` の生成だけ）
- 失敗の文の台帳や突き合わせの試験が赤になったときだけ、その検査が指すファイル。報告に理由を書く。

## 3. 作るもの（design.md が正）

### 3-1. 移行

- 手本は `migrations/20261223_143700_add_own_inventory_unique.sql`（`DO` で `^tenant_\d+$` を回し、`to_regclass` で表の無い部屋は飛ばす）。
- 索引の名前は今のまま `uq_own_inventory_product_condition` にする（中身だけ5列に変える）。理由: 全件流し直し（`MIGRATION_MODE=full`・`scripts/run_all_migrations.sh` の record/full の注釈）で古い移行 20261223_143700 がまた走っても、同じ名前の索引があれば `IF NOT EXISTS` で素通りし、3列の索引を作り直さない。
- 部屋ごとに、次の順で流す。何度流しても同じ結果にする。値は書き換えない。

      ALTER TABLE %I.own_inventory ADD COLUMN IF NOT EXISTS unit VARCHAR(50)
      ALTER TABLE %I.own_inventory ADD COLUMN IF NOT EXISTS bundle_size INTEGER
      -- CHECK は名前 chk_own_inventory_bundle_size で、無いときだけ足す（pg_constraint で確かめる）
      --   CHECK (bundle_size IS NULL OR bundle_size >= 2)
      -- 索引 uq_own_inventory_product_condition が既に5列（pg_index.indnatts = 5）なら、ここで次の部屋へ
      --   （そのとき仮の名前の索引が残っていれば DROP INDEX IF EXISTS %I.uq_own_inventory_pcub_tmp）
      CREATE UNIQUE INDEX IF NOT EXISTS uq_own_inventory_pcub_tmp
        ON %I.own_inventory (tenant_id, product_id, condition, unit, bundle_size) NULLS NOT DISTINCT
      DROP INDEX IF EXISTS %I.uq_own_inventory_product_condition
      ALTER INDEX %I.uq_own_inventory_pcub_tmp RENAME TO uq_own_inventory_product_condition

- 仮の名前で新しい索引を作る → 古い索引を消す → 新しい索引を元の名前に改名する（この順を変えない。1つの `DO` の中なので途中で落ちれば全部戻る）。
- 5列かどうかは、`pg_index` と `pg_class`・`pg_namespace` で、その部屋の `uq_own_inventory_product_condition` の `indnatts` を読んで決める。
- `backend/app/services/tenant.py` の own_inventory の CREATE TABLE に2列と CHECK を足し、索引 `uq_own_inventory_product_condition` の定義を5列に置き換える（名前は変えない）。注釈に新しい移行ファイル名も足す。
- `scripts/run_all_migrations.sh` の `run_sql migrations/20261226_100000_add_openai_api_choices.sql` の行の後に、日本語の注釈と `run_sql migrations/20261228_150000_add_own_inventory_unit_bundle.sql` を足す。
- 戻す用のファイル（並びには入れず「手動実行のみ」と注釈する）。部屋ごとに、何度流しても同じ結果にする:
  - 2列が無い部屋（`pg_attribute` で確かめる）は、列を読む問い合わせを流さずに次の部屋へ。
  - 単位かセットの数に値が入った行があれば `RAISE EXCEPTION` で止める（3列の索引が作れなくなるため）。
  - 索引が5列なら、仮の名前で3列の索引を作る → 5列の索引を消す → 元の名前に改名する。
  - CHECK を `DROP CONSTRAINT IF EXISTS`、2列を `DROP COLUMN IF EXISTS` で消す。
- 本番反映のあとに戻すときも、移行ファイルと `run_all_migrations.sh` の登録行は消さない・書き換えない（記録済みの手順が消えると `recorded-but-not-target` で本番反映が止まる）。戻すのはコードだけにする。`tenant.py` の新しい部屋の DDL（2列・5列の索引）も戻さない（戻している間に作った会社に2列が無いままになるため）。

### 3-2. 受け口（backend）

- `own_inventory_svc.py`:
  - `UNIQUE_INDEX` は今の名前のまま（変えない）。
  - `_SELECT` に `oi.unit, oi.bundle_size` を足す。
  - 単位の選択肢の関数 `unit_options(db, tenant_id)` を足す。`public.line_units` から、`is_active = TRUE` かつ（`tenant_id IS NULL` または自分の会社）の行を引き、`canonical` が同じものは1つにする。返す形は `{"value": canonical, "label": name_ja が空でなければ name_ja、空なら canonical}` の一覧。並びは `MIN(id)` の順（line_units に priority 列は無い。本番の列は id, code, canonical, kubun, is_active, created_at, updated_at, tenant_id, line_id, name_ja, name_en・2026-12-28 読み取り）。label は同じ canonical の中で「自分の会社の行 → 共用の行 → id の小さい順」の先頭の行の name_ja（design.md §5-2 の単位の呼び名と同じ並び）。
  - CSV の列 `CSV_COLUMNS` に `unit`・`bundle_size` を `condition` の直後に足す。`_REQUIRED_COLUMNS` には入れない（古い表も読めるようにする）。見出しに無い列は空として扱う。
  - 取り込みの判定: 単位は空か `unit_options` の value にあるもの（無ければ誤りコード `unit_unknown`）。セットの数は空か2以上の整数（だめなら `bundle_size_invalid`）。既存行と同じ行かどうかの鍵を `(product_id, condition, unit, bundle_size)` にする（`_load_existing`・`seen`・`duplicate_row` も同じ鍵）。`inserts` の並べ順（own_inventory_svc.py:407）は `(product_id, condition, unit or "", bundle_size or 0)` にする（空と値の行が混ざっても None と値を比べて 500 にしないため。審査 第7回の指摘31）。CSV の単位の空欄・空白だけは NULL として扱う。既存行にある値なら、名簿から外れた単位でも受け付ける（状態と同じ扱い）。
  - 2列の無い古い CSV（審査 第3回の指摘15）: 見出しに `unit` も `bundle_size` も無い表では、単位・セットの数が入った既存行を別の行として二重に足さない。その表の1行は、同じ商品×状態の既存行が1件だけならその行（単位・セットの数はそのまま残す）を更新する。0件なら単位なし・1つ売りの行として足す。2件以上なら、どれを更新するか決められないので誤りコード `unit_column_required`（「この商品は単位違いの行が複数あります。unit と bundle_size の列を足した表で取り込み直してください」）にする。見出しに2列のどちらかがあれば、上の4つの鍵で突き合わせる。
  - 書き出しに2列を足す（`escape_cell` を通す。セットの数が空なら空文字）。
  - 読み出しの SQL にも2列を足す（審査 第4回の指摘24）: `lock_row`（own_inventory_svc.py:100-110。変更・削除の受け口 routers/own_inventory.py:321・:385 が前の値として使う）と `_load_existing`（同:290-301）の SELECT に `unit, bundle_size` を足す。`_load_existing` の辞書の鍵は `(product_id, condition, unit, bundle_size)` の4つ（PO の言う「同じ物」の5つの鍵のうち、在庫あり/予約は自社在庫では常に在庫ありなので4つ）。2列の無い古い CSV の照合（下）のために、`(product_id, condition)` ごとの既存行の一覧も同じ読み出しから作る。`_same`（同:304-311）は単位・セットの数を比べない（鍵に入っているため）。状態の照合の2か所（同:349 と :355 の `(product_id, condition) not in existing`。「同じ商品・同じ名前の状態の既存行があれば名簿外でも受け付ける」判定）は、4つの鍵の辞書でなく、この `(product_id, condition)` ごとの一覧に当てる（4つの鍵の辞書に2つの組で聞くと常に「無い」になり、名簿外の状態を持つ既存行が `condition_unknown` になるため。審査 第5回の指摘27）。
- `schemas/own_inventory.py`: `OwnInventoryCreate` と `OwnInventoryUpdate` に `unit: str | None`（max_length 50）と `bundle_size: int | None`（ge 2・le INT_MAX）を足す。`OwnInventoryResponse` にも2つ足す。PATCH で明示の null は「空（単位なし・1つ売り）」として受ける。単位の `""`・空白だけは検証の前に None に直す（索引は NULLS NOT DISTINCT で NULL と `""` を別の値と数えるので、直さないと同じ物が2行できる。審査 第7回の指摘29）。
- `routers/own_inventory.py`:
  - 固定の道 `GET /own-inventory/unit-options` を `condition-options` のすぐ後に足す（番号の道より前）。権限は `condition-options` と同じ。
  - 変更の受け口が通す項目の組 `_UPDATABLE`（routers/own_inventory.py:59）に `unit`・`bundle_size` を足す（足さないと変更が黙って捨てられる。審査 第7回の指摘30）。
  - 追加・変更で、単位が空でなく `unit_options` に無ければ 422 `own_inventory_unit_unknown`。変更は値が変わるときだけ照合する（状態と同じ）。
  - INSERT・UPDATE・取り込みの確定に2列を足す。重複の 409 `duplicate:own_inventory` は今の索引名のまま見分ける。
- 引当・解除・発送の3つと `inventory_reservation.py` は変えない。

### 3-3. 画面（frontend）

- `OwnInventoryFormFields.tsx`: 状態の Select の直後に、既存の `Select` 部品で「単位」（`/own-inventory/unit-options` から。先頭に「単位なし」の空の選択肢）、既存の `TextField` 部品で「セットの数」（数だけ・空は1つ売り・説明文「1つ売りなら空のまま」）。生の select・input・色の直値は使わない。
- `OwnInventoryPage.tsx`: 一覧の列に「単位」（label を出す。空は「-」）と「セットの数」（空は「-」）を状態の列の後に足す。追加・変更の送る値に2つを足す。
- 文言は ja.json / en.json の `ownInventory` に同じキーで足す（例: `col.unit`「単位」/ "Unit"、`col.bundleSize`「セットの数」/ "Set count"、`noUnit`「単位なし」/ "No unit"、`bundleSizeHint`「1つ売りなら空のまま」/ "Leave blank for single items"、`unitHint`「空のままだと仕入元の行とはまとまりません」/ "Without a unit, this row is not grouped with supplier rows"）。単位の Select の下に `unitHint` を出す（design §10 の「単位の無い自社在庫」）。理由コード `own_inventory_unit_unknown`・`unit_unknown`・`bundle_size_invalid`・`unit_column_required` の文を `apiErrorReason.ts` と ja/en に足す。文は「起きたこと＋次にすること」。
- 取り込み画面に列の説明があれば、2列を足す。

### 3-4. ADR-099

- `docs/adr/ADR-099-sa-inventory-model.md` の末尾に「追記 2026-12-28」を足す: 自社在庫の1行は「会社×商品×状態×単位×セット数」で1つ（PO 2026-12-28 決定・設計 docs/handoff/inventory-collapse-same-item/design.md §4-2）。単位は public.line_units と照合し、自社用の一覧は作らない。追記 2026-12-23 の「会社×商品×状態」はこれで置き換わる、と書く。
- `node scripts/generate-adr-index.js` を流す。

### 3-5. 試験

- `test_own_inventory_pg.py` の既存の型に合わせる。`_INDEX` は今の名前のまま。
- 試験の単位の表（design.md §12 指摘28）: `_setup_database`（test_own_inventory_pg.py:79-）は 20260919_020000 を当てるので public.units はあるが、`line_units` の名前も `tenant_id`・`name_ja`・`name_en` の列も無い。状態の表（:83-90 の `RENAME TO line_conditions` と `ADD COLUMN tenant_id`）と同じ形で、`ALTER TABLE public.units RENAME TO line_units`（本番の 20260922_080000 と同じ名前替え）のあと `ALTER TABLE public.line_units ADD COLUMN IF NOT EXISTS tenant_id INTEGER, ADD COLUMN IF NOT EXISTS name_ja TEXT, ADD COLUMN IF NOT EXISTS name_en TEXT` を流し、試験の単位を入れる: 共用で有効な `Box`（name_ja あり）・共用で有効な `Case`（name_ja 空）・共用で無効な `Old unit`・会社 B だけの `Only B`・会社 A の行と共用の行で canonical が同じ `Box`（name_ja が違う）。
- 確かめること: (1) 移行を2回流せる・表の無い部屋で落ちない・索引 `uq_own_inventory_product_condition` が5列になり仮の名前の索引が残らない・新しい移行のあとに 20261223_143700 をもう一度流しても索引が5列のまま（全件流し直しの再現） (2) 同じ商品×状態で単位違い・セット数違いは別の行で登録できる (3) 5つが同じ2件目は 409。単位とセット数が NULL 同士でも断る (4) 名簿に無い単位は 422、セットの数 1 や 0 は 422 (5) 戻す用の移行は、値の入った行があると止まり、無ければ元の形（3列の索引・2列なし）に戻る。2回流しても落ちない (6) CSV の往復（2列あり）で全行 unchanged (7) 2列の無い古い CSV が読め、同じ商品×状態の既存行が1件ならその行を更新（単位・セット数は残る）・0件なら空で追加・2件以上なら `unit_column_required` (8) CSV の単位違いの2行が別の行として入る (9) 引当・解除・発送が今までどおり動く。 (10) `unit_options` が、無効の単位と他社の単位を返さず、同じ canonical を1つにし、label は自社の行の name_ja を先に、name_ja が空なら canonical を返す。 (11) 追加で単位 `""` を送ると NULL で保存され、同じ商品×状態の単位なしの行があれば 409 (12) 変更（PATCH）で単位とセットの数を変えると保存され、null で空に戻る (13) 同じ商品×状態で単位なしと Box の2行（セットの数の空と3も）を1つの CSV で足しても 500 にならず、2行とも入る。
- 画面の試験: 単位とセットの数の欄が出て、送る値に入る。一覧に2列が出る。
- 既存の試験は緑のまま。

## 4. 守ること

- 担当は sleep しない。
- ファイルの作成と編集は Write／Edit ツールで行い、ヒアドキュメントで書かない。
- フックや自動判定に止められたら、言い換えて再試行せず、止まった手順・最後のコマンド・理由の原文を報告して終える。
- 止まるのは次のとき: 本番への接続・`main` への push・`--force`・ファイルの削除が要るとき／§2 に無いファイルを直さないと通らないとき／design.md どおりに作れないとき。
- 行番号のずれは記録して続行する。
- PR を作らない。マージしない。GO 記録に書かない。本番に接続しない。
- Bash に psql の語を書かない。commit 文は Write でファイルに書いて `git commit -F` で流す。git は1命令ずつ流す。
- new-worktree.sh が作った枝の名前のまま push する。別の名前の枝を作らない。
- 1つの発言は600文字以内にし、長い報告は番号付きに分ける。

## 5. 手順

手順1 作業場所を作り、設計の枝（push 済み）の先頭に合わせる（以後は毎回、出た作業場所へ cd する）
    cd 取り出した場所 && git fetch origin
    cd 取り出した場所 && bash scripts/new-worktree.sh release/inventory-collapse-same-item
    cd 作業場所 && git switch -C release/inventory-collapse-same-item origin/release/inventory-collapse-same-item
    cd 作業場所 && git rev-parse HEAD
    cd 作業場所 && git rev-parse origin/release/inventory-collapse-same-item
    期待する出力: 2つの rev-parse が同じ値。design.md と card-bin1.md が作業場所にある。違えば停止。
    - 便1は設計の枝の続きとして作る（設計書と便1を1つの PR にする）。main は取り込まない。merge・pull・rebase・reset・force は使わない（scripts/agent-hooks/cloud/rules.md）。push が fast-forward でないと断られたら、直さずに停止する。

手順2 §3-1〜§3-4 を作る。

手順3 型を作り直す
    cd 作業場所/backend && ENVIRONMENT=test python -m tools.export_openapi ../frontend/api-contract/openapi.json
    cd 作業場所/frontend && npm ci && npm run generate:api-types
    期待する出力: 差分は own-inventory の分だけ。

手順4 §3-5 の試験を書き、使い捨ての PostgreSQL（localhost）で流す
    cd 作業場所/backend && python -m pytest tests/test_own_inventory.py tests/test_own_inventory_pg.py tests/test_api_error_reason_sync.py tests/test_tenant_loop_migration_guard.py -q
    期待する出力: 全部 passed、skipped 0。PostgreSQL を立てられないときは飛ばさず報告に書く。

手順5 画面側の検査
    cd 作業場所/frontend && npx tsc --noEmit
    cd 作業場所/frontend && npm run check:all
    cd 作業場所/frontend && npx vitest run src/pages/inventory src/lib
    期待する出力: どれも exit 0。

手順6 commit と点検
    git add で §2 のファイルだけを足し、`git commit -F` で commit する（1行目 `feat: add unit and set count to own inventory`、末尾 `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`）。
    cd 作業場所 && git log -1 --stat
    cd 作業場所 && git diff origin/main...HEAD --numstat
    期待する出力: §2 のファイルと設計の docs だけ。ほかがあれば名前を報告して停止。

手順7 push
    cd 作業場所 && git push -u origin release/inventory-collapse-same-item
    cd 作業場所 && git ls-remote origin release/inventory-collapse-same-item
    期待する出力: 手順6 の commit と同じ番号。

## 6. 報告

- 受領確認: 最初に「カード 便1 を受領」と1行書く。
- 完了報告の冒頭に「本報告はカード 便1（自社在庫の単位とセットの数）の実行結果である」と書き、手順3〜7 の生出力を本文に含める。§3-5 の(1)〜(13)と試験の名前の対応表を書く。
- 止まったときは、止まった手順の番号・最後に実行したコマンド・止まった理由の原文を書く。
- 最後の行は `DONE`、`BLOCKED: 理由`、`NEEDS_DECISION: 内容` のどれか。

END OF CARD

## 7. 追記（2026-12-28・設計役 Opus）: 自社在庫の「単位」の列をクラウドAIの分類表に足す

### 7-1. なぜ
- 試験 `backend/tests/ops/test_ai_cloud_views.py::test_t10_classification_covers_real_shaped_tables` が赤。
- 生の出力: `T10 GAP ('tenant_001', 'own_inventory', 'unit', 'varchar', '分類なし')`（Backend Tests の実行 52249508308・52250302662）。
- 原因は設計の入れ忘れ。新しい文字の列は、クラウドAIの分類表に1行足す決まりがある（PR 5988 が `source_kind` で同じことをした）。
- `bundle_size` は数の列なので、分類しなくても通る。足さない。

### 7-2. 決め（設計役）
- `own_inventory.unit` は `mask`（伏せる）。
- 理由: 値の決まり（CHECK）が無い文字の列だから。同じ SQL のほかの `unit` 列（public.inventory・invoice_items・order_items・quote_items）も全部 `mask`。

### 7-3. 直すファイル（この4つだけ）
1. `migrations/20261024_100300_create_ai_cloud_views.sql`
   - `('tenant_*','own_inventory',ARRAY['status'],'allow',...)` の行のすぐ後に、次の1行を足す:
     `  ('tenant_*','own_inventory',ARRAY['unit'],'mask','値の決まりが無く自由に入る列のため伏せる（初期は最小）'),`
   - 3行目の説明の `1179 行` を `1180 行` に変える。
2. `docs/handoff/cloud-case-ai/stage1-column-class.tsv`
   - `tenant_*	own_inventory	status	allow	...` の行のすぐ後に、タブ区切りで次の1行を足す:
     `tenant_*	own_inventory	unit	mask	値の決まりが無く自由に入る列のため伏せる（初期は最小）	character varying`
3. `backend/tests/ops/test_ai_cloud_views.py`
   - `== n0 == 1179` を `== n0 == 1180` に変える（1か所）。
4. `scripts/migration-guard/reference-allowlist.tsv`
   - `migrations/20261024_100300_create_ai_cloud_views.sql` の行の2列目（sha256）を、直した後のファイルの `shasum -a 256` の値に変える。
   - 3列目の末尾に ` / inventory-collapse-same-item card-bin1 §7（分類1行追加: own_inventory.unit）` を足す。
   - ほかの列と行は変えない。

### 7-4. 守ること
- この4ファイルのほかは触らない。ほかの行の並びと文字を変えない。
- 本物の DB での試験は PR の CI で行う。手元で PostgreSQL は立てない。

### 7-5. 確かめること
1. `grep -c "^  ('" migrations/20261024_100300_create_ai_cloud_views.sql` の数が、直す前より1増えている。
2. `grep -n "own_inventory" docs/handoff/cloud-case-ai/stage1-column-class.tsv` に unit の行がある。
3. `shasum -a 256 migrations/20261024_100300_create_ai_cloud_views.sql` の値が、allowlist の2列目と同じ。
4. `git diff --stat` が4ファイルだけ。
