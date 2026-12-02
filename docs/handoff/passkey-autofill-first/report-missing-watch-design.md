# パスキーの週報が届かない週を本番の見張りで知らせる（設計 草案）

状態: 設計案作成済み・自己審査済み（§10）・PO 実装承認済み（2026-12-02 チャット「1」）・実装カード card-report-missing-watch.md
親: docs/handoff/passkey-autofill-first/sustain-design.md §5-1・§9（ADR-1013）
現在地の土台: docs/handoff/passkey-autofill-first/recon.md（パスキーの仕事全体の事実）。この便で新たに読んだ事実は §2 に file:line で書く。
対象ADR: ADR-1013（パスキーの週報）・ADR-1012（backend/app/celery_health.py の記録と /metrics の読み取りの土台。段階1 便5）
きっかけ: PO 2026-12-02「2」（Mac が閉じていても確かめられるよう、本番のサーバー側の見張りを考える）

## 1. 目的（PO の言葉で）

- 今: 週報（毎週月曜 09:10 JST）が届かなかったことは、人か Mac の定期実行（毎週月曜 10:00「パスキーの週報 届いたか 毎週月曜」）が読みに行かないと分からない。Mac が閉じている月曜は誰も気づかない。
- 後: 週報が管理者用 Discord に届かなかった週は、Mac が閉じていても、本番の見張りが月曜 10:20 JST ごろまでに Discord（いつもの見張りの部屋）へ1通知らせる。届いた週は何も鳴らない。

### 成功条件（○×で判定）

| # | 条件 | ○の形 |
|---|---|---|
| K1 | 届いた週は鳴らない | 反映後の最初の月曜（週報が 204 で届いた週）、見張りの部屋に PasskeyWeeklyReportMissing が0通 |
| K2 | 届かない週は鳴る | 本番と同じ式を promtool の試験で「最後に届いた時刻が7日と1時間より前」にすると鳴る（CI 必須で緑）。本番では止めて試さない（§8） |
| K3 | 一度も届いていない間は鳴らない | 同じ試験で時刻が 0 のとき鳴らない（反映直後の誤報 0 件） |
| K4 | 届いた時刻が本番で読める | 反映後の最初の月曜 09:10 の後、Prometheus で `salesanchor_scheduled_report_last_delivered_timestamp_seconds{report="passkey_weekly"}` が 0 より大きく、09:10 JST の前後1分に入る |
| K5 | 週報そのものは変わらない | 反映後の最初の月曜の Discord の1通が、今の形（card-sustain-a.md の build_message）と1字も違わない |

## 2. 現在地（観測事実・2026-12-02 origin/main 572cfc943 の作業場所で読んだ）

- 週報の送り方: `backend/app/tasks/passkey_weekly_report.py:116-126` の `_post_discord` は、送れても送れなくても何も返さない。Webhook が空なら警告を出して黙って戻る（:118-119）。Discord が 400 以上なら警告だけ（:124-125）。
- 本番の初回: 2026-11-30 09:10:00 JST に送信 204・係 succeeded（Loki の生出力 /tmp/CC報告ファイル/reserve-checks/loki-passkey-20261130-clean.txt）。
- 今ある「来ない」の見張り:
  - `monitoring/prometheus/alert_rules.yml` の CeleryHeartbeatStale は beat か worker が全部止まったときだけ鳴る。週報の係だけが動かない場合（予定の消し忘れ・Webhook の空・Discord の拒否）は鳴らない。
  - CeleryTaskFailuresHigh は同じ係の失敗が1時間に3回以上で鳴る。週1回の係の1回の失敗では鳴らない。
- 前例の形（そのまま写す）: 運用の受け箱の「最後に読めた時刻」
  - 書く: `backend/app/services/ops_mail_notifier.py:189` が Redis に時刻を書く。
  - 出す: `backend/app/metrics.py:67`（Gauge）・:107（読み出し）・:186（/metrics で毎回更新）。
  - 鳴らす: `monitoring/prometheus/alert_rules.yml:455` OpsMailPollStale は `(time() - 時刻) > 閾値 and 時刻 > 0`（0 の間は鳴らない）。
  - 試験: `monitoring/prometheus/tests/alert_rules_test.yml:1011`（鳴る）・:1030（0 のとき鳴らない）。
  - 手順書: `docs/runbooks/alerts.md:364`。閾値の台帳: `monitoring/tokens.yml:105`。
- 時刻の置き場: `backend/app/celery_health.py:22-62`。worker が broker の Redis に書き、/metrics が読む（heartbeat と同じ道）。Redis は `docker-compose.yml:486` で appendonly yes（入れ直しても残る）。
- 監視の設定の置き方: prod2 の監視設定は合流しても自動で届かない。`monitoring/scripts/check_config_drift.sh:19` が alert_rules.yml のずれを毎日数える（sustain-design §5-4 と同じ）。

## 3. 選んだ案

週報が Discord に届いた（2xx）ときだけ、その時刻を Redis に書く。/metrics がそれを出し、Prometheus が「7日と1時間より古い」で鳴らす。

### 3-1. 変更（実装カードで行番号と前後のコードまで書く）

| ファイル | 変更 |
|---|---|
| backend/app/celery_health.py | `REPORT_DELIVERED_KEY = "ai_ops:report_delivered_ts"`（Redis の hash）を足す。`record_report_delivered(name)`（hset name 今の時刻。失敗はログのみ）と `read_reports_delivered()`（hgetall・READ_TIMEOUT_SEC で打ち切り・読めなければ None）を足す。`read_celery_health` は変えない |
| backend/app/tasks/passkey_weekly_report.py | `_post_discord` が「送れた（2xx）」を bool で返す。`_run_report` の普通の1通（:142）が送れたときだけ `record_report_delivered("passkey_weekly")`。「数えられなかった」の1通（:139）では書かない（届かない扱いのまま鳴らす） |
| backend/app/metrics.py | Gauge `salesanchor_scheduled_report_last_delivered_timestamp_seconds`（ラベル report）を足す。/metrics の中で ops_mail と同じく try で読み、読めなければ何もしない（前の値のまま。0 にしない＝誤報を出さない） |
| monitoring/prometheus/alert_rules.yml | 群 `scheduled_report_alerts` に `PasskeyWeeklyReportMissing`: `(time() - salesanchor_scheduled_report_last_delivered_timestamp_seconds{job="backend",report="passkey_weekly"}) > 608400 and salesanchor_scheduled_report_last_delivered_timestamp_seconds{job="backend",report="passkey_weekly"} > 0`・for 10m・severity warning・tier ticket・runbook_url `#passkeyweeklyreportmissing` |
| monitoring/prometheus/tests/alert_rules_test.yml | 鳴る（時刻を 1 にして 7日1時間＋10分後に鳴る）・鳴らない（0 のまま・7日以内）の2件 |
| monitoring/tokens.yml | `passkey_weekly_report_stale_sec: 608400  # PasskeyWeeklyReportMissing（7日＋1時間）` |
| docs/runbooks/alerts.md | `## PasskeyWeeklyReportMissing` を OpsMailPollStale の節の形（札・何が起きているか・影響・最初に見るもの・直し方・止め方）で足す |
| 試験 backend/tests/test_celery_health.py・test_passkey_weekly_report.py・test_metrics.py | 時刻を書く／2xx 以外では書かない／「数えられなかった」では書かない／Webhook が空では書かない／/metrics にラベル付きで出る |

閾値 608400 秒の理由: 週報は月曜 09:10 に1回。次の月曜 09:10 から1時間待って届いていなければ鳴る（10:10）。for 10m を足して 10:20 ごろに知らせる。Celery の遅れや入れ直しで数分ずれても誤報にならない幅。

### 3-2. 触らないもの

- 週報の文・区切り・数え方・送り先（K5）。
- migrations・.env・secrets・Loki の規則・Alertmanager の送り先。新しい通知の道を作らない。
- ほかの定期の報告（会社の分け方の毎日点検・バルク週次・解析の送り直し週次）。ラベル report で後から同じ形で足せるようにするだけ（§9）。

## 4. 比べた案

| 案 | 中身 | 選ばなかった理由 |
|---|---|---|
| A Loki の規則で「8日に1回も succeeded が無い」 | 製品コードを変えずに alerts.yml に1本 | 本番で同じ式を1回流して測った（/tmp/CC報告ファイル/reserve-checks/loki-cost-8d.txt）: 1回 3〜9秒・0.28〜0.53GB を読む。Loki の規則は既定で1分ごとに回るので、1日に 400〜760GB を読む計算になり prod2 に重い。さらに succeeded は「送れた」の証拠にならない（Webhook が空でも succeeded になる: :118-119） |
| B Mac の定期実行だけ（今） | 登録済み | Mac が閉じていると動かない（PO の問いそのもの） |
| C 外の死活監視（決まった時刻に合図が来なければ鳴らす会社） | 係が送ったら外へ合図 | 費用が増える・新しい鍵が要る・データの外出し（sustain-design §6 と同じ理由） |
| D 選んだ案 | 前例 OpsMailPollStale と同じ形 | 読むのは Redis の1キー。重さはほぼ 0。「Discord が受け取った」ときだけ時刻が進む |

## 5. 弊害と対処

| 弊害 | 対処 |
|---|---|
| Redis の中身が消えると時刻が 0 になり、次に届くまで見張りが休む（鳴らない側に倒れる） | appendonly yes で入れ直しでは消えない（docker-compose.yml:486）。消えても次の月曜に届けば戻る。Mac の定期実行（毎週月曜 10:00）は残すので二重になる |
| Redis は allkeys-lru（容量が足りないと古いキーから消す）なので、このキーが消える見込みがある | heartbeat・失敗数と同じ置き場・同じ見込み（前例と同じ扱い）。消えたら上と同じく休むだけで誤報は出ない |
| /metrics が Redis を読めない回は前の値のまま | 0 にしないので誤報は出ない。Redis が長く読めないときは CeleryHeartbeatStale が先に鳴る |
| 月曜が祝日などで週報を止めたい週 | 止めることは今の設計に無い。止めたら鳴るのが正しい。止める週は `amtool silence` で黙らせる（手順書に書く） |

## 6. 戻し方

- 監視: prod2 の alert_rules.yml を控えに戻す（置く前に控えを取る・sustain-design §5-4 と同じ手順）。
- コード: 合流の取り消し PR 1本。DB・設定の変更が無いので戻すのはコードだけ。Redis のキーは残っても害が無い。

## 7. 実装の分け方（1便）

- 便1: §3-1 を1つの PR。migrations・deploy.yml・本番 scripts を含まないので ADR-136 の危険 PR に当たらない。
- 合流後、同じ日のうちに Opus が prod2 へ alert_rules.yml を置く（今の版を控える → main の版を置く → sha256 が main と一致 → Prometheus の rules の数が1本増えた）。置き忘れると毎日の check_config_drift が鳴る。

## 8. 受入条件

| 基準 | 検証方法 |
|---|---|
| K2 届かない週は鳴る | promtool の試験 PasskeyWeeklyReportMissingFiring（時刻 1 のまま 7日1時間10分で鳴る）。.github/workflows/monitoring-check.yml の promtool test が緑 |
| K3 一度も届いていない間は鳴らない | 同じ試験の Quiet（0 のまま・届いてから7日以内）で exp_alerts が空 |
| 2xx のときだけ時刻を書く | backend の試験: 204 で1回書く・500 と例外と Webhook 空では書かない・「数えられなかった」の1通では書かない。CI の pytest 必須で緑 |
| /metrics に出る | backend の試験: Redis に passkey_weekly がある → 出力に `salesanchor_scheduled_report_last_delivered_timestamp_seconds{report="passkey_weekly"}` の行がある |
| 札・手順書・閾値の台帳がそろう | monitoring/scripts/check_alert_rules.py と validate_tokens.py が CI で緑 |
| prod2 に置かれた | prod2 の alert_rules.yml の sha256 が main と一致。Prometheus の /api/v1/rules に PasskeyWeeklyReportMissing がある |
| K4 本番で時刻が読める | 反映後の最初の月曜 09:20 JST に Grafana 経由で Prometheus を読み、値が 0 より大きく 09:10 JST ±1分 |
| K1 届いた週は鳴らない | 同じ月曜 10:30 JST に Alertmanager の発火中一覧と見張りの部屋に PasskeyWeeklyReportMissing が無い |
| K5 週報の文が同じ | 同じ月曜の Discord の1通を読むだけの鍵で読み、build_message の形と照らす |

試験を書くときの注意（実装カードに写す）: 前例の試験は `1x300`（1分おき300点＝5時間）で、7日より短い。この見張りは7日を超えて系列が続かないと値が切れて鳴らないため、`1+0x10200`（1分おき約7日2時間）のように長くし、eval_time は 7d1h11m 以降にする。

本番で「届かない週」をわざと作って試すことはしない（週報を止めると PO の数が1週欠ける）。鳴る側は promtool の試験で確かめる。

## 9. 維持の仕組み（だれが・何で）

守り手: .github/workflows/monitoring-check.yml（promtool 試験・check_alert_rules.py・validate_tokens.py）・backend の pytest（必須 CI）・monitoring/prometheus/alert_rules.yml の PasskeyWeeklyReportMissing（本番の見張り）・monitoring/scripts/check_config_drift.sh（prod2 のずれを毎日数える）

- 壊す変更: backend の試験（CI 必須）・promtool 試験・check_alert_rules.py・validate_tokens.py（monitoring-check.yml）が止める。
- prod2 の置き忘れ・ずれ: check_config_drift.sh が毎日数えて鳴る。
- 本番で止まった: この見張り（PasskeyWeeklyReportMissing）が月曜 10:20 ごろ鳴る。Mac の定期実行（毎週月曜 10:00）は二重の守りとして残す。PO が望めば、見張りが K1・K4 を2週続けて満たした後に Mac の定期実行を止める。
- ほかの定期の報告へ広げるとき: report のラベルに名前を足し、同じ形の規則を1本ずつ足す（別テーマで PO に聞く）。

## 10. 自己審査（Planner と Architect を同じ AI が担った。独立した第三者の審査ではない）

判定: APPROVE（設計として合格）。ただし実装は PO の実装承認が要る。

- 既存の仕組みとの整合: 前例 OpsMailPollStale と同じ形（書く・出す・鳴らす・試験・手順書・閾値の台帳）。新しい置き場・新しい通知の道を作らない。○
- 根拠: 週報の送り方（:116-126）・初回の本番の記録・Loki 案の重さを本番で測った値。○
- 受入条件: K1〜K5 すべて ○× で判定できる。K2・K3 は CI で、K1・K4・K5 は本番の最初の月曜で判定。○
- 実装範囲: §3-1 の9ファイル。migrations・.env・secrets なし。○
- 残る見込み: Redis のキーが消えたときは鳴らない側に倒れる（§5）。Mac の定期実行を残して補う。PO に伝える。
- 未確認: なし（Prometheus の promtool の書き方は既存の試験 :1011・:1030 と同じ形で、新しい書き方を使わない）。

## 11. 外部・過去事例の参照と我々への応用

- 過去事例（この会社）: 「最後に成功した時刻が古くなったら鳴らす」は OpsMailPollStale・CeleryHeartbeatStale・F2CleanupAbsent が既に本番で動いている。応用: 同じ形（Redis に書く→/metrics で出す→時間で鳴らす→promtool 試験）をそのまま使い、新しい置き場・通知の道を作らない。
- 外部事例: 使わない。理由: 上の前例が本番で動いており、外の事例で補う点が無い。

## 12. PO に決めてもらうこと

- この設計で実装に進むか（実装承認）。
