branch: release/log-retention-k4-record

| ブランチ名 | 担当機能エリア | 開始日時 | 状態 | PR# | main | 備考 |
|-----------|--------------|---------|------|-----|------|------|
| release/log-retention-k4-record | ADR-1097 便1b の K4（本番反映後 24 時間の伏せ漏れの数え）の結果を design.md §11 に記し、鍵ではない表の名前の形 3 行を許可一覧（design.md §2-2・monitoring/log-archive/allowlist.tsv）に足す | 2026-12-30 22:10 | DONE | #6068 | | K4 は合格（許可一覧に無い当たり 4 件は全部表の名前・足した後は 0 件）。許可一覧の 3 行と試験の行数（6→9）はクラウドの実装役が 3c0434c26 で直した |
