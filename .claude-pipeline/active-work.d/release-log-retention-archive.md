branch: release/log-retention-archive

| ブランチ名 | 担当機能エリア | 開始日時 | 状態 | PR# | main | 備考 |
|-----------|--------------|---------|------|-----|------|------|
| release/log-retention-archive | 記録（Loki）の保管を 90 日にし、鍵・パスワードを伏せ、90 日より古い記録を PO の公開鍵で暗号化して prod2 の別の置き場へ移す設計（recon・外部事例・design・ADR-1097 Proposed） | 2026-12-28 13:00 | IN_PROGRESS | | | 設計のみ（docs）。実装は設計審査・PO の実装承認・実装カードの後。便3（prod2 の Loki 設定の置き直し・消す API）は PO の同意票が要る |
