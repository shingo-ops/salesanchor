# recon — 自社配信画像の代替表示（継続 E4）

**仕事名**: 自社配信画像の代替表示（継続 E4）
**日付**: 2026-12-31
**対象ADR**: ADR-067, ADR-1015, ADR-1071
**担当**: architect

---

## §0 なぜこの仕事か

2026-12-30 に本番反映した受信箱の添付配信の便（`docs/handoff/inbox-attachment-delivery/design.md`）で、
独立審査の指摘 H1（期限切れ時の取り直しが DB の `attachment_url` を上書きし、表示不能が永続化する経路）を
除くために、**自社配信の画像から `onError` を外した**。その副作用として
**読み込み失敗時の代替表示が無くなった**（同審査の指摘 N5）。同設計書の継続 E4 として次便送りにしたもの。

**この recon は一度誤った版で書きかけて作り直している。** 最初に読ませた参照用リポジトリ
`/root/sa-main-ro` の作業ツリーが `26b6fd070`（PR #5869 時点）のまま遅れており、
**PR #6044 の変更が1行も入っていない版**を読んでいた。更新後（`2884036db`）に全件読み直した。
失敗の記録を消さないため §4 に経緯を残す。

---

## §1 file:line 引用表（すべてこの PR のブランチ起点で確認）

| 引用先 `path:line` | 確認内容 |
|-------------------|---------|
| `frontend/src/pages/inbox/InboxMessageThread.tsx:34` | `SELF_HOSTED_SIGNED_URL_PREFIX = "/api/v1/attachments/signed/"` の定義 |
| `frontend/src/pages/inbox/InboxMessageThread.tsx:38` | `isSelfHostedSignedUrl()` の定義（自社配信と外部CDNの判定） |
| `frontend/src/pages/inbox/InboxMessageThread.tsx:609` | 自社配信の枝の入口。ここから 619 行までが `<img>` 本体（`:614-620`）で **`onError` が無い**＝失敗を検知する手段が一切ない |
| `frontend/src/pages/inbox/InboxMessageThread.tsx:621` | 外部CDN・期限切れ確定の枝（`retriedRef.current.has(msg.id) && !resolvedUrl[msg.id]`） |
| `frontend/src/pages/inbox/InboxMessageThread.tsx:622` | 代替表示の実体 `<span className="msg-attachment-placeholder">` |
| `frontend/src/pages/inbox/InboxMessageThread.tsx:633` | 外部CDN の `<img>` に付く `onError={() => handleAttachmentError(...)}`（**自社配信には付けない**のが H1 の対策） |
| `frontend/src/pages/inbox/InboxMessageThread.tsx:637` | 住所そのものが無いときの代替表示（`inbox.imageSent`） |
| `frontend/src/pages/inbox/InboxMessageThread.tsx:218` | `retriedRef = useRef<Set<number>>(new Set())`。**ref なので書き換えても再描画は起きない** |
| `frontend/src/pages/inbox/InboxMessageThread.tsx:299` | 会話が変わったときのリセット効果（`setResolvedUrl({})` と `retriedRef.current = new Set()`） |
| `frontend/src/pages/inbox/InboxMessageThread.tsx:304` | `handleAttachmentError` の定義。CDN の取り直し口を叩く唯一の関数 |
| `frontend/src/pages/inbox/InboxMessageThread.tsx:312` | 取り直しは `api.get`（Authorization 付き）経由。素の `fetch` は前便で廃止済み |
| `frontend/src/pages/inbox/InboxPage.css:625` | `.msg-attachment-placeholder` の定義。使っているのは `var(--space-1)`・`var(--text-secondary)`・`var(--font-sm)` の**既存トークンのみ**（新規トークン不要） |
| `frontend/src/locales/ja.json:1430` | `inbox.imageExpired` = 「画像を表示できません（期限切れ）」 |
| `frontend/src/locales/en.json:1430` | 同キーの英語 "Image unavailable (expired)" |
| `frontend/scripts/check-error-text-next-action.js:28` | 失敗の文の判定 `/失敗|エラー|できません/` |
| `frontend/scripts/check-error-text-next-action.js:29` | 次にすることの判定 `/もう一度|お試し|連絡|確認して|ください/` |
| `frontend/src/pages/inbox/InboxMessageThread.attachmentSigned.test.tsx:1` | 前便で新設した守り手。`<img src>` に署名付き住所が渡ることと `api.getBlob` を呼ばないことだけを見ており、**失敗時の表示は見ていない** |
| `backend/app/middleware/rate_limit.py:42` | `_SKIP_PATHS` に `/api/v1/attachments/signed` が入っている（＝自社配信は上限の勘定の外） |

### 状態の書き手と読み手の全数（前便の反省を踏まえ、触る状態は全数を列挙する）

`retriedRef`（既存・今回は**触らない**）: 宣言 `:218` ／ リセット `:301` ／ 読み `:621` ／ 書き `:307-308`。
`resolvedUrl`（既存・今回は**触らない**）: 宣言 `:217` ／ リセット `:300` ／ 読み `:608`・`:621`・`:628` ／ 書き `:315`。

今回新設する状態は上のどちらにも相乗りしない（§設計の判断2）。

---

## §2 分岐の現状（現物のとおり）

| 枝 | 条件 | 見た目 | `onError` |
|---|---|---|---|
| 自社配信 | `isSelfHostedSignedUrl(attachment_url)` | `<img>` を無条件に表示（`:614-620`） | **無し** |
| 外部CDN・期限切れ確定 | 上記以外 かつ `retriedRef` に在り かつ `resolvedUrl` 無し | 代替表示＋`inbox.imageExpired`（`:621-625`） | － |
| 外部CDN・通常 | 上記以外 | `<img>` を表示 | 有り（`:633`） |
| 住所が無い | `!attachment_url` | 代替表示＋`inbox.imageSent`（`:636-640`） | － |

**自社配信の枝には失敗を検知する手段が無いので、読み込みに失敗すると
ブラウザ標準の「壊れた画像」アイコンがそのまま出る。** これが直す対象。

---

## §3 不明点リスト

| # | 不明点 | 解消方法 | 状態 |
|---|-------|---------|------|
| 1 | 新実装で `blobUrl` / `blobFetchedRef` は残っているか | `frontend/src/pages/inbox/InboxMessageThread.tsx` を grep | ✅ 解消済み（0件＝Blob 方式は完全に廃止） |
| 2 | 自社配信の枝から `handleAttachmentError` が呼ばれる経路が本当に無いか | 同ファイルで呼び出しを全数 grep | ✅ 解消済み（呼び出しは `:633` の1箇所のみ＝外部CDN の枝だけ） |
| 3 | 代替表示に新しい色・寸法のトークンが要るか | `frontend/src/pages/inbox/InboxPage.css:625` の定義を確認 | ✅ 解消済み（既存トークンのみで足りる＝新規トークン不要） |
| 4 | 「画像を読み込めません」に相当する既存の文言キーが在るか | `frontend/src/locales/ja.json` を全数確認 | ✅ 解消済み（`inbox.imageExpired` のみ。ただし §5 の理由で流用しない） |
| 5 | 画像の読み込み失敗を模す試験の前例が在るか | `frontend/src/pages/inbox/` 配下の試験を全数確認 | ✅ 解消済み（**前例なし**＝新規に書く） |
| 6 | 受信箱以外に「件数に比例して合言葉つきで取る」構造が残っているか（横展開の要否） | `frontend/src` 全体を `getBlob` 等で全数調査＋繰り返し構文との同居を機械で確認 | ✅ 解消済み（**残っていない**＝§6） |

**未解決ゼロ確認**: 全て解消済み。

---

## §4 この recon を作り直した記録（失敗を消さない）

- **誤り**: 参照用リポジトリの作業ツリーが `26b6fd070` のまま遅れており、
  PR #6044 の変更が入っていない版を読んで調べていた
- **なぜ起きたか**: 鮮度の確認を `origin/main` の位置だけで済ませ、**作業ツリーの `HEAD` を見ていなかった**。
  参照用リポジトリは `git fetch` しても作業ツリーは自動では進まない
- **どう気づいたか**: 調査役が「自分には鮮度を確かめる手段がない」と**正直に申告**し、
  かつ報告の冒頭に「前提が崩れている」と書いたため。報告内容（「新しい関数が存在しない」）が
  こちらの一次情報（本番で署名付き配信が 403 を返す＝実在する）と矛盾した
- **再発防止**: 調査を依頼する前に `git log --oneline -1 HEAD` と `origin/main` の**両方**を突き合わせる。
  調査役に Bash が無い場合は、依頼する側が鮮度を保証してから渡す

---

## §5 文言を新設する理由（既存キーを流用しない根拠）

`frontend/scripts/check-error-text-next-action.js` は、
「失敗を告げる文（`:28` の `/失敗|エラー|できません/`）には、次にすることを書く
（`:29` の `/もう一度|お試し|連絡|確認して|ください/`）」を**機械で強制**する。

既存の `inbox.imageExpired`（`frontend/src/locales/ja.json:1430`）は「できません」を含むが
次にすることが無く、この検査の基準表に**違反として登録されたまま**になっている。
流用するとその状態を広げることになるので、**規約を満たす新しい文言を足す**（§設計の判断3）。

---

## §6 横展開の要否（PO 指示「効果が認められれば横展開する」への回答）

**横展開の対象は存在しない。** 根拠:

- `frontend/src` 全体で `getBlob` / `createObjectURL` / `.blob()` / `Authorization` を手がかりに全数調査した結果、
  バイナリを取りに行く箇所は**すべて「1操作＝1リクエスト」の固定回数**（マスタの CSV 書き出し・請求書と見積の PDF・
  FedEx のカバーシート・eLogi の CSV・ERP の書き出し）で、表示件数や枚数に比例するものは無い
- 機械でも確認: `getBlob` の呼び出しが `.map(` / `.forEach(` / `for (` / `while (` と同居している箇所は **0件**
- 商品一覧の `<img>` は件数ぶん出るが、住所は外部URLのみ許可（`backend/app/schemas/product.py:21`）＝
  自社のレート制限には掛からない
- 前便で見つかっていた「未認証60回/分の枠を食う経路」（取り直しが素の `fetch` だった件）は、
  **同じ便の中で既に直っている**（`frontend/src/pages/inbox/InboxMessageThread.tsx:312` が `api.get` 経由）

将来の再発に備えた記録（**今は該当箇所が無い**という事実の記録であり、作業ではない）:

- `backend/app/routers/public_staff_avatars.py:21` は無認証だが `_SKIP_PATHS` に無く 60回/分の枠に入る。
  現状は1画面1枚だけなので実害は無いが、**担当者を一覧で並べる画面を作るときは同じ罠になる**
- `backend/app/services/inbox_attachment_url.py` と `backend/app/services/attachment_file_serving.py` は
  署名の中身とテーブル名が `lead_id` / `lead_attachments` に固定されている。
  **lead 以外の自社保管ファイル（在庫画像など）には、そのままでは使えない**（一般化が要る）

### 確かめられなかったこと

`Authorization` という手がかりに現れない形（たとえば cookie だけで回る自動の問い合わせ）で
未認証の枠を叩く経路が `frontend/src` 全体に本当に0件かは、断定できない。
調べた範囲は「`getBlob` / `createObjectURL` / `.blob()` / `Authorization` に掛かる全ファイル」まで。

---

## §7 独立審査の指摘による訂正（2026-12-31）

独立審査が**行番号の書き写し間違い**を3件見つけた。現物で確かめて訂正した（上の表に反映済み）。

| 誤り | 正 |
|---|---|
| `frontend/scripts/check-error-text-next-action.js` の 29 行目だと書いていた（失敗の文の判定） | 正しくは **28 行目** |
| 同ファイルの 30 行目だと書いていた（次にすることの判定） | 正しくは **29 行目** |
| `backend/app/middleware/rate_limit.py` の 40 行目だと書いていた（署名配信パスの実体） | 正しくは **42 行目**（40 行目は `_SKIP_PATHS =` の行で、値は 42 行目） |
| 自社配信の `<img>` の範囲を 614〜619 行と書いていた | 正しくは **614〜620 行**（閉じタグ `/>` が 620 行） |

**なぜ起きたか**: 引用元を開いた時点の記憶で書き、1行ずれたまま検算しなかった。
数字は「意味のある場所の行」を指しているか（`_SKIP_PATHS =` の行ではなく値の行か）まで確かめる。

あわせて、**バッククォートの中にはリポジトリ root からの完全なパスしか書かない**
（関所が実在確認するため。裸のファイル名を書くと「ファイルが存在しません」で赤になる）。
