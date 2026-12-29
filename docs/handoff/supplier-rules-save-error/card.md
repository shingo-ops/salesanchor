# 実装カード: 抽出ルール設定の画面で失敗を知らせる

- 親: `docs/handoff/supplier-rules-save-error/design.md`（正）
- 状態: PO 実装承認済み（2026-12-29）。担当はクラウドの Sonnet。PR・審査・マージ・本番は Opus が行う。
- 読む節: docs/handoff/design-partner-card-ops/guards/00-common.md・guards/03-file.md・guards/04-worktree.md・guards/10-executor.md。
- 最初に「受領確認: 保存失敗の知らせ」と報告する。

## 触るファイル（これ以外は触らない）

- `frontend/src/pages/super-admin/SupplierExtractionRulesPage.tsx`
- `frontend/src/pages/super-admin/SupplierExtractionRulesPage.test.tsx`
- `frontend/src/pages/super-admin/components/useSupplierKnowledgeRules.ts`（新規）
- `frontend/src/pages/super-admin/components/SupplierKnowledgeRulesSection.tsx`（新規）
- `frontend/src/locales/ja.json`・`frontend/src/locales/en.json`
- `docs/handoff/supplier-rules-save-error/result.md`（新規）

## やること

### 1. 文言

`supplierExtractionRules` の中、`noRulesLinked` の次に `writeError` を足す。ほかの行の並びや字下げは変えない。

| キー | ja | en |
|---|---|---|
| saveRefused | 保存できませんでした。入力は画面に残っています。もう一度「保存」を押してください。続く場合はサポートにお問い合わせください。 | Could not save. Your input is still on the screen. Please press "Save" again. If this continues, please contact support. |
| saveUnconfirmed | 保存できたか確認できませんでした。入力は画面に残っています。通信の状態を確かめて、もう一度「保存」を押してください。 | Could not confirm that your changes were saved. Your input is still on the screen. Please check your connection and press "Save" again. |
| addRefused | ルールを追加できませんでした。もう一度「追加」を押してください。続く場合はサポートにお問い合わせください。 | Could not add the rule. Please press "Add" again. If this continues, please contact support. |
| addUnconfirmed | ルールを追加できたか確認できませんでした。通信の状態を確かめて、もう一度「追加」を押してください。 | Could not confirm that the rule was added. Please check your connection and press "Add" again. |
| deleteRefused | ルールを外せませんでした。もう一度、ルールの横の×を押してください。続く場合はサポートにお問い合わせください。 | Could not remove the rule. Please press the × next to the rule again. If this continues, please contact support. |
| deleteUnconfirmed | ルールを外せたか確認できませんでした。通信の状態を確かめて、もう一度、ルールの横の×を押してください。 | Could not confirm that the rule was removed. Please check your connection and press the × next to the rule again. |
| createRefused | ルールを作成できませんでした。もう一度「新規作成」を押してください。続く場合はサポートにお問い合わせください。 | Could not create the rule. Please press "Create New" again. If this continues, please contact support. |
| createUnconfirmed | ルールを作成できたか確認できませんでした。通信の状態を確かめて、もう一度「新規作成」を押してください。 | Could not confirm that the rule was created. Please check your connection and press "Create New" again. |
| left | 「{{name}}」の変更が保存できたか確認できませんでした。この仕入元を開き直して、内容を確認してください。 | Could not confirm that the changes to "{{name}}" were saved. Please open this supplier again and check the settings. |

### 2. 画面

画面のファイルは1000行以下にする（検査がある）。そのため、ルールの節を2つの新しいファイルに分ける。例外は足さない。

| 置き場 | 入れる物 |
|---|---|
| 画面 `SupplierExtractionRulesPage.tsx` | `writeErrors`・`openSupplierRef`・`clearWriteError`・`writeErrorText`・`reportWriteError`・`handleSave`・`save` と `left` の表示 |
| `useSupplierKnowledgeRules.ts` | 型（`KnowledgeRule`・`KnowledgeLink`・`SelectedSupplier`・`WriteErrorPlace`・`KnowledgeCategory`）、ルールの state 全部と `knowledgeBusy`、読み込み2つ、読み直し2つ、`linkRule`、書き込み3つ |
| `SupplierKnowledgeRulesSection.tsx` | 「Knowledge ルール セクション」の `<div>` 全体（見た目と文の表示） |

- フックは画面の中で呼ぶ。引数は `openSupplierRef`・`refreshList`・`clearWriteError`・`writeErrorText`・`reportWriteError`。返す物に `openKnowledge(supplierId)` と `resetKnowledge()` を入れる。
- `openKnowledge` は、今 `handleSelectSupplier` がしているルールの初期化2つと読み込み2つを同じ順で行う。`resetKnowledge` は、今 `handleBack` がしているルールの初期化2つを行う。
- 節の部品の引数は、フックの返す物・`supplier`・`usageHelper`・`writeErrors`・`clearWriteError`。
- 今ある行は、そのまま移す（名前・style・`t()` のキー・読み込みの順を変えない）。使わなくなった import は画面から消す。
- 新しい2ファイルの import の道すじは1段深くなる（`../../../lib/api` など）。

足す型・state・ref（置き場は上の表）。

```tsx
type SelectedSupplier = { supplier_id: number; name: string };
type WriteErrorPlace = "save" | "block_delimiter" | "status_keyword" | "left";

const [writeErrors, setWriteErrors] = useState<Partial<Record<WriteErrorPlace, string>>>({});
const [knowledgeBusy, setKnowledgeBusy] = useState(false);
// 開くたびに新しい物を入れる。遅れて届いた返事が、今開いている仕入元の物かを見分ける
const openSupplierRef = useRef<SelectedSupplier | null>(null);
```

- `selectedSupplier` の型は `SelectedSupplier | null`。`handleSelectSupplier` は `const supplier = {…}` を1つ作り、`openSupplierRef.current` と `setSelectedSupplier` に同じ物を入れる。`handleBack` は ref を `null` にする。どちらも `setWriteErrors({})` を呼ぶ。
- 補助の関数（`useCallback`）:

```tsx
const clearWriteError = (place) => setWriteErrors((prev) => ({ ...prev, [place]: undefined }));

// ADR-1071: 例外の中身は出さない。notDone は「書けていない」と読み直しで確かめた時
const writeErrorText = (err: unknown, notDone: boolean, action: "save" | "add" | "delete" | "create") => {
  if (err instanceof ApiError) {
    const reason = apiErrorReasonMessage(err.responseDetail);
    if (reason) return reason;
    if (err.status < 500) notDone = true; // 書き方は lint に合わせてよい
  }
  return t(`supplierExtractionRules.writeError.${action}${notDone ? "Refused" : "Unconfirmed"}`);
};

const reportWriteError = (supplier: SelectedSupplier, place: Exclude<WriteErrorPlace, "left">, message: string) =>
  setWriteErrors((prev) =>
    openSupplierRef.current === supplier
      ? { ...prev, [place]: message }
      : { ...prev, left: t("supplierExtractionRules.writeError.left", { name: supplier.name }) }
  );

// 失敗のあとの読み直し。読めない時は今の表示を残して null
const reloadKnowledgeLinks = async (supplier): Promise<KnowledgeLink[] | null>   // 開いている物が同じ時だけ setKnowledgeLinks
const reloadKnowledgeRules = async (category): Promise<KnowledgeRule[] | null>   // setAllKnowledgeRules の category だけ置き換え
```

`openSupplierRef.current` は `setWriteErrors` に渡す関数の外で先に読んで比べる（更新関数の中で ref を読まない）。

- `linkRule(supplier, category, ruleId): Promise<boolean>`: リンクの POST。成功したら、同じ仕入元が開いている時だけ `setKnowledgeLinks` に足して `true`。失敗したら `reloadKnowledgeLinks` → 中に `knowledge_rule_id === ruleId` があれば `true`。無ければ `reportWriteError(supplier, category, writeErrorText(err, links !== null, "add"))` で `false`。
- `handleSave`: 始めに `clearWriteError("save")`。`catch` で `reportWriteError(selectedSupplier, "save", writeErrorText(err, false, "save"))`。`setSavedMessage(true)` は同じ仕入元が開いている時だけ。`finally` で `refreshList()` と `setSaving(false)`。
- ルールの3つは、引数を `supplierId` から `supplier`（`SelectedSupplier`）に変える。始めに `clearWriteError(category)` と `setKnowledgeBusy(true)`、`finally` で `refreshList()` と `setKnowledgeBusy(false)`。`handleDeleteKnowledgeLink` には箱が分かるように `category` も渡す。
  - 外す: 成功したら同じ仕入元の時だけ一覧から外す。失敗したら `reloadKnowledgeLinks` → 読めて、その `linkId` が無ければ成功（何も出さない）。それ以外は `reportWriteError(…, "delete")`。
  - 追加: `linkRule` が `true` で、同じ仕入元の時だけ、選択と追加の形を元に戻す。
  - 新規作成:
    1. `reloadKnowledgeRules(category)`。`null` なら `writeErrorText(null, true, "create")` を出して終わる（まだ何も書いていない）。
    2. `pattern` と `normalized_to`（空は `null`）が同じルールがあれば、それを使う。
    3. 無ければ POST。成功したら今までどおり `setAllKnowledgeRules` に足す。失敗したら `reloadKnowledgeRules` をもう一度呼び、同じ中身があればそれを使う。無ければ `writeErrorText(err, rules !== null, "create")` を出して終わる。
    4. `linkRule`。`true` で同じ仕入元なら今までどおり入力と形を元に戻す。`false` で同じ仕入元なら、入力を空にし、`knowledgeSelectValue[category]` をそのルールの id、形を `select` にする。
- 今ある `fetchKnowledgeLinks`・`fetchAllKnowledgeRules` は変えない。
- ボタン: `knowledgeBusy` の間、ルールの節のボタン（×、+ 追加、+ 新規作成、追加、新規作成、キャンセル）を `disabled`。今ある条件とは「または」でつなぐ。キャンセルを押したら `clearWriteError(category)` もする。
- 表示。どれも文がある時だけ `<div className="error-message" role="alert">{文}</div>`。
  - `save`: `supplier-rules-form-actions` のすぐ上。
  - ルール: その箱の「リンク済みバッジ」のすぐ下（「追加/新規ボタンと入力」の上）。
  - `left`: 一覧でも詳細でも `pageContent` の一番上（`pageContent` を `<>…</>` で包む）。

### 3. 試験

今ある試験の中身は変えない。足す試験は設計の K1〜K8。名前に `(E1)`〜`(E8)` を付ける（この画面の試験には前回の K1〜K6 があるため）。失敗は `new ApiError("raw-server-text", 状態, "raw-server-text")`、`new TypeError("Failed to fetch")`、`new DOMException("aborted", "AbortError")` で作り、期待する文は `text("writeError.…")` で読む。生の文が画面に無いことも見る。値は架空。

- E1 は 409・500・TypeError・AbortError の4通り。409 は `saveRefused`、ほかは `saveUnconfirmed`。`not_found:supplier_master` の 404 では `apiErrorReasonMessage` の文が出ることも1つ見る。
- E3 は、読み直しができた時（Refused）と、読み直しも失敗した時（Unconfirmed。付いているルールが消えない）の両方。
- E7 は、一覧に戻った時、別の仕入元を開いた時、同じ仕入元を開き直した時の3つ。どれも `left` の文が出て、保存欄の文は出ない。
- E9: 設計 K9 の試験を、直す前の画面のコード（`git show origin/main:frontend/src/pages/super-admin/SupplierExtractionRulesPage.tsx`）で流し、赤になる出力を残す。その後、直したコードに戻す。
- `ui-allow` や検査の例外は足さない。

## 確かめ（`frontend/` で。別々に流せるものは同時に流す）

- `npx vitest run --config vitest.unit.config.ts --project unit src/pages/super-admin/SupplierExtractionRulesPage.test.tsx src/pages/super-admin/AnalysisRulesPage.test.tsx`
- `npm run check:all`
- `npm run prebuild` の後に `npx tsc -b`
- `npx eslint src/pages/super-admin/SupplierExtractionRulesPage.tsx src/pages/super-admin/SupplierExtractionRulesPage.test.tsx src/pages/super-admin/components/useSupplierKnowledgeRules.ts src/pages/super-admin/components/SupplierKnowledgeRulesSection.tsx`
- `wc -l src/pages/super-admin/SupplierExtractionRulesPage.tsx` が1000以下
- `git diff --stat origin/main` に、上のファイルと `docs/handoff/supplier-rules-save-error/`・台帳のほかが無い

E9 は commit の後に行い、終わったら `git checkout -- frontend/src/pages/super-admin/SupplierExtractionRulesPage.tsx`（リポジトリの一番上で）で戻して `git status` が空なことを見る。

## 終わったら

commit して同じ枝に push する。PR は作らない。結果（E1〜E9 と K10・K11 の○×、流した命令の終わりの行）を `docs/handoff/supplier-rules-save-error/result.md` に書いて一緒に push する。commit の文の末尾は `Co-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>`。

## 停止する時

カードと実物が違う、確かめの赤が1回直しても残る、見張りに止められた。このどれかの時は停止し、生の出力を付けて、返事の最後の行に `BLOCKED:` か `NEEDS_DECISION:` と理由を書く。できた時は `DONE`。

END OF CARD
