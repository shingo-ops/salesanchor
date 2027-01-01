# recon — 常時接続の再発防止（ばらつき＋機械の見張り）

**仕事名**: 常時接続の再発防止（ばらつき＋機械の見張り）
**日付**: 2027-01-01
**対象ADR**: ADR-1016, ADR-1015
（独立審査での訂正・2027-01-01: 当初 `ADR-137` としていたが、repo に同番号の ADR が3本あり特定できないため、
`frontend/src/lib/realtime/RealtimeProvider.tsx:2` が自ら掲げる `ADR-1016`（即時反映の合図の標準）に訂正した）
**担当**: architect

---

## §0 なぜこの仕事か

2026-12-31 に、受信箱の常時接続（SSE）が切れずに溜まり、
サーバーの上限10本（テナント単位）に達して以降すべて 503 になる障害が起きた。
PR #6098 で直し、本番で効果を確認済み（毎分383回→62回・503が95回→0回・PO 合格）。

本便は**再発防止**。PO の指示で**①ばらつきを入れる**と**②機械の見張りを置く**の2つを行う。
**③サーバー側の最大寿命は別便**（①が入ってから）と合意済み。

---

## §1 いまの姿（現物で確認）

| 引用先 `path:line` | 確認内容 |
|-------------------|---------|
| `frontend/src/hooks/useSSE.ts:17` | `const SSE_INIT_RETRY_MS = 2_000;` |
| `frontend/src/hooks/useSSE.ts:18` | `const SSE_MAX_RETRY_MS = 300_000;`（5分） |
| `frontend/src/hooks/useSSE.ts:19` | `const SSE_BACKOFF = 2;` |
| `frontend/src/hooks/useSSE.ts:125` | `retry = Math.min(delay * SSE_BACKOFF, SSE_MAX_RETRY_MS);`＝**倍々のみ。乱数は無い** |
| `frontend/src/lib/realtime/RealtimeProvider.tsx:12-14` | 同じ形の定数（2秒・5分・倍率2） |
| `frontend/src/lib/realtime/RealtimeProvider.tsx:55` | `retry = Math.min(delay * BACKOFF, MAX_RETRY_MS);`＝**こちらも乱数は無い** |

**`Math.random` は両ファイルとも 0 件**（grep で確認）。
つまり**待ち時間にばらつきが一切無い**。全員が同じ秒数で戻る。

### 常時接続を張っている箇所は2つだけ

| 引用先 | 中断の仕組み |
|---|---|
| `frontend/src/hooks/useSSE.ts:69`（`Accept: "text/event-stream"`） | あり（`:42` `:72` `:135`） |
| `frontend/src/lib/realtime/RealtimeProvider.tsx:80`（同上） | あり（`:44` `:83` `:134`） |

`frontend/src` 全体で `text/event-stream` / `EventSource` の一致は**この2件のみ**（全数確認）。

### 接続数を測る指標は既にある

| 引用先 | 確認内容 |
|---|---|
| `backend/app/metrics.py:30` | `SSE_CONNECTIONS_ACTIVE = Gauge(...)`＝**効果を測れる** |
| `backend/app/services/sse_pubsub.py:42` | 接続時に `inc()`、切断時に `dec()` |

---

## §2 外部事例（数値つき・出典つき）

### ばらつきを入れない場合に起きること

| 事例 | 数値 | 出典 |
|---|---|---|
| 多層リトライの増幅 | 5階層×各3回で**データベース負荷が243倍** | <https://builder.aws.com/content/3EumjoZascWd1oZiEgL8ORlv3qE/timeouts-retries-and-backoff-with-jitter> |
| Pokémon GO のローンチ障害（2016-07） | 想定の**50倍**の負荷／ばらつきの無い同期リトライで**直前ピークの20倍**のスパイク／実効容量**50%減** | <https://sre.google/workbook/managing-load/> |
| Google SRE の増幅モデル | 3層×各3回で **64倍**（4³）のデータベース負荷 | <https://sre.google/sre-book/addressing-cascading-failures/> |
| AWS Kinesis 障害（2020-11） | 復旧時の一斉再接続が再び壊すため、戻す速度を**毎時数百台**に制限。**約20時間**の障害 | <https://aws.amazon.com/message/11201/> |

**我々への応用**: 上の事例はどれも「**同じ秒数で一斉に戻る**」ことが破壊力の源。
いまの実装は**まさにその形**（固定の倍々・乱数ゼロ）。
いまは接続が漏れないので表面化しないが、**③（サーバー側で全接続を定期的に切る）を入れた瞬間に
全員が同時に戻る**ことになり、この穴が一気に表面化する。**だから①が③の前提になる。**

### 各層が既定で時間制限を持つ（③の裏付け・本便の対象外）

| 層 | 既定のアイドル時間 | 出典 |
|---|---|---|
| nginx `proxy_read_timeout` | **60秒** | <https://nginx.org/en/docs/http/ngx_http_proxy_module.html#proxy_read_timeout> |
| AWS ALB `idle_timeout` | **60秒**（1〜4000秒で設定可） | <https://docs.aws.amazon.com/elasticloadbalancing/latest/application/application-load-balancers.html> |
| Envoy `stream_idle_timeout` | **5分** | <https://www.envoyproxy.io/docs/envoy/latest/faq/configuration/timeouts> |
| Azure Application Gateway | **4分**（4〜30分で設定可） | <https://learn.microsoft.com/en-us/azure/application-gateway/application-gateway-websocket> |
| gRPC `MAX_CONNECTION_AGE` | **無限**（明示設定しないと誰も守ってくれない）＝**いまの我々と同じ** | <https://grpc.io/docs/guides/keepalive/> |

### 時間制限そのものが事故を生んだ例（③で踏まないための記録）

| 事例 | 内容 | 出典 |
|---|---|---|
| HAProxy の CVE-2026-158573 | **アイドルタイムアウト処理中にクラッシュ**（DoS）＝時間制限の実装自体が新しい障害を作った | <https://www.haproxy.com/blog/october-2026-cve-security-bulletin> |
| kamal-proxy の CVE-2026-162295 | 逆に**タイムアウトが無いこと自体が脆弱性**（接続を無期限に保持できる） | <https://cvereports.com/reports/CVE-2026-162295> |

### 数値が取れなかったもの（正直に記録）

- 「**接続数の上限設定が原因で正常な利用者を何人締め出したか**」の数値つき一次情報は**見つからなかった**
- 「**待ち時間の設計ミスで再接続が何倍になったか**」を単独で明言した一次資料も**見つからなかった**
  （増幅の数値は上記の243倍・64倍・20倍で代替する）
- ジッターの**計算式そのもの**は AWS の記事では「別資料を参照」とあり**数値なし**
- 検索結果に「Slack が2分で160万接続を失った」という記述が繰り返し現れたが、
  出典とされた講演資料（全77枚）を直接読んで確認した結果**その数値は存在しなかった**。
  **作り話として不採用**（調査役が一次資料に当たって見破った）

---

## §3 機械の見張りを作るときの注意（全数調査で判明）

機械的に「`useEffect` の中に `fetch` があり `AbortController` が無い」で数えると **10件**が当たる。
しかし1件ずつ現物を見た結果:

| 判定 | 件数 | 中身 |
|---|---|---|
| **今回と同型の危険（長命の接続＋頻繁な作り直し）** | **0 件** | — |
| 中（短命だが後片付けが無く、古い応答が新しい状態を上書きしうる） | 3 件 | `frontend/src/pages/register/RegisterAddressPage.tsx:107`／`frontend/src/pages/register/RegisterChangeBillingPage.tsx:109`／`frontend/src/pages/register/RegisterPage.tsx:132` |
| 低 | 7 件 | **うち6件は誤検知**（`cache.fetch(` や `refetch()` を `fetch(` と誤認） |

**重要な注意**: 「中断の仕組みがあるか」だけで判定すると、
**安全な別の書き方（印で上書きを防ぐ方式）まで赤にする**。
実例: `frontend/src/pages/staff-join/StaffJoinPage.tsx` はその方式で既に守られている。

→ **見張りは SSE に絞る**（`text/event-stream` を使う箇所だけを見る）。
いま該当する2件はどちらも合格なので、**基準表（baseline）は要らない**。

---

## §4 不明点リスト

| # | 不明点 | 解消方法 | 状態 |
|---|-------|---------|------|
| 1 | 再接続にばらつきがあるか | `frontend/src/hooks/useSSE.ts` と `frontend/src/lib/realtime/RealtimeProvider.tsx` を grep | ✅ 解消済み（**両方とも乱数ゼロ**） |
| 2 | 常時接続を張る箇所は他にあるか | `frontend/src` 全体で `text/event-stream` / `EventSource` を全数確認 | ✅ 解消済み（**2件のみ・どちらも中断あり**） |
| 3 | 機械の見張りを入れたら何件が赤になるか | 10件を1件ずつ現物で判定 | ✅ 解消済み（**同型の危険は0件**・誤検知6件・別型の中3件） |
| 4 | 効果を測る指標はあるか | `backend/app/metrics.py:30` | ✅ 解消済み（`SSE_CONNECTIONS_ACTIVE` が既にある） |
| 5 | ジッターの計算式の決定版が外部にあるか | AWS Builders' Library を直接確認 | ✅ 解消済み（**その記事には数値なし**。別資料参照とある。§2 に正直に記録） |

**未解決ゼロ確認**: 全て解消済み。
