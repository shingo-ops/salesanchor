branch: release/phone-secretary-human-wait

| ブランチ名 | 担当機能エリア | 開始日時 | 状態 | PR# | main | 備考 |
|-----------|--------------|---------|------|-----|------|------|
| release/phone-secretary-human-wait | 電話秘書の受付（phone-secretary-mcp）の起こし方に SECRETARY_HUMAN_WAIT を渡す（ADR-1094）。本番で未設定のため「人の許可が要る道具」（tap_text・read_sms_full・send_sms）が一度も動けていなかった配備の抜けを直す | 2026-11-30 16:10 | IN_PROGRESS | 5881 | main | base=origin/main。本番実測（2026-11-30 15:32）で tap_text が SECRETARY_HUMAN_WAIT 未設定エラーを返すことを確認済み。受付のコード（非公開リポジトリ側）は触らない。docker-compose.phone-secretary.yml の environment に60秒を追加するだけ |
