# recon: 受信箱の添付画像が多いと「リクエスト数が上限」で開けなくなる

実測時の origin/main SHA: f627b17d8
きっかけ: PO の実機（2026-12-29 08:50 JST・スマホの Chrome・スレッド TLR-00352）。
未読のスレッドを続けて開いていたら、途中から赤帯「リクエスト数が上限に達しました。しばらく時間をおいてから
再試行してください」が出て、本文が1件も表示されなくなった。

## §1 上限の正体（サーバー側）

`backend/app/middleware/rate_limit.py`

| 行 | 値 | 対象 |
|---|---|---|
| :30-31 | `AUTHED_RATE_LIMIT = 300` / `AUTHED_WINDOW_SEC = 60` | 認証済み。**メールアドレス単位**（`:90-93` の `f"user:{user_email}"`）＝同じアカウントならスマホも PC も別タブも合算 |
| :33-34 | `UNAUTHED_RATE_LIMIT = 60` / `UNAUTHED_WINDOW_SEC = 60` | 未認証。**IP 単位**（`:95-98`） |
| :37 | `_SKIP_PATHS` | 除外は `/health` `/metrics` `/docs` `/openapi` `/static` `/api/health` のみ＝**画像の配信も勘定に入る** |

- 判定は `Authorization: Bearer` の中の `email`（`:39-51`）。アクセストークンには `email` が入る
  （`backend/app/auth/self_tokens.py:86-95`）ので、通常の API 呼び出しは 300 回/分の側。
- 超過時は 429 と `Retry-After: 60`（`:102-108`）。
- Redis 不通時は素通し（fail-open・`:68-70`）。
- nginx 側にも別の上限がある: `nginx/nginx.conf:8` の `limit_req_zone ... zone=api rate=30r/s`（IP 単位・秒間）。

## §2 1スレッド開くと何回飛ぶか（画面側）

### 土台 4 回（写真の有無によらない）
`frontend/src/pages/inbox/useInboxState.ts:712-743` の useEffect が、スレッド選択のたびに:
1. `loadMessages`（本文一覧）
2. `markRead`（既読化）
3. `loadLeadDetail`（顧客情報）
4. `GET /leads/{id}/recipient-language`（相手言語の判定・ADR-143）

依存配列の関数は `useCallback` で安定（`:434-466` は `[cache, t]`、`:468-487` は `[cache]`、
`:504-520` は `[setConversations]`）＝**同じスレッドでの再発火ループは無い**（確認済み）。

### 写真1枚につき +1 回（ここが本丸）
`frontend/src/pages/inbox/InboxMessageThread.tsx:298-316`。自社ディスクに保管した添付
（`attachment_url` が `/leads/` で始まるもの）は、`api.getBlob(url)` で**1枚ずつ Authorization 付きで**
取得して objectURL 化している。コメント（`:209-211`）にあるとおり「ヘッダーが要るため img src に直接渡せない」
ことが理由。取得済みは `blobFetchedRef` で再取得しないが、この ref はスレッドが変わると作り直される（`:293-296`）。

→ **1スレッドの費用 = 4 + 自社配信の写真の枚数**。

### 期限切れの写真は +1 回（しかも厳しい方の枠）
`frontend/src/pages/inbox/InboxMessageThread.tsx:331-337`。画像の読み込みに失敗すると
`fetch("/api/v1/leads/.../attachment-url", { credentials: "include" })` を投げる。
これは `frontend/src/lib/api.ts` を通らず **`Authorization` ヘッダーが付かない**＝レート制限は未認証扱いになり、
**IP 単位 60 回/分**の枠を食う（`backend/app/middleware/rate_limit.py:95-98`）。
スクショのスレッドは「メッセージウィンドウが期限切れ（7日）」の古いもので、この条件に当たりやすい。

### 自動更新 4 回/分
`frontend/src/pages/inbox/useInboxState.ts:620-649`。30 秒ごとに `loadConversations` ＋
`loadMessages`（`frontend/src/pages/inbox/inbox.types.ts:12` の `POLL_INTERVAL_MS = 30_000`）。

### 到達する件数（計算）
上限 300 回/分、土台 4 回＋自動更新 4 回/分として、1分間に N 件開くと `4N + 4 ≒ 300`。

| そのスレッドの自社配信画像 | 1件あたり | 1分に開ける件数 |
|---|---|---|
| 0枚 | 4回 | 約74件 |
| 10枚 | 14回 | 約21件 |
| 20枚 | 24回 | 約12件 |
| 40枚 | 44回 | 約6件 |

**測れなかったこと**: 1スレッドあたりの実際の画像枚数。本番 DB の読み取り鍵
（`~/.ssh/salesanchor-reader`）がこの端末に無く、ログ用の鍵（`~/.ssh/salesanchor-logs`）も
`ubuntu@49.212.137.46` で `Permission denied (publickey)` だったため、実測値は取れていない。
上の件数は「1件＝4＋枚数」と上限 300 から出した計算値である。

## §3 上限に当たったときの画面の壊れ方

`frontend/src/pages/inbox/useInboxState.ts:446-458`。一時的な不調として**3回まで見逃す**のは
`TypeError`（通信断）と 502・503 だけで、**429 は入っていない**。よって 1 回で `setMsgError` に入り、
本文が丸ごと消えて赤帯だけが残る。
`frontend/src/lib/api.ts:35` の自動再試行も 502・503・504 のみで、**429 は再試行しない**。
ただし `loadMessages` は例外を投げ直さないので自動更新の間隔は延びず、**次の 30 秒の更新で自然に復帰する**。

## §4 いまの保管と配信

- 実体は**サーバーのローカルディスク**。`ATTACHMENT_ROOT`（既定 `/data/attachments`）配下
  （`backend/app/routers/leads.py:1550-1556`）。正本の記録は `lead_attachments` 表の `file_path` 列。
- 配信口は `GET /leads/{lead_id}/attachments/{attachment_id}`（`backend/app/routers/leads.py:1512-1569`）。
  - 権限 `messaging.view` で保護（`:1514`）
  - `WHERE id = :id AND lead_id = :lead_id AND tenant_id = :tenant_id`（`:1538-1543`）＋ RLS
  - `FileResponse` で返し、`Cache-Control: private, max-age=3600`（`:1565-1569`）
- 外部（Meta・Discord）の画像は CDN の URL を持つだけで、期限切れ時に
  `GET /leads/{id}/messages/{message_id}/attachment-url` が新しい URL を取り直す（`:1572-` 以降）。
- 置き場のボリューム `attachments_data` は **backend にだけ**マウントされている
  （`docker-compose.yml:171, 389`）。**nginx には渡っていない**（nginx のマウントは
  `docker-compose.yml:15-22` の設定ファイルと htpasswd だけ）。
- `nginx/nginx.conf` に `secure_link` の記述は**無い**（grep 0 件）。

## §5 外部の一次情報（事例と原因）

### 成功している型: 期限付き署名URL ＋ ブラウザ直読み
- AWS S3 の presigned URL は、コンソールで 1 分〜12 時間、SDK/CLI で最大 7 日の期限を設定できる。
  期限は「署名に使った資格情報が失効した時点」でも切れる。
  <https://docs.aws.amazon.com/AmazonS3/latest/userguide/using-presigned-url.html>
- Google Cloud CDN の署名URL の公式説明。**「署名付きと署名なしの応答は別々にキャッシュされる」**
  ＝署名が変わるたびにキャッシュの項目が別になる。期限は「用途に対して可能な限り短く」、
  「有効期限が長いほど、渡した相手が他人に共有してしまう危険が増す」、
  **「配布後の署名URLは期限前に取り消せない」**（鍵を消して新規発行を止めるしかない）。
  <https://docs.cloud.google.com/cdn/docs/using-signed-urls>
- nginx には期限付きリンクの標準部品 `ngx_http_secure_link_module` がある。
  期限は Epoch 秒、`$secure_link` が `""`（不一致）/`"0"`（期限切れ）/`"1"`（有効）を返す。
  公式の式は `"$secure_link_expires$uri$remote_addr secret"`＝**秘密を末尾**に置く形。
  <https://nginx.org/en/docs/http/ngx_http_secure_link_module.html>
  この部品は「nginx.org の公開ビルドと OS ベンダのパッケージ、NGINX Plus に含まれる」と明言されている。
  <https://www.f5.com/company/blog/nginx/securing-urls-secure-link-module-nginx-plus>

### 失敗した事例と、その原因
- **Railway（2026-03-30・公式のインシデント報告）**。CDN の設定変更で、CDN を切っていたドメインにも
  キャッシュが効いてしまい、**52 分間**、認証済みの応答が別の利用者に配られた（対象は全ドメインの約 0.05%）。
  原因は「明示的なキャッシュ指定の無い GET 応答が既定でキャッシュされた」こと。
  対策は「本番前にキャッシュ挙動の試験を足す」「CDN の展開を分単位でなく時間単位に遅くする」。
  <https://blog.railway.com/p/incident-report-march-30-2026-authenticated-user-data-cached>
- **共有キャッシュの原則（MDN）**。`private` は「ブラウザだけに保存してよい」、`public` は共有キャッシュにも保存可。
  **`Authorization` 付きの応答は既定で共有キャッシュに保存されないが、`public` を付けるとその制限が外れる**。
  ログイン後の個人向けの内容には `private` を付けるべきで、怠ると共有キャッシュ経由で個人情報が漏れる。
  <https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Cache-Control>
- **署名のたびに URL が変わるとキャッシュが効かなくなる**。上記 Google Cloud CDN の
  「署名ごとに別のキャッシュ項目になる」が根拠。毎回署名し直す設計にすると、
  ブラウザにとっては毎回別の画像に見え、通信が減らない。

## §6 我々への当てはめ（事実の突き合わせ）

- 我々は **CDN を使っていない**（nginx が直接配る）。よって Railway 型の事故の舞台は「共有キャッシュ」ではなく
  nginx の `proxy_cache` と、間に入る企業プロキシ。**`public` にしないことが決定的**。
- いまの配信口は既に `Cache-Control: private, max-age=3600`（`backend/app/routers/leads.py:1568`）なので、
  **同じ画像の2回目以降はブラウザのキャッシュが効き、通信は発生しない**。
  今回の事象は「未読を次々に開く」＝**毎回が初回**だったため、キャッシュが効かなかった。
- 上限に当たったのは 300 回/分（認証済み）の枠。期限切れ画像の取り直しは 60 回/分（IP）の枠で、
  こちらはもっと少ない回数で当たる。
