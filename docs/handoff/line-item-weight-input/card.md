# 実装カード: 明細の重さを人が入れられるようにする（line-item-weight-input）

受領確認: 読んだ後、返事の1行目に「カード line-item-weight-input を受領」と書く。

読んだ節（docs/handoff/design-partner-card-ops/guards/）: 00-common.md・04-worktree.md・10-executor.md。

- 枝: `release/line-item-weight-input`
- 設計: `docs/handoff/line-item-weight-input/design.md`（先に全部読む）
- 触ってよいファイル: 設計 §6 の9つと、`docs/handoff/line-item-weight-input/report.md`（新規）。これ以外は変えない。

## §1 試験を先に直す

設計の K1〜K7 を試験にする。

- 関数（K4・K5）は `lineItems.test.ts`。`applyWeight` と `rowStatus` を見る。
- 請求書（K1・K2・K3・K5・K7）は `InvoiceCreatePage.test.tsx`。今の「K11/K13」と「K21」の試験を新しい決まりに書き換える。ほかの試験の期待は変えない。
- 見積（K2・K7）は `CommerceSubmitButtonMigration.test.tsx`。今の重さの文字の照合は、欄の値の照合に替える。
- 送料の枠（K6）は `CommerceNavigationButtonMigration.test.tsx`。枠の重さの欄は id が `fedex-weight`。
- 重さの欄の data-testid は今と同じ `invoice-item-weight-N`（N は0から始まる行の番号）で、入力の欄に付ける。

この時点で1回流し、新しい期待が赤になることを記録する。

## §2 直す

設計 §3 の D1〜D9 のとおり。

- 重さの欄の値: 重さが無い時は空の文字、有る時は数のまま。
- 作成を押した後に `rowStatus` が `weightMissing` の時だけ `error` に `lineItems.weightMissing` を出す。それ以外で登録の重さが無い時は `helperText` に `common.unregistered` を出す。
- 文言: `colWeight` は「重さ(kg)」「Weight (kg)」、`weightMissing` は「重さを入れてください」「Enter a weight」。
- 送料の枠は、開いている時だけ描く。
- 使わなくなった読み込み（Badge など）は外す。

## §3 確かめる

frontend の場所で順に流す。

- `npm ci`
- `npm run generate:api-types`
- `npx tsc --noEmit`
- 変えたファイルへの `npx eslint`
- 変えた試験4つの `npx vitest run`
- 最後に `npx vitest run` の全部

## §4 残す

`report.md` に、直す前と後の結果（passed・failed・skipped の数と命令の exit code）を書く。commit は「試験と直し」「報告」の2つ。`release/line-item-weight-input` へ push する。

## 停止する時

- カードに無い判断が要る時は停止し、NEEDS_DECISION で報告する。
- 見張りに止められた時は言い換えず停止し、BLOCKED で原文を報告する。

END OF CARD
