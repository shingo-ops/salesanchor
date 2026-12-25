# CC UI ガバナンス遵守テンプレ（ADR-144）

CC（Claude Code）が UI 部品を新設・修正するたびに参照すること。

---

## 必須チェック（UI 部品を実装する前に）

1. **`components/` に金型があるか先に確認する**
   - `<Select>` / `<TextField>` / `<SearchBar>` / `<Tabs>` / `<OverflowTabs>` 等が既に存在するか
   - `frontend/src/components/` を grep または Glob で確認する
2. **あれば必ずそれを使う**（独自実装を重複させない）
3. **無ければ実装しない・止めて報告する**
   - PO 許可を得てから `components/` に金型を登録してから使う
   - 金型作法: `Xxx.tsx` + `Xxx.css`（`var()` のみ）+ `Xxx.stories.tsx`

---

## 禁止事項（CI ゲートが赤にする）

| 禁止 | 理由 |
|------|------|
| 生 `<select>` | `<Select>` 金型を使うこと |
| 生 `<input type="text"\|"search"\|省略>` | `<TextField>` / `SearchBar` 等を使うこと |
| 生 `<input type="checkbox">` | `<Checkbox>`（文字と並ぶ欄）/ `<CheckboxControl>`（表の中など単独の欄）を使うこと |
| 生 `<input type="radio">` | `<Radio>`（文字と並ぶ欄）/ `<RadioControl>`（表の中・色見本など単独の欄）を使うこと |
| 読み込み中の文字だけの表示（例 `<p>{t("common.loading")}</p>`）| `<LoadingBlock>`（components/loading）を使うこと。見た目は金型1か所で変わる |
| ボタンの言葉を `{保存中 ? '保存中…' : '保存'}` のように入れ替える | 押している間は金型 Button の loading で丸を出し、言葉は元のまま（ADR-144・段階3）。pages/・features/・components/ を見る |
| 自作タブ（className に `tab` 語を含む div/nav 等） | `<Tabs>` / `OverflowTabs` を使うこと |
| 色直値（`#xxx` / `rgba()`）のインラインスタイル | CSS 変数 `var(--color-*)` を使うこと（ADR-067）|
| 生 px 数値のインラインスタイル（例 `width: 24`）| デザイントークン `var(--size-*)` を使うこと（ADR-067）|

---

## どうしても生実装が必要な場合の例外コメント

```jsx
{/* ui-allow: <理由> (#<課題番号>) */}
<select value={x} onChange={f}>
```

**書式ルール（両方必須・どちらか欠けると無効＝赤のまま）:**
- `<理由>`: 空でない文字列で理由を明記する
- `(#<番号>)`: GitHub Issue / 課題番号を `#123` 形式で記載する

**番号体系**: 課題番号は GitHub Issue 番号を使用する（例: `#144`）。
仮番 `#0` の使用は禁止。番号が未発番の場合は Issue を立ててから使う。
※ 番号体系は要確認（PR 説明参照）。

---

## 新規 ui-allow の扱い

- 関所は HEAD で新規に増えた `ui-allow` を `⚠️ 新規ui-allow ◯件` として別枠表示する
- 人間（PO/レビュアー）のレビュー必須。CC が貼るだけで素通りはできない

---

## 金型の目録（請求書の作成画面の作り直しで足したもの・design-v2 §3-7）

| 金型 | 使う場面 | 置き場所 |
|------|----------|----------|
| `SectionCard` | 見出しつきのカード（右上に操作を置ける） | `frontend/src/components/SectionCard.tsx` |
| `ReadOnlyField` | 読むだけの欄（ラベルと灰色の値。空なら「未登録」） | `frontend/src/components/ReadOnlyField.tsx` |
| `ThreeColumn` | 3列の並び（幅 1279px 以下で縦1列） | `frontend/src/components/ThreeColumn.tsx` |
| `TotalsBox` | 色つきの合計枠（行の並びと一番大きい字の合計） | `frontend/src/components/TotalsBox.tsx` |
| `ColorSwatchPicker` | 色見本から 1 つ選ぶ欄（押すと下に丸の一覧が開く。中は RadioControl） | `frontend/src/components/ColorSwatchPicker.tsx` |

## 金型の目録（在庫表の設定画面の作り直しで足したもの・settings-ui-redesign design §3-2）

| 金型 | 使う場面 | 置き場所 |
|------|----------|----------|
| `RemovableChips` | 外せる札を横に並べる（既定は3件まで、残りは「ほか◯件」） | `frontend/src/components/RemovableChips.tsx` |
| `MultiSelect（layout="picker"）` | 検索つきの複数選択を1行にたたむ（選んだ物が上・決定で閉じる・札つき） | `frontend/src/components/MultiSelect.tsx` |
| `ChoiceCardGroup（appearance="pill"）` | 丸い小さな選択肢を横に並べて1つ選ぶ（折り返す） | `frontend/src/components/ChoiceCardGroup.tsx` |
| `SingleSelectMenu` | 押すと下に小さな一覧が開き、1つ押すとすぐ決まる（ボタンの形は MultiSelect と同じ） | `frontend/src/components/SingleSelectMenu.tsx` |

---

## 参照

- ADR 本文: `docs/adr/ADR-144-ui-component-governance.md`
- CIゲート: `scripts/check-ui-governance.js`
- 自動テスト: `scripts/tests/test-ui-governance.js`
- ワークフロー: `.github/workflows/ui-governance-gate.yml`
