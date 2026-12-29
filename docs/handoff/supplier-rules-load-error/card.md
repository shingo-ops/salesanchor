# 実装カード: 抽出ルール設定の画面で、読み込みの失敗を知らせる

- 親: `docs/handoff/supplier-rules-load-error/design.md`（正）
- 状態: PO 実装承認済み（2026-12-30）。担当はクラウドの Sonnet。PR・審査・マージ・本番は Opus が行う。
- 読む節: docs/handoff/design-partner-card-ops/guards/00-common.md・guards/03-file.md・guards/04-worktree.md・guards/10-executor.md。
- 最初に「受領確認: 読み込み失敗の知らせ」と報告する。

## 触るファイル（これ以外は触らない）

- `frontend/src/pages/super-admin/SupplierExtractionRulesPage.tsx`
- `frontend/src/pages/super-admin/SupplierExtractionRulesPage.test.tsx`
- `frontend/src/pages/super-admin/components/useSupplierKnowledgeRules.ts`
- `frontend/src/pages/super-admin/components/SupplierKnowledgeRulesSection.tsx`
- `frontend/src/locales/ja.json`・`frontend/src/locales/en.json`
- `docs/handoff/supplier-rules-load-error/result.md`（新規）

## やること

### 1. 文言

`supplierExtractionRules` の中、`noRulesLinked` の次（`writeError` の前）に `loadError` を足す。ほかの行の並びや字下げは変えない。

| キー | ja | en |
|---|---|---|
| links | この仕入元のルールを読み込めませんでした。通信の状態を確かめて、この仕入元を開き直してください。 | Could not load the rules for this supplier. Please check your connection and open this supplier again. |
| rules | 追加できるルールの一覧を読み込めませんでした。通信の状態を確かめて、この仕入元を開き直してください。 | Could not load the list of rules you can add. Please check your connection and open this supplier again. |
| messages | 原文を読み込めませんでした。通信の状態を確かめて、この仕入元を開き直してください。 | Could not load the source messages. Please check your connection and open this supplier again. |

### 2. `useSupplierKnowledgeRules.ts`

- `export type LoadState = "loading" | "ready" | "failed";` を足す（画面も使う）。
- state を2つ足し、返す物に入れる。
  - `knowledgeLinksState: LoadState`（初めは `"loading"`）
  - `knowledgeRulesFailed: Partial<Record<KnowledgeCategory, boolean>>`（初めは `{}`）
- `fetchKnowledgeLinks`・`fetchAllKnowledgeRules`・`openKnowledge` の引数を `supplier: SelectedSupplier` にする。
- `fetchKnowledgeLinks`: 成功も失敗も、`openSupplierRef.current !== supplier` なら何もせず戻る。成功は今の処理と `"ready"`。失敗は今の処理と `"failed"`。
- `fetchAllKnowledgeRules`: 失敗した category を覚える。全部そろった後、`openSupplierRef.current !== supplier` なら何もせず戻る。同じなら今の `setAllKnowledgeRules(results)` と `setKnowledgeRulesFailed` を呼ぶ。
- `openKnowledge`: 今の初期化に、`"loading"` と `setKnowledgeRulesFailed({})` を足す。`resetKnowledge` も同じ2つを足す。
- `reloadKnowledgeRules`: 成功したら、その category の失敗の印を消す。ほかは変えない。
- 書き込みの3つと `linkRule`・`reloadKnowledgeLinks` は変えない。

### 3. `SupplierKnowledgeRulesSection.tsx`

- 「リンク済みバッジ」の場所:
  - `loading`: `<LoadingBlock inline size="sm" />`
  - `failed`: `<div className="error-message" role="alert">{t("supplierExtractionRules.loadError.links")}</div>`
  - `ready`: 今のまま（0件なら `noRulesLinked`、あればバッジ）
- `knowledgeLinksState === "ready"` で `knowledgeRulesFailed[category]` の時、`writeErrors[category]` の表示のすぐ上に、同じ帯で `loadError.rules` を出す。
- `const locked = knowledgeBusy || knowledgeLinksState !== "ready";` を作り、×・+ 追加・+ 新規作成・追加・新規作成のボタンの `knowledgeBusy` を `locked` に替える。キャンセルは `knowledgeBusy` のまま。

### 4. `SupplierExtractionRulesPage.tsx`

- `const [messagesState, setMessagesState] = useState<LoadState>("loading");` を足す。`handleSelectSupplier` と `handleBack` で `"loading"` に戻す。
- `fetchDetail`・`fetchMessages` の引数を `supplier: SelectedSupplier` にする。URL は `supplier.supplier_id`。
- `fetchMessages`: 成功も失敗も、`openSupplierRef.current !== supplier` なら何もせず戻る。成功は今の処理と `"ready"`。失敗は今の処理と `"failed"`。
- `fetchDetail`: 成功・失敗・`finally` のどれも、`openSupplierRef.current === supplier` の時だけ state を変える。始めの2行（`setLoadingDetail(true)`・`setDetailError("")`）は変えない。
- `handleSelectSupplier` は、3つの読み込みに今作っている `supplier` を渡す。
- 原文の枠: `messages.length > 0` の時は今のまま。0件の時は状態で分ける。`loading` は `<LoadingBlock />`、`failed` は `<div className="error-message" role="alert">{t("supplierExtractionRules.loadError.messages")}</div>`、`ready` は今の `noMessages`。

### 5. 試験

今ある試験の中身は変えない。足す試験は設計の K1〜K7。名前に `(L1)`〜`(L7)` を付ける。値は架空。今ある補助（`held`・`refusedError`・`networkError`・`ruleServer`・`blockBox` など）を使い、期待する文は `text("loadError.…")` で読む。

- L1 は500・TypeError・AbortError の3通り。2つの箱の両方を見る。生の文（`RAW`）が無いことも見る。
- L2 は `block_delimiter` だけ失敗。もう片方の箱に文が無いことも見る。新規作成の時の読み直しは成功させる。
- L4 は、付いているルールと原文の返事を `held()` で止める。返した後に中身が出ることも見る。
- L6 は、supplier-a を開いて返事を止め、一覧に戻り、supplier-b を開いて返事を出し、その後で supplier-a の返事を出す。成功と失敗の両方。設定の本体は、入力欄の値が supplier-b のままなことと「読み込みエラー」が出ないことを見る。
- L7 は、1回目の読み込みだけ失敗させ、一覧に戻って開き直す。ルールと原文の両方。
- L8: L1・L2・L3・L4・L6 を直す前のコードで流し、赤になる出力を残す。画面・フック・節の3ファイルを `git checkout origin/main --` の後に3つの道筋を並べて直す前に戻し、流した後に `git checkout HEAD --` と同じ3つの道筋で戻す。commit の後に行い、最後に `git status` が空なことを見る。
- `ui-allow` や検査の例外は足さない。

## 確かめ（`frontend/` で。別々に流せるものは同時に流す）

- `npx vitest run --config vitest.unit.config.ts --project unit src/pages/super-admin/SupplierExtractionRulesPage.test.tsx src/pages/super-admin/AnalysisRulesPage.test.tsx`
- `npm run check:all`
- `npm run prebuild` の後に `npx tsc -b`（`frontend/` にできる `*.tsbuildinfo`・`vite.config.js`・`vite.config.d.ts` は commit しない）
- `npx eslint src/pages/super-admin/SupplierExtractionRulesPage.tsx src/pages/super-admin/SupplierExtractionRulesPage.test.tsx src/pages/super-admin/components/useSupplierKnowledgeRules.ts src/pages/super-admin/components/SupplierKnowledgeRulesSection.tsx`
- `wc -l src/pages/super-admin/SupplierExtractionRulesPage.tsx` が1000以下
- `git diff --stat origin/main` に、上のファイルと `docs/handoff/supplier-rules-load-error/`・台帳のほかが無い

## 終わったら

commit して同じ枝に push する。PR は作らない。結果（L1〜L8 と K9 の○×、流した命令の終わりの行）を `docs/handoff/supplier-rules-load-error/result.md` に書いて一緒に push する。commit の文の末尾は `Co-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>`。

## 停止する時

カードと実物が違う、確かめの赤が1回直しても残る、見張りに止められた。このどれかの時は停止し、生の出力を付けて、返事の最後の行に `BLOCKED:` か `NEEDS_DECISION:` と理由を書く。できた時は `DONE`。

END OF CARD
