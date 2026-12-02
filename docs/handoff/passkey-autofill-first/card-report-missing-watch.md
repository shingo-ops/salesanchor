# 実装カード: パスキーの週報が届かない週を本番の見張りで知らせる（便1）

設計: docs/handoff/passkey-autofill-first/report-missing-watch-design.md（§3-1・§8）
PO の実装承認: 2026-12-02 チャットで「1」（作り始める）
担当: クラウドの Sonnet（この便では本番のサーバー・DB に触れない）。本番への配置は Opus が行う（§8）。
起点: 枝 release/passkey-report-missing-watch（origin に push 済み。設計とこのカードが入っている）

## 1. 作業場所（必ずこの順）

1. 写しの最上位で `git fetch origin`
2. `bash scripts/new-worktree.sh release/passkey-report-missing-watch`（クラウドでは `--claude` を付けない）。出力はパイプに通さない。最後に「Input must be provided」と出て終了コードが 1 でも、作業場所ができていれば進む。出力に出た場所へ `cd` し、以後すべてその中で作業する。clone のまま commit しない。
3. `git merge --no-edit origin/release/passkey-report-missing-watch`（ぶつかれば BLOCKED:）。merge 後に `ls docs/handoff/passkey-autofill-first/card-report-missing-watch.md` が出ること。

## 2. 触るファイル（この9つだけ）

1. backend/app/celery_health.py
2. backend/app/tasks/passkey_weekly_report.py
3. backend/app/metrics.py
4. monitoring/prometheus/alert_rules.yml
5. monitoring/prometheus/tests/alert_rules_test.yml
6. monitoring/tokens.yml
7. docs/runbooks/alerts.md
8. backend/tests/test_passkey_weekly_report.py
9. backend/tests/test_celery_health.py（/metrics の試験もこのファイルに足す。test_metrics.py は触らない）

触らない: migrations・deploy.yml・.env・celery_app.py・週報の文（build_message）と数え方・ほかの見張り。

## 3. 変更（行番号は origin/main e845f3de7 の版）

### 3-1. backend/app/celery_health.py

(a) :61 の `record_task_failure` の終わり（`logger.warning("celery 失敗数の記録に失敗…`の行）の後、:64 `READ_TIMEOUT_SEC` の前に足す:

```python
REPORT_DELIVERED_KEY = "ai_ops:report_delivered_ts"


def record_report_delivered(report_name: str) -> None:
    """定期の報告が Discord に届いた（2xx）ときに呼ぶ。報告の名前ごとに今の時刻（秒）を書く。"""
    try:
        _get_sync().hset(REPORT_DELIVERED_KEY, report_name, str(time.time()))
    except Exception:
        logger.warning("報告の届いた時刻の記録に失敗（処理は継続）: report=%s", report_name, exc_info=True)
```

(b) ファイルの末尾（`read_celery_health` の後）に足す:

```python
async def read_reports_delivered() -> Optional[dict[str, float]]:
    """報告の名前ごとの、最後に Discord に届いた時刻を返す。読めなければ None（見張りの値は前のまま）。"""
    try:
        raw = await asyncio.wait_for(_get_async().hgetall(REPORT_DELIVERED_KEY), READ_TIMEOUT_SEC)
        return {name: float(ts) for name, ts in (raw or {}).items()}
    except Exception:
        logger.warning("報告の届いた時刻の読み取りに失敗", exc_info=True)
        return None
```

`read_celery_health` は変えない。

### 3-2. backend/app/tasks/passkey_weekly_report.py

(a) :21 `from sqlalchemy import text` の後に1行足す（import の並び。ruff の isort に合わせ、第一者の import の塊として空行1つを挟む）:

```python
from app.celery_health import record_report_delivered
```

(b) :26 `_JST = ZoneInfo("Asia/Tokyo")` の後に足す:

```python
REPORT_NAME = "passkey_weekly"  # 見張り PasskeyWeeklyReportMissing のラベル report の値
```

(c) `_post_discord`（:116-126）を次に置き換える（警告の文は今のまま）:

変更前:
```python
async def _post_discord(content: str) -> None:
    url = (os.getenv(_WEBHOOK_ENV) or "").strip()
    if not url:
        logger.warning("%s is not set; skip passkey weekly report", _WEBHOOK_ENV)
        return
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            res = await client.post(url, json={"content": content[:1800], "username": "パスキーの週報"})
        if res.status_code >= 400:
            logger.warning("passkey weekly report: discord status %s", res.status_code)
    except Exception as exc:  # noqa: BLE001
        logger.warning("passkey weekly report: discord error %s", type(exc).__name__)
```

変更後:
```python
async def _post_discord(content: str) -> bool:
    """送れた（Discord が 2xx を返した）ときだけ True。送れなくても例外は出さない。"""
    url = (os.getenv(_WEBHOOK_ENV) or "").strip()
    if not url:
        logger.warning("%s is not set; skip passkey weekly report", _WEBHOOK_ENV)
        return False
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            res = await client.post(url, json={"content": content[:1800], "username": "パスキーの週報"})
        if not 200 <= res.status_code < 300:
            logger.warning("passkey weekly report: discord status %s", res.status_code)
            return False
        return True
    except Exception as exc:  # noqa: BLE001
        logger.warning("passkey weekly report: discord error %s", type(exc).__name__)
        return False
```

(d) `_run_report` の :142 を置き換える:

変更前:
```python
    await _post_discord(build_message(counts, start30, start7, end))
```
変更後:
```python
    if await _post_discord(build_message(counts, start30, start7, end)):
        record_report_delivered(REPORT_NAME)
```

:139 の「数えられなかった」の1通は変えない（届いた扱いにしない）。

### 3-3. backend/app/metrics.py

(a) :9 を置き換える: `from app.celery_health import read_celery_health` → `from app.celery_health import read_celery_health, read_reports_delivered`

(b) :67-70 の `OPS_MAIL_LAST_POLL_OK_TS = Gauge(…)` の後に足す:

```python

SCHEDULED_REPORT_LAST_DELIVERED_TS = Gauge(
    "salesanchor_scheduled_report_last_delivered_timestamp_seconds",
    "定期の報告が最後に Discord に届いた時刻（UNIX 秒。ラベル report は報告の名前）",
    ("report",),
)
```

(c) `/metrics` の中、`_update_ops_mail_gauges` の try/except（:185-189）の後、`await _update_permission_keys_gauge()`（:190）の前に足す:

```python
        delivered = await read_reports_delivered()
        if delivered is not None:
            for report_name, delivered_ts in delivered.items():
                SCHEDULED_REPORT_LAST_DELIVERED_TS.labels(report_name).set(delivered_ts)
```

読めない（None）ときは何もしない（前の値のまま。0 にしない）。

### 3-4. monitoring/prometheus/alert_rules.yml

`ops_mail_alerts` の群の最後（OpsMailPollStale の runbook_url の行 :464）の後、空行1つを挟んで `  - name: dockerd_state_alerts`（:466）の前に足す:

```yaml
  - name: scheduled_report_alerts
    rules:
      # パスキーの週報（毎週月曜 09:10 JST）が 7 日と 1 時間、管理者用 Discord に届いていない（tokens.yml: passkey_weekly_report_stale_sec=608400）
      # backend/app/metrics.py が Redis から読んで出す。一度も届いていない（系列が無い・0）ときは鳴らない
      - alert: PasskeyWeeklyReportMissing
        expr: (time() - salesanchor_scheduled_report_last_delivered_timestamp_seconds{job="backend",report="passkey_weekly"}) > 608400 and salesanchor_scheduled_report_last_delivered_timestamp_seconds{job="backend",report="passkey_weekly"} > 0
        for: 10m
        labels:
          severity: warning
          tier: ticket
        annotations:
          summary: "パスキーの週報が届いていません"
          description: "パスキーの週報が最後に管理者用 Discord に届いてから {{ $value | humanizeDuration }} たちました（閾値: 7 日と 1 時間。毎週月曜 09:10 JST に届きます）。"
          runbook_url: "https://github.com/shingo-ops/salesanchor/blob/main/docs/runbooks/alerts.md#passkeyweeklyreportmissing"

```

### 3-5. monitoring/prometheus/tests/alert_rules_test.yml

`OpsMailUnsetQuiet` の試験（:1030〜:1043）の後、`  - name: PermissionKeyMissingFiring`（:1045）の前に足す。系列は 1 分おき 10201 点（約 7 日 2 時間）。前例の `1x300` は 5 時間で切れるので使わない。

```yaml
  - name: PasskeyWeeklyReportMissingFiring
    interval: 1m
    input_series:
      - series: 'salesanchor_scheduled_report_last_delivered_timestamp_seconds{job="backend", instance="app-vps", report="passkey_weekly"}'
        values: '1+0x10200'
    alert_rule_test:
      - eval_time: 7d
        alertname: PasskeyWeeklyReportMissing
        exp_alerts: []
      - eval_time: 7d1h12m
        alertname: PasskeyWeeklyReportMissing
        exp_alerts:
          - exp_labels:
              job: backend
              instance: app-vps
              report: passkey_weekly
              severity: warning
              tier: ticket
            exp_annotations:
              summary: "パスキーの週報が届いていません"
              description: "パスキーの週報が最後に管理者用 Discord に届いてから 7d 1h 11m 59s たちました（閾値: 7 日と 1 時間。毎週月曜 09:10 JST に届きます）。"
              runbook_url: "https://github.com/shingo-ops/salesanchor/blob/main/docs/runbooks/alerts.md#passkeyweeklyreportmissing"

  - name: PasskeyWeeklyReportNeverDeliveredQuiet
    interval: 1m
    input_series:
      - series: 'salesanchor_scheduled_report_last_delivered_timestamp_seconds{job="backend", instance="app-vps", report="passkey_weekly"}'
        values: '0+0x10200'
    alert_rule_test:
      - eval_time: 7d1h12m
        alertname: PasskeyWeeklyReportMissing
        exp_alerts: []

```

計算（Opus が確かめた）: 7d1h12m＝609120 秒。値は 609120−1＝609119 秒＝7d 1h 11m 59s（humanizeDuration の書き方は Prometheus の template_test.go の例「1d 1h 0m 0s」による）。条件が真になるのは 608401 秒を超えた最初の評価 7d1h1m で、for 10m を足して 7d1h11m から鳴る。7d（604800 秒）は 604799 で閾値より下。

### 3-6. monitoring/tokens.yml

:105 `ops_mail_poll_stale_sec:` の行の後、空行1つを挟んで足す（`thresholds:` の中・字下げ2つ）:

```yaml
  # 定期の報告（alert_rules.yml: scheduled_report_alerts）
  passkey_weekly_report_stale_sec: 608400  # PasskeyWeeklyReportMissing: time() - salesanchor_scheduled_report_last_delivered_timestamp_seconds{report="passkey_weekly"} > 608400（7 日＋1 時間）
```

### 3-7. docs/runbooks/alerts.md

:371 の OpsMailPollStale の「止め方」の行の後、空行1つを挟んで `## PermissionKeyMissing`（:373）の前に足す:

```markdown
## PasskeyWeeklyReportMissing

- 札：ticket
- 何が起きているか：パスキーの週報（毎週月曜 09:10 JST）が、7 日と 1 時間、管理者用 Discord に届いていない。
- 影響：その週のパスキーとパスワードのログインの数が PO に届かない。利用者のログインには影響しない。
- 最初に見るもの：同じ時間に CeleryHeartbeatStale が鳴っているか（鳴っていればその節）。prod1 の celery-worker のログの `passkey weekly report` の行（`is not set`＝送り先の設定が空・`discord status`＝Discord が断った・`discord error`＝送れなかった）と、`run_passkey_weekly_report` の succeeded / raised の行。週報の予定（backend/app/celery_app.py の `passkey-weekly-report`）が残っているか。
- 直し方：送り先の設定（ADMIN_NOTIFICATION_DISCORD_WEBHOOK）が空・違うなら、PO が GitHub の secret を直し、Opus が通常のデプロイで本番の設定に入れる（.github/workflows/deploy.yml が secret から書く）。予定が消えていたら戻す PR を出す。次の月曜に届けば自動で解決する。
- 止め方：`amtool silence add alertname=PasskeyWeeklyReportMissing --duration=PERIOD --comment=REASON`（週報をわざと止める週もこれで黙らせる）
```

### 3-8. 試験 backend/tests/test_passkey_weekly_report.py

- 今の `test_w7_sends_report`（:104-118）: `patch.object(m, "record_report_delivered")` を足し、`_post_discord` の AsyncMock の return_value を True にする。最後に `rec.assert_called_once_with("passkey_weekly")` を足す。
- 今の `test_w8_failure_notifies_and_raises`（:121-130）: 同じく `record_report_delivered` を patch し、最後に `rec.assert_not_called()` を足す。
- 新しく足す（w10〜w14）:
  - w10: `_post_discord` の return_value を False にして `_run_report` → `record_report_delivered` が呼ばれない。
  - w11: 環境変数 ADMIN_NOTIFICATION_DISCORD_WEBHOOK を消して（monkeypatch.delenv(..., raising=False)）`await m._post_discord("x")` が False。
  - w12: 環境変数を `https://example.invalid/webhook` にし、`httpx.AsyncClient` を patch（`post` が status_code 204 を返す）→ True。
  - w13: 同じく status_code 500 → False。
  - w14: 同じく `post` が `httpx.ConnectError("x")` を投げる → False（例外は外へ出ない）。

### 3-9. 試験 backend/tests/test_celery_health.py

既存の試験の形（:14 record_heartbeat・:41 read_celery_health・:90 /metrics）に合わせて足す:

- `record_report_delivered("passkey_weekly")` が `_get_sync().hset` を `("ai_ops:report_delivered_ts", "passkey_weekly", <数の文字列>)` で呼ぶ。
- `_get_sync().hset` が例外を投げても `record_report_delivered` は例外を出さない。
- `read_reports_delivered()` が `{"passkey_weekly": "1764000000.5"}` の hgetall を `{"passkey_weekly": 1764000000.5}` で返す。キーが無い（空の dict）なら `{}`。
- hgetall が例外・数でない値・READ_TIMEOUT_SEC 超えのとき None。
- `/metrics`: `app.metrics.read_reports_delivered` を `AsyncMock(return_value={"passkey_weekly": 1764000000.0})` で patch すると、本文に `salesanchor_scheduled_report_last_delivered_timestamp_seconds{report="passkey_weekly"} 1.764e+09` の行がある。`return_value=None` でも /metrics は 200。

## 4. 自分で流す確かめ（クラウドで）

4-1. 構文: `python3 -m py_compile backend/app/celery_health.py backend/app/tasks/passkey_weekly_report.py backend/app/metrics.py` が何も出さない
4-2. YAML: `python3 -c "import yaml,sys; [yaml.safe_load(open(p)) for p in sys.argv[1:]]; print('yaml ok')" monitoring/prometheus/alert_rules.yml monitoring/prometheus/tests/alert_rules_test.yml monitoring/tokens.yml` が `yaml ok`
4-3. 点検: `python3 monitoring/scripts/check_alert_rules.py` と `python3 monitoring/scripts/validate_tokens.py` の最後の行（終了コードも）
4-4. 試験: backend で `pytest tests/test_passkey_weekly_report.py tests/test_celery_health.py -q` が流せる環境なら流して最後の行を出す。Redis・DB が無くて流せないときは流せなかった理由の原文を書く（CI で確かめる）
4-5. 差分: `git diff origin/main --stat` が §2 の 9 ファイルと、設計・カードの 2 ファイルだけ
4-6. promtool は手元にあれば `promtool test rules monitoring/prometheus/tests/alert_rules_test.yml`。無ければ CI（monitoring-check）に任せ、無かったと書く

## 5. 分岐

- §3 の変更前の行が見つからない・行がずれていて別の中身 → 変えずに NEEDS_DECISION: で、そのファイルの前後の原文を貼る
- §4 の点検・試験が落ちる → 原因が §3 の書き写し誤りなら直してよい。§3 の中身そのものが誤りと思われるときは直さずに NEEDS_DECISION:（行と理由と出力の原文）
- ruff の import の並びで落ちる → 並びだけ直してよい

## 6. commit と push

- commit は §2 の 9 ファイルだけを add する。commit 文は Write でファイルに書いて `git commit -F <ファイル>` で流す:
  `feat(monitoring): パスキーの週報が届かない週を見張る（PasskeyWeeklyReportMissing）` と、最後の行に `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`
- `--no-verify`・amend・force push・rebase はしない。git は1命令ずつ流す。
- `git push -u origin release/passkey-report-missing-watch` を単独で流す。PR は作らない（Opus が作る）。

## 7. 報告

- 冒頭に受領文（「カードを受け取りました」）
- §4 の各出力の要点の行（原文）／commit の sha と push の結果／判断を要した点（事実のみ）
- 1つの発言は600文字以内。番号付きの発言に分ける。
- 最後の行は DONE／BLOCKED: 理由／NEEDS_DECISION: 内容 のどれか

## 8. 本番への配置（Opus が行う。担当はしない）

1. CI が緑・審査役（reviewer・opus）の APPROVE・GO を「POの委任に基づくClaude Opus発行」で PR に記録 → main へマージ（通常のデプロイで backend と celery-worker に入る）
2. デプロイの成功と、本番の /metrics に変更が入ったこと（新しい系列はまだ無くてよい）を確かめる
3. 同じ日のうちに prod2 の `/opt/salesanchor-monitoring/monitoring/prometheus/alert_rules.yml` を main の版にする（docs/handoff/ai-ops-247/card-stage1-bin7.md §8 の型: 控え→本番が1つ前の main と同じか→一時ディレクトリへ送る→同じ版の promtool で check rules→`install -m`→sha256 の一致→`POST /-/reload`→/api/v1/rules に PasskeyWeeklyReportMissing・health ok）
4. 次の月曜（2026-12-07）09:20 JST に K4、10:30 JST に K1・K5 を確かめる（設計 §8）

## 9. 委任の定型

- sleep は使わない。CI は待たない
- ファイルの編集は Edit ツールで行う（ヒアドキュメントで書かない）
- Bash に psql の語を書かない
- 本番のサーバーと DB に接続しない。秘密の値を貼らない
- フックや自動判定に止められたら、言い換えて再試行せず、止まった手順・最後のコマンド・理由の原文を報告して終える
