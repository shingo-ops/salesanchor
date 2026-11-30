# 設計審査 card-guard-g1（architect・第 2 回）

> 同じ会社の AI どうしの審査（Anthropic の Claude による審査）。独立した第三者の審査ではない。読むだけで、製品のコード・DB・本番・secrets には触っていない。

- 審査した物: `origin/release/ai-ops-guard-g1-card` fa54e07f8 の `docs/handoff/ai-ops-247/card-guard-g1.md`（第 2 版・全文 283 行）。以下「カード :N」はこのファイルの行番号
- 第 1 回の結果: `origin/release/ai-ops-guard-g1-review1` の `docs/handoff/ai-ops-247/review-guard-g1-architect-v1.md`（R1〜R8・L1〜L10）
- 正本の設計: 同じ commit の `docs/handoff/ai-ops-247/guard-placement-design.md` §3-3・§5・§6-1
- 照らした物: origin/main 302ac5279。PR 5800 は main に未合流だったので `refs/pull/5800/head`（f89cd0b68）の `backend/app/routers/ops_case.py` を見た

## 判定: REVISE

1. 第 1 回の R1〜R8 は 8 つとも直っている。L1〜L10 も全部扱われている（L1 に 1 か所だけ残り）。
2. 新しく R9 が 1 つある。カード :235 の試験の後片付け（`backend/tests/test_ops_router.py:119-140` の形）は、`ops_case.cases` が `public.ops_incidents` を ON DELETE なしで参照しているため、investigate と report の試験の後で件を消せずに落ちる。G1-2（migration の前に入れた行）も共有の DB では作れない。
3. ほかに新しい食い違いは無い（nginx の app 側 404 の位置・`_db_now` と `:now` の SQL・戻しの注記の行の位置・topics.py の 3 つの口・summary と investigate の detail の形・報告の列・札を応答に入れない形）。軽い物は L11〜L16。

## 第 1 回の R ごとの○×

| R | 中身 | ○× | 直った所（カードの行） | 確かめた実物 |
|---|---|---|---|---|
| R1 | app.salesanchor.jp から守衛の口に届く | ○ | :56（前提）・:75（範囲）・:196-199（§2-8 の（１）（２））・:220（V2 の 404）・:246（G1-7） | `nginx/nginx.conf:85`（app の server_name）・`:296`（`location /api/`）。backend へ送るのは app（:300）と api（:631・:669〜）の server だけ。jarvis-claude.uk は 301（:58-60）、case-api の残りは 404（:813-815）、secretary は別の容器（:933）なので、ほかに抜けは無い。`^~` の前置きは `/api/` より長いので、置く位置に関係なく先に選ばれる |
| R2 | 時刻を差し替える道 | ○ | :170-173（`_db_now`・JST 0:00 と 9:00 の式・時差の無い値と比べない）・:236・:242（境の組） | 式 `(date_trunc('day', CAST(:now AS timestamptz) AT TIME ZONE 'Asia/Tokyo') AT TIME ZONE 'Asia/Tokyo')` は timestamptz を返し、`guard_handed_at`・`first_notified_at`（どちらも timestamptz・`migrations/20261016_100000_create_ops_incident_tables.sql:14`）と比べてずれない。書き方の軽い点は L12 |
| R3 | 戻しの migration の注記の行 | ○ | :111-116 | `scripts/run_all_migrations.sh:1507` が最後の `run_sql`、`:1509` が集計の注記（origin/main 302ac5279 でも同じ行）。前例の戻しの注記は `:1469`。`.github/workflows/migration-guard.yml:135-136` は `migrations/$fname` を grep するので注記の行で通る |
| R4 | topics.py の 3 つの口 | ○ | :76（範囲）・:58-59（前提）・:146-151 | `backend/app/realtime/topics.py:167-172` が保守 API の並び（:173-177 は相談係）。`backend/tests/test_realtime_topics.py:36-41` は書き込みの口だけを見るので、GET の 2 つは足さなくてよい。PR 5800 は topics.py を触らない（`git diff --stat` で 5 ファイル・topics.py なし） |
| R5 | summary と investigate の detail の形 | ○ | :138（investigate の 3 つの鍵）・:140（summary の 3 つの鍵・`**body.detail}` の禁止）・:242（`guard_step` を入れても 409） | 今の注記の口も note を detail の中に入れ、detail 全体を 8000 バイトで止める（`backend/app/routers/ops.py:41`・`:487`・`:493`）。カードの「detail 全体が 8000 バイト」はこの形と同じ |
| R6 | 報告の列 | ○ | :139 | 列は表（`migrations/20261031_210000_create_ops_case.sql:22-33`）と kind（`migrations/20261113_200000_add_ops_case_report_kind.sql:5`）に合う。PR 5800 の `list_reports` の列（f89cd0b68 の `backend/app/routers/ops_case.py:360-361`）とも同じ 11 列。軽い点は L14 |
| R7 | 試験のロック | ○（ただし R9 と一緒に書き直しが要る） | :63・:234 | `backend/tests/ops_control_lock.py:1`・`backend/tests/test_ops_router.py:363`・`:400`・`:766`。共有の DB を使う前提の書き方なので、R9 で試験の DB の形を決めた後に合わせる |
| R8 | 札を応答に入れない | ○ | :180（/fire の文の中だけ・成功の応答は 2 つの鍵だけ）・:245（G1-3 に成功の時を足した） | `create_ticket` は札を応答で返す（`backend/app/routers/ops_case.py` の main :273-305）が、守衛の口は `issue_ticket` の戻り値を /fire の文にだけ使う形で、食い違いは無い |

## 第 1 回の L の扱い

| L | 扱い | カードの行 |
|---|---|---|
| L1 行番号のずれ | ほぼ○。ops_control :64-72（:30）・権限 :118-126（:40）・空文字の注記 :402（:52）・戻しの前例 :1469（:115）は直った。§2-7 の :192 に「`:400-401` の注記」が残る（`.github/workflows/deploy.yml:400` も同じ意味の注記なので害は無い。:402 に揃えると迷わない） | :30・:40・:52・:115・:192 |
| L2 nginx の値 | ○ | :55・:196 |
| L3 鍵の比べ先 | ○（ただし L11） | :129 |
| L4 /fire の前に接続を返す | ○ | :138 |
| L5 窓の作り直しは未確認 | ○ | :43・:219 |
| L6 今の alertmanager の抜け | ○（範囲の外として PO へ） | :199・:275 |
| L7 investigate でも `ai_started_at` | ○ | :138・:173 |
| L8 23505 だけ 409・ほかは 503 | ○ | :142-144 |
| L9 /fire の失敗の跡 | ○（G2 のカードで確かめる） | :181 |
| L10 PR 5800 との順 | ○（5800 を先に合流・未合流なら始めない） | :67・:91・:209 |

## 直す点（R）

### R9 試験の後片付けが `ops_case.cases` の参照と合わない（試験の DB の形を決める）

- 事実:
  - `ops_case.cases.incident_id` は `public.ops_incidents(id)` を ON DELETE なしで参照する（`migrations/20261031_210000_create_ops_case.sql:14`）。`ops_case.reports` と `ops_case.unmask_requests` は `ops_case.cases(incident_id)` を参照する（同 :24・:38）。`ops_case.unmask_reads` は `unmask_requests` を参照する（同 :59）。
  - 守衛の investigate は `issue_ticket` で `ops_case.cases` に 1 行を入れる（カード :121・:138）。report の試験は `ops_case.reports` に行が要る（カード :139）。
  - カード :235 の後片付けは「`backend/tests/test_ops_router.py:119-140` の形で fingerprint ごと」。その形は出来事を消し（:120-128）、`recurrence_of` を空にし（:129-135）、件を消す（:136-139）だけで、`ops_case.*` を消さない。investigate か report を通った件は、件を消す所で参照の違反になり、fixture の finally が落ちる。
  - `test_ops_router.py` の共有の DB に流す migration は `20261016_100000_create_ops_incident_tables.sql` だけ（`backend/tests/test_ops_router.py:33`・`:95`）。`ops_case` の表を使う既存の試験は、全部 1 回ごとに使い捨ての DB を作って最後に消す形（`backend/tests/test_ops_case_router.py:131-132`・`:186`、`backend/tests/ops/test_ops_case_db.py:91`・`:176`、`backend/tests/ops/test_ops_case_report_kind_migration.py:66`・`:97`）。共有の DB に `ops_case` の表があるかは、この審査では未確認。`20261031_210000_create_ops_case.sql` を流す前に要る役割と窓（`backend/tests/test_ops_case_router.py:136-157`）を共有の DB に入れる前例は無い。
  - G1-2（カード :244「migration の前に入れた行が、後で count 0・時刻空」）は、行を入れてから新しい migration を流す必要がある。共有の DB では別のファイルの試験が先に migration を流し終えているので、この順を作れない。
- 直す所（カード §5 :233-236 の「試験の書き方」を次に替える）:
  - 守衛の試験の fixture は `backend/tests/test_ops_case_router.py:119-188` の形にする（試験ごとに使い捨ての DB を作り、`:136-160` と同じ順で migration を流した後に新しい migration `20261201_100000_add_ops_guard_handout.sql` を流す。後片付けは `:186` と同じく DB ごと消す）。行を 1 行ずつ消す後片付けは書かない。
  - G1-2 は同じ形で、新しい migration の前に件の行を入れ、その後に流して確かめる。
  - この形では `ops_control` も DB ごとに別なので、カード :234 の `ops_control_lock`（1012002）は要らない。消すか「使い捨ての DB では不要」と書く（advisory lock はクラスタ全体で効くので、取っても壊れはしないが、別のファイルの試験を待たせる）。
  - 別の道として共有の DB を使うなら、後片付けの順は `ops_case.unmask_reads` → `ops_case.unmask_requests` → `ops_case.reports` → `ops_case.cases` → 出来事 → `recurrence_of` を空 → 件、と名指しで書き、共有の DB に `ops_case` の表を作る段取りと G1-2 の作り方を別に書く必要がある。前例が無いので、上の使い捨ての DB の形を勧める。
- 直さないと: 実装役が :235 のとおりに書くと試験が落ちるか、:235 から外れて自分で形を決めることになる（カード :18「ここに無い分岐は止まって報告」に当たり、止まる）。

## 軽い点（L）

- L11 `READ_WINDOW_TOKEN` との比べ（カード :129）は backend では効かない。`docker-compose.yml` に `READ_WINDOW_TOKEN` は無く（grep で 0 件）、この値を使うのは `backend/app/ops/read_window_http.py:65` の別の容器だけ。backend の中では空の値と比べることになり、何も止めない。カードから外すか「backend には渡らないので比べても効かない（渡すための compose の行は足さない）」と書く。ほかの 5 つ（`OPS_API_TOKEN`・`OPS_INGEST_TOKEN`・`ERROR_REPORT_AGENT_TOKEN`・`CASE_AGENT_TOKEN`・`CASE_ADMIN_TOKEN`）は `docker-compose.yml:142-148` で backend に渡っている。
- L12 `:now` は使う所全部で `CAST(:now AS timestamptz)` と書く、と 1 行足すとよい（カード :158 の `:now - 60 分`・:160 の 15 分前など）。型を書かない引数は、送り先の型の推し量りで落ちることがある（推定）。今の口も `CAST(:tier AS text)` の形で書いている（`backend/app/routers/ops.py:312`）。
- L13 カード §1「入れる」（:71-77）に `.github/workflows/migration-test.yml` の段 1 つ（カード :117）が無い。範囲の一覧に足すと、実装役が範囲の外と迷わない。
- L14 PR 5800 の `list_reports` は列を返す部品を分けておらず、SELECT が口の中にある（f89cd0b68 の `backend/app/routers/ops_case.py:356-369`）。カード :139「部品を持つならそれを使い、同じ SELECT を写さない」は当たらないので、「守衛の口に `kind = 'investigation'` で絞る SELECT を書く（列は同じ 11 個）」と言い切る。あわせて :139 の終わりの「無ければ 404」は「その行が無ければ 404」と書く。
- L15 investigate の 503 `OPS_GUARD_FIRE_UNCONFIGURED`（カード :177）が、:138 の順（404 → 409 → INSERT …）のどこに入るかを書くとよい（「何も書かない」は満たすので、最初でも 409 の後でもよい）。playbook が 12 種に無い時の状態コード（422 か）も 1 語書くとよい。
- L16 カード §2-2 の `create_ticket`（:121「:273-305」）は main の行。土台の PR 5800 の後は :274-306（f89cd0b68 の `backend/app/routers/ops_case.py:274-306`）。:116 と同じく「行がずれたら関数の名前を正とする」と書くとよい。

## 見る点ごとのまとめ

| # | 見る点 | ○× |
|---|---|---|
| (1) | R1〜R8 が直ったか | ○（8 つとも。上の表） |
| (2) | L1〜L10 の扱い | ○（L1 に :192 の 1 か所だけ残り） |
| (3) | 直しで新しい食い違い・抜け | nginx の app 側 404 の位置 ○・`_db_now` と `:now` の SQL ○（L12）・戻しの注記の行の位置 ○・topics.py の 3 つの口 ○・summary と investigate の detail の形 ○・報告の列と表の列 ○（L14）・試験のロック △（R9 と一緒に書き直し）・札を応答に入れない形 ○ |
| (4) | `ops_case.cases` の参照と試験の後片付け | ×（R9） |
| (5) | 実装役が迷わず作れるか・範囲の外 | R9 のほかは迷う所が軽い（L11・L13〜L16）。範囲の外へ出る所は無い（`READ_WINDOW_TOKEN` を compose に足す方向へ進まないよう L11 で書く） |

## 確かめた事実（抜き書き）

- 表の参照: `public.ops_incidents` を指すのは `ops_incidents.recurrence_of`（`migrations/20261016_100000_create_ops_incident_tables.sql:18`）・`ops_incident_events.incident_id`（同 :49）・`ops_case.cases.incident_id`（`migrations/20261031_210000_create_ops_case.sql:14`）の 3 つだけ（`migrations/` を Grep で確かめた）。どれも ON DELETE を書いていない。
- 出来事の表: actor の決まり（`migrations/20261016_100000_create_ops_incident_tables.sql:56-57`・`migrations/20261113_200000_add_ops_case_report_kind.sql:46-63`）、detail の 8192 バイト（`migrations/20261016_100000_create_ops_incident_tables.sql:58`）、アプリのロールは出来事に SELECT・INSERT だけ（同 :122）。
- 件の表の列: `alertname`（:9）・`labels`（:11）・`resolved_at`（:17）・`first_aid_result`（:24）・`ai_started_at`（:25）。カード :137・:161 の列の名前と合う。
- 指示書: `docs/ai-agents/ops-incident-agent.md` の §3-2（:156）〜§3-13（:282）で 12 種。
- 鍵を置く行: `docker-compose.yml:142-148`、`.github/workflows/deploy.yml:383-394`（.env の古い行を消す）・`:440-449`（書く）・`:443`（値の直書きの前例）。カード :190-191 の位置と合う。
- 試験の前もっての段: `.github/workflows/migration-test.yml:1425-1433`（20261113_200000 用）と、その次の 20261115_110000 用の段。カード :117 の 3 本の前提は、新しい migration が触る `public.ops_incidents`・`public.ops_incident_events` と actor の決まりに足りる。
- main への登録: `backend/app/main.py:852`（ops）・`:858`（ops_case）。どちらも `prefix="/api/v1"`。
- PR 5800（f89cd0b68）が触るファイル: `backend/app/routers/ops.py`・`backend/app/routers/ops_case.py`・`backend/tests/test_ops_case_router.py`・`backend/tests/test_ops_router.py`・`frontend/api-contract/openapi.json`（カード :67 と合う）。
