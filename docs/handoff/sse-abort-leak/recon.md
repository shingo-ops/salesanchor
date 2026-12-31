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
全文の控え: リポジトリ外の /root/evidence-inbox-429/2026-12-31-production-measurement.md（リポジトリ外）。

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
| `frontend/src/pages/leads/LeadsPage.tsx:130` | **独立審査で判明（訂正R2）**。`useSSE` の4つめの呼び出し元（`/api/v1/leads/stream`）。`onUpdate` は `useCallback(() => { loadLeads(); }, [loadLeads])` で、`loadLeads` の同一性が変わればここも同じ理由で接続が作り直される |
| `backend/app/routers/leads.py:3020` | `if not await increment_connection("leads", tenant_id):`＝`leads` ストリームにも同じ10本制限（`backend/app/services/sse_pubsub.py:23`）がある。**こちらも同じ漏れ方をする** |

---

## §3 仕組み（確定した因果）

1. 画面側の後片付けが**開いている通信を止めない**（`frontend/src/hooks/useSSE.ts:45`・`:104`）。
2. しかも「やめた印」は**次の実行で false に戻される**（`:24`・`:29`・`:70`）ので、
   **取り残されたループが生き続け、独自に再接続まで続ける**（`:90`・`:93-100`）。
3. 1本の接続は**30秒**生きる（実測）。よって effect が作り直されるたびに接続が積み上がる。
4. **10本**に達した時点（実測 t=8.1 秒）で、サーバーが以降すべて **503** を返す
   （`backend/app/services/sse_pubsub.py:23`・`backend/app/routers/meta_inbox.py:1074-1078`）。
5. サーバーが接続数を減らすのは**ストリームの終了を知ったときだけ**（`backend/app/routers/meta_inbox.py:1098`）なので、
   クライアントが切らない限り**枠が空かない**。
6. 取り残された複数のループが毎秒3回つなぎ直し続け（実測 334ms）、
   アプリ全体の上限（毎分300）を数十秒で使い切る → **他の通信が 429**＝PO が見た赤帯。

**この上限はテナント単位**（`backend/app/services/sse_pubsub.py:25` のキーが `(stream, tenant_id)`）。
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
| 6 | effect が作り直される**引き金** | 本番の画面で会話を切り替えた瞬間の要求を直接観測（`Network.requestWillBeSent`） | ✅ **解消済み（§6）**。切り替え1回につき常時接続が1本作られる |
| 7 | 同一ミリ秒の二重発行の原因 | 本番の配信物で React の版を判定＋重なりの内訳を実測 | ✅ **解消済み（§7）**。本番は製品版の React で StrictMode の二重実行は起きない。重なりの正体は設計どおりの2本 |
| 8 | 会話詳細が22回取り直される引き金 | #6 と同じ観測 | ✅ **解消済み（§6）**。切り替え1回につき4回。22回＝22回の切り替え |

**未解決ゼロ確認**: 全て解消済み（§6・§7）。

---

## §5 直し方の筋（引き金が分かったうえで）

接続が積み上がるのは「**effect が作り直されること**」ではなく、
「**作り直されたときに前の接続が残ること**」が原因である（§3 の 1〜3）。
作り直し自体は React では正常な出来事であり、**何度作り直されても1本しか生きない**のが本来の姿。

引き金は §6 で**会話の切り替え**と確定した。よって直しは2段構えにする。

1. **漏れないようにする**（中断を入れる）＝切り替えが何回あっても1本しか生きない
2. **そもそも作り直さないようにする**（渡す関数の同一性を依存から外す）＝切り替えでは張り替えない

1 だけでも上限には達しなくなるが、2 を入れると**切り替えのたびの張り替え自体が消える**ので、
通知の取りこぼしも減る。どちらも `frontend/src/hooks/useSSE.ts` の中で完結する。

---

## §6 引き金の直接観測（2026-12-31・未解明 #6 と #8 の決着）

**取り方**: 端末の Chrome に `adb forward` でつなぎ、本番の画面を**前面に出した状態**で
`Network.requestWillBeSent`（要求が**出た瞬間**に届く）を記録しながら、
**すでに既読の会話**を2回クリックして切り替えた（未読の状態を変えない行を選んだ）。

**結果（切り替え2回の直後に出た要求）**:

| 出た要求 | 回数 | 1回の切り替えあたり |
|---|---|---|
| `/api/v1/conversations/stream` | **2** | **1本** |
| `/api/v1/leads/{id}/messages` | 2 | 1 |
| `/api/v1/leads/{id}/messages/mark-read` | 2 | 1 |
| `/api/v1/leads/{id}` | 2 | 1 |
| `/api/v1/leads/{id}/recipient-language` | 2 | 1 |

**確定した事実**: **会話を1回切り替えるたびに、通知の常時接続が1本あらたに作られる。**
古い接続は中断されないので（§2・§3）、**30秒以内に切り替えを繰り返すと積み上がる**。

**計算が合うこと**: PO のセッションは切り替え 22 回。
常時接続は 22 本要求され、**上限10本まで 200・残りが 503**（実測は 200 が10・503 が95＝再試行を含む）。

**訂正（R4）**: 当初「105 + 88 = 239 とほぼ一致」と書いたのは誤り。
さらに1度目の訂正（「193回・残り46回は未特定」）も**まだ誤っていた**ので、2度目の訂正をする。
1度目の誤りは、**模型の値（基本の4回×22＝88）を実測と混ぜ**、しかも
**`/api/v1/me/permissions` の 24 回を数え落としていた**こと（独立審査が検算して指摘）。

**実測だけで数えた正しい内訳**（§1 の表の値をそのまま足す）:

| パス | 実測 |
|---|---|
| `/api/v1/conversations/stream` | 105 |
| `/api/v1/leads/{id}/messages` | 28 |
| `/api/v1/me/permissions` | 24 |
| `/api/v1/leads/{id}/messages/mark-read` | 22 |
| `/api/v1/leads/{id}` | 22 |
| `/api/v1/leads/{id}/recipient-language` | 22 |
| **合計** | **223** |

実測の総数は **239回**なので、**未特定は16回**（46回ではない）。
**模型の値と実測を混ぜて数えない。** 足し算は実測の表から直接行う。

### 危うく誤った結論を出しかけた記録（消さずに残す）

最初、切り替えた直後に `performance.getEntriesByType('resource')` を見て
「接続は増えていない」と読み違えた。**この記録は通信が完了してから載る**ため、
**開いている最中の接続は見えない**。要求が出た瞬間を捉える方法に切り替えて初めて正しく測れた。
**計測の道具の性質を確かめずに結論を出してはいけない。**

---

## §7 同一ミリ秒の二重発行の決着（未解明 #7）

- **本番の React は製品版**。配信物 /assets/Radio-Dqi-CRRJ.js（本番の配信物・リポジトリ外） に
  `Minified React error #` が含まれる（圧縮された製品版の印）。
  → **`React.StrictMode` による effect の二重実行は本番では起きない**。この説は**否定された**
- 実際に同一ミリ秒で重なっていたものを 113 回ぶん数えた内訳:
  **`/api/v1/conversations/stream` が11組**・`/api/v1/staff/me` が1組。
  stream の重なりは**設計どおりの2本**（外枠用と受信箱用）が同時に張られているだけで、不具合ではない
- PO のセッションで1組だけ見えた `/messages` の重なりは、**113 回の計測で再現しなかった**。
  上限への寄与は2回分であり、主因ではない（**再現しないことを事実として記録する**）

---

## §8 直す前の本番の姿（比較の基準）

**訂正（R1・独立審査で指摘）**: 旧版は「常時接続36回すべて200」と「API総数30回」を
同じ節に書いており、算術的に矛盾していた（36 > 30 はあり得ない）。
これは**測り方が違う2つの測定**を1つの表に混ぜてしまったのが原因。正しくは以下の2つに分ける。

### §8-1 会話を切り替えずに前面で開いたまま測った状態

| 項目 | 実測 |
|---|---|
| 経過 | 90.4 秒 |
| API 総数 | 30 回（毎分約20回） |
| 常時接続 | **6 回すべて 200**・**2本ずつ**・約32秒ごとに張り替え |

### §8-2 そのあと会話の切り替えを含めて測った時点（§8-1 と連続した測定）

| 項目 | 実測 |
|---|---|
| API 総数 | 113 回 |
| 常時接続 | **36 回すべて 200**・**常に2本ずつ** |

**どちらも「切り替えを繰り返さなければ漏れない」ことの根拠。** §8-1 は切り替え無しで漏れないことを、
§8-2 は切り替えを含めても（30秒以内に連続しなければ）2本ずつに収まり漏れないことを示す。
この便の不具合は「**30秒以内に何度も切り替える**」操作（PO の22回切り替え・§6）で現れる。
