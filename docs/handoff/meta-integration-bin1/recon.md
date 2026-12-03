# recon: 段1・便1-A（WhatsApp の送受信とリアクション）

- 作成: 2026-12-02（Claude Opus・設計担当）
- 基準: `origin/main`（fetch 後の 650005f29 以降。行番号はすべて `git show origin/main:<path>` で数えた値）
- 目標: `docs/specs/meta-integration/kgi.md` の A1〜A6（PO 承認済み）
- 生出力: Mac の `/tmp/CC報告ファイル/meta-bin1a-recon/`（コミットしない。行番号の元）
- 区別: 【事実】はファイル行・公式資料の引用つき。【推測】は書かない。分からないものは【未確認】。

## 0. 既存 ADR の検索結果

`git grep -l -i whatsapp origin/main -- docs/adr` の結果は 9 件。便1-A に関わるのは次の 5 件。

| ADR | 状態 | WhatsApp に関わる記述 |
|---|---|---|
| ADR-024 | Proposed | `docs/adr/ADR-024_meta_integration_structural_fix.md:47` 「Meta 以外の SNS 連携（LINE、WhatsApp…）への影響」を対象外としている |
| ADR-095 | 既存 | `docs/adr/ADR-095-sa-ssot-two-backbone-architecture.md:101` 6チャネル（WhatsApp を含む）の受信を会話ログへ取り込む。取り込み本体は別途設計と明記 |
| ADR-098 | 既存 | `docs/adr/ADR-098-sa-multi-channel-identity-resolution.md:35` WhatsApp の保存 ID を「phone（国際形式・記号なし）」と定めている |
| ADR-064 | Accepted | 受信箱の見た目のお手本（WhatsApp を実測）。機能の決め事ではない |
| ADR-068 | 既存 | `docs/adr/ADR-068-platform-brand-asset-policy.md:31` WhatsApp の公式アイコン `whatsapp.svg` |

`docs/adr/FEATURE-INDEX.md:79` は Meta / WhatsApp の行に ADR-024・025・041・026・016〜019・037 を挙げる。`docs/adr/FEATURE-INDEX.md:77` はリアクションを ADR-009（Discord ゲートウェイ）に結ぶ。

## 1. 受信の道（Webhook）

- 【事実】入口は 1 本。`backend/app/routers/webhook.py:264` の `POST /webhook/messenger`。署名検証は `backend/app/routers/webhook.py:278`（X-Hub-Signature-256・アプリの秘密鍵1つ）。
- 【事実】受け付ける種類は `page` と `instagram` だけ。`backend/app/routers/webhook.py:862` で、それ以外の `object` は何もせず返す。WhatsApp の `object` は `whatsapp_business_account`（公式 reaction webhook reference の Syntax）なので、今は捨てられる。
- 【事実】形の読み取りは `backend/app/routers/webhook.py:324` の `_iter_inbound_messages`。読むのは `entry[].messaging[]`（`:359`）と、Instagram のときだけ `entry[].changes[].value.messages[]`（`:414`）。後者は `m["from"]["id"]` を送り手にする（`:436`）。WhatsApp の `from` は電話番号の文字列で、オブジェクトではない（公式）。
- 【事実】リアクションの知らせは捨てている。`backend/app/routers/webhook.py:356` の `_FORMAT_A_SYSTEM_KEYS` に `reaction` がある。WhatsApp のリアクションは `type: "reaction"` の message として届く（公式）。
- 【事実】会社の特定は `backend/app/routers/webhook.py:883`〜`:889`。`public.meta_page_routing` を page_id か IG の id で引く（`backend/app/routers/webhook.py:94`〜`:96`）。表の列は `migrations/043_create_meta_page_routing.sql:32`〜`:33` の page_id と instagram_business_account_id だけで、WhatsApp の番号の id（phone_number_id）や WABA の id の列は無い。
- 【事実】保存は `backend/app/routers/webhook.py:601` の `_persist_meta_message`。`:623` で platform が messenger / instagram 以外なら例外。写しの道も同じ（`:557`）。
- 【事実】保存の後は、お客さんのプロフィール画像の取得（`:962` の `fetch_avatar_for_lead`）・画面の即時更新（`:978`）・受信の翻訳（`:986`）・Discord の知らせ（`:1000`）・担当への返信の知らせ（`:1011`）。知らせの題は messenger / instagram の2つの分岐だけ（`:995`〜`:998`）。

## 2. 会話の置き場（DB の正本）

- 【事実】会話の正本は各会社の `meta_messages`。作りは `backend/app/services/tenant.py:1040`〜`:1054`。`platform VARCHAR(20)`（`:1044`）、`message_id TEXT`（`:1049`）、`message_id` は空でなければ重複不可（`:1058`〜`:1060`）。
- 【事実】platform に値の決まり（CHECK）は無い。`migrations/092_add_meta_messages_discord_index.sql:5` に「CHECK 制約なし」と明記。`whatsapp` の文字列は表を変えずに入る。
- 【事実】Discord も同じ表に `platform='discord'` で入っている（`backend/app/services/tenant.py:2156` の部分索引）。WhatsApp も同じ表に入れれば、会話の置き場は1つのまま。
- 【事実】お客さんと連絡手段の結び付けは `lead_channels`（`backend/app/services/tenant.py:1076`〜`:1085`）。`platform VARCHAR(30)`・`external_id VARCHAR(255)`・`UNIQUE (platform, external_id)`。値の決まりは無い。

## 3. お客さんの識別（電話番号か BSUID か）

- 【事実】ADR-098 は WhatsApp を電話番号で保存すると定めている（`docs/adr/ADR-098-sa-multi-channel-identity-resolution.md:35`）。
- 【事実】公式（reaction webhook reference の Warning）は「`user_id` と `from_user_id`（BSUID）で利用者を識別すること。ユーザー名を使う人は `wa_id` と `from`（電話番号）が省かれる」と書いている。BSUID の例は `US.13491208655302741918`。
- 【事実】既存の手入力の WhatsApp の連絡先は電話番号を `purpose` 欄に入れている（`backend/app/routers/contact_channel_links.py:54`・`:69`）。
- → ADR-098 の決め事と公式の識別子が食い違う。設計で ADR-098 を直す必要がある（§9 の1）。
- 【事実】BSUID は「国コード2文字＋`.`＋最大128文字の英数字」。最大 131 文字（公式 Business-scoped user IDs の Business-scoped user ID 節。抜き書き `/tmp/CC報告ファイル/meta-bin1a-recon/official-bsuid.md`）。
- 【事実】BSUID はお客さんが電話番号を変えると作り直される。そのとき `messages` の知らせで system メッセージ（`user_changed_number` / `user_changed_user_id`）が届き、前の値 `system.previous_user_id` が入る（同ページ changelog 2026-08-11）。
- 【事実】BSUID あての送信は 2026年7月から使える。送るときは `"recipient": "<BSUID>"` を使う（同ページ changelog 2026-06-29 と送信例）。
- 【事実】本番の欄の長さ（2026-12-03 読むだけの道で取得・`/tmp/CC報告ファイル/meta-bin1a-recon/prod-col-types.tsv`・5テナント）: `meta_messages.sender_id` は 100 文字まで（全テナント）。`meta_messages.recipient_id` は 100 文字まで（tenant_006 だけ上限なし）。`lead_channels.external_id` は 255 文字まで。`meta_messages.platform` は 20 文字まで。
- → BSUID の最大 131 文字は `lead_channels.external_id` には入る。`meta_messages.sender_id` と `recipient_id` には入らない場合がある。欄を広げる migration が要る（§9 の10）。
- 【PO 決定 2026-12-03「1」】WhatsApp のお客さんは BSUID で見分ける。電話番号は届いたときだけ一緒に記録する。ADR-098 の WhatsApp の1行をこの形に直す。

## 4. 送る道

- 【事実】受信箱から送る入口は `backend/app/routers/leads.py:1805` の `POST /leads/{lead_id}/messages`。
- 【事実】送れる道は messenger / instagram / discord の3つ（`backend/app/routers/leads.py:1903`）。
- 【事実】送り先 id は、最後に受けた文の `sender_id`（`backend/app/routers/leads.py:1877`・`:1935`）。
- 【事実】鍵は会社の `tenant_meta_config` の Page の鍵（`backend/app/routers/leads.py:1944`〜`:1981`）。表の列は `migrations/040_create_tenant_meta_config.sql:24`〜`:40` で、WhatsApp の番号の id・WABA の id・WhatsApp の鍵の列は無い。
- 【事実】Graph への送信は `backend/app/services/meta_graph.py:742`（Messenger）・`:799`（Instagram）・共通の `:849`。写真は `:914`・`:994`・`:1041`。WhatsApp の送信関数は無い。
- 【事実】送った文は `meta_messages` に `direction='outbound'` で書く（`backend/app/routers/leads.py:2126`〜`:2143`）。失敗の分類は Meta の番号で分けている（`:2057`〜`:2064`）。

## 4-2. 写真を送る道と、公式の送り方（2026-12-03）

- 【事実】写真を送る入口は `backend/app/routers/leads.py:2450` の `POST /leads/{lead_id}/messages/image`。画面からは `frontend/src/lib/messages.ts:254` の `sendImageMessage`。
- 【事実】今の受け付けは JPEG/PNG/GIF/WebP・8MB まで（`backend/app/routers/leads.py:2443`〜`:2447`）。
- 【事実】WhatsApp の写真は JPEG/PNG/WebP だけで、各 5MB まで（公式 Media の Supported media types）。→ 今の受け付けのままだと、GIF と 5〜8MB の写真が Meta で失敗する。道ごとの上限が要る。
- 【事実】Discord で送った写真は、送った時にサーバーへ保存し `lead_attachments` に書いて配る（`backend/app/routers/leads.py:2629`〜`:2697`）。Messenger / Instagram で送った写真は保存しない（`:2807` で Meta に上げて送るだけ）。
- 【事実】WhatsApp の写真の送り方は、先に `POST /<PHONE_NUMBER_ID>/media` に上げて id を受け取り、その id で送る（公式 Media の Upload media）。
- 【事実】受けた写真の id は 7日で失効し、id から引いた URL は 5分で失効する。取り込みには鍵が要り、無いと失敗する（公式 Media の Get media ID・Get media URL・Download media）。→ 受けた時にすぐ保存する作り（§8-2）が要る。後から取り直す Messenger 式は使えない。
- 【事実】リアクションの送り方は `POST /<PHONE_NUMBER_ID>/messages` に `type: "reaction"`。BSUID あては `recipient` を使う。返事に送ったリアクションの番号が入る（公式 Reaction messages の Example response）。
- 【未確認】こちらが送ったリアクションを外す方法。公式 Reaction messages ページ（4332 bytes 全文）に記載がない。
- 【事実】今の受信箱は Discord のリアクションを外せる（`backend/app/routers/discord_reactions.py:191` の DELETE・`frontend/src/pages/inbox/reactionPaths.ts:7`）。
- 【事実】定型文の一覧は `GET /<WABA_ID>/message_templates?status=approved` で取れる。本文に `{{1}}` や `{{name}}` の差し込みがある定型文があり、送る時に値が要る（公式 Template management の Get templates）。
- 抜き書き: `/tmp/CC報告ファイル/meta-bin1a-recon/official-send.md`

## 5. 送れる期間（24時間の決まり）

- 【事実】判定は `backend/app/services/messaging_window.py:67` の `compute_state`。24時間以内は通常、24時間〜7日は HUMAN_AGENT の札で送れる（`:42`〜`:43`・`:143`）。
- 【事実】WhatsApp の決まりは「24時間を過ぎたら Meta に通った定型文だけ」（`docs/specs/meta-integration/kgi.md:47` の節、A4）。7日の札は WhatsApp には無い。
- → 今の判定をそのまま使うと、WhatsApp で24時間〜7日の相手に普通の文を送ろうとして失敗する。道ごとの分岐が要る（§9 の3）。
- 【事実】一覧の残り時間は別の関数 `backend/app/routers/meta_inbox.py:864`（+24時間固定）。
- 【事実】画面で送れるかは1つの値で決めている（`frontend/src/pages/inbox/useInboxState.ts:825` の `canSend = !!messagingWindow?.can_send_at_all && …`）。型は `frontend/src/lib/messages.ts:86`〜`:88`。
- 【事実】`backend/app/services/messaging_window.py:109` の説明にある `MessagingWindowBanner` は、`origin/main` の `frontend/src` に存在しない（`git grep MessagingWindowBanner` の結果0件）。説明書きが古い。
- → WhatsApp の24時間後は「普通の文は不可・定型文は可」。今の1つの値では表せない。定型文を送れるかの値を足す必要がある。

## 6. つなぎ方（会社ごとの接続）

- 【事実】今の接続の許可は7つ（`backend/app/routers/meta_inbox.py:62`〜`:70`）。WhatsApp の許可（whatsapp_business_management・whatsapp_business_messaging）は無い。
- 【事実】Webhook の購読の項目は Page 用だけ（`backend/app/services/meta_graph.py:45`〜`:53`）。
- 【事実】Meta のアプリ「Sales Anchor」には WhatsApp の用途（WHATSAPP_BUSINESS_MESSAGING）が設定済み（2026-12-02 devtools_app_use_cases list_configured の実測。必須の許可は whatsapp_business_messaging・whatsapp_business_management・public_profile）。
- 【事実】自社だけで使うなら、アプリ審査も上位の許可も要らない。公式 WhatsApp app review の原文: "if you are using the API for yourself as a Direct Developer, you do not need Advanced access or app review."
- 【事実】ほかの会社に使わせる（A5）には、2つの許可の上位の利用許可（Advanced access）が要る。審査には許可ごとに別の録画と説明文が要る。messaging は「アプリから送り WhatsApp で受け取って表示される録画」、management は「アプリか WhatsApp Manager で定型文を作る録画」（同ページ）。平均約24時間。
- 【事実】ほかの会社の受け入れは Embedded Signup（公式 Become a Tech Provider の Next steps）。会社の認証は 2026-11-20 に通過済み（PO 提示の Meta 画面「認証済み」）。
- → A1〜A4・A6 は自社の番号で先に作れる。A5 はその録画を使ってアプリ審査を出したあとになる。

## 7. リアクション（PO 12/2: 今の仕組みを広げて全部の道で1つ）

- 【事実】表は `migrations/20260927_100000_create_meta_message_reactions.sql:45`〜`:59`。送り手の列が `reactor_discord_user_id TEXT NOT NULL`（`:52`）、重複不可が `(meta_message_id, emoji_name, emoji_id, reactor_discord_user_id)`（`:57`〜`:58`）。新しい会社の作りは `backend/app/services/tenant.py:1849`。
- 【事実】書き手は Discord のゲートウェイだけ（`backend/app/discord_gateway/reaction_writer.py:130`〜`:147`）。押す入口は Discord の API を呼ぶだけで DB に書かない（`backend/app/routers/discord_reactions.py:6`・`:177`〜`:178`）。Discord が返す知らせで書く作り。
- 【事実】WhatsApp は、こちらが送ったリアクションの写しが Webhook で返らず、状態は「送った」だけ（`docs/specs/meta-integration/kgi.md:47` の節）。→ Discord と同じ「知らせを受けて書く」作りは WhatsApp ではできない。送った時点でアプリが書く道が要る（§9 の2）。
- 【事実】お客さんからのリアクションは、`type: "reaction"` で届き、外したときは `emoji` が無い形で届く。30日より古い文には付かない（公式 reaction webhook reference の Triggers・Note）。
- 【事実】画面へ返す読み手は `backend/app/routers/leads.py:1117`〜`:1133`。`reactor_discord_user_id` を `user_id` として返す（`:951`）。自分のかどうかは `is_bot_reaction`（`:955`）。
- 【事実】画面で押せるのは Discord の文だけ（`frontend/src/pages/inbox/InboxMessageThread.tsx:568` の `canReact = msg.platform === "discord" && …`）。押せる絵文字はハート1つ（`frontend/src/pages/inbox/reactionEmojiPresets.ts:2`）。パスは道に依らない（`frontend/src/pages/inbox/reactionPaths.ts:3`）。
- 【事実】Instagram のリアクションは購読している（`backend/app/services/meta_graph.py:52`）が、受信で捨てている（§1）。

## 8. 画面の部品（デザイントークン・金型）

- 【事実】WhatsApp の公式アイコンは登録済み（`frontend/src/constants/icons.tsx:284`・`:290`）。
- 【事実】連絡手段の名簿は共用の `public.channel_masters`（`migrations/20261106_190000_create_public_channel_masters.sql:21`）。`whatsapp_personal` / `whatsapp_business` は `whatsapp` に寄せる（`backend/app/services/channel_masters.py:27`〜`:28`）。
- 【事実】入力欄の WhatsApp 用の余白は既にある（`frontend/src/components/ChatComposer.css:79`）。
- 【事実】一覧から1つ選ぶ金型 `frontend/src/components/Select.tsx` がある。生の select は禁止で、この金型を使う決まり（`docs/CC_UI_GOVERNANCE.md:23`）。金型が無いときは作らず止める決まり（`docs/CC_UI_GOVERNANCE.md:13`〜`:14`）。
- 【事実】定型文の置き場は、今のアプリに WhatsApp 用のものは無い（`git grep -i "message_template"` の該当は Discord の viewer 用 `public.viewer_message_templates` だけ。`backend/app/services/viewer_message_templates.py:4`）。
- → A4 の定型文を選ぶ欄は `Select` の金型で作れる。新しい金型は要らない。定型文の一覧は Meta に登録したものを読む（置き場は設計で決める）。

## 8-2. 写真（A3）

- 【事実】Messenger / Instagram の受信写真は、知らせの中の URL をそのまま `meta_messages.attachment_url` に入れる（`backend/app/routers/webhook.py:301`〜`:306`・`:393`）。期限切れは取り直しの入口で直す（`backend/app/routers/leads.py:1572`・`:1733`）。
- 【事実】Discord の受信写真は、受けた時にサーバーへ保存し、`lead_attachments` に1行書き、配る道 `/leads/{id}/attachments/{id}` を `attachment_url` に入れる（`backend/app/discord_gateway/ticket_channel_writer.py:282`〜`:331`）。保存関数は `backend/app/discord_gateway/ticket_channel_writer.py:45`。鍵を付けずに取りに行く（`:70`〜`:71`）。
- 【事実】WhatsApp の受信写真は `image.id` と `image.url` で届く。どちらも会社の鍵を付けて取りに行く必要がある（公式 Image messages webhook reference の MEDIA_ASSET_ID・MEDIA_ASSET_URL の説明）。`image.url` は 2025-11-12 から段階的に配っている項目で、届かない場合がある（同ページ）。
- → URL をそのまま画面に出す Messenger の作りは使えない。Discord と同じ「受けた時に保存して `lead_attachments` から配る」作りに寄せれば、写真の置き場は1つのまま。保存関数は鍵を付けて取りに行ける形に広げる必要がある。
- 【事実】`lead_attachments.message_id` は 64 文字まで（`backend/app/services/tenant.py:1767`・`migrations/20260902_100000_create_lead_attachments.sql:61`）。重複不可（同 `:85`）。
- 【事実】公式の例の WhatsApp のメッセージ番号は 62 文字（`wamid.HBgLMTY1MDM4Nzk0MzkVAgASGBQzQUFERjg0NDEzNDdFODU3MUMxMAA=`・Mac で文字数を数えた）。
- 【未確認】本物の WhatsApp のメッセージ番号の最大の長さ。公式資料に上限の記載が見当たらない。→ 設計では 64 文字に収まる前提を置かない。
- 【事実】保存先のファイル名にメッセージ番号をそのまま使う（`backend/app/discord_gateway/ticket_channel_writer.py:66`）。公式の例の番号には `=` が入っている。
- 【未確認】WhatsApp のメッセージ番号に `/` や `+` が入るか。入ると保存先の階層が崩れる。→ 設計ではメッセージ番号をそのままファイル名にしない。
- 【事実】会話の表のメッセージ番号は長さの上限なし（`backend/app/services/tenant.py:1049`・`migrations/052_alter_meta_messages_message_id_to_text.sql:10`。Instagram の番号が 157 文字に達したため広げた）。送り主の欄は 100 文字まで（`backend/app/services/tenant.py:1045`）。公式の例の BSUID `US.13491208655302741918` は 23 文字。
- → 会話の表はそのまま WhatsApp の番号を入れられる。64 文字の上限があるのは写真の表だけ。

## 9. 変える必要がある所（事実からの一覧・設計で決める）

| 番号 | 何が今の作りで足りないか | 根拠 | DB を変えるか |
|---|---|---|---|
| 1 | お客さんの識別子。ADR-098 は電話番号、公式は BSUID | §3 | lead_channels は変えずに入る。ADR-098 の改訂が要る |
| 2 | リアクションの表の送り手が Discord 専用の列。WhatsApp は送った時点で書く必要 | §7 | 要る（列の一般化）。migration ＝危険 PR（ADR-135/136） |
| 3 | 送れる期間の判定が 7 日の札を前提 | §5 | 要らない |
| 4 | 会社の特定の表に WhatsApp の番号の id が無い | §1 | 要る（public.meta_page_routing と tenant_meta_config） |
| 5 | Webhook が WhatsApp の種類を捨てる・形が違う | §1 | 要らない |
| 6 | 保存と送信が messenger / instagram / discord に限られる | §1・§4 | 要らない |
| 7 | 接続の許可と購読に WhatsApp が無い | §6 | 要らない（4 と合わせて） |
| 8 | 定型文（A4）を送れるかの値と、選ぶ欄 | §5・§8 | 一覧を写して持つなら要る。Meta から毎回読むなら要らない（設計で決める） |
| 9 | 写真の保存が鍵なしの取りに行きだけ・番号の欄が 64 文字 | §8-2 | 欄を広げるなら要る（migration）。番号を短い別名にして入れるなら要らない |
| 10 | 会話の表の送り主・宛先の欄が 100 文字で、BSUID の最大 131 文字が入らない | §3 | 要る（欄を広げる migration） |
| 11 | 写真の受け付けが GIF・8MB まで。WhatsApp は JPEG/PNG/WebP・5MB まで | §4-2 | 要らない |
| 12 | こちらのリアクションを外す方法が公式に書かれていない。今の画面は外せる | §4-2 | 要らない（画面で WhatsApp の外すを出すかを決める） |

## 10. 公式資料の取得記録

- reaction webhook reference（2026-12-02・8516 bytes 全文）
- Become a Tech Provider（2026-12-02・6576 bytes 全文）・WhatsApp app review（2026-12-02・6986 bytes 全文）。要点は Mac の `/tmp/CC報告ファイル/meta-bin1a-recon/official-techprovider.md`
