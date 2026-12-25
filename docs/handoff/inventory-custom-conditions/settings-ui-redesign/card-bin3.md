# 実装カード 便3: 在庫表の上の「カスタム条件」をコンディション・提供者と同じ形にする

- 設計: [design.md §12](./design.md)
- PO 承認: 2026-12-25 チャット「カスタム条件のプルダウンが他と形が違うので揃えてくれ」→ 形は「1」（コンディション・提供者と同じ）→ 部品は「1」（「1つだけ選ぶ」金型を新設）
- ブランチ: `release/single-select-menu`

## やること（この9ファイルだけ）

1. 新規 `frontend/src/components/SingleSelectMenu.tsx`
   - 冒頭に金型の説明コメント（MultiSelect.tsx:1-25 の書き方に倣う。用途・testid・文言は呼び出し側が t() で渡すこと）。
   - export `SingleSelectMenuOption {value: string; label: string}` と `SingleSelectMenuProps {label: string; options: SingleSelectMenuOption[]; onSelect: (value: string) => void; emptyLabel: string; testId?: string}`。
   - `const [open, setOpen] = useState(false)`。
   - 返す形: `<Popover content={menu} open={open} onOpenChange={setOpen}><Button variant="secondary" size="sm" type="button" aria-haspopup="menu" aria-expanded={open} data-testid={tid("button")}>{label}</Button></Popover>`（MultiSelect.tsx:283-289 と同じ並び。`tid` も同じ作り）。
   - menu: `<div className="comp-singleselect__menu" role="menu">`。options が0件なら `<div className="comp-singleselect__empty" data-testid={tid("empty")}>{emptyLabel}</div>`。1件以上なら各行 `<button type="button" role="menuitem" className="comp-singleselect__option" data-testid={tid(`option-${o.value}`)} onClick={() => { onSelect(o.value); setOpen(false); }}>{o.label}</button>`。
2. 新規 `frontend/src/components/SingleSelectMenu.css`
   - 冒頭コメント「ADR-067: 全値は CSS 変数参照のみ（直値禁止）」。
   - `.comp-singleselect__menu`: `display:flex; flex-direction:column; min-width: min(var(--dropdown-min-width), calc(100vw - var(--space-6))); max-height: var(--dropdown-max-h); overflow:auto;`
   - `.comp-singleselect__option`: `display:block; width:100%; padding: var(--space-1) var(--space-2); border:0; background:transparent; text-align:start; font: inherit; font-size: var(--font-sm); color: var(--text-primary); cursor:pointer;`
   - `@media (hover: hover) { .comp-singleselect__option:hover { background: var(--bg-hover); } }`
   - `.comp-singleselect__option:focus-visible`: 既存の他の金型 CSS（`frontend/src/components/` を `focus-visible` で grep）と同じ変数を使う。見つからなければ書かない。
   - `.comp-singleselect__empty`: `padding: var(--space-1) var(--space-2); font-size: var(--font-sm); color: var(--text-secondary);`（`--text-secondary` が tokens.css/index.css に無ければ止めて BLOCKED:）。
   - 数値・色の直書きは 0 件（0 と 100% と 100vw を除く）。
3. 新規 `frontend/src/components/SingleSelectMenu.stories.tsx`: `title: "Components/SingleSelectMenu"`、`tags:["autodocs"]`、ストーリー2つ（3件ある `WithOptions`・0件の `Empty`）。MultiSelect.stories.tsx の書き方に倣う。
4. 新規 `frontend/src/components/SingleSelectMenu.test.tsx`（vitest・testing-library）。最低4件: ①押す前は一覧が無い ②ボタンを押すと3行出る ③行を押すと onSelect がその value で1回呼ばれ一覧が閉じる ④0件なら `-empty` に emptyLabel が出る。
5. `frontend/src/pages/inventory/InventoryToolbar.tsx`
   - `:170-181` の `const customConditions = ( <SelectControl … /> );` を次に置き換える:
     ```tsx
     const customConditions = (
       <SingleSelectMenu
         testId="inventory-custom-condition"
         label={t("inventory.customConditions.select")}
         emptyLabel={t("inventory.customConditions.empty")}
         options={(p.customConditions ?? []).map((condition) => ({ value: condition.id, label: condition.name }))}
         onSelect={(id) => p.onCustomConditionChange?.(id)}
       />
     );
     ```
   - import を足す: `import { SingleSelectMenu } from "../../components/SingleSelectMenu";`。`SelectControl` の import は並び替え（`:159`）が使うので残す。
6. `frontend/src/locales/ja.json` の `inventory.customConditions` の `"sortNone": "指定しない"`（`:1726`）の後に `"empty": "保存した条件はありません"` を足す（前の行に `,`）。
7. `frontend/src/locales/en.json` の同じ場所（`:1726`）に `"empty": "No saved conditions"`。
8. 試験の書き換え
   - `frontend/src/pages/inventory/InventoryPage.settings.test.tsx:199`: `fireEvent.change(...)` を、`fireEvent.click(screen.getByTestId('inventory-custom-condition-button'));` と `fireEvent.click(await screen.findByTestId('inventory-custom-condition-option-new-only'));` の2行にする。
   - `frontend/src/pages/inventory/InventoryPage.toolbar.test.tsx:90`: `'inventory-custom-condition'` → `'inventory-custom-condition-button'`。
   - `frontend/tests-e2e/visual-language/inventory-toolbar-mercari.spec.ts:234`: `"inventory-custom-condition",` → `"inventory-custom-condition-button",`。`:49` の説明文の `inventory-custom-condition` も `inventory-custom-condition-button` にする。
9. `docs/CC_UI_GOVERNANCE.md` の「金型の目録（在庫表の設定画面の作り直しで足したもの…）」の表の最後の行（`ChoiceCardGroup（appearance="pill"）`）の後に1行:
   `| \`SingleSelectMenu\` | 押すと下に小さな一覧が開き、1つ押すとすぐ決まる（ボタンの形は MultiSelect と同じ） | \`frontend/src/components/SingleSelectMenu.tsx\` |`

## 触らない

並び替えの欄、スマホの部品、`MultiSelect`・`Popover`・`Select`・`Button` 本体、`InventoryPage.tsx`、設定パネル、backend、migrations、ほか全部。

## 実物点検と想定分岐

- 行番号がずれていたら文字列で探す。見つからない・2か所以上ある → 止めて BLOCKED:。
- `Button` が `aria-haspopup` を通さない（型エラー）→ 止めて BLOCKED:（Button 本体は触らない）。
- 変更後 `git grep -n "inventory-custom-condition\"" frontend/` と `git grep -n "inventory-custom-condition'" frontend/` が `InventoryToolbar.tsx` の testId の1件だけであること。
- ja.json / en.json が JSON として読め、キーの総数が同じ。
- `cd frontend && npm run generate:api-types && npx tsc --noEmit -p . && npx vitest run src/components/SingleSelectMenu.test.tsx src/pages/inventory && node ../scripts/check-ui-governance.js`（最後のスクリプトの場所が違えば `git ls-files | grep check-ui-governance` で探す）がすべて緑。赤なら1回だけ直す。直らなければ止めて生の出力を返す。
