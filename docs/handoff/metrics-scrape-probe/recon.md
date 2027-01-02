# recon — 監視の穴（/metrics の打ち切り）を測る見張り

**仕事名**: 監視の穴（/metrics の打ち切り）を測る見張り
**日付**: 2027-01-02
**対象ADR**: ADR-080, ADR-081
**担当**: architect

---

## §0 なぜこの仕事か

便F（PR #6133）の実測で、本番の `up{job="backend"}`（監視が backend の状態を取れたか）が
**30日のうち 956分（2.2%）0 になっていた**ことが判明した。
同じ期間の `scrape_duration_seconds` の最長値が**ちょうど 10.00 秒**＝
Prometheus の既定の取り込み制限時間ぴったりだった。

PO 決定（2027-01-02）でこれを次の仕事に採用した。
ただし**「打ち切りが原因」はまだ仮説**であり、本便は**原因を確定させるための測定だけ**を行う。
直し方は数字が出てから設計する（便F と同じ型）。

**本便では backend・frontend・nginx・monitoring の設定を一切変更しない。**

---

## §1 file:line 引用表

| 引用先 `path:line` | 確認内容 |
|-------------------|---------|
| `backend/app/metrics.py:178` | `/metrics` ハンドラの本体。外部読み取りを**順番に**行う |
| `backend/app/metrics.py:179` | ① celery の健康を読む（Redis） |
| `backend/app/metrics.py:187` | ② 閲覧ページの在庫の時刻を読む（Redis・2キー） |
| `backend/app/metrics.py:192` | ③ 運用メールの時刻を読む（Redis・2キー） |
|  `backend/app/metrics.py:196` | ④ 報告の配信時刻を読む（Redis） |
| `backend/app/metrics.py:200` | ⑤ 権限キーを数える（**DB**・5分に1回だけ） |
| `backend/app/celery_health.py:75` | `READ_TIMEOUT_SEC = 1.5`。コメントは「Prometheus の scrape の制限時間より十分短く」 |
|  `backend/app/celery_health.py:93` | ①の実体。`asyncio.wait_for(_read_raw(), 1.5)` |
| `backend/app/celery_health.py:105` | ④の実体。`asyncio.wait_for(..., 1.5)` |
| `backend/app/metrics.py:78` | `_VIEWER_TS_READ_TIMEOUT_SEC = 1.0`（②③の1キーあたり） |
| `backend/app/metrics.py:87` | `_PERMISSION_CHECK_INTERVAL_SEC = 300.0`（⑤は5分に1回） |
| `backend/app/metrics.py:88` | `_PERMISSION_CHECK_TIMEOUT_SEC = 2.0`（⑤の上限） |
| `backend/app/metrics.py:95` | `_read_ts` が `asyncio.wait_for(..., 1.0)` で読む |
| `backend/app/metrics.py:97` | **`except Exception: return 0.0`＝失敗を黙って握りつぶす（記録を残さない）** |
| `monitoring/prometheus/prometheus.yml:36` | backend の取り込み先は **nginx 経由の HTTPS**（`49.212.137.46:443`） |
| `nginx/nginx.conf:390` | `location = /metrics` の `proxy_read_timeout 30s`＝**前段は30秒**（制限しているのは nginx ではない） |
| `monitoring/prometheus/alert_rules.yml:58` | `ServiceDown`: `up == 0` が **2分** 続いたら鳴る（severity critical・tier page） |
| `monitoring/promtail/promtail.yml:231` | ログ収集の `containers` 係。`__path__: /var/lib/docker/containers/*/*log` |
| `monitoring/promtail/promtail.yml:251` | `container_name` ラベルを付けている＝**Loki で backend のログだけ絞れる** |
| `monitoring/tokens.yml:57` | Prometheus の保存期間 `30d`（ログも同じ30日） |
| `.github/workflows/log-archive-probe.yml:65` | 作業係から Loki（`127.0.0.1:3100`）を読む前例 |
| `.github/workflows/sse-lifetime-probe.yml:1` | 便F で作った読み取り専用の見張り（同じ型を踏襲する） |

---

## §2 確認した事実（現物照合・推測なし）

### 2-1 「部品ごとには安全、合計すると危ない」構造になっている

`/metrics` は外部を**7回、順番に**読む。1つずつには上限が付いているが、**足し算は考慮されていない**。

| 読むもの | 1回の上限 | 回数 |
|---|---|---|
| ① celery の健康（Redis） | 1.5秒 | 1 |
| ② 閲覧ページの在庫（Redis） | 1.0秒 | 2 |
| ③ 運用メール（Redis） | 1.0秒 | 2 |
| ④ 報告の配信時刻（Redis） | 1.5秒 | 1 |
| ⑤ 権限キー（**DB**・5分に1回） | 2.0秒 | 1 |
| **全部がもたついた場合の合計** | **7.0秒**（⑤が走る回は **9.0秒**） | |
| Prometheus の制限時間（既定） | **10.0秒** | |

ここに応答の組み立てと HTTPS の往復が乗る。
`backend/app/celery_health.py:75` のコメント「Prometheus の scrape の制限時間より十分短く」は
**1つずつについては正しいが、合計については成り立っていない**。

**これは仮説である。** 確定には §3 の測定が要る。

### 2-2 7回のうち4回は失敗しても記録が残らない

②③で使う `_read_ts`（`backend/app/metrics.py:92-98`）は
`except Exception: return 0.0` で、**ログを1行も出さない**。
つまり「時刻が 0 になった」ことからしか間接的に推測できず、
**打ち切りが起きたかどうかを直接は観測できない**。

記録が残るのは①（`backend/app/celery_health.py:98`）・④（`backend/app/celery_health.py:108`）・⑤（`backend/app/metrics.py:141`）の3つだけ。

### 2-3 穴を知らせる警報は在る。だから「鳴ったのか」を先に確かめる必要がある

`monitoring/prometheus/alert_rules.yml:58` に `ServiceDown`（`up == 0` が2分継続・critical・page）が在る。
956分ぶんの穴が**2分以上続く固まり**だったなら**鳴っていたはず**で、
**1回の取り込み（15秒）ずつバラバラ**なら鳴らない。
**どちらなのかで話がまったく変わる**ため、便F の数字だけで「16時間の穴」と言うのは早い。

→ 本便は「**穴の長さの分布**」と「**警報が実際に鳴った回数**」を測る。

### 2-4 取り込みの制限時間はどこにも書かれていない＝既定値が効いている

- `monitoring/prometheus/prometheus.yml` の backend の job に `scrape_timeout` の指定は**無い**
- `monitoring/tokens.yml` にも `scrape_timeout` の項目は**無い**（`intervals:` は `scrape`/`evaluation` の2つだけ）
- `docs/adr/ADR-080-monitoring-vps-separation.md:141` にリスクとして
  「Prometheus の scrape timeout｜scrape_timeout を調整（デフォルト10s）」と**予見されていた**

→ 実際に効いている値は**Prometheus 自身に聞く**のが正本（`GET /api/v1/targets` が宛先ごとの
`scrapeTimeout` と `scrapeInterval` を返す）。見張りに数字を書かない。

### 2-5 `/metrics` の応答時間を測る検査は1つも無い

`backend/tests/test_metrics.py` は 200 が返ることとラベルが載ることだけを見ており、
**応答時間の検査は無い**（`grep` で確認）。警報にも `scrape_duration_seconds` を使うものは**0件**
（`monitoring/prometheus/alert_rules.yml` の44本を全数確認）。

---

## §3 不明点リスト

| # | 不明点 | 解消方法 | 状態 |
|---|-------|---------|------|
| 1 | `up=0` の正体は打ち切りか、それとも別の失敗（502・接続拒否）か | 取り込みにかかった秒数が**実効の制限時間に達していた回数**と `up=0` の回数を突き合わせる | ⏳ 本便の測定 |
| 2 | 穴は「長い固まり」か「バラバラの単発」か | `up=0` が連続した長さの分布を出す | ⏳ 本便の測定 |
| 3 | `ServiceDown` は実際に鳴ったのか | Prometheus 自身が持つ `ALERTS` の系列を数える | ⏳ 本便の測定 |
| 4 | 7回のうちどれが遅いのか | Loki で①④⑤の警告を数える（②③は記録が無いので**測れない**＝2-2） | ⏳ 本便の測定（ただし3/7 まで） |
| 5 | 応答が重くなっている原因は計器の数の増加か | `scrape_samples_scraped` の推移を出す | ⏳ 本便の測定 |
| 6 | 実効の制限時間の値 | `GET /api/v1/targets` を読む（数字を書かない） | ✅ 読めることを確認（前例 `.github/workflows/log-archive-probe.yml:69`） |
| 7 | backend のログが Loki に届いているか | `monitoring/promtail/promtail.yml:231,251` で `container_name` ラベル付きで収集されている | ✅ 解消済み |

**未解決ゼロ確認**: #1〜#5 は本便の測定で解消する（それが本便の目的）。#4 は原理的に 3/7 までしか測れないことを明記した。
