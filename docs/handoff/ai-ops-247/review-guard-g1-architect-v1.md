# 設計審査 card-guard-g1（architect・第 1 回）

> 同じ会社の AI どうしの審査（Anthropic の Claude による審査）。独立した第三者の審査ではない。読むだけで、製品のコード・DB・本番・secrets には触っていない。

- 審査した物: `origin/release/ai-ops-guard-g1-card` 512a76926 の `docs/handoff/ai-ops-247/card-guard-g1.md`（全文）
- 正本の設計: 同じ commit の `docs/handoff/ai-ops-247/guard-placement-design.md` §3-3〜§3-5・§5・§6-1・§10
- 照らした物: origin/main 808f8b88d（カードが行番号を確かめたと書く commit と同じ）。PR 5800 の先頭 7c32b8c7d（`refs/pull/5800/head`）

## 判定: REVISE

1. nginx の守りに抜けがある。`app.salesanchor.jp` の server の `location /api/`（`nginx/nginx.conf:296-309`）が backend へそのまま通すため、カード §2-8 の「監視のサーバー以外からは届かない」が成り立たない（R1）。
2. 試験が書けない所と CI が落ちる所がある。DB の `now()` だけでは KG5 の 8:59／9:00 と 0:00 をまたぐ試験を作れない（R2）。戻しの migration を「登録しない」と書くと migration-guard が落ちる（R3）。書き込みの口の一覧の試験も落ちる（R4）。
3. 「1 件に 1 行」と札の扱いに、書き方しだいで破れる穴がある（R5・R8）。報告の口は main に無い口の列を指していて、PR 5800 を後に回すと作れない（R6）。試験の並列で全停止がぶつかる（R7）。設計 §3-3 の中身はカードに全部ある。

## 見る点ごとの○×

| # | 見る点 | ○× | 要点 |
|---|---|---|---|
| (1) | 設計 §3-3 の 5 つの口・(a)〜(d)・KG3〜KG5 が漏れなくあるか | ○ | 5 つの口（§2-3 の表）・(a) 全停止（§2-4（２））・(b) 下限・札ごとの条件・Discord 発の除外・戻った件（§2-4（３）（６））・(c) 上限（（４））・(d) 時刻と回数（（５）（６））・渡し直し 1 回と下限（（５））・KG3〜KG5（§5）が全部ある |
| (2) | 行番号と既存コードの事実が実物と合うか | ×（R6）・ほかは軽い | 報告の口の「相談係の管理の口が返すのと同じ列」は main に無い（R6）。ほかの行のずれは L1・L2 |
| (3) | migration（冪等・過去の行・部分一意の索引・戻し・CI） | × | 冪等の形と過去の行に値を書かない点は○。戻しの migration の登録の書き方で CI が落ちる（R3）。部分一意の索引は summary の detail の書き方しだいで破れる（R5） |
| (4) | take の数え方・渡し直し・日本時間の 0:00 と 9:00・同時の呼び出しのロック | × | 多めに数える方向と advisory lock 1012003 は○。時刻を差し替える道が無く試験が書けない（R2）。試験の並列で全停止がぶつかる（R7） |
| (5) | /fire の失敗の扱いと札が漏れない形 | × | 2 回目は 409 で /fire を二度呼ばない形は○。札を応答に入れるかどうかが §2-5 と G1-3 で食い違う（R8） |
| (6) | 鍵が空なら全部閉じるか・nginx で prod2 以外を止めるか・deploy.yml の sed と heredoc の両方 | × | 鍵が空なら 401・下限が空なら `no_floor`・/fire の鍵が空なら 503 で○。deploy.yml の sed（:385-390）と heredoc（:444-449）の両方に足す形も○。nginx に抜けがある（R1） |
| (7) | 実装役が迷う所・範囲の外へ出る所 | × | 範囲に無いファイル `backend/app/realtime/topics.py` を触らないと試験が落ちる（R4）。軽い物は L3〜L10 |

## 直す点（R）

### R1 nginx: app.salesanchor.jp から守衛の口に届く

- 事実: `nginx/nginx.conf:296` の `location /api/`（server_name app.salesanchor.jp・:85）は IP で絞らずに `proxy_pass http://$backend:8000;`（:300）で backend へ送る。backend は同じ 1 つの FastAPI で、`ops.router` も `ops_case.router` も `prefix="/api/v1"`（`backend/app/main.py:852`・`:858`）。そのため `https://app.salesanchor.jp/api/v1/ops/guard/take` は、どこからでも backend に届く。api.salesanchor.jp の `location ^~ /api/v1/ops/guard/` だけでは止まらない。
- 直す所: カード §2-8 に 2 つ目の行を足す。「app.salesanchor.jp の server（:85〜）の `location /api/`（:296）より前に `location ^~ /api/v1/ops/guard/ { return 404; }` を足す（守衛の口は api.salesanchor.jp だけで受ける）」。§2-8 の「これで監視のサーバー以外からは、鍵があっても届かない」はこの 2 つが揃った後の文にする。
- §4 の V2 に「`https://app.salesanchor.jp/api/v1/ops/guard/take` は 404」を足す。
- 同じ抜けは今の `/api/v1/ops/alertmanager` にもある（app.salesanchor.jp に絞りの行が無い）。この便の範囲の外なので L6 で別に扱う。

### R2 時刻を差し替える道が無いと KG5 の試験が書けない

- 事実: カード §2-4 の終わりは「時刻はすべて DB の `now()` を使う」。KG5（カード §5・設計 `guard-placement-design.md:178`）は「ticket の 8:59 に渡らず 9:00 に渡る」「日本時間 0:00 をまたぐ 1 時間の中の 21 回目が `limit_hour`」を求める。DB の時計は試験から動かせないので、試験を走らせた時刻によって結果が変わる。8:59／9:00 のちょうどの境は試験にできない。
- 直す所: §2-4 に次を足す。
  - take は始めに 1 回だけ `SELECT now()` で今の時刻を読み、その値を `:now` として以降の SQL 全部に渡す（`now()` を SQL の中に何度も書かない）。読む所は `ops_guard.py` の 1 つの関数（例 `async def _db_now(db) -> datetime`）にまとめ、試験はこの関数を monkeypatch で決まった時刻（時差つき）に差し替える。本番では DB の時計のまま。
  - 日本時間の今日 0:00 は `(date_trunc('day', CAST(:now AS timestamptz) AT TIME ZONE 'Asia/Tokyo') AT TIME ZONE 'Asia/Tokyo')`、9:00 はそれに `interval '9 hours'` を足した値（どちらも timestamptz）。`now() AT TIME ZONE 'Asia/Tokyo'` の時差の無い値を timestamptz の列とそのまま比べない（接続の TimeZone で 9 時間ずれる）。
  - `guard_handed_at` に入れる値も `:now`。
- KG5 の検証方法に「境の試験は `_db_now` を差し替えて行う（8:59:59 と 9:00:00、23:30 と 0:30 の組）」と書く。

### R3 戻しの migration も run_all_migrations.sh に名前を書かないと CI が落ちる

- 事実: `.github/workflows/migration-guard.yml:83-84` は PR で足した `migrations/[0-9]*.sql` を全部拾い、`:135-136` で `grep -q "migrations/$fname" scripts/run_all_migrations.sh` を見る。戻しのファイルも対象。前例の戻しは注記の行で名前を書いている（`scripts/run_all_migrations.sh:1469`「# ADR-1012 ロールバック用（手動実行のみ・本番デプロイでは実行しない）: migrations/20261113_200001_add_ops_case_report_kind_down.sql」）。カード §2-1 の「戻しの migration は登録しない。前例 :1468 と同じ」は、行番号が 1 つずれていて（:1468 は `run_sql` の行）、名前も書かないと読める。
- 直す所: §2-1 の登録の行を次に替える。「`scripts/run_all_migrations.sh` の最後の `run_sql`（:1507 `20261128_210000_add_line_import_device_heartbeat.sql`）の後、:1509 の集計の注記より前に、説明の注記 1 行・新しい migration の `run_sql` 1 行・戻しの注記 1 行（`# ADR-1012 ロールバック用（手動実行のみ・本番デプロイでは実行しない）: migrations/20261201_100001_add_ops_guard_handout_down.sql`）を足す。戻しは `run_sql` にしない（前例 :1469）」。
- 位置: :1504 は `20261130_100000_create_ai_dev001_writer_role.sql` の行で、末尾ではない。:1509 の注記が「上の run_ の並びの末尾に足す」と決めている。

### R4 書き込みの口の一覧（topics.py）に 3 つの口を足さないと試験が落ちる

- 事実: `backend/tests/test_realtime_topics.py:36-41` は、app の書き込みの口が全部、`backend/app/realtime/topics.py` のどちらかの表に 1 回だけ載っていることを求める。今の保守 API の口は通知の対象外の表に載っている（`backend/app/realtime/topics.py:167-177`）。新しい POST の 3 つ（take・investigate・summary）は、どちらの表にも無いと試験が落ちる。カード §1 の範囲にこのファイルが無い。
- 直す所: §1「入れる」と §2-3 に次を足す。「`backend/app/realtime/topics.py` の対象外の表（:167-177 の並び）に `("POST", "/api/v1/ops/guard/take")`・`("POST", "/api/v1/ops/guard/incidents/{incident_id}/investigate")`・`("POST", "/api/v1/ops/guard/incidents/{incident_id}/summary")` を、理由「守衛 ADR-1012: 運用者向けで画面更新の通知対象外」で足す」。パスの引数の名前は router の書き方と揃える（`{incident_id}`）。

### R5 summary の detail の形を決めないと「1 件に 1 行」が破れる

- 事実: 一意の索引は `(incident_id, (detail->>'guard_step')) WHERE actor = 'ops_guard'`（カード :97-99）。カード §2-3 の summary は「detail に `"guard_step":"summary"` と note と detail」で、守衛が送る `detail`（object）をどこに置くか書いていない。送られた object を一番上の段に混ぜる書き方（例 `{"guard_step": "summary", **body.detail}`）だと、守衛が `{"guard_step": "x1"}` を送るたびに別の値になり、2 回目以降も索引に当たらず何行でも書ける。
- 直す所: §2-3 の summary の行を「detail は `{"guard_step": "summary", "note": note, "detail": <送られた object>}` の 3 つの鍵だけ。送られた object は `detail` の鍵の下に入れ、一番上の段に混ぜない。`guard_step` はサーバーが決めた値だけ」にする。investigate も同じく `{"guard_step": "investigate", "playbook": ..., "request": ...}` の決まった鍵だけと書く。
- §5 KG5 に「送る detail に `guard_step` を入れても 2 回目は 409」を足す。

### R6 報告の口の列が main に無い口を指している

- 事実: カード §2-3「`ops_case.reports` の kind='investigation' の 1 行を、相談係の管理の口が返すのと同じ列で返す」。origin/main の `backend/app/routers/ops_case.py` には報告を読む管理の口が無い（口は :273 ticket・:308 pending・:350 decision・:392 audits・:418 audit-inputs・:498 report の POST・:607・:674 だけ）。報告を読む管理の口 `GET /ops/case/{incident_id}/reports` は PR 5800（7c32b8c7d）が足す口。カード §3 の分岐 1 は「5800 を G1 の後へ回す」も選べるので、その時は実装役が列を決められない。
- 直す所: §2-3 の report の行に列を名指しで書く。「返す列: `id`・`incident_id`・`kind`・`status`・`summary`・`cause`・`evidence`・`proposal`・`risk`・`needs_decision`・`received_at`（表の列 `migrations/20261031_210000_create_ops_case.sql:22-33` と、kind `migrations/20261113_200000_add_ops_case_report_kind.sql:5`）」。PR 5800 の口と揃えるかは、5800 の扱いを決めた後に Opus が確かめると書く。

### R7 試験の並列で全停止がぶつかる

- 事実: 試験は別のファイルが並行に走る（`backend/tests/ops_control_lock.py:1`「pytest は --dist=loadfile で別ファイルが並行に走る」）。`backend/tests/test_ops_router.py:363`・`:400`・`:766` と `backend/tests/test_ops_incident_tables_rls.py:251` は、`ops_control_lock`（advisory lock 1012002）の中で共有 DB の全停止を入れたり外したりする。守衛の試験の take と investigate は `ops_control` を読むので、ロックを取らないと、たまたま別のファイルが全停止を入れた間に `halted` か 409 が返り、落ちたり通ったりする。
- 直す所: §5 の上か §2 の試験の行に「守衛の試験で take・investigate を呼ぶ所は、全部 `ops_control_lock(admin_engine)` の中で行う（KG4 の全停止の試験も同じ）。take の 1012003 は本番の口のロックで、試験の直列は 1012002 で取る」を足す。
- あわせて「既存の試験の件は alertname `TestAlert`（`backend/tests/test_ops_router.py:69`）で、指示書の 12 種に入らないので take には選ばれない。守衛の試験の件は fingerprint を試験ごとに別の値にし、後片付けは `test_ops_router.py:119-140` の形で fingerprint ごとに行う」と書くと迷わない。

### R8 札を investigate の応答に返すかが食い違う

- 事実: カード §2-5「札は文と応答の本文以外のどこにも出さない」は、investigate の応答に札を入れてよいと読める。§5 G1-3 は「応答に札の文字列が無い」。設計は札をサーバーが作り /fire の文で渡す形（カード :7 が引く `stage4-design.md` §2）で、守衛（AI）が札を持つ必要は無い。
- 直す所: §2-5 を「札は /fire に送る文の中だけに置く。investigate の応答（成功・502 の両方）・記録・例外の文には入れない。成功の応答は `{"incident_id": ..., "fired": true}` だけ」に直す。G1-3 に「成功の時の応答にも札の文字列が無い」を足す。

## 軽い点（L）

- L1 行番号のずれ（中身は合っている）: `migrations/20261016_100000_create_ops_incident_tables.sql` の ops_control は :64-72（カード :63-71）、アプリのロールの権限は :118-126（カード :121-127）。`.github/workflows/deploy.yml` の空文字の注記は :402（カード :400-401）。`scripts/run_all_migrations.sh` の戻しの前例は :1469（カード :1468・R3）。
- L2 nginx の値: カード §2-8「中身は :625-639 と同じ（…`client_max_body_size 64k`・`limit_req zone=api burst=20`）」だが、実物は `256k` と `burst=50`（`nginx/nginx.conf:627-628`）。「形は :625-639 と同じ。値は 64k と burst=20 に変える」と書く。
- L3 鍵が同じ値なら閉じる比べ先に、`ERROR_REPORT_AGENT_TOKEN`（`docker-compose.yml:145`）と `READ_WINDOW_TOKEN`（`.github/workflows/deploy.yml:447`）も入れるとよい。今の 4 つでも設計は満たす。
- L4 /fire の 30 秒の待ちの間 DB の接続を持たないように、commit の後に `_clear_operator` を済ませてから /fire を呼ぶ、と書くとよい（`ops_case.create_ticket` も commit の後に `_clear_operator`・`backend/app/routers/ops_case.py:304`）。
- L5 カード §0 の「この便で足す 2 列は、相談係から見える」は、伏せた窓の分類の規則（`migrations/20261024_100000_create_ai_cloud_meta.sql:122-127`）からの推定。窓の view が列を足した後に作り直されるか（いつ作り直すか）はこの審査では未確認。「未確認。便 G1 の本番の V1 で確かめる」と書くとよい。値は時刻と回数だけなので、見えても害は無い。
- L6 今の `/api/v1/ops/alertmanager` も app.salesanchor.jp の `location /api/`（`nginx/nginx.conf:296`）から届く（鍵で守られている）。この便の範囲の外なので、Opus から PO へ別の件として知らせるとよい。
- L7 守衛が件を読む（GET）を呼ばずに investigate を呼ぶと `ai_started_at` が空のままで、15 分後に渡し直しになる（2 回目の investigate は 409）。investigate でも `ai_started_at` が空なら入れるか、このままにするかを 1 行書くとよい。
- L8 一意の索引に当たった時は SQLSTATE 23505 だけを 409 にし、rollback してから返す。ほかの DB の失敗は `ops_case._unavailable`（`backend/app/routers/ops_case.py:125-128`）と同じ 503 の形にする、と書くと迷わない。
- L9 /fire が失敗した件は DB に跡が残らない（出来事は investigate の 1 行だけ）。便 G2 の中継が 502 を受けて Discord に出す前提でよいが、G2 のカードで受け取りを確かめる項目に入れるとよい。
- L10 PR 5800 も `backend/app/routers/ops_case.py` を触る（`list_reports` を足す）。G1 の `issue_ticket` の切り出しと同じファイルなので、§3 の分岐 1 でどちらを先にしたかと、後の側で取り込みが要るかをカードに書き足すとよい（ぶつかるかはこの審査では未確認）。

## 確かめた事実（抜き書き）

- 保守 API: `_token_matches`（`backend/app/routers/ops.py:89`）・`_ingest_token`（:98）・`_api_token`（:102）・`require_ops_reader`（:115-130）・`require_ops_super_admin`（:133-146）・`_clear_operator`（:70）・Discord 発の列の止め（:58-66・:509）・`get_control`（:736-754）・口は 10 個（:230・:292・:331・:359・:478・:573・:628・:736・:758・:767）。halt は `require_ops_reader`（:761）、resume は `require_ops_super_admin`（:770）。
- 守衛の鍵は今の口では保守の鍵にも取り込みの鍵にも当たらず `get_current_user` に回る（:122-127）ので 401 か 403 になる（KG3 の前提は成り立つ）。
- 相談係: `create_ticket`（`backend/app/routers/ops_case.py:273-305`）・`_TICKET_TTL_HOURS = 24`（:50）・`_authorize` の同じ値の鍵の止め（:81-92）。
- 表: actor の決まりを持つのは `migrations/20261016_100000_create_ops_incident_tables.sql:56-57` と `migrations/20261113_200000_add_ops_case_report_kind.sql:46-62` の 2 つだけ（`git grep` で確かめた）。kind の `ai` はある（:55）。
- 書き込みの道: 出来事を書く口のうち actor に `ops_guard` を入れうるのは新しい router だけ（今の口は `alertmanager`・`ops_token`・`super_admin`・`case_agent`）。そのため部分一意の索引は、R5 を直せば全部の書き込みの道で効く。
- CI: `migration-test.yml` は変えた SQL を 2 回流す（:1465-1484）。戻しも changed_sql に入り、上げ→戻し→上げ→戻しの順になる（前例 20261113_200000/200001 と同じ）。前もっての段の形は :1425-1433 で合う。
- 指示書: `docs/ai-agents/ops-incident-agent.md` §3-2（:156）〜§3-13（:282）で 12 種。
- その他: `httpx==0.28.1`（`backend/requirements.txt:18`）。backend は外へ口を開いていない（`docker-compose.yml` の backend に `ports:` が無い）。`git grep -n "routines/" -- backend scripts` は 0 件。`1012003` は backend・scripts・migrations に使われていない。
