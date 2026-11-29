branch: release/phone-secretary-env-secret

| ブランチ名 | 担当機能エリア | 開始日時 | 状態 | PR# | main | 備考 |
|-----------|--------------|---------|------|-----|------|------|
| release/phone-secretary-env-secret | 電話秘書の受付の鍵（phone-secretary.env）を GitHub の秘密から配備が置く形にする（ADR-1094・VPS の手作業をなくす） | 2026-11-29 21:30 | IN_PROGRESS | | main | base=origin/main。PO 決定「VPS に人が入らない形にする（X案）」。PO の手は GitHub に秘密 SECRETARY_DEVICE_TOKEN を1回登録するだけ |
