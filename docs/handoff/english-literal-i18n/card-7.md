# 実装カード 便7 — 英語のまま残る最後の2か所を辞書の言葉にする

- 状態: Opus 作成・自己審査済み（同一AIの審査。独立した第二者レビューではない）。PO 承認: 2026-12-28「1」（この2か所を Codex の試しの作業として直す）
- 担当: Codex（PO 2026-12-28 の決定。Codex CLI の止まりを数える試しを兼ねる。`docs/handoff/codex-cli-parity/design.md` K8）
- 起点: 作成時の origin/main 18628fd97。ブランチ `release/english-literal-last-two`（`cxsa english-literal-last-two` で作る）。作業はこの作業場所の中だけで行う
- 設計: [design.md](design.md) §11（この便の追補）・K1、便6 [card-6.md](card-6.md) 判断4
- 対象ADR: ADR-027、ADR-144
- 読んでから始める: `AGENTS.md`・`frontend/AGENTS.md`・`docs/handoff/design-partner-card-ops/guards/00-common.md`・`guards/03-file.md`・`guards/04-worktree.md`・`guards/10-executor.md`
- 最初に「受領確認: 英語の直書き 便7」と報告する
- 開始条件: なし（便1〜6・重複確認の言葉そろえは本番済み。同じ2ファイルを触る開いた PR は作成時に0件）

## 1. 直す所（行は 18628fd97 のもの。ずれていたら同じ文字の行を直す）

| ファイル:行 | 変更前 | 変更後 |
|---|---|---|
| `frontend/src/lib/auth/selfAuth.ts:22` | `super(detail ?? \`HTTP ${status}\`);` | `super(detail ?? i18next.t("common.httpError", { status }));` |
| `frontend/src/lib/auth/selfAuth.ts:9` の前 | （無し） | `import i18next from "i18next";` を足す（`../../i18n` は読まない） |
| `frontend/src/pages/integrations/PaypalIntegrationPage.tsx:214` | `{result.status_code ? \`（HTTP ${result.status_code}）\` : ""}` | `{result.status_code ? t("paypalIntegration.httpStatus", { code: result.status_code }) : ""}` |

- `i18n.t` と `t` の `{{status}}`・`{{code}}` は i18next の差し込み（`frontend/src/lib/api.ts:132` と同じ使い方）。
- selfAuth.ts は `i18next` の本体（既定の1つの入れ物）を読む。`frontend/src/i18n.ts` を読むと、`react-i18next` を差し替えている単体試験6ファイルが落ちるため（§11 判断1）。動的 import にしない。

## 2. 辞書
- `frontend/src/locales/ja.json` と `en.json` の `paypalIntegration` に1つ足す（既存の `failMsg` の近く）
  - `paypalIntegration.httpStatus`: ja「（HTTP {{code}}）」 / en「 (HTTP {{code}})」（en は先頭に半角空白1つ）
- `common.httpError` は既にある（ja「リクエストに失敗しました（{{status}}）」 / en「Request failed (HTTP {{status}})」）。足さない・変えない
- 既存のキーの値は変えない。消すキーは無い

## 3. 触らない範囲
- 上の2ファイルと辞書2つ以外は触らない（試験を足すファイルは §4 のとおり）
- `SelfAuthError` の `status`・`detail`・`name`・class の形。`detail` がある時の message（識別子のまま）は変えない（§11 判断2）
- PayPal の画面の `：{result.message}` の行・成功/失敗の言葉（§11 判断3）
- `authErrorMessage.ts`・`LoginPage.tsx`・`api.ts`・バックエンド・`scripts/`・`.github/`・`migrations/`・stories
- 文書: design.md・recon.md・このカード

## 4. 手順と実測（生出力は作業場所の外の `/tmp/CC報告ファイル/english-literal-i18n/bin7/` に保存し、報告には全文を貼る）

「上」は作業場所の一番上（`git rev-parse --show-toplevel` の場所）、「frontend」はその下の `frontend/`。各手順の頭に書いた場所で流す。

1. frontend: `npm ci`
2. §1・§2 を直し、試験を1つ足す: `frontend/src/lib/auth/selfAuth.httpError.test.ts`。先頭で `import "../../i18n";`（試験の中で辞書を用意する）。`new SelfAuthError(503, null).message` が `i18next.t("common.httpError", { status: 503 })` と同じで `"503"` を含むこと、`new SelfAuthError(401, "invalid_credentials").message` が `"invalid_credentials"` のままであること。日本語の文字は試験に書かない
3. 上: `git add` で §1・§2 の4ファイルと試験1ファイルを入れ、§6-1 の文で commit する（ここで commit してから下の確かめを流す。確かめは commit した中身を見る）
4. 上: 残りが0: `git grep -n 'HTTP \${' HEAD -- frontend/src/lib/auth/selfAuth.ts frontend/src/pages/integrations/PaypalIntegrationPage.tsx` が0行。同じ命令を `origin/main` に対して流すと2行出ること（命令が効いている証拠）も貼る
5. 上: 検査: `BASE_SHA=$(git merge-base origin/main HEAD) HEAD_SHA=HEAD node scripts/check-ui-governance.js` が exit 0
6. frontend: 辞書: `npm run check:i18n-missing-keys` が exit 0
7. 試験は Mac で回さない（PO 2026-11-02 の決まり。`npm test`・`vitest`・`npm run test:unit` を流さない）。単体試験の合否は PR の GitHub の確かめ「Frontend unit tests（内部）」（`.github/workflows/e2e.yml` の `unit-run`、中身は `npm run test:coverage`）で取る。PR を作ったら、その確かめの結果を Opus が読む。Codex は待たずに §6 の報告で終わってよい。この確かめで特に次の6ファイルが合格している必要がある: `src/components/MergeCompanyModal.test.tsx`・`src/pages/contacts/ContactEditPageMerge.test.tsx`・`src/components/FullPageFormButtonMigration.test.tsx`・`src/components/PageFormButtonMigration.test.tsx`・`src/pages/company-detail/CompanyContactsTab.test.tsx`・`src/pages/inbox/InboxPage.newLead.test.tsx`
8. frontend: 全体: `npm run check:all`・`npx tsc --noEmit`
9. 上: `git diff --stat origin/main...HEAD` のファイルが、§1・§2 の4ファイルと §4-2 の試験1ファイルの5つだけ

## 5. 想定される分岐
- `import i18next from "i18next"` で lint・型の確かめが止まった → 直さずに止まり `NEEDS_DECISION:` に出力を貼る
- `t` が PaypalIntegrationPage のその場所で使えない（今は同じ部品の中で `t(...)` を使っているので使えるはず）→ `NEEDS_DECISION:`
- 検査・試験が、この便と関係の無いファイルで落ちた → 落ちたファイル名と出力を貼って `BLOCKED:`。関係の無いファイルは直さない
- 作業場所の外のファイル（本店の作業場所など）を書き換える必要が出た → 書き換えずに `BLOCKED:`

## 6. 提出
1. commit の文は `fix(i18n): ログインとPayPalの画面に残る英語の HTTP 表示を辞書の言葉にする`（§4-3 で作る）。末尾の名前の行は付けない。§4 の確かめのあとに直したときは、同じ文で commit を足してよい（`--amend` と force push はしない）
2. `git push -u origin release/english-literal-last-two`
3. Draft の PR を作る: `gh pr create --draft --base main --head release/english-literal-last-two --title "<commit の文と同じ>" --body-file <作業場所の外の本文ファイル>`。本文は `.github/pull_request_template.md` を写して埋める。`### 標準ワークフロー確認` の節に、このカードと design.md §11 の場所を書く
4. PR の URL を報告に書く。un-draft・マージ・GO 記録はしない（Opus が行う）
5. 終わった時は最後の行に `DONE`、止まった時は `BLOCKED:` か `NEEDS_DECISION:` と理由を書く

## 7. 検証
| 基準 | 検証方法 |
|---|---|
| 2か所に英語の直書きが残っていない | §4-4 の grep が0行（origin/main では2行） |
| 状態番号が文に残る | §4-2 の試験が GitHub の確かめ（§4-7）で合格 |
| 識別子の message は変わらない | §4-2 の試験が GitHub の確かめ（§4-7）で合格 |
| ja と en のキーがそろう | §4-6 が exit 0 |
| 触る範囲の外を変えていない | §4-9 の一覧が5ファイルだけ |
| 差し替えのある試験6ファイルが壊れない | §4-7 の GitHub の確かめ「Frontend unit tests（内部）」が pass |

END OF CARD
