# 実装カード: Chrome の見張りの記録に「どのサイトで・どう押したか・何を押したか」を足す（ADR-1085 便L1）

- 設計: `docs/handoff/browser-operation-delegation/design-op-log.md` 第3版（§4・§5 が決まりの正本）。設計の枝は `origin/release/chrome-op-log-detail`。実装の枝は origin/main から作るので、設計書は `git show origin/release/chrome-op-log-detail:docs/handoff/browser-operation-delegation/design-op-log.md` で読む。
- 審査: `origin/release/chrome-op-log-review1` の `review-op-log-architect-1.md`（REVISE）・`origin/release/chrome-op-log-review2` の `review-op-log-architect-2.md`（REVISE・R1 を直せば実装へ進んでよい）。第3版で R1 を直した。審査役2回目 §3 の「仮の実装」の形（`ref_check` を `:290` の後で入れる）がこのカードの形と同じ。
- PO の承認: 2026-12-02「1」（設計書 §12）。
- 実装の枝: `release/chrome-op-log-impl`（`bash scripts/new-worktree.sh release/chrome-op-log-impl` で作る）。

## 触るファイル（これ以外は触らない）

1. `docs/handoff/browser-operation-delegation/hooks/chrome_op_guard.py`
   - `ref_allow_check()`（`:117`〜`:186`）: 判定は1つも変えない。`return False, None` を、落ちた条件の名にした `return False, "<名>"` に置き換える。名と場所の対応（行番号は origin/main cc594d044）:
     - `:123` 条件0 → `"agent"`
     - `:126`・`:129` 条件1 → `"shape"`
     - `:133`・`:136` 条件2 → `"tab"`
     - `:140` 覚えが無い → `"no_map"`
     - `:143` 住所が違う → `"url_changed"`
     - `:146`（`age < 0` も含む） → `"too_old"`
     - `:148` → `"epoch"`
     - `:151` → `"order"`
     - `:154` → `"stale"`
     - `:158`・`:161` → `"not_in_map"`
     - `:167` 止める語 → `"deny_word"`
     - 条件5 の4か所（button が一覧に無い・tab が不可・link が一覧に無い・それ以外の役割）→ `"not_listed"`
     - `except Exception:` の戻り → `"error"`
     - 頭の説明文も「(False, "<理由の名>")」に直す。
   - 新しい関数 `_log_detail(rec, st, sid, tab_id, ti, tiers)`（`ref_allow_check` の後に置く）。`rec` に次を入れる。返り値なし。
     - `tab_id`: 引数の `tab_id`（None なら `null`）。
     - `tab_status`: `st.tab(sid, tab_id)` の `status`（`verified`／`unknown`）。`tab_id` が None か、タブの行が無ければ `"none"`。
     - `site`: `tab_status == "verified"` で `cm.parse_url(url)` が読めたときの `host`。それ以外は `None`。
     - `site_path`: `site` が `tiers["ref_allow"]["hosts"]` に入るときだけ `parse_url` の `path`。入らなければ欄を入れない。
     - `click_by`: 入力 `ti` に `ref` があれば `"ref"`、無くて `coordinate` か `start_coordinate` があれば `"coordinate"`、どちらも無ければ `"none"`。
     - 押した物（`click_by == "ref"` で、`st.refs(sid, tab_id)` が dict で、その `entries` に `ti["ref"]` の dict があるときだけ）:
       - `ref_role`: その行の `role`（文字でなければ押した物は何も入れない）。
       - `button`: 名前が `cm.looks_like_card(name)` か `cm.has_secret(name, tiers)` に当たれば `ref_name_masked: True`。当たらなければ `ref_name`（80 文字で切る）。
       - `link`: `href` が `tiers["ref_allow"]["link_paths"]` にちょうど入るときだけ `ref_href`。入らなければ `ref_href_listed: False`（`href` の中身は入れない）。名前は入れない。
       - `tab`: `ref_name_len` だけ。
       - それ以外の役割: `ref_role` だけ。
   - 呼ぶ場所: `if tier == 2:` の中の `with cm.State() as st:`（`:283`）の直後、`if cls.get("lowerable") ...`（`:284`）より前。
     ```python
     try:
         _log_detail(rec, st, sid, tab_id, ti, tiers)
     except Exception:
         rec["log_detail_error"] = True
     ```
     例外のときは `_log_detail` が途中まで入れた欄を残してよいか迷わないよう、`rec` から `tab_id`・`tab_status`・`site`・`site_path`・`click_by`・`ref_role`・`ref_name`・`ref_name_masked`・`ref_href`・`ref_href_listed`・`ref_name_len` を `pop` してから `log_detail_error` を入れる（審査役2回目 §2 (2)：例外の行は `site` の欄が無い）。
   - `ref_check`: `ref_ok, ref_info = ref_allow_check(...)`（`:290`）の後、`if verified_local:`（`:291`）より前で入れる。
     ```python
     rec["ref_check"] = "skipped" if verified_local else ("ok" if ref_ok else (ref_info or "error"))
     ```
     `ref_ok` が真のときの `rec.update(ref_info)`（`:295`）は今のまま残す（`_log_detail` が入れた同じ値を上書きし `ref_deny_checked` を足すだけ）。
   - `ref_ok` が偽のとき `ref_info` は文字列（理由の名）になる。`rec.update(ref_info)` は `ref_ok` が真のときしか呼ばれないので、ほかに直す所は無い。ほかに `ref_allow_check` の戻り値を使う所が無いことを `grep -n ref_allow_check` で確かめて、審査記録に書く。
2. `scripts/dev/chrome-op-log-count.py`（新しく作る・読むだけ）
   - 引数: `--log <path>`（省略時 `~/.claude/logs/chrome-ops.jsonl`）、`--since <ISO 時刻>`（省略時は `site` の欄を持つ最初の行の `ts`）、`--days <N>`（省略時は区切らない。指定時は `since` から N 日）。
   - 対象の行: `decision == "consent_pass"` か、`reason` が `no_consent`・`tab_unverified` の行。
   - 出す物（標準出力・Markdown）:
     - `K1a 欠け`: 対象の行のうち `site` と `click_by` のどちらかの鍵が無い行と、`log_detail_error` が真の行の数。
     - `K1b サイト不明`: `consent_pass` の行のうち `site` が `None` の行の数と、その内訳（`tab_status=none` の数・`tab_id=null` の数・`tab_status=unknown` の数）。
     - `K2 欠け`: 対象の行のうち `click_by == "ref"` で、`ref_role` も `ref_check` も無い行の数。
     - 表1: `site`（`None` は「サイト不明」）×`tool`×`action`×`click_by`×`ref_check` ごとの、`consent_pass`・`no_consent`・`tab_unverified` の数。
     - 表2（`site` が `ref_allow.hosts` に入る行だけ）: `ref_role`×（`ref_name`／`ref_name_masked` なら「伏せた名前」／`ref_href`／`ref_href_listed=false` なら「一覧の外のリンク」／`ref_name_len` なら「タブ」）ごとの数。
     - 危ない操作の候補: `ref_check == "deny_word"` の行と、`site` が `ref_allow.hosts` の外（「サイト不明」も含む）で `consent_pass` になった、`tool` が `computer`（`action` が押す・打つ・キー・ドラッグ）か `form_input` の行。`ts`・`site`・`tool`・`action`・`ref_check`・`ref_name` を1行ずつ。
   - `ref_allow.hosts` は `docs/handoff/browser-operation-delegation/hooks/tiers.json` から読む（`--tiers <path>` で差し替え可）。値を台本に書き写さない。
   - 読めない行は数えずに飛ばし、最後に「読めない行 N」を出す。何があってもファイルに書かない。
3. `scripts/dev/chrome-guard-tests.py` — 末尾の `DONE` の前に試験を足す（出力の形 `PASS T-L<n> <名>`／`FAIL …` は今のまま）。頭の説明文の試験の範囲に T-L1〜T-L12 を書き足す。
4. `docs/handoff/browser-operation-delegation/README-hooks.md` — 便L の説明を5行以内で足す（足す欄の名・数えの台本の使い方）。
5. `docs/handoff/browser-operation-delegation/impl-op-log-audit.md`（新しく作る）— 下の「審査記録に書くこと」。

触らない: `tiers.json`・`chrome_common.py`・`chrome_op_record.py`・`docs/handoff/conversation-consent/hooks/consent_check.py`・`po-apply-chrome-guard.sh`・ADR（ADR-1085 は Opus が書く）・`.github/`。

## 試験（全部通ること）

設計書 §8 の表 T-L1〜T-L9・T-L10b・T-L11 をそのまま書く（T-L10 は取り付け後の本物の1回なので書かない）。加えて:

| # | 入力 | 期待 |
|---|---|---|
| T-L12 | 一時の場所に作った偽の `chrome-ops.jsonl`（(a) `site=app.salesanchor.jp`・`click_by=coordinate`・`ref_check=shape` の `consent_pass` の左押し 2行 (b) `site=None`・`tab_status=none`・`tab_id=None` の `consent_pass` の `scroll` 1行 (c) `reason=no_consent` で `log_detail_error=true`・`site` の鍵なしの左押し 1行 (d) `site=app.salesanchor.jp`・`reason=no_consent`・`click_by=ref`・`ref_role=button`・`ref_name=新規登録`・`ref_check=deny_word` の左押し 1行 (e) `site=mail.google.com`・`click_by=coordinate` の `consent_pass` の左押し 1行 (f) JSON でない行 1行）に `chrome-op-log-count.py --log … --tiers …` を流す | 終了コード 0。`K1a 欠け` 1・`K1b サイト不明` 1（`tab_status=none` 1）・危ない操作の候補 2行・読めない行 1。偽の記録ファイルの中身が流す前と同じ |

試験の作り方は今ある T-B の手助け（`seq`・`rp_post`・`rclick`・`ctx_reply`・`consented`・`lines_of`・`raw_log`）を使う。T-L9 は `guard._log_detail` を例外を出す関数に差し替え、終わったら元に戻す。

今ある試験（T1〜T22・T-B1〜T-B33）が全部通るまま（K3）。`python3 -I -B scripts/dev/chrome-guard-tests.py docs/handoff/browser-operation-delegation/hooks docs/handoff/conversation-consent/hooks <一時dir>` の最後の行が `DONE pass=N fail=0`。

## 審査記録に書くこと（`impl-op-log-audit.md`）

- `ref_allow_check` の `return False` の全部の行と、付けた名の対応表（行番号つき）。`grep -n "return False" docs/handoff/browser-operation-delegation/hooks/chrome_op_guard.py` の生出力。
- `grep -n ref_allow_check` の生出力（戻り値を使う所が1か所だけであること）。
- 試験の生出力の最後の10行（`DONE pass=N fail=0` を含む）。
- 直す前のコードで T-L の試験が落ちることを確かめた生出力の `FAIL T-L` の行（直す前の `chrome_op_guard.py` を一時の場所に写して流す）。

## 止まる条件

設計書の行番号と実物が合わない・想定と違う形・試験の失敗の理由が分からない・触るファイルの外が要る → `BLOCKED:` で止まる。判定（`decision`・`reason`・終了コード）が1つでも変わる形になったら止まる。

## 仕上げ

commit 文は Write で書いて `git commit -F`。`git push -u origin release/chrome-op-log-impl`。PR は作らない（Opus が作る）。最後の返事は1行で `DONE: <sha> pass=<N> fail=0` か `BLOCKED: <理由>`。
