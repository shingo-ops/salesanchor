# 実装カード 便2: 線31か所

- 親: `docs/handoff/undefined-css-vars/design.md`（正）・対応表 `docs/handoff/undefined-css-vars/mapping.md` の「便2」の節
- 状態: PO 実装承認済み（2026-12-28）。便1が本番に出た後に始める。担当はクラウドの Sonnet。PR・審査・マージ・本番は Opus が行う。
- 読んだ節: docs/handoff/design-partner-card-ops/guards/00-common.md・guards/03-file.md・guards/04-worktree.md・guards/10-executor.md。
- 最初に「受領確認: 未定義CSS変数 便2」と報告する。
- 1便1目的。この便の行だけを直す。

## 触るファイル

- 対応表の「便2」の節にあるファイル
- `frontend/scripts/undefined-css-vars-baseline.json`

これ以外は触らない。`.github/`・`migrations/`・`backend/`・ほかの便の行は触らない。

## やること

1. 対応表の便2の31行を、変更前 → 変更後のとおり直す。
2. 固定一覧の数を下げる。0 になった行は消す。足さない。

## 確かめること（出力を全部報告に貼る）

1. `frontend` で `npm ci` の後に `npm run check:undefined-css-vars` が緑で、合計が 102。
2. `npm run check:all` と `npx tsc --noEmit` が緑。
3. `git diff --stat origin/main -- frontend` のファイルが「触るファイル」だけ。

## 想定される分岐

便1のカード `docs/handoff/undefined-css-vars/card-bin1.md` の同じ節と同じ。合計の数は 102 と読み替える。

## 提出

commit の文は `fix: 線の色を正本の名前へ直す`。末尾に `Co-Authored-By: Claude Sonnet 5.6 <noreply@anthropic.com>`。枝を GitHub へ送って終わる。PR は作らない。
停止した時は、最後の行に `BLOCKED:` か `NEEDS_DECISION:` と理由を書いて報告する。終わった時は `DONE` と書く。

END OF CARD
