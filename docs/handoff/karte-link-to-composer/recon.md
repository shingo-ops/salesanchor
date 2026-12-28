# recon: カルテで発行したリンクを受信箱の返信欄へ入れる

> この文書は何か: カルテの「…」で発行するリンクが、今どう作られ、どう送られているかを実物で確かめた記録。

設計: [docs/handoff/karte-link-to-composer/design.md](./design.md) ／ 実装カード: [impl-card.md](./impl-card.md)
関連 ADR: ADR-127（登録後フォーム3種）、ADR-110（カルテの帯と「…」）、ADR-1091（出すリンクは登録済みかどうかで決める）、ADR-142・ADR-143（送信前の言語の確認）、ADR-027（文言）、ADR-144（部品）、ADR-1071（失敗の文）、ADR-1089（スマホは別の画面）

- 基準: origin/main `83ca3a2f7`（2026-12-23）
- 既存 ADR の検索: 「登録リンク」「返信欄」「registration-tokens」で docs/adr を検索。返信欄へ入れる決まりは無い。ADR-127 は「受信箱の発行ボタンの最終的な配置・文言」を範囲外と書いている。

## 1. PO の言葉（2026-12-23）

- 「受信箱のカルテにフォームを送信したり、見積もり、請求書を発行したりするボタンを付けたがこれを使いたいと考えている」
- 選択肢「カルテのボタンを押すと、返信欄に文とリンクが入り、担当者が確かめて送る」に「1」。
- 「確立したなら進める」「PRマージ、デプロイまで完走させてくれ」。

## 2. 事実

| # | 事実 | 場所 |
|---|---|---|
| F1 | リンク発行は `POST /registration-tokens` に `lead_id` と `type` を送る。返る `registration_url` をメニューの中に出し、「コピー」を押すと写せる。返信欄には入らない | `frontend/src/pages/inbox/InboxKartePanel.tsx:372-384,443-456` |
| F2 | 発行に失敗しても画面に何も出ない（`catch` が空） | `frontend/src/pages/inbox/InboxKartePanel.tsx:379-380` |
| F3 | 帯（`ActionBar`）に `key` が無い。会話を切り替えても部品が残り、前の人のリンクが消えない | `frontend/src/pages/inbox/InboxKartePanel.tsx:255-263,358-359` |
| F4 | 未登録なら「登録リンクを発行」、登録済みなら「住所を追加」「請求先を変更」 | `frontend/src/pages/inbox/InboxKartePanel.tsx:411-442` |
| F5 | 返信欄の中身は `draft`。会話を切り替えると空になる | `frontend/src/pages/inbox/useInboxState.ts:298,659-694` |
| F6 | 送れない会話（24時間の窓が閉じた・Discord の部屋が無い）と送信中は、返信欄に入力できない | `frontend/src/pages/inbox/useInboxState.ts:820-827`、`frontend/src/pages/inbox/InboxMessageThread.tsx:811-827` |
| F7 | 画像が付いていると画像だけを送り、返信欄の文は送らずに消す | `frontend/src/pages/inbox/useInboxState.ts:843-847` |
| F8 | 相手の言語は会話ごとに「自動・日本語・英語」。自動のときに、かなの入った文を送ろうとすると確認の窓が出る | `frontend/src/pages/inbox/useInboxState.ts:306-314`、`frontend/src/pages/inbox/InboxMessageThread.tsx:237-248` |
| F9 | 知らせの部品 `toast`（success・error）は受信箱で使用済み | `frontend/src/pages/inbox/InboxMessageThread.tsx:25,231` |
| F10 | リンクは期限7日・1回だけ使える。期限は backend だけが持つ | `backend/app/routers/registration_tokens.py:85-88` |
| F11 | スマホの受信箱はこのカルテ部品を使わない | ADR-1089 |
| F12 | 見積書・請求書は PDF を保存するだけ。受信箱で送れる添付は画像だけ。お客様が開ける請求書のページは無い | `frontend/src/pages/inbox/useInboxState.ts:1026`、`backend/app/routers/leads.py:2444` |

## 3. 外部の仕様

- i18next: `getFixedT(言語)` で、画面の表示言語と別の言語の文を取り出せる（Context7 `/i18next/i18next`、版 v26.0.2 の資料。使用中は `^26.1.0`）。

## 4. 未確認

- 見積書・請求書を返信欄からどの形で送るか（PDF か、リンクか）。PO に聞く。本件の範囲外。

## 5. 便3の調べ（2026-12-26・origin/main c20467db3）

- PO の言葉: 「返信欄にリンクは入らず、カルテ上に表示された。」（画面写真つき。期限切れで送れない会話）。理由も画面に出す直しに「1」。

| # | 事実 | 場所 |
|---|---|---|
| F13 | 送れるかは `can_send_at_all` と Discord の部屋の有無で決まる。会話を読み込む前も「送れない」と同じ値になる | `frontend/src/pages/inbox/useInboxState.ts:825-830` |
| F14 | 返信欄に入れる関数は `true`・`false` だけを返す。入れなかった理由は呼んだ側に伝わらない | `frontend/src/pages/inbox/useInboxState.ts:852-859` |
| F15 | 入れなかった時の知らせは、理由に関係なく1種類 | `frontend/src/pages/inbox/InboxKartePanel.tsx:392-400` |
| F16 | 知らせの部品は、題の下に説明の行を足せる（見た目も用意済み）。出ている時間は決めなければ4秒 | `frontend/src/components/loading/Toast.tsx:6,20-22,43`、`frontend/src/loading-animations.css:312` |

## 6. 便4の調べ（2026-12-28・origin/main 441ec6acd）

- PO の言葉（画面写真つき）: 8秒の知らせは「登録リンクを発行の下に注意書きとして表示させてくれ」。「登録リンクのURLが左詰めになってワークギリギリから書かれているのでカードの左右に余白を作ってほしい」。

| # | 事実 | 場所 |
|---|---|---|
| F17 | リンクの枠の余白は `var(--spacing-2)`、文字は `var(--font-size-xs)` と書かれている。どちらも `frontend/src` のどこにも定義が無く、効いていない（余白 0） | `frontend/src/pages/inbox/InboxKartePanel.tsx:474`、定義の一覧 `frontend/src/tokens.css:14,75-77` |
| F18 | メニューの各行の文字は左右 `var(--space-3)`（12px）内側から始まる。「コピー」も同じ決まりが当たる | `frontend/src/pages/inbox/InboxPage.css:1444-1457` |
| F19 | 消えずに残る注意の枠は共通部品 `Callout` にある。色・余白・文字は全部トークン | `frontend/src/components/Callout.tsx`、`frontend/src/components/Callout.css` |
| F20 | 会話を切り替えると、この帯は作り直される。前の人の注意書きは残らない | `frontend/src/pages/inbox/InboxKartePanel.tsx:260` |
| F21 | 定義の無い変数を使う所は、このほかにも 126 か所ある（`fallback` の無い `var()` を数えた。コメントの中や、動きの中で定義する物を含む可能性があり未精査） | 2026-12-28 に grep で数えた |
