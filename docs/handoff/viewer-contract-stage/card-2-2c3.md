# card: 便2-2c3 会社情報の画面に振込先の登録の欄を足す（ADR-1061・ADR-1079）

- 状態: 実装の承認済み。PO 2026-11-30「1」（振込先の欄の指示書を書き、作るところまで進める）。この指示書が main に入ってからクラウドに渡す。
- きっかけ: 振込先は本番の全社で0行。入れる画面も書く口も無い（design.md §3-4f）。
- 設計: docs/handoff/viewer-contract-stage/design.md §3-4f（口・画面・誤りの形）・§3-4（表の決まり）・§3-4b（口の約束）。版の手順は docs/handoff/invoice-create-portfolio/design.md §3-8。
- 担当: クラウドの Sonnet。§1 のファイルだけを作る・直す。本番・secrets・DB・migrations には触らない。PR は作らない（Opus が作る）。
- 基準: origin/main `1e235c7d0`。行番号がずれていたら「変更前」の文字列で場所を探す。件数が §0-3 と合わなければ BLOCKED。
- 危険便か: いいえ（migrations/・deploy.yml・本番 scripts/ に触らない。表・列・見張りは変えない）。
- 本カードの許可・禁止は、過去便の禁止条項をすべて上書きする。

## Opus の決めごと

- D1 新しい口は backend/app/routers/invoice_payment_methods.py の1ファイルに置く。形は backend/app/routers/issuer_profiles.py と同じ（text() の SQL・tenant_table_ref で表名・record_audit_log・commit の後に reset_tenant_context）。backend/app/main.py に import と include_router を issuer_profiles の直後に足す（prefix "/api/v1"・dependencies=[Depends(get_current_tenant)]）。
- D2 型は backend/app/schemas/invoice_payment_methods.py に Pydantic で置く。region は Literal["domestic","overseas"]、method_type は Literal["bank","wise"]、入れ物 bank と wise はどちらも Optional。決まりの確かめは router の中ではなく、同じ schemas か新しい backend/app/services/invoice_payment_method_rules.py の関数（normalize と check。issuer_rules.py と同じ形）で行い、DB を使わない単体の試験で確かめる。
- D3 GET /admin/invoice-payment-methods?region=: 今の版（superseded_by_id IS NULL AND deleted_at IS NULL）で、詳細（method_type に合う方）がある行を ORDER BY sort_order, id で返す。is_active が false も返す。region を省くと両方。権限 tenant.profile.view。
- D4 返す1行: id・region・method_type・display_name・sort_order・is_active・updated_at と、bank（銀行の詳細の全項目か null）・wise（Wise の詳細の全項目か null）。口座番号と IBAN は全桁。
- D5 POST: normalize → check → 誤りがあれば 422 detail={"fields": {...}}。一覧の行を INSERT（RETURNING id）→ 詳細の行を INSERT（payment_method_id・tenant_id・method_type を入れる）→ audit（action "create"・old_data None）→ commit → reset → 読み直して返す（201）。
- D6 PUT /admin/invoice-payment-methods/{method_id}: 古い行を今の会社の表から読む。無ければ 404 detail="not_found:payment_method"。今の版でなければ 409 detail="payment_method_stale"。body の method_type が古い行と違えば 422 detail="payment_method.type_immutable"、region が違えば 422 detail="payment_method.region_immutable"（何も書かない）。そのあと normalize → check → 新しい一覧の行と詳細の行を INSERT → `UPDATE 一覧 SET superseded_by_id = :new, updated_at = NOW(), updated_by_user_id = :uid WHERE id = :old AND superseded_by_id IS NULL AND deleted_at IS NULL`。0行なら rollback して 0行の判定（D8）。1行なら audit（action "update"・record_id は新しい id・old_data は古い版・new_data は新しい版）→ commit → reset → 新しい行を返す。sort_order・is_active だけの変更でも必ず新しい版にする（design.md §3-4f）。
- D7 DELETE /admin/invoice-payment-methods/{method_id}: `UPDATE 一覧 SET deleted_at = NOW(), updated_at = NOW(), updated_by_user_id = :uid WHERE id = :id AND superseded_by_id IS NULL AND deleted_at IS NULL`。0行なら D8。1行なら audit（action "delete"・old_data は消す前の行・new_data None）→ commit → reset → 204。消す前の行は UPDATE の前に読む。
- D8 0行のときの判定: 取引を戻した直後に `await reset_tenant_context(db, tenant_id)` を呼ぶ（戻すと会社の文脈 app.tenant_id と search_path が消えるため。前例 backend/app/routers/tenant_commission_settings.py:109〜:110）。そのあと同じ表で `SELECT id FROM 一覧 WHERE id = :id` を読む。無ければ 404 "not_found:payment_method"、あれば 409 "payment_method_stale"。
- D9 見張りの断り（P0001）: 書く道（POST・PUT・DELETE）の中の DB の書き込みを try で包み、sqlalchemy.exc.DBAPIError の元の誤りの SQLSTATE が "P0001" のときだけ rollback し、続けて `await reset_tenant_context(db, tenant_id)` を呼んでから 409 "payment_method_stale" にする。SQLSTATE を読む関数（例 `_is_guard_refusal(exc) -> bool`）を1つ作り、単体と実 PostgreSQL の両方で試す。asyncpg の誤りでは SQLSTATE は `exc.orig` の `sqlstate` か `pgcode` にある。どちらにあるかは実 PostgreSQL の試験で確かめ、両方を見る（前例 backend/app/routers/super_admin_tax_rates.py:58〜:60 と backend/app/services/tcg_distribution_svc.py:748〜:750 の `orig.__cause__` の読み方に合わせる）。P0001 以外の DB の誤りはそのまま上げる。
- D10 決まり（normalize と check）:
  - 文字の欄は前後の空白を取り、空は None。wise_currency は大文字にする。
  - 必須の空は "required"。一覧: display_name。銀行: account_holder・bank_name・bank_branch・bank_account_type・bank_account_number。Wise: account_holder・wise_currency・wise_email。
  - wise_currency が `^[A-Z]{3}$` でなければ "currency"。wise_email が `^[^@\s]+@[^@\s]+$` でないか 255 字を超えれば "email"。
  - method_type が bank なのに bank が無い、または wise が来た（wise も同じ）ときは fields {"method_type": "detail_mismatch"}。
  - sort_order は整数（既定 0）、is_active は真偽（既定 true）。
- D11 audit の old_data・new_data は返す1行（D4）と同じ形で、bank.bank_account_number と wise.iban を下4桁にする（文字数が4以下ならそのまま。None は None）。table_name は "tenant_invoice_payment_methods"。
- D12 backend/app/realtime/topics.py の NO_SIGNAL_ROUTES に3行を `("PUT", "/api/v1/admin/issuer-profiles/{region}"): _PENDING,` の直後に足す: `("POST", "/api/v1/admin/invoice-payment-methods")`・`("PUT", "/api/v1/admin/invoice-payment-methods/{method_id}")`・`("DELETE", "/api/v1/admin/invoice-payment-methods/{method_id}")`。値は _PENDING。
- D13 理由コード: payment_method_stale を frontend/src/lib/apiErrorReason.ts の API_ERROR_REASON_KEYS に `payment_method_stale: "apiError.paymentMethodStale",` で足す（payment_method の行の直後）。payment_method を NOT_FOUND_TARGET_KEYS に `payment_method: "apiError.notFoundTarget.payment_method",` で足す（最後の行の後ろ）。数を直す: frontend/src/lib/apiErrorReason.test.ts の 31→32・67→68、backend/tests/test_api_error_reason_sync.py の一覧に "payment_method_stale"（"payment_method" の直後）と 67→68（2か所）。ja.json と en.json の apiError に paymentMethodStale の文、apiError.notFoundTarget に payment_method の名前を足す。payment_method.type_immutable と payment_method.region_immutable は表に足さない（画面から届かない。design.md §3-4f）。
- D14 画面: 新しいファイル frontend/src/pages/admin/paymentMethodForm.ts（型・空の形・行⇔入力の変換・送る形・422 の欄の理由→文言キー）、PaymentMethodForm.tsx（Modal の中の欄）、PaymentMethodList.tsx（SectionCard・Tabs・行の一覧・Modal・ConfirmModal）。TenantProfilePage.tsx は import 1行と `<PaymentMethodList canEdit={canEdit} />` を `<IssuerProfileSection canEdit={canEdit} />` の直後に足すだけ。
- D15 画面の欄と金型は design.md §3-4f のとおり。種類は Select（options は bank・wise の2つ。文字は t()）。口座の種類は TextField（Select にしない）。Toggle は InvoiceRegistrationField.tsx と同じく id と外側の label で名前を付ける。直すときは種類の Select を disabled にする（地域はタブで決まり、直すときは変えない）。Wise のときは Callout（variant "info"。title は必須なので見出しの文言キーも D18 に足す）で注意書き。ConfirmModal は default export（`import ConfirmModal from`）、ほかの金型は名前付きの export。消すは ConfirmModal（danger）。通信は lib/api の api.get・api.post・api.put・api.delete、一覧の読みは useApiQuery、保存・消すのあとは useInvalidateApi（frontend/src/lib/query/apiQuery.ts:105。前例 ChannelMastersPage.tsx）で一覧の口の頭の言葉を取り直す。useApiCache は使わない。誤りの見せ方は IssuerProfileSection.tsx と同じ（422 は欄の下、それ以外は error-message の文）。404・409 のあとは一覧を読み直す。
- D16 行の一覧の1行に出すもの: 表示名・種類の文字・Wise なら通貨・銀行なら口座番号の下4桁（「末尾 1234」の形。t() の差し込み）・is_active が false なら「使わない」の印・canEdit が真なら「直す」「消す」の Button（variant は既存の画面で使う値から選ぶ。新しい variant を作らない）。
- D17 試験の会社番号は 948（2026-11-30 origin/main の backend/tests と migrations で `\b948\b` は0件）。2社目の試験には 949（同じく0件）を使う。
- D18 文言キーは ja.json と en.json の新しい塊 "paymentMethods" に置く（今は無い）。キーは両方で同じにする。日本語の直書きは0（ADR-027）。

## 0. カード発行前チェック

| # | 確かめたこと | 結果 |
|---|---|---|
| 1 | 設計の節（§3-4f）と PO の答えを指している | ○ |
| 2 | 触るファイルを §1 に全部並べた（新しく作る9・直す8） | ○ |
| 3 | 直すファイルの「変更前」の文字列を 1e235c7d0 で数えた（§0-3） | ○ |
| 4 | 危険パス（migrations/・deploy.yml・本番 scripts/）を含まない | ○ |
| 5 | 対象外（表・見張り・読む側の services/invoice_payment_methods.py・請求書の作成画面・PDF）を書いた | ○ |
| 6 | 画面の文字はすべて t()。ja.json と en.json に同じキーを足す | ○ |
| 7 | 新しい置き場所を作らない（値は今の3表だけ。種類の正本は表の CHECK） | ○ |
| 8 | 試験のコマンドは今のリポジトリにある（pytest・vitest・tsc・eslint）。実 PostgreSQL の試験は CI で動き、手元では skip と出てよい（先例 backend/tests/test_invoice_totals_pg.py） | ○ |
| 9 | 停止の条件を §4 に書いた | ○ |
| 10 | 報告の形を §5 に書いた | ○ |

## 0-2. 読んだ節

- docs/ai-agents/executor-checklist.md の 00-common・03-file・10-executor。
- docs/handoff/design-partner-card-ops/guards/00-common.md（1手順1コマンド・出力に上限・プレースホルダなし・commit と push は git log で確かめる）・11-lint.md。照合: 手順はすべて `cd` で始まる（L01）・`gh pr create` なし（L08）・`rm ` なし（L11）・`gh run view` なし（L21）・`--admin` `--auto` なし（L18）・`sleep` なし。

## 受領確認

最初の返事の1行目と2行目に次を書く。

```
RECEIVED viewer-contract-bin2-2c3 HEAD=（git rev-parse HEAD の40文字）
本報告はカード 便2-2c3 会社情報の画面に振込先の登録の欄を足す の実行結果である
```

## 0-3. 実装前点検

手順2で数える。1つでも違えば停止する（BLOCKED）。

| # | ファイル | 数える文字列 | 期待 |
|---|---|---|---|
| P1 | backend/app/realtime/topics.py | `("PUT", "/api/v1/admin/issuer-profiles/{region}"): _PENDING,` | 1 |
| P2 | backend/app/main.py | `issuer_profiles.router, prefix="/api/v1", tags=["issuer_profiles"],` | 1 |
| P3 | frontend/src/pages/admin/TenantProfilePage.tsx | `<IssuerProfileSection canEdit={canEdit} />` | 1 |
| P4 | frontend/src/lib/apiErrorReason.test.ts | `toBe(31)` | 1 |
| P5 | frontend/src/lib/apiErrorReason.test.ts | `toBe(67)` | 1 |
| P6 | backend/tests/test_api_error_reason_sync.py | `== 67` | 2 |
| P7 | frontend/src/locales/ja.json | `"paymentMethods": {` | 0 |
| P8 | backend/app/routers/ | `invoice-payment-methods` | 0 |
| P9 | backend/app/services/tenant.py | `trg_payment_method_version_guard` | 2 |
| P10 | backend/tests/ と migrations/ | `\b948\b` と `\b949\b`（git grep -E -w） | 0 と 0 |

## 1. 触るファイル

新しく作る（9）:
- backend/app/routers/invoice_payment_methods.py
- backend/app/schemas/invoice_payment_methods.py
- backend/app/services/invoice_payment_method_rules.py
- backend/tests/test_invoice_payment_method_rules.py（DB を使わない単体）
- backend/tests/test_invoice_payment_methods_pg.py（実 PostgreSQL。形は test_invoice_totals_pg.py）
- frontend/src/pages/admin/paymentMethodForm.ts
- frontend/src/pages/admin/paymentMethodForm.test.ts
- frontend/src/pages/admin/PaymentMethodForm.tsx
- frontend/src/pages/admin/PaymentMethodList.tsx

直す（8）:
- backend/app/main.py（import 1行・include_router 1塊）
- backend/app/realtime/topics.py（3行）
- backend/tests/test_api_error_reason_sync.py（一覧に1行・67→68 を2か所）
- frontend/src/pages/admin/TenantProfilePage.tsx（import 1行・部品1行）
- frontend/src/lib/apiErrorReason.ts（2行）
- frontend/src/lib/apiErrorReason.test.ts（31→32・67→68）
- frontend/src/locales/ja.json・frontend/src/locales/en.json

触らない: migrations/・backend/app/services/tenant.py・backend/app/services/invoice_payment_methods.py・backend/app/services/invoice_renderer.py・backend/app/routers/invoices.py・backend/app/routers/issuer_profiles.py・frontend/src/components/（金型を足さない・直さない）・backend/tests/conftest.py。

## 2. 試験に入れること

単体（test_invoice_payment_method_rules.py）:
- 銀行の必須5つが1つずつ空だと、その欄が "required"。SWIFT と銀行の住所は空で通る。
- Wise の必須3つ。通貨 "usd" は "USD" になって通る。"US" と "USDT" は "currency"。メール "a@b" は通り、"ab"・"a b@c"・256字は "email"。任意の5つは空で通る。
- method_type bank に wise の入れ物、bank の入れ物が無い、の2つが "detail_mismatch"。
- 下4桁にする関数: "1234567"→"4567"、"123"→"123"、None→None。
- _is_guard_refusal: sqlstate "P0001" の偽の誤りで真、"23505" で偽。

実 PostgreSQL（test_invoice_payment_methods_pg.py。会社 948 と 949。router の関数を直接呼ぶ。後始末で両方のスキーマを消す）:
- K1 銀行（国内用）と Wise（海外用）を POST し、GET（region 省略・domestic・overseas）が今の版だけを sort_order, id の順に返す。is_active false の行も返る。
- K2 PUT で新しい id が返り、GET には新しい id だけが出る。古い id を services/invoice_payment_methods.load_payment_version で読むと古い中身が読める。
- K3 古い id への PUT と DELETE は 409 payment_method_stale。消した id への PUT も 409。無い id（例 999999）は 404 not_found:payment_method。会社 948 の id を会社 949 の文脈で PUT・DELETE すると 404（949 には一覧の行を入れない。id は会社ごとの SERIAL で番号が重なるため）。試験は router の関数を呼ぶ前に set_tenant_context(db, 948) を流す。古い id への DELETE が 409 になったあと、同じ session で `SELECT current_setting('app.tenant_id', true)` が '948' であることを確かめる（試験の役には RLS が当たらないので、文脈が戻ったことを値で確かめる）。
- K4 種類を変える PUT は 422 payment_method.type_immutable、地域を変える PUT は 422 payment_method.region_immutable。どちらも一覧の行の数が変わらない。
- K5 詳細の表の行を直接 UPDATE して P0001 を起こし、_is_guard_refusal が真になる（SQLSTATE が sqlstate と pgcode のどちらにあったかを報告に書く）。
- K6 POST・PUT・DELETE で audit_logs が1行ずつ増え、action が create・update・delete。口座番号 "1234567" は "4567"、IBAN も下4桁。
- K7 GET は詳細の無い一覧の行（試験の中で一覧だけを INSERT した行）を返さない。

画面（paymentMethodForm.test.ts）:
- 行⇔入力の変換で銀行と Wise の全欄が往復する。
- 送る形: bank のときは bank だけ、wise のときは wise だけを持つ。空の文字は null。
- 422 の detail.fields の理由（required・currency・email・detail_mismatch）を文言キーに直す。知らない理由は無視する。

## 3. 手順

1. `cd` で作業場所を作る: `git fetch origin` → `bash scripts/new-worktree.sh release/viewer-contract-bin2-2c3-payment-methods` → 表示された場所へ cd。ブランチが origin にあれば `git switch -C release/viewer-contract-bin2-2c3-payment-methods origin/release/viewer-contract-bin2-2c3-payment-methods`（merge は使わない。scripts/agent-hooks/cloud/rules.md）。
2. `./scripts/dev/executor-preflight.sh` を流す。§0-3 を1つずつ数える（git grep -c か grep -c）。違えば BLOCKED。
3. §1 のファイルを D1〜D18 のとおり作る・直す。
4. 試験を流す（1つずつ）:
   - `cd backend && python3.12 -m pytest tests/test_invoice_payment_method_rules.py tests/test_invoice_payment_methods_pg.py tests/test_api_error_reason_sync.py tests/test_realtime_topics.py tests/test_issuer_profiles.py -q`（Python 3.12 の venv。先例 docs/handoff/auth-new-device-approval/stageW-card.md:163〜:164）
   - `cd frontend && npx vitest run src/pages/admin/paymentMethodForm.test.ts src/lib/apiErrorReason.test.ts`
   - `cd frontend && npx tsc --noEmit -p .`
   - `cd frontend && npx eslint src/pages/admin/PaymentMethodList.tsx src/pages/admin/PaymentMethodForm.tsx src/pages/admin/paymentMethodForm.ts src/pages/admin/TenantProfilePage.tsx`
   - `cd frontend && node scripts/check-i18n-keys.js` が無ければ、ja.json と en.json の paymentMethods のキーが同じことを `node -e` で数えて報告する。
5. 日本語の直書きが無いことを確かめる: `cd frontend && grep -nP '[\x{3040}-\x{30ff}\x{4e00}-\x{9fff}]' src/pages/admin/PaymentMethodList.tsx src/pages/admin/PaymentMethodForm.tsx src/pages/admin/paymentMethodForm.ts`（コメント以外で0行）。
6. commit の文は Write でファイルに書き、`git commit -F /tmp/commit-msg-2c3.txt` で記録する（文は Write でこのファイルに書く）。git は1回に1つの命令。push は `git push -u origin release/viewer-contract-bin2-2c3-payment-methods`。push のあと `git log --oneline -3 origin/release/viewer-contract-bin2-2c3-payment-methods` で確かめる。

## 4. 止まる条件（BLOCKED か NEEDS_DECISION で止め、理由を書く）

- §0-3 の数が1つでも違う。
- §1 に無いファイルを直す必要が出た（金型の足し・conftest の直し・表の直しを含む）。
- 実 PostgreSQL の試験の準備（bootstrap_tenant_schema）で振込先の3表か見張りができない。
- 新しい金型（frontend/src/components/）か、新しい色・寸法の値が要ると分かった。
- 試験が赤で、理由がこのカードの外にある。
- Bash の文に psql の語を書かない。秘密の値を出さない。

## 5. 報告の形（1件600字まで。長いときは分ける）

1. 受領確認の2行。
2. §0-3 の P1〜P10 の数（表）。
3. 作った・直したファイルの一覧と行数（git diff --stat の生の出力）。
4. §3 手順4・5 のコマンドごとの結果（通った数・落ちた数・skip の数。実 PostgreSQL の試験が手元で skip なら skip と書く）。
5. K5 の SQLSTATE がどちらにあったか。
6. push の確かめ（git log の3行）。
7. 最後の行に DONE か BLOCKED: か NEEDS_DECISION:。

END OF CARD
