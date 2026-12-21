# 設計審査の記録 — Discord メニューの3点の直し

同じ AI（Claude Opus）の別の実行による審査。独立した第二者の審査ではない。

## 1回目（2026-12-22 05:44〜05:46 JST・クラウド・claude-opus-5-5）

- 対象: `origin/release/discord-menu-cleanup` db7b257 の design.md 第1版・recon.md
- 結果: VERDICT: REVISE（必須3件・軽微4件）。file:line は全部実物と一致。

| # | 重さ | 指摘 | 第2版での直し |
|---|---|---|---|
| 1 | 必須 | `DiscordConfigPage.test.tsx:94` の See how のリンクの確かめが残り、赤になる | §2 に「:94 を消し、リンクが出ない確かめに置き換える」を書いた |
| 2 | 必須 | `notifications.manage` はあるが `tenant.profile.*` が無い役職は送り先を管理できなくなる | 本番の全テナントの役職を数え、当たる役職は0件と確かめた（危ないところの表）。ロール画面の注記 `roles.noteEditOnly` の文を直す |
| 3 | 必須 | 権限の無い人でも `/notification-channels` を読みに行く（フックの順） | 外側の部品で権限を見て、読み込みは中身の部品に置く。試験 (a) に「読みに行かない」を足した |
| 4 | 軽微 | 約束書きの作り直しに `ENVIRONMENT=test` が抜け | §2 の手順に足した |
| 5 | 軽微 | `FormActionButtonMigration.test.tsx:17,79` の権限の形・`batch3dPages.test.tsx:44` のコメント | §4 の試験に書き方を足した |
| 6 | 軽微 | 回る印の試験の置き場所が無い | 試験 (d) を足した |
| 7 | 軽微 | K2 の「js に URL が0件」は前から0件で検証にならない | K2 を API の試験・本番の約束書き・`See how` の0件に替えた |

## 2回目（2026-12-22 05:49〜05:51 JST・クラウド・claude-opus-5-5）

- 対象: 85c6c4bfe の design.md 第2版
- 結果: VERDICT: APPROVE on 85c6c4bfe3210dae40711808a8a52047ce5d1323。1回目の7件は全部直った。新しい誤りは無し。
- 軽微1件: 逆向きの広がり（`notifications.view` と `tenant.profile.view` はあるが `notifications.manage` が無い役職に、移した後は送り先の URL が見える）の件数が無い。
- 設計者の対応（第2.1版）: 本番の数え（`/tmp/CC報告ファイル/role-perm-gap.txt`）でテナント001「点検用（見るだけ）」の1件が当たる。URL は Discord へ書き込める鍵と同じなので、部品を出す条件を前のメニューと同じ `notifications.manage` に狭めた。見える人は前と同じになる。条件を狭める直しのため3回目の設計審査は行わず、マージ前のコード審査で実装と照らす。
