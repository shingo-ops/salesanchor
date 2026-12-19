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

したがって、次は**未確認**であり、Meta認証が済んだ事実から推測してはならない。

1. tenant006の会社番号がOBAかつCloud API番号か。
2. 対象App/WABAでGroups APIと`whatsapp_business_messaging`が使えるか。
3. Groups用Webhook購読があるか。
4. 英語の招待テンプレート名と承認状態。
5. 実機で、顧客・オーナー・担当者の各発言がWebhookとして届くか。

## 6. 実装開始を止める理由

外部状態が未確認のままDB・API・画面を作ると、グループID、参加者ID、招待失敗、受信Webhookの実データ形式を推測で決めることになる。これは親仕様書の「推測禁止」と、標準ワークフローの不明点プロトコルに反する。Meta側の読取り確認と、下記設計の未決業務ルールを確定するまで実装しない。
