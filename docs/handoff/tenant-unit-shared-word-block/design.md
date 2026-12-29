---
mode: handoff
---
# design — 会社独自の単位で、全社共通の単位と同じ語を登録させない

親: [recon.md](./recon.md)・ADR: [ADR-1099](../../adr/ADR-1099-tenant-unit-shared-word-block.md)

## 1. 目的と成功条件（KGI）

目的: 分析のときに同じ単位が会社ごとに別の名前へ散らばり、数が合わなくなるのを防ぐ。全社共通の単位を優先する。

PO の言葉（2026-12-29）: 「全社共通側を優先するため同語はテナント独自で登録できないようにしてくれ、同語とはパックとかケースとか同じ読み方・書き方の語である。分析するときに分散してデータ精度が落ちて使い物にならなくなるので」／「断る際に作れません。だけで終わると不親切なので問い合わせを促すと親切だと考える」

KGI: 会社の管理センターから、全社共通の単位と同じ語の単位を作れる道が 0 本（追加・変更・CSV・DB へ直接、の4つ全部で断る）。

## 2. 対象と対象外

対象:
- 会社の単位の追加・変更・CSV 取り込み（下見と確定）。
- DB の守り（trigger）。アプリを通らない書き込みも断る。
- 運営の単位の画面に「全社共通と同じ語になっている会社独自の単位」の一覧を出す（読むだけ）。

対象外:
- 会社独自の単位の中身の整備（PO「こちらで対応はしないでいい」）。
- 2つの単位の表（line_units と quantity_units）の統合。別のテーマ。
- 重なった会社独自の単位の自動の削除・書き換え（一覧に出すだけ）。
- 運営の共通単位・呼び方の登録を断ること（運営は優先側なので通す。一覧で気づける）。
- 会社独自の単位どうしの重なり。

## 3. 「同じ語」の決め（SSOT は DB の関数1つ）

- 正規化の関数 `public.unit_word_norm(text) RETURNS text`（IMMUTABLE）: `NULL` は `NULL`。`normalize(x, NFKC)` → 空白（`\s`）を全部消す → ひらがな（U+3041〜U+3096）をカタカナ（U+30A1〜U+30F6）へ `translate` → `lower`。空文字は `NULL`。
  - 例: `PACK`・`ＰＡＣＫ`・`Pack` → `pack`／`ｹース`・`けーす`・`ケース` → `ケース`／`Master Carton` → `mastercarton`。
- 照合の関数 `public.unit_shared_word_match(p_words text[]) RETURNS TABLE(word text, shared_unit text)`（STABLE）: 入力の語を1つずつ正規化し、有効な全社共通の単位（`tenant_id IS NULL AND is_active`）の canonical・name_ja・name_en と、その単位の呼び方（`line_unit_aliases.alias_text`）の正規化と比べる。同じなら、入力の語と共通単位の表示名（name_ja が空でなければ name_ja、空なら canonical）を返す。最初の1件だけ（`LIMIT 1`・並びは入力の順 → 共通単位の id → 呼び方の id）。
- 会社独自の単位で照らす語は canonical と code の2つ（code に `Box` と書く道も塞ぐ）。
- アプリも trigger も、この2つの関数だけを使う（正規化をアプリ側で書かない）。

## 4. 変更前と変更後

| 場面 | 変更前 | 変更後 |
|---|---|---|
| 会社が「ケース」を追加 | 登録できる | 409。画面に「『ケース』は全社共通の単位『カートン』と同じ語のため、登録できません。全社共通の単位を使うか、追加が必要なら運営に問い合わせてください。」 |
| 会社が既存の単位の名前を「pack」に変更 | 変更できる | 409。同じ文（共通単位は『パック』） |
| 会社が CSV で「BOX」を含む表を下見 | 追加として数える | 下見に「2行目: 『BOX』は全社共通の単位『BOX』と同じ語…」が出て、確定を押せない |
| 下見の後に共通単位が増え、確定で重なる | 追加される | 409（同じ dict）。何も書かない |
| DB へ直接、会社の行で同じ語を入れる | 入る | trigger が断る（check_violation） |
| 重なった会社の行を無効にする・区分だけ変える | — | 通す（名前と code が変わらず、無効→有効でもないとき trigger は照らさない） |
| 運営が共通の呼び方を足し、既存の会社の単位と重なる | 何も出ない | 運営の単位の画面に一覧が出る（会社名・コード・名前・同じ語の共通単位） |
| 会社の単位の code が他と重なる | 500 | 409 `conflict_constraint`（今ある理由コード。ついでに直す・recon §4） |
| 書き出した CSV をそのまま取り込む（全社共通の行も入っている・backend/app/routers/units.py:214-219） | 共通の行で code が重なり 500 | 全社共通の行（code が共通単位と同じ）は取り込まずに飛ばし、下見と結果に飛ばした行数を出す |
| CSV で、重なった既存の会社の行を名前・code そのままで区分だけ変えて取り込む | — | 通す（画面の変更と同じ条件でだけ照らす） |

## 5. 作るもの

### 5-1. 移行（`migrations/20261229_130000_add_tenant_unit_shared_word_guard.sql`）

- §3 の2つの関数を `CREATE OR REPLACE FUNCTION` で作る。
- trigger の関数 `public.trg_line_units_shared_word()`（plpgsql・BEFORE INSERT OR UPDATE ON public.line_units・FOR EACH ROW）:
  - `NEW.tenant_id IS NULL` または `NOT NEW.is_active` なら何もせず `RETURN NEW`。
  - UPDATE で canonical・code が変わらず、かつ `OLD.is_active` が真なら何もせず `RETURN NEW`（無効→有効は照らす）。
  - `unit_shared_word_match(ARRAY[NEW.canonical, NEW.code])` が1件あれば `RAISE EXCEPTION 'unit_shared_word_conflict' USING ERRCODE = 'check_violation', CONSTRAINT = 'unit_shared_word', DETAIL = <語>, HINT = <共通単位の表示名>`。
- `DROP TRIGGER IF EXISTS trg_line_units_shared_word ON public.line_units;` のあと `CREATE TRIGGER`。何度流しても同じ。
- 既存の行は書き換えない。既存の行の照合もしない（本番は会社の行0件・recon §3）。
- `scripts/run_all_migrations.sh` の `run_sql migrations/20261229_120000_add_orders_trouble_reason.sql` の後に、日本語の注釈とこの行を足す。
- 戻す用 `migrations/20261229_130001_add_tenant_unit_shared_word_guard_down.sql`（手動実行のみ・並びに入れない）: trigger と3つの関数を `DROP ... IF EXISTS`。列は消さない（DROP COLUMN が無いので ADR-1003 の例外ではない）。

### 5-2. サーバー（`backend/app/routers/units.py`）

- 照らす部品 `_shared_word_conflict(db, words) -> dict | None` を足す。`SELECT word, shared_unit FROM public.unit_shared_word_match(:words)` を流し、1件あれば `{"detail": "unit_shared_word_conflict", "word": ..., "shared_unit": ...}` を返す。
- 追加（POST）: INSERT の前に `[code, canonical]` を照らし、重なれば 409（detail は上の dict）。INSERT の IntegrityError は、trigger の check_violation（制約名 `unit_shared_word`）なら同じ 409、それ以外（code の重複）は 409 `conflict_constraint`。`log_hidden_error` を通す（backend/app/routers/super_admin_units.py:162 と同じ形）。
- 変更（PATCH）: 画面は code・canonical・kubun・is_active を毎回4つとも送る（UnitsPage.tsx:136-141）。だから「送られたか」では決めない。先に同じ会社の今の行（code・canonical・is_active）を読み、変更後の値（送られた値、無ければ今の値）と比べる。照らすのは「変更後が有効」かつ「code か canonical が今と違う、または今が無効」のときだけ（trigger と同じ条件）。照らす語は変更後の `[code, canonical]`。今の行が無い（他社の行・無い id）ときは、比べる前に今までどおり 404 `not_found:unit` を返す。IntegrityError は追加と同じ扱い。
- trigger の断りから 409 の `word`・`shared_unit` を作る: trigger は DETAIL に語、HINT に共通単位の表示名を入れる（§5-1）。サーバーは `exc.orig.__cause__`（asyncpg の例外）の `detail`・`hint` から取る。取れないときは rollback の後に同じ値を照合の関数で照らし直して作る。CSV 確定で書いている最中に断られたときは、その行の `_line` を `line` に入れる。
- CSV の共通の行を飛ばす: 書き出しは全社共通の行も含む（backend/app/routers/units.py:214-219）。下見と確定の両方で、code が全社共通の単位（`tenant_id IS NULL`）の code と文字どおり同じ行は、照らさず・書かずに飛ばす（`uq_units_code` と同じ比べ方）。飛ばした行数を下見は `skipped_shared`、確定は `skipped_shared` で返す。`inserts`・`updates`・`total` には数えない。
- CSV 下見: 飛ばさない各行について、照らすかどうかを変更（PATCH）と同じ条件で決める。同じ会社に同じ code の行が無い（追加）なら、有効な行だけ照らす。ある（更新）なら、変更後が有効かつ「canonical が今と違う、または今が無効」のときだけ照らす。重なりを `conflicts: [{line, word, shared_unit}]` として返す。`errors` には入れない（英語の文の列と分ける）。
- CSV 確定: 書く前に下見と同じ規則で照らし、1件でも重なれば 409 `{"detail": "unit_shared_word_conflict", "word", "shared_unit", "line"}` で何も書かない。書いている最中の trigger の断りも同じ 409（rollback 済み）。それ以外の失敗は今までどおり 500 `UNIT_IMPORT_COMMIT_ERROR`。
- 運営の一覧 `GET /super-admin/units/shared-word-conflicts`（`backend/app/routers/super_admin_units.py`・`require_super_admin`）: 有効な会社独自の単位を全部読み、`unit_shared_word_match(ARRAY[canonical, code])` を LATERAL で当て、重なる行だけ返す。`public.tenants t ON t.id = u.tenant_id` で会社名（`t.tenant_name`）。返す形 `[{tenant_id, tenant_name, unit_id, code, canonical, word, shared_unit}]`、並びは tenant_id・unit_id。
- `backend/app/routers/units.py` 以外の会社の単位の道は無い（recon §4）。

### 5-3. 画面

- 文言（ja.json / en.json に同じキー。新しい名前の組 `unitSharedWord`）:
  - `conflict`: 「『{{word}}』は全社共通の単位『{{shared}}』と同じ語のため、登録できません。全社共通の単位を使うか、追加が必要なら運営に問い合わせてください。」／ "\"{{word}}\" is the same word as the shared unit \"{{shared}}\", so it cannot be registered. Use the shared unit, or contact the operator if you need a new one."
  - `conflictLine`: 「{{line}}行目: 」＋`conflict` と同じ文（`{{line}}` を足した1文）。
  - `adminTitle`: 「全社共通の単位と同じ語の会社独自の単位があります」／ "Some company units use the same word as a shared unit"
  - `adminBody`: 「分析で数が散らばります。会社に知らせて、全社共通の単位へ移してもらってください。」／ "Counts get split in analysis. Ask the company to move to the shared unit."
  - 列の名前 `colTenant`「会社」・`colCode`「コード」・`colName`「名前」・`colShared`「同じ語の全社共通の単位」（en も同じキー）。
  - `skippedShared`: 「全社共通の単位 {{count}} 行は取り込まずに飛ばします。」／ "{{count}} shared unit rows will be skipped."（下見と結果の両方で、1以上のときだけ出す）
- 部品 `frontend/src/pages/units/unitSharedWord.ts`: `sharedWordConflictMessage(err: unknown, t): string | null`。`ApiError` で `responseDetail.detail === "unit_shared_word_conflict"` のときだけ文を返す（`line` があれば `conflictLine`）。
- `frontend/src/pages/units/UnitsPage.tsx`: ページ本文の誤り表示（:222）は追加・変更の Modal の背面になり見えない。だから断りの文は Modal の中（form の上）に出す。追加用と変更用にそれぞれ Modal 内の誤りの状態を持ち、この部品の文があればそれを、無ければ今までどおり `e.message` を Modal 内に出す。Modal を閉じる・開き直すと消す。表示は今の `error-message` の金型の class を使う。
- `frontend/src/pages/units/UnitImportPage.tsx`: 下見の `conflicts` を `errors` の下に1行ずつ `conflictLine` で出す。`conflicts` が1件以上なら確定を押せない（`errors` と同じ扱い）。`skipped_shared` が1以上なら `skippedShared` を出す。確定の失敗（:61-67）は、先にこの部品で文を作り、文があれば `setPreview(null)`・`setFile(null)` のうえでその文を `setError` する（今の 409 → `digestMismatch` の枝より前に置く）。文が無い 409 は今までどおり `digestMismatch`。誤りの文は下見の画面に描かれないので、ファイル選びの画面へ戻して出す。
- `frontend/src/pages/super-admin/components/UnitMasterPanel.tsx`: 一覧の取得が1件以上のときだけ、表の上に `Callout`（warning・`adminTitle`・本文 `adminBody`）と `DataTable`（4列）を出す。0件なら何も出さない。生の table・色の直値は使わない。一覧は画面を開いたときと、同じ画面で単位・呼び方の追加・変更・削除が成功した後に取り直す（今の単位の一覧の取り直しと同じ所で呼ぶ）。
- `frontend/api-contract/openapi.json` は生成だけ。

## 6. 受け入れ基準と検証方法

| 基準 | 検証方法 |
|---|---|
| K1 会社が「ケース」「ｹース」「けーす」「PACK」「箱」「BOX」を追加すると 409、detail の shared_unit がそれぞれ カートン・カートン・カートン・パック・BOX・BOX | 本物の PostgreSQL の試験（受け口を HTTP で呼ぶ） |
| K2 会社が「マイ箱」「Tray」を追加すると 201 | 同上 |
| K3 code に「Box」、名前「My tray」でも 409 | 同上 |
| K4 変更で名前を「pack」にすると 409・区分だけの変更と無効化は 200（重なった行から）。どれも画面と同じく code・canonical・kubun・is_active の4つを送る | 同上（重なった行は trigger を一時的に外さず、共通の呼び方を後から足して作る） |
| K5 DB へ直接、会社の行で「Case」を INSERT すると check_violation。全社共通の行（tenant_id NULL）は通る | 同上（SQL を直接流す） |
| K6 CSV 下見で重なる行が `conflicts` に行番号付きで出る・確定は 409 で0行書く。重なった既存の会社の行を名前・code そのままで区分だけ変えた CSV は確定 200。書き出した CSV（共通の行入り）をそのまま下見すると `skipped_shared` が共通の行数で、確定は 200（共通の行は増えも変わりもしない） | 同上 |
| K7 運営の一覧に、後から足した呼び方と重なる会社の行が1件出る・重ならない行は出ない | 同上 |
| K8 移行を2回流せる・戻す用で trigger と関数が消え、もう一度流せる | 同上（pg_trigger・pg_proc を数える） |
| K9 code の重複が 500 でなく 409 `conflict_constraint` | 同上 |
| K10 画面: 追加と変更の 409 で `conflict` の文（運営に問い合わせ、を含む）が Modal の中に出る・CSV の下見で `conflictLine` が出て確定ボタンが押せない・確定の 409（unit_shared_word_conflict）で `conflictLine` の文が出る・運営の画面で0件なら枠が出ず、1件なら Callout と表が出る | vitest |
| K11 本番: trigger が1つある・関数3つがある | 本番の目録を読み取りの鍵で読む（pg_trigger・pg_proc） |
| K12 本番: 会社の単位の画面で「ケース」を追加すると断りの文が出て、かつ会社独自の単位の行数が操作の前後で同じ | 本番の画面（Chrome・同意票）と読み取りの鍵の行数の両方（どちらか一方では ○ にしない） |

## 7. 弊害と対処

- 会社が自分の呼び方（例「ケース」）を使えなくなる → 共通単位『カートン』を使ってもらう。必要なら運営に問い合わせる文を出す（PO 決定）。
- 正規化が強すぎて別の語まで断る → 正規化は NFKC・空白・ひらがな/カタカナ・大小だけ。「マイ箱」は「箱」と別の語（完全一致だけ）。K2 で確かめる。
- 運営が後から呼び方を足すと、既存の会社の行が重なる → 消さずに運営の一覧に出す。その行の区分の変更・無効化は通す（K4）。
- trigger の作成で line_units の短いロック → 移行のロック待ちの上限（ADR-1037）が効く。中身は10行。
- 共通単位の表示名が空の単位（本・点）→ canonical を出す。

## 8. 外部・過去事例の参照と我々への応用

- PostgreSQL 16 の文書（Context7 で確認）: 自動で更新できる view への書き込みは実体の表の trigger を動かす → trigger は実体の表 line_units に置く。`normalize(text, NFKC)` は UTF8 の DB で使える → 本番は UTF8（recon §2）。
- 外部の会社の実測値を使った事例は見つけていない。この設計の正しさは K1〜K12 の試験と本番の確かめで示す（事例を成功の証明に使わない）。
- 社内の前例: 状態の名簿の照合（own_inventory の単位の照合・ADR-099 追記）。名簿を DB に1つ置き、アプリは照らすだけ。

## 維持の仕組み

- 「同じ語」の決めは DB の関数 `unit_word_norm` 1つ。変えるときは ADR-1099 を直し、試験 K1・K2 を直す。
- アプリを通らない書き込みも trigger が断る。
- 運営が共通単位を増やしたときの重なりは、運営の画面の一覧で毎回見える。
- 守り手: DB の trigger（`trg_line_units_shared_word`）と試験 `backend/tests/test_tenant_unit_shared_word_pg.py`（CI の pytest で毎回走る）。

## 9. 分け方と戻し方

- 1つの PR（移行・サーバー・画面・試験・設計書）。危険な PR（migrations を含む）なので ADR-136 の GO を通す。
- 戻すとき: コードを戻す PR を出し、DB は戻す用の移行を手で流す（trigger と関数だけ消える・データは変わらない）。移行ファイルと登録行は消さない。

## 10. PO に確かめたこと

- 同じ語を断る・全社共通を優先する（PO 2026-12-29）。
- 断る文で運営への問い合わせを促す（PO 2026-12-29「1,断る際に作れません。だけで終わると不親切なので問い合わせを促すと親切だと考える」）。
- 上の §2 の対象・対象外は、PO に「弊害は？」の答えとして示し、その後の「1」で承認された内容に一致する。

## 11. 設計審査（Opus 自己審査・同じ AI による）

結果: APPROVE（下の点を確かめた）。
- 書き込みの道は recon §4 の11か所で全部。会社の行は backend/app/routers/units.py の5か所だけで、全部に照らしを置く。DB の trigger が残りを塞ぐ。
- 表の制約（`uq_units_code`・外部キー）と trigger がぶつからない。UNIQUE の違反は 23505、trigger は 23514 で見分けられる。
- view `public.units` 経由の書き込みでも実体の表の trigger が動く（PostgreSQL 文書）。
- 本番に重なった行は0件なので、移行で既存の行を照らさなくても穴は無い。
- 未解決: なし。

### 11-2. クラウドの審査 第1回（2026-12-29・Sonnet・読むだけ）: REVISE → 直した

| 指摘 | 重さ | 直したところ |
|---|---|---|
| 1 画面の変更は4項目を毎回送るので、区分変更まで断られる | 直さないと作れない | §5-2 変更（今の行と比べる）・K4 |
| 2 断りの文が Modal の背面に隠れる | 直さないと作れない | §5-3 UnitsPage・K10 |
| 3 試験の表の作り順だと view `public.units` に tenant_id が無い | 直さないと作れない | card §3-4（本番の列の形を読み取りの鍵で確かめた: units は line_id まで・line_units は name_en まで） |
| 4 CSV の再取込で変えていない行が断られる | 直すとよい | §5-2 CSV 下見・K6 |
| 5 書き出した CSV をそのまま取り込むと共通の行が全部重なる | 直すとよい | §4 の表・§5-2 共通の行を飛ばす・K6 |
| 6 確定の 409 が別の誤りの扱いになり文が出ない | 直すとよい | §5-3 UnitImportPage・K10 |
| 7 K12 は操作しなくても ○ になり得る | 直すとよい | K12（両方必須） |

### 11-3. クラウドの審査 第2回（2026-12-29・Sonnet・読むだけ・HEAD c453c6758）: APPROVE

指摘1〜7は直っていると確認。任意の直し3件をこの版で入れた: 8 trigger の断りから語と共通単位名を取る方法（§5-2）／9 PATCH で行が無いときの 404（§5-2）／10 運営の一覧を取り直す時（§5-3）。

## 12. PR の CI で見つかった直し（2026-12-29・PR 6036・HEAD 3837f6371）

| 落ちた検査 | 原因（CI の記録） | 直し方 | 担当 |
|---|---|---|---|
| doc index reachability | `MISSING_ADR ADR-1099`（索引に行が無い） | `docs/adr/FEATURE-INDEX.md` に ADR-1099 の行を足す | Opus（文書） |
| models.py に新 Column → deploy.yml にマイグレーション追記必須 | 戻す用 `migrations/20261229_130001_add_tenant_unit_shared_word_guard_down.sql` が `scripts/run_all_migrations.sh` に書かれていない | 前例（`scripts/run_all_migrations.sh:1542`）と同じく、130000 の行の直後に「# 上のロールバック用（手動実行のみ・本番デプロイでは実行しない）: migrations/20261229_130001_add_tenant_unit_shared_word_guard_down.sql」の注記の行を1行足す（run_sql は付けない） | クラウドの Sonnet |
| test-schema-dup gate | 試験 `test_k8_migration_applies_to_minimal_table` が本番の表の写し（CREATE TABLE public.line_units）を新しく作る（0→1） | この試験を消す。最小の表での実行は CI「マイグレーションSQL 実行テスト（実DB）」が毎回確かめている（PR 6036 で pass）。K8 の残り（2回流せる・戻せる）は `test_k8_migration_is_repeatable_and_reversible` が受け持つ | クラウドの Sonnet |
| guard-authoring/evaluation | 枝が今の main を含まない（`merge-base --is-ancestor` が失敗し state=error） | origin/main を枝に取り込む（ぶつかり無しを merge-tree で確認済み） | Opus（git の取り込みだけ） |
| process-artifacts gate | PR 本文に GO記録が無い | マージ前に GO記録（POの委任に基づくClaude Opus発行）を本文に足す | Opus |
