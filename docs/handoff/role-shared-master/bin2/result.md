# 便2（PR #6151）の本番の結果

| 確かめたこと | 結果 | 根拠 |
|---|---|---|
| 合流 | 2027-01-02 17:08 JST・merge commit `cd22baa8ed751060925059afbd6c274b127883be` | `gh pr view 6151` |
| 反映 | success（17:16 JST 終了） | deploy.yml run 53270285550 |
| 反映後の新旧の見比べ（K2・K3） | 決めた違いの外 0件。増えた権限は会社1・3の営業13・CS 6 だけ。人・役割・Discordの件数は全社一致 | `bin2/run.sh compare`（反映直後に再実行） |
| 共通ロール（K1） | 共通7件・権限393。会社だけのロールは会社1と4に1件ずつ。標準から変えた印は0件 | reader鍵の件数（17:17 JST） |
| システム管理者を使える会社（K8） | 会社1と4の2行だけ | `role_allowed_tenants` |
| 招待の番号の付け替え | 1件（会社1・営業・使用済み）。試しと本実行で同じ件数 | `bin2/run.sh invites-dryrun` → `invites-commit` |
| backend の記録（反映後 約5分） | エラー0件・応答は200が66件 | `docker logs --since 15m` |

作業係の `Event loop is closed` 1件は以前からあるもの（`docs/handoff/s1-rls-stage5/design-pool-reset.md` の R4）。
Discord の部屋名の確認の 403 が1件。その処理（`backend/app/services/notice_room_sync.py`）は便2で変えていない。
