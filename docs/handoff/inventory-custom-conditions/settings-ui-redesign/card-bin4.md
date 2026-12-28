# 実装カード 便4: 「カスタム条件」を並び替えの右へ・並び替えと同じ選ぶ欄に・ほかの欄と独立させる

- 設計: [design.md §13](./design.md)
- PO 承認: 2026-12-26 チャット（design.md §13 冒頭に原文）
- ブランチ: `release/custom-condition-independent`

## やること（このファイルだけ）

1. 新規 `frontend/src/pages/inventory/inventoryEffectiveFilters.ts`（画面の中だけの計算。保存はしない）
   ```ts
   import type { InventoryCustomCondition } from "./InventoryConditionForm";

   /** 各欄の値（design.md §13-2 の 5）。数値は toNonNegInt 済み */
   export interface IndividualFilters {
     supplierIds: string[];
     conditions: string[];
     priceMin: number | null;
     priceMax: number | null;
     qtyMin: number | null;
     qtyMax: number | null;
   }
   export interface EffectiveFilters extends IndividualFilters {
     /** 提供者かコンディションの重なりが空＝0件 */
     noMatch: boolean;
   }

   function mergeList(own: string[], saved: string[]): { list: string[]; empty: boolean } {
     if (own.length === 0) return { list: saved, empty: false };
     if (saved.length === 0) return { list: own, empty: false };
     const savedSet = new Set(saved);
     const list = own.filter((v) => savedSet.has(v));
     return { list, empty: list.length === 0 };
   }
   function lower(a: number | null, b: number | null): number | null {
     if (a === null) return b;
     if (b === null) return a;
     return Math.max(a, b);
   }
   function upper(a: number | null, b: number | null): number | null {
     if (a === null) return b;
     if (b === null) return a;
     return Math.min(a, b);
   }

   /** カスタム条件と各欄の両方に合う絞り込みを作る（design.md §13-2 の 5） */
   export function buildEffectiveFilters(own: IndividualFilters, saved: InventoryCustomCondition | null): EffectiveFilters {
     if (!saved) return { ...own, noMatch: false };
     const suppliers = mergeList(own.supplierIds, saved.supplier_ids.map(String));
     const conditions = mergeList(own.conditions, saved.conditions);
     return {
       supplierIds: suppliers.list,
       conditions: conditions.list,
       priceMin: lower(own.priceMin, saved.price_min),
       priceMax: upper(own.priceMax, saved.price_max),
       qtyMin: lower(own.qtyMin, saved.qty_min),
       qtyMax: upper(own.qtyMax, saved.qty_max),
       noMatch: suppliers.empty || conditions.empty,
     };
   }
   ```
2. 新規 `frontend/src/pages/inventory/inventoryEffectiveFilters.test.ts`（vitest）。最低6件: ①saved=null なら own のまま・noMatch=false ②own が空なら saved の提供者（数値→文字）③両方あれば重なり（own ['1','2'] saved [2,3] → ['2']）④重なりが空なら noMatch=true（コンディションでも1件）⑤下限は大きい方・上限は小さい方（own price 100..900、saved 300..500 → 300..500。own null → saved の値）⑥数量も同じ。
3. `frontend/src/pages/inventory/InventoryPage.tsx`
   - import: `import { buildEffectiveFilters } from "./inventoryEffectiveFilters";`
   - `:143` の `sharedSettings` の useState の次の行に:
     ```ts
     // 選んでいるカスタム条件（id だけ持つ。中身は毎回 sharedSettings から引く＝写しを持たない。design.md §13-2 の 3）
     const [activeConditionId, setActiveConditionId] = useState("");
     const activeCondition = useMemo(
       () => sharedSettings.custom_conditions.find((c) => c.id === activeConditionId) ?? null,
       [sharedSettings.custom_conditions, activeConditionId],
     );
     ```
     （`useMemo` が import に無ければ react の import に足す）
   - `load()`（`:203-255`）: `const params = new URLSearchParams();` の直前に
     ```ts
     const eff = buildEffectiveFilters(
       {
         supplierIds: selectedSupplierIds,
         conditions: Array.from(showConditions),
         priceMin: toNonNegInt(priceMin),
         priceMax: toNonNegInt(priceMax),
         qtyMin: toNonNegInt(qtyMin),
         qtyMax: toNonNegInt(qtyMax),
       },
       activeCondition,
     );
     // 重なりが空＝0件。問い合わせずに表を空にする（design.md §13-2 の 5）
     if (eff.noMatch) {
       setItems([]);
       setTotal(0);
       return;
     }
     ```
     そのあと、`selectedSupplierIds`→`eff.supplierIds`、`showConditions`（size と Array.from）→`eff.conditions`（`length`）に置き換え、`const qmin = toNonNegInt(qtyMin);` ～ `const pmax = toNonNegInt(priceMax);` の4行を `const qmin = eff.qtyMin; const qmax = eff.qtyMax; const pmin = eff.priceMin; const pmax = eff.priceMax;` にする（4行のまま）。依存配列の末尾 `t]` の前に `activeCondition, ` を足す。
   - `resetAll`（`:293`）の `setPage(1);` の前に `setActiveConditionId("");`。
   - `applyCustomCondition`（`:476-490`）を丸ごと次にする:
     ```ts
     // カスタム条件を選ぶ（design.md §13-2 の 4・6）。選んだ瞬間だけ、条件に含まれる欄を空に戻す。
     const applyCustomCondition = (id: string) => {
       if (!id) {
         setActiveConditionId("");
         setPage(1);
         return;
       }
       const condition = sharedSettings.custom_conditions.find((value) => value.id === id);
       if (!condition) return;
       setActiveConditionId(id);
       setSelectedSupplierIds([]);
       setShowConditions(new Set());
       setPriceMin("");
       setPriceMax("");
       setQtyMin("");
       setQtyMax("");
       if (condition.sort_field && condition.sort_dir) {
         setSortField(condition.sort_field);
         setSortDir(condition.sort_dir);
       } else {
         setSortField("release_date");
         setSortDir("desc");
       }
       setPage(1);
     };
     ```
   - `<InventoryToolbar` の `onCustomConditionChange={applyCustomCondition}` の次に `activeCustomConditionId={activeCondition?.id ?? ""}` を足す。
4. `frontend/src/pages/inventory/InventoryToolbar.tsx`
   - props の `customConditions?: …`（`:106` 付近）の次に `activeCustomConditionId?: string;`。
   - `import { SingleSelectMenu } …` の行を消す。
   - `const customConditions = ( <SingleSelectMenu … /> );` を次にする:
     ```tsx
     const customConditionOptions = (p.customConditions ?? []).map((condition) => ({ value: condition.id, label: condition.name }));
     const customConditions = (
       <SelectControl
         size="sm"
         className="field-h-md"
         data-testid="inventory-custom-condition"
         aria-label={t("inventory.customConditions.select")}
         placeholder={t("inventory.customConditions.select")}
         value={p.activeCustomConditionId ?? ""}
         onChange={(e) => p.onCustomConditionChange?.(e.target.value)}
         options={
           customConditionOptions.length > 0
             ? customConditionOptions
             : [{ value: "__none", label: t("inventory.customConditions.empty"), disabled: true }]
         }
       />
     );
     ```
   - bottomLeft の並びを `{sortMenu}` → `{customConditions}` → コンディションの MultiSelect → 提供者の MultiSelect にする（`{customConditions}` を `{sortMenu}` の直後へ移し、末尾の `{customConditions}` を消す）。
5. 消す: `frontend/src/components/SingleSelectMenu.tsx`・`SingleSelectMenu.css`・`SingleSelectMenu.stories.tsx`・`SingleSelectMenu.test.tsx`（`git rm`）。`docs/CC_UI_GOVERNANCE.md` の `| \`SingleSelectMenu\` |` で始まる1行を消す。
6. `frontend/src/locales/ja.json:1766` `stepSortHint` の値を `"指定しないときは、並び替えが最初の状態（発売日が新しい順）に戻ります。"`、`en.json:1766` を `"If none, the sort order goes back to the default (newest release date)."` にする。`empty` キーは残す（使う）。
7. 試験
   - `frontend/src/pages/inventory/InventoryPage.toolbar.test.tsx` K2（`:83-99`）: 題名を `'K2: row 2 is sort -> custom conditions -> condition -> supplier, right side fresh -> reset'`、`custom` は `getByTestId('inventory-custom-condition')`、順の確かめを `before(sort, custom)`・`before(custom, cond)`・`before(cond, sup)`・`before(sup, fresh)`・`before(fresh, reset)` にする。`expect(custom.tagName).toBe('SELECT')` を1行足す。
   - `frontend/src/pages/inventory/InventoryPage.settings.test.tsx` の `'custom condition overlays only its saved fields'`（`:186-201`）を次の4件に置き換える（同じモックを使う。条件の選び方は `fireEvent.change(screen.getByTestId('inventory-custom-condition'), { target: { value: 'new-only' } })`）:
     a. `'selecting a custom condition clears the other fields and queries by the condition'`: 先に price_min に 99 → 条件を選ぶ → price-min の入力値が '' になり、最後の `/inventory?` が `condition_in=New` を含み `price_min` を含まない。
     b. `'fields set after selecting a custom condition combine with it'`: 条件を選ぶ → price_min に 99 → `condition_in=New` と `price_min=99` の両方を含む問い合わせがある。select の value が 'new-only' のまま。
     c. `'choosing the placeholder removes the custom condition'`: 条件を選ぶ → value '' に change → 最後の `/inventory?` が `condition_in` を含まない。
     d. `'reset removes the custom condition'`: 条件を選ぶ → `inventory-reset-sort` を押す → select の value が '' で、最後の `/inventory?` が `condition_in` を含まない。
   - `frontend/tests-e2e/visual-language/inventory-toolbar-mercari.spec.ts`: `:49` の説明を「並びは独自条件（`inventory-custom-condition`）が並び替えの後に来ることまで見る」に、`:228-237` の ids を `"inventory-sort-menu", "inventory-custom-condition", "inventory-condition-filter-button", "inventory-supplier-filter-button",` の順にする。

## 触らない

backend、migrations、`SelectControl`・`MultiSelect`・`Button` 本体、設定画面（`InventorySettingsPanel.tsx`・`InventoryConditionForm.tsx`）、スマホの部品、`filterActiveCount`、ほか全部。

## 実物点検と想定分岐

- 行番号がずれていたら文字列で探す。見つからない・2か所以上ある → 止めて BLOCKED:。
- `toNonNegInt` が `load()` より後で定義されていて使えない → 止めて BLOCKED:。
- 変更後 `git grep -n SingleSelectMenu -- frontend docs/CC_UI_GOVERNANCE.md` が 0 件。`git grep -n "inventory-custom-condition-button" frontend` が 0 件。
- ja.json / en.json が JSON として読め、キー総数が同じ。
- `cd frontend && npx tsc --noEmit -p . && npx vitest run src/pages/inventory && node ../scripts/check-ui-governance.js`（場所が違えば `git ls-files | grep check-ui-governance`）がすべて緑。赤なら1回だけ直す。直らなければ止めて生の出力を返す。
