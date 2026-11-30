# 設計審査 card-guard-g1（architect・第 3 回）

> 同じ会社の AI どうしの審査（Anthropic の Claude による審査）。独立した第三者の審査ではない。読むだけで、製品のコード・DB・本番・secrets には触っていない。

- 審査した物: `origin/release/ai-ops-guard-g1-card` d79e7edff の `docs/handoff/ai-ops-247/card-guard-g1.md`（第 3 版・全文 291 行）。以下「カード :N」はこのファイルの行番号
- 第 2 回の結果: `origin/release/ai-ops-guard-g1-review2` の `docs/handoff/ai-ops-247/review-guard-g1-architect-v2.md`（R9・L11〜L16）
- 正本の設計: 同じ commit の `docs/handoff/ai-ops-247/guard-placement-design.md` §3-3・§5・§6-1
- 照らした物: origin/main 7a0e138f7。PR 5800 は main に未合流（`git merge-base --is-ancestor` が 1）だったので `refs/pull/5800/head`（f89cd0b68）も見た

## 判定: APPROVE

1. 第 2 回の R9 は直っている。守衛の試験は `backend/tests/test_ops_case_router.py:119-188` と同じ使い捨ての DB の形（カード :239-243）になり、`ops_case.cases` の参照の連なりに当たらない。G1-1・G1-2 もこの形で作れる。`ops_control_lock` を取らない判断は他の試験と食い違わない。
2. L11〜L16 と L1 の残り（:402）は全部直っている。
3. 直しで新しく「直さないと作れない・壊れる」物は無い。迷いを減らす軽い点を L17〜L22 に書く（試験の差し替えの場所・main.py の範囲・G1-1 の強さなど）。

## 見る点ごとの○×

| # | 見る点 | ○× | 根拠 |
|---|---|---|---|
| (1) | R9（使い捨ての DB の形・G1-2・G1-1・ロック） | ○ | 下の「R9 の確かめ」 |
| (2) | L11〜L16 と L1 の残り | ○（7 つとも） | 下の「L の扱い」 |
| (3) | 新しい食い違い・抜け（503 と 422・`CAST(:now AS timestamptz)`・報告の SELECT・範囲の一覧・分岐 8） | ○（軽い点 L17・L18・L20） | 下の「直しの後の照らし」 |
| (4) | 実装役が迷わず作れるか・範囲の外 | ○（軽い点 L19・L21・L22）。範囲の外へ出る所は無い | 下の「直しの後の照らし」 |

## R9 の確かめ

- 参照の連なり: `ops_case.cases.incident_id` は `public.ops_incidents(id)` を参照（`migrations/20261031_210000_create_ops_case.sql:14`）、`reports`（:24）・`unmask_requests`（:38）は cases を、`unmask_reads`（:59）は unmask_requests を参照する。カード :65 の記述と一致する。
- 使い捨ての DB の形: `backend/tests/test_ops_case_router.py:131-132` で DB を作り、:136-160 で役割と migration を流し、:186 で `DROP DATABASE IF EXISTS ... WITH (FORCE)` で消す。行を消さないので参照に当たらない。カード :239 はこの形を指し、`:136-160` の後に `migrations/20261201_100000_add_ops_guard_handout.sql` を流すと書く。
  - :160 で流す `20261115_110000_drop_ops_case_report_single_unique.sql` は incident_id だけの一意を消すだけで、(incident_id, kind) の一意（`migrations/20261113_200000_add_ops_case_report_kind.sql:17-24`）は残る。報告を読む口の「kind='investigation' の 1 行」（カード :142）と食い違わない。
  - PR 5800 は `backend/tests/test_ops_case_router.py` の :194 より後だけを変える（`git diff origin/main...pr/5800` の差分）。5800 の合流後も :119-188・:136-160・:186 の行は変わらない。
  - 新しい列は表の単位の権限（`migrations/20261016_100000_create_ops_incident_tables.sql:121`。抜き出しの `GRANT SELECT, INSERT, UPDATE ON public.ops_incidents, public.ops_control TO salesanchor_app`）に入るので、試験のロール `salesanchor_app`（`backend/tests/test_ops_case_router.py:164`）で読み書きできる。
- G1-2: 件の行（`backend/tests/test_ops_case_router.py:80-87` の `new_incident` が使う列は全部 20261016 の表にある）を入れてから新しい migration を流せる。ただし fixture が migration を全部流してしまう形なので、新しい migration を流すかどうかを切り替える作り方を 1 行足すと迷わない（L19）。
- G1-1: 1 つの fixture の中で `asyncio.gather` で 2 本の take を送れば、`override_get_db`（:168-174）が要求ごとに別の接続を渡すので、同じ使い捨ての DB の上で 2 本が並ぶ。`pg_advisory_xact_lock(1012003)` は同じ DB の 2 本を順にする。ただし今の G1-1 の書き方（同じ件が 2 回返らない）は、`FOR UPDATE` の行のロックだけでも通るので、1012003 が効いていることまでは確かめない（L21）。
- `ops_control_lock` を取らない判断: 共有の DB の全停止を入れ外しする試験は `backend/tests/test_ops_router.py:363`・`:400`・`:766` と `backend/tests/test_ops_incident_tables_rls.py:251` で、どれも共有の DB の `ops_control` を触る。守衛の試験は使い捨ての DB の `ops_control` だけを触るので、互いに見えず、食い違わない。`ops_control_lock`（`backend/tests/ops_control_lock.py:11-17`）は `admin_engine` の接続でロックを取る形で、取らなくても他の試験は壊れない。カード :240 の理由「取ると別のファイルの試験を待たせるだけ」は、どの DB の接続で取るかで変わる（PostgreSQL の advisory lock は DB ごとに分かれる、と公式資料にある。この審査では動かして確かめていない）。結論（取らない）は変わらないので直さなくてよい。

## L の扱い（第 2 回の L11〜L16 と L1 の残り）

| L | 扱い | カードの行 | 確かめた実物 |
|---|---|---|---|
| L1 の残り（:400-401 → :402） | ○ | :52・:196 | `.github/workflows/deploy.yml:402`（未登録の Secret は空文字の注記） |
| L11 `READ_WINDOW_TOKEN` を比べない | ○ | :132 | `docker-compose.yml:142-148` に 5 つ、`READ_WINDOW_TOKEN` は無い。使うのは `backend/app/ops/read_window_http.py:65` |
| L12 `CAST(:now AS timestamptz)` | ○ | :175 | 前例 `backend/app/routers/ops.py:312` |
| L13 範囲に migration-test.yml | ○ | :79 | `.github/workflows/migration-test.yml:1425-1433` |
| L14 報告の SELECT を書く | ○ | :142 | PR 5800 の `list_reports`（f89cd0b68 の `backend/app/routers/ops_case.py:351-377`。SELECT は :360-362 で口の中）と同じ 11 列 |
| L15 503 と 422 の位置 | ○（軽い点 L17） | :141 | 503 は「DB に触る前」の最初、playbook が 12 種に無ければ 422 |
| L16 行のずれ | ○ | :124 | f89cd0b68 の `backend/app/routers/ops_case.py:274-306` が `create_ticket` |

## 直しの後の照らし（(3)・(4)）

- 行番号（origin/main 7a0e138f7 で同じ）: `scripts/run_all_migrations.sh:1507`（最後の `run_sql`）・`:1509`（集計の注記）・`:1469`（戻しの前例）、`.github/workflows/deploy.yml:390`・`:443`・`:449`、`docker-compose.yml:146-148`、`backend/app/main.py:852`・`:858`、`nginx/nginx.conf:85`・`:296`・`:414`・`:624-627`、`backend/app/realtime/topics.py:167-172`。カード §0 の 808f8b88d の行と変わらない。
- investigate の順の 503 と 422（カード :141）: 書いた順で迷わない。422 を FastAPI の本文の検査（Literal か validator）で出すなら、口の中の 503 より先に返る。どちらでも何も書かないので壊れない（L17）。
- `CAST(:now AS timestamptz)` と日本時間 0:00 の式（カード :174-176）: `date_trunc` の引数の中の `AT TIME ZONE` は `CAST(...)` に掛かり、外の `AT TIME ZONE` で timestamptz に戻る。比べる列 `first_notified_at`・`guard_handed_at` は timestamptz（`migrations/20261016_100000_create_ops_incident_tables.sql:14`・カード :102）。食い違いは無い。
- 札の期限の時刻: `issue_ticket` に切り出す元の upsert は `now() + make_interval(...)`（f89cd0b68 の `backend/app/routers/ops_case.py:290`）で DB の時計を使う。カード :173 の「SQL の中に `now()` を何度も書かない」は take の決まりで、札の期限には掛からない。試験で `_db_now` を差し替えても札は本物の時刻で 24 時間有効なので、報告の口の試験は壊れない（L18 で 1 行書くとよい）。
- 報告の SELECT（カード :142）: 11 列は表（`migrations/20261031_210000_create_ops_case.sql:22-33`）と kind（`migrations/20261113_200000_add_ops_case_report_kind.sql:5`）と 5800 の試験の列の組（f89cd0b68 の `backend/tests/test_ops_case_router.py` 便4a の `set(items[0]) == {...}`）に合う。
- 出来事の決まり: kind `ai` は今の決まりに入っている（`migrations/20261113_200000_add_ops_case_report_kind.sql:40`）。detail は jsonb で 8192 バイトまで（`migrations/20261016_100000_create_ops_incident_tables.sql:53`・:58）。investigate の detail は request 2000 字（日本語で約 6000 バイト）と決まった鍵 2 つで収まる。一意の索引の式 `detail->>'guard_step'` は jsonb に使える。
- migration-test.yml の前もっての段（カード :120）: 既存の 20261115_110000 用の段（`.github/workflows/migration-test.yml:1435-1443`）と同じ 3 本で、新しい migration が触る表と actor の 4 値の前提に足りる。
- 範囲の一覧（カード :71-90）: 足すファイルは §2 と合う。ただし §2-3 の `backend/app/main.py` への登録が §1「入れる」に無い（L20）。
- 分岐 8（カード :220・:243）: 「共有の DB に切り替えない・止めて報告」で、R9 の別の道（共有の DB）へ実装役が勝手に進む余地は無い。既存の `backend/tests/test_ops_case_router.py:132` が CI で DB を作っているので、権限が無くて止まる見込みは低い（推定）。
- 範囲の外へ出る所: 無い。`backend/app/routers/ops.py` は import だけ（カード :89）、既存の migration と `.github/workflows/workflow-lint.yml` は触らない（カード :90）。

## 軽い点（L）

- L17 カード :141 の playbook の 422 は「本文の検査（pydantic）で出すので 503 より先」と 1 語足すと、実装役が口の中に置くか本文の型に置くかで迷わない。どちらでも壊れはしない。
- L18 カード §2-2（:124）に「札の期限は今の upsert の `now()` のまま（`_db_now` を使わない）」と 1 行足すとよい。§2-4 の時刻の決まりを investigate 全体に広げて upsert を書き換える読み違いを防ぐ。
- L19 カード §5 :241 の G1-2 は、fixture を「新しい migration を流すか」を引数で切り替える部品（例: DB を作り :136-160 を流すまでの関数と、新しい migration を流す関数を分ける）にすると書くと、G1-2 だけ別の fixture を丸ごと写さずに済む。
- L20 カード §1「入れる」（:73-80）に `backend/app/main.py`（:852 の隣に 1 行の登録・§2-3 :129）を足す。
- L21 G1-1（カード :250）を「下限の近くで 2 本同時に呼び、合わせて 1 件だけ渡り、上限の数えも 1 回分だけ増える」形にすると、`pg_advisory_xact_lock(1012003)` が効いていることを確かめられる（例: 前 60 分に 19 回渡した状態で渡せる件を 2 つ置き、2 本同時に呼ぶと `handed` が 1 つ・もう 1 つは `limit_hour`）。今の書き方は行のロック（`FOR UPDATE`）だけでも通る。
- L22 カード :186「httpx の送り先を差し替え」は、`ops_guard.py` の /fire を送る 1 つの関数（例 `async def _send_fire(...)`）を monkeypatch で差し替える、と `_db_now` と同じ形で名指しするとよい。試験の client も `httpx.AsyncClient`（`backend/tests/test_ops_case_router.py:21`・`:180`）なので、httpx を丸ごと差し替えると試験の client まで変わる。あわせて KG4 の「investigate が 409」の試験は /fire の設定（`OPS_GUARD_FIRE_TOKEN`・`OPS_GUARD_ROUTINE_ID`）を入れた状態で行う（空だと先に 503 が返る。カード :141 の順）と書くと迷わない。
- （参考）カード :150「:167-177 の保守 API の並び」は、保守 API が :167-172、相談係が :173-177（`backend/app/realtime/topics.py`）。足す場所は :172 の後でよい。

## 確かめた事実（抜き書き）

- PR 5800（f89cd0b68）が触るファイル: `backend/app/routers/ops.py`・`backend/app/routers/ops_case.py`・`backend/tests/test_ops_case_router.py`・`backend/tests/test_ops_router.py`・`frontend/api-contract/openapi.json`（`git diff --stat origin/main...pr/5800` の 5 ファイル。カード :69 と合う）。`ops.py` の差分は `list_events` の `round_step` と `OpsRound` の値の追加で、カードが import する `_token_matches`（`backend/app/routers/ops.py:89`）は変わらない。
- 5800 の試験 `test_reports_path_is_not_reachable_from_case_api_nginx` は case-api の server の道だけを見る。守衛の口の nginx の追加（api と app の server）とは当たらない。
- 設計 `docs/handoff/ai-ops-247/guard-placement-design.md` §6-1 KG5 の項目は、カード :249 に全部ある（`ticket` の 8:59／9:00・今日の `ticket`・`auto` の 4 通り・`page` が先・戻った件・2 回目の 409・上限は渡す件がある状態で）。
- 判定の後の手順はカード §7（:266-270）のとおり（PO の実装承認 → 分岐 1 の PR 5800 の合流 → 実装）。PR 5800 は 2026-11-30 時点で main に未合流なので、分岐 1 により実装はまだ始められない。
