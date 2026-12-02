# 審査: design-op-log.md 第2版（ADR-1085 便L）— 審査役 2回目

判定: **REVISE**

1. 1回目の R1・R2・L1〜L6 は、8件とも第2版で直っている（§1）。仮の実装で T-L1〜T-L11 は今のコードで全部落ち、直すと全部通る。判定（`decision`・`reason`・終了コード）と状態ファイルは変わらない（§3）。
2. ただし §5-3 の「押した物と `ref_check` も同じ所（`:283` の直後・`:284` より前）で入れる」（`design-op-log.md:91`）は、書いてあるとおりには作れない。`ref_check` には `ref_allow_check()` の結果（`chrome_op_guard.py:290`）と `local_exception` かどうか（`:284`〜`:287`）が要るが、どちらもその場所より後で決まる。`_log_detail` の引数（`design-op-log.md:90`）には、条件0と条件3(b) に要る `hi`・`now` も無い（R1）。
3. 直すのは §5-3 の2行だけで、ほかは実装カードを書ける粒度になっている。R1 を直した第3版は、もう一度審査しなくても実装カードへ進めてよいと考える（PO の §12 Q1・Q2 の答えは別に要る）。

- 審査の形: 同じ会社の AI どうしの審査（クラウドの審査役。設計を書いた Opus とは別のセッション）。読むだけで、製品のコード・DB・本番・secrets には触っていない。
- 対象: `origin/release/chrome-op-log-detail` 578d6361c の `docs/handoff/browser-operation-delegation/design-op-log.md`（第2版）。以下、設計の行番号はこの版のもの。
- 1回目: `origin/release/chrome-op-log-review1` の `docs/handoff/browser-operation-delegation/review-op-log-architect-1.md`
- 照らしたコード（578d6361c）: `docs/handoff/browser-operation-delegation/hooks/chrome_op_guard.py`・`docs/handoff/browser-operation-delegation/hooks/chrome_common.py`・`docs/handoff/browser-operation-delegation/hooks/chrome_op_record.py`・`docs/handoff/browser-operation-delegation/hooks/tiers.json`・`scripts/dev/chrome-guard-tests.py`
- 以下、`chrome_op_guard.py:<行>` は `docs/handoff/browser-operation-delegation/hooks/chrome_op_guard.py:<行>`、`design-op-log.md:<行>` は `docs/handoff/browser-operation-delegation/design-op-log.md:<行>` の略。

## 1. 1回目の指摘が直ったか

| # | 1回目の指摘 | 結果 | 第2版の場所 |
|---|---|---|---|
| R1 | 一覧の外の link の `href` を記録に残さない | ○ | §4 `design-op-log.md:50`（「一覧に入る `ref_href` か `ref_href_listed: false`」）・§5-2 `:83`・K2 `:23`・R-L12 `:39`・T-L11 `:135`。仮の実装で、`mailto:a@example.com` と `/crm/leads?q=x` の link を番号で押すと `ref_href` は無く `ref_href_listed=false`・`ref_check=not_listed` で、記録の生の文に `a@example.com` も `q=x` も無かった（§3） |
| R2 | K1 に「サイトが分からない行」を数える | ○ | K1a `:21`（`log_detail_error=true` も欠けに数える）・K1b `:22`（`tab_status=none`・`tab_id=null` の内訳）・R-L8b `:38`・§12 Q1(b) `:164`・T-L10b `:134` |
| L1 | §5-1 に条件4の型の外れと `age < 0` を足す | ○ | `too_old` に `age < 0` `:67`・`not_in_map` に `:160`〜`:161` `:71`。コードの `return False, None` 19 か所（18 か所と `except` の1か所。`chrome_op_guard.py:123`〜`:186`）と名が1対1で合う |
| L2 | T-L7・T-L9 の入力 | ○ | T-L7 `:131`（同意ありで1回通した後、確かめ直しなしで次）・T-L9 `:133`（`_log_detail` を差し替え）・§5-3 `:90` |
| L3 | `site_path` の `unquote` 2回の件を §7 に | ○ | §7 3行目 `:109`。事実の確かめは §2 (3) |
| L4 | `click_by` の決め方 | ○ | §5-3 `:89`（`ref` 優先、`coordinate` か `start_coordinate`、無ければ `none`、両方あれば `ref` で `ref_check=shape`）。両方あるとき `:125` の鍵の検査で `shape` になることをコードで確かめた（`_REF_KEYS` に `coordinate` が無い `chrome_op_guard.py:106`） |
| L5 | 数えの起点と `log_detail_error` の数え方 | ○ | §8 4. `:119`（T-L10 の行の時刻から・`log_detail_error=true` は K1a の欠け） |
| L6 | 一覧の外のボタンの名前を残すのは T-B14 からの変更、と PO に見せる | ○ | §5-2 `:84`・§12 Q2 `:165`（1回目は Q1 と一緒にと書いたが、別の問いに分けてあり、PO に見える点は同じ） |

## 2. 直しで新しい食い違いが出ていないか

### (1) `ref_check` を入れる場所と `_log_detail` の引数 → 食い違いあり（R1）

- §5-3（`design-op-log.md:90`〜`:91`）は、`_log_detail(rec, st, sid, tab_id, ti, tiers)` をロックの直後（`chrome_op_guard.py:283` の後・`:284` より前）で呼び、「押した物と `ref_check` も同じ所で入れる」と書いている。
- 【事実】`ref_check` の値は、その場所ではまだ決まらない。
  - `skipped` は `local_exception` のとき（§5-1 の下 `design-op-log.md:77`）。`local_exception` かどうか（`verified_local`）は `chrome_op_guard.py:284`〜`:287` で決まる。
  - それ以外の名は `ref_allow_check()` の戻り値で、呼ぶのは `:290`。
  - `_log_detail` の中で `ref_allow_check()` をもう1回呼ぶ形にしても、引数に `hi`（条件0 `:122`）と `now`（条件3(b) `:141`〜`:146`）が無いので `agent`・`too_old` を出せない。
- 1回目の仮の実装（`review-op-log-architect-1.md` §2）は、`_log_detail` で押した物までを入れ、`ref_check` は `:290` の後で入れた。この審査の仮の実装も同じ形にして、T-L1〜T-L11 が通った（§3）。§5-3 の文がこの形と合っていない。
- 書いてあるとおりに作れないので R1 とする（§4）。

### (2) K1a・K1b と T-L10b・T-L9 → 食い違いなし

- T-L10b（`design-op-log.md:134`）: 入力に `tabId` が無いと `tab_id_of()` が None（`chrome_op_guard.py:36`〜`:39`）。場所の左押しは条件1で落ち（`:125`〜`:126`）、`unsure` は `st.session_has_unknown(sid)`（`:302`）。新しい状態では偽なので、同意ありで `consent_pass` まで進む。仮の実装で `consent_pass`・`tab_id=null`・`tab_status=none`・`site=null` になった。K1b（`:22`）の内訳 `tab_id=null` と合う。
- T-L9（`:133`）と K1a（`:21`）: 欄の処理が例外のとき `log_detail_error=true` だけが残り、`site` の欄は無い。K1a はこの行を「欠け」に数えると書いてあるので合う。仮の実装で、判定は T-L1 と同じ `no_consent` だった。
- K1a の対象の `reason`（`no_consent`・`tab_unverified`）の行は、どれも `:283` のロックを通る（1回目 §1 (2) のとおり。第2版でこの道は変わっていない）。

### (3) T-L11 と §5-3 → 食い違いなし

- T-L11 の link は覚えに入る（`chrome_op_record.py:24` の形・`:92`）。`href` が一覧 `link_paths`（`tiers.json` の `ref_allow.link_paths`。`/crm/leads` はあるが `/crm/leads?q=x` は無い）に無く、止める語も無いので、条件5で `not_listed`（`chrome_op_guard.py:179`〜`:180`）。
- `read_page` の記録係が書く行は `ref_count` だけで、`href` を書かない（`chrome_op_record.py:123`〜`:127`）。だから「記録の生の文に無い」は §5-2 の決まりだけで満たせる。
- link の名前（例 `link "メール"`）は §5-2（`design-op-log.md:82`）で残さない（名前を残すのは button だけ）。仮の実装で生の文に「メール」の名は出なかった。

### (4) §7 の3行目の事実 → 合う。「10種」の数え方だけ曖昧（L1）

- 【事実】origin/main cc594d044 の `frontend/src` で `git grep -hoE 'path="[^"]*"'` の重ならない文字列は 135。そのうち差し込みの部品（`:名`）を持つのは 14 本で、部品の名は `:id`・`:carrier`・`:key` の3つだけ。名前・メールを入れる部品は無い。設計の「14本」「3つだけ」と合う。
- `:id` を持つ文字列は 11 本（`/companies/:id` と `companies/:id` を別に数えた）。設計の「`:id`（10種）」は、この2つを同じと数えたなら合うが、書き方からは分からない（L1）。
- `path:` の形の定義は、`frontend/src` では試験と stories の中だけ（`frontend/src/components/FullPageFormButtonMigration.test.tsx:23`・`frontend/src/components/NavItemList.stories.tsx:19` など）。設計の「`path=` 以外の書き方は未確認」は残してよい。
- 画面の移動で検索語を入れる例は、見た範囲では `?` 以降（例 `frontend/src/pages/oauth-callback/OAuthCallbackPage.tsx:79`）で、`site_path` には入らない（R-L6）。全部は見ていない。

### (5) そのほか → 軽い指摘だけ

- `tab_status` の値（`design-op-log.md:49`）: 状態のタブは `verified` か `unknown` だけ（`docs/handoff/browser-operation-delegation/hooks/chrome_common.py:380`・`:384`・`:391`）。ただ、`switch_browser` の後などでセッション全体が「不明」（`session_all_unknown`）で、そのタブの行が無いときは、`tab_unverified` で止まる（`chrome_op_guard.py:299`〜`:300`）のに `st.tab()` は None なので `tab_status=none` になる（L2）。
- `click_by` は区分2の候補の全部の行に入る（`:91`）。打つ・key・`form_input` は `none`、`scroll` など `coordinate` を持つ操作は `coordinate` になる。表の「押し方」の段で、押す操作とそれ以外を `action` と一緒に分けると書くと読み違いが無い（L3）。

## 3. 確かめ方と結果（審査役の手元の一時の場所だけ。commit していない）

- 578d6361c の4ファイルと `docs/handoff/conversation-consent/hooks/consent_check.py` を一時の場所へ写し、仮の実装を作った。中身は、`ref_allow_check()` の 19 か所の戻り値を §5-1 の名にし、`:283` の直後で `_log_detail()` を try で呼んで §4 の欄と押した物（§5-2）を入れ、`:290` の後で `ref_check`（`skipped`／`ok`／理由）を入れる。
- 仮の試験 T-L1〜T-L11（T-L10 は本物の1回なので除く。T-L1 と T-L2 は同じ形で2件）を `scripts/dev/chrome-guard-tests.py` の後ろに足して流した。
  - 今のコード: pass=237 fail=20。落ちたのは T-L の 11 件と、私の配置に `chrome-consent-line.py`・`po-apply-chrome-guard.sh`・`po-rollback-chrome-guard.sh` を写さなかったための T19 の7件・T22 の2件（ファイル無し。見張りのコードとは関係ない）。
  - 仮の実装: pass=248 fail=9。落ちたのは同じ T19 の7件・T22 の2件だけ。T-L は 11 件とも PASS。
- 判定と状態ファイル: 同じ試験を今のコードと仮の実装で流し、偽の HOME 210 個の記録 655 行と状態ファイルを比べた。新しい欄を除いて違った行は1行、状態ファイルの違いは1つで、どちらも同じ HOME（`read_page` の試験）。違いは時刻（`ts`）だけで、その試験が今の時計で動くため。判定の欄・`refs_clear`・状態の中身の違いは 0。
- 1回目の乱数の操作列（600 本）は今回は流していない。第2版の直しは記録の欄の決まりだけで、判定の道は変えていない（§1・§2 (2)）。

## 4. 直すこと（R）

### R1. `ref_check` を入れる場所を `:290` の後にする（`design-op-log.md` §5-3 `:90`〜`:91`）

- `:91` の「押した物と `ref_check` も同じ所で入れる」を、次の2つに分ける。
  - 押した物（`ref_role`・`ref_name`／`ref_name_masked`・`ref_href`／`ref_href_listed`・`ref_name_len`）は `_log_detail` の中で入れる（今の文のまま）。
  - `ref_check` は `_log_detail` の外で、`chrome_op_guard.py:290` の後（`:291` の `if verified_local:` より前）に入れる。値は `verified_local` なら `skipped`、`ref_ok` なら `ok`、それ以外は `ref_allow_check()` の2つ目の戻り値。
- `_log_detail` が例外を出した行（T-L9）で `ref_check` を入れるかどうかを1行で決める（どちらでも判定は変わらない。仮の実装では入れなかった）。T-L9 の期待（`:133`）にもその結果を書く。
- `rec.update(ref_info)`（`:295`）は今のまま残る。`_log_detail` が入れた押した物と同じ値を上書きするだけで、`ref_deny_checked` が足される。このことも1行書いておくと、実装役が二重に入れるのを不具合と思わない。

## 5. 軽い指摘（L）

- L1: §7 3行目（`design-op-log.md:109`）の「`:id`（10種）」を、数え方（`/companies/:id` と `companies/:id` を同じと数えたか）が分かる書き方にする。私の数えでは `:id` を持つ文字列は 11 本。
- L2: §4（`:49`）の `tab_status` に、セッション全体が「不明」でそのタブの行が無いときは `none` になり、`reason=tab_unverified` と並ぶことを書く（`chrome_op_guard.py:299`〜`:300`）。K1a は欄の有無だけを見るので数えは変わらない。
- L3: §2 K5（`:26`）の表の「押し方」に、`click_by` は押す操作以外（打つ・`scroll` 等）にも入ると書き、表は `action` と組で出すと書く（§2 (5)）。

## 6. 次

R1（§5-3 の2行）を直せば、実装カード（便L1）を書ける。§12 Q1・Q2 の PO の答えは別に要る。
