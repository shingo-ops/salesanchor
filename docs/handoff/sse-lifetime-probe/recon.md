# recon — 常時接続の寿命を測る見張り（読み取り専用）

**仕事名**: 常時接続の寿命を測る見張り（読み取り専用）
**日付**: 2027-01-02
**対象ADR**: ADR-1016, ADR-081
**担当**: architect

---

## §0 なぜこの仕事か

便E（PR #6117）の宿題 H1＝「**サーバー側に最大寿命を入れるか**」を決めるための**前段**。

H1 は本番のバックエンドの経路を変える仕事であり、
「入れるか」「何秒か」を**推測で決めてはいけない**（PO 指示・2027-01-02）。
決め手になる数字（接続数の時系列）は**すでに本番の Prometheus に30日ぶん・15秒間隔で記録されている**が、
**この端末からは読めない**（下の §4）。本便はその**読み取り経路だけ**を作る。

**本便では backend・frontend・nginx を一切変更しない。**

---

## §1 file:line 引用表

| 引用先 `path:line` | 確認内容 |
|-------------------|---------|
| `backend/app/routers/meta_inbox.py:1051` | 受信箱の SSE `/conversations/stream` の定義。`StreamingResponse` + `text/event-stream` |
| `backend/app/routers/meta_inbox.py:1083` | `while True` の無限ループ本体。**終了条件に時間の要素が無い** |
| `backend/app/routers/meta_inbox.py:1084` | 打ち切り判定は `await request.is_disconnected()` のみ（相手が切るまで切れない） |
| `backend/app/routers/meta_inbox.py:1048` | `_SSE_HEARTBEAT_SEC = 30`。コメントに「nginx proxy_read_timeout(3600s) より十分短く」 |
| `backend/app/routers/leads.py:3040` | 同じ値 `30` が**別ファイルに再定義**（同名 `_SSE_HEARTBEAT_SEC`） |
| `backend/app/routers/realtime_events.py:22` | 同じ値 `30` が**3つ目の定義**（名前だけ違う `_HEARTBEAT_SEC`） |
| `backend/app/services/sse_pubsub.py:23` | 接続数上限 `SSE_MAX_CONN_PER_TENANT`（既定10・環境変数 `SSE_MAX_CONNECTIONS_PER_TENANT`） |
| `backend/app/services/sse_pubsub.py:25` | 数えているのは**プロセス内の辞書** `_active[(stream, tenant_id)]` |
| `backend/app/metrics.py:30` | 計器 `SSE_CONNECTIONS_ACTIVE` の label は `("stream",)` のみ＝**テナント別が無い** |
| `monitoring/prometheus/alert_rules.yml:108` | 警報 `BackendSseConnectionsHigh` は `sum(sse_connections_active{job="backend"}) > 8` for 5m |
| `monitoring/tokens.yml:78` | その閾値 `8` の**正本**（`backend_sse_warning`） |
| `monitoring/tokens.yml:49` | Prometheus の取り込み間隔 `scrape: "15s"` |
| `monitoring/tokens.yml:57` | Prometheus の保存期間 `prometheus: "30d"` |
| `nginx/nginx.conf:254` | SSE 専用 location の `proxy_read_timeout 3600s`（60秒ではない） |
| `nginx/nginx.conf:382` | `location = /metrics` が `allow 49.212.160.98; deny all;`＝外から読めない |
| `backend/Dockerfile:39` | `uvicorn --workers 1`。`timeout_graceful_shutdown` は未指定 |
| `scripts/blue-green-cutover.sh:178` | `docker stop --time=40` で旧 backend を落とす＝**切替から最長40秒で全接続が切れる** |
| `.github/workflows/deploy.yml:4` | デプロイの起動条件は **main への push**（毎回） |
| `.github/workflows/log-archive-probe.yml:20` | 読み取り専用の見張りの前例。`runs-on: [self-hosted, salesanchor-vps]` |
| `.github/workflows/log-archive-probe.yml:68` | その見張りが `curl http://127.0.0.1:9090/-/ready` で Prometheus を読んでいる（秘密なし） |
| `frontend/src/hooks/useSSE.ts:17` | 再接続の初回待ち 2 秒 |
| `frontend/src/hooks/useSSE.ts:18` | 再接続の上限 5 分 |
| `frontend/src/hooks/useSSE.ts:134` | 便E で入った「ばらつき」 `delay / 2 + Math.random() * (delay / 2)` |

---

## §2 確認した事実（現物照合・推測なし）

### 2-1 サーバー側に最大寿命は存在しない

`backend/app/routers/meta_inbox.py:1083` ほか3本の SSE はすべて `while True` で、
打ち切りは①相手の切断（`backend/app/routers/meta_inbox.py:1084`）②上流の終了 ③例外 ④プロセス入れ替え の4つだけ。
`max_age` / `lifetime` / `deadline` / `time.monotonic` は SSE 関連5ファイルに**一致0件**。

### 2-2 前段（nginx）は「60秒」ではなく 3600秒。しかも実質切らない

`nginx/nginx.conf:254` ほか SSE 専用の location 6枠（80/443 × 3経路）がすべて `3600s`。
さらに `backend/app/routers/meta_inbox.py:1048` の心拍が30秒ごとに流れるため、
**「3600秒のあいだ無通信」という条件は永久に成立しない＝前段は一度も切らない**。

**便E の引き継ぎにあった「前段の既定60秒と揃えない」は nginx の出荷時の既定値の話であり、
本番の実値ではない。** 本便で訂正する（`docs/handoff/sse-jitter-and-guard/recon.md` §2 の表は
「各層が既定で時間制限を持つ」という一般論の表であり、我々の設定値の表ではなかった）。

前段は nginx 1枚のみ（本番 `curl -sI` の応答ヘッダが `server: nginx`、CDN 由来のヘッダ無し）。

### 2-3 「最大寿命」は既にデプロイが毎回かけている（本便最大の発見）

- `.github/workflows/deploy.yml:4` により **main への push ごと**にデプロイが走る
- backend の入れ替え（blue-green）は**無条件**に実行される（早期終了の条件が台本に無い）
- `scripts/blue-green-cutover.sh:178` が旧 backend を `docker stop --time=40` で落とす
- `backend/Dockerfile:39` の uvicorn は `timeout_graceful_shutdown` 未指定＝既定は無期限待ち
  （手元の uvicorn 0.54.0 の原典 uvicorn/config.py で `timeout_graceful_shutdown: int | None = None`、
  uvicorn/server.py が `asyncio.wait(..., timeout=self.config.timeout_graceful_shutdown)` を呼ぶことを確認。
  本番は requirements で 0.34.0 固定のため、**本番の版での再確認は不明点 #3 として残す**）
- → **切替から最長40秒で旧 backend は必ず死に、その時点で全 SSE が切れる**

**実測（origin/main の first-parent・直近7日・`git log` で機械的に算出）**:

| 測った値 | 結果 |
|---|---|
| main への取り込み回数 | **128回 / 7日** |
| 取り込み間隔の中央値 | **28.6分** |
| 同 90パーセンタイル | 160.0分 |
| 同 最大 | **1220.3分（20.3時間）** |
| うち `backend/` を触った回 | 37回（※触らなくても入れ替えは走る） |

→ **平常時の接続寿命は既に30分前後に抑えられている。危ないのは静かな時間帯（最長20時間）だけ。**
これは「最大寿命を入れるか」の判断を大きく左右する一次情報である。

### 2-4 計器にテナント別が無い

上限（`backend/app/services/sse_pubsub.py:23`）は**テナント別に10本**なのに、
計器（`backend/app/metrics.py:30`）の label は `stream` だけ。
警報（`monitoring/prometheus/alert_rules.yml:108`）も `sum()` で全テナントを合算している。
**「どのテナントが詰まったか」は現在の計器からは特定できない。**

### 2-5 同じ値の三重持ち（既存の正本違反）

心拍の `30` が `backend/app/routers/meta_inbox.py:1048`・`backend/app/routers/leads.py:3040`・`backend/app/routers/realtime_events.py:22` の**3か所**に直書き。
H1 で新しい時間の値を足すとき、**4つ目を作ってはいけない**。

---

## §3 本番の数字を読む経路（本便が作るもの）

| 経路 | 可否 | 根拠 |
|---|---|---|
| この端末から `GET /metrics` | **403** | `nginx/nginx.conf:382` の `allow 49.212.160.98; deny all;` |
| この端末から Grafana の問い合わせ | **401** | `/grafana/api/health` は 200 だが `/grafana/api/datasources/proxy/...` は 401 |
| 監視サーバー上の作業係から Prometheus を読む | **可** | `.github/workflows/log-archive-probe.yml:20,68` に同型の前例（秘密なし・書き込みなし） |

Prometheus は `monitoring/tokens.yml:49,57` により **15秒間隔・30日保存**。
すなわち**求める精度のデータはすでに存在しており、本便は読み出すだけでよい**。

---

## §4 不明点リスト

| # | 不明点 | 解消方法 | 状態 |
|---|-------|---------|------|
| 1 | サーバー側に最大寿命の実装があるか | SSE 関連5ファイルを全数 grep（`max_age`/`lifetime`/`deadline`/`time.monotonic`） | ✅ 解消済み（0件） |
| 2 | 前段の時間制限の実値 | `nginx/nginx.conf:254` ほか6枠を直読み | ✅ 解消済み（3600s） |
| 3 | 本番の uvicorn 0.34.0 でも `timeout_graceful_shutdown` の既定が無期限待ちか | 手元は 0.54.0 で確認済み。本番版は未確認 | ⚠️ **未解消**。ただし `scripts/blue-green-cutover.sh:178` の `--time=40` により**結論（最長40秒で切れる）は版に依存しない** |
| 4 | 接続が実際に何本・どれだけ長く生きているか | 本便の見張りで Prometheus を読む | ⏳ 本便の成果物で解消する |
| 5 | 監視サーバーの作業係から Prometheus に到達できるか | `.github/workflows/log-archive-probe.yml:68` が同じ宛先を叩いている | ✅ 解消済み（前例あり） |

**未解決ゼロ確認**: #3 のみ未解消だが、結論に影響しないことを上表に明記した。#4 は本便の目的そのもの。
