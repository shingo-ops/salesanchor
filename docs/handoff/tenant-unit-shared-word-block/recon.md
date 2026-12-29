---
mode: handoff
---
# recon — 会社独自の単位で、全社共通の単位と同じ語を登録させない

調べた日: 2026-12-29。基準は `origin/main` 2e0f0aafb（作業場所 `~/worktrees/salesanchor/release-tenant-unit-shared-word-block`）。
本番は読み取りの鍵（ai_ro.* の見せ方・pg_* の目録）で1文ずつ読んだ。生の出力は Opus の作業メモに残した（社外に出さない）。

## 1. 既存の ADR・設計（着手前の検索）

- `git grep -il "unit" docs/adr/` と `docs/adr/FEATURE-INDEX.md` を見た。単位の正本の決めは `docs/handoff/unit-master/design.md`（tenant_id が NULL＝全社共通、値あり＝その会社だけ）。
- ADR-1027（共用マスタは public に1つ）、ADR-1067（共用マスタの区分）。会社独自の単位の名前の重なりを決めた ADR は無い → 新しく ADR-1099 を起こす。
- 最新の ADR 番号は ADR-1098（`docs/adr/ADR-1098-invoice-order-allocation-link.md`）。

## 2. 表の形（本番の目録・2026-12-29）

- 実体は `public.line_units`。列: id, code, canonical(text, NOT NULL), kubun, is_active, created_at, updated_at, tenant_id(NULL 可), line_id, name_ja, name_en。
- `public.units` は line_units の単純な見せ方（name_ja・name_en を出さない）。単純な見せ方への INSERT/UPDATE は実体の表に書き換わり、実体の表の trigger が動く（PostgreSQL 16 の文書を Context7 で確かめた: 自動で更新できる view）。
- 呼び方の表は `public.line_unit_aliases`（id, unit_id, alias_text, lang, updated_at）。見せ方 `public.unit_aliases`。tenant_id 列は無い（単位の側で会社が決まる）。
- 制約: units_pkey、`uq_units_code` UNIQUE(code)（全社で1つ・会社ごとではない）、tenant_id と line_id の外部キー。呼び方の表は pkey と unit_id の外部キーだけ。
- 利用者が作った trigger は line_units・units・呼び方の表のどれにも無い（pg_trigger で0件）。
- 本番の文字の符号は UTF8。`lower(normalize('ｹース', NFKC))` → `ケース`、`'ＰＡＣＫ'` → `pack`、ひらがな→カタカナの translate で `けーす` → `ケース` を本番で確かめた。

## 3. 本番の中身（2026-12-29）

- line_units の有効な行は全社共通の10件だけ。会社独自の行は、無効も含めて全部の会社で0件。
- 全社共通の10件: Case(カートン)・Box(BOX)・Pack(パック)・Piece(枚)・Set(セット)・本・点・個(個)・Booklet・MasterCarton。
- 呼び方は48件（Case 15・Pack 8・Box 7・Piece 7・Set 5・MasterCarton 2・Booklet 1・個/本/点 各1）。
- 呼び方どうしを正規化して比べ、別の単位で同じ語になる組は0件（同じ語が2つの共通単位に分かれていない）。

## 4. 会社独自の単位が書き込まれる道（全部）

`grep -rnE "INSERT INTO (public\.)?(line_)?units|UPDATE (public\.)?(line_)?units|INSERT INTO (public\.)?(line_)?unit_aliases"`（backend/app・scripts・新しい migrations）で11か所。

| 場所 | 何をするか | 会社独自の行か |
|---|---|---|
| `backend/app/routers/units.py:137` | 追加（POST /units） | はい（tenant_id = 自分の会社）。IntegrityError を受けていない → code の重複は今 500 |
| `backend/app/routers/units.py:170` | 変更（PATCH /units/{id}） | はい |
| `backend/app/routers/units.py:196` | 無効にする（DELETE） | はい（is_active を FALSE にするだけ） |
| `backend/app/routers/units.py:320` | CSV 確定の更新 | はい |
| `backend/app/routers/units.py:330` | CSV 確定の追加 | はい。例外は全部 500 `UNIT_IMPORT_COMMIT_ERROR`（同:338-341） |
| `backend/app/routers/super_admin_units.py:154・192・220・408・418` | 運営の共通単位の追加・変更・無効・CSV | いいえ（tenant_id NULL だけ） |
| `backend/app/routers/super_admin_units.py:270` | 運営の呼び方の追加 | いいえ（共通単位の呼び方） |

- 自動で会社独自の単位を作る道（解析・取り込み・種まき）は見つからない。
- CSV の下見（`backend/app/routers/units.py:249-284`）は `_parse_units`（同:54-84）の英語の文を `errors` に返す。画面 `frontend/src/pages/units/UnitImportPage.tsx:86-89` がそのまま出す。誤りが1件でもあれば確定のボタンを押せない（同:57）。

## 5. 画面と失敗の文の仕組み

- 会社の単位の画面 `frontend/src/pages/units/UnitsPage.tsx`: 保存の失敗は `setError(e.message)`（:127・:148 ほか）。
- `frontend/src/lib/api.ts:125` `errorMessageFromDetail`: detail が文字列で `frontend/src/lib/apiErrorReason.ts:11` の表にあれば i18n の文。dict なら `detail.detail`。`ApiError.responseDetail` に dict が残る（`frontend/src/lib/api.ts:177`）。dict を画面で読む前例: `frontend/src/pages/admin/PaymentMethodList.tsx:87`。
- 運営の単位の画面 `frontend/src/pages/super-admin/components/UnitMasterPanel.tsx`（DataTable・EmptyState・Modal の金型を使用）。
- 注意の枠の金型 `frontend/src/components/Callout.tsx`（warning / info）。
- アプリに問い合わせの画面は無い（App.tsx に支援の道が無い）。「運営に問い合わせてください」は既存の文 `frontend/src/locales/ja.json:745` に前例がある。

## 6. 試験の型

- 本物の PostgreSQL の試験の型: `backend/tests/test_own_inventory_pg.py`（`RLS_ADMIN_DATABASE_URL` が無ければ skip、使い捨て DB、`tests.rls_bootstrap._apply_migration`）。
- 単位の表を作る古い移行: 20260919_020000（public.units）→ 20260922_080000 で line_units・line_unit_aliases に名前替え。
- 最新の移行: `migrations/20261229_120000_add_orders_trouble_reason.sql`。登録は `scripts/run_all_migrations.sh:1548`。

## 7. まだ確かめていないこと

- なし（本番の会社独自の単位が0件のため、すでに重なっている行も0件）。
