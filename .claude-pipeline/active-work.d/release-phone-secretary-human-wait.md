branch: release/phone-secretary-human-wait

| ブランチ名 | 担当機能エリア | 開始日時 | 状態 | PR# | main | 備考 |
|-----------|--------------|---------|------|-----|------|------|
| release/phone-secretary-human-wait | 電話秘書の受付（phone-secretary-mcp）の起こし方に SECRETARY_HUMAN_WAIT を渡す（ADR-1094）＋緊急: #5870マージ後の配備で本番の受付が落ちた真因（image: 行が BACKEND_IMAGE のままで本体の完成品で起きていた）を直す | 2026-11-30 16:10 | IN_PROGRESS | 5881 | main | base=origin/main。本番実測（2026-11-30 15:32）で tap_text が SECRETARY_HUMAN_WAIT 未設定エラーを返すことを確認済み。緊急追記（同日）: #5870マージ後の配備（run 46373909804）で本番503を実測（curl 2026-11-30T07:45:51Z）＝真因はdocker-compose.phone-secretary.ymlのimage:行がPHONE_SECRETARY_IMAGEを一度も参照していなかったこと。image:行を${PHONE_SECRETARY_IMAGE:?...}に変更＋deploy.ymlにdocker inspectの歯止めechoを追加。受付のコード（非公開リポジトリ側）は触らない |
