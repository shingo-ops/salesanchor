# recon — 通知の常時接続（SSE）が切れずに溜まり、受信箱が上限に達する

**仕事名**: SSE の接続漏れを止める
**日付**: 2026-12-31
**対象ADR**: ADR-137, ADR-1015
**担当**: architect

---

## §0 きっかけ（PO の実機報告）

2026-12-31 13:47 JST、PO が実機で受信箱（`https://app.salesanchor.jp/lead-chat?lead_id=563`）を開いたところ、
**「リクエスト数が上限に達しました。しばらく時間をおいてから再試行してください」**の赤帯が出て本文が真っ白になった。

直前に出した2便（添付画像を署名付き住所で配る PR #6044・代替表示 PR #6074）は**本番に反映済みで効いている**が、
**症状は消えていなかった**。原因を推測せず、本番の実物から測り直した。

---

## §1 本番の実測（一次情報）

**取り方**: 端末の Chrome に `adb forward tcp:9222 localabstract:chrome_devtools_remote` でつなぎ、
PO が実際に開いていた本番の画面から `performance.getEntriesByType('resource')` を直接読み出した。
全文の控え: リポジトリ外の `/root/evidence-inbox-429/2026-12-31-production-measurement.md`。

| 項目 | 実測 |
|---|---|
| 画面を開いてからの経過 | **36 秒** |
| その間の API 呼び出し | **239 回**（＝**毎分 383 回**。アプリの上限は 300/分） |
| `/api/v1/conversations/stream` | **105 回**（status **200 が 10**・**503 が 95**） |
| 200 のときの継続時間 | **約 30,000 ms** ×10 本（＝**同時に10本生きていた**） |
| 10 本が開いた時刻 | t=515, 515, 1808, 2661, 3924, 4572, 5679, 6249, 6887, 7403 ms |
| 503 の始まり | **t=8104 ms 以降、最後まで全部 503** |
| 再接続の間隔（中央値） | **334 ms** |
| `/api/v1/leads/{id}`・`mark-read`・`recipient-language` | **各 22 回**（間隔の中央値 1,677 ms） |
| `/api/v1/leads/{id}/messages` 系 | 50 回（**同一ミリ秒の重複あり**） |
| 添付画像 `/api/v1/attachments/signed/...` | **0 件**（＝PR #6044 は効いている） |

---

## §2 file:line 引用表（原因の現物）

| 引用先 `path:line` | 確認内容 |
|-------------------|---------|
| `backend/app/services/sse_pubsub.py:23` | `SSE_MAX_CONN_PER_TENANT = int(os.getenv("SSE_MAX_CONNECTIONS_PER_TENANT", "10"))`＝**既定で10本**。実測の「200 がちょうど10本」と一致 |
| `backend/app/routers/meta_inbox.py:1074` | `if not await increment_connection("inbox", tenant_id):` |
| `backend/app/routers/meta_inbox.py:1075` | 上限超過で **503**（`HTTP_503_SERVICE_UNAVAILABLE`・`detail="SSE接続数が上限に達しています"`）。実測の503の出どころ |
| `backend/app/routers/meta_inbox.py:1098` | 接続数を減らすのは `event_generator()` の `finally`＝**サーバーがストリームの終了を知ったときだけ** |
| `frontend/src/hooks/useSSE.ts:45` | `fetch(endpoint, {...})` に **`signal` を渡していない**（`AbortController` 未使用） |
| `frontend/src/hooks/useSSE.ts:104` | 後片付けは `cancelledRef.current = true;` **のみ**＝開いている通信を止めない |
| `frontend/src/hooks/useSSE.ts:24` | `cancelledRef` は `useRef`＝**effect の実行をまたいで同じ参照を共有する** |
| `frontend/src/hooks/useSSE.ts:29` | 新しい実行の先頭で `cancelledRef.current = false` に**戻す** |
| `frontend/src/hooks/useSSE.ts:70` | 古い読み取りループの条件 `while (!cancelledRef.current)`＝上の「戻す」により**古いループが止まらない** |
| `frontend/src/hooks/useSSE.ts:90` `:93-100` | 古いループも終了時に自分で `scheduleReconnect()` を呼ぶ＝**取り残されたループが独立に再接続を続ける** |
| `frontend/src/hooks/useSSE.ts:26` | `useCallback(onUpdate, [onUpdate])`＝実質 `onUpdate` そのもの。これが `useEffect` の依存（`:107`）なので、**渡す関数の同一性が変わるたびに接続が作り直される** |
| `nginx/nginx.conf:243-260` | `/api/v1/conversations/stream` は**完全一致の区画**で捕捉され、`limit_req` は**無い**（`:259` に「SSE 長時間接続には不適切。バックエンド側で接続数制限」と明記） |
| `nginx/nginx.conf:307-309` | 汎用の `/api/` の秒間制限は `limit_req_status 429`＝**503 は返さない**。よって**今回の503は nginx 由来ではない** |
| `frontend/src/pages/inbox/useInboxState.ts:725-756` | `/leads/{id}`・`mark-read`・`recipient-language` を呼ぶ**唯一の effect**。実測で3者が同数(22)なのと整合 |
| `frontend/src/pages/inbox/useInboxState.ts:740-750` | `recipient-language` は、応答の確信度が低いと記録に残らず、**effect が動くたびに毎回呼ばれる** |
| `frontend/src/components/MobileShell.tsx:111-118` | 外枠側の `onUpdate`（`loadUnreadCount`）は `useCallback(..., [])`＝**安定**（churn の原因ではない） |
| `frontend/src/App.tsx:158-171` | スマホ用と PC 用の外枠は**三項演算子で排他**（ADR-137）。**同時に動くことはない** |

---

## §3 仕組み（確定した因果）

1. 画面側の後片付けが**開いている通信を止めない**（`useSSE.ts:45`・`:104`）。
2. しかも「やめた印」は**次の実行で false に戻される**（`:24`・`:29`・`:70`）ので、
   **取り残されたループが生き続け、独自に再接続まで続ける**（`:90`・`:93-100`）。
3. 1本の接続は**30秒**生きる（実測）。よって effect が作り直されるたびに接続が積み上がる。
4. **10本**に達した時点（実測 t=8.1 秒）で、サーバーが以降すべて **503** を返す
   （`sse_pubsub.py:23`・`meta_inbox.py:1074-1078`）。
5. サーバーが接続数を減らすのは**ストリームの終了を知ったときだけ**（`meta_inbox.py:1098`）なので、
   クライアントが切らない限り**枠が空かない**。
6. 取り残された複数のループが毎秒3回つなぎ直し続け（実測 334ms）、
   アプリ全体の上限（毎分300）を数十秒で使い切る → **他の通信が 429**＝PO が見た赤帯。

**この上限はテナント単位**（`sse_pubsub.py:25` のキーが `(stream, tenant_id)`）。
**1人の1タブが漏らした10本で、同じ会社の全員の通知が止まる。**

---

## §4 不明点リスト

| # | 不明点 | 解消方法 | 状態 |
|---|-------|---------|------|
| 1 | 503 を返しているのは nginx か本体か | `nginx/nginx.conf` と `backend/app/routers/meta_inbox.py` を読み、実測の件数と突き合わせ | ✅ 解消済み（**本体**。nginx の該当区画に秒間制限は無く、あっても 429） |
| 2 | 10本という数の根拠 | `backend/app/services/sse_pubsub.py:23` | ✅ 解消済み（既定値10と実測が一致） |
| 3 | 後片付けで通信が止まるか | `frontend/src/hooks/useSSE.ts:45`・`:104` | ✅ 解消済み（**止まらない**） |
| 4 | 取り残されたループが止まるか | `:24`・`:29`・`:70` の組み合わせ | ✅ 解消済み（**止まらない**。次の実行が印を false に戻す） |
| 5 | スマホ用と PC 用の外枠が同時に動くか | `frontend/src/App.tsx:158-171` | ✅ 解消済み（**排他**。原因ではない） |
| 6 | effect が作り直される**引き金**（どの依存が毎回変わるか） | `cache`・`convPath`・`conversationsFilter` は安定と確認。残る容疑は `t`（react-i18next）だが、この作業場所に `node_modules` が無く実体を読めない | ❌ **未解明**（§5 の設計で「引き金が何であっても壊れない形」にすることで回避する） |
| 7 | 同一ミリ秒の二重発行の原因 | `React.StrictMode`（`frontend/src/main.tsx:16-18`）が候補だが、本番ビルドでの挙動は未確認 | ❌ **未解明**（本便の範囲外。§継続） |
| 8 | 会話詳細が22回取り直される引き金 | #6 と同根の可能性が高いが、断定できない | ❌ **未解明**（§継続。本便の直しで影響が減るかを反映後に実測する） |

**未解決あり**: #6・#7・#8。**本便はこれらの原因を特定しないまま進める**が、
その理由は §5（設計）の「引き金が何であっても接続が漏れない形にする」で説明する。

---

## §5 なぜ引き金が未解明でも直せるか

接続が積み上がるのは「**effect が作り直されること**」ではなく、
「**作り直されたときに前の接続が残ること**」が原因である（§3 の 1〜3）。
作り直し自体は React では正常な出来事であり、**何度作り直されても1本しか生きない**のが本来の姿。

よって本便は**引き金を追いかけずに、漏れないようにする**。
あわせて、**渡す関数の同一性を依存から外す**ことで、作り直しの大半を発生させなくする。
これで #6 の答えが何であっても成立する。
