# Opus 審査記録 — inventory-collapse-same-item

## 設計審査

- 第1回〜第7回の経緯と指摘1〜31は design.md §12 に記録した。第7回（HEAD 5eb633994）で APPROVE。
- 同一AIの系統による審査であり、独立した第二者レビューとは称さない。

## 便1 実装の確かめ（2026-12-28・Opus）

- 実装: クラウド Sonnet（cse_01HHUUpSCaib2SuihfmHx5jA）が da79f3601 を push。
- Opus が `git diff 13e8209da..da79f3601` を全文読み、card-bin1.md と照らした。
  - 移行 20261228_150000: 列2つ・CHECK・索引を仮の名前で5列に作る → 古い索引を消す → 元の名前に改名。既に5列なら仮の索引を片付けて飛ばす。値は書き換えない。指摘1どおり。
  - 戻しの移行 20261228_150001: 手動のみ。値の入った行がある部屋で止まる。run_all_migrations.sh には注記だけで実行の行は無い。
  - 単位の `""`・空白は None（指摘29）。`_UPDATABLE` に2列（指摘30）。取り込みの並べ順は `unit or ""`・`bundle_size or 0`（指摘31）。
  - 状態の照合は商品×状態の一覧を見る（指摘27）。古い CSV は同じ商品・状態が2行以上なら unit_column_required（指摘15）。
  - 画面は金型の Select・TextField を使い、文字は t() 経由。ja/en のキーは 6330 件で一致（main 取り込み後に数えた）。
- カードからのずれ（実装役の自己申告）: 試験の追記1回を `cat >>` で行った。出来上がった中身はカード §3-5 の試験で、結果への影響は無い。
- 実装役の試験（クラウドでの報告。Opus は手元で流していない）: 裏側 PG 試験 52 passed / 0 skipped（`--no-cov`、カバレッジの関所は CI で見る）、tsc 0、check:all 0（警告58）、vitest 300 passed。
- main 取り込み（Opus・563dfe037）: scripts/run_all_migrations.sh の末尾がぶつかった。main の 20261228_100000 を先、この便の 20261228_150000 を後（時刻順）に両方残した。ADR 索引は作り直して差分なし。
