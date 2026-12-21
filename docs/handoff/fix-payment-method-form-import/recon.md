# 振込先フォームの読み込み先を明示する

対象: 振込先登録画面を読み込むと、画面部品ではなく型・変換用のファイルを読むことがある問題。

## 確認した事実

| 事実 | 根拠 |
| --- | --- |
| 3ファイルは同時に新規作成された | commit `66f773570d83b7ca99f5506c1c8642e5f79b51f1`、2026-11-30 16:08:31 JST。PR #5879。 |
| `frontend/src/pages/admin/PaymentMethodForm.tsx` は画面の入力欄 | `frontend/src/pages/admin/PaymentMethodForm.tsx:13-31` の入力用propsとexport。`docs/handoff/viewer-contract-stage/card-2-2c3.md:31` も「Modal の中の欄」と定める。 |
| `frontend/src/pages/admin/paymentMethodForm.ts` は型・変換 | `frontend/src/pages/admin/paymentMethodForm.ts:1-12`。同D14は「型・空の形・行⇔入力の変換・送る形」と定め、`frontend/src/pages/admin/paymentMethodForm.test.ts:1-9` がこの変換を検証する。 |
| `frontend/src/pages/admin/PaymentMethodList.tsx` は両者を組み合わせる | `docs/handoff/viewer-contract-stage/card-2-2c3.md:31` は「SectionCard・Tabs・行の一覧・Modal・ConfirmModal」と定める。同ファイル `frontend/src/pages/admin/PaymentMethodList.tsx:20-35` は画面部品と型・変換を読む。 |
| データの保存先は重複していない | `docs/adr/ADR-1079-payment-method-versions.md:16-21`。振込先は `tenant_invoice_payment_methods` と銀行・Wiseの詳細表が正本で、B2B請求書は `payment_method_id` のみを持つ。 |

## 発生条件と根因

`frontend/src/pages/admin/PaymentMethodList.tsx:20` が拡張子なしで `./PaymentMethodForm` を読み込む。macOSの大文字・小文字を区別しないファイルシステムでは、`frontend/src/pages/admin/PaymentMethodForm.tsx` と `frontend/src/pages/admin/paymentMethodForm.ts` が曖昧になる。ViteはTypeScriptファイルを先に解決し、型・変換用の後者から `PaymentMethodForm` という画面部品のexportを探すため、起動時に失敗する。

再現した失敗:

```
SyntaxError: The requested module '/src/pages/admin/PaymentMethodForm.ts' does not provide an export named 'PaymentMethodForm'
```

`origin/main` に追跡されるのは `frontend/src/pages/admin/PaymentMethodForm.tsx` と `frontend/src/pages/admin/paymentMethodForm.ts` であり、画面部品と同じ大文字表記のTypeScriptファイルはない。macOS上で同名のように見えたのはファイルシステムの大文字・小文字を区別しない挙動であり、ファイルやデータが二重に存在する証拠ではない。

## 影響

`frontend/src/pages/admin/TenantProfilePage.tsx:28` が `PaymentMethodList` を読み、アプリのルートが `TenantProfilePage` を静的に読む。このため振込先画面に限らず、Viteがアプリ全体を起動できず、管理センターのE2Eも止まる。

## 対象外

DB、migration、API、RLS、権限、振込先の値、i18n、デザイントークン、画面の金型、およびADR-1061/1079の正本設計は変更しない。
