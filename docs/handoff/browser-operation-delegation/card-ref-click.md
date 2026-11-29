# 実装カード: ボタンの名前で通す（ADR-1085 便B）第2版

設計: `docs/handoff/browser-operation-delegation/design-ref-click.md`（§5 が決まりの正本）。枝: `release/chrome-ref-click-allow`。審査1回目の指摘: `review-ref-click-architect.md`。

## 触るファイル（これ以外は触らない）

1. `docs/handoff/browser-operation-delegation/hooks/tiers.json` — 上の段に `ref_allow` を足す。中身は §5 の初版そのまま:
   `{"hosts":["app.salesanchor.jp"],"max_age_sec":60,"max_entries":400,"max_name_len":80,"button_names":[…6語],"allow_tab_role":true,"link_paths":[…17個],"deny_words":[…30語],"keep_tools":["tabs_context_mcp","computer:screenshot","computer:zoom","computer:wait"]}`
   `chrome_common.py` の `load_tiers()`（`:33`〜）に検査を足す: `ref_allow` が dict・`hosts`/`button_names`/`link_paths`/`deny_words`/`keep_tools` が文字列の並び・`max_age_sec`/`max_entries`/`max_name_len` が1以上の int（bool は不可）・`allow_tab_role` が bool。違えば ValueError（今と同じく exit 2）。
2. `docs/handoff/browser-operation-delegation/hooks/chrome_common.py` — `State` に足す。
   - `_load()`: `d["refs"]`・`d["refs_pending"]`・`d["epochs"]` が dict でなければ `{}` にする。
   - `bump(sid, tab_id)`: `tab_id` が1以上の int なら `epochs["<sid>:<tabId>"]` を +1 し、`refs` のその鍵を消す。None ならそのセッションの全部の鍵について同じことをし、`epochs["<sid>:*"]` も +1。`dirty=True`。
   - `epoch(sid, tab_id)`: `epochs` の `"<sid>:<tabId>"` と `"<sid>:*"` の値の組（無ければ 0）を返す。
   - `set_refs(sid, tab_id, url_text, entries, now_ts, ep, max_age)`: `refs["<sid>:<tabId>"] = {"url":…,"ts":now_ts,"epoch":ep,"entries":{"ref_N":{"role","name","href"}}}`。同時に `ts` が `now_ts - max_age` より古い他の覚えを全部消す。
   - `refs(sid, tab_id)`: 覚えを返す。形が違えば None。
   - `mark_unknown()` の終わりで `bump(sid, tab_id)` を呼ぶ。
3. `docs/handoff/browser-operation-delegation/hooks/chrome_op_guard.py`
   - 新しい関数 `ref_allow_check(hi, t, ti, st, sid, tab_id, tiers, now)` → `(True, info)` か `(False, None)`。§5 の条件0〜6をこの順で見る（6は5より先）。中で例外が出たら `(False, None)`。
   - 入れる場所: batch でない枝の `if tier == 2:` の `with cm.State() as st:` の中、`verified_local` の判定の直後で `unsure` の前。`verified_local` が False で `ref_allow_check` が True なら `tier, reason = 1, "ref_allow"` にして `rec` に `ref_role` と §5「覚え方」の最後の項の鍵を足す。
   - 覚えを捨てる: `_decide()` の終わり（`if affecting:` の前）で、`page_affecting_key(t, ti)` が `ref_allow.keep_tools` に無ければ `with cm.State() as st: st.bump(sid, tab_id)`。ロックが取れない・書けないなら `done(2, …, "block", "refs_clear_failed")`。`affecting` のときは `mark_unknown` が `bump` を呼ぶので二重でよい。
   - `t == "read_page"` で batch でないときは、`bump` の直後に `refs_pending["<sid>:<tabId>"] = {"epoch": st.epoch(...), "ts": now.timestamp()}` を残す（tabId が無ければ残さない）。
   - `browser_batch` は今までどおり（中に区分2があれば止める）。batch は `tab_id=None` なので全体の `bump` になる。
4. `docs/handoff/browser-operation-delegation/hooks/chrome_op_record.py` — `record()` の頭の `TARGET` だけの判定を分け、`read_page` のときは新しい `record_refs(hi, now, h)` を呼ぶ（`tabs_context_mcp` の扱いは変えない）。`record_refs` は §5「覚え方」のとおり。`refs_pending` の epoch が `st.epoch()` と同じときだけ `set_refs`、使った `refs_pending` の鍵は消す。jsonl は `ref_map` の行だけ（`decision` は付けない）。何があっても exit 0。
5. `scripts/dev/chrome-guard-tests.py` — 試験 T-B1〜T-B21 を足す（出力の形 `PASS T-B<n> <名>`／`FAIL …`／最後の `DONE` は今のまま）。`read_page` の返事は `recmod.record({"tool_name": PFX+"read_page", "session_id":…, "tool_input":{"tabId":7,"filter":"interactive"}, "tool_response":[{"type":"text","text":…}]}, …)` で流す。押す前には今の `ctx_reply()` で確かめ済みにしておく。頭の説明文の試験の範囲に T-B を書き足す。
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
| T-B12 | 名前に `\` を含む行・`find` の返事・`browser_batch` の返事・filter 無しの read_page | 覚えない（ref_map の ref_count=0 か行が無い） |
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

今ある試験・取り付けの T16・T20（`po-apply-chrome-guard.sh` の中）が通るまま。

## 調べて審査記録に書くこと（`docs/handoff/browser-operation-delegation/impl-ref-click-audit.md` を新しく作る）

- `frontend/src/components/Tabs.tsx` の使い手全部と `frontend/src/pages/integrations/FedexEtdSetupGuide.tsx` を数え、タブの名前の出どころ（固定の訳語・データ・お客さんの入力）を表にする。お客さんの入力が出る所があれば `allow_tab_role` を false にする。
- 「閉じる」（`common.close`・`channels.close`・`analysisRules.dashboard.extractionRankHideDetail`・`reviewCsv.done`）、「前のページ」「次のページ」（`common.dataTable.previousPage`・`nextPage`）の押した時の動きに、サーバーへ書く呼び出し（`api.post`・`put`・`patch`・`delete`）があるか全部見る。あればその語を一覧から外して書く。

## 止まる条件

想定と違う形・試験の失敗の理由が分からない・触るファイルの外が要る → `BLOCKED:` で止まる。
