# 実装カード: フォーマット設定の選択欄に、保存されている文字をそのまま出す

- 親: `docs/handoff/supplier-rules-order-display/design.md`（正）
- 状態: PO 実装承認済み（2026-12-31）。担当はクラウドの Sonnet。PR・審査・マージ・本番は Opus が行う。
- 読む節: docs/handoff/design-partner-card-ops/guards/00-common.md・guards/03-file.md・guards/04-worktree.md・guards/10-executor.md。
- 最初に「受領確認: 選択欄の文字」と報告する。

## 触るファイル（これ以外は触らない）

- `frontend/src/pages/super-admin/SupplierExtractionRulesPage.tsx`
- `frontend/src/pages/super-admin/SupplierExtractionRulesPage.test.tsx`
- `frontend/src/locales/ja.json`・`frontend/src/locales/en.json`
- `docs/handoff/supplier-rules-order-display/result.md`（新規）

## やること

### 1. 文言

`supplierExtractionRules.token` の `none` の後ろに `literal` を足す。ほかの行は、`none` の行末のカンマのほかは変えない。

| キー | ja | en |
|---|---|---|
| literal | 「{{text}}」 | "{{text}}"（JSON の中では `\"{{text}}\"`） |

### 2. `SupplierExtractionRulesPage.tsx`

- 「detail ロード時にトークン配列を復元」の `useEffect` を、次の2つに分ける。復元の結果は今と同じ（配列でない・読めない・空は `[]`）。

```tsx
const storedTokens = useMemo<string[]>(() => {
  if (!detail?.extraction_order_pattern) return [];
  try {
    const parsed: unknown = JSON.parse(detail.extraction_order_pattern);
    return Array.isArray(parsed) ? (parsed as string[]) : [];
  } catch {
    return [];
  }
}, [detail]);

useEffect(() => {
  setFormatTokens(storedTokens);
}, [storedTokens]);
```

- `tokenOptions` の今の13個の配列の名前を `knownTokenOptions` に変え、すぐ下に次を足す。13個の中身と順番は変えない。

```tsx
// 保存されている並びには、上の一覧に無い文字もある。選択肢に無いと、先頭の「数量」が出てしまう
const knownTokens = new Set(knownTokenOptions.map((option) => option.value));
const literalTokens = [...new Set(storedTokens)].filter((tok) => !knownTokens.has(tok));
const tokenOptions = [
  ...knownTokenOptions,
  ...literalTokens.map((tok) => ({ value: tok, label: t("supplierExtractionRules.token.literal", { text: tok }) })),
];
```

- `SelectControl` の行・保存・プレビュー・パターンは変えない。

### 3. 試験

今ある試験の中身は変えない。ファイルの末尾に D1〜D5 を足し、名前に `(D1)`〜`(D5)` を付ける。値は架空。並びは `["price","/","fx-1","unit","数量","quantity","fx-1"]` を使う。試験に日本語を直に書くと、commit の前の検査（ADR-027）で止まる。文字の「数量」は `i18n.t("supplierExtractionRules.token.quantity", { lng: "ja" })` で作り、日本語を直に書かない。今ある補助（`mockServer`・`openSupplierB`・`clickSave`・`goBack`・`rowOf` など）を使う。

フォーマットの選択欄は、`price` の選択肢を持つ `select` だけを上から順に集める補助を1つ作って読む。「見えている文字」は `select.selectedOptions[0].textContent` で読む。

- D1: 見えている文字が、上から順に、価格・「/」・「fx-1」・単位・「数量」・数量・「fx-1」に当たる文字になる。期待値は `text("token.…")` と `i18n.t("supplierExtractionRules.token.literal", { text })` で作る。日本語と英語の両方で見る（日本語は `i18n.changeLanguage("ja")`）。文字の「数量」と `quantity` の見えている文字が違うことも見る。足した選択肢は3つ（「fx-1」は1つにまとまる）で、合計16個。
- D2: 並びが `["price","@","quantity"]` の時、どの選択欄も13個。
- D3: 触らずに保存すると、`extraction_order_pattern` が元の文字列と同じ。
- D4: 2番目（`/`）を `unit` に変えると見えている文字が単位になる。2番目を `/` に選び直して保存すると、元の文字列と同じ。
- D5: 仕入元 A（`["price","fx-a"]`）を開いて一覧に戻り、仕入元 B（`["price","fx-b"]`）を開くと、選択肢に `fx-b` があり `fx-a` が無い。
- D6: D1・D4 を直す前のコードで流し、赤になる出力を残す。commit の後に、画面のファイルと ja.json・en.json の3つを `git checkout origin/main --` の後に並べて直す前に戻し、流した後に `git checkout HEAD --` と同じ3つで戻す。最後に `git status` が空なことを見る。D4 が赤にならない時は、試験を変えずに出力を報告に書く。
- `ui-allow` や検査の例外は足さない。

## 確かめ（`frontend/` で）

1と2は互いに関係しないので、同時に流す。3はその後に流す。

1. `npx vitest run --config vitest.unit.config.ts --project unit src/pages/super-admin/SupplierExtractionRulesPage.test.tsx src/pages/super-admin/AnalysisRulesPage.test.tsx`
2. `npx eslint --max-warnings=0 src/pages/super-admin/SupplierExtractionRulesPage.tsx src/pages/super-admin/SupplierExtractionRulesPage.test.tsx`
3. `npm run prebuild` の後に、`npx tsc -b` と `npm run check:all` を同時に流す（`*.tsbuildinfo`・`vite.config.js`・`vite.config.d.ts` は commit しない）
4. `git diff --stat origin/main...HEAD` に、上のファイルと `docs/handoff/supplier-rules-order-display/`・台帳のほかが無い

## 終わったら

commit して同じ枝に push する。PR は作らない。結果（D1〜D7 の○×、流した命令の終わりの行）を `docs/handoff/supplier-rules-order-display/result.md` に書いて一緒に push する。commit の文の末尾は `Co-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>`。

## 停止する時

カードと実物が違う、確かめの赤が1回直しても残る、見張りに止められた。このどれかの時は停止し、生の出力を付けて、返事の最後の行に `BLOCKED:` か `NEEDS_DECISION:` と理由を書く。できた時は `DONE`。

END OF CARD
