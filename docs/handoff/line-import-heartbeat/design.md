# 設計: LINE取込 空白の外部監視（heartbeat）

recon: `docs/handoff/line-import-heartbeat/recon.md`
対象ADR: ADR-069（Uptime Kuma 監視ダッシュボードの有効化。理由は「対象ADR」節）

## なぜ既存の信号では空白を検知できないか

端末の定期点検（`tools/termux-line-import/client.py` の `Outbox.check()`）は、基準時刻より後に新着メッセージが無ければサーバーへ何も送らない設計になっている（`send()` が呼ばれても新着0件なら実際の送信は起きない）。そのためサーバー側に残る既存の信号は次の2つだけで、いずれも「新規の取り込みがあった時刻」しか持たない。

- `public.import_jobs.created_at` — 取り込みジョブが作られた時刻（新規メッセージがあったときだけ作られる）
- `public.line_import_devices.last_used_at` — `used()` が呼ばれた時刻（同じく、実取り込みが起きたときだけ更新される）

深夜にLINEへの投稿が無いのは平常であり、この2つのデータだけでは「静かな夜（端末は生きているが新規が無い）」と「端末が寝ている（省電力などで定期点検自体が止まっている）」が完全に同一の見た目になる。既存データにしきい値を切って監視しても、平常の静かな夜を赤と区別できず誤報が常態化する。したがって、取り込みの有無に関係なく「端末が定期点検を実行している」ことそのものを示す別の合図が必要、というのが2026-11-28のPO決定（「葉書(heartbeat)方式」）の理由である。

## PO決定（2026-11-28）

端末は定期点検のたびに、新規メッセージの有無に関係なく「生きている」合図（葉書）をサーバーへ送る。サーバーはこの合図の鮮度だけを外部監視（Uptime Kuma）に公開し、しきい値を超えて更新が無ければ異常として扱う。

## 状態の表し方（200 / 503）

`monitoring/scripts/register_kuma_monitors.py` が登録する Uptime Kuma の HTTP 監視は、応答コードの200-299だけを「正常」と判定する（本文のキーワード照合やJSON判定は実装されていない）。そのため `GET /api/health/line-import` は状態をHTTPコードそのもので表す。

| 状態 | 意味 | コード |
|---|---|---|
| `unknown` | 合図が一度も記録されていない（`newest_heartbeat()` が `None`） | 200 |
| `ok` | 直近の合図からの経過がしきい値以内 | 200 |
| `stale` | 直近の合図からの経過がしきい値を超えた | 503 |
| `error` | DB参照自体が失敗した | 503 |

`unknown` を200にしているのは意図的な判断である。本PRのサーバー側がデプロイされてから端末側 `tools/termux-line-import/client.py` の更新が実機に配られ合図を送り始めるまでの間、`last_heartbeat_at` は必ず `NULL`（=`unknown`）になる。ここを503にすると、その配布待ちの期間だけ恒常的に赤が出て、後に起きる「本当の異常（staleやerror）」が埋もれてしまう。端末側の更新が実機に入った後、実際に合図が記録されて `ok`(200) になることを人が確認する運用を前提にしている。

返す本文は `last_heartbeat_at` / `gap_minutes` / `threshold_minutes` のみで、顧客データ（取引先名・メッセージ内容など）は一切含めない。既存の `/api/health` が稼働状態を認証なしで公開しているのと同じ水準。

## URLを /api/health 配下に置く理由

`backend/app/middleware/rate_limit.py:38` と `backend/app/middleware/session_guard.py:44` はともに `_SKIP_PATHS = ("/health", "/metrics", "/docs", "/openapi", "/static", "/api/health")` を持ち、`path.startswith(p)` で判定している（`:87` と `:146`）。監視は5分間隔で叩くだけだが、将来間隔を詰めても `/api/health` 配下であればこの2つの保護（レート制限・セッションハイジャック検知）に当たらない。別名（例: `/api/line-import-health`）にすると `_SKIP_PATHS` のどの接頭辞にも一致せず、この保護が外れて監視自体が制限に引っかかる可能性がある。そのため新規ルーターは `/api/health` プレフィクスに相乗りさせた（`backend/app/main.py` でのルーター登録もこのプレフィクス配下）。

## しきい値の根拠

端末の定期点検は `termux-job-scheduler` の job 4201・周期 900000ms（15分）で動く（既に確認済みの事実）。サーバー側のしきい値は環境変数 `LINE_IMPORT_HEARTBEAT_STALE_MINUTES`、既定120分。15分周期に対して8回分の猶予を持たせた値であり、Android の省電力（Doze/App Standby）による遅延・間引きが起きても（ADR-1090で記録されている通り、間引きは起こりうる前提として扱う対象）誤報にならないようにするための余裕である。環境変数が空・非数値・0以下の場合は既定にフォールバックする（`backend/app/routers/health_line_import.py:_stale_minutes()`）。

## heartbeat は expires_at を延ばさない

`line_import_devices.heartbeat()`（`backend/app/services/line_import_devices.py:127-132`）は `last_heartbeat_at` だけを更新し、既存の `used()` のように `expires_at` を更新しない。合図だけで有効期限が延びると「実際の取り込みが90日間無くても端末トークンが失効しない」という別の意味になってしまうため、有効期限は実取り込み（`used()`）に紐づけたままにする設計判断。

## 端末側の合図は best-effort

`Outbox._send_heartbeat()`（`tools/termux-line-import/client.py:517-539`）は合図の送信・記録のどこで失敗しても例外を外へ出さず、通知も出さない。端末通知の廃止自体は2026-11-26のPO判断（`tools/termux-line-import/client.py` の `NOTIFY_ENABLED=False`）であり、本PRはこの方針を変えない。合図はあくまで取り込み本体の補助機能であるため、合図の送受信の失敗を理由に通知を復活させることはしない。

## 対象ADR

- **ADR-069（Uptime Kuma 監視ダッシュボードの有効化）**: 本PRが使う `monitoring/uptime-kuma-monitors.yml` ＋ `monitoring/scripts/register_kuma_monitors.py` によるSSOT登録の仕組みは、ADR-069制定後に既に確立され稼働している既存の仕組みであり（現在のyml には ADR-069本文には無い監視行が既に複数ある）、本PRはこの既存の仕組みに1行追記するだけで、仕組み自体や登録方針を変更しない。よって改訂不要・対象外。
- **ADR-100（取り込み・解析パイプライン）**: 本PRはメッセージの取り込み・解析ロジックそのものには一切触れていない（`heartbeat()` は `UPDATE ... last_heartbeat_at` のみで、既存の取り込みフローのコード・挙動は変更していない）。よって対象外。
- **ADR-1090 / ADR-1092（Android の LINE書き出しアプリ `jp.salesanchor.lineexport` の省電力対応・保守）**: この2つは `tools/line-auto-export-app` というAndroidアプリ（通知を合図にトークを書き出すアプリ）を対象にしている。本PRが変更する `tools/termux-line-import/client.py` は別のツール（書き出されたファイルを受け取ってサーバーへ送るTermux側クライアント）であり、対象のアプリ・責任範囲が異なる。よって対象外。
- 新規にADRを起票する決定（アーキテクチャ上の新方針）は本PRには含まれない。既存の運用監視の仕組み（yml SSOT・ヘルスチェックの応答コード方式）に沿った追加であるため、新規ADRも不要と判断した。

## 受入条件と検証方法

| # | 基準 | 検証方法 |
|---|------|---------|
| 1 | 端末が定期点検ごとに合図を送る（新規0件でも） | `tools/termux-line-import/test_android_import.py::test_check_sends_heartbeat_once` |
| 2 | 合図の送受信失敗でも check() は完走し通知も出さない | `test_check_completes_when_heartbeat_fails` / `test_heartbeat_failure_does_not_notify` |
| 3 | 端末未設定/未許諾なら合図を送らない | `test_check_skips_heartbeat_when_not_enabled` |
| 4 | `POST /heartbeat` は204・no-store・expires_atを延ばさない | `backend/tests/test_line_import_devices.py::test_heartbeat_returns_204_and_records_signal`、`backend/tests/test_line_import_devices_pg.py::test_heartbeat_records_signal_without_extending_expiry` |
| 5 | `GET /api/health/line-import` が unknown/ok/stale/error を正しいHTTPコードで返す | `backend/tests/test_health_line_import.py` 全6ケース |
| 6 | マイグレーションが冪等 | backend/tests/test_line_import_devices_pg.py 内で同じSQLを2回実行して確認 |
| 7 | 監視SSOTに1行追加されている | `monitoring/uptime-kuma-monitors.yml` の diff を目視確認（登録実行自体は運用操作で本PR外） |

## 外部・過去事例の参照と我々への応用

- 「状態をHTTPコードだけで表す」は本PR独自の発想ではなく、既存の `/api/health`（`backend/app/routers/health.py`）が同じ水準（認証なし・本文は最小限）で稼働している前提を踏襲しただけである。本PRが使う `monitoring/uptime-kuma-monitors.yml` ＋ `monitoring/scripts/register_kuma_monitors.py` によるSSOT登録の仕組みも新規実装ではなく、ADR-069以降に確立済みの既存の仕組みに1行足すだけ。
- 端末側のbest-effort・例外を外に出さない作りは、同ファイル内の既存コード（`check()` 内の既存の `_check_stall()` / `_check_no_import()` と同じ「失敗しても点検全体を止めない」作法）をそのまま踏襲している。

## 維持の仕組み

- 守り手: `backend/tests/test_health_line_import.py`（鮮度判定のCI回帰テスト）、`backend/tests/test_line_import_devices.py` / `backend/tests/test_line_import_devices_pg.py`（合図の記録・expires_at非更新のCI回帰テスト）、`tools/termux-line-import/test_android_import.py`（端末側の合図送信・best-effort動作のCI回帰テスト）
- しきい値 `LINE_IMPORT_HEARTBEAT_STALE_MINUTES` は環境変数のため、実運用で誤報が出た場合もコード変更なしで調整できる。

## 残作業（本PRの範囲外）

- 端末側 `tools/termux-line-import/client.py` の更新を実機（Termux）へ配布すること（本PRはリポジトリのコード変更のみ。実機への反映は別途の運用作業）
- `monitoring/scripts/register_kuma_monitors.py --apply` を本番 Uptime Kuma に対して実行し、「LINE取込 端末の合図」監視を実際に登録すること
- 実機配布後、`GET /api/health/line-import` が `unknown` から `ok` に変わることを人が確認すること
