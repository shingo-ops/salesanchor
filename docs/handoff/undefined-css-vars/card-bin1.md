# 実装カード 便1: 知らせの色・読みやすさ12か所と、未定義の名前を止める検査

- 親: `docs/handoff/undefined-css-vars/design.md`（正）・対応表 `docs/handoff/undefined-css-vars/mapping.md` の「便1」の節
- 状態: PO 実装承認済み（2026-12-28）。担当はクラウドの Sonnet。PR・審査・マージ・本番は Opus が行う。
- 読んだ節: docs/handoff/design-partner-card-ops/guards/00-common.md・guards/03-file.md・guards/04-worktree.md・guards/10-executor.md。
- 最初に「受領確認: 未定義CSS変数 便1」と報告する。
- 1便1目的。この便の行だけを直す。

## 触るファイル

- 対応表の「便1」の節にあるファイル
- `frontend/scripts/check-undefined-css-vars.js`（新規）
- `frontend/scripts/undefined-css-vars-baseline.json`（新規）
- `frontend/package.json`（`check:undefined-css-vars` を足し、`check:all` の並びの `check:loading-clear` の次に入れる）

これ以外は触らない。`.github/`・`migrations/`・`backend/`・ほかの便の行は触らない。

## やること

1. 対応表の便1の12行を、変更前 → 変更後のとおり直す。
2. 検査を作る。形は `frontend/scripts/check-loading-clear.js` と同じ（自己点検 → 固定一覧との比べ → 日本語の案内）。中身は設計書の「検査の仕様」のとおり。
3. 固定一覧の形は `{ "src/pages/X.css": { "--名前": 数 } }`。道すじは `frontend` から。ファイル名・名前の順に並べる。12か所を直した後の数で作る。
4. 案内の文: 増えた時は「正本（src/index.css・src/tokens.css）にある名前を使う」、減った時は「固定一覧のこの行を下げる。0 なら行を消す」。成功の時は合計の数を出す。

## 確かめること（出力を全部報告に貼る）

1. `frontend` で `npm ci` の後に `npm run check:undefined-css-vars` が緑で、合計が 134。
2. 実演: `frontend/src/pages/schedule.css` の最後に `.x-probe { color: var(--no-such-name); }` を足すと検査が赤（増えた1件）。足した行を Edit で消すと緑に戻る。差分が残らないこと。
3. `npm run check:all` と `npx tsc --noEmit` が緑。
4. `git diff --stat origin/main -- frontend` のファイルが「触るファイル」だけ。

## 想定される分岐

- 行番号がずれている → 同じファイルの中を今の名前で探して直し、報告に書く。
- 対応表の「変更前」の名前がその場所に無い → その行は直さず、場所を報告に書いて続ける。
- 合計が 134 にならない → 数を合わせるために一覧や数え方を作り替えない。`BLOCKED:` で、違う行のファイル名と名前を報告する。
- 今までの検査が赤 → 自分の変更が原因なら1回だけ直す。そうでなければ `NEEDS_DECISION:`。
- 見張りに止められた → 言い換えず `BLOCKED:` で文を貼る。

## 提出

commit の文は `fix: 知らせの文字色と枠を正本の名前へ直し、未定義のCSS変数を止める検査を足す`。末尾に `Co-Authored-By: Claude Sonnet 5.6 <noreply@anthropic.com>`。枝を GitHub へ送って終わる。PR は作らない。
停止した時は、最後の行に `BLOCKED:` か `NEEDS_DECISION:` と理由を書いて報告する。終わった時は `DONE` と書く。

END OF CARD
