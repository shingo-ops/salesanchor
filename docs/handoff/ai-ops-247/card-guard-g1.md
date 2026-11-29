# 実装カード 守衛 便 G1 — 保守 API に守衛の鍵と 5 つの口を足す

> この文書は何か: 監視のサーバーの守衛（Opus）と中継が使う、保守 API の新しい口 5 つの段取り表です。鍵と下限の値が空のまま本番に出すと、口は全部閉じたまま（401 か 0 件）で、AI は 1 回も起きません。中継（便 G2）と守衛（便 G3）は、この便に入れません。

- 設計: `docs/handoff/ai-ops-247/guard-placement-design.md` §3-3（:74-90）・§3-4（:92-99）・§5（:155-166）・§6-1 KG3〜KG5（:170-182）・§10（:220-223）
- 要件: `docs/handoff/ai-ops-247/stage4-requirements.md` B2・B3（:157-158）
- 前の便の形: `docs/handoff/ai-ops-247/stage4-design.md` §2（:44-54。札をサーバーが作り /fire の文で渡す）・`docs/handoff/ai-ops-247/card-stage4-bin4.md:47-50`（/fire の書き方）
- 対象ADR: ADR-1012（段階4・守衛）、ADR-1052（相談係の伏せた窓）、ADR-135・ADR-136（migrations と deploy.yml を含む PR の GO）、ADR-155（migration で過去の行に値を書かない）
- 状態: 設計案作成済み。設計審査は未実施。PO の実装承認は未取得。実装は未着手
- 危険便: はい（migrations/・.github/workflows/deploy.yml・scripts/run_all_migrations.sh を含む。GO #番号が要る。POの委任に基づくClaude Opus発行）
- 実装担当: クラウドの Sonnet（RemoteTrigger の一回実行）。new-worktree.sh で場所を作り、push して止まる。PR は Opus が作る

## 読んだ節（docs/handoff/design-partner-card-ops/ のもの）

- guards/00-common.md: 命令は作業場所の絶対パスで始め、1 手順 1 命令。報告に無い出力を成功と扱わない（git log で確かめる）。○
- guards/03-file.md: 直す中身と行番号をこのカードに書いた。○
- guards/07-migration.md: 冪等・過去の行に値を書かない・戻しの migration を付ける（§2-1）。○
- guards/10-executor.md: ここに無い分岐は補わずに止まって報告する（§3）。○

## 受領確認

実装役は報告の 1 行目に「受領確認: card-guard-g1 を読んだ」と書く。

## 0. 前提の事実（origin/main 808f8b88d で行番号を確かめた）

保守 API（`backend/app/routers/ops.py`・773 行）:
- 鍵の比べ方は `_token_matches`（:89・compare_digest）。鍵は呼ぶたびに環境変数から読む（`_ingest_token` :98・`_api_token` :102）。空の鍵は誰も通さない。
- 鍵の分け方: `require_ops_reader`（:115-130）は保守の鍵と管理者だけ、`require_ops_super_admin`（:133-146）は管理者だけ。
- DB の触り方はどの口も同じ: `set_operator_context` → 処理 → commit → finally で `_clear_operator`（:70）。
- 全停止は `public.ops_control` の id=1 の 1 行（`migrations/20261016_100000_create_ops_incident_tables.sql:63-71`）。行が無ければ止めていない（`backend/app/routers/ops.py:738-755`）。
- 注記の口は `ai_started_at` を Discord 発の行に書かせない（:58-61・:509）。

相談係の札（`backend/app/routers/ops_case.py`）:
- `create_ticket`（:273-305）: `secrets.token_urlsafe(32)` で札を作り、sha256 を `ops_case.cases` に upsert する。期限は 24 時間（`_TICKET_TTL_HOURS`）。札は応答で 1 回だけ返す。DB の失敗は 503（`_unavailable`）。
- 調べ係の報告は `ops_case.reports`。一意は (incident_id, kind)（`migrations/20261113_200000_add_ops_case_report_kind.sql:5-22`）。

表（`migrations/20261016_100000_create_ops_incident_tables.sql`）:
- `ops_incidents`: `first_notified_at`（:14・NOT NULL）・`first_aid_done_at`（:23）・`first_aid_result`（:24・決まり :35）・`ai_started_at`。UPDATE は運用者の旗で許す（:92-96）。
- `ops_incident_events`（:46-58）: 追記だけ。actor の決まりは今 4 値（alertmanager・ops_token・super_admin・case_agent。`migrations/20261113_200000_add_ops_case_report_kind.sql:46-63`）。detail は 8192 バイトまで。
- アプリのロールは events に SELECT・INSERT だけ（:121-127）。

伏せた窓（ADR-1052）:
- 分類の無い列は、型が timestamptz・int4 なら「そのまま」、それ以外は伏せる（`migrations/20261024_100000_create_ai_cloud_meta.sql:111-130`）。この便で足す 2 列（時刻と数）は、相談係から見える。値は時刻と回数だけで、個人の情報は入らない。

/fire（`docs/handoff/ai-ops-247/card-stage4-bin4.md:47-50`・:138。Context7 で 2026-11-13・11-26 に確かめ済み）:
- POST `https://api.anthropic.com/v1/claude_code/routines/ROUTINE_ID/fire`（ROUTINE_ID は routine の id）。ヘッダ `Authorization: Bearer FIRE_TOKEN`（FIRE_TOKEN は /fire の鍵）・`anthropic-beta: experimental-cc-routine-2026-04-01`・`anthropic-version: 2023-06-01`。本文 `{"text": ...}`。止まった routine は 400「Routine is paused.」。
- 今の origin/main に /fire を呼ぶコードは無い（`git grep -n "routines/" -- backend scripts` で 0 件）。
- HTTP の道具は `httpx==0.28.1`（`backend/requirements.txt:18`）。

鍵を本番に置く道:
- `docker-compose.yml:141-148`: 鍵は `${X:-}` の形で backend に渡す。
- `.github/workflows/deploy.yml:385-394`: .env の古い行を消す。`:444-449`: secrets から書く。`:443`（`AUTH_DEVICE_BOOTSTRAP_CUTOFF`）は値を workflow に直書きした前例。

外からの道（`nginx/nginx.conf`）:
- api.salesanchor.jp の server（:414〜）の `location = /api/v1/ops/alertmanager`（:624-640）は、監視のサーバー 49.212.160.98 だけを通す前例。

試験:
- `backend/tests/test_ops_router.py`・`backend/tests/test_ops_case_router.py` は本物の PostgreSQL で走る（RLS_ADMIN_DATABASE_URL か TEST_PG_URL と RLS_TEST_DATABASE_URL が無いと飛ばす）。部品は `tests.rls_bootstrap` の `_apply_migration`・`public_bootstrap_lock` と、`backend/tests/ops_control_lock.py` の `ops_control_lock`（advisory lock 1012002）。

ぶつかる PR:
- PR 5800（段階4 便4a）は `backend/app/routers/ops.py`・`backend/app/routers/ops_case.py`・`backend/tests/test_ops_router.py`・`backend/tests/test_ops_case_router.py`・`frontend/api-contract/openapi.json` を触る。2026-11-27 に GO 記録と審査役の APPROVE（7c32b8c7d）があり、2026-11-30 時点で未合流・MERGEABLE。未合流の理由は未確認。

## 1. 範囲

入れる:
- migration 1 本（列 2 つ・actor の値 1 つ・一意の索引 1 つ）と戻しの migration 1 本
- 新しい router 1 つ（5 つの口）と、相談係の札を作る部品の切り出し
- 鍵と設定の 4 つの名前（compose・deploy.yml）
- nginx の通り道 1 つ（監視のサーバーだけ）
- 本物の PostgreSQL の試験（KG3〜KG5）・openapi の作り直し

入れない:
- 中継（便 G2）・守衛（便 G3）・prod2 のどの変更も
- 調べ係の routine を作ること（PO の画面の作業。§4）
- 下限の値を入れること（この便は空で出す。値を入れるのは便 G2 の導入のとき）
- 今ある口（`backend/app/routers/ops.py` の 10 の口）の動き・相談係の口の動き

触らない:
- `backend/app/routers/ops.py` の中身（import されるだけ。変えない）
- `migrations/` の既存のファイル・`.github/workflows/workflow-lint.yml`・`scripts/` の中で `scripts/run_all_migrations.sh` の 1 行以外

## 2. 作り方（ブランチ release/ai-ops-guard-g1）

土台: PR 5800 の扱いが決まった後の origin/main（§3 の分岐 1）。

### 2-1. migration（新しいファイル migrations/20261201_100000_add_ops_guard_handout.sql）

書き方は `migrations/20261113_200000_add_ops_case_report_kind.sql:46-63` と同じ（冪等・DROP CONSTRAINT IF EXISTS → ADD ... NOT VALID → VALIDATE）。冒頭に「値の書き込みはしない（ADR-155）」と書く。

```sql
-- 1. 守衛に渡した時刻と回数（過去の行は空と 0 のまま。値は書かない）
ALTER TABLE public.ops_incidents ADD COLUMN IF NOT EXISTS guard_handed_at timestamptz;
ALTER TABLE public.ops_incidents ADD COLUMN IF NOT EXISTS guard_handed_count integer NOT NULL DEFAULT 0;
-- 決まり: guard_handed_count は 0〜2（初回 1 回と渡し直し 1 回）。同じ DO ブロックの形で ops_incidents_guard_handed_count_check を足す
-- 2. 出来事の actor に ops_guard を足す（今の 4 値＋ops_guard）
-- 3. 守衛の出来事は 1 件につき段ごとに 1 行（調べを頼む・まとめを書く の 2 回目を DB で止める）
CREATE UNIQUE INDEX IF NOT EXISTS ux_ops_incident_events_guard_step
    ON public.ops_incident_events (incident_id, (detail->>'guard_step'))
    WHERE actor = 'ops_guard';
```

- `ADD COLUMN ... DEFAULT 0` は PostgreSQL 11 以降で表を書き直さない（定数の既定値）。ロック待ちは既存の lock_timeout の決まり（ADR-1037）に従う。
- 戻しの migration（migrations/20261201_100001_add_ops_guard_handout_down.sql）: 索引と 2 列と count の決まりを外す。actor の決まりは戻さない（前例 `migrations/20261113_200001_add_ops_case_report_kind_down.sql:2` と同じ理由）。
- 登録: `scripts/run_all_migrations.sh:1504` の後に、新しい migration の `run_sql` を 1 行足す（戻しの migration は登録しない。前例 :1468 と同じ）。
- 試験の前もっての手順: `.github/workflows/migration-test.yml:1425-1433` と同じ形の段を 1 つ足す。条件は changed_sql に新しい 2 本のどちらかが入ること。先に流すのは `migrations/20261016_100000_create_ops_incident_tables.sql`・`migrations/20261031_210000_create_ops_case.sql`・`migrations/20261113_200000_add_ops_case_report_kind.sql`（actor の決まりを今の 4 値にしてから足すため）。workflow の変更として PR 本文の触るファイルに書く。

### 2-2. 札を作る部品（`backend/app/routers/ops_case.py`）

- `create_ticket`（:273-305）の、件の有無の確かめと upsert を `async def issue_ticket(db, incident_id) -> tuple[str, datetime]` に切り出す（commit はしない・例外はそのまま上げる）。`create_ticket` はこれを呼ぶ形に変え、応答・状態コード・記録の出し方は変えない。
- 札の作り方の正本はこの 1 か所。守衛の口はこれを呼び、同じ作り方を写さない。

### 2-3. 新しい router（新しいファイル backend/app/routers/ops_guard.py）

`backend/app/main.py:852` の `ops.router` の隣で `prefix="/api/v1"` で登録する。

鍵:
- `OPS_GUARD_TOKEN` を呼ぶたびに読む。空なら全部 401。`OPS_API_TOKEN`・`OPS_INGEST_TOKEN`・`CASE_AGENT_TOKEN`・`CASE_ADMIN_TOKEN` のどれかと同じ値なら全部 401（`ops_case._authorize` と同じ考え）。比べ方は `ops._token_matches` を import して使う。
- 守衛の鍵は 5 つの口だけが受ける。今ある口は変えないので、守衛の鍵を出すと今の口は 401 か 403（KG3。試験で確かめる）。

口（すべて `/api/v1/ops/guard/` の下）:

| 口 | 中身 |
|---|---|
| POST `/ops/guard/take` | §2-4 の順で 1 件だけ選ぶ。返す形 `{"incident": {...} or null, "reason": "handed"|"rehanded"|"halted"|"no_floor"|"limit_hour"|"limit_day"|"none"}` |
| GET `/ops/guard/incidents/{id}` | `guard_handed_at` が空なら 404。返すのは id・alertname・severity・status・labels・annotations・first_notified_at・resolved_at・first_aid_result と、守衛の出来事の `guard_step='investigate'` の detail（あれば）。`ai_started_at` が空のときだけ now() を入れる（`UPDATE ... WHERE id = :id AND ai_started_at IS NULL`） |
| POST `/ops/guard/incidents/{id}/investigate` | 本文 `{"playbook": str, "request": str(1〜2000 字)}`。playbook は `docs/ai-agents/ops-incident-agent.md` §3-2〜§3-13 の 12 種の名前のどれか（名前の一覧はコードに持たず、指示書の見出しから作る試験で揃いを見る。§2-6）。順: 渡していない件は 404 → 全停止なら 409 `OPS_GUARD_HALTED` → 出来事 1 行（kind `ai`・actor `ops_guard`・detail `{"guard_step":"investigate","playbook":...,"request":...}`）を INSERT（一意の索引に当たれば 409 `OPS_GUARD_ALREADY`）→ `issue_ticket` → commit → /fire（§2-5） |
| GET `/ops/guard/incidents/{id}/report` | 渡していない件は 404。`ops_case.reports` の kind='investigation' の 1 行を、相談係の管理の口が返すのと同じ列で返す。無ければ 404 |
| POST `/ops/guard/incidents/{id}/summary` | 本文 `{"note": str(1〜2000 字), "detail": object}`。渡していない件は 404。出来事 1 行（kind `ai`・actor `ops_guard`・detail に `"guard_step":"summary"` と note と detail）。detail 全体が 8000 バイトを超えたら 422。一意の索引に当たれば 409 `OPS_GUARD_ALREADY` |

### 2-4. 件を受け取る（1 回の取引の中・この順）

（１）`SELECT pg_advisory_xact_lock(1012003)` で、同時に 2 本走らせない（試験の 1012002 と別の番号）。
（２）`ops_control` の id=1 が halt_all=true なら 0 件・`halted`。
（３）下限 `OPS_GUARD_FLOOR` を読む。空・読めない・時差が無い（`datetime.fromisoformat` の結果の tzinfo が None）なら 0 件・`no_floor`。
（４）数え: 前 60 分の数 = `guard_handed_at >= now() - 60 分` の行の `guard_handed_count` の合計。日本時間の今日の数 = `guard_handed_at >= 日本時間の今日 0:00` の行の `guard_handed_count` の合計。前 60 分が 20 以上なら `limit_hour`、今日が 20 以上なら `limit_day`（両方なら `limit_day`）。
  - この数え方は、渡し直した件の 1 回目の時刻を残さないので、多めに数える側に寄る（1 回目が窓の外でも 2 と数える）。多めに数えると AI が起きる回数は減る側なので、上限の守りは破れない。列 2 つで済ませる設計（§3-3 の表の変更）を変えないために選ぶ。
（５）渡し直しを先に探す: `guard_handed_count = 1 AND ai_started_at IS NULL AND guard_handed_at が now() の 15 分前より古い AND first_notified_at が下限以後` の行のうち、下の札の順で 1 件。あれば count を 2 にし、`guard_handed_at = now()` にして `rehanded`。
（６）初めて渡す件: `guard_handed_count = 0 AND first_notified_at >= 下限 AND coalesce(labels->>'source','') <> 'discord' AND alertname IN (指示書の 12 種)` で、札ごとの条件に合う行:
  - `labels->>'tier' = 'page'`: 条件なし
  - `'auto'`: `first_aid_result IN ('not_recovered','escalated')`
  - `'ticket'`: 今が日本時間 9:00 以降、かつ `first_notified_at < 日本時間の今日 0:00`
  - 状態（firing・resolved）は問わない
  - 順: page → auto → ticket、同じ札の中は `first_notified_at` の古い順、同じなら id の順。`FOR UPDATE` で 1 件。count を 1 にし `guard_handed_at = now()` にして `handed`。
（７）どれも無ければ 0 件・`none`。（２）〜（４）は（５）（６）より前に判定する。
- 時刻はすべて DB の `now()` を使う（アプリの時計と DB の時計を混ぜない）。日本時間の 0:00 と 9:00 は `(now() AT TIME ZONE 'Asia/Tokyo')` から出す。

### 2-5. /fire を呼ぶ

- 設定 `OPS_GUARD_FIRE_TOKEN` と `OPS_GUARD_ROUTINE_ID`。どちらか空なら、出来事と札を作る前に 503 `OPS_GUARD_FIRE_UNCONFIGURED`（何も書かない）。
- routine の id は `^trig_[A-Za-z0-9]+$` に合わなければ 503（URL に変な文字を入れない）。
- 文: 件の id・札・アラートの名前・playbook・request を、決まった見出しで並べる（8000 字以内。request が 2000 字までなので収まる）。札は文と応答の本文以外のどこにも出さない（記録・例外の文に入れない）。
- 時間切れは 30 秒。2xx 以外か時間切れなら 502 `OPS_GUARD_FIRE_FAILED` を返し、記録には状態コードだけを出す。出来事の行と札は commit 済みのまま残す（同じ件の 2 回目は 409 になり、/fire は二度呼ばない。失敗した件の扱いは中継が Discord に出し、人が判断する。便 G2）。
- 試験では httpx の送り先を差し替え、本物の api.anthropic.com には送らない。

### 2-6. 指示書の種類の一覧

- 正本は `docs/ai-agents/ops-incident-agent.md` §3-2〜§3-13 の見出し。コードには 12 種の名前の並びを 1 か所（`ops_guard.py` の定数）に置き、試験で見出しの一覧と同じであることを確かめる（指示書に種類を足したのに定数を直し忘れると試験が落ちる）。backend のコンテナは docs を持たないので、実行時に指示書は読まない。

### 2-7. 鍵と設定を本番に置く行

- `docker-compose.yml:146-148` の後に 4 行（`OPS_GUARD_TOKEN`・`OPS_GUARD_FLOOR`・`OPS_GUARD_FIRE_TOKEN`・`OPS_GUARD_ROUTINE_ID`。どれも `${X:-}`）と、説明の 1 行（空なら口は閉じたまま）。
- `.github/workflows/deploy.yml:390` の後に 4 つの `-e '/^X=/d'`、`:449` の後に 4 行。`OPS_GUARD_FLOOR` は `:443` と同じく値を直書きし、この便では `OPS_GUARD_FLOOR=''`（空＝`no_floor`）。ほかの 3 つは `'${{ secrets.X }}'`。
- 秘密の値はこの便で作らない・入れない。secret が無ければ空文字になり、口は閉じたまま（`:400-401` の注記と同じ動き）。

### 2-8. nginx（`nginx/nginx.conf`）

- api.salesanchor.jp の server の `location = /api/v1/ops/alertmanager`（:624-640）の後に、`location ^~ /api/v1/ops/guard/` を足す。中身は :625-639 と同じ（`allow 49.212.160.98; deny all;`・`client_max_body_size 64k`・`limit_req zone=api burst=20`）。
- これで監視のサーバー以外からは、鍵があっても届かない（鍵と場所の 2 重の守り）。

### 2-9. openapi

- `cd backend && python -m tools.export_openapi ../frontend/api-contract/openapi.json` で作り直す（`.github/workflows/api-contract-check.yml:38`）。手で直さない。

## 3. 想定される分岐（ここに無い分岐は止まって報告）

| 分岐 | すること |
|---|---|
| 1. PR 5800 が未合流のまま | 実装を始めない。Opus が 5800 の扱い（合流か、G1 の後へ回すか）を決めてから土台を決める |
| 2. migration-test.yml の前もっての段を足しても新しい migration が落ちる | 直さずに止めて、落ちた行と文面を報告 |
| 3. 一意の索引の作成で既存の行と当たる | 起きない（actor ops_guard の行は今 0）。起きたら止めて報告 |
| 4. `issue_ticket` の切り出しで相談係の試験が落ちる | 切り出しを直す。相談係の試験は変えない |
| 5. 本物の PostgreSQL の試験が飛ばされる（環境変数なし） | 合格と見なさない。CI の実行記録で skip でなく pass を確かめる |
| 6. 指示書の見出しの数が 12 でない | 止めて報告（設計の数と違う） |
| 7. lock_timeout で migration が待ち切れない | 本番では流し直し（前例 `project_test_clock_flaky`）。CI で起きたら報告 |

## 4. 本番での確かめ（Opus。本番反映の後・読み取りだけ）

- V1 migration: 本番 DB で 2 列と索引と actor の決まりがあり、全行の `guard_handed_count` が 0・`guard_handed_at` が空（値を書いていない）。
- V2 閉じたまま: 監視のサーバーの外から `/api/v1/ops/guard/take` は 403（nginx）。監視のサーバーから鍵なしは 401。
- V3 今の口が変わらない: 次の Alertmanager の受け取りが記録に入る（受け口が動いている）。相談係の入口が鍵なしで 401。
- 鍵を入れて動かすのは便 G2 の導入（PO の作業: 調べ係の routine と /fire の鍵を画面で作る・GitHub secrets に 3 つを置く・下限の時刻を決める）。

### 下限を上げる手順（便 G2 以降。PO の GO が要る）

（１）PO が新しい下限の時刻を決める（時差つき 例 `2026-12-05T09:00:00+09:00`）。
（２）`.github/workflows/deploy.yml` の `OPS_GUARD_FLOOR='...'` の 1 行を変える PR を出す（GO #番号）。
（３）合流すると本番反映で .env が書き直され、backend が立ち直る。次の「件を受け取る」から新しい下限が効く（値は呼ぶたびに読む）。
（４）Opus が「件を受け取る」を 1 回呼び、下限より前の件が渡らないことを読み取りで確かめる。

## 5. 受け入れ基準

| 基準 | 検証方法 |
|---|---|
| KG3 守衛の鍵は 5 つの口だけ | 試験: 守衛の鍵で `/ops/control/halt`・`/ops/control/resume`・`/ops/incidents/{id}/close`・`/ops/incidents/human`・`/ops/incidents/{id}/events` が 401 か 403。保守の鍵・相談係の鍵で守衛の 5 つの口が 401。守衛の鍵がほかの鍵と同じ値なら守衛の口が全部 401 |
| KG4 全停止で 0 回 | 試験: 全停止で take が `halted`、investigate が 409、送り先の差し替えに届いた回数 0 |
| KG5 数えと選び方 | 試験（本物の PostgreSQL・`guard-placement-design.md:177` の全部の項目）: 21 回目 `limit_day`・0:00 をまたぐ 21 回目 `limit_hour`・`none`・`no_floor`（空・形違い・時差なし）・下限より前は渡らない（上げた後も）・同じ件を二度渡さない・15 分の渡し直し 1 回・Discord 発は渡さない・ticket の 8:59／9:00・今日の ticket は渡らない・auto の 4 通り・page はすぐ・page が ticket より先・戻った件も渡る・investigate と summary の 2 回目 409。上限の試験は渡す件がある状態で |
| G1-1 同時に呼んでも 1 件 | 試験: take を 2 本同時に呼び、同じ件が 2 回返らない |
| G1-2 過去の行に値を書かない | 試験: migration の前に入れた行が、後で count 0・時刻空 |
| G1-3 札が漏れない | 試験: /fire が失敗した時の記録の出力と応答に札の文字列が無い |
| G1-4 指示書と種類の一覧が同じ | 試験: 見出しから作った 12 種と定数が同じ |
| G1-5 今の口が変わらない | 既存の `backend/tests/test_ops_router.py`・`backend/tests/test_ops_case_router.py` が変更なしで pass |
| G1-6 閉じたまま出る | 本番の V1〜V3 |

## 6. 戻し方

- 口を止める: GitHub secrets の `OPS_GUARD_TOKEN` を消して本番反映（空なら全部 401）。急ぐときは全停止スイッチ（take も investigate も 0 回）。
- コードを戻す: revert の PR（GO #番号）。migration は戻しの migration を流す（列と索引を外す。actor の値は残す）。
- 便 G2 の前に戻すなら、誰も呼んでいないので影響は無い。

## 7. 実装を頼む手順（Opus）

（１）設計審査をクラウドで受け、APPROVE を得る。
（２）PO の実装承認を得る（この便は危険便）。
（３）分岐 1 を片付ける。
（４）クラウドの Sonnet に、このカードの §2 と §5 を渡す（new-worktree.sh で場所を作る・push して止まる）。
（５）Opus が差分を読み、PR を作る（危険 PR・Draft）。CI 緑・審査役（reviewer・opus）APPROVE・GO 記録の後に合流。

## 8. 外部・過去事例

- 外部事例は使わない。理由: 自分たちの保守 API の口を足す作業で、前例は同じリポジトリの中にある（相談係の札 `backend/app/routers/ops_case.py:273-305`・actor を足す migration `migrations/20261113_200000_add_ops_case_report_kind.sql:46-63`・監視のサーバーだけを通す nginx `nginx/nginx.conf:624-640`）。
- 過去の教訓: 表の決まりはすべての書き込みの道に照らし、本物の PostgreSQL の試験を基準に入れる（2026-11-25 の自己審査の決まり）。そのため 2 回目の 409 は DB の一意の索引で止める。

## 9. 自己審査（Opus。同一 AI による審査で、独立した第二者レビューではない）

- 設計 §3-3 の 5 つの口と (a)〜(d) は §2-3・§2-4 に全部ある。数えの置き場は take の 1 か所。
- 設計から決めたこと 3 つ（審査で見てほしい）: ①数え方を多めの側に寄せた（§2-4（４））②「1 件に 1 回」を出来事の一意の索引で DB に持たせた（表の変更が 1 つ増える）③/fire の失敗の後は自動で呼び直さない。
- 未確認: backend のコンテナから api.anthropic.com に届くか（網は internal でない `docker-compose.yml:585-587` が、実際に送ってはいない）。便 G2 の導入の時に確かめる。届かなければ 502 が返るだけで、本番の他の動きには影響しない。
- 判定: 審査前。

## 維持の仕組み

- 指示書に種類を足すと G1-4 の試験が落ち、定数の直し忘れを止める。
- 鍵の取り消しは secrets を消して本番反映（§6）。点検は便 G2 以降の毎日の確かめに入れる。

END OF CARD
