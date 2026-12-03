# 設計審査 v1: 段1・便1-A design.md（architect）

> この文書は何か（専門用語なしの1行）:
> WhatsApp 便の設計の下書きを、今のコードと決まりに照らして確かめた結果と、直してほしい所の一覧。

- 審査した物: `origin/release/meta-integration-bin1-recon` bd1baae14 の `docs/handoff/meta-integration-bin1/design.md`（全148行）
- 現在地: 同じ枝の `recon.md`（§0〜§10）。親: `docs/specs/meta-integration/README.md`・`kgi.md`（A1〜A6）
- 照合の基準: `origin/main` f3aa7fff7（行番号はすべてこの版で数えた値）
- 審査者: Claude（architect 役・クラウド・読むだけ）。**同じ会社の AI どうしの審査**であり、独立した第三者の審査ではない
- 日付: 2026-12-03

## 判定: **REVISE**

1. 「要確認」4件はすべて実物で答えが出た。うち2件（振り分けの表の主キー変更・列名変え）は、design のままだと**反映の途中で Messenger の接続と Discord のリアクションが止まる**ことがコードから分かった（R1・R2）。
2. file:行番号の引用 36 か所は origin/main と全部一致した。ただし「電話番号の置き場」の文だけ、引用先のコードが別の表を読んでおり中身が食い違う（R4）。
3. 正本1つ・金型・i18n の方針は守れているが、制約（重複不可・CHECK）の書き方が抜けている所が3つあり（R3・R5・R6）、受入条件に「壊さない」側の○×が足りない（R8）。

## (1)〜(5) の判定表

| 見る点 | 判定 | 一言 |
|---|---|---|
| (1) 要確認4件に実物で答える | ○（答えは出た） | 答えの結果、design の直しが要る（R1・R2・R7） |
| (2) file:行番号が origin/main と合う | ○ | 36 か所一致。内容の食い違い1件（R4） |
| (3) CHECK・UNIQUE・NOT NULL・RLS の穴 | × | 振り分けの番号の会社またぎ重複・リアクションの重複・付け替えの衝突（R3・R5・R6） |
| (4) 正本1つ・分散させない・金型・i18n | △ | 電話番号の置き場が曖昧（R4）・未対応の種類の文言を DB に書く読み方ができる（R9） |
| (5) 受入条件が○×で判定でき迷わない | × | 「壊さない」側と境目の試験が足りない（R8） |

## (1) 「設計審査で要確認」4件への答え（事実）

### Q1. `public.meta_page_routing` の主キーを `(tenant_id, config_kind, config_id)` に変える影響

【事実】主キーに依存しているのは書き手だけ。読み手は主キーを使っていない。

| 場所 | 中身 | 主キー変更の影響 |
|---|---|---|
| `migrations/043_create_meta_page_routing.sql:36` | `PRIMARY KEY (tenant_id, config_id)` | 変える対象 |
| `migrations/044_create_meta_page_routing_trigger.sql:44`〜`:48` | DELETE は `tenant_id` と `config_id` だけで消す | `config_kind` で絞らないと、同じ番号の WhatsApp の行も消える（`tenant_meta_config.id` と `tenant_whatsapp_config.id` は別の連番なので同じ値になりうる） |
| `migrations/044_create_meta_page_routing_trigger.sql:64` | `ON CONFLICT (tenant_id, config_id) DO UPDATE` | 主キーを変えると、この列の組に合う重複不可が無くなり、PostgreSQL はこの INSERT を誤りにする。トリガは `AFTER INSERT OR UPDATE OR DELETE`（`:78`）なので、**`tenant_meta_config` への書き込み（Page の接続・鍵の更新・切断）がすべて失敗する** |
| `backend/app/services/tenant.py:2783`〜`:2825` | 新しい会社用に同じトリガを持つ（044 の写し。`:2791`〜`:2793` DELETE・`:2810` ON CONFLICT） | 044 と同じく直す必要がある。直さないと新しい会社で同じ失敗 |
| `backend/app/routers/webhook.py:86`〜`:99` | 読み手。`WHERE {column} = :v AND is_active = TRUE ORDER BY tenant_id LIMIT 1`。`column` は `:86` の許可の集合（page_id・instagram_business_account_id）だけ | 主キーには依存しない。`whatsapp_phone_number_id` を許可の集合に足す必要がある |
| `backend/app/routers/webhook.py:192`〜`:200` | 読み手（IG の id から page_id を引く） | 影響なし |
| `scripts/qa/seed-tenant.sql:222`〜`:225` | `config_kind` を指定しない INSERT | `config_kind` に既定値 `'page'` があれば動く。無ければ失敗 |
| `scripts/qa/cleanup-smoke-data.sh:88`〜`:90` | page_id 等で消す | 影響なし |
| `backend/tests/test_webhook_instagram.py:481`〜`:546` | 読み手の試験（SQL の文字で判定） | 影響なし |
| `backend/app/ops/tenant_rls_allowlist.py:42`〜`:45` | RLS を付けない理由の説明 | WhatsApp の番号でも引く旨を足すのが望ましい（L） |
| `migrations/20261024_100300_create_ai_cloud_views.sql:161`〜`:162` | AI の読むだけの道の分類 | 新しい列は分類が無いと伏せる側に倒れる（`migrations/20261024_100000_create_ai_cloud_meta.sql` の build_views）。行を足すのが望ましい（L） |
| `scripts/migration-guard/protected-tables.txt:20` | この表は保護対象（ADR-155） | 下の「見張り」の項 |
| `backend/AGENTS.md:17` | 新しい会社の点検で行の有無を見る | 影響なし |

【事実・見張り】`scripts/check-migration-value-writes.py:158`〜`:161`（確認7）は、追加・変更された `migrations/*.sql` の、コメントでない行に `INSERT INTO public.meta_page_routing` や `DELETE FROM public.meta_page_routing` があると止める。確認7には例外の一覧が無い（例外の一覧 `reference-allowlist.tsv` が効くのは確認8だけ・`:164`〜`:174`）。同期の関数の本文にはこの2つが入るので、**トリガ関数を作り直す SQL を新しい `migrations/*.sql` に書くと migration-guard で止まる**（コードを読んだ結果。実走は未確認）。044 も今は `scripts/migrate_meta_page_routing.py` から流す型紙（`migrations/044_create_meta_page_routing_trigger.sql:2`）。

【事実・反映の順番】`.github/workflows/deploy.yml` は、コードの入れ替え（`:540` の blue-green 切替・`:567` の discord-gateway 等の起動）の**後で**、DB の変更（`:1168`〜`:1186` の `run_all_migrations.sh`）を流す。

→ 結論: 主キー変更は可能だが、①主キー変更 ②044 と `tenant.py` の両方の関数を `config_kind` 付きに作り直す、を**同じ1つの取引の中で**行わないと、その間の Page の書き込みが全部失敗する。②は migration-guard の確認7に当たるため、置き場所（`scripts/migrate_*.py` 経由など）を design で決める必要がある（R1）。

### Q2. `statuses` の失敗を書く欄が `meta_messages` にあるか

【事実】ある。新しい欄は要らない。

- `error_code VARCHAR(50)`・`error_message TEXT`（`migrations/041_extend_meta_messages.sql:43`〜`:44`、新しい会社は `backend/app/services/tenant.py:1516`〜`:1517`）
- 画面はすでにこの欄で失敗を出す: 読み手 `backend/app/routers/leads.py:1055`・`:1100`〜`:1101`、表示 `frontend/src/pages/inbox/InboxMessageThread.tsx:565`（`failed = !!msg.error_code`）・`:595`・`:619`
- 別に `status VARCHAR(20) DEFAULT 'sent'` がある（`migrations/20260622_010000_add_meta_messages_master_history_columns.sql:38`）が、会話の一本化のために足した列で、`backend/app` に読み手は見つからなかった（`git grep` で該当なし）。意味が決まっていないので、この便では使わないのが安全（R7）。

### Q3. 見出しに写真・ボタンに差し込みがある定型文を外す線引きで A4 が判定できるか

【事実】A4 の○×は「24時間過ぎの相手に定型文なら届けば○」（`docs/specs/meta-integration/kgi.md:23`）で、定型文の形は問わない。本文だけの承認済み定型文が1つあれば判定できる。

【未確認】PO がどの形の定型文を作るか。Meta の定型文の作りの決まりは、この審査では公式資料を開いていないので確かめていない。

→ 線引きそのものは A4 の判定を妨げない。ただし ①「本文だけ（または差し込みの無い見出し）の承認済み定型文が1つ以上あること」を A4 の前提として受入条件と §7 未決に書く、②見出しが**文字で差し込みがある**場合の扱いが design に書かれていない（写真等だけを外すと書いてある）、の2点を直す（R7）。

### Q4. 列名 `reactor_discord_user_id`→`reactor_id` とコードの入れ替えの順番

【事実】
- 列を使うコードは5か所: `backend/app/discord_gateway/reaction_writer.py:134`・`:160`・`:174`（書き手）、`backend/app/routers/leads.py:951`・`:1120`（読み手）。ほかに `backend/app/services/tenant.py:1856`・`:1861`（新しい会社の作り）、試験 `backend/tests/conftest.py:2266`・`backend/tests/test_discord_reaction_wiring.py:41`・`backend/tests/test_lead_regression_generate.py:275`、分類 `migrations/20261024_100300_create_ai_cloud_views.sql:494`。
- 反映は「コードの入れ替え → DB の変更」の順（Q1 の deploy.yml）。discord-gateway は `deploy.yml:567` で新しいコードで起きるので、DB の変更が終わるまで**新しい列名で INSERT して失敗し、その間の Discord のリアクションは記録されない**。読み手は失敗を握りつぶして `reactions=[]` を返す（`backend/app/routers/leads.py:1134`〜`:1140`）ので、その間は画面からリアクションが消えて見える。DB の変更が失敗すると、この状態が直るまで続く。
- `backend/AGENTS.md:28` は「カラム削除・**リネーム**・型変更は要PO確認」と定めている。design は列名変え（2-7）・型を広げる（2-2 の `VARCHAR(100)→255`、2-6 の `lead_attachments.message_id`→`TEXT`）を含むが、この確認に触れていない。

→ 結論: design の「同じ PR でコードも直す」では止まりを防げない（同じ PR でも反映の順でずれる）。R2 のどちらかに直す。

## (2) file:行番号の照合

design の引用 36 か所を `origin/main` f3aa7fff7 で1行ずつ開いた。**全部、書かれた中身の行に当たった**（例: `webhook.py:862` = `if object_type not in ("page", "instagram")`、`leads.py:1903` = `if platform not in ("messenger", "instagram", "discord")`、`InboxMessageThread.tsx:568` = `const canReact = msg.platform === "discord" && …`、`040…sql:26`〜`:28` = 必須の3列、`ai_cloud_views.sql:629` = `tenant_meta_config` の分類の行）。

食い違い1件: 2-1 の「電話番号は `customer_contact_channels` 側に入れる（保存の場所は今の手入力の道 `contact_channel_links.py:54`・`:69` と同じ）」。`backend/app/routers/contact_channel_links.py:144` が読むのは `contact_contact_channels`（担当者 `contacts` に付く表・`:134`）で、`customer_contact_channels`（`migrations/026_create_customer_contact_channels.sql`）ではない。引用の行と文が合っていない（R4）。

## (3) 制約と書き込みの道の照合

| 書き込みの道 | 表 | 穴 |
|---|---|---|
| 受信（会社の特定） | `meta_page_routing` | 番号の重複不可が会社の中だけ（design「有効な phone_number_id は1つ」）。読み手は `ORDER BY tenant_id LIMIT 1`（`webhook.py:96`〜`:98`）なので、2社が同じ番号を入れると、番号の小さい会社へ黙って入る（R3） |
| 受信（会社の特定） | `meta_page_routing` | `config_kind` の CHECK と「page なら page_id 必須・whatsapp なら番号必須」の CHECK が design に無い（R3） |
| 受信・付け替え | `lead_channels` | `UNIQUE (platform, external_id)`（`tenant.py:1084`）。新しい BSUID の行が先にできていると、`previous_user_id`→新しい値の書き換えが重複で失敗する。その時の扱いが無い（R5） |
| 送信 | `meta_messages` | 送り先は「最後に受けた文の `sender_id`」（`leads.py:1874`〜`:1882`・`:1935`）。BSUID の付け替え後、新しい値の文が来るまで古い BSUID に送る（R5） |
| リアクション（受け・送り） | `meta_message_reactions` | 重複不可 `(meta_message_id, emoji_name, emoji_id, reactor_…)`（`migrations/20260927_100000_create_meta_message_reactions.sql:57`〜`:58`）の `emoji_id` は NULL 可。PostgreSQL は既定で NULL どうしを別物と数えるので、絵文字が普通の文字（`emoji_id` NULL）の時は `ON CONFLICT … DO NOTHING`（`reaction_writer.py:137`）が効かない。WhatsApp は全部この形なので、同じ知らせの再送で行が重なる（R6） |
| リアクション | RLS | `tenant_id` の既定値は `current_setting('app.tenant_id')`、方針も同じ値で絞る（同 `:47`・`:87`〜`:88`）。受信の道は `set_tenant_context` を呼ぶ（`webhook.py:907`）。新しい共通の書き手もこれを通すことを design に1行書く（L4） |
| 写真 | `lead_attachments` | `message_id` を `TEXT` にする（2-6）のは型変更＝要PO確認（`backend/AGENTS.md:28`）。重複不可（`migrations/20260902_100000_create_lead_attachments.sql:85`）は型を変えても残る |
| 接続 | `tenant_whatsapp_config` | 鍵の列名 `access_token_encrypted` は AI の道で自動で外れる（`migrations/20261024_100000_create_ai_cloud_meta.sql:76` の `_encrypted$`）。○ |

## (4) 正本1つ・分散・金型・i18n

- ○ 会話は `meta_messages` 1つ（ADR-095）、定型文は写しを持たない、リアクションの書き手を1つにまとめる、写真の保存の道を1つにする、振り分けの表を2つにしない。
- ○ 部品は `Select`・`TextField` の金型（`frontend/src/components/Select.tsx`・`TextField.tsx` は存在）。ADR-144 §4 の「金型が無ければ PO 許可」に当たる新部品は無い。
- △ 電話番号の置き場が曖昧（R4）。候補が `customer_contact_channels`・`contact_contact_channels`・`leads.whatsapp_link`（`tenant.py:1512`）と3つあり、決めないと分散する。
- △ 「（未対応の種類: <type>）」を本文に書くと読める（2-4）。DB に日本語の文を固定すると英語の画面で直せない（ADR-027）。R9。

## REVISE の直し（design.md のどこをどう直すか）

- **R1（2-3・§3・§6）** 主キー変更の手順を書き足す。①`config_kind TEXT NOT NULL DEFAULT 'page'` を足す ②主キーを付け替える ③044 と `backend/app/services/tenant.py:2783`〜`:2825` の関数を、DELETE を `config_kind` でも絞り、ON CONFLICT を新しい主キーにした形へ作り直す、①〜③を1つの取引で流す。③は migration-guard 確認7に当たるため、`scripts/migrate_*.py` 経由など流す場所を決めて書く。WhatsApp 用のトリガ関数は `config_kind='whatsapp'` 固定で別に作る。`webhook.py:86` の許可の集合に `whatsapp_phone_number_id` を足すことも書く。
- **R2（2-7・§3「要確認」・§6 1行目）** 列名変えの止まりを防ぐ形に直す。案A: 列名は変えず、意味を「その道での送り手の id」に広げることを COMMENT と ADR に書く（DB 変更なし・止まりなし）。案B: 広げて縮める2段（新しい列を足す→コードが新しい列を使う版を出す→古い列を外す便を別に出す）。どちらでも、`backend/AGENTS.md:28` の要PO確認（リネーム・型変更。2-2・2-6 の型を広げる件も含む）を §7 未決に足し、PO の答えを書く。「同じ PR でコードも直す（名前だけ先に変えると止まるため）」の文は、反映の順と合わないので書き直す。
- **R3（2-3）** `meta_page_routing` に CHECK を書く: `config_kind IN ('page','whatsapp')`、`config_kind='page'` なら `page_id` 必須、`'whatsapp'` なら `whatsapp_phone_number_id` 必須。`whatsapp_phone_number_id` に**会社をまたいだ**重複不可（`WHERE is_active` の部分索引）を付ける。列の型と長さも書く。
- **R4（2-1）** 電話番号の置き場を1つに決めて書き直す。引用を正しい表と行にする（今の `contact_channel_links.py` は `contact_contact_channels` を読む）。webhook で作るリードに担当者（contact）が無い場合にどこへ入れるかも書く。
- **R5（2-1・2-5）** 付け替えの衝突と送り先: ①新しい BSUID の `lead_channels` 行が既にある時の扱い（2つのリードをどうするか）を書く。②送信の送り先を `lead_channels.external_id`（正本）から取るか、付け替え時に何を更新するかを書く。
- **R6（2-7）** WhatsApp のリアクションの重複を防ぐ書き方を決める。例: 受け・送りとも「同じ文・同じ送り手の行を消す→入れる」を1つの取引で行い、親の `meta_messages` の行を `FOR UPDATE` で押さえる。制約を `NULLS NOT DISTINCT` に変える案は制約の変更なので要PO確認。
- **R7（2-4・2-8・§4・§7）** ①`statuses` の失敗は `error_code`・`error_message` に書く（`message_id` で引く・`direction='outbound'`）、`status` 列は使わない、と書いて「要確認」を外す。②見出しが文字で差し込みがある定型文の扱いを書く。③A4 の前提「本文だけの承認済み定型文が1つ以上」を受入条件と §7 に書く。
- **R8（§4）** 受入条件を足す（どれも○×で書く）: (a) 主キー変更の後、Page の接続・鍵の更新・切断で `tenant_meta_config` の書き込みが成功し `meta_page_routing` の行が1行のまま（本物の PostgreSQL の試験）、(b) 同じ番号を2社に入れると2社目が失敗、(c) 同じリアクションの知らせを2回流しても行が1つ、(d) `statuses` の失敗を流すと送った行の `error_code` が埋まり画面に失敗が出る、(e) 定型文の空欄の数が違うと 400、(f) WhatsApp で GIF・5MB超の写真が画面とサーバーの両方で止まる、(g) 未対応の種類の知らせで1行残る、(h) 反映中の止まりの確認（R2 の案に応じて）。
- **R9（2-4・§6）** 未対応の種類・写真の取り込み失敗は、DB には種類の印（例: `attachment_type` や raw_payload）だけを残し、画面で `t("key")` で出す形と書く（ADR-027）。

## 軽い指摘

- **L1** §8 は「【設計審査で要確認】3件」とあるが本文は4件。
- **L2** ヘッダは「作成 2026-12-03」で、本文に 2026-12-04 の PO 決定と確認がある。更新日の行を足す。
- **L3** ADR-136 は `docs/adr/` に2本ある（`ADR-136-cc-bot-github-identity.md`・`ADR-136-company-stats-ssot.md`）。§1 で指すファイル名を書く。
- **L4** 新しいリアクションの共通の書き手が `set_tenant_context` を通すこと（RLS の既定値が `app.tenant_id`）を 2-7 に1行。
- **L5** 2-5「24時間超・受信なし＝定型文だけ可」の「受信なし」は送り先（BSUID）が無く送れない。書き分ける。
- **L6** 新しい migration の登録先: `backend/AGENTS.md:34` は deploy.yml、`.github/workflows/deploy.yml:277` は `scripts/run_all_migrations.sh` と書いている。便1-A-1 の作業カードでどちらに足すか明記する。
- **L7** 画面の試験（vitest）は `frontend-check.yml` から `e2e.yml` に移っている（`.github/workflows/e2e.yml:89`）。§4「画面の決まり」の確かめ方の名前を合わせる。
- **L8** `meta_page_routing`・`tenant_whatsapp_config`・`reactor_id` の分類行を `migrations/20261024_100300_create_ai_cloud_views.sql` に足す（無くても伏せる側に倒れるが、`:494` の古い列名が残る）。
- **L9** ADR-098 §3 はリンクを ID から作る（WhatsApp は電話番号前提）。BSUID だけの相手はリンクを作れないことを 1-A-0 の改訂文案に入れる。
- **L10** 鍵を super admin が会社の表へ入れる道は、ADR-025 の監査記録（audit_log）を残すと書く。

## 未確認

- migration-guard 確認7がトリガ関数の本文で実際に止まるか（コードを読んだ結果のみ。実走していない）。
- 本番の `meta_page_routing` に今入っている行数と、`tenant_meta_config.id` の値の範囲（読むだけの道も使っていない）。
- Meta の定型文の見出し・ボタンの差し込みの決まり（公式資料をこの審査では開いていない）。
- `leads.py:1134` で握りつぶした誤りの後、同じ接続で次の SQL が通るか（取引が中断状態になるか）。
