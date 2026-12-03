# 設計: AI の読み取り用の写し（ai_ro）から、予定の中身の列を外す

- 親の設計: `docs/handoff/google-oauth-verification/design.md`（Google 審査の手順3。個人情報のページの §14）
- 対象 ADR: ADR-1024（AI 用の読み取り専用 DB の道）。本設計は ADR-1024 に「改訂（予定の中身、2026-12-03）」を足す。ADR-1052（クラウド相談係の伏せたビュー）は変えない。
- 状態: 設計案作成済み（Opus）・PO 承認済み（方向。下記 §1）・設計審査済み（Opus の自己審査 APPROVE 2026-12-03。同じ AI の審査で独立した第二者審査ではない。実物の SQL・試験の補助・凍結の検査・正規表現の一致の試験と照合済み）

## 1. 目的と PO の言葉

- PO「開発や保守運用のために読む鍵は使いたいがどうすればいい」→ Opus が「鍵も読める表も今のまま。予定の表の中身の欄だけ AI から見えなくする」を提案 → PO「1」（2026-12-03 JST）。
- 目的: 個人情報のページ §14 の「Google から取り込んだ予定を AI に送らない」「Limited Use を守る」を、実物と一致させる。
- Google API Services User Data Policy（Last updated February 15, 2024・2026-12-03 に原文を取得）の Limited Use: "Don't allow humans to read the data, unless: You first obtained the user's affirmative agreement to view specific messages, files, or other data ...; It is necessary for security purposes (for example, investigating a bug or abuse); It is necessary to comply with applicable law; or The data (including derivations) is aggregated and used for internal operations ..."。開発用の AI が常に題名などを読める状態は、この例外に当たらない。

## 2. 現在地（事実）

- `migrations/20261017_130100_create_ai_ro_views.sql:23` 拒否は列名の規則（`deny`）だけ。表ごとの除外は無い。
- `migrations/20261017_130100_create_ai_ro_views.sql:34-41` 列を選ぶ箇所。`:78-79` で ai_reader に SELECT。
- `scripts/run_all_migrations.sh:423` このファイルは記録の外で、反映のたびに最後に流れる（`run_sql` の行ではないので、`scripts/check_migration_freeze.py` の凍結の対象外。前例: 108da716a で同じファイルを書き換え済み）。
- ai_reader を使う道は2つ: 手元の `~/.ssh/salesanchor-reader`（`backend/app/ops/readonly_query.py`）と、クラウドからの HTTPS 窓口（`backend/app/ops/read_window_http.py:1-5`）。どちらも ai_ro だけを読む。
- 本番（2026-12-02 10:26 JST、列名だけ取得）: ai_ro の `tenant_001/003/004/005/006__calendar_events` の5本に、title・description・location・meet_url・recurrence_rule が出ている。
- 本番（2026-12-03、件数だけ取得）: ai_ro のビューは 604 本、そのうち予定の表は 5 本。tenant_004 の予定 47 件のうち google_calendar_id='primary' が 34 件、`@` を含むものは 0 件。`public.tenant_google_calendar_config` と `public.google_webhook_subscriptions` の calendar_id は 2 件ずつで、すべて 'primary'。
- クラウドの相談係用の写し（`migrations/20261024_100300_create_ai_cloud_views.sql:375-380`）は、予定の題名などをすでに伏せている。

## 3. 変更の中身

### 3-1 外す列（表 calendar_events だけ。全テナント）

| 列 | 外す理由 |
|---|---|
| title | 予定の題名（利用者の中身） |
| description | 予定の説明（利用者の中身） |
| location | 予定の場所（利用者の中身） |
| meet_url | 会議のリンク（入れば会議に入れる） |
| recurrence_rule | 繰り返しの決まり（利用者の生活の形が分かる） |

残す列（不具合の調べに使う）: id・user_id・calendar_type・start_datetime・end_datetime・is_all_day・google_event_id・google_calendar_id・source・sync_status・sync_origin_id・last_synced_at・created_by_user_id・created_at・updated_at・category・recurring_event_id・original_start_datetime・is_cancelled・color_key（20本）。
google_event_id は Google が振る番号で中身を含まない。google_calendar_id は本番の値がすべて 'primary'（上の事実）。

アプリで作った予定（source=app）の題名も同じ列なので、一緒に見えなくなる。これは受け入れる（表を分けて扱うと、どちらの行か AI が判断する道が要り複雑になる）。

### 3-2 SQL の変更（`migrations/20261017_130100_create_ai_ro_views.sql`）

変更前 `:23`:
```
  deny constant text := '^password|_encrypted$|_secret|_token|hash|^secret|^api_key|private_key|credential|account_number|^iban$';
```
変更後（`deny` の行はそのまま。下に1行足す）:
```
  deny constant text := '^password|_encrypted$|_secret|_token|hash|^secret|^api_key|private_key|credential|account_number|^iban$';
  -- 表を決めて外す列（ADR-1024 改訂 2026-12-03）。Google から取り込む予定の中身を AI に読ませない。
  hide constant text[] := ARRAY['calendar_events.title', 'calendar_events.description', 'calendar_events.location', 'calendar_events.meet_url', 'calendar_events.recurrence_rule'];
```
変更前 `:34-41`:
```
    SELECT
      string_agg(quote_ident(a.attname), ', ' ORDER BY a.attnum)
        FILTER (WHERE lower(a.attname) !~ deny),
      count(*) FILTER (WHERE lower(a.attname) !~ deny),
      count(*) FILTER (WHERE lower(a.attname) ~ deny)
    INTO cols, n_kept, n_ex
```
変更後:
```
    SELECT
      string_agg(quote_ident(a.attname), ', ' ORDER BY a.attnum)
        FILTER (WHERE lower(a.attname) !~ deny AND NOT ((t.rel || '.' || lower(a.attname)) = ANY (hide))),
      count(*) FILTER (WHERE lower(a.attname) !~ deny AND NOT ((t.rel || '.' || lower(a.attname)) = ANY (hide))),
      count(*) FILTER (WHERE lower(a.attname) ~ deny OR (t.rel || '.' || lower(a.attname)) = ANY (hide))
    INTO cols, n_kept, n_ex
```
`deny` の文字（`backend/tests/ops/test_deny_column_regex_sync.py` が3か所の一致を見ている）は変えない。表の名前は public・tenant_* のどちらでも同じ扱い（今は tenant_* にしかない）。

### 3-3 試験（`backend/tests/ops/test_ai_ro_views.py` の末尾に1つ足す）

`test_calendar_event_content_is_hidden`:
- `tenant_003.calendar_events` を (id int, title text, description text, location text, meet_url text, recurrence_rule text, start_datetime timestamptz, source text, sync_status text, google_event_id text) で作る。
- 別の表 `tenant_003.calendar_categories` を (key text, name text, title text) で作る（表が違えば title は残ることの確認）。
- ビューを作り直し、`ai_ro.tenant_003__calendar_events` の列が `['google_event_id','id','source','start_datetime','sync_status']`（並べ替え後）であること、`ai_ro.tenant_003__calendar_categories` の列が `['key','name','title']` であることを確かめる。
- 既存の `_make_table`・`_rebuild_views`・`_rows` を使う（`test_bank_account_number_and_iban_are_hidden` と同じ形）。

### 3-4 ADR-1024 に改訂を足す（`docs/adr/ADR-1024-ai-readonly-db-path.md` の末尾）

```
### 改訂（予定の中身、2026-12-03）

- 決定: 列名の拒否リストに加え、表を決めて外す列の一覧（`hide`）を `migrations/20261017_130100_create_ai_ro_views.sql` に置く。最初の対象は calendar_events の title・description・location・meet_url・recurrence_rule。
- Why: Google から取り込んだ予定の中身を、開発・運用の AI が常に読める状態は、Google API Services User Data Policy の Limited Use（人が読むのは同意・不具合や悪用の調べ・法令・集計に限る）と、個人情報のページ §14 の記載に合わない。列名（title など）はほかの表にもあり、列名の規則では外せない。
- 中身が要る調べ: PO が画面で見るか、その回だけ PO の許可を取る（ADR-1052 の伏せを外す道と同じ考え）。
```
ADR の題名・状態は変えない。`node scripts/generate-adr-index.js` を流し、差分が出たら一緒に入れる。

## 4. 触らない範囲

- `deny` の文字・`backend/app/ops/readonly_query.py`・`migrations/20261024_*`（ai_cloud）・`scripts/run_all_migrations.sh`・ほかの表・画面・アプリの裏側。
- `migrations/20261130_100000_create_ai_dev001_writer_role.sql`（テナント001だけに書ける道）。テナント001 の予定は本番でアプリ作成の3件だけで、Google の予定は無い（2026-12-02 確認）。今回は変えない。

## 5. 受け入れ条件

| 基準 | 検証方法 |
|---|---|
| K1 試験が通る | CI の pytest で `backend/tests/ops/test_ai_ro_views.py` と `backend/tests/ops/test_deny_column_regex_sync.py` が合格 |
| K2 本番の予定の写しから5列が消える | 本番反映後、`SELECT table_name, count(*) FILTER (WHERE column_name IN ('title','description','location','meet_url','recurrence_rule')) AS hidden_left, count(*) AS cols FROM information_schema.columns WHERE table_schema='ai_ro' AND table_name LIKE '%calendar_events' GROUP BY 1` が5行・hidden_left すべて 0・cols すべて 20 |
| K3 ほかの写しは減らない | 本番反映後の ai_ro のビューの本数が 604 以上（同じ日に表が足されたら、その分だけ増える） |
| K4 読む鍵は使える | 本番反映後、`SELECT count(*) FROM ai_ro.tenant_004__calendar_events` が手元の鍵で返る（47 前後） |
| K5 ほかの表の title は残る | 本番反映後、`ai_ro` で column_name='title' の列が calendar_events 以外に 5 本以上（変更前 2026-12-03: 5 本・全体 10 本） |

## 6. 危険と対処

- 危険: SQL の誤りで ai_ro が作れない → `scripts/run_all_migrations.sh` の作り直しは失敗しても反映を止めず、AI が読めない側に倒れる（ADR-1024 改訂 2026-10-21）。K2〜K4 で気づく。戻し方は、このコミットを戻す PR を出して反映する。
- 本番反映は migrations/ を含むため ADR-135/136 の危険 PR。GO は PO の委任に基づき Opus が出し、PR 本文に GO 記録を残す。反映の前に本番の控え（deploy.yml の backup の段）が走ることを実行記録で確かめる。

## 7. 維持の仕組み

- 守り手: Opus（設計担当）。`backend/tests/ops/test_ai_ro_views.py` の `test_calendar_event_content_is_hidden` が CI で毎回走る。
- 試験 K1 が CI で毎回走る。誰かが `hide` を消すと試験が落ちる。
- 外す列を足すときは、この一覧に足し、試験を足す（ADR-1024 改訂に書く）。

## 8. 外部・過去事例の参照と我々への応用

- 外部の導入事例は使わない。過去事例: 同じ考えで伏せた列を持つのが `migrations/20261024_100300_create_ai_cloud_views.sql:375-380`（クラウドの相談係の写し）で、今回はその扱いを ai_ro にそろえる。理由: 判断の根拠は Google の決まりの原文（§1）と本番の実測（§2）で足り、他社の数値は今回の可否を左右しない。
