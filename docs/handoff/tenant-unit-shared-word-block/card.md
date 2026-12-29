---
mode: handoff
---
# 実装カード: 会社独自の単位で、全社共通の単位と同じ語を断る

親: [design.md](./design.md)（§3〜§6）・[recon.md](./recon.md)

- 状態: PO 実装承認済み（2026-12-29 チャット「1,断る際に作れません。だけで終わると不親切なので問い合わせを促すと親切だと考える」・委任「PRマージ、デプロイまで完走させてくれ」）。
- 担当: クラウドの Sonnet（実装）。Opus は審査・PR 作成・マージ判断。

## 0. カード発行前チェック（docs/ai-agents/design-partner.md §5.5）

| 番号 | 項目 | 結果 |
|---|---|---|
| 1 | 記号はバッククォートで囲む | ○ |
| 2 | PR は Opus が作る | ○ |
| 3 | 報告の宛先 | ○（§6） |
| 4 | 1便1目的（同じ語を断るだけ） | ○ |
| 5 | 起点の明示 | ○（手順1） |
| 6 | PR 欄の書式（PR は Opus） | ○ |
| 7 | 合格基準を出力まで縛る | ○ |
| 8 | 件数の停止に名前を出す手順を対で置く | ○（手順6） |
| 9 | 出力量に上限のないコマンドを使わない | ○ |
| 10 | 報告様式3点 | ○（§6） |
| 11 | 行番号を停止条件にしない | ○ |
| 12 | 停止は不可逆・本番影響のもの中心 | ○（§4） |
| 13 | 委任文の定型4点 | ○（§4） |

## 0-2. 読んだ節（設計パートナーの照合）

- guards/00-common.md: 命令は `cd 作業場所 &&` で始め、1手順1命令・出力に上限・sleep しない。○
- guards/03-file.md: 直す中身を design.md とこのカードに全部書いた。○
- guards/07-migration.md: 何度流しても同じ・戻す用は並びに入れない・登録行は集計の行より上。○
- guards/10-executor.md: 迷ったら補わずに停止して報告する（§4）。○

## 1. 目的

会社の管理センターの単位で、全社共通の単位（名前と呼び方）と同じ語を登録できなくする。断る文で運営への問い合わせを促す。運営の画面に、重なった会社の単位の一覧を出す。

## 2. 触るファイル（これ以外は触らない）

- `migrations/20261229_130000_add_tenant_unit_shared_word_guard.sql`・`migrations/20261229_130001_add_tenant_unit_shared_word_guard_down.sql`（新規）
- `scripts/run_all_migrations.sh`
- `backend/app/routers/units.py`・`backend/app/routers/super_admin_units.py`
- `backend/tests/test_tenant_unit_shared_word_pg.py`（新規）
- `frontend/api-contract/openapi.json`・`frontend/src/api/generated/schema.d.ts`（生成だけ）
- `frontend/src/pages/units/unitSharedWord.ts`（新規）・`frontend/src/pages/units/unitSharedWord.test.ts`（新規）・`frontend/src/pages/units/UnitsPage.tsx`・`frontend/src/pages/units/UnitImportPage.tsx`・それぞれの既存の `.test.tsx`（あれば）
- `frontend/src/pages/super-admin/components/UnitMasterPanel.tsx`・その既存の試験（あれば）
- `frontend/src/locales/ja.json`・`frontend/src/locales/en.json`
- 失敗の文の台帳や突き合わせの試験が赤になったときだけ、その検査が指すファイル。報告に理由を書く。

## 3. 作るもの（design.md が正）

### 3-1. 移行

- design §3 の2つの関数と §5-1 の trigger をそのまま作る。ひらがな→カタカナは `translate(x, 'ぁ…ゖ', 'ァ…ヶ')` の2つの文字列を U+3041〜U+3096 と U+30A1〜U+30F6 で1文字ずつ対応させて書く（86文字ずつ。長さが同じことを試験で確かめる）。
- 正規化の順: `normalize(x, NFKC)` → `regexp_replace(.., '\s', '', 'g')` → translate → `lower`。結果が空文字なら NULL。
- 照合の関数は `public.line_units`（実体の表）と `public.line_unit_aliases` を読む。view を読まない。
- trigger の断り: `RAISE EXCEPTION 'unit_shared_word_conflict' USING ERRCODE = 'check_violation', CONSTRAINT = 'unit_shared_word', DETAIL = 語, HINT = 共通単位の表示名`。
- 何度流しても同じ（`CREATE OR REPLACE FUNCTION`・`DROP TRIGGER IF EXISTS` → `CREATE TRIGGER`）。既存の行は読まない・変えない。
- `scripts/run_all_migrations.sh`: `run_sql migrations/20261229_120000_add_orders_trouble_reason.sql` の行の後に、日本語の注釈1行と `run_sql migrations/20261229_130000_add_tenant_unit_shared_word_guard.sql` を足す（集計の行より上）。
- 戻す用: 先頭に「手動実行のみ（本番デプロイの並びには入れない）」の注釈。trigger → trigger の関数 → 照合の関数 → 正規化の関数の順に `DROP ... IF EXISTS`。

### 3-2. サーバー

- design §5-2 のとおり。409 の detail は dict `{"detail": "unit_shared_word_conflict", "word": ..., "shared_unit": ...}`（CSV 確定は `line` も）。
- trigger の断りの見分け: `IntegrityError` の `orig` の制約名が `unit_shared_word`（asyncpg なら `exc.orig.__cause__` の `constraint_name`、または sqlstate `23514`）。見分けられないときは文字列 `unit_shared_word_conflict` を含むかで見る。どれを使ったかを報告に書く。409 の `word`・`shared_unit` は `exc.orig.__cause__` の `detail`・`hint` から作る（取れなければ rollback 後に照らし直す・design §5-2）。
- code の重複（23505）は 409 `conflict_constraint`。
- 運営の一覧の道は `/super-admin/units/{unit_id}` のような番号の道より前に置く。
- 変更（PATCH）と CSV は「今の行と比べて、変わったときだけ照らす」（design §5-2）。送られた項目の有無で決めない。
- CSV の全社共通の行を飛ばす規則と `skipped_shared` は design §5-2 のとおり。下見と確定で同じ関数を使い、規則を2か所に書かない。
- 画面に出す英語の文をサーバーに足さない。

### 3-3. 画面

- design §5-3 のとおり。文言は ja/en に同じキー。直書きの日本語・英語を置かない。金型（`Callout`・`DataTable`）だけを使う。
- UnitsPage の断りの文は Modal の中に出す（ページ本文の誤り表示は Modal の背面で見えない）。
- UnitImportPage の確定の失敗は、unit_shared_word_conflict の判定を 409 → digestMismatch の枝より前に置く。

### 3-4. 試験

- `backend/tests/test_tenant_unit_shared_word_pg.py`: `backend/tests/test_own_inventory_pg.py` の型（使い捨て DB・`RLS_ADMIN_DATABASE_URL` が無ければ skip）。単位の表は、本番と同じ形にしてから、この移行を当てる。本番の形（2026-12-29 読み取りの鍵で確認）: 実体の表 `public.line_units` は `id,code,canonical,kubun,is_active,created_at,updated_at,tenant_id,line_id,name_ja,name_en`、view `public.units` は `id` から `line_id` まで（name_ja・name_en は無い）。作り順は (1) `migrations/20260919_020000_master_ssot_public_tables.sql` を当てる (2) まだ表のうちに `ALTER TABLE public.units ADD COLUMN IF NOT EXISTS tenant_id INTEGER` と `ADD COLUMN IF NOT EXISTS line_id INTEGER` を流す（view は作成時の列で固まるため、名前替えの前に足す） (3) `migrations/20260922_080000_rename_line_analysis_tables.sql` を当てる (4) `migrations/20261017_220100_add_line_units_display_names.sql` を当てる。作った後に view と表の列が上の本番の形と同じことを試験の最初で確かめる。共通単位 Case(name_ja カートン)・Box(BOX)・Pack(パック) と呼び方 ケース・ｹース・箱・PACK を入れる。
- design §6 の K1〜K9 をそれぞれ1つ以上の試験にする。K4 の重なった行は、会社の行「Tray」を作ってから共通の呼び方「tray」を足して作る。K4 の変更は4項目（code・canonical・kubun・is_active）を全部送る。K6 には「区分だけ変えた再取込が 200」と「共通の行入りの CSV で skipped_shared」の2つを入れる。
- 画面の試験（vitest）: K10。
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
    cd 取り出した場所 && bash scripts/new-worktree.sh release/tenant-unit-shared-word-block
    cd 作業場所 && git switch -C release/tenant-unit-shared-word-block origin/release/tenant-unit-shared-word-block
    cd 作業場所 && git rev-parse HEAD
    cd 作業場所 && git rev-parse origin/release/tenant-unit-shared-word-block
    期待する出力: 2つの rev-parse が同じ値。design.md と card.md が作業場所にある。違えば停止。
    - 設計の枝の続きとして作る。main は取り込まない。merge・pull・rebase・reset・force は使わない。push が fast-forward でないと断られたら、直さずに停止する。

手順2 §3-1〜§3-3 を作る。

手順3 型を作り直す
    cd 作業場所/backend && ENVIRONMENT=test python -m tools.export_openapi ../frontend/api-contract/openapi.json
    cd 作業場所/frontend && npm ci && npm run generate:api-types
    期待する出力: 差分は units の道の分だけ。

手順4 §3-4 の試験を書き、使い捨ての PostgreSQL（localhost）で流す
    cd 作業場所/backend && python -m pytest tests/test_tenant_unit_shared_word_pg.py tests/test_api_error_reason_sync.py tests/test_super_admin_unit_ignore_phrases.py -q
    期待する出力: 全部 passed、skipped 0。PostgreSQL を立てられないときは飛ばさず報告に書く。

手順5 画面側の検査
    cd 作業場所/frontend && npx tsc --noEmit
    cd 作業場所/frontend && npm run check:all
    cd 作業場所/frontend && npx vitest run src/pages/units src/pages/super-admin src/lib
    期待する出力: どれも exit 0。

手順6 commit と点検
    git add で §2 のファイルだけを足し、`git commit -F` で commit する（1行目 `feat: block tenant units that reuse a shared unit word`、末尾 `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`）。
    cd 作業場所 && git log -1 --stat
    cd 作業場所 && git diff origin/main...HEAD --numstat
    期待する出力: §2 のファイルと設計の docs だけ。ほかがあれば名前を報告して停止。

手順7 push
    cd 作業場所 && git push -u origin release/tenant-unit-shared-word-block
    cd 作業場所 && git ls-remote origin release/tenant-unit-shared-word-block
    期待する出力: 手順6 の commit と同じ番号。

## 6. 報告

- 受領確認: 最初に「カード 同じ語の単位 を受領」と1行書く。
- 完了報告の冒頭に「本報告はカード 同じ語の単位 の実行結果である」と書き、手順3〜7 の生出力を本文に含める。design §6 の K1〜K10 と試験の名前の対応表を書く。
- 止まったときは、止まった手順の番号・最後に実行したコマンド・止まった理由の原文を書く。
- 最後の行は `DONE`、`BLOCKED: 理由`、`NEEDS_DECISION: 内容` のどれか。

END OF CARD
