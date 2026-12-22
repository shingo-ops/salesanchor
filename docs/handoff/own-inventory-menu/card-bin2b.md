# カード 便2b — 画面の審査で出た4点の直し

- 枝: `release/own-inventory-screen`（便2と同じ枝に commit を足す）
- 根拠: 便2の事前審査（HEAD 0211856a7、APPROVE）の止めない指摘 1・2・3・4・6
- 目的: 見えている名前と違う商品が登録される道と、保存前の編集が黙って消える道をふさぐ

## 1. 直してよいファイル（これ以外は触らない）

1. `frontend/src/components/AsyncCombobox.tsx`
2. `frontend/src/components/AsyncCombobox.test.tsx`
3. `frontend/src/pages/inventory/OwnInventoryPage.tsx`
4. `frontend/src/pages/inventory/OwnInventoryPage.test.tsx`
5. `frontend/src/locales/ja.json`
6. `frontend/src/locales/en.json`

## 2. 変更

### 2-1. 商品を打ち直したら、前に選んだ商品を外す

今: 商品Aを選んだあと別の名前を打ち、候補を選ばずに Enter か「登録」を押すと、Aのまま登録される。

- `AsyncCombobox` に任意の prop `onQueryChange?: (query: string) => void` を足す（説明の一文も書く）。入力欄の `onChange` の中で、`setQuery(event.target.value)` のあとに `onQueryChange?.(event.target.value)` を呼ぶ。focus・blur・Escape・候補の選択では呼ばない。ほかの動きは変えない。
- `OwnInventoryPage` の商品欄に `onQueryChange={(text) => { if (text.trim() !== "") setProduct(null); }}` を渡す。
- 既存の3つの利用箇所（ReviewProductFixForm・ReviewRegisterProductForm・LineItemsTable）は触らない。

### 2-2. 保存していない編集があるとき、引当・解除・発送を押せなくする

今: 3つの操作が成功すると引き出しが閉じ、保存前の編集が黙って消える。

- `OwnInventoryPage` で `editForm` と `baseForm` の項目を1つずつ比べ、1つでも違えば `hasUnsavedEdit = true` とする。
- 3つのボタンに `disabled={hasUnsavedEdit}` を付ける。
- `canUpdate && hasUnsavedEdit` のとき、3つのボタンの並びのすぐ上に `<p className="comp-field__hint">{t("ownInventory.saveBeforeAction")}</p>` を出す。
- 削除のボタンは変えない。

### 2-3. 言葉

| キー | ja | en |
|---|---|---|
| `ownInventory.saveBeforeAction`（新規） | 変更した内容を先に保存すると、引当・引当解除・発送確定を行えます。 | Save your changes first to reserve, release, or ship. |
| `ownInventory.subtitle`（変更） | 自社在庫の数・単価・状態と、引当・発送を管理します。 | Manage quantities, prices, and conditions of your own stock, plus reservations and shipments. |

ja の3つの操作の名前は、`ownInventory.reserve`・`release`・`ship` の実際の ja の値に合わせる。違えば文の方を直す。

## 3. 試験（足すもの。今ある試験は消さない・弱めない）

`AsyncCombobox.test.tsx`
- (a) 文字を打つと `onQueryChange` がその文字で呼ばれる。候補を選んだときと Escape では追加で呼ばれない。

`OwnInventoryPage.test.tsx`
- (b) 候補を選んだあと別の文字を打ち、「Register」を押すと、`api.post` が0回で「Select a product」が出る。
- (c) 今ある登録・編集・削除・3操作の試験に、成功後に `/own-inventory?` で始まる GET の回数が、操作の前より増えることの確認を足す。
- (d) 在庫数と売り状態を変えて「Update」を押すと、PATCH の中身がその2項目だけになる（在庫数は数値）。
- (e) 単価を変えると Reserve・Release・Ship が押せなくなり、案内の文が出る。元の値に戻すと押せる。

直す前のコードで (b)(e) が落ち、直した後に通ることを、両方実行して記録する。

## 4. 確かめること（frontend で）

- `npx vitest run src/components/AsyncCombobox.test.tsx src/pages/inventory/OwnInventoryPage.test.tsx src/pages/inventory/OwnInventoryImportPage.test.tsx`
- `npx tsc --noEmit`（package.json に型検査の命令があればそちら）と `npm run lint`
- ja.json と en.json のキーの差が0件
- 全体の `npx vitest run`

## 5. 迷ったら

このカードに無い変更が要ると分かったら、直さずに `NEEDS_DECISION:` で止まる。
