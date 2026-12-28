# 実装カード 便3: 背景・影・文字57か所と、見た目が同じ11か所

- 親: `docs/handoff/undefined-css-vars/design.md`（正）・対応表 `docs/handoff/undefined-css-vars/mapping.md` の「便3」の節
- 状態: PO 実装承認済み（2026-12-28）。便2が本番に出た後に始める。担当はクラウドの Sonnet。PR・審査・マージ・本番は Opus が行う。
- 読んだ節: docs/handoff/design-partner-card-ops/guards/00-common.md・guards/03-file.md・guards/04-worktree.md・guards/10-executor.md。
- 最初に「受領確認: 未定義CSS変数 便3」と報告する。
- 1便1目的。この便の行だけを直す。

## 触るファイル

- 対応表の「便3」の節にあるファイル
- `frontend/src/tokens.css`（`--font-mono` の登録だけ）
- `frontend/scripts/undefined-css-vars-baseline.json`

これ以外は触らない。`.github/`・`migrations/`・`backend/` は触らない。

## やること

1. 対応表の便3の68行を、変更前 → 変更後のとおり直す（`--font-mono` の2行は文を変えない）。
2. `frontend/src/tokens.css` の `--font-weight-bold` の行の後に、空行、見出しのコメント `/* ---- Typography: font-family ---- */`、`--font-mono: monospace;` を足す。行の右にコメント「等幅の文字。規則の文や番号に使う」を付ける。
3. 固定一覧の数を下げる。0 になった行は消す。足さない。残りは見本・試験20と、代わりの値が効いている6の合計26。
4. 追加（2026-12-28 便2の審査の指摘）: 解析ダッシュボードのタブの下の線を1本にする。期間の選択欄を共通タブ Tabs の end へ移し、外側の箱の線と並べ方の指定を消す。

## 確かめること（出力を全部報告に貼る）

1. `frontend` で `npm ci` の後に `npm run check:undefined-css-vars` が緑で、合計が 26。
2. `npm run check:all` と `npx tsc --noEmit` が緑。
3. `git diff --stat origin/main -- frontend` のファイルが「触るファイル」だけ。

## 想定される分岐

便1のカード `docs/handoff/undefined-css-vars/card-bin1.md` の同じ節と同じ。合計の数は 26 と読み替える。

## 提出

commit の文は `fix: 背景・影・文字の指定を正本の名前へ直す`。末尾に `Co-Authored-By: Claude Sonnet 5.6 <noreply@anthropic.com>`。枝を GitHub へ送って終わる。PR は作らない。
停止した時は、最後の行に `BLOCKED:` か `NEEDS_DECISION:` と理由を書いて報告する。終わった時は `DONE` と書く。

END OF CARD
