# design: 段1・便1-A（WhatsApp の送受信とリアクション）

> この文書は何か（専門用語なしの1行）:
> WhatsApp で受ける・返す・写真・定型文・リアクションをアプリでできるようにするための、直す場所と確かめ方を並べた設計の下書き。

- 親（仕様書）: [../../specs/meta-integration/README.md](../../specs/meta-integration/README.md)・合格の見方 [../../specs/meta-integration/kgi.md](../../specs/meta-integration/kgi.md) の A1〜A6
- 現在地: [recon.md](./recon.md)（以下「recon §N」）
- 状態: **設計案作成中（草案）**。設計審査は未実施。PO 承認済みは「お客さんは BSUID で見分ける」（2026-12-03「1」）・「リアクションは今の仕組みを広げて1つ」（2026-12-02）・「差し込みのある定型文も送れる」（2026-12-04「1」）だけ。実装は未着手。
- 作成: 2026-12-03 Claude Opus（設計担当）

## 0. 前提（PO の決定と守ること）

- 【PO 2026-12-02】推測で進めない。配線と DB の正本は1つ。データを分散させない。画面の部品はデザイントークンと金型に従い、金型にないハードコードは作らない。分からないことは聞く。
- 【PO 2026-12-03「1」】WhatsApp のお客さんは BSUID で見分ける。電話番号は届いたときだけ一緒に記録する。ADR-098 の WhatsApp の1行を直す。
- 【PO 2026-12-02】リアクションは今の受信箱の仕組み（Discord 用）を広げる。見た目と記録の置き場は1つ。受けたリアクションは文の下に小さく絵文字で出す。
- 実装を始めるのは Messenger/Instagram の審査が通った後（kgi.md 運用方針）。
- A5（ほかの会社）はこの便に入れない。自社の番号で A1〜A4・A6 を作る（kgi.md 送り事項2・recon §6）。

## 1. 関わる ADR

| ADR | この設計での扱い |
|---|---|
| ADR-098 | WhatsApp の行を「BSUID（主）・電話番号（届いたときだけ・従）」に直す改訂が要る（recon §3・§9 の1）。改訂の文案は便1-A-0 で出す |
| ADR-095 | 会話の正本は `meta_messages` 1つ。WhatsApp も同じ表に入れる（recon §2） |
| ADR-135・ADR-136 | DB を変える便は危険 PR。PO の「GO #番号」まで main に入れない |
| ADR-027 | 画面の文字はすべて `t("key")`。ja/en 同じキー |
| ADR-144 | 新しい部品は作らず `components/` の金型を使う（Select・既存のリアクション表示） |
| ADR-025 | 鍵（`*_token_encrypted`）を DB に手で入れない。画面から入れる道を作る |
| ADR-024・ADR-041 | Meta 連携の作り・許可の記録（granted_scopes）の流儀に合わせる |

## 2. 直し方（recon §9 の 12 件ごと）

### 2-1. お客さんの見分け方（§9 の1）
- `lead_channels` に `platform='whatsapp'`・`external_id=<BSUID>` で1行。表は変えない（`backend/app/services/tenant.py:1076`〜`:1085`・255 文字まで）。
- 電話番号は、知らせに `from`（または `wa_id`）が入っていたときだけ、今の連絡先の決まりどおり `customer_contact_channels` 側に入れる（recon §3。保存の場所は今の手入力の道 `backend/app/routers/contact_channel_links.py:54`・`:69` と同じ）。新しい置き場は作らない。
- お客さんが電話番号を変えると BSUID が作り直される。`system` の知らせ（`user_changed_number` / `user_changed_user_id`）を受けたら、`lead_channels.external_id` を `previous_user_id` から新しい値へ1行書き換える（recon §3）。古い値の行を残さない（正本を1つに保つ）。
- ADR-098 の WhatsApp 行の改訂を便1-A-0（書類だけ）で出す。

### 2-2. 会話の表の欄の長さ（§9 の10）
- `meta_messages.sender_id`・`recipient_id` を `VARCHAR(255)` に広げる（全テナント。`lead_channels.external_id` と同じ長さにそろえる）。本番の今の長さは 100（tenant_006 の recipient_id だけ上限なし。recon §3）。広げるだけなので、今のデータは変わらない。
- 新しい会社の作り（`backend/app/services/tenant.py:1045` 付近）も同じ長さに直す。

### 2-3. 接続の情報の置き場（§9 の4・7）
- 今の `tenant_meta_config` は Page 用で、`page_id`・`page_name`・`page_access_token_encrypted` が必須（`migrations/040_create_tenant_meta_config.sql:26`〜`:28`）。WhatsApp の番号は Page と別のものなので、同じ行に入れると必須の欄が埋まらない。
- 各会社に `tenant_whatsapp_config` を1つ作る。欄: `phone_number_id`・`waba_id`・`display_phone_number`・`access_token_encrypted`（BYTEA・今と同じ Fernet）・`is_active`・`connected_by_staff_id`・`connected_at`・`granted_scopes`。重複不可は「有効な phone_number_id は1つ」。RLS は 040 と同じ形。
- 知らせの振り分けは今の `public.meta_page_routing` 1つに寄せる（振り分けの表を2つにしない）。`whatsapp_phone_number_id` 欄を足し、`tenant_whatsapp_config` の変更で同期するトリガを 044 と同じ形で付ける。主キー `(tenant_id, config_id)` が2つの表でぶつかるため、`config_kind`（`page` / `whatsapp`）を足して主キーを `(tenant_id, config_kind, config_id)` にする。**【設計審査で要確認】主キー変更の影響（044 のトリガ・`backend/app/routers/webhook.py:94`〜`:96` の読み手）を全部洗う。**
- AI の読むだけの道の一覧（`migrations/20261024_100300_create_ai_cloud_views.sql:629` の形）に新しい表を足し、鍵の欄は隠す。
- 自社の番号の鍵は、Meta の管理画面で作る「システムユーザーの鍵」を、super admin だけが開ける画面から入れて暗号化して保存する（ADR-025：手で DB に入れない）。画面は既存の入力の金型を使う。
- 許可の一覧（`backend/app/routers/meta_inbox.py:62`〜`:70`）は Page 用のまま。WhatsApp の鍵は上の画面で入れるので、この便では足さない（A5 の Embedded Signup は便1-A の後）。

### 2-4. 受信（§9 の5・6）
- 入口は今の `POST /webhook/messenger` 1本のまま。署名検証も同じ（`backend/app/routers/webhook.py:278`）。`object == "whatsapp_business_account"` の分岐を `:862` に足す。
- 会社は `entry[].changes[].value.metadata.phone_number_id` で `meta_page_routing` から引く。
- `messages[]` の種類ごと: `text`→本文、`image`→2-6、`reaction`→2-7、`system`→2-1 の付け替え。それ以外の種類は本文「（未対応の種類: <type>）」で1行残す（捨てずに気づけるように）。文言は i18n キー。
- `statuses[]`（送った・届いた・読んだ・失敗）は、この便では失敗だけを `meta_messages` の送った行に記録する。**【設計審査で要確認】失敗を書く欄が今あるか**。
- 保存は `_persist_meta_message`（`:601`）の platform の許可に `whatsapp` を足す（`:623`・`:557`）。リードの作成と `lead_channels` の書き込みは Messenger と同じ道（`:586`・`:683`・`:712`）を通す。
- 保存の後の処理（`:962` 以降）: 画面の即時更新・翻訳・担当への知らせは同じものを通す。プロフィール画像の取得は WhatsApp では取れないので飛ばす。Discord の知らせの題に WhatsApp の分岐を足す（`:995`〜`:998`）。

### 2-5. 送信（§9 の3・6）
- 入口は今の `POST /leads/{lead_id}/messages`（`backend/app/routers/leads.py:1805`）のまま。platform の許可に `whatsapp` を足す（`:1903`）。
- 送り先は最後に受けた文の `sender_id`（BSUID）。Graph へは `recipient` で送る（recon §3）。`to` は使わない（両方入れると `to` が勝つため）。
- `backend/app/services/meta_graph.py` に WhatsApp の送信関数を1つ足す（文・写真・定型文・リアクションの4種類を `type` で分ける）。宛先は `/<phone_number_id>/messages`。
- 送れる期間: `backend/app/services/messaging_window.py` に platform を引数で渡す。WhatsApp は「24時間以内＝普通の文も定型文も可」「24時間超・受信なし＝定型文だけ可」。7日の札は使わない。返す値に `can_send_template` を足し、今の3つの値の意味は変えない（Messenger/IG の動きを変えない）。
- 画面: `frontend/src/pages/inbox/useInboxState.ts:825` の `canSend` は普通の文だけの判定のまま。WhatsApp で `can_send_at_all=false` かつ `can_send_template=true` のとき、入力欄の代わりに定型文の欄（2-8）を出す。サーバー側でも同じ判定で 400 を返す（画面だけで止めない）。

### 2-6. 写真（§9 の9・11）
- 受信: 知らせの `image.id` で `GET /<id>` を引き、5分以内に鍵つきで取り込み、Discord と同じ `lead_attachments` に保存して配る道を `attachment_url` に入れる（recon §8-2・§4-2）。id は7日で失効するので、受けたその場で取り込む。
- 保存関数（`backend/app/discord_gateway/ticket_channel_writer.py:45`）を「鍵を付けて取りに行ける」形に広げ、置き場所を Discord 専用の所から共通の所（`backend/app/services/` 配下）へ移す。保存の道は1つにする。
- ファイル名はメッセージ番号を使わず、`lead_attachments.id` か、メッセージ番号の sha256 先頭で作る（recon §8-2：`/`・`+` が入るか未確認のため）。
- `lead_attachments.message_id` を `TEXT` に広げる（`meta_messages.message_id` と同じ。recon §8-2）。
- 送信: 今の `POST /leads/{lead_id}/messages/image`（`backend/app/routers/leads.py:2450`）に WhatsApp の分岐を足す。WhatsApp は JPEG/PNG/WebP・5MB までに絞る（recon §4-2）。`/<phone_number_id>/media` に上げて id で送る。送った写真は Discord と同じく `lead_attachments` に保存して配る（`:2629`〜`:2697` と同じ形）。
- 画面の写真の選び方は今のまま。WhatsApp で受け付けない形・大きさは、選んだ時に画面で止めて理由を出す（文言は i18n キー）。

### 2-7. リアクション（§9 の2・12）
- 表 `meta_message_reactions` の送り手の列 `reactor_discord_user_id` を `reactor_id` に名前を変える（意味は「その道での送り手の id」）。重複不可の決まりはそのまま付いてくる。道は親の `meta_messages.platform` で分かるので、列は足さない（同じ値を2か所に持たない）。
- 書き手を共通の関数1つにまとめる（今の `backend/app/discord_gateway/reaction_writer.py:130`〜`:147` を移す）。Discord のゲートウェイも WhatsApp もこの関数を呼ぶ。
- お客さんからのリアクション: `reaction.message_id` で `meta_messages` を引き、同じお客さんの前のリアクションを消してから1行入れる（WhatsApp は1人1つ）。`emoji` が無い知らせは「外した」なので行を消す。
- こちらからのリアクション: WhatsApp は写しが返らないので、Meta が受け付けた（返事に番号がある）時点でアプリが `is_bot_reaction=TRUE`・`reactor_id=<phone_number_id>` で書く。
- 押す入口: 今の `backend/app/routers/discord_reactions.py:121`（POST）は Discord の API だけを呼ぶ。道に依らない入口に広げる（パスは今の `frontend/src/pages/inbox/reactionPaths.ts:3` のまま使える形）。
- 画面: `frontend/src/pages/inbox/InboxMessageThread.tsx:568` の `canReact` に `whatsapp` を足す。ただし相手の文だけ・30日以内だけ（error 131009 の決まり。recon §4-2）。押せる絵文字は今の一覧（`frontend/src/pages/inbox/reactionEmojiPresets.ts:2`）を使う。
- 外す操作: WhatsApp で外す方法は公式に書かれていない（recon §4-2・未確認）。**この便では WhatsApp の文には外すを出さない**。自社の番号での実地の試しで外し方が確かめられたら、別の小さな便で足す。

### 2-8. 定型文（§9 の8）
- 一覧は Meta から毎回読む（`GET /<waba_id>/message_templates?status=approved`）。アプリに写しを持たない（データを分散させない・承認の取り消しもすぐ反映される）。
- 選ぶ欄は `frontend/src/components/Select.tsx` の金型（recon §8）。表示は「名前（言語）」。
- 【PO 2026-12-04「1」】差し込み（`{{1}}`・`{{name}}`）がある定型文も選べるようにする。送る前に空欄を埋める欄を出す。
- 空欄の数と名前は、一覧の `components[].type=BODY` の `text` と `example`（`body_text` か `body_text_named_params`）から読む（公式 Template management）。`parameter_format` が `POSITIONAL` なら `{{1}}` 順、`NAMED` なら名前で並べる。
- 空欄の入力は `frontend/src/components/TextField.tsx` の金型を使う。新しい部品は作らない。空欄が1つでも空なら送るボタンを押せない。サーバー側でも空欄の数が合わなければ 400 を返す。
- 見出し（HEADER）に写真・動画などがある定型文や、ボタンに差し込みがある定型文は、この便では一覧に出さない（埋める欄の形が文と違うため）。一覧に出さない理由は画面に1行で出す。**【設計審査で要確認】この線引きで A4 の合格に使う定型文が残るか（PO が作る定型文の形による）**。
- 送信は `type: "template"`・`template: {name, language: {code}, components: [{type: "body", parameters: [{type: "text", text}]}]}`。`NAMED` のときは各値に `parameter_name` を付ける（順不同）。`POSITIONAL` のときは文の中の順番どおりに並べる（公式 Template fundamentals・2026-12-04 確認）。宛先は本文の他の送信と同じく `recipient`（BSUID）。部品の誤りは error 132018。
- 送れるのは `status=APPROVED` だけ（同上）。一覧を毎回読むので、取り消された定型文は次に開いた時から出ない。
- 送った定型文は `meta_messages` に、本文を差し込み後の文で1行入れる（会話の置き場は1つ）。

## 3. 便の分け方（1回の本番反映に1つのテーマ）

| 便 | 中身 | DB | 危険 PR |
|---|---|---|---|
| 1-A-0 | ADR-098 の改訂・新しい ADR（WhatsApp の接続と送れる期間の決まり） | なし | いいえ（書類だけ） |
| 1-A-1 | DB: 2-2 の欄広げ・2-3 の表と振り分け・2-6 の欄広げ・2-7 の列名変え | あり | はい（PO「GO #番号」） |
| 1-A-2 | 受信（文・写真・system・リアクション受け）と接続の画面 | なし | いいえ |
| 1-A-3 | 送信（文・写真）と送れる期間・定型文 | なし | いいえ |
| 1-A-4 | リアクション送り | なし | いいえ |

- 1-A-1 の列名変えは、同じ PR で読み書きのコードも直す（名前だけ先に変えると今の Discord が止まるため）。**【設計審査で要確認】列名変えとコードの入れ替えの順番（反映中の止まり）**。

## 4. 受入条件と確かめ方

| 基準 | 検証方法 |
|---|---|
| A1: 10通が10通とも1分以内に受信箱に出る | 自社の番号へ試しのスマホから10通。各通の送った時刻と画面に出た時刻を表にし、10/10 で○ |
| A2: 10通返して10通届き失敗0 | 受信箱から10通。相手のスマホの画面で10/10、`meta_messages` の送った行10件・失敗の記録0件で○ |
| A3: 写真の受け・返しが両方の画面に出る | 受け1枚・返し1枚。受信箱と相手のスマホの両方に出て、`lead_attachments` に2行で○ |
| A4: 24時間過ぎは普通の文が画面で止まり、定型文は届く | 最後の受信から24時間を過ぎた相手で、普通の文の入力欄が出ない・API に直接送っても 400、定型文1通が相手のスマホに届けば○ |
| A6: 3通にリアクションを付け3つとも相手のその文に出る | 相手の文3通に付け、相手のスマホの画面で3/3 で○ |
| 受けたリアクションが文の下に出る（送り事項4） | 相手から3通に付けてもらい、受信箱の3通の下に出れば○。外したら消えれば○ |
| BSUID の付け替え | 試しで電話番号を変えるのは難しいため、自動の試験で system の知らせを流し、`lead_channels` の行が1行のまま新しい値になれば○ |
| 欄の長さ | 本物の PostgreSQL の試験で 131 文字の BSUID を `meta_messages`・`lead_channels` に書けて○ |
| Messenger/IG/Discord を壊さない | 今の試験が全部緑。本番で Discord のリアクション1回・Messenger の返信1回が今までどおりで○ |
| 画面の決まり | `ui-governance-gate` と `frontend-check` が緑、ja/en のキーが同数で○ |

## 5. 外部・過去事例

- 公式資料（Meta for Developers・2026-12-02〜03 取得。抜き書きは Mac の `/tmp/CC報告ファイル/meta-bin1a-recon/`）: 識別は BSUID、受けた写真の id は7日・URL は5分で失効、リアクションは「送った」の知らせだけ、定型文の一覧は WABA から取る。この設計の 2-1・2-6・2-7・2-8 はこれに直接従っている。
- 過去の自社の事例: Discord の写真を受けた時に保存する作り（attachment-storage 便4・便6）。URL の期限切れで写真が消えた経験から作った道で、WhatsApp の URL 5分の決まりにそのまま使える。
- 他社の数値つき導入事例は使わない。理由: この便の成否は Meta の決まりに合うかで決まり、他社の数値はその証明にならないため。

## 6. 弊害・危ない所と対処

| 危ない所 | 対処 |
|---|---|
| 列名変えで Discord のリアクションが止まる | 同じ PR でコードを直す。反映後すぐ Discord で1回試す |
| 振り分けの表の主キー変更で Messenger の受信が止まる | 便1-A-1 の前に設計審査で読み手を全部洗う。試験で Messenger の知らせを流す |
| WhatsApp の鍵の期限・取り消し | システムユーザーの鍵は期限なしを選べるが、取り消されたら送信が 401 になる。失敗を画面に「接続し直してください」と出す |
| 受けた写真の取り込みの失敗 | 失敗しても文の行は残し、写真の所に「取り込めませんでした」と出す（Discord と同じ扱い） |

## 7. 未決（PO に1件ずつ聞く）

1. （決定済み 2026-12-04「1」）定型文の差し込みは、空欄を埋める欄を出して送れるようにする。
2. 新しい WhatsApp 番号を Meta に登録済みか。【事実 2026-12-04】アプリ「Sales Anchor」（1250869697105619）には WhatsApp の使い道（WHATSAPP_BUSINESS_MESSAGING・必須の許可 whatsapp_business_messaging / whatsapp_business_management）が設定済み（Meta 開発者ツールの list_configured）。【未確認】番号そのものが登録済みかは、この道具では見えない。実装カードを出す前に WhatsApp Manager の画面で確かめる（PO に画面を見てもらうか、WhatsApp Business Tools の接続を足す）。

## 8. 設計審査

- 未実施。上の【設計審査で要確認】3件を含め、クラウドの審査に出してから PO へ。

## 維持の仕組み

- 守り手: `.github/workflows/migration-guard.yml`（便1-A-1 の DB 変更を危険 PR として止める）・`.github/workflows/ui-governance-gate.yml`（金型外の部品・色の直書きを止める）・`.github/workflows/test.yml`（WhatsApp の受信・送信・リアクション・欄の長さの試験を毎回流す）
- 対象: WhatsApp の知らせが捨てられること、24時間過ぎに普通の文が送れてしまうこと、リアクションの置き場が2つに分かれること、BSUID が欄に入らず保存に失敗すること。
