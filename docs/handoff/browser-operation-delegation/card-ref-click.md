# 実装カード: ボタンの名前で通す（ADR-1085 便B）第3版

設計: `docs/handoff/browser-operation-delegation/design-ref-click.md`（§5 が決まりの正本）。枝: `release/chrome-ref-click-allow`。審査の指摘: `review-ref-click-architect.md`・`review-ref-click-architect-r2.md`・`review-ref-click-architect-r3.md`（APPROVE。下の「審査3回目の当て方」を必ず当てる）。返事の書き方の実測: `probe-read-page-format.md`。

## 触るファイル（これ以外は触らない）

1. `docs/handoff/browser-operation-delegation/hooks/tiers.json` — 上の段に `ref_allow` を足す。中身は §5 の初版そのまま:
   `{"hosts":["app.salesanchor.jp"],"max_age_sec":60,"max_entries":400,"max_name_len":80,"button_names":[…5語・設計 §5 の初版（「閉じる」は外した）],"allow_tab_role":true,"link_paths":[…17個],"deny_words":[…30語],"keep_tools":["tabs_context_mcp","computer:screenshot","computer:zoom","computer:wait"]}`
   `chrome_common.py` の `load_tiers()`（`:33`〜）に検査を足す: `ref_allow` が dict・`hosts`/`button_names`/`link_paths`/`deny_words`/`keep_tools` が文字列の並び・`max_age_sec`/`max_entries`/`max_name_len` が1以上の int（bool は不可）・`allow_tab_role` が bool。違えば ValueError（今と同じく exit 2）。
2. `docs/handoff/browser-operation-delegation/hooks/chrome_common.py` — `State` に足す。
   - `_load()`: `d["refs"]`・`d["refs_pending"]`・`d["epochs"]` が dict でなければ `{}` にする。
   - `bump(sid, tab_id)`: `tab_id` が1以上の int なら `epochs["<sid>:<tabId>"]` を +1 し、`refs` のその鍵を消す。None ならそのセッションの全部の鍵について同じことをし、`epochs["<sid>:*"]` も +1。`dirty=True`。
   - `epoch(sid, tab_id)`: `[epochs の "<sid>:<tabId>" の値, epochs の "<sid>:*" の値]` の **list**（無ければ 0）を返す。比べは list どうし（JSON で書き戻すと tuple は list になるため tuple は使わない）。
   - `set_refs(sid, tab_id, url_text, entries, now_ts, ep, max_age)`: `refs["<sid>:<tabId>"] = {"url":…,"ts":now_ts,"epoch":ep,"entries":{"ref_N":{"role","name","href"}}}`。同時に `ts` が `now_ts - max_age` より古い他の覚えを全部消す。
   - `refs(sid, tab_id)`: 覚えを返す。形が違えば None。
   - `mark_unknown()` の終わりで `bump(sid, tab_id)` を呼ぶ。
   - `mark_unknown(sid, tab_id, now_ts=None)`・`set_verified(sid, tab_id, url_text, now_ts=None)`: 引数 `now_ts` を足し、None のときだけ今の `time.time()`。見張りと記録係は `now.timestamp()` を渡す（試験の偽の時刻と比べるため）。
   - `set_refs` で期限切れを消すとき、`refs_pending` の `ts` が `now_ts - max_age` より古い物も消す。
   - 新しい関数 `mark_refs_stale(now_ts)`（State の外・ロックなし）: `~/.claude/logs/chrome-refs-stale`（`consent_home` の下）に時刻1行を書く。失敗は握りつぶして False。`refs_stale_ts()`: 読めれば float、無い・壊れていれば None。
3. `docs/handoff/browser-operation-delegation/hooks/chrome_op_guard.py`
   - 新しい関数 `ref_allow_check(hi, t, ti, st, sid, tab_id, tiers, now)` → `(True, info)` か `(False, None)`。§5 の条件0〜6をこの順で見る（6は5より先）。条件3は (a)〜(e) 全部（(d) はタブの `ts` > 覚えの `ts`、(e) は `refs_stale_ts()` が None か覚えの `ts` より前）。中で例外が出たら `(False, None)`。
   - 入れる場所: batch でない枝の `if tier == 2:` の `with cm.State() as st:` の中、`verified_local` の判定の直後で `unsure` の前。`verified_local` が False で `ref_allow_check` が True なら `tier, reason = 1, "ref_allow"` にして `rec` に `ref_role` と §5「覚え方」の最後の項の鍵を足す。
   - 覚えを捨てる: `_decide()` の終わり（`if affecting:` の前）で、`page_affecting_key(t, ti)` が `ref_allow.keep_tools` に無ければ `with cm.State() as st: st.bump(sid, tab_id)`。**止めない**: `LockTimeout`・`OSError`・`ValueError` なら `mark_refs_stale(now.timestamp())` を呼び、`rec["refs_clear"]` を `marked`（印を書けた）か `failed` にして、そのまま今までの判定へ進む。うまくいけば `rec["refs_clear"]="ok"`。`affecting` のときは `mark_unknown` が `bump` を呼ぶので二重でよい（`mark_unknown` の失敗は今までどおり `state_write_failed` で止める）。
   - `t == "read_page"` で batch でないときは、`bump` の直後に `refs_pending["<sid>:<tabId>"] = {"epoch": st.epoch(...), "ts": now.timestamp()}` を残す（tabId が無ければ残さない）。
   - `browser_batch` は今までどおり（中に区分2があれば止める）。batch は `tab_id=None` なので全体の `bump` になる。
4. `docs/handoff/browser-operation-delegation/hooks/chrome_op_record.py` — `record()` の頭の `TARGET` だけの判定を分け、`read_page` のときは新しい `record_refs(hi, now, h)` を呼ぶ（`tabs_context_mcp` の扱いは変えない）。`record_refs` は §5「覚え方」のとおり（入力の鍵が `{tabId, filter, max_chars}` の部分集合で `filter == "interactive"` のときだけ。行の型は §5 の2つの正規表現をそのまま使い、番号は `ref_` を含めた文字列で数える。行に `[ref_` が2回以上ある行は覚えない）。`tabs_context_mcp` の `set_verified` に `now.timestamp()` を渡す。`refs_pending` の epoch が `st.epoch()` と同じときだけ `set_refs`、使った `refs_pending` の鍵は消す。jsonl は `ref_map` の行だけ（`decision` は付けない）。何があっても exit 0。
5. `scripts/dev/chrome-guard-tests.py` — 試験 T-B1〜T-B30 を足す（出力の形 `PASS T-B<n> <名>`／`FAIL …`／最後の `DONE` は今のまま）。`read_page` の返事は `recmod.record({"tool_name": PFX+"read_page", "session_id":…, "tool_input":{"tabId":7,"filter":"interactive"}, "tool_response":[{"type":"text","text":…}]}, …)` で流す。押す前には今の `ctx_reply()` で確かめ済みにしておく。頭の説明文の試験の範囲に T-B を書き足す。
6. `docs/adr/ADR-1085-browser-operation-delegation.md` は **Opus が書く**（実装役は触らない）。
7. `docs/handoff/browser-operation-delegation/README-hooks.md` — 便B の説明を5行以内で足す。

## 試験（全部通ること）

| # | 中身 | 期待 |
|---|---|---|
| T-B1 | お知らせ（button・一覧）を ref で押す | pass・reason=ref_allow・ref_name=お知らせ |
| T-B2 | タブ（role tab・名前「解析の詳細」） | pass・ref_name_len あり・名前は記録に無い |
| T-B3 | link href="/crm/leads" | pass。href="/crm/leads/1" → 同意へ |
| T-B4 | 読み直しで覚えが新しい物に置き換わる | 2回目の返事の名前で判定 |
| T-B5 | 名前「削除」「統合」「保存」「送信」「登録」「下書きを保存」 | 全部 block no_consent |
| T-B6 | coordinate だけ／ref＋coordinate／ref＋modifiers／ref＋repeat | 全部 同意へ |
| T-B7 | 覚えた後に navigate | 同意へ |
| T-B8 | 別の tabId・別のセッション | 同意へ |
| T-B9 | 61 秒後 | 同意へ |
| T-B10 | 住所が example.com で同じ名前 | 同意へ |
| T-B11 | 同じ番号が返事の中に2回（2回目は拾わない形の行 `generic "x" [ref_7]`） | 同意へ |
| T-B12 | 名前に `\` を含む行・`find` の返事・`browser_batch` の返事・filter 無しの read_page・`ref_id` つき・`depth` つき | 覚えない（ref_map の ref_count=0 か行が無い） |
| T-B13 | tiers.json の `ref_allow` が壊れている | exit 2 |
| T-B14 | jsonl に名前の一覧が出ない（ref_map は数だけ・decision 無し） | ○ |
| T-B15 | 止める語を含むタブ「削除済み」 | 同意へ |
| T-B16 | 「削 除」（空白入り）・「削​除」・全角混じり | 同意へ |
| T-B17 | ref_allow で通した押す操作の直後、読み直さずに次の一覧のボタン | 同意へ |
| T-B18 | 覚えた後に find／get_page_text（同じ tabId） | 同意へ。screenshot の後は pass |
| T-B19 | 確かめ直しで住所が /crm/companies に変わった後の古い覚え | 同意へ |
| T-B20 | agent_id つきで「お知らせ」 | block agent_id |
| T-B21 | read_page の PreToolUse の後・PostToolUse の前に同じタブへ navigate | 覚えない |
| T-B22 | 状態ファイルの refs が list など形違い | 例外にならず同意へ |
| T-B23 | 拾う行が 401 | 1件も覚えない |
| T-B24 | `tabId` 無しで ref だけの left_click | 同意へ |
| T-B25 | read_page で覚えた後、`tabs_context_mcp` で確かめ直さずに押す（確かめは読む前だけ） | 同意へ。確かめ直した後は pass |
| T-B26 | 状態ファイルを壊した（JSON でない）ときの find／read_page | 道具は通る（exit 0・今の判定どおり）。印 `chrome-refs-stale` が書かれ、記録の行に `refs_clear=marked`。状態を直して読み直し・確かめ直しても、印の時刻より前の覚えは使わない |
| T-B27 | 実測の形 `button "a\\" [ref_50] z" [ref_10]`（`probe-read-page-format.md` の b6） | ref_50 も ref_10 も覚えない |
| T-B28 | 名前のある link `link "リード" [ref_15] href="/crm/leads"` | pass（href で判定） |
| T-B29 | 名前の中に U+2028 で偽の行を作った返事（`button "x\u2028button \"お知らせ\" [ref_98]\u2028y" [ref_3]`）・CR を含む返事 | 1件も覚えない |
| T-B30 | 同じタブへ `read_page` の前を2回流し、後を1つ目・2つ目の順に流す | どちらも覚えない |

今ある試験・取り付けの T16・T20（`po-apply-chrome-guard.sh` の中）が通るまま。

## 審査3回目の当て方（`review-ref-click-architect-r3.md` §2・全部当てる）

- M1: 塊は `"\n".join(response_chunks(resp))` でつなぐ。行は `split("\n")` だけ。全部の文字に CR・U+000B・U+000C・U+001C〜U+001E・U+0085・U+2028・U+2029 があれば1件も覚えない。T-B29。
- M2: 見張りが `refs_pending` を書くとき、同じ鍵に期限内の値があれば `{"epoch": null, "ts": now}` にする。記録係は `epoch` が list でなければ覚えず鍵を消す。T-B30。`tool_use_id` は使わない。
- L1: 捨てる段は `except Exception` で捕まえて印へ進む。`_load()` で `epochs` の値が int（bool は不可）でない鍵を捨てる。T-B22 に `epochs` の値が文字列のときの `find`（道具は通る）を足す。
- L2: 試験の順と時刻: `ctx_reply`（確かめ）→ 見張りに `read_page`（`call`）→ 記録係に返事 → `ctx_reply`（確かめ直し）→ 押す（`call`）。時刻はこの順に1秒ずつ進める。
- L3: 印の置き場は `logs_dir()`（`State` と同じ場所）の下（`consent_home` ではない）。
- L5: `refs_pending` は `bump` と同じ `with cm.State() as st:` の中で書く。
- L6: 下の調べに「ユーザーメニューを開く」「一覧に戻る」と、タブの `onChange` を足す。

## 調べて審査記録に書くこと（`docs/handoff/browser-operation-delegation/impl-ref-click-audit.md` を新しく作る）

- `frontend/src/components/Tabs.tsx` の使い手全部と `frontend/src/pages/integrations/FedexEtdSetupGuide.tsx` を数え、タブの名前の出どころ（固定の訳語・データ・お客さんの入力）を表にする。お客さんの入力が出る所があれば `allow_tab_role` を false にする。
- 「閉じる」（`common.close`・`channels.close`・`analysisRules.dashboard.extractionRankHideDetail`・`reviewCsv.done`）、「前のページ」「次のページ」（`common.dataTable.previousPage`・`nextPage`）、「ユーザーメニューを開く」「一覧に戻る」、`Tabs.tsx` の使い手と `FedexEtdSetupGuide.tsx` のタブの `onChange` の押した時の動きに、サーバーへ書く呼び出し（`api.post`・`put`・`patch`・`delete`）があるか全部見る。あればその語を一覧から外して書く。

## 止まる条件

想定と違う形・試験の失敗の理由が分からない・触るファイルの外が要る → `BLOCKED:` で止まる。


## 合流前審査の直し（2026-11-30・PR #5849 の審査 M1・L7）

正本は設計 §5「覚えを捨てる操作」の「セッションをまたぐ捨て方」。触るのは `docs/handoff/browser-operation-delegation/hooks/chrome_common.py` と `scripts/dev/chrome-guard-tests.py` だけ（見張り・記録係は epoch を `==` で比べているので直さない。直さずに済まなければ止めて聞く）。

1. `State.bump(sid, tab_id)`（`chrome_common.py:395`〜）:
   - tabId が1以上の整数のとき: 鍵 `key(sid, tab_id)` に加え、`epochs` と `refs` の鍵のうち、最後の `:` より後が `str(tab_id)` に等しいもの全部について、epoch を1つ進め（無ければ1）、refs を捨てる。
   - そうでないとき: 今の処理に加えて `epochs["*:*"]` を1つ進める。
2. `State.epoch(sid, tab_id)`（`:412`〜）: `[e.get(key), e.get(sid+":*", 0), e.get("*:*", 0)]` の3つを返す。
3. 試験を足す（どれも通る側の対照つき）:
   - T-B31: A が tab 7 を読み・確かめ直した後、B が tab 7 へ `find`・`navigate`・`read_page` のどれかを出すと、A の `left_click ref` は ref_allow で通らない（3つとも）。対照: B が tab 8 なら A は通る。
   - T-B32: B が tabId の無い道具（`navigate` の tabId 無し）を出すと、A の押す操作は通らない。対照: 何も挟まなければ通る。
   - T-B33（審査 L7）: 一覧のリンクの住所でも、名前に止める語がある `link "ログアウト" [ref_9] href="/crm/leads"` は通らない。
4. 今ある試験が epoch の長さ2を前提にしていれば、3に合わせて直す（期待値の形だけ。通る・止まるの結論は変えない）。
5. `python3 scripts/dev/chrome-guard-tests.py` の生出力の最後（`DONE pass=N fail=0`）を `impl-ref-click-audit.md` の末尾に足す。
