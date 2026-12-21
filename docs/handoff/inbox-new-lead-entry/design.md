# design: PC受信箱のヘッダーに「新規リード」入口を追加する

> この文書は何か: 受信箱の上部から、リード画面と同じ「新規リード登録」の画面を開けるようにする設計書。WhatsApp 専用グループ連携の前段。

親（設計仕様書）: [docs/specs/inbox/README.md](../../specs/inbox/README.md) ／ 調査: [docs/handoff/inbox-new-lead-entry/recon.md](./recon.md) ／ 実装カード: [impl-card.md](./impl-card.md)
関連: [docs/handoff/meta-integration-whatsapp-groups/design.md](../meta-integration-whatsapp-groups/design.md) §8（12/20 の PO の言葉）

- 起案: 2026-12-22 Claude Opus（設計担当）
- 区分: 既存テーマ（受信箱）の延長（STANDARD-WORKFLOW §1.8）。
- 新しい ADR は作らない: リードを手で作る道（ADR-015）と作成は Modal（ADR-122）は既にある。本件は同じ画面への入口を1つ足すだけで、方針は変わらない。
- 守る ADR: 画面の文字はすべて `t()` を通し ja/en に同じキーを置く（ADR-027）／部品は既存の金型（Button・Modal・TextFieldControl 等）だけを使う（ADR-144）／保存後は写しを無効化する（ADR-1054）。
- 状態: 設計案作成済み・Opus 自己審査 APPROVE（§9）。PO 実装承認: 2026-12-22「PRマージ、デプロイまで完走させてくれ」。

## 1. 目的と PO の言葉

- PO の言葉（2026-12-20、recon §1）: 「まず入口をPC画面の受信箱のヘッダーアクションに追加」「受信箱のヘッダーアクションに追加もしくは移動させたい」。
- 2026-12-22 PO が選択肢「1」を選択（入口の設計から作る）。
- 奥の目的: WhatsApp 専用グループは「先にリードを作っておく」必要がある。受信箱で仕事をしたまま、リードを作れるようにする。

## 2. KGI（○×で判定）

| # | 基準 |
|---|---|
| K1 | PC の受信箱（幅 1280px）の上部、テンプレートの左に「新規リード」ボタンがある（リード作成の権限がある人だけ） |
| K2 | ボタンを押すと、リード画面と同じ「新規リード登録」の画面（15項目）が受信箱の上に開く。登録するとリードが1件作られ、リード一覧に出る |
| K3 | スマホ幅では受信箱にこのボタンは出ない（今のヘッダーの操作行と同じ） |
| K4 | リード作成の権限が無い人には出ない |
| K5 | リード画面の「新規登録」ボタンは残り、今までどおり同じ画面が開く（入口は移動ではなく追加） |
| K6 | 受信箱の縦横のはみ出しは 0px のまま（768px・1280px） |
| K7 | 色・寸法の直書き 0件、文言はすべて `t()`、日英の文言キーが一致（`npm run check:all`・lint が緑） |

## 3. 技術の方法

### 3-1. 方針: 作成画面を1つの部品にして、2つの入口から使う（SSOT）

今の作成画面は `frontend/src/pages/leads/LeadsPage.tsx` の中に直接書いてある（recon §3-1、`frontend/src/pages/leads/LeadsPage.tsx:74-97,164-192,298-422`）。受信箱に同じものを書き写すと、項目が2か所に分かれる。そこで、作成画面を `LeadCreateModal` という部品に切り出し、リード画面と受信箱の両方から使う。

### 3-2. 変更するファイル

1. 新規 `frontend/src/pages/leads/LeadCreateModal.tsx`
   - `frontend/src/pages/leads/LeadsPage.tsx:74-97`（`CreateFormState`・`emptyCreateForm`）、`:164-192`（保存処理）、`:298-422`（画面）をそのまま移す。項目・順番・選択肢・送る値は1文字も変えない。
   - 受け取る値: `{ open: boolean; onClose: () => void }`。
   - 開くたびに入力を空に戻す（今の `frontend/src/pages/leads/LeadsPage.tsx:292` の `setCreateForm(emptyCreateForm)` と同じ動き。`open` が false→true になったときに戻す）。
   - 保存に成功したら `invalidate(["leads"])`（`useInvalidateApi`、ADR-1054）→ `onClose()`。
   - 失敗の文は画面の中（フォームの上）に `<div className="error-message">` で出す。理由: 今はページ上部に出すが、画面が上に重なっていて見えにくい。受信箱にはページ上部の失敗欄が無い。
2. 変更 `frontend/src/pages/leads/LeadsPage.tsx`
   - 上の3か所を消し、`<LeadCreateModal open={showCreate} onClose={() => setShowCreate(false)} />` に置き換える。
   - ボタン（`:291-293`）は残す。`onClick` は `setShowCreate(true)` だけにする。
   - 使わなくなった import（`ChannelTypeCombobox`・`CountryCombobox`・`TextareaControl`・`MANUAL_LEAD_STATUS_CODES`）を消す。`TextFieldControl` は案件化の画面（`:442,445`）で使うので残す。
3. 変更 `frontend/src/pages/inbox/InboxPage.tsx`
   - `usePermissions` を使い、`hasPermission("leads.create")` のときだけ、`headerActionsContent`（`:86-116`）の先頭（テンプレートの左）にボタンを足す:
     `<Button variant="primary" size="md" type="button" onClick={() => setShowLeadCreate(true)} aria-label={t("inbox.newLead")} data-tooltip={t("inbox.newLead")}>{t("inbox.newLead")}</Button>`
   - `const [showLeadCreate, setShowLeadCreate] = useState(false);` を足し、`<LeadCreateModal open={showLeadCreate} onClose={() => setShowLeadCreate(false)} />` を返す要素の中に置く。
   - スマホでは `showHeaderActions`（`:84`）が false なので出ない。新しい分岐は書かない。
4. 変更 `frontend/src/locales/ja.json`・`frontend/src/locales/en.json`: `inbox.newLead` を足す（ja「新規リード」／en「New Lead」）。`leads.newLead`（ja「新規登録」）は受信箱では何を作るか分からないため使わない。
5. 試験（新規）
   - `frontend/src/pages/leads/LeadCreateModal.test.tsx`: 名前を入れて登録 → `POST /leads` に今と同じ15項目が送られ、`onClose` が呼ばれる。失敗時は画面の中に失敗の文が出る。
   - `frontend/src/pages/inbox/InboxPage.newLead.test.tsx`: PC・権限あり → ボタンがあり、押すと「新規リード登録」の画面が開く／権限なし → 無い／スマホ幅 → 無い。
   - 既存 `frontend/src/pages/leads/LeadsPage.statusSave.test.tsx` は変えずに通る（K5）。

### 3-3. 触らない範囲

- バックエンド・DB・`POST /leads` の中身（ADR-015）。
- 受信箱の会話一覧の作り（`meta_messages` から作る、recon §3-3）。作ったリードは、メッセージが来るまで受信箱の一覧に出ない。今のリード画面から作った場合と同じ動き。
- スマホ版の受信箱（Android 側の担当）。
- WhatsApp グループ作成の画面・「保存してグループを作成」の2択（PO 未回答、次の便）。

## 4. 代わりの案と選ばなかった理由

| 案 | 内容 | 選ばなかった理由 |
|---|---|---|
| B | 受信箱のボタンから `/leads` 画面へ移動する | 受信箱の仕事が途切れる。PO の言葉は「受信箱にリードを作成する機能」 |
| C | 受信箱に作成画面を書き写す | 項目が2か所に分かれる（SSOT に反する）。片方だけ直す事故が起きる |
| D | 部品を `frontend/src/components/` に置く | リードだけで使う画面。`components/` は全画面共通の金型の置き場（ADR-144） |

## 5. 弊害・トレードオフと対処

| 弊害 | 対処 |
|---|---|
| 768px 幅でヘッダーのボタンが4つになり、横にはみ出すおそれ | 既存の見張り `frontend/tests-e2e/visual-language/inbox-page-no-vertical-overflow.spec.ts` が CI で捕まえる。落ちたら実装カードの想定分岐で止める |
| リード画面の失敗の文の場所が、ページ上部から作成画面の中に移る | 画面が重なっている間に見える場所へ移るだけ。文の中身は同じ |
| 作ったリードが受信箱の一覧に出ないので、作れたか分かりにくい | 今回は既存の動きのまま。受信箱に出す条件は WhatsApp 便で PO に聞く（PO 未回答の項目） |

## 6. 受け入れ基準と検証方法

| 基準 | 検証方法 |
|---|---|
| K1 ボタンがある | `frontend/src/pages/inbox/InboxPage.newLead.test.tsx`（CI）。本番反映後に Opus が https://app.salesanchor.jp/lead-chat を PC 幅で開き、画面写真を記録する（ログインできない場合は「まだ確かめていません」と報告し PO の目視に回す） |
| K2 同じ画面が開き、登録できる | `frontend/src/pages/leads/LeadCreateModal.test.tsx` と `frontend/src/pages/inbox/InboxPage.newLead.test.tsx`（CI）。本番では開いて閉じるだけ確かめる（本番にテストのリードを作らない） |
| K3 スマホ幅で出ない | `frontend/src/pages/inbox/InboxPage.newLead.test.tsx`（CI） |
| K4 権限なしで出ない | `frontend/src/pages/inbox/InboxPage.newLead.test.tsx`（CI） |
| K5 リード画面の入口が残る | 既存 `frontend/src/pages/leads/LeadsPage.statusSave.test.tsx` が変えずに通る（CI） |
| K6 はみ出し 0px | CI の画面検査（`frontend/tests-e2e/visual-language/inbox-page-no-vertical-overflow.spec.ts`、768・1280） |
| K7 直書き無し・文言一致 | CI の lint・`check:all`・i18n 検査が緑。差分が §3-2 のファイル（と書類）だけであることを審査役が確かめる |

## 7. 外部・過去事例の参照と我々への応用

- 外部事例は使わない。理由: 既にある画面への入口を足すだけで、作り方の選択に外部の数値は要らない。
- 過去事例: リード画面の作成画面（ADR-122 で Modal のまま残した）をそのまま使う。

## 8. 維持の仕組み

- 守り手: `frontend/src/pages/inbox/InboxPage.newLead.test.tsx`、`frontend/src/pages/leads/LeadCreateModal.test.tsx`、`frontend/tests-e2e/visual-language/inbox-page-no-vertical-overflow.spec.ts`
- 対象: 受信箱の入口が消える・権限の無い人に出る・スマホに出る・送る項目がずれる・ヘッダーがはみ出す。PR のたびに CI で確かめる。
- 関所なしの部分: 作成画面の項目を将来足すとき、部品が1つなので1か所直せば両方に効く。2つ目の作成画面を書かないことは審査役が人手で見る。

## 9. 設計審査（Opus 自己審査・同一AIのため独立審査ではない）

- 判定: **APPROVE**
- 根拠: 変更箇所は recon の行番号で特定済み。送る項目は移すだけで変えない。バックエンド・DB に触らない。K1〜K7 はすべて CI の試験か本番の目視で ○× が決まる。
- 未解決: 作ったリードを受信箱に出す条件・「保存してグループを作成」の2択は PO 未回答。本件の範囲外とし、WhatsApp 便で聞く。
