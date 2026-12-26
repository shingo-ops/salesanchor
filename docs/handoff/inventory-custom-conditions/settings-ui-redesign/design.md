# design: 在庫表の設定画面の作り直し（見た目と操作）

> この文書は何か（専門用語なしの1行）: PO が選んだ見本どおりの設定画面を、決まった部品・色の決まり・翻訳の決まりを守ってアプリに作る設計図。

- 親: [在庫表の会社共通表示設定とカスタム条件 design.md](../design.md)
- 現在地: [docs/handoff/inventory-custom-conditions/settings-ui-redesign/recon.md](./recon.md)
- 既存決定: [ADR-144](../../../adr/ADR-144-ui-component-governance.md)（金型）、[ADR-067](../../../adr/ADR-067-design-token-enforcement.md)（色・寸法）、[ADR-027](../../../adr/ADR-027-ui-internationalization.md)（翻訳）、[ADR-099](../../../adr/ADR-099-sa-inventory-model.md)（在庫の正本）
- 状態: 設計審査済み（同じ AI の自己審査）。PO 承認済み（2026-12-23 チャットで「1」＝成功条件10項目を承認し設計書を記録。同じ返事で「PRマージ、デプロイまで完走させてくれ」と実装からマージ・本番反映までを委任）。実装カード: [card-bin1.md](./card-bin1.md)。

## 1. 目的と、使う人に見える変化

在庫表の設定を、管理者が迷わず早く直せるようにする。

| 場面 | 今 | 作り直し後 |
|---|---|---|
| 列を出す・隠す | チェック欄が縦に7つ | 1行ずつスイッチ。右に「表示中」「隠し中」。「タイトル」は鍵の印と「いつも表示」 |
| 全員に効くこと | 小さな説明文1行 | 出さない（PO 2026-12-24「この表示は不要」で注意の帯を取りやめ。§11） |
| 保存済みの条件 | 名前と「編集」「削除」 | 名前と中身の要約（例「単価 〜6,000円 ／ 状態：Sealed box」）。行を押すと直す画面、ごみ箱で消す |
| 新しい条件 | 入力欄が一覧の下に常に並ぶ | 「＋ 新しい条件を作る」でパネルごと切り替え。1 名前 → 2 しぼりこむ → 3 並べる順番 → 中身の要約 → 保存 |
| 状態・仕入元 | 押すと浮かぶ一覧（検索なし） | 1行にたたむ。「選択」で検索つきの一覧が開き、選んだ物が上に来る。「決定」で閉じる。選んだ物は札で3件まで、残りは「ほか◯件」 |
| 保存の結果 | 失敗だけ表示 | 下に「自動で保存しました（会社の全員に反映済み）」も出す |

権限の無い人の画面（説明文だけ）は変えない。

## 2. 対象と対象外

- 対象: `frontend/src/pages/inventory/InventoryPage.tsx` の設定パネル（recon §2 の `:497-523`）、新しい部品ファイル、金型3つ、`frontend/src/locales/ja.json`/`frontend/src/locales/en.json`、試験。
- 対象外（触らない）: 保存先 `public.tenant_settings` の2列、API（GET/PUT `/inventory/shared-settings`）、権限 `inventory.settings.manage`、サーバーの検査（`backend/app/schemas/inventory_settings.py`）、在庫表の上の「カスタム条件」の選び方（`frontend/src/pages/inventory/InventoryToolbar.tsx:170-180`）と反映の仕方（`applyCustomCondition`）、スマホの絞り込みパネル、DB、migration。
- データ: 新しい保存先・写し・別表を作らない。画面の下書き（入力中の値）は今と同じ画面の中の一時的な状態だけ。

## 3. 部品の割り当て（金型）

### 3-1. 既存の金型をそのまま使う

| 見本の部分 | 金型 |
|---|---|
| パネル・戻る矢印・下の操作欄 | `Drawer`（`onBack`＋`backLabel`、`footer`） |
| 注意の帯 | `Callout variant="warning"` |
| 列のスイッチ | `Toggle`（`aria-label` に列名） |
| 名前 | `TextFieldControl` |
| 単価・数量の下限〜上限 | `ContentToolbarRange`（今と同じ） |
| 条件の行の枠 | `Card variant="container" density="compact"` |
| 行の「直す」・ごみ箱・作るボタン・やめる・保存 | `Button`（ごみ箱は `iconOnly`＋`aria-label`） |
| 中身の要約 | `Callout variant="info"` |
| 絵 | `frontend/src/constants/icons.tsx` の既存の絵（Trash・Plus・Lock・MagnifyingGlass）。新しい絵は足さない |

### 3-2. 金型を3つ作り足す（ADR-144 の登録手順）

PO 許可: 2026-12-23 の「1」（金型を含めた設計書を書く）。実装の承認は別に要る。

**A. `MultiSelect` に `layout="picker"` を足す**（新しい複数選択の金型は作らず、今の金型を広げる）

- 閉じた形: 1行。左に見出し、右に「N件えらび中」（0件なら空）と `Button`「選択」。下に B の札。
- 開いた形: 検索欄（`TextFieldControl`）、注記「全X件中 Y件 ・ えらんだ物が上に来ます」、チェックの一覧（`CheckboxControl`）、下に `Button`「決定」。
- 並び: 選んだ物を先、その後に残り。どちらも渡された順。
- 検索: 名前の一部。大文字と小文字を区別しない。
- 一覧の高さ: 新しいトークン `--comp-multiselect-picker-list-max-h` を `MultiSelect.css` に置き、中で縦に動かす。値はトークンの組み合わせで決め、数値の直書きはしない。
- 足す受け口: `searchPlaceholder`・`searchAriaLabel`・`openLabel`・`doneLabel`・`selectedLabel(n)`・`noteLabel(total, shown)`・`noMatchLabel`・`chipRemoveLabel(name)`・`moreLabel(n)`。文字は呼ぶ側が `t()` で渡す。
- 今の3つの形（popover・inline・row）と既定値は変えない。

**B. `RemovableChips`（新規）**

- 外せる札を横に並べる。`items`（value・label）、`maxVisible`（既定3）、`onRemove(value)`、`removeLabel(name)`、`moreLabel(n)`。
- 4件以上なら3件と「ほか◯件」の文字。
- 札の外すボタンは `Button iconOnly` を使う。生の button は使わない。

**C. `ChoiceCardGroup` に `appearance="pill"` を足す**

- 文字の選択肢を横に並べ、幅が足りなければ折り返す。1つだけ選べる。
- 中身は今と同じ fieldset＋radio（見た目だけ隠す）。矢印キーの操作はブラウザのまま。
- 既定の `appearance` は今のカード形のまま。

`SegmentedToggle` は2〜3個のアイコン専用（`SegmentedToggle.tsx:2,24`）なので使わない。

### 3-3. 画面の分け方

`frontend/src/pages/inventory/InventoryPage.tsx` に全部書くと長くなる。設定パネルの中身を `frontend/src/pages/inventory/InventorySettingsPanel.tsx`（一覧）と `frontend/src/pages/inventory/InventoryConditionForm.tsx`（作る・直す）に分ける。保存（`saveSharedSettings`）・列の切り替え（`toggleSharedColumn`）・条件の保存（`saveCondition`）は `frontend/src/pages/inventory/InventoryPage.tsx` に残し、引数で渡す。状態の置き場は今と同じで増やさない。

## 4. 動き（変更前→変更後）

| 動き | 変更前（`frontend/src/pages/inventory/InventoryPage.tsx`） | 変更後 |
|---|---|---|
| 列の切り替え | `:501-503` Checkbox → `toggleSharedColumn` | `Toggle` → 同じ `toggleSharedColumn`。保存の中身は同じ |
| 作る画面を開く | 入力欄が常に出る | 「新しい条件を作る」で `mode="create"`。`Drawer` の題を「新しい条件を作る」にし、`onBack` で一覧へ戻す |
| 直す画面を開く | `:516` 「編集」で下書きに読み込む | 行を押すと `mode="edit"`。題は「条件を直す」。下書きの読み込みは今と同じ |
| 保存できる条件 | `:478-480` と `:512` | 同じ規則（名前あり・単価/数量/並べる順番/状態/仕入元のどれか1つ・新規は6件未満）。加えて下限が上限より大きいと押せない（サーバーと同じ規則。`backend/app/schemas/inventory_settings.py` の範囲の検査） |
| 同じ名前 | サーバーが拒否 | 画面でも先に止め、案内を出す（前後の空白を除いて比べる。サーバーと同じ） |
| 保存のあと | 入力欄を空にする | 一覧へ戻り、下に「条件「◯◯」を保存しました（全員に反映）」 |
| 消す | `:517` すぐ保存 | ごみ箱で、今と同じくすぐ保存。下に「条件「◯◯」を消しました（全員に反映）」 |
| 失敗 | `common.saveError` | 同じ文を下の欄に出す。下書きは消さない |
| 並べる順番 | `SelectControl`、`buildSortOptions` の3つ | C の丸ボタン。「指定しない」＋`buildSortOptions` の3つ（`frontend/src/pages/inventory/InventoryToolbar.tsx:28-32` をそのまま使い、写さない） |
| 今の在庫に無い保存済みの仕入元 | 名前の代わりに番号 | 変えない（選択肢は今の在庫から作るため。recon §2）。札と一覧には `allOptions` から引ける名前を出し、引けなければ今と同じく値を出す |

中身の要約（一覧の行と作る画面の両方で同じ関数を使う。区切りは「 ／ 」）: 単価「単価 6,000円〜9,000円」（片方が空ならその側を空にする。例「単価 〜6,000円」）／数量「数量 1〜10個」（同じ）／状態「状態：A・B・C ほか2件」（4件以上は3件と「ほか◯件」）／仕入元（同じ形。名前は `allOptions` から引き、引けなければ値）／並べる順番「並び：価格が安い順」。何も無ければ一覧は「条件の指定なし」、作る画面は「まだ何もえらんでいません」。数は今の在庫表と同じく `toLocaleString()`（`frontend/src/pages/inventory/OwnInventoryPage.tsx:132`）。

案内文（下の欄）: 名前が空 → 「保存するには、1の名前を入れてください。」／条件0 → 「保存するには、2か3で1つ以上えらんでください。」／範囲が逆 → 「下限が上限より大きくなっています。」／同じ名前 → 「同じ名前の条件があります。」／保存できる → 「保存すると、会社の全員の「カスタム条件」に出ます。」

## 5. 足す翻訳キー（ja / en 同じキー）

`inventory.settings.*`: ~~`sharedWarning`~~（§11 で削除）、`columnsShown`（{{count}}/{{total}}）、`alwaysShown`、`columnOn`、`columnOff`、`autoSaved`
`inventory.customConditions.*`: `sectionTitle`、`sectionHelp`、`create`、`createTitle`、`editTitle`、`remaining`（{{max}}・{{left}}）、`stepName`、`required`、`nameHelp`、`namePlaceholder`、`stepFilter`、`stepFilterHint`、`stepSort`、`stepSortHint`、`multiHint`（複数選択可）、`priceUnit`、`qtyUnit`、`minNone`、`maxNone`、`summaryTitle`、`summaryEmpty`、`more`（ほか{{count}}件）、`cancel`、`saveButton`、`hintName`、`hintNeedOne`、`hintRange`、`hintDuplicate`、`hintReady`、`saved`（{{name}}）、`deleted`（{{name}}）、`deleteAria`（{{name}}）、`back`、`sortNone`
`inventory.picker.*`: `open`（選択）、`done`（決定）、`selected`（{{count}}件えらび中）、`searchPlaceholder`、`note`（{{total}}・{{shown}}）、`noMatch`、`removeChip`（{{name}}）

既存キーは消さない（`inventory.customConditions.name`・`add` などは在庫表の上の部品や試験が使う可能性があるため、実装時に `grep` で使い道0件を確かめてから消す）。

## 6. 成功条件（PO が画面で○×を付けられる形）

| ID | 基準 | 検証方法 |
|---|---|---|
| K1 | 設定パネルで、列は1行ずつスイッチになり、押すとその列が在庫表からすぐ出入りする | 本番の管理者画面で「発送」を切って戻す（POの目視）＋ frontend 試験 |
| K2 | 「新しい条件を作る」でパネルが切り替わり、左上の矢印で一覧へ戻る | 同上 |
| K3 | 仕入元の「選択」で検索欄つきの一覧が開き、選んだ物が上に来て、「決定」で閉じる。状態も同じ | 同上 |
| K4 | 仕入元を5件選ぶと、札が3件と「ほか2件」になる。札の×で外せる | 同上 |
| K5 | 名前が空・条件0・範囲が逆・同じ名前のどれかなら保存できず、下に理由が出る | frontend 試験（4通り） |
| K6 | 保存した条件が在庫表の上の「カスタム条件」に出て、選ぶと今と同じように効く | frontend 試験（既存の `frontend/src/pages/inventory/InventoryPage.settings.test.tsx:112-` を残して緑）＋ PO の目視 |
| K7 | 権限の無い人は今と同じく説明文だけで、スイッチもボタンも出ない | 既存試験 `frontend/src/pages/inventory/InventoryPage.settings.test.tsx:50-57` を緑のまま |
| K8 | 画面の文字の直書き0件・色や寸法の直書き0件・生の input/select/button 0件（金型の外） | CI の UI 規則の検査（`scripts/check-ui-governance.js`）と i18n の検査が緑 |
| K9 | 金型3つにそれぞれ Storybook の見本と試験がある | ファイルの有無＋ frontend 試験 |
| K10 | 保存先・API・DB は変わらない | PR の変更一覧に `backend/`・`migrations/` が0件 |

## 7. リスクと対処

| リスク | 対処 |
|---|---|
| `MultiSelect` を広げると今の使い道（在庫表の上・スマホのパネル・閲覧ページ）が壊れる | 新しい形は `layout="picker"` を渡したときだけ。既存の形の試験を全部緑のままにする |
| `ChoiceCardGroup` を広げると今の使い道が壊れる | 既定はカード形のまま。既存試験を緑のまま |
| 行を押すと直す・ごみ箱で消す、の押し間違い | ごみ箱は行の右端に分けて置き、押せる広さは金型の既定（44×44 相当）。消すのは今も確認なしで、見本も同じ。確認を足すかは PO の判断事項として残す（今回は足さない） |
| 選択肢が多いとき重い | 一覧は今の在庫の仕入元・状態だけ（recon §2）。件数の実数は未確認。検索は手元の絞り込みだけでサーバーに問い合わせない |

## 外部・過去事例の参照と我々への応用

外部の事例は使わない。理由: 新しい仕組みや部品の書き物を入れず、既存の金型の組み合わせと広げ方だけで作るため。見た目は PO が見本で決めた。

## 9. 戻し方

PR を1本で入れ、問題があれば合流の取り消し（revert）1回で前の画面に戻る。DB と API を変えないので、データの戻しは要らない。

## 10. 審査の記録（同じ AI による自己審査。独立した第三者の審査ではない）

- 判定: APPROVE（設計として実装可能）。PO 承認は 2026-12-23 に受けた。
- 根拠: 部品はすべて recon §3 の実物で確かめた。保存の規則はサーバー（`backend/app/schemas/inventory_settings.py:35-36`）と同じにした。並べる順番の選択肢は既存の関数を使い写さない。
- 未解決: 仕入元・状態の実数（設計の合否には効かない）。消す前の確認を足すか（今回は足さない）。

## 維持の仕組み

- 守り手: `scripts/check-ui-governance.js`（`.github/workflows/ui-governance-gate.yml`）、i18n の同じキーの検査、`frontend/src/pages/inventory/InventoryPage.settings.test.tsx`、`frontend/src/components/MultiSelect.test.tsx`、`frontend/src/components/RemovableChips.test.tsx`、`frontend/src/components/ChoiceCardGroup.test.tsx`。
- 対象: 金型外の直書き、翻訳の抜け、権限の無い人への編集部品の表示、既存の複数選択・カード選択の使い道の崩れ。

## 11. 追加の変更（便2）: 上の注意の帯を消す

- PO の決定（2026-12-24 チャット原文）: 「ここで変えると、会社の全員の在庫表が変わります→この表示は不要」
- 変更前: 設定パネルの一番上に黄色の注意の帯（`frontend/src/pages/inventory/InventorySettingsPanel.tsx:42` の `Callout variant="warning"`）。本番 2026-12-24 の画面で表示を確認済み。
- 変更後: 帯を出さない。使わなくなる `Callout` の読み込み（同ファイル `:7`）と翻訳キー `inventory.settings.sharedWarning`（`frontend/src/locales/ja.json:1668`・`frontend/src/locales/en.json:1668`）も消す。`sharedWarning` の使い道は origin/main で上記1か所だけ（`git grep sharedWarning` 実測）。
- 触らない: 権限の無い人向けの説明文 `inventory.settings.sharedDescription`、条件の画面の `Callout variant="info"`（`InventoryConditionForm.tsx:222`）、保存のあとの「全員に反映」の文、ほかの全部。
- GAS 在庫一覧との揃え: GAS 側にこの設定画面は無いため対象外。
- 実装カード: [card-bin2.md](./card-bin2.md)

| 基準 | 検証方法 |
|---|---|
| B1 設定パネルに「ここで変えると、会社の全員の在庫表が変わります」が出ない | 本番で設定を開いた写真（Opus が Chrome で確認） |
| B2 `sharedWarning` が frontend に0件、ja/en のキー数が同じ | `git grep -c sharedWarning frontend/` が0件・CI の i18n 検査が緑 |
| B3 ほかの見た目・動きは変わらない | 変更ファイルが上記3つだけ・既存 frontend 試験が緑 |

## 12. 追加の変更（便3）: 在庫表の上の「カスタム条件」をコンディション・提供者と同じ形にする

- PO の依頼（2026-12-25 チャット原文）: 「カスタム条件のプルダウンが他と形が違うので揃えてくれ」
- PO の選択（同日）: 「1」＝コンディション・提供者と同じ形にする（押すと小さな一覧が開き、選ぶとすぐ効く）。並び替えは今の丸い選択欄のまま。
- PO の選択（同日）: 「1」＝「1つだけ選ぶ」部品を新しく部品集に足す（ADR-144 §4「金型がない場合の手順」の PO 許可）。

### 12-1. 現在地（origin/main・2026-12-25 の実物）

- カスタム条件は生の選択欄の金型 `SelectControl`（`frontend/src/pages/inventory/InventoryToolbar.tsx:170-181`、`data-testid="inventory-custom-condition"`、`value=""` 固定で、選ぶたびに `onCustomConditionChange(id)` を呼ぶ）。
- コンディション・提供者は `MultiSelect`（同 `:287`・`:297`、layout 既定 "popover"）。開くボタンは `Button variant="secondary" size="sm"`（`frontend/src/components/MultiSelect.tsx:285`）、一覧は `Popover`（同 `:284`）。
- 本番 2026-12-24 の画面の拡大写真で、並び替えとカスタム条件は角の丸い欄・濃い字・矢印つき、コンディション・提供者は角の立った枠・薄い小さな字・矢印なし、と形が違うことを確かめた。
- 「1つだけ選ぶ・押すと浮かぶ一覧」の金型は無い（`frontend/src/components/` の Select・MultiSelect・Popover・ContextMenu・NavDropdown・SubMenu・ColorSwatchPicker・CompanyContactSelector を読んで確認。MultiSelect は複数選択専用でチェックと「選択をクリア」の行を持つ。ContextMenu は押した座標に出す長押し用）。
- 選んだあとの効かせ方は `frontend/src/pages/inventory/InventoryPage.tsx:476-` の `applyCustomCondition`。ここは変えない。
- スマホの在庫表の上の部品にはカスタム条件が無い（同ファイルのスマホ用の変数に `customConditions` が無い）。スマホは今回の対象外。
- 使っている試験: `frontend/src/pages/inventory/InventoryPage.settings.test.tsx:199`（`fireEvent.change` で選ぶ）、`frontend/src/pages/inventory/InventoryPage.toolbar.test.tsx:90`（並び順の確認）、`frontend/tests-e2e/visual-language/inventory-toolbar-mercari.spec.ts:49`（説明文）・`:234`（GitHub の画面の自動点検の並び順の確認）。
- 既存 ADR: `docs/adr/FEATURE-INDEX.md` と `docs/adr/` を single select／単一選択／dropdown／popover で検索し、該当0件。守る ADR は ADR-027（翻訳）・ADR-067（見た目の値は変数だけ）・ADR-144（金型）。

### 12-2. 作るもの: 金型 `SingleSelectMenu`（新設）

- 置き場所: `frontend/src/components/SingleSelectMenu.tsx`・`frontend/src/components/SingleSelectMenu.css`・`frontend/src/components/SingleSelectMenu.stories.tsx`・`frontend/src/components/SingleSelectMenu.test.tsx`。`docs/CC_UI_GOVERNANCE.md` の金型の目録に1行足す。
- 形: 開くボタンは `MultiSelect` と同じ `Button variant="secondary" size="sm"`（同じ部品なので形が必ず同じになる）。一覧は `Popover`。
- 受け取る値: `label`（ボタンの文字）、`options: {value,label}[]`、`onSelect(value)`、`emptyLabel`（一覧が空のときの文字）、`testId`。文字はすべて呼び出し側が `t()` で渡す。
- 動き: ボタンを押すと一覧が開く。1件押すと `onSelect(value)` を呼び、一覧を閉じる。ボタンの文字は変えない（今の欄も選んだあと「カスタム条件」に戻る）。外側を押すと閉じる（Popover の既定）。
- 読み上げ: ボタンに `aria-haspopup="menu"`・`aria-expanded`。一覧に `role="menu"`、各行に `role="menuitem"`。
- testid: ボタン `${testId}-button`、行 `${testId}-option-${value}`、空のとき `${testId}-empty`。
- 見た目の値: 一覧の幅 `--dropdown-min-width`（`frontend/src/tokens.css:501`）を `MultiSelect.css:24` と同じ `min()` で包む、高さ上限 `--dropdown-max-h`（`frontend/src/tokens.css:386`）、行は `MultiSelect.css:43-59` の `comp-multiselect__option` と同じ変数（`--space-1`・`--space-2`・`--font-sm`・`--text-primary`・ホバーは `@media (hover: hover)` の中だけ `--bg-hover`）。色や寸法の直書きは0件。

### 12-3. 在庫表の変更

- `frontend/src/pages/inventory/InventoryToolbar.tsx:170-181` の `SelectControl` を `SingleSelectMenu` に置き換える。`testId="inventory-custom-condition"`、`label={t("inventory.customConditions.select")}`、`emptyLabel={t("inventory.customConditions.empty")}`、`onSelect={(id) => p.onCustomConditionChange?.(id)}`。
- 翻訳キーを1つ足す: `inventory.customConditions.empty` ＝ ja「保存した条件はありません」／en「No saved conditions」。
- 試験3つの書き方を新しい部品に合わせる（ボタンを押してから行を押す。並び順の確認はボタンの testid `inventory-custom-condition-button` で）。

### 12-4. 対象外

並び替えの欄、スマホ、`MultiSelect`・`Popover`・`SelectControl` 本体、`applyCustomCondition`、設定パネル、backend、migrations。GAS 在庫一覧にはカスタム条件が無いため揃える対象が無い。

### 12-5. 選ばなかった案

- `MultiSelect` に「1つだけ」の切り替えを足す: PO が選ばなかった（1つの部品の中で動きが2通りになる）。
- `SelectControl` に CSS を当てて見た目だけ寄せる: 部品が違うままなので、片方を直すとまたずれる。
- `ContextMenu` を使う: 押した座標に出す長押し用で、ボタンの下に出す作りではない。

### 12-6. 成功条件

| 基準 | 検証方法 |
|---|---|
| C1 在庫表の上の「カスタム条件」が、コンディション・提供者と同じ枠・同じ字の大きさ・同じ色になる | 本番の画面の拡大写真で3つを並べて比べる（Opus が Chrome で確認）＋ PO の目視 |
| C2 押すと保存した条件の名前が一覧で開き、1つ押すとその条件が効いて一覧が閉じる | frontend 試験（`frontend/src/pages/inventory/InventoryPage.settings.test.tsx` の条件の試験が緑）＋本番で1回押して確認 |
| C3 条件が0件なら一覧に「保存した条件はありません」と出る | `frontend/src/components/SingleSelectMenu.test.tsx` |
| C4 並び順は 並び替え→コンディション→提供者→カスタム条件 のまま | `frontend/src/pages/inventory/InventoryPage.toolbar.test.tsx` の K2 が緑 |
| C5 文字・色・寸法の直書き0件、ja/en のキー数が同じ | CI の UI 規則の検査と i18n の検査が緑 |
| C6 金型に Storybook の見本と試験があり、目録に載っている | ファイルの有無と `docs/CC_UI_GOVERNANCE.md` の行 |
| C7 backend・migrations の変更0件 | PR の変更一覧 |

### 12-7. リスクと戻し方

- 一覧が画面の端で切れる: Popover が画面内に収める作り（`frontend/src/components/Popover.tsx` の calcPosition）をそのまま使う。
- 条件が多いとき: 高さ上限で中だけ動かせる。
- 戻し方: PR 1本を取り消し（revert）1回。DB・API は変えない。

### 12-8. 審査の記録（同じ AI による自己審査。独立した第三者の審査ではない）

- 判定: APPROVE。
- 根拠: 形は既存の `Button`・`Popover` をそのまま使うので、コンディションと同じになる。使う見た目の変数3つは定義の場所を確かめた。効かせ方の関数は触らない。試験の書き換え先は3ファイル4か所だけ（`git grep inventory-custom-condition` 実測。docs を除く）。
- 未解決: なし。

- 実装カード: [card-bin3.md](./card-bin3.md)

## 13. 追加の変更（便4）: 「カスタム条件」を並び替えの右へ・並び替えと同じ選ぶ欄に・ほかの欄と独立させる

- PO 依頼（2026-12-26 チャット原文）: 「カスタム条件を並び替えの右側に移動させて並び替えと同じプルダウンの形に変更したい」→ 選んだあとの表示は「3」（名前を出したまま）→「それぞれが独立した絞り込み・並び替え機能のため、他の条件を変えたとしても変更されない仕組みにしたい」「カスタム条件を選択したときは例外で他の条件を全てリセットする、カスタム条件を選択した後に個別に設定をした場合はカスタム条件＋他の条件に一致するものを採用する」。

### 13-1. 現在地（origin/main 8ef656221・2026-12-26 の実物）

- 並び: `frontend/src/pages/inventory/InventoryToolbar.tsx:282-306` の bottomLeft は 並び替え(`sortMenu` `SelectControl` :159-170) → コンディション(MultiSelect) → 提供者(MultiSelect) → カスタム条件(`SingleSelectMenu` :171-179)。
- 選んだときの動き: `frontend/src/pages/inventory/InventoryPage.tsx:476-490` `applyCustomCondition` は保存された条件の中身をほかの欄（提供者・コンディション・単価・数量・並び替え）へ**写す**。どの条件を選んだかは覚えていない（状態なし）。
- 取得: `InventoryPage.tsx:203-255` `load()` が各欄の値を1つずつ `/inventory?` の `supplier_ids`・`condition_in`・`price_min/max`・`qty_min/max`・`sort/order` へ載せる。絞り込みはサーバー側。
- リセット: `InventoryPage.tsx:293-300` `resetAll` は検索語・カテゴリー・並び替えだけを戻す（提供者・コンディション・単価・数量は戻さない）。
- 条件の型: `frontend/src/pages/inventory/InventoryConditionForm.tsx:18-29`（price_min/max・qty_min/max・sort_field/dir・conditions・supplier_ids）。保存先は `/inventory/shared-settings` の `custom_conditions`（会社で1つ）。
- スマホ（`InventoryToolbar.tsx:251-260`）にカスタム条件は無い。
- `SingleSelectMenu` を使うのは `InventoryToolbar.tsx` だけ（`git grep SingleSelectMenu frontend/src` 実測）。
- 設定画面の並び順の説明 `inventory.customConditions.stepSortHint` は「指定しないときは、並び順を変えません。」（ja.json:1766 / en.json:1766）。

### 13-2. 変更後の決まり（PO の言葉をそのまま仕組みにする）

1. 並びは 並び替え → **カスタム条件** → コンディション → 提供者。
2. カスタム条件の欄は並び替えと同じ `SelectControl`（size="sm"・className="field-h-md"）。先頭は「カスタム条件」（選んでいない状態）。0件なら押せない1行「保存した条件はありません」。
3. 条件を選ぶと、欄にその名前が出たままになる（覚える状態は `activeConditionId` の1つだけ。中身は毎回 `sharedSettings.custom_conditions` から id で引く＝写しを持たない。条件が直されれば即反映、消されれば「選んでいない」に戻る）。
4. **条件を選んだ瞬間だけ例外**として、ほかの欄（提供者・コンディション・単価の下限上限・数量の下限上限・並び替え）を空に戻す。並び替えは条件に並び替えがあればそれ、無ければ既定（発売日が新しい順）。検索語・種別タブ・「新しい投稿だけを出すボタン（inventory-fresh-toggle）」は条件に含まれないので触らない（PO が挙げた欄は 並び替え・価格・コンディション・提供者・カスタム条件。数量は条件に含まれる絞り込みなので同じ扱い）。
5. 選んだあとに各欄を変えても、カスタム条件の名前は消えない。表には **カスタム条件とほかの欄の両方に合う品** だけを出す:
   - 提供者・コンディション: 両方に指定があれば重なり（共通部分）。重なりが空なら 0 件（サーバーへは問い合わせず、表を空にする）。片方だけならその値。
   - 単価・数量: 下限は大きい方、上限は小さい方。
   - 並び替え: 同時に1つしか効かないので、最後に選んだもの（条件を選んだ時点で条件の並び替え、そのあと並び替えの欄や列の見出しを押せばそれ）。
6. 先頭の「カスタム条件」を選ぶと条件を外す（ほかの欄はそのまま）。
7. 「リセット」はこれまでの動き（検索語・カテゴリー・並び替え）に加えて、カスタム条件も外す。
8. 設定画面の並び順の説明を、4 の決まりに合わせて「指定しないときは、並び替えが最初の状態（発売日が新しい順）に戻ります。」/「If none, the sort order goes back to the default (newest release date).」に直す。
9. 使わなくなる `SingleSelectMenu`（部品・CSS・見本・試験の4ファイルと目録の1行）は片付ける。

### 13-3. 選ばなかった案

- 中身をほかの欄へ写す今のやり方を残す: 欄を変えると名前と中身がずれる。PO の「独立」に合わない。
- 重なりをサーバー側で計算: backend の変更が要る。画面で計算でき、データの置き場所も増えないので不要。
- `SingleSelectMenu` を残す: 使う場所が0になる。金型の目録に使われない部品を残さない。

### 13-4. 対象外

backend・migrations・保存の形（`custom_conditions`）・設定画面の作り・スマホの画面・検索語・種別タブ・新しい投稿だけを出すボタン（inventory-fresh-toggle）・ほかの金型の本体。

### 13-5. 成功条件

| 基準 | 検証方法 |
|---|---|
| D1 並びが 並び替え→カスタム条件→コンディション→提供者 | `InventoryPage.toolbar.test.tsx` K2 と e2e `inventory-toolbar-mercari.spec.ts` の並び |
| D2 カスタム条件が並び替えと同じ形（同じ部品・同じ大きさ） | 本番の拡大写真で2つを並べる（Opus が Chrome）＋ testid の要素が `select` |
| D3 条件を選ぶと、ほかの欄が空に戻り、条件の中身で問い合わせる | `InventoryPage.settings.test.tsx`（price_min=99 が消え condition_in=New が付く） |
| D4 選んだあとに単価を入れると、条件と単価の両方で問い合わせ、名前は出たまま | 同上（condition_in=New と price_min=99 が両方・select の値が条件の id） |
| D5 提供者・コンディションの重なり・空のとき0件・下限上限の取り方 | 新しい計算の関数の単体試験 |
| D6 先頭を選ぶ／リセットで条件が外れる | `InventoryPage.settings.test.tsx` |
| D7 文字・色・寸法の直書き0件、ja/en キー数同じ | CI の UI 規則・i18n の検査 |
| D8 backend・migrations の変更0件 | PR の変更一覧 |

### 13-6. リスクと戻し方

- 重なりが空のときに問い合わせを飛ばすので、提供者の一覧（facet）が前の値のまま残る → 表示は0件で正しく、次に欄を変えれば戻る。許容。
- 戻し方: この便の PR を revert（画面だけ。データは変わらない）。

### 13-7. 審査の記録（同じ AI による自己審査。独立した第三者の審査ではない）

- 判定: APPROVE。
- 根拠: 状態は id 1つだけ足し、中身は保存先から毎回引く（写しを持たない）。重なりの計算は画面の中で閉じ、問い合わせの形（`/inventory?` の引数）は変えない。部品は既存の `SelectControl` をそのまま使い、新しい見た目の値は無い。外す部品は他で使っていない（実測）。
- 未解決: なし。

- 実装カード: [card-bin4.md](./card-bin4.md)
