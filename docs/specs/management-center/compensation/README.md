# 報酬管理（compensation）— 管理センター子テーマ

> この文書は何か（専門用語なしの1行）:
> オーナー・管理権限を持つスタッフが、全スタッフの報酬（時給・件数単価・インセンティブ）を組み合わせて設定する画面の正本。件数単価は取引フロー(lead/deal/order)の担当者名一致とステータス変化で自動計算する設計。

親: [../README.md](../README.md)（管理センター）
- あるべき姿（POの言葉のみ・正本）: [ideal-state.md](./ideal-state.md)
- KGIと運用: [kgi.md](./kgi.md)
- 理想の設計図（To-Be）: [to-be.md](./to-be.md)
- ステータス: あるべき姿・KGI・理想設計図（To-Be）確定（PO自筆・2026-07-15）。下の範囲に分けて実装中。
- 今回の範囲（2027-01-01 PO決定）: ロールごとの固定金額とインセンティブ、発送した月の自動計算、支払い状況、還付。設計: [design.md](../../../handoff/compensation-page/design.md)・[recon.md](../../../handoff/compensation-page/recon.md)・ADR-1102
- 後の範囲: 時給、リードと商談の件数単価、人ごとの設定（ロールより人が優先）、返金と返送の入力画面。上の3つの正本は、後の範囲でも生きている。

## 維持の仕組み

- 本テーマのファイル変更はPR＋PO承認のみ。process-artifacts gate が通過を管理。
- ideal-state.md はPOの言葉のみで構成し、Planner・Generatorは書き換えない。
