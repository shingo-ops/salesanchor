---
mode: handoff
---
# カード5 — 報酬の画面の余白と見出しを直す

- 枝: `release/compensation-screen-polish`（main から）
- 設計: `docs/handoff/compensation-page/design.md` §2 の条件2・§4-6、ADR-144、ADR-067
- 目的: 本番の画面で見つかった詰まりと言葉のずれを直し、ほかのページと同じ見た目にそろえる
- 状態: PO 実装承認済み（2027-01-01「PRマージ、デプロイまで完走させてくれ。」）
- 担当: クラウドの Sonnet（実装）。PR 作成・審査・マージは Opus

受領確認: 最初に「受領しました」と書き、目的を1行で書く。止められたら停止する。
読む節: docs/handoff/design-partner-card-ops/guards/00-common.md・04-worktree.md・10-executor.md
照合結果: 変更は Read・Edit・Write だけ、push は同じ枝名、画面の文字は t() だけ。どれも入れた。

## 1. 直してよいファイル（これ以外は触らない）

1. `frontend/src/pages/compensation/` の `CompensationPage.tsx`・`MonthlyTab.tsx`・`SettingsTab.tsx`・`CompensationDetailPage.tsx`・`compensation.test.tsx`
2. `frontend/src/locales/ja.json`・`frontend/src/locales/en.json`（`compensation.duty` の削除だけ）
3. `frontend/tests-e2e/compensation.spec.ts`

金型（`components/`）は変えない。新しい CSS は作らない。計算・読み込み・保存の動きは変えない。

## 2. 直し方

1. 余白は金型 `frontend/src/components/Stack.tsx` で付ける。
   - `CompensationPage.tsx`: タブと中身を `Stack gap="4"` で包む。
   - `MonthlyTab.tsx`・`SettingsTab.tsx`: 一番外の空の囲みを `Stack gap="4"` に替える。
   - `MonthlyTab.tsx` の表とカードを包む内側の囲みも `Stack gap="4"` にする。
   - `CompensationDetailPage.tsx`: 読み込み後の中身を `Stack gap="4"` で包む。
   - 二重になる手書きの `margin`・`marginBottom` は消す。
   - `ConfirmModal` は `Stack` の外に置く。
2. カードの中も `Stack gap="3"` で包む。対象は「消費税の還付」と、詳細の月のカード。
3. 詳細の「支払い済みにする」の横の理由は、`ul` と `li` をやめる。
   - ボタンの下に、理由を1件ずつ `p` で縦に並べる（`Stack gap="1"`）。
   - 今は行頭の点がボタンに重なって見える。`data-testid="compensation-blocked"` は残す。
4. 見出し「役」は PO の言葉「ロール」にする。
   - 3か所の `t("compensation.duty")` を、今ある `t("compensation.roleName")` に替える。
   - 使い先が0になった `compensation.duty` を ja と en から消す。関税の別の `duty` は触らない。

## 3. 試験

1. `compensation.spec.ts` に1件足す。幅 1280 と 390 の両方で、次を確かめる。
   - 報酬設定: 6行の表の下端と「消費税の還付」のカードの上端の間が 16px 以上。
   - 詳細: 支払い済みにできない理由が、ボタンと重ならない。返事の見本に理由を1件入れる。
   - どちらの画面も、ページ全体が横にはみ出さない。
2. 既存の試験が古い見出しや `li` を見ていれば、その行だけ直す。

## 4. 受入条件と確かめ方

| 基準 | 検証方法 |
|---|---|
| 表とカードの間に 16px 以上の余白がある | 足した通し試験 |
| 理由の文がボタンに重ならない | 足した通し試験 |
| 幅 390 で横にはみ出さない | 足した通し試験 |
| 見出しが「ロール」 | 画面の試験と本番の目視 |
| 動きが変わらない | 既存の試験がすべて通る |

END OF CARD
