# recon — WhatsApp 専用グループ

> この文書は何か（専門用語なしの1行）:
> WhatsApp の顧客別グループをSales Anchorにつなぐ前に、Metaの条件と今の仕組みを確かめた記録。

親: [../../specs/meta-integration/README.md](../../specs/meta-integration/README.md)
基準: origin/main `878d510f2`（2026-12-16）

## 1. 依頼の範囲

- 顧客ごとにWhatsAppグループを作る。
- グループには顧客・テナントオーナーを先に招待し、担当が決まった後に担当者を招待する。
- 実際の会話は参加者のWhatsAppで行い、全発言をSales Anchor受信箱へ取り込む。
- 管理者は全件、担当者は担当分だけをSales Anchorで見て、会社番号から返信できる。
- グループを作った後、顧客の個人WhatsAppへ英語の招待文と参加リンクを自動で送る。

## 2. Meta公式で確認した事実

| 事実 | 根拠 | 設計への影響 |
|---|---|---|
| Groups APIにはOfficial Business Account（OBA）が必要 | Meta Developers, *WhatsApp Groups API: Get Started* | tenant006の会社番号がOBAである実証が必須 |
| グループの会社番号はCloud API番号であり、WhatsApp Businessアプリ番号では使えない | 同上 | 会社番号の種別を実機で確認する |
| 参加者は招待リンクから自分で参加する | 同上 | 顧客・オーナー・担当者を自動追加・強制参加する機能は作らない |
| 招待リンクを送るにはGroup invite linkテンプレートの承認が必要 | 同上 | 英語招待文はテンプレート名・承認状態を先に確定する |
| グループ送信は`recipient_type: group`、受信Webhookには`group_id`と参加者BSUIDが含まれる | Meta Developers, *WhatsApp Groups Messaging* | グループIDと参加者BSUIDを電話番号とは別の事実として扱う |

公式文書:

- https://developers.facebook.com/documentation/business-messaging/whatsapp/groups/get-started
- https://developers.facebook.com/documentation/business-messaging/whatsapp/groups/groups-messaging

## 3. 現行実装の事実

| 項目 | 実測 | 結論 |
|---|---|---|
| Webhookの受信対象 | `backend/app/routers/webhook.py:848-866` は`page`と`instagram`だけを受ける。`backend/app/routers/webhook.py:601-762` の保存経路はその正規化済みイベント向け | WhatsApp Groups API受信の配線は無い |
| テナント逆引き | `backend/app/routers/webhook.py:66-89` はPage ID / Instagram IDで行う | WABA・会社電話番号ID・グループIDからテナントを特定できない |
| 送信 | `backend/app/routers/leads.py:1805-1827` と`:1898-1918` はMessenger/Instagram/Discordだけを受ける送信経路。`:1989-2013` はMessenger/InstagramのMeta送信だけを呼ぶ | グループへの送信経路は無い |
| 既存の会話本文 | `tenant_NNN.meta_messages`。ADR-119:78-86が統合時にも会話本文をここに保つと定める | 新しいメッセージ本文テーブルは作らない |
| 顧客チャネルID | `lead_channels` が顧客チャネルIDの権威（ADR-119:37-57） | `group_id`を顧客IDとして入れない |
| WhatsAppの既存ID決定 | ADR-098:31-37, 57-69は電話番号を前提にする | BSUIDを使うGroups APIとは整合しないので、ADR改訂が必要 |
| QAのテナント | `backend/AGENTS.md:7-9` と `docs/STANDARD-WORKFLOW.md:97-98` はtenant006をMeta App Review専用、tenant001を人のQA環境と定める | tenant006を通常QAに使わない。Meta側の接続資格確認と実機Reviewは区別する |

## 4. 既存ADR検索

- `git grep -i -l whatsapp origin/main -- docs/adr` の結果に、ADR-024・ADR-025・ADR-049・ADR-064・ADR-068・ADR-095・ADR-098・ADR-108・ADR-140がある。
- 最上位のSSOTはADR-095。多チャネル受信本体は別設計と明記されている（ADR-095:98-102）。
- ADR-098はグループ参加者のBSUIDをまだ扱わない。
- ADR-119は既存会話本文と顧客チャネルIDの置き場所を定める。

## 5. tenant006の外部状態

ローカルで `bash scripts/smoke/external-meta.sh --dry-run` を実行した結果、`META_APP_ID`・`META_APP_SECRET`・`META_PAGE_ID` は未設定だった。このスクリプトはPage/Instagram向けで、WABA、OBA、WhatsApp電話番号、Groups API利用資格、テンプレート承認、Groups用Webhook購読を検査しない。

2026-12-16 に本番環境を**読取りだけ**で確認した。秘密値は表示・保存していない。

- 環境にあるMeta関連設定は、App、OAuth、Page、Webhook確認用だけだった。`WHATSAPP_`で始まる設定は0件だった。
- Meta Graph APIのApp購読は`page`と`instagram`だけだった。`whatsapp_business_account`の購読は0件だった。
- したがって、現在の本番環境にはWhatsApp電話番号、WABA接続、WhatsApp用Webhookのいずれも配線されていない。この確認はGroups APIの利用資格を否定するものではないが、Sales AnchorからGroups APIを呼べる状態ではないことを証明する。

（この節は 2026-12-16 時点の記録。2026-12-22 の状態は §7 が正）

したがって、次は**未確認**であり、Meta認証が済んだ事実から推測してはならない。

1. tenant006の会社番号がOBAかつCloud API番号か。
2. 対象App/WABAでGroups APIと`whatsapp_business_messaging`が使えるか。
3. Groups用Webhook購読があるか。
4. 英語の招待テンプレート名と承認状態。
5. 実機で、顧客・オーナー・担当者の各発言がWebhookとして届くか。

## 6. 実装開始を止める理由

外部状態が未確認のままDB・API・画面を作ると、グループID、参加者ID、招待失敗、受信Webhookの実データ形式を推測で決めることになる。これは親仕様書の「推測禁止」と、標準ワークフローの不明点プロトコルに反する。Meta側の読取り確認と、下記設計の未決業務ルールを確定するまで実装しない。

## 7. 2026-12-22 の追加確認

### Meta 側の状態（管理用の道具で読み取り）

| 項目 | 結果 |
|---|---|
| 会社の専用番号 | PO の承認で1つ登録した。Cloud API への登録まで成功。番号の値はここに書かない |
| 番号とアカウントのつながり | 一覧では「登録済み」。番号を指定した照会では「送信用のアカウントにつながっていない」と出る。食い違いの原因は未確認。試し送信の前に確かめる |
| OBA | 未申請。公式の条件に「登録から30日以上」があるため、申請は 2027-01-21 以降 |
| Webhook | WhatsApp の受け取り先は未設定、購読0件 |
| アプリ | 開発モード。`whatsapp_business_messaging`・`whatsapp_business_management` は審査未申請 |
| 支払い方法・システムユーザー | どちらも未設定 |

### 公式資料で確かめたこと

| 事実 | 根拠 |
|---|---|
| 招待リンクは作り直すと前のリンクが全部無効になる。作り直さない限り同じリンクを取得できる | Groups API *Group management*「Get and reset group invite link」 |
| 会社が外した人は、招待リンクではそのグループに入れない | 同「Remove group participants」 |
| 参加者は1グループ最大8人 | *Groups API*「Quick facts」（Max group participants: 8） |
| 承認の設定を省くと `auto_approve`（承認なしで参加） | 同「Create group」 |
| 招待の定型文にはグループの ID を渡す。リンクへは Meta が置き換える | 同「Send group invite link template message」 |
| 参加・退会・外した時の知らせはある。招待を断った時の知らせは載っていない | *Webhooks for Groups API*（全文を確認） |
| Meta がグループを止めること・止めを解くことがあり、知らせが来る | 同「group_status_update webhooks」 |
| グループの文には `group_id` が付く。人は `from_user_id`（BSUID）で見分ける。電話番号は省かれることがある | *Group messaging*「Receive group messages」 |

公式文書: https://developers.facebook.com/documentation/business-messaging/whatsapp/groups/reference ／ https://developers.facebook.com/documentation/business-messaging/whatsapp/groups/webhooks

自分から退会した人が同じリンクで戻れるかは、読んだ範囲に記載が無く未確認。便1の実機で確かめる。

### 今のコード（origin/main `d7171174f`）

- 会話一覧は `meta_messages` をリードごとにまとめて作る（`backend/app/routers/meta_inbox.py:930-985`）。
- `meta_messages` にグループを表す列は無い（`backend/app/services/tenant.py:1040-1073`）。
- `lead_channels` は `UNIQUE (platform, external_id)`（`backend/app/services/tenant.py:1076-1085`）。グループの ID をここに入れない（§3 と同じ）。
- 会話一覧は `messaging.view` の権限だけで開き、担当では絞らない（`backend/app/routers/meta_inbox.py:873`）。`assigned_to` は「新規」の印の判定に使う（同 `:1032`）。
- 会話一覧の `platform` は `all|messenger|instagram|discord` だけを受け付ける（同 `:876`）。
- リードには `phone` がある（`backend/app/routers/leads.py:87`）。スタッフにも `phone` がある（`backend/app/schemas/staff.py:132`）。

### 担当が入る道（origin/main `97453a9eb`）

- `leads.assigned_to` に値が入る道は4つ。新規登録（`backend/app/routers/leads.py:429-457`）、更新（同 `:603`、変わったかの判定は `:590-593`）、統合の時の空欄の補い（同 `:3234-3242`）、保管からの復元（`backend/app/routers/archives.py:142-146`。`id` 以外の全列を書き戻すので、新しい id になる。本番で動くかは未確認）。
- 担当決定の Discord の知らせは、更新の道からだけ呼ばれる（`backend/app/routers/leads.py:770-787`）。新規登録・統合・復元では鳴らない。
- Discord と Webhook もリードを作るが、`assigned_to` は書かない（`backend/app/discord_gateway/dm_writer.py:140`、`backend/app/discord_gateway/ticket_channel_creator.py:511`、`backend/app/routers/webhook.py:563`・`:664`）。
- オーナーの判定は `is_tenant_owner`（`backend/app/auth/system_roles.py`）。管理者（admin）は含めない。

## 8. 2026-12-23 の追加確認

### 公式資料で確かめたこと（Meta の WhatsApp 料金とグループ料金の資料）

- 24時間の決まり: グループの誰かが書くと、グループ全体に24時間の窓が開く。閉じている間は定型文だけを送れる。
- 無料の枠: 会社番号1つにつき月1,000通（定型文以外で、届いた数）。繰り越しは無い。1対1とグループで共用する。グループは届いた人数分だけ減る。定型文は対象外。お客様からの文は無料。
- 支払い方法が無いと、枠を使い切った後の文は届かない。
- グループへ送れるのは文字・ファイル・定型文。押しボタン付きの文は送れない。
- 会社番号へ個別に届いた文は Webhook で受け取れる。スタッフ個人の番号とお客様の個別のやりとりは受け取れない。

公式文書（2026-12-23 に確認）: https://developers.facebook.com/documentation/business-messaging/whatsapp/groups/pricing ／ https://developers.facebook.com/documentation/business-messaging/whatsapp/pricing

### 今のコード（origin/main `159380d66`）

- `leads.assigned_to` は空を許す（`backend/app/services/tenant.py:376`）。新規リードの画面に担当の欄は無い。担当が空のリードの本番件数は未確認。
- Sales Anchor からの返事は `meta_messages.sent_by_staff_id` に送った人が残る（`backend/app/routers/leads.py:2104`）。今の画面は送った人の名前を出していない。
- Messenger・Instagram をアプリの外から返した文（`backend/app/routers/webhook.py:765` の `_persist_echo_message`）には、誰が書いたかの記録が無い。
- 見積書・請求書は PDF を保存するだけで、お客様へ送る機能は無い。`POST /quotes/{id}/send` は状態を変えるだけである（`backend/app/routers/quotes.py:315`）。受信箱に付けられるのは画像だけ（`backend/app/routers/leads.py:2444`）。
- お客様が開ける請求書の公開ページは無い。PayPal の受け取り用リンクは保存している（`backend/app/routers/invoices.py:1052-1073`）。

## 9. 2026-12-24 の追加確認

### 公式資料で確かめたこと（Groups API の管理と Webhook の資料）

- グループは `DELETE /<GROUP_ID>` で終わらせられる。参加者全員と会社番号が外れる。
- 結果は `group_lifecycle_update` の `type: group_delete` で届く。失敗の時は `errors` が付く。
- 使っているグループの一覧は `GET /<BUSINESS_PHONE_NUMBER_ID>/groups`、1つの詳しい情報は `GET /<GROUP_ID>?fields=…` で取れる。
- `total_participant_count` は会社番号を含まない人数である。上限の8人に会社番号を含むかは書かれていない。
- 終わらせた後に元へ戻す操作と、各人のスマホで過去の会話がどう見えるかは、この2つの資料では見つからなかった。

公式文書（2026-12-24 に確認）: https://developers.facebook.com/documentation/business-messaging/whatsapp/groups/reference ／ https://developers.facebook.com/documentation/business-messaging/whatsapp/groups/webhooks

### 今のコード（origin/main `3f14ba10a`）

- リードの行を消す道は3つ。削除（`backend/app/routers/leads.py:800` の `delete_lead`）、統合で消える側（同 `:3247`）、保管（`backend/app/routers/archives.py:75` の `archive_record`）。どれもグループの確認は無い。
- 統合は13の表の `lead_id` を付け替える（`backend/app/routers/leads.py:3065` の `LEAD_MERGE_TABLES`）。`unique` を付けた表では、残る側と重なる行を消す。空欄埋めには `assigned_to` も含まれる。
- 保管からの復元は `id` 以外を書き戻すので、新しい id になる（`backend/app/routers/archives.py:142-146`）。
- リードを消すと、`meta_messages.lead_id` は空になり行は残る（`backend/app/services/tenant.py:1043`）。
- 削除と統合は `leads.delete` の権限が要る（`backend/app/routers/leads.py:798`・`:3261`・`:3281`）。初期の役割ではマネージャーが持ち、営業は持たない（`backend/app/services/tenant.py:69-125`）。
- 保管は `archive.manage` の権限が要る（`backend/app/routers/archives.py:74`）。今の画面が使うのは保管の一覧と復元だけで、リードを保管する入口は無い（`frontend/src/pages/archives/ArchivesPage.tsx:17`・`:28`）。
- スタッフの登録の削除は `staff` の行と副テーブルを消し、`leads.assigned_to` を変えない（`backend/app/routers/staff.py:637` の `delete_staff`）。`leads.assigned_to` の列の定義に外部キーは書かれていない（`backend/app/services/tenant.py:376`）。
- スタッフの更新（`backend/app/routers/staff.py:549` の `PATCH /staff/{staff_id}`）では、状態（`backend/app/schemas/staff.py:102` の `status`）だけを変えられる。削除とは別の操作である。
- 担当者に指定できる人の確認は `public.users` を見るだけで、`staff` の行があるかは見ない（`backend/app/services/tenant_users.py:9-18`。呼び出しは `backend/app/routers/leads.py:415`・`:518`）。
- 初期の役割のうち、オーナーは全権限、システム管理者は `system.manage` 以外の全権限を持つので、どちらも `leads.delete` を含む（`backend/app/services/tenant.py:56`・`:65`）。
