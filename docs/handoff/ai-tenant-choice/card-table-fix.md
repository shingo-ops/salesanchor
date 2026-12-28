---
mode: handoff
---
# 実装カード: 解析の行を消し、表の余白を直す

親: [design.md](./design.md)「追補（2026-12-28）」

- 状態: カード作成済み（2026-12-28 Opus）。
- PO の承認: 2026-12-28「在庫の解析…個々で表示しなくていいから削除」「左詰めで表示していて見栄えが悪い」と、本番反映まで完走する指示。
- 担当: クラウドの Sonnet（実装）。PR と本番は Opus。
- 区分: C（DB・守るファイル・CI 設定に触らない）。
- 読んだ節（docs/handoff/design-partner-card-ops/guards/）: 02-db.md・03-file.md・04-worktree.md・05-pr.md（2026-12-28）。

## 1. 触るファイル（これ以外は触らない）

| ファイル | 何をする |
|---|---|
| `backend/app/routers/ai_accounts.py` | 設計の追補「直し方」1。冒頭の説明に解析の語があれば合わせる |
| `backend/tests/test_ai_uses_pg.py` | 行の数の試験2つを3行と1行に変え、答えの全部に `line_extraction` が無いことを足す。`line_extraction` への PUT が断られる試験は残す |
| `backend/tests/test_ai_credentials_pg.py` | 行の並びの期待から解析の1行を消すだけ（2026-12-28 に Opus が追加。§8） |
| `frontend/src/pages/integrations/AiUsesSection.tsx` | 「直し方」2 |
| `frontend/src/pages/integrations/AiAccountsPage.tsx` | 「直し方」3 |
| `frontend/src/pages/integrations/AiAccountsPage.test.tsx` | 3行の試験に直す。古いサーバーが解析の行を返しても、その行を出さず落ちない試験を足す |
| `frontend/src/pages/integrations/AiAccountsChatgpt.test.tsx` | 枠の探し方の1行だけ（2026-12-28 に Opus が追加。§7） |
| `frontend/src/components.css` | 「直し方」4。2か所の選び方だけ。中の値は変えない |
| `frontend/src/locales/ja.json`・`frontend/src/locales/en.json` | 「直し方」5 |
| `frontend/api-contract/openapi.json`・`frontend/src/api/generated/schema.d.ts` | 道具で作り直す。手で書かない。生成物が git の対象でなければ commit しない |
| `frontend/tests-e2e/visual-language/ai-accounts-table.spec.ts` | 新しく作る。T3・T4・T5 |

触らないもの: `migrations/`・`.github/`・`backend/app/ops/`・`frontend/playwright.config.ts`・解析の動き・運営の画面・金型の部品（`DataTable`・`SectionCard`・`Card`・`Stack`）。

## 2. 作り方の決まり

- 金型は `SectionCard`・`Card`・`Stack`・`DataTable` をそのまま使う。新しい CSS・色や寸法の直書き・style 属性を足さない。
- `SectionCard` の見出しは `title` に渡し、元の `<h3>` は消す。枠の中の文・ボタン・窓の動きは変えない。
- 除く判定は `USE_TEXT` にキーがあるかで書く。`line_extraction` の名前を画面のコードに書かない。変更の窓を開く側も、除いた後の行だけを使う。
- 型の外の値を試験で渡す時は、試験の中だけで型を合わせる。
- 画面の試験は `frontend/tests-e2e/visual-language/app-update-notice.spec.ts` と `inbox-helpers.ts` の作り（仮のログインと仮の答え）に合わせる。画面の場所は `/management-center/integrations/ai`。
- T3 の 16px は、`getComputedStyle` で全部の見出しと全部のセルの左右を読む。右寄せは「変更」の見出しとセルの `textAlign` を読む。390px ではこの確かめの代わりに T4 を確かめる。
- T5 は、開いた画面に `<div class="card">` を2つ差し込む。1つは `comp-table__table` の表、もう1つは印の無い表。左右の余白が 16px と 0px であることを読む。

## 3. 手順

1. `bash scripts/new-worktree.sh release/ai-uses-table-fix` で場所を作り、その中で `git switch -C release/ai-uses-table-fix origin/release/ai-uses-table-fix` を流す。clone したままの場所で commit しない。
2. `./scripts/dev/executor-preflight.sh` を流す。GitHub の API と gh の名義だけで落ちる時は、報告に書いて続ける。
3. 試験を先に直し・足し、直す前のコードで落ちることを見てから作る。
4. 流す物: `backend/tests/test_ai_uses_pg.py`（使い捨ての PostgreSQL 16。1ファイルずつ）、契約の作り直し（`cd backend && ENVIRONMENT=test python -m tools.export_openapi ../frontend/api-contract/openapi.json`、続けて `cd frontend && npm run generate:api-types`）、`npx vitest run src/pages/integrations`、`npx tsc --noEmit -p .`、`npm run check:all`、`npx playwright test ai-accounts-table --project=vl-mobile-390 --project=vl-tablet-768 --project=vl-desktop-1280`。
5. ブラウザが入らず最後の1つが流せない時は、理由の文を報告に書く。流せた時は、直す前の `components.css` と `className="card"` に一時的に戻すと T3 と T5 が落ちることも見て、元に戻す。
6. commit して、この枝だけに送る。PR は作らない。

## 4. 守ること

- 続行してよい: 行番号のずれ、名前の付け方など、設計の意味が変わらないこと。違えた所は報告に書く。
- 止まって聞く: 設計と実物が食い違い、動きの意味が変わる時。§1 に無いファイルを触る必要が出た時は、名前と理由を書いて `NEEDS_DECISION:` で止まる。
- 今ある確かめを消さない・弱めない。本番と本番の DB に触らない。
- 見張りに止められたら、別の方法で通さず `BLOCKED:` で停止し、理由を報告に書く。ただし、止めた文が正しい書き方を示していれば、その書き方で1回だけやり直してよい。

## 5. 受入条件

| 基準 | 検証方法 | 担当 |
|---|---|---|
| T1〜T6 | 設計の追補の表のとおり。試験の名前と結果の行を報告に書く | Sonnet |
| 差分が §1 の範囲だけ | `git diff --stat` を読む | Opus |

## 6. 報告

- 受領確認: 最初に「カードを受領」と出す。
- 送った先頭の SHA（40文字）、`git diff --stat` の生出力、試験ごとの合格・不合格・飛ばした数、設計と違えた所、していないことを全文で書く。
- 状態は `DONE` か `BLOCKED:` か `NEEDS_DECISION:` のどれか1つ。最後の行は「報告おわり」。

## 7. 続き（2026-12-28 の1回目が途中で終わったため）

1回目の成果は `3e0aedcfd`。§1 の範囲の変更は入っている。設計役が範囲に `AiAccountsChatgpt.test.tsx` を入れ忘れていた。

1. `AiAccountsChatgpt.test.tsx` の `const card = ...` の1行を、`const card = () => screen.getByRole("region", { name: "aiAccounts.chatgptTitle" });` に替える。理由: `SectionCard` は `section` の札でなく `role="region"` の枠を出す。ほかの行と、試験の数・確かめる中身は変えない。
2. §3 の手順4を全部流し直す。`npm run check:all` は1回目に流していないので必ず流す。
3. ブラウザの試験は、1回目と同じ一時の設定（入っているブラウザの場所を指す物）で流してよい。一時の設定は commit しない。使い終わったら `mv` で作業場所の外へ移す。
4. 再帰と強制を合わせた消し方の命令は使わない。試験の出力は git の対象外なので、残したままでよい。
5. 本線は取り込み済み。クラウドで取り込み直さない。

## 8. 続き（2026-12-28 の GitHub の自動確認で1件落ちたため）

`test_ai_credentials_pg.py` の `test_api_register_read_test_delete` が、消した解析の行をまだ期待していた。設計役の範囲の入れ忘れ。GitHub の結果は 10966 件合格・1件不合格。
同じ見落としが無いかを、解析の用途名で試験の全部を探して確かめた。この画面の答えを見る試験は、ほかに残っていない。

1. `backend/tests/test_ai_credentials_pg.py` の 685 行目 `("line_extraction", False, "shared"),` の1行を消す。ほかの行と、試験の数・確かめる中身は変えない。
2. 使い捨ての PostgreSQL 16 で `backend/tests/test_ai_credentials_pg.py` と `backend/tests/test_ai_uses_pg.py` を1ファイルずつ流す。1ファイルだけだと全体の網羅率の行が不合格になるので、`--no-cov` を付ける。
3. 画面のファイルは変えない。画面の試験の流し直しは要らない（GitHub で合格済み）。
4. 本線は取り込み済み。クラウドで取り込み直さない。

END OF CARD
