# 実装カード 便2: 設定パネル上の注意の帯を消す

- 設計: [design.md §11](./design.md)
- PO 承認: 2026-12-24 チャット「ここで変えると、会社の全員の在庫表が変わります→この表示は不要」
- ブランチ: `release/inventory-settings-remove-warning`

## やること（この3ファイルだけ）

1. `frontend/src/pages/inventory/InventorySettingsPanel.tsx`
   - 消す: `:42` の `      <Callout variant="warning" title={t("inventory.settings.sharedWarning")} />` とその直後の空行1行。
   - 消す: `:7` の `import { Callout } from "../../components/Callout";`（このファイルで他に使っていないことを grep で確かめてから）。
2. `frontend/src/locales/ja.json` `:1668` の行 `"sharedWarning": "ここで変えると、会社の全員の在庫表が変わります",` を消す。
3. `frontend/src/locales/en.json` `:1668` の行 `"sharedWarning": "Changes here affect everyone's inventory list in your company",` を消す。

## 触らない

`sharedDescription`、`InventoryConditionForm.tsx` の Callout、CSS、試験、backend、migrations、ほか全部。

## 実物点検と想定分岐

- 行番号がずれていたら、文字列で探す。見つからない・2か所以上ある → 止めて BLOCKED: で返す。
- `git grep -n sharedWarning frontend/` が変更後に0件でなければ止める。
- ja.json / en.json が JSON として読めること（`node -e "JSON.parse(require('fs').readFileSync(...))"`）。
- `cd frontend && npx tsc --noEmit -p .` と `npx vitest run src/pages/inventory` が緑。赤なら直さずに止める。
