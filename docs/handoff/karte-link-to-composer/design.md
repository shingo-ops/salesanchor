# design: カルテで発行したリンクを受信箱の返信欄へ入れる

> この文書は何か: カルテの「登録リンクを発行」「住所を追加」「請求先を変更」を押すと、返信欄に案内の文とリンクが入るようにする設計書。

親（設計仕様書）: [docs/specs/inbox/README.md](../../specs/inbox/README.md) ／ 調査: [docs/handoff/karte-link-to-composer/recon.md](./recon.md) ／ 実装カード: 便1 [impl-card.md](./impl-card.md)・便2 [impl-card-2.md](./impl-card-2.md)・便3 [impl-card-3.md](./impl-card-3.md)
関連: ADR-127（登録後フォーム。追補に理由を残す）、ADR-110、ADR-1091、ADR-142、ADR-143、ADR-027、ADR-144、ADR-1071

- 起案: 2026-12-23 Claude Opus（設計担当）
- 区分: 既存テーマ（受信箱）の延長
- 状態: 設計案作成済み・Opus 自己審査 APPROVE（§9）。PO 承認: 2026-12-23「1」と「確立したなら進める」「PRマージ、デプロイまで完走させてくれ」。2026-12-23 本番反映（#5956。§10）。便2（§11）も本番反映済み（#5963）。PO の目視: 2026-12-26 に送れない会話で K5 のとおりの動き。送れる会話は未了。便3（§12）は設計・自己審査済み

## 1. 目的

- PO の言葉: recon §1。
- 奥の目的: 担当者がリンクを写して貼る手間を無くし、全部のメッセージツールで同じボタンから送れるようにする。

## 2. KGI（○×で判定）

| # | 基準 |
|---|---|
| K1 | 送れる会話で「登録リンクを発行」を押すと、返信欄に案内の文とリンクが1つ入る。住所の追加・請求先の変更も同じ |
| K2 | 押しただけでは送信されない（送信の通信が0回） |
| K3 | 書きかけの文は消えず、空行を挟んで後ろに足される |
| K4 | リンクを待つ間に別の会話へ移ったら、移った先の返信欄には何も入らない |
| K5 | 送れない会話・送信中・画像を付けている時は返信欄に入れず、今までどおりリンクと「コピー」が出る |
| K6 | 相手の言語が「日本語」なら日本語、それ以外（自動・英語）は英語の文が入る |
| K7 | 発行に失敗したら、失敗と次にすることが画面に出る |
| K8 | 会話を切り替えると、前の人のリンクはカルテに残らない |
| K9 | 色・寸法の直書き0件、文言は ja と en に同じキー（lint・`check:all` が緑） |

## 3. 技術の方法

### 3-1. 方針

- 返信欄に入れてよいかの判定と差し込みは、返信欄の状態を持つ `useInboxState` に1つの関数で置く。カルテ側は「入ったか・入らなかったか」だけを受け取る。
- 案内の文は文言ファイル（ja/en）だけに置く。リンクの期限の日数は文に書かない。期限を決めているのは backend で、写すと2か所になる。
- backend・DB は変えない。

### 3-2. 変更するファイル

1. 新規 `frontend/src/pages/inbox/registrationLinkMessage.ts`
   - `RegistrationLinkType`（`register`・`add_address`・`change_billing`）と `buildRegistrationLinkMessage(i18n, type, url, recipientLanguage)`。`recipientLanguage` が `ja` なら ja、それ以外は en の文を `i18n.getFixedT` で取り出す。`i18n` は `useTranslation()` から受け取る（`frontend/src/i18n.ts` を直接読み込むと、`react-i18next` を差し替えている既存の試験が動かなくなる）。
2. 変更 `frontend/src/pages/inbox/useInboxState.ts`
   - `insertRegistrationLink(leadId, type, url): boolean` を足す。待っている間の変化に負けないよう、判定は ref の最新値で行う。
   - 入れる条件: 開いている会話が `leadId` と同じ、読み込み済みのメッセージも同じ人のもの、送れる、送信中でない、画像が付いていない。
   - 入れたらカルテの引き出し（狭い幅）を閉じて `true`、入れなければ何もせず `false`。
3. 変更 `frontend/src/pages/inbox/InboxPage.tsx`: 上の関数をカルテへ渡す。
4. 変更 `frontend/src/pages/inbox/InboxKartePanel.tsx`
   - `ActionBar` に `key={leadDetail.id}` を付ける。
   - 発行のあと関数を呼ぶ。`true` ならメニューを閉じて知らせを出す。`false` なら今までどおりリンクと「コピー」を出す。
   - 失敗したら失敗の知らせを出し、メニューは開いたままにする。
   - 待つ間に会話が変わって部品が消えていたら、知らせもリンクも出さない。
5. 変更 `frontend/src/locales/ja.json`・`frontend/src/locales/en.json`: `registration` に案内の文3つと知らせ2つを足す。
6. 試験: 新規 `frontend/src/pages/inbox/registrationLinkMessage.test.ts`、新規 `frontend/src/pages/inbox/useInboxState.insertLink.test.tsx`、変更 `frontend/src/pages/inbox/InboxKartePanel.actionBar.test.tsx`、変更 `frontend/tests-e2e/karte-visual-gate.spec.ts`。

### 3-3. 触らない範囲

- 送信の処理・送信前の確認（ADR-142）・翻訳。
- backend・DB・リンクの期限と回数。
- 見積書・請求書（送る形が未決。recon §4）。
- スマホの受信箱（別の画面。ADR-1089）。
- カルテの見た目（色・配置・CSS）。

## 4. 代わりの案と選ばなかった理由

| 案 | 内容 | 選ばなかった理由 |
|---|---|---|
| B | 押したらすぐ送る | PO が「担当者が確かめて送る」を選んだ |
| C | 送信用の新しいボタンを作る | PO が既存のカルテのボタンを使うと決めた |
| D | 案内の文を画面の表示言語で入れる | 表示言語は担当者のもの。海外のお客様に日本語が入り、送信前の確認で毎回止まる |

## 5. 弊害・トレードオフと対処

| 弊害 | 対処 |
|---|---|
| 言語が「自動」の日本人のお客様にも英語の文が入る | 担当者が確かめて送る。相手の言語を「日本語」にすれば日本語で入る。送信前の確認（自動は日本語以外として扱う）と同じ規則 |
| 押すたびに新しいリンクが作られ、文も足される | 今も押すたびに作られる。発行中はボタンを押せない。余分な文は担当者が消せる |
| リンクだけ欲しい時にコピー欄が出なくなる | 返信欄から写せる。送れない会話では今までどおりコピー欄が出る |
| 書きかけの日本語を翻訳すると、リンクも翻訳にかかる | 翻訳の下書きは送る前に担当者が見る。今も手で貼ったリンクで同じ |

## 6. 受け入れ基準と検証方法

| 基準 | 検証方法 |
|---|---|
| K1 | `frontend/src/pages/inbox/useInboxState.insertLink.test.tsx`・`frontend/tests-e2e/karte-visual-gate.spec.ts`（CI） |
| K2 | `frontend/tests-e2e/karte-visual-gate.spec.ts` で送信の通信が0回（CI） |
| K3 | `frontend/src/pages/inbox/useInboxState.insertLink.test.tsx`（CI） |
| K4 | `frontend/src/pages/inbox/useInboxState.insertLink.test.tsx`（別の人の id では `false`、返信欄は変わらない）と `frontend/src/pages/inbox/InboxKartePanel.actionBar.test.tsx`（部品が消えたあとに知らせを出さない）（CI） |
| K5 | `frontend/src/pages/inbox/useInboxState.insertLink.test.tsx`（送れない・画像あり）と `frontend/src/pages/inbox/InboxKartePanel.actionBar.test.tsx`（`false` でコピー欄）（CI） |
| K6 | `frontend/src/pages/inbox/registrationLinkMessage.test.ts`（CI） |
| K7 | `frontend/src/pages/inbox/InboxKartePanel.actionBar.test.tsx`（CI） |
| K8 | `ActionBar` の `key` を審査役が差分で確かめる |
| K9 | CI の lint・`check:all`・i18n 検査 |
| 本番 | 反映後に、配信中の画面のファイルに新しい文言があることを Opus が確かめる。実際のお客様の会話ではリンクを発行しない。見た目は PO の目視 |

## 7. 外部・過去事例の参照と我々への応用

- 外部事例は使わない。理由: 既にある発行と返信欄をつなぐだけで、作り方の選択に外部の数値は要らない。
- 過去事例: ADR-127 の二段の止め（画面と backend）はそのまま使う。

## 8. 維持の仕組み

- 守り手: §6 の試験4本。対象: 別の人の返信欄に入る・勝手に送る・書きかけが消える・失敗が無言になる。PR のたびに CI で動く。
- 新しいメッセージツール（WhatsApp など）も同じ返信欄を使うので、足すものは無い。

## 9. 設計審査（Opus 自己審査・同一AIのため独立審査ではない）

- 判定: **APPROVE**
- 根拠: 変更箇所は recon の行番号で特定済み。別の人へ入る道は「id の一致」と `key` の2つで塞ぐ。backend・DB・送信の処理に触らない。K1〜K9 は ○× で決まる。
- 未解決: 見積書・請求書の送り方（範囲外。PO に聞く）。

## 10. 本番反映の記録と残り

- 反映: #5956 を 2026-12-23 05:39 JST にマージ。本番反映の実行 51164212537 は成功。05:47 ごろ、本番の配信ファイルに新しい知らせの文が入っていることを確かめた。
- 確かめていないこと: 本番の画面でボタンを押す確認。実際のお客様の会話にリンクを発行することになるため、Opus は行っていない。PO の目視で確かめる。
- 審査で出た軽微な点（どれも合流を止めない判断）:

| # | 内容 | 扱い |
|---|---|---|
| 1 | リンクを待つ間に翻訳の確認画面を開くと、リンクが翻訳文に入らず、送信後に返信欄からも消える | 便2（§11）で直す。確認画面が開いている間は返信欄に入れず、コピー欄を出す |
| 2 | 送信の確認画面が開いている間にリンクが入ると、「そのまま送る」でリンクも一緒に送られる（あて先は同じ人） | 1と同じ直しで防ぐ |
| 3 | K5 の「送信中は入れない」に試験が無い | 1を直す時に試験を足す |
| 4 | 住所の追加・請求先の変更のボタンが渡す種類に、部品の試験が無い | 1を直す時に試験を足す |
| 5 | 画面点検の「送信0回」は、返信欄に入った直後に数えている | 1を直す時に見直す |
| 6 | 受信箱の仕様書の索引で、この設計の状態が古かった | 直した（#5962） |

## 11. 便2: 確認画面が開いている間は返信欄に入れない

### 11-1. なぜ

- §10 の1と2。担当者が確かめていないリンクが送られる、またはリンクが送られずに消える。PO の「担当者が確かめて送る」に反する。
- 加えて、リンクを待つ間にカルテの外を押すとメニューが閉じる（`frontend/src/pages/inbox/InboxKartePanel.tsx:368-377`）。返信欄に入れなかった時のコピー欄はメニューの中にあるので、担当者には何も見えない。

### 11-2. KGI（○×で判定）

| # | 基準 | 検証方法 |
|---|---|---|
| K10 | 翻訳の確認画面か送信の確認画面が開いている間は、返信欄の文が変わらない。閉じた後に発行すると入る | `frontend/src/pages/inbox/useInboxState.insertLink.test.tsx` と、新規の試験 InboxMessageThread.outboundConfirm.test.tsx（CI） |
| K11 | 送信中は返信欄の文が変わらない | `frontend/src/pages/inbox/useInboxState.insertLink.test.tsx`（CI） |
| K12 | 返信欄に入れなかった時は、待つ間にメニューが閉じていてもコピー欄が見え、リンクの在りかを知らせる文が1回出る | `frontend/src/pages/inbox/InboxKartePanel.actionBar.test.tsx`（CI） |
| K13 | 住所の追加は `add_address`、請求先の変更は `change_billing` を発行と差し込みの両方に渡す | `frontend/src/pages/inbox/InboxKartePanel.actionBar.test.tsx`（CI） |
| K14 | 画面点検で、返信欄に入って通信が落ち着いた後も送信の通信が0回 | `frontend/tests-e2e/karte-visual-gate.spec.ts`（CI） |

### 11-3. 方法

1. `frontend/src/pages/inbox/useInboxState.ts`: 「確認画面が開いている」を持つ ref と、それを書き換える関数 `setOutboundConfirmOpen(open)` を足す。`insertRegistrationLink` は開いている間 `false` を返す。
2. `frontend/src/pages/inbox/InboxMessageThread.tsx`: 2つの確認画面のどちらかが開いているかを `useEffect` で知らせる。部品が消える時は「閉じた」に戻す。
3. `frontend/src/pages/inbox/InboxPage.tsx`: 関数を渡す。
4. `frontend/src/pages/inbox/InboxKartePanel.tsx`: `false` の時はコピー欄に加えてメニューを開き、知らせを出す。確認画面を閉じる操作でもメニューは閉じるので、知らせの文で開き直し方を伝える。
5. `frontend/src/locales/ja.json`・`frontend/src/locales/en.json`: 知らせの文を1つずつ足す。

- 確認画面を閉じて送る瞬間にすき間は無い。「閉じた」と「送信中」は同じ操作の中で決まり、同じ描画で反映される。発行の結果は別の処理として届くので、間に入れない。
- 触らない範囲は §3-3 と同じ。確認画面の文・見た目・送信の処理は変えない。

### 11-4. 代わりの案

| 案 | 選ばなかった理由 |
|---|---|
| 確認画面が閉じるまで待ってから入れる | 送った直後の空の返信欄に入る。担当者が気づかない |
| 確認画面の開閉を `useInboxState` へ移す | 変更が大きい。知らせるだけで足りる |
| 確認画面が開いている間は発行のボタンを押せなくする | 発行を待つ間に確認画面を開く場合を防げない |

### 11-5. 自己審査（同一AIのため独立審査ではない）

- 判定: **APPROVE**。根拠: 変える場所は画面の部品3つ・状態の hook 1つ・文言だけ。入れない側に倒す直しなので、誤って送る道は増えない。K10〜K14 は試験で決まる。
- 承認の扱い: PO が承認済みの「担当者が確かめて送る」（§1）を守るための不具合直し。新しい決定は含まない。

## 12. 便3: 送れない会話で、返信欄に入れなかった理由を出す

### 12-1. なぜ

- 2026-12-26 の PO の目視で、期限切れの会話を使い「返信欄にリンクは入らず、カルテ上に表示された。」となった。K5 のとおりの動きだが、知らせに理由が無く、故障に見える（recon §5 F15）。
- PO 承認: 2026-12-26、選択肢「理由も出すように直す」に「1」。

### 12-2. KGI（○×で判定）

| # | 基準 | 検証方法 |
|---|---|---|
| K15 | 送れない会話でリンクを作ると、「この会話には今は送れないため、返信欄には入れていません。」と、コピーのしかたが1つの知らせに出る。リンクと「コピー」も今までどおり出る | `frontend/src/pages/inbox/InboxKartePanel.actionBar.test.tsx` と、画面点検 `frontend/tests-e2e/karte-visual-gate.spec.ts` の `[karte-link]` 2件目（CI） |
| K16 | 送れる会話で、画像を付けている・送信中・確認画面が開いている・会話を読み込み中の時は、K15 の文を出さない（嘘の理由を出さない）。今までの知らせが出る | `frontend/src/pages/inbox/useInboxState.insertLink.test.tsx` と `frontend/src/pages/inbox/InboxKartePanel.actionBar.test.tsx`（CI） |
| K17 | 返信欄に入る条件（K1〜K5・K10・K11）は変わらない | 今ある試験の確かめ（CI） |

### 12-3. 方法

1. `frontend/src/pages/inbox/registrationLinkMessage.ts`: 結果の型 `RegistrationLinkInsertResult`（`inserted`・`cannot_send`・`not_now`）を足す。
2. `frontend/src/pages/inbox/useInboxState.ts`: `insertRegistrationLink` が `true`・`false` の代わりにこの型を返す。`cannot_send` は、その人の会話を読み込み済みで `canSend` が偽の時だけ。送れるかの判定は今の `canSend` をそのまま使い、別に作らない。
3. `frontend/src/pages/inbox/InboxKartePanel.tsx`: `cannot_send` の時だけ、知らせの題を理由にし、今までの文を説明の行に置く。2文になるので8秒出す。
4. `frontend/src/locales/ja.json`・`frontend/src/locales/en.json`: 理由の文を1つ足す。

- 文に「7日」と書かない。期限を決めているのは backend で、Discord の部屋が無い時も同じ文になるため。
- 触らない範囲は §3-3 と同じ。知らせの部品と CSS も変えない。
- 画面点検を1件足す。`frontend/AGENTS.md` の「E2E テスト更新ルール」が、`frontend/src/pages/inbox/InboxKartePanel.tsx` を変えたら同じ PR で `frontend/tests-e2e/karte-visual-gate.spec.ts` を更新するよう求めているため（最初の設計では入れ忘れ、審査で見つかった）。

### 12-4. 代わりの案

| 案 | 選ばなかった理由 |
|---|---|
| 送れない会話では発行のボタンを押せなくする | リンクを別の手段で送る使い方ができなくなる |
| カルテの中に理由の行を足す | 新しい見た目が要る。同じ所に出る知らせで足りる |
| 理由ごと（期限切れ・部屋なし）に文を分ける | 返信欄に既に詳しい理由が出ている |

### 12-5. 自己審査（同一AIのため独立審査ではない）

- 判定: **APPROVE**。根拠: 返信欄に入る条件は変えず、返す値を2つから3つに分けるだけ。読み込み中に「送れない」と誤って言う道は、読み込み済みの確かめで塞ぐ（recon §5 F13）。K15〜K17 は試験で決まる。

## 13. 便4: 理由をメニューの中の注意書きにし、リンクの左右に余白を作る

### 13-1. なぜ

- 2026-12-28 の PO の目視で、修正が2点出た（recon §6）。右上の知らせは8秒で消え、押した場所からも離れている。リンクは枠の左端に付いている。
- PO 承認: 2026-12-28 の修正の指示そのもの。§12 の K15（知らせに出す）は、この節で置きかえる。

### 13-2. KGI（○×で判定）

| # | 基準 | 検証方法 |
|---|---|---|
| K18 | 送れない会話でリンクを作ると、「この会話には今は送れないため、返信欄には入れていません。」が「登録リンクを発行」のすぐ下、リンクの上に出る。右上の知らせは出ない | `frontend/src/pages/inbox/InboxKartePanel.actionBar.test.tsx` と `frontend/tests-e2e/karte-visual-gate.spec.ts` の `[karte-link]` 2件目（CI） |
| K19 | 注意書きは時間で消えない。メニューを閉じて開き直しても、リンクと一緒に残る | `frontend/src/pages/inbox/InboxKartePanel.actionBar.test.tsx`（CI） |
| K20 | リンクの文字と枠の間が、左右とも12px以上ある | `frontend/tests-e2e/karte-visual-gate.spec.ts` の `[karte-link]` 2件目で、画面の実寸を測る（CI） |
| K21 | 送れる会話で画像を付けている時などは、注意書きを出さず、今までの知らせのまま（嘘の理由を出さない）。返信欄に入った時の動きも変わらない | `frontend/src/pages/inbox/InboxKartePanel.actionBar.test.tsx`（CI） |

### 13-3. 方法

1. `frontend/src/pages/inbox/InboxKartePanel.tsx`: 送れないためにリンクだけを出したかを覚え、リンクの枠の先頭に共通部品 `Callout`（注意）で文を出す。`cannot_send` の時の右上の知らせはやめる。作り直す時は、リンクと一緒に消す。
2. `frontend/src/pages/inbox/InboxPage.css`: 効いていないインラインの指定を消し、`var(--space-2)`・`var(--space-3)` で余白を付ける。左右の 12px は、メニューのほかの行の文字と同じ位置。
3. 登録が済んだ人のメニューでは項目が2つあるので、2つの下に出す（リンクが出る場所と同じ）。
4. 文言は `registration.linkNotInserted` をそのまま使う。新しい文・色・部品は作らない。
- 「コピー」の見た目と文字の大きさは変えない。`--font-size-xs` は効いていなかったので、消しても見た目は同じ。
- 触らない: 返信欄に入れる条件（`frontend/src/pages/inbox/useInboxState.ts`）・共通部品・backend・スマホ専用の画面。

### 13-4. 代わりの案

| 案 | 選ばなかった理由 |
|---|---|
| 注意書きと右上の知らせを両方出す | 同じ文が2か所に出る。PO の指示は置きかえ |
| 入力欄の下の小さい灰色の文（`comp-field__hint`）を使う | 入力欄の補足のための見た目。残る注意の枠は `Callout` が正 |
| 定義の無い変数を全部直す（recon F21） | 画面をまたぐ別の仕事。見た目が一度に変わるので、PO に別に聞く |

### 13-5. 弊害と対処・維持

- 注意書きのあとにお客様から返事が来て送れるようになっても、開いたままの注意書きは変わらない。もう一度発行を押すと、返信欄に入り注意書きは消える。
- 外部事例は使わない。自社の共通部品と PO の指示だけで決まるため。
- 余白が再び効かなくなった時は、K20 の実寸の確かめが CI で落ちる。

### 13-6. 自己審査（同一AIのため独立審査ではない）

- 判定: **APPROVE**。根拠: 表示だけの変更で、送る・返信欄に入れる動きに触らない。余白の原因は実物で確定（recon F17）。K18〜K21 は試験で決まる。
