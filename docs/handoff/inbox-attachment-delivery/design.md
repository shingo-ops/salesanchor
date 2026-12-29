# design: 受信箱の添付画像を「期限付きの住所」で配る（上限で開けない不具合の根治）

起点 origin/main SHA: f43fd0243
recon: docs/handoff/inbox-attachment-delivery/recon.md
きっかけ: PO 実機 2026-12-29 08:50 JST の不具合報告と、「マルチテナント提供の前に直す」という PO の判断。

## §0 KGI（この仕事で達成すること）

**写真の多いスレッドを続けて開いても「リクエスト数が上限」で開けなくなることが無い。**
そのうえで、複数の会社・複数の人が同時に使っても、他社の画像が見えない。

機械で測れる判定（受け入れ基準の表に再掲）:
1. スレッドを1件開くときの API 回数が、**写真の枚数に比例しない**（土台の4回のまま＝一定）
2. 画像の取得が**レート制限の勘定に入らない**
3. **2回目にブラウザのキャッシュが効くための前提が満たされている**（署名付きの住所が
   1回目と2回目で1バイトも変わらない＝期限の丸めが効いている・`Cache-Control:
   private, max-age=3600` で `public` が付かない）。**実際に2回目の通信が0件になる
   ことは画面検査では測れない**（§8 判断9。Playwright の `page.route()` はモックした
   URL のブラウザキャッシュを無効化する仕様のため）。ここは **PO の実機確認**
   （開き直したとき写真が即座に出る）で見る
4. 他テナント・他リードの画像の住所を叩いても**配信されない**
5. 期限を過ぎた住所は**配信されない**

## §1 いまの構造と、なぜ壊れるか（recon の要約）

- 上限は認証済み **300回/分（アカウント単位・全端末合算）**／未認証 **60回/分（IP単位）**
  （`backend/app/middleware/rate_limit.py:30-34, 90-98`）。画像の配信も勘定に入る（除外は6パスのみ・`:37`）。
- 1スレッド開く費用は **4回＋自社配信の写真の枚数**
  （土台 `frontend/src/pages/inbox/useInboxState.ts:712-743`、画像 `frontend/src/pages/inbox/InboxMessageThread.tsx:298-316`）。
- 画像を1枚ずつ取りに行く理由は **「合言葉（Authorization）が要るので `img src` に直接渡せない」**
  （`frontend/src/pages/inbox/InboxMessageThread.tsx:209-211`）。**ここが設計の急所**。
- 429 は「一時的な不調」の仲間に入っていないため、1回で本文が丸ごと消える
  （`frontend/src/pages/inbox/useInboxState.ts:446-458`、`frontend/src/lib/api.ts:35`）。

## §2 直し（2段階）

### 段1（応急・この便ではやらない。別便として先に出すか PO 判断）
429 を「一時的な不調」と同じ扱いにし、本文を消さずに `Retry-After` の秒数だけ待って取り直す。
- 変える場所: `frontend/src/pages/inbox/useInboxState.ts:446-458` の `isTransient` の判定と、
  `frontend/src/lib/api.ts:35` の再試行対象
- 効き目: 見える症状（真っ白＋赤帯）が消える。**回数は減らないので根治ではない**
- 規模: 小（数行）。先に出すと、段2 の工事中も PO が困らない

### 段2（根治）署名付き・期限付きの住所を発行し、`img src` で直接読ませる

#### 2-1 住所の発行（サーバー）
メッセージ一覧を返すときに、各添付に対して**その場で計算した**署名付きの住所を含めて返す。

- 署名は **HMAC-SHA256**（社内の前例＝`backend/app/services/registration_token.py:33-45`。
  **当初 `backend/app/routers/viewer.py` と書いていたのは誤りで、現物で確かめて訂正した**）
- 署名の対象に **tenant_id・lead_id・attachment_id・expires** を含める（§4 の分離をここで担保する）
- **DB には保存しない**（正本は `lead_attachments` の行のまま。住所はそこから毎回導出する＝SSOT を崩さない）
- **期限は時刻を丸める**（例: 1時間単位に切り上げ）。毎回違う住所を出すと、ブラウザから見て毎回別の画像になり
  キャッシュが効かない（§「外部・過去事例」の Google Cloud CDN の根拠）

#### 2-2 配信（2案。PO 判断を仰ぐ）

| | 2a: nginx が直接配る | 2b: FastAPI が署名を検査して配る |
|---|---|---|
| 速さ | **最速**（Python を通らない） | 署名の検査とファイル送出のぶん Python を通る |
| 同時に多人数 | 強い（nginx は静的配信が本職） | backend のワーカーを消費する |
| 必要な工事 | `docker-compose.yml` に **attachments ボリュームを nginx へマウント**（いまは backend だけ・`:15-22, 171, 389`）＋ `nginx/nginx.conf` に `secure_link` の区画を足す | バックエンドに無認証の口を1つ足すだけ。配置の変更なし |
| 部品の有無 | `ngx_http_secure_link_module` は nginx.org の公開ビルドに含まれる（§外部事例）。**本番で `nginx -V` を実行して現物で確認してから採用する** | 追加の部品は不要 |
| 署名の強さ | nginx は **MD5**（公式の式は秘密を末尾に置く形） | **HMAC-SHA256** を自分で選べる |
| 戻しやすさ | 配置も設定も変わるので戻す手数が多い | 口を1つ消すだけ |

**推し: 先に 2b を出し、実測してから必要なら 2a に進む。**
理由は3つ。(1) 2b でも KGI の5項目は全部満たせる（回数の比例が消え、キャッシュが効き、勘定から外れる）。
(2) 配置（compose）を変えないぶん本番を壊す危険が小さく、戻すのも容易。
(3) 2a が要るかどうかは「backend のワーカーが画像で詰まるか」の実測で決めるべきで、
いま決め打ちする根拠が無い（**推測で先に重い工事をしない**）。

#### 2-3 レート制限の扱い
署名付きの配信パスを `backend/app/middleware/rate_limit.py:40` の `_SKIP_PATHS` に足す。
**勘定から外す代わりの防御は「署名＋短い期限」**（署名が無ければそもそも配信されない）。
nginx 側の秒間制限（`nginx/nginx.conf:8` の 30r/s）は**外さない**＝大量取得の歯止めは残す。

#### 2-4 キャッシュの指定
`Cache-Control: private, max-age=3600` を**維持する**（いまと同じ・`backend/app/routers/leads.py:1568`）。
**`public` にしない**。理由は §「外部・過去事例」の Railway の事故と MDN の原則。

#### 2-5 画面側
`frontend/src/pages/inbox/InboxMessageThread.tsx:298-316` の Blob 取得と objectURL の管理を**丸ごと削除**し、
`<img src={署名付きの住所}>` にする。`:331-337` の期限切れ時の取り直しは、
**`frontend/src/lib/api.ts` 経由（Authorization 付き）に直す**（いまは合言葉が付かず 60回/分の枠を食っている）。

## §3 やらないこと

- 上限値（300）の引き上げ。原因が残るうえ、会社が増えるほど効かなくなる
- 外部（Meta・Discord）の CDN 画像の扱いの変更。あちらは元から `img src` で直接読んでいる
- 画像の保管先そのものの変更（S3 等への移行）。別の大きな話で、本件の解決に必須ではない
- `public` キャッシュ・CDN の導入（§外部事例の事故の型にそのまま乗るため、やるなら別便で設計する）
- 画像の縮小版（サムネイル）の生成。効果は大きいが本件とは別の便

## §4 マルチテナントの安全（崩してはいけない線）

いまの分離は「権限 `messaging.view` ＋ `WHERE lead_id AND tenant_id` ＋ RLS」
（`backend/app/routers/leads.py:1514, 1538-1543`）。署名方式でもこれを**落とさない**。

- 署名の対象に tenant_id と lead_id を含め、配信時に**署名の中身と DB の行を突き合わせる**
- 住所を推測で組み立てても署名が合わない＝他社の画像は出ない
- 削除済み・実体が無い添付は従来どおり 404（`backend/app/routers/leads.py:1553-1562` と同じ検査を通す）
- `private` 固定なので、間に入るプロキシが他人に配ることはない
- **【2026-12-29 独立審査2巡目・N4】署名口は `get_current_tenant`（≒認証の内側）を通らない
  ため、テナントの有効性（`is_active`）検査が掛からない**。発行済みの住所は、
  テナント停止後・`messaging.view` 剥奪後も、その住所の期限（最長2時間・§8 判断4）
  いっぱいまで配信され続ける＝**権限・契約状態の変更が配信に反映されるまで最長2時間
  遅れる**。寿命の最長が2時間であること自体は §8 判断4 に既に記録済みだが、
  「権限の反映が遅れる」ことは安全に関わる取引なのでここに明記する。
  即時停止が必要な事故対応は、本便の署名の仕組みでは対応できない
  （鍵のローテーション＝`AUTH_JWT_SECRET` の入れ替えでも、`AUTH_JWT_SECRET_PREVIOUS`
  が旧鍵を受け続けるため同様に即時には止まらない）。

## §5 検査

- 単体: 署名の生成と検証（正しい署名は通る／tenant_id を書き換えた署名は落ちる／期限切れは落ちる）
- 単体: 画面が `<img src>` を使い、Blob 取得を**していない**こと（回数が枚数に比例しないことの守り手）
- 結合: 他テナントの attachment_id で発行した住所が 403/404 になること
- 回数の実測: 写真 N 枚のスレッドを開いたときの API 回数が **N に依らず一定**であること
  （Playwright の画面検査でリクエスト数を数える）
- `npx tsc --noEmit` 0件 / `npm run check:all` 全項目 exit 0 / pytest

## 外部・過去事例の参照と我々への応用

| 事例 | 出典 | 何が起きたか／何が分かるか | 我々への応用 |
|---|---|---|---|
| **成功の型**: S3 presigned URL | <https://docs.aws.amazon.com/AmazonS3/latest/userguide/using-presigned-url.html> | 期限はコンソールで1分〜12時間、SDK で最大7日。署名に使った資格情報が失効すれば URL も失効 | 期限は**1時間**にする。長くしない |
| **成功の型**: Google Cloud CDN の署名URL | <https://docs.cloud.google.com/cdn/docs/using-signed-urls> | 「署名付きと署名なしの応答は別々にキャッシュされる」＝**署名ごとに別のキャッシュ項目**。期限は「可能な限り短く」。**配布後は期限前に取り消せない** | **期限を1時間単位に丸めて住所を安定させる**（§2-1）。丸めないとキャッシュが効かず、回数が減らない |
| **成功の型**: nginx `secure_link` | <https://nginx.org/en/docs/http/ngx_http_secure_link_module.html> ／ <https://www.f5.com/company/blog/nginx/securing-urls-secure-link-module-nginx-plus> | 期限付きリンクの標準部品。公式の式は**秘密を末尾**に置く。nginx.org の公開ビルドに含まれる | 2a を採るなら公式の式をそのまま使う。採用前に本番で `nginx -V` を実行して**現物で確認**する |
| **失敗事例**: Railway 2026-03-30 | <https://blog.railway.com/p/incident-report-march-30-2026-authenticated-user-data-cached> | CDN の設定変更で、キャッシュを切っていたドメインにも効いてしまい、**52分間**、認証済みの応答が別の利用者に配られた（全ドメインの約0.05%）。原因は「キャッシュ指定の無い GET が既定でキャッシュされた」 | **`public` にしない**／**キャッシュ指定を省略しない**（必ず `private` を明示）。CDN は本件では導入しない |
| **失敗の原則**: 共有キャッシュと `Authorization` | <https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Cache-Control> | `Authorization` 付きの応答は既定で共有キャッシュに入らないが、**`public` を付けるとその保護が外れる**。ログイン後の個人向け内容には `private` が要る | 署名方式では Authorization が付かなくなるので、**`private` の明示がいっそう重要**。§2-4 で固定 |
| **失敗の型**: 署名のたびに URL が変わる | 上記 Google Cloud CDN | 署名ごとに別のキャッシュ項目になるため、毎回署名し直すとキャッシュ命中率が落ちる | §2-1 の「期限の丸め」でこれを避ける。**検査では「署名付き住所が1バイトも変わらないこと」を測る**（通信そのものの0件化は §8 判断9の理由により画面検査では測れない） |

## 維持の仕組み

- 守り手: 「画面が Blob 取得をしていない」単体テストと、「回数が枚数に比例しない」画面検査。
  元の作りに戻すと赤になる
- 守り手: 署名の検証の単体テスト（他テナント・期限切れが落ちること）
- `Cache-Control` に `public` を入れないことは、配信の単体テストで応答ヘッダを突き合わせて守る

## 受け入れ基準

PO の作業は2つまで・声でできること。

| 基準 | 検証方法 |
|---|---|
| 写真の多い未読スレッドを**続けて30件開いても**赤帯が出ない | PO がスマホで実機確認（声で合否）＋ 回数を数える画面検査 |
| 写真がこれまでどおり表示され、拡大もできる | PO が実機確認（声で合否）＋ 画面検査 |
| 同じスレッドを開き直すと**写真が即座に出る**（キャッシュが効いている） | キャッシュが効くための前提（署名付き住所が1バイトも変わらない・`Cache-Control: private, max-age=3600` で `public` なし）を画面検査＋backend単体試験で検証。**実際に通信が0件になることは PO の実機確認**（§8 判断9） |
| 他社・他リードの画像が見えない | 結合テスト（他テナントの id で発行した住所が 403/404） |
| 期限切れの住所は配信されない | 単体テスト |

PO への頼み方: 本番反映後に「未読を続けて開く」「写真が出る」の2点を見てもらい、声で合否を伝えてもらう。

## 継続（この便の後）

| # | 内容 |
|---|---|
| E1 | 2a（nginx が直接配る）へ進むかを、backend のワーカー占有の実測で判断する |
| E2 | サムネイル（縮小版）の生成。通信量そのものを減らす |
| E3 | 期限切れ画像の取り直し（`frontend/src/pages/inbox/InboxMessageThread.tsx:331-337`）を `frontend/src/lib/api.ts` 経由に統一した後、60回/分の枠に入る通信が他に無いか棚卸しする |
| E4 | **【2026-12-29 独立審査2巡目・N5】自社配信画像の代替表示（プレースホルダ）が無くなった**。§8 判断3（H1 の直し）で自社配信の画像に `onError` を付けないようにした副作用で、読み込み失敗時のプレースホルダ表示の経路も一緒に無くなった。長時間（2時間超）開きっぱなしのタブでは住所の期限切れ後、ブラウザの壊れた画像アイコンが出る（タブを開き直せば新しい住所で復旧する）。本便では直さない（H1 の危険除去を優先）。次の便で、自社配信専用の軽い代替表示（`onError` で CDN 取り直しを呼ばない静的なプレースホルダ）を足す |

## §7 設計判断（2026-12-29 確定・Opus）

この便を出すにあたり、設計で未決だった点を現物で裏を取って確定した。**実装役はこの節に従う。**

### 判断1: 配信は **2b（FastAPI が署名を検査して配る）** を採用する

§2-2 の推しのとおり。2a（nginx が直接配る）は `docker-compose.yml`（配置）と `nginx/nginx.conf` を
変えるため本番を止める危険が大きく、必要かどうかは実測で決めるべきで、いま決め打ちする根拠が無い。
2b でも §0 の KGI 5項目は全部満たせる。2a へ進むかは継続 E1（ワーカー占有の実測）で判断する。

### 判断2: 署名の鍵は**新しい秘密を増やさない**（既存の `AUTH_JWT_SECRET` から導出する）

現物で確かめた事実:
- 本番に既にある秘密は `AUTH_JWT_SECRET`（`.github/workflows/deploy.yml:390` で VPS の `.env` に入る）
- 失効の前後を見越した `AUTH_JWT_SECRET_PREVIOUS` も既にある（`:388` 近辺と同じ形）

やり方:
- 署名鍵は `HMAC-SHA256(AUTH_JWT_SECRET, "inbox-attachment-url-v1")` で**導出**する
  （用途ごとに鍵を分ける＝JWT の鍵をそのまま使い回さない）
- **検証時は `AUTH_JWT_SECRET_PREVIOUS` から導出した鍵でも受ける**（既存の JWT と同じ扱い）。
  鍵を入れ替えた瞬間に、開きっぱなしの画面の写真が割れないようにするため
- 新しい環境変数を**足さない**。よって **`.github/workflows/deploy.yml` を触らない**（危険パスに当たらない＝区分が軽くなる）
  し、PO に秘密の設定を頼む必要も無い

この判断の理由: 新しい秘密を増やすと `.github/workflows/deploy.yml`（危険パス）の変更と PO の手作業が要り、
さらに「秘密に触る作業は1セッションだけ」の制約に引っかかる。根治に必要のない危険は負わない。

### 判断3: 期限は **1時間・時刻を1時間単位に丸める**（§2-1 のとおり）

丸めないとブラウザから見て毎回別の画像になり、§0 の判定3（2回目は通信ゼロ）が成立しない。
**検査では「署名付き住所が1バイトも変わらないこと」を必ず測る**（推測で「効くはず」と書かない）。
通信そのものが0件になることは画面検査では測れない（§8 判断9）。

## §8 独立審査の指摘を受けた設計の追補（2026-12-29・Opus）

§7 の判断に基づいて実装した版（PR 提出時点）に対し、独立審査が REQUEST_CHANGES を出した。
指摘の BLOCKER 分は、設計担当（Opus）が自ら現物で裏取りし、**事実と認めた**。
以下に、確認した事実と、それを踏まえた設計判断を省略せず記録する。

### 独立審査が指摘し、現物で裏取りした事実

| # | 事実 | 根拠（現物で実行して確認） |
|---|---|---|
| B1 | 新設の署名口は**認証の内側**にある。`<img src>` は Bearer を付けないので必ず 401 | `backend/app/main.py:441-443` の `dependencies=[Depends(get_current_tenant)]` は**その router の全ルートに掛かる** |
| B2 | CI の「生 `SET search_path` 検出」に抵触 | `grep -rn "execute.*SET search_path" backend/app/ \| grep -v dependencies.py` → `backend/app/routers/leads.py:1655`（追補前の行番号）の1件がヒット |
| B3 | API 契約の検査が落ちる | `grep -c "attachments/signed" frontend/api-contract/openapi.json` → 0 |
| H1 | 期限切れの取り直しが **DB の添付の目印を壊す**（表示不能が永続化） | `frontend/src/pages/inbox/InboxMessageThread.tsx` で全画像に `onError` が付いた（旧コードでは自社保管の枝に `onError` は無かった）→ `backend/app/routers/leads.py` の `get_message_attachment_url` が `attachment_url` を Discord CDN の URL で UPDATE する |
| H2 | 期限は「切り上げ」なので最短1秒になり得る | `backend/app/services/inbox_attachment_url.py` の `((now//3600)+1)*3600` |
| M1 | `AUTH_JWT_SECRET` が空なら誰でも偽造できる | `verify_signed_attachment_request` で空を弾いているのは previous だけだった |
| M2 | 非ASCII の `sig` を渡すと `hmac.compare_digest` が `TypeError` を投げ、500 になり得る | 実装を読んで確認 |
| M3 | フロントの守り手が、旧コード（Blob 取得）に戻しても緑のまま（＝実質ガードになっていない） | テストの入力が常に新形式の URL のみだった |
| B4 | 試験のURLが二重 prefix（`build_signed_attachment_path` が既に `/api/v1` を含むのに、試験側で `f"/api/v1{path}"` と足していた） | `backend/tests/test_attachment_serve_signed.py` を読んで確認 |
| B5 | 画面検査 `frontend/tests-e2e/visual-language/inbox-attachment-delivery-api-count.spec.ts` の `isJsonApiCall` が `pathname.startsWith("/attachments/signed/")` を見ていたが、実際の pathname は `/api/v1/attachments/signed/...`。常に不一致＝判定1・2は必ず赤、判定3は中身を見ずに常に真 | spec を読んで確認 |

### 判断1（B1）: 署名口は**認証なしの別 router に切り出す**

社内に前例がある: `backend/app/main.py` の `registration_tokens.public_router`・`public_staff_avatars.public_router`
（どちらも `prefix="/api/..."`・認証 dependencies なしで include）。これに倣い、署名口だけを
**独立した router**（`backend/app/routers/attachments_signed.py`・`public_router`）に移し、
`backend/app/main.py` で**認証依存を付けずに** include する。`leads.router` には残さない。

- 移したあと、**未認証で 200 が返ることを必ず検査で確かめる**。既存の `client` フィクスチャは
  `get_current_user`/`get_current_tenant` を override しているため、override を効かせない
  専用クライアント（`unauthenticated_client`）を用意し、そちらで検査する
  （`backend/tests/test_attachment_serve_signed.py::test_signed_endpoint_requires_no_authorization_header`）
- レート制限の除外パス（`_SKIP_PATHS`）はパス文字列自体（`/api/v1/attachments/signed`）を変えていないため、
  移設後も一致を維持

### 判断2（B2）: 生の `SET search_path` をやめ **`set_tenant_context(db, tenant_id)` を使う**

`backend/app/auth/dependencies.py` の `set_tenant_context` が正本。docstring に
「この関数を経由せず生の `SET search_path` を書いてはいけない」と明記されている。
3行の複製（search_path・app.tenant_id・app.is_operator）はこの1行の呼び出しに置き換える。
正本1つの原則に沿う。

### 判断3（H1）: **自社保管の画像に `onError` を付けない**

旧コードでは自社保管の画像に `onError` は無かった。本便で新たに足した結果、
DB の目印（`meta_messages.attachment_url`）を壊す経路ができていた。
`onError`（`handleAttachmentError`）は**外部CDNの画像だけ**に付ける（＝旧来の責務に戻す）。
署名付きの住所は判断4で寿命を十分長くするため、取り直しは不要。
これは機能追加ではなく、本便が作り込んだ危険の除去である。

### 判断4（H2）: 期限は**1時間単位に丸めたうえで、もう1枠足す**

`((now // 3600) + 2) * 3600` にする。寿命は**最短1時間・最長2時間**になり、
住所は1時間単位で安定（キャッシュが効く）という §2-1 の狙いも保つ。
`Cache-Control: max-age=3600` が住所の寿命を超えない関係も守られる。

### 判断5（M1）: **鍵が空なら fail-closed**（現在鍵も弾く）

`current` が空文字のときは検証候補に入れない。候補が1つも無ければ検証は必ず False、
発行側（`build_signed_attachment_path`）は `SigningSecretMissing` という明確な例外で落とす。

- 開発環境で `AUTH_JWT_SECRET` 未設定なら画像が出なくなるが、「黙って偽造可能」より
  「見えないと分かる」方が安全。この判断をモジュールの docstring にも明記する
- 旧実装はモジュールの説明文が fail-closed であるかのように読めるのに実装が違っていた
  （記述と実装の食い違い）。本追補で説明と実装を一致させた

### 判断6（M2）: `sig` は**hex 64桁の形を先に検査**して弾く（403）

`hmac.compare_digest` は非ASCII文字列を渡すと `TypeError` を投げる。この口はアプリの
レート制限から外してある（§2-3）ため、500 を出し続けられる状態を放置しない。
`^[0-9a-f]{64}$` に一致しない `sig` は、比較に進む前に即座に無効と判定する。

### 判断7（B3・B4・B5・M3）: 検査を本物にする

- **B3**: `frontend/api-contract/openapi.json` は `backend/tools/export_openapi.py`
  （python3.12 + 全依存が要る）でしか正しく再生成できない。この端末の環境制約
  （measurement.md §3 と同根）によりこの便の作業時点では再生成できていない。
  CI（`API Contract Check`）が赤を出すので、その diff を取得して反映する
- **B4**: `backend/tests/test_attachment_serve_signed.py` の `f"/api/v1{path}"` をやめ、
  `build_signed_attachment_path` が返す絶対パスをそのまま使う
- **B5**: 画面検査の `isJsonApiCall` を実際の pathname（`/api/v1/attachments/signed/...`）に合わせる
- **M3**: フロントの守り手に、旧形式（`/leads/...`）の `attachment_url` を与えても
  `api.getBlob` が呼ばれないことを確かめる本数を足す（旧コードに戻したら赤くなることの裏取り）

### 判断8: 受け入れカード（`docs/handoff/inbox-attachment-delivery/card.md`）を揃える

他便（`docs/handoff/supplier-rules-page-fixes/`）に倣い、PO の作業が2つまで・声でできる形で書く。

### 判断9（2026-12-29 追補・Opus）: 判定3を「キャッシュが効くための前提」の検査に組み替える

CI（PR #6044）で画面検査 `inbox-attachment-delivery-api-count.spec.ts` の判定3
（「同じスレッドを開き直すと添付の配信口は0件」）が落ち、実装役が一次情報で真因を
確定した。地の事実（現物で裏取り済み）:

- `frontend/node_modules/playwright-core/types/types.d.ts:4063`（`page.route()`）・
  `:9351`（`context.route()`）に **"Enabling routing disables http cache."** と明記されている
- `tests-e2e/utils/api-mock.ts` の `mockApi()` は署名付き配信口を `page.route()` で
  mock しているため、その URL のブラウザ HTTP キャッシュは**常に無効**になる。
  `Cache-Control` をいくら正しく返しても、Playwright で mock している限り2回目は
  必ずネットワークに出る（実測でも route ハンドラ側の呼び出し回数が2回目に
  本当に3→6へ増え、`secondOpenAttachmentCalls` に本物の3件が載っていた）

つまり「2回目の通信が0件であること」は**この検査手法では原理的に測れない**。
測れないものを測ったと書くことは禁止（`docs/ai-agents/lessons.d/evidence-first-no-speculation.md`
の精神）なので、判定3を次のとおり組み替える。

**組み替え後の判定3（守るもの）**:
1. **フロント側**: 同じスレッドを開き直しても、各添付の `<img src>`（署名付き住所）が
   1回目と2回目で**1バイトも変わらない**こと（`inbox-attachment-delivery-api-count.spec.ts`）。

   **【2026-12-29 独立審査2巡目・N2】訂正**: この行に当初「これは §2-1『期限の丸め』が
   効いている証拠であり、我々が作り込んだ部分なので測る意味がある」と書いたのは**設計担当
   （Opus）の誤り**。消さずに訂正を残す。
   実際には、画面検査のモック（`signedUrl()`、`inbox-attachment-delivery-api-count.spec.ts`）は
   `expires=9999999999&sig=dummy-<id>` という**固定文字列**を返すだけで、
   `_rounded_expiry()`（`_EXPIRY_ROUND_OFFSET` による丸め）を一切呼んでいない。
   そのため `_EXPIRY_ROUND_OFFSET` を変えても、丸めそのものを無くしても、このフロント側の
   検査結果は変わらず緑のまま（丸めのロジックとは無関係に判定している）。
   この検査が実際に測れているのは「**フロントが `src` を書き換えない**
   （`InboxMessageThread.tsx` が Blob 化・objectURL 化・キャッシュバスターの付与を
   しない）」ことだけ。**丸めの安定性（同じ1時間枠内なら毎回同じ署名になること）自体は
   backend の単体試験 `test_rounded_expiry_is_stable_within_the_hour`
   （`backend/tests/test_inbox_attachment_url.py`）で担保する**。
2. **backend側**: `Cache-Control: private, max-age=3600` が付き `public` が入らないことは
   既に `backend/tests/test_attachment_serve_signed.py::test_signed_success_returns_file`
   が担保している。画面側では**重複させない**（担保する場所は backend 側、と明記する）

**測れないまま残すもの**: 「実際に2回目の通信が0件になる」こと自体。§0 KGI 判定3・
受け入れ基準の表に「PO の実機確認（開き直したとき写真が即座に出る）で見る」と明記した。
黙って消さず、どこで担保するかを書く。

**採らなかった案**: 署名付き配信口だけ `page.route()` を使わず実物のローカル HTTP
サーバーを別途立てて本物のブラウザキャッシュを検証する案（案ii）は**採らない**。
得られる確証（「0件になる」の自動検証）に対して工事（別サーバーのライフサイクル管理・
same-origin の作り込み）が重く、§0 の他の判定（回数が枚数に比例しない・レート制限の
勘定に入らない）は現状の検査で既に担保できているため、費用対効果が合わない。

**一般則として記録**: `page.route()`／`context.route()` で mock した URL は、
ブラウザの HTTP キャッシュが丸ごと無効化される（Playwright 公式仕様）。
**「ブラウザのキャッシュが効くこと」自体を画面検査（page.route ベース）で直接検証する
設計は、他の便でも同じ罠を踏む**。次に同種のキャッシュ検証が要る便では、
「キャッシュが効くための前提（住所・ヘッダの安定性）」止まりで設計し、
「実際に通信が発生しないこと」は PO の実機確認かユニットテスト（Service Worker 等、
mock 不要な層）に委ねること。

## §9 関連 ADR（相互参照）

PR 本文の「対象ADR」で宣言した 4 本と、この便との関係。**宣言だけで中身の関係を書かないと、
後から読む人がなぜその ADR を見るべきか分からない**ため、理由まで書く。

| ADR | 何を決めているか | この便との関係 |
|---|---|---|
| **ADR-072**（tenant schema prefix enforcement） | テナントごとのスキーマ名の付け方と、その強制 | 無認証の配信口でも RLS を効かせるため、署名で検証済みの `tenant_id` から `set_tenant_context` を呼んでスキーマを切り替える（§2-2・§8 判断2）。スキーマ名の組み立ては ADR-072 の正本（`app/auth/dependencies.py`）に委ねる |
| **ADR-131**（tenant context auto reset） | テナント文脈を接続の返却前に必ず消すこと | 本便の配信口は認証の依存を通らないため、文脈の後始末を自前で持たない。`get_db` の `finally` が `clear_tenant_context` する ADR-131 の仕組みにそのまま乗る（＝接続プール越しの汚染なし） |
| **ADR-1013**（self-hosted auth and passkey） | 自前認証の鍵（`AUTH_JWT_SECRET` / `AUTH_JWT_SECRET_PREVIOUS`）の持ち方 | 署名鍵を**新しい秘密を増やさずに** `HMAC-SHA256(AUTH_JWT_SECRET, "inbox-attachment-url-v1")` で導出し、検証は previous 由来の鍵でも受ける（§7 判断2）。鍵の入れ替え手順は ADR-1013 の運用に従う |
| **ADR-1015**（autonomy B 類・PO 承認不要） | B 類の変更は PO 承認なしで進めてよい範囲 | 本便の区分 B-1 の根拠。危険パス（migrations・deploy.yml・workflows・本番 scripts）に当たらず、`deploy.yml` も secrets も触らないことを §7 判断2・§3 で担保している |
