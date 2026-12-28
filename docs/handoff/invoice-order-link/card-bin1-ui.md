---
mode: handoff
---

# カード 便1-UI — 見積と請求書での仕入元の選択・分割・社内用の備考（画面）

- 枝: `release/invoice-order-link-bin1-ui`（main から新しく作る）
- 設計（先に全部読む）: `docs/handoff/invoice-order-link/design.md` の §4（D7・D8・D9・D20〜D23・D32・D35〜D40・D49・D53・D58）、§6 の K3・K4・K11・K15、§7
- 目的: 担当者が、在庫表と同じ候補から商品を選び、1つの商品を複数の仕入元に分け、社内用の備考を残せるようにする。
- 状態: PO 実装承認済み（2026-12-28 チャット「1,今までの内容はすべて合意する、」「PRマージ、デプロイまで完走させてくれ。」）
- 始める条件: 便1-API（`card-bin1-api.md`）が本番に入っていること。
- 担当: クラウドの Sonnet（実装）。Opus は審査・PR 作成・マージ。実装役は push で終わる。
- この便の範囲: 画面だけ。注文・仕入れ中・取り置きの画面は便2。

読んだ節（docs/handoff/design-partner-card-ops/guards/）: 00-common.md・04-worktree.md・10-executor.md。
照合結果: 命令は cd で始める・1手順の命令は1つずつ流す・push は -u を付ける。どれもこのカードに入れた。

「作業場所」は、依頼文の手順で作った場所のフルパスに置き換える。行番号のずれは関数名で探し、記録して続ける。

## 1. 直してよいファイル（これ以外は触らない）

| ファイル（`frontend/src/` の下） | すること |
|---|---|
| `pages/inventory/inventoryRowsQuery.ts`（新規） | 在庫表の問い合わせの引数を作る関数 |
| `pages/inventory/InventoryPage.tsx` | 上の関数を呼ぶ形に替えるだけ |
| `pages/quote-create/useItemCandidates.ts`（新規） | 候補・条件・初めの値を読む |
| `pages/quote-create/LineItemSources.tsx`（新規）と、その story | 仕入元の選択と分割の部品 |
| `pages/quote-create/LineItemsTable.tsx`・`lineItems.ts`・`quoteDraft.ts` | 候補の選び方、仕入元の列、送る形 |
| `pages/quote-create/QuoteCreatePage.tsx`・`pages/invoice-create/InvoiceCreatePage.tsx` | 候補の読み込み、条件、備考（社内用） |
| `pages/quote-detail/QuoteDetailPage.tsx`・`pages/invoice-detail/InvoiceDetailPage.tsx` | 選んだ仕入元、知らせ、選び直し、備考 |
| `pages/inventory/InventorySettingsPanel.tsx` | 表示の設定2つ |
| `pages/inventory/OwnInventoryFormFields.tsx`・`pages/inventory/OwnInventoryPage.tsx` | 単価の見出しの文字だけ（D58） |
| `pages/quote-create/useDraftInventory.ts` | 使う所が無くなったら消す |
| `locales` の `ja.json`・`en.json` | 文字 |
| 上のファイルの試験と、`/invoices/draft-inventory` を直書きしている試験 | §3 |

## 2. 変更

色・余白は `tokens.css` の値だけを使う。部品は `components/` の金型だけを使う（`Select`・`TextField`・`Textarea`・`AsyncCombobox`・`Button`・`Badge`・`Callout`・`Toggle`・`Stack`・`DataTable`・`Modal`）。文字は全部 `t()` で出す。

### 2-1. 在庫表と同じ条件で候補を読む（D7）

- `InventoryPage.tsx` の `load` の中で URL の引数を作っている部分を、`inventoryRowsQuery.ts` の純粋な関数へ移す。在庫表と候補の両方がこれを使う。在庫表が送る引数は1文字も変えない。
- 商品の表の上に、条件の選択を1つ置く。選べるのは「すべての在庫」と、会社のカスタム条件（`GET /inventory/shared-settings`）。条件の中身は `buildEffectiveFilters` で引数にする。条件が読めない人には「すべての在庫」だけを出す。
- その隣に、在庫表と同じ「新しい投稿だけ」の切り替え（`freshOnly`）を `Toggle` で置く。文字は在庫表のキーを使い、初めの値も在庫表と同じ `true`。
- 条件を変えても、既に入れた商品行は変えない。
- `noMatch` の時は問い合わせず、候補を空にする。

### 2-2. 商品の選び方

- 商品の欄（`AsyncCombobox`）は、打った文字で `GET /inventory/item-candidates` を呼ぶ。1件の候補は在庫の1行。表示は「商品名 ・ 状態 ・ 仕入元名 ・ 在庫の数と単位 ・ 払いの値段」。
- 自社の行の仕入元名は、在庫表の提供者の列と同じキーの文字を使う。
- 名前を出さない会社では、仕入元名の代わりに、出ている順で「仕入元1」「仕入元2」と出す（D39）。
- 数が空の行は、在庫の所に「投稿に数がありません」と出す（D37）。
- 払いの値段の説明に「仕入れた値段」と1つ書く（D58）。売る値段と読み違えないため。
- 候補を選ぶと、商品・英語名・状態・単位・まとめの数・重さ・1つ目の仕入元が入る。状態の列は文字だけにし、選ぶ欄をなくす。
- 単位は選んだ行の単位をそのまま入れる。空なら空のまま（D53）。重さは今の `weightForState` と同じ決まりで入れる。
- カテゴリの選択は、今の見た目のまま残し、`work_code` の引数として渡す。選択肢は `/invoices/draft-inventory` を使わず、在庫表の種別と同じ所から読む。
- 商品のページから渡された行（商品だけが決まっている行）は、商品名を出したまま、`product_id` を付けて候補を引く。仕入元を選ぶと状態などが入る。

### 2-3. 請求単価（D35）

- 1つ目の仕入元を選んだ時だけ、`GET /inventory/item-candidates/default-price` を同じ条件で呼ぶ。円の値を今の `yenToCurrency` で請求の通貨に直して入れる。
- 返った値が空なら、単価は空のまま。担当者が入れるまで作成できない。今ある `lineItems.priceMissing` を出す。
- 呼び出しが失敗した時も空のままにする。0円を入れない。
- 仕入元の選び直し・追加・取り外しでは単価を変えない。手で直した単価も変えない。
- 古い応答で新しい選択を上書きしない。

### 2-4. 仕入元の部品 `LineItemSources`

商品の表に「仕入元」の列を1つ足し、その中に縦に並べる。スマホの幅では、表の今のカードの形に従う。

- 1行に、仕入元の選択（`Select`）・数（`TextField`）・外すボタン。1行だけの時は外せない。
- 選択肢は、商品・状態・まとめの数が同じで、単位が同じか空の行。`product_id` を付けて引く。既に選んだ行は出さない。
- 選んである行が候補に無い時は、控えの名前と値段でそのまま出す（D49）。
- 「＋ 仕入元を追加」を押すと、足りない数を初めの値にして1行増やす。行の在庫を超えない。残りの候補が無い時は押せない。
- 仕入元が1つだけの時は、商品の数を変えると仕入元の数も同じに動く。在庫の数で止まる。2つ以上なら動かさない。
- 商品の数は、1つの仕入元の在庫で止めない。足りない分は別の仕入元から出すため。

知らせ（`role="status"`。1商品に1つ。上から先に当たったもの）:

| 場合 | 文 | 作成 |
|---|---|---|
| 仕入元の数が在庫より多い | 仕入元{{n}}の数が在庫（{{stock}}）より多いです。 | できない |
| 合計が請求の数より多い | 仕入元の合計が{{count}}多いです。 | できない |
| 合計が足りない | あと{{count}}足りません。仕入元を追加するか、仕入れ中ページで決められます。 | できる |
| 同じ | {{count}}そろいました。 | できる |

単位があれば、数の後ろに単位を付ける。

### 2-5. 送る形

- `toInvoiceItem` に `bundle_size` と `sources` を足す。1つの仕入元は `{row_id, quantity}` で送る。名前・払い・投稿の時刻は送らない。サーバーが引く。
- 作成が断られた時は、今ある失敗の文の出し方（理由コードの表）で出し、入力は消さない。
- 備考（社内用）を、お客様に見せる備考の隣に `Textarea` で置く。ラベルは「備考（社内用・請求書には載りません）」、見積では「備考（社内用・見積書には載りません）」。最大2000文字。

### 2-6. 詳細の画面

- 見積と請求書の詳細で、商品の各行の下に、選んだ仕入元を「仕入元名 ・ 数 ・ 払い」で並べる。未選択なら「仕入元は未選択」と出す。
- 請求書が下書きの時は、`changes` の知らせを仕入元ごとに出す。`gone` は「この仕入元の投稿は今はありません」、自社の行なら「この自社在庫は今は使えません」。値段・数・単位・まとめの数・状態は、選んだ時の値と今の値を並べる。
- 下書きで `invoices.create` を持つ人に「仕入元を選び直す」を出す。`Modal` の中で `LineItemSources` を使い、`PUT /invoices/{id}/items/{item_id}/sources` で保存する。変えていない行は `source_id` で送る。
- 選び直しても、お客様への単価は変わらないことを1文で書く。
- 社内用の備考を出す。請求書は、下書きで直せる人だけ今の PATCH で直せる。
- 発行の後は、どれも読むだけ。

### 2-7. 設定と見出し

- 在庫表の設定の画面に、同じ形の節を1つ足す。「請求書と見積の画面に仕入元名を表示する」と「受注管理に仕入元名を表示する」の2つを `Toggle` で置く。どちらも、在庫表の表示には効かないと説明を1文書く。
- 読み書きは `/inventory/item-source-settings`。`inventory.settings.manage` の無い人には出さない。
- 自社在庫の登録画面と一覧の単価の見出しを「単価（仕入れた値段）」にする。CSV の見出しは変えない。前に書き出したファイルを取り込めなくなるため。

## 3. 試験（今ある試験は消さない・弱めない）

- (a) 引数の関数: 在庫表の今の引数と、移した後の引数が同じ文字になる。絞り込みなし・全部入り・条件の重なりが空、の3通り。
- (b) K3: 同じ条件を選んだ時、候補の問い合わせの絞り込みの引数が在庫表と同じ。
- (c) 仕入元の行を選ぶと、単価に集計の値が通貨を直して入る。選び直しと追加で単価が変わらない。
- (d) 自社の行を最初に選ぶと単価が空で、作成ボタンが押せない。入れると押せる。
- (e) 初めの値の呼び出しが失敗した時、単価が空のまま。
- (f) 分割: 足りない数が初めの値に入る、同じ行を2度選べない、4つの知らせ、作成できる・できない。
- (g) 送る形に `row_id` と数だけが入り、仕入元名と払いが入らない。
- (h) K11: 名前を出さない会社で「仕入元1」と出て、仕入元名の文字が画面に無い。
- (i) 詳細: 知らせの各種類、選び直しの保存、発行の後に選び直しが出ない。
- (j) 設定2つの保存と、権限の無い人に出ないこと。
- (k) 商品のページから渡された行に仕入元を選べる。
- (l) `ja.json` と `en.json` のキーが同じ（今ある検査）。

`/invoices/draft-inventory` を直書きしている試験は、新しい道の応答に替える。確かめている中身は変えない。状態の選択を押していた試験は、候補の行を選ぶ形に替える。

(c)(d) は、守りを一時的に外すと落ちることを1回ずつ確かめ、戻して記録する。

## 4. 停止条件と禁止

- 始める前に、main の `frontend/api-contract/openapi.json` に `/inventory/item-candidates` があることを見る。無ければ `BLOCKED: 便1-API が main に無い` で終える。
- このカードに無い変更が要る・中身がカードと合わない時は、直さずに `NEEDS_DECISION:` で終える。
- サーバー側（`backend/`）と移行を触らない。`/invoices/draft-inventory` の受け口は残す。片付けは便5。
- 新しい金型を作らない。生の select・input、色の直書き、`ui-allow` の追加をしない。要る時は `NEEDS_DECISION:` で終える。
- 仕入元名と払いを、URL・記録・ブラウザーの保存場所に入れない。
- PR を作らない。マージしない。main を取り込まない。台帳（active-work.d）を commit しない。
- commit 文は Write でファイルに書いて `git commit -F` で流す。git は1命令ずつ流す。
- 1つの発言は600文字以内にし、長い報告は番号付きに分ける。

## 5. 手順

手順1 始める条件を見る
    cd 作業場所 && grep -c "/inventory/item-candidates" frontend/api-contract/openapi.json
    期待する出力: 1以上。

手順2 部品を入れてから、§2 と §3 を作る。
    cd 作業場所/frontend && npm ci
    期待する出力: exit 0。

手順3 検査を流す
    cd 作業場所/frontend && npx tsc --noEmit
    cd 作業場所/frontend && npm run check:all
    cd 作業場所/frontend && npx vitest run
    cd 作業場所/frontend && npm run build
    期待する出力: 4つとも exit 0。

手順4 古い道を使う所が無いことを見る
    cd 作業場所 && git grep -n "draft-inventory" -- frontend/src
    期待する出力: 0件。

手順5 commit と push
    git add で §1 のファイルだけを足し、`git commit -F` で commit する（1行目 `feat: choose and split supplier sources on quotes and invoices`、末尾 `Co-Authored-By: Claude Sonnet 5.6 <noreply@anthropic.com>`）。
    cd 作業場所 && git diff origin/main --numstat
    cd 作業場所 && git push -u origin release/invoice-order-link-bin1-ui
    cd 作業場所 && git ls-remote origin release/invoice-order-link-bin1-ui
    期待する出力: §1 のファイルだけ。push した番号が手元の commit と同じ。

## 6. 報告

- 受領確認: 最初に「カード 便1-UI を受領」と1行書く。
- 完了報告に手順1〜5 の結果の行と、(a)〜(l) と試験の名前の対応を書く。
- 使った金型の一覧と、足した文字のキーの数を書く。
- 止まった時は、手順の番号・最後のコマンド・止まった理由の原文を書く。
- 最後の行は `DONE`、`BLOCKED: 理由`、`NEEDS_DECISION: 内容` のどれか。

END OF CARD
