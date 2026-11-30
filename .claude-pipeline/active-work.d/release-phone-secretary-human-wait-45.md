branch: release/phone-secretary-human-wait-45

| ブランチ名 | 担当機能エリア | 開始日時 | 状態 | PR# | main | 備考 |
|-----------|--------------|---------|------|-----|------|------|
| release/phone-secretary-human-wait-45 | 電話秘書の受付（phone-secretary-mcp）の SECRETARY_HUMAN_WAIT を60→45に下げる（ADR-1094）。本番経路の実測（2026-11-30夜）で、脳（Claude のコネクタ）側の通信の待ちが60秒より短く、人が押さないとき受付の正直な答えより先にAI側が時間切れになることが判明したため | 2026-11-30 19:40 | IN_PROGRESS | - | main | base=origin/main。設計担当（Claude Opus）が本番経路で実測（tap_text×2回・端末記録19:27:38/19:29:49-19:29:54・通信の時間切れを確認）。値の置き場は変えない（正本はdocker-compose.phone-secretary.ymlの1か所のまま）。受付のコード（非公開リポジトリ側）・端末アプリは触らない |
