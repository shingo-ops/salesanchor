# 実装カード: 抽出ルール設定の画面に残る2つの不具合を直す

- 親: `docs/handoff/supplier-rules-page-fixes/design.md`（正）
- 状態: PO 実装承認済み（2026-12-29）。担当はクラウドの Sonnet。PR・審査・マージ・本番は Opus が行う。
- 読む節: docs/handoff/design-partner-card-ops/guards/00-common.md・guards/03-file.md・guards/04-worktree.md・guards/10-executor.md。
- 最初に「受領確認: 選択欄と一覧の取り直し」と報告する。

## 触るファイル（これ以外は触らない）

- `frontend/src/pages/super-admin/SupplierExtractionRulesPage.tsx`
- `frontend/src/pages/super-admin/SupplierExtractionRulesPage.test.tsx`
- `frontend/src/locales/ja.json`・`frontend/src/locales/en.json`
- `frontend/scripts/loading-clear-baseline.json`

## やること

### 1. 選択欄を外す

- 868-882行目の `Select` の部品を丸ごと消す。import の `Select` も消す（`SelectControl` は残す）。
- `RulesFormState`・`emptyForm`・`detailToForm` から `extraction_order_pattern` を消す。
- `handleSave` の `extraction_order_pattern`（`formatTokens` から作る415行目） と、`detail` から `formatTokens` を復元する所、`usageHelper("extraction_order_pattern")` は変えない。
- 文言 `supplierExtractionRules` の `orderPattern`・`orderPriceAtQty`・`orderQtyAtPrice`・`orderUnset` を ja・en から消す。ほかの行の並びや字下げは変えない。

### 2. 一覧を共通の取り方に載せる

`suppliers`・`loadingList`・`listError` の state、`fetchList`、それを呼ぶ `useEffect` を消し、次にする。

```tsx
const listQuery = useApiQuery<SupplierOverviewItem[]>("/super-admin/suppliers/extraction-overview", {
  enabled: !authLoading && isSuperAdmin,
});
// unit_ng_count 降順ソート（問題先出し）
const suppliers = useMemo(
  () => [...(listQuery.data ?? [])].sort((a, b) => b.unit_ng_count - a.unit_ng_count),
  [listQuery.data]
);
const invalidate = useInvalidateApi();
// 「設定済み／未設定」に効く書き込みの後に呼ぶ（ADR-1054）
const refreshList = useCallback(() => {
  void invalidate(["super-admin", "suppliers", "extraction-overview"]);
}, [invalidate]);
```

一覧の表示:

```tsx
{listQuery.isFetching && !listQuery.isPending && <Spinner size="sm" />}
{listQuery.isError && <p>{t("common.errorLoading")}</p>}
{listQuery.isPending ? <LoadingBlock /> : /* 今ある DataTable をそのまま */}
```

`refreshList()` を呼ぶ所は4つ。どれも書き込みの `await` が成功した直後: `handleSave`、`handleDeleteKnowledgeLink`、`handleAddKnowledgeLink`、`handleCreateAndLinkKnowledgeRule`（リンクの作成の後）。`useCallback` の依存に足す。`handleBack` には足さない。

使わなくなった import（`useEffect` はまだ使う）を残さない。`loading-clear-baseline.json` のこの画面を 2 から 1 にする。

### 3. 試験

`SupplierExtractionRulesPage.test.tsx` に足す。今ある試験の確かめる中身は変えない。`useAuth` は `src/lib/query/batch3fPages.test.tsx` と同じ形で uid を返すようにし、`queryClient` を試験ごとに `clear()` する。値は架空。

- K1 選択欄が無い（英語の名前 `Price/Quantity Order` を文字で探し、無い。消えた文言の key では探さない）。
- K2 並び `["price","@","quantity"]` が登録済みの詳細を開き、触らず保存 → PATCH の並びが同じ JSON 文字列。
- K3 `supplier-b`（未設定）を開いて保存 → 一覧の API が次から設定済みを返す → 戻ると、その行が設定済み。
- K4 保存を押さず、リンクの追加・削除・新規作成のそれぞれで同じことを確かめる。
- K5 1回目の取り直しの返事を止めたまま2回目を行い、2回目（新）→1回目（古）の順に返す → 新しい方が残る。
- K6 取り直しの返事を止めたまま戻る → 一覧の行が見える。取り直しが失敗 → `common.errorLoading` の文と一覧の行の両方が見える。
- K6 の試験で文を読む行は1か所だけにする。`const errorText = i18n.t("common.errorLoading");` の直前の行に、次をそのまま書く。

  ```ts
  // ui-allow: 失敗の文を確かめる試験の期待値で、画面の読み込み中の表示ではない (#4636)
  ```

  ほかの場所に `ui-allow` を足さない。検査の台本も変えない。
- 「Add」のボタンは `+ Add` の完全一致で探す（「+ Add Element」にも当たるため）。
- K7 K1・K3・K4 を直す前の画面のコードで流し、赤になる出力を残す。その後、直したコードに戻す。

## 確かめ（`frontend/` で。別々に流せるものは同時に流す）

- `npx vitest run --config vitest.unit.config.ts --project unit src/pages/super-admin/SupplierExtractionRulesPage.test.tsx src/pages/super-admin/AnalysisRulesPage.test.tsx src/lib/query`
- `npm run check:all`
- `npx tsc -b`（先に `npm run prebuild` で型を作る。無いと失敗する。build と同じ型の確かめ）
- commit の後、リポジトリの一番上で送る前の検査（push の時に動く）。`check-ui-governance` が通り、新しい `ui-allow` が1件と出る
- `git diff --stat origin/main` に上の5ファイルと `docs/handoff/supplier-rules-page-fixes/`・台帳のほかが無い

## 終わったら

commit して同じ枝に push する。PR は作らない。結果（K1〜K8 の○×と、流した命令の終わりの行、1回目が部品の検査で止まり `ui-allow` を1件付けたこと）を `docs/handoff/supplier-rules-page-fixes/result.md` に書いて一緒に push する。commit の文の末尾は `Co-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>`。

## 停止する時

カードと実物が違う、確かめの赤が1回直しても残る、見張りに止められた。このどれかの時は停止し、生の出力を付けて、返事の最後の行に `BLOCKED:` か `NEEDS_DECISION:` と理由を書く。できた時は `DONE`。

END OF CARD
