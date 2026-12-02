# 審査: design-op-log.md 第1版（ADR-1085 便L）— 審査役 1回目

判定: **REVISE**

1. 判定（`decision`・`reason`・終了コード）と状態ファイルは変わらない。§5-1 の名は条件の順に沿っていて、T-L1〜T-L9 は今のコードで落ち、設計どおりに直すと通る。仮の実装で確かめた（§2）。
2. ただし §4 の「link は `ref_href`」をそのまま作ると、一覧（`link_paths`）の外の link の `href` 全体（`mailto:` の宛先・`?` 以降の問い合わせ）が記録に出る。今は出ない道で、§5-2 の「お客さんの文を出さない」決まりが崩れる（R1）。
3. K1 は「欄が無い行」しか数えない。だから `site=null` の行（タブの番号が無い・一度も確かめていないタブ）で「1」で通しても 0 件になり、PO が承認した「サイトが分からない操作 0 件」を測れない。R-L8 の 65 回の不足も、入力に `tabId` が無い場合は埋まらない（R2）。

- 審査の形: 同じ会社の AI どうしの審査（クラウドの審査役。設計を書いた Opus とは別のセッション）。読むだけで、製品のコード・DB・本番・secrets には触っていない。
- 対象: `origin/release/chrome-op-log-detail` 3ecd1a668 の `docs/handoff/browser-operation-delegation/design-op-log.md`
- 照らしたコード（同じ枝）: `docs/handoff/browser-operation-delegation/hooks/chrome_op_guard.py`・`docs/handoff/browser-operation-delegation/hooks/chrome_common.py`・`docs/handoff/browser-operation-delegation/hooks/chrome_op_record.py`・`docs/handoff/browser-operation-delegation/hooks/tiers.json`・`scripts/dev/chrome-guard-tests.py`・`docs/handoff/browser-operation-delegation/design-ref-click.md`
- §3 R-L8・R-L9 の数は手元の Mac の記録から出したもので、ここでは再現していない。数は疑わずに、設計がその不足を埋めるかどうかをコードで確かめた。

## 1. 見る点ごとの結果

### (1) 判定と状態ファイルが変わらないか → 変わらない【事実】

- `ref_allow_check()` の戻り値の2つ目を使うのは、`ref_ok` が真のときの `rec.update(ref_info)` だけ（`docs/handoff/browser-operation-delegation/hooks/chrome_op_guard.py:293`〜`:295`）。偽の枝（`:296`〜`:305`）は `ref_info` を読まない。だから `(False, "<理由>")` にしても動きは同じ。
- `ref_allow_check` を呼ぶ所は `chrome_op_guard.py:290` の1か所だけ（`git grep -n ref_allow_check` の結果）。試験 `scripts/dev/chrome-guard-tests.py` も直接は呼ばない。
- 欄を作るのに要る読み出し `st.tab()`・`st.refs()`（`docs/handoff/browser-operation-delegation/hooks/chrome_common.py:434`〜`:440`・`:450`〜`:451`）は `dirty` を立てない。ファイルへ書くのは `dirty` のときだけ（`chrome_common.py:332`〜`:338`）。だから状態ファイルは変わらない。
- 足す欄の名（`tab_id`・`tab_status`・`site`・`site_path`・`click_by`・`ref_check`・`ref_name_masked`・`log_detail_error`）は、`done()` が上書きする `tier`・`decision`・`reason`（`chrome_op_guard.py:231`）とも、今ある欄とも重ならない。
- 仮の実装で確かめた結果は §2 に書いた。

### (2) K1 の行に欄が全部入るか → 入る。ただし「欄がある」と「サイトが分かる」は別（R2）

- `no_consent`（`chrome_op_guard.py:328`）と `consent_pass`（`:329`）は `if tier == 2:`（`:310`）の中にしか無い。`tier` が 2 のままここへ来るのは、`:281` の `if tier == 2:` でロック（`:283`）を通ったときだけ。`tab_unverified`（`:304`）はロックの中にある。だから §5-3 の場所（`:283` の `with` の中、`:284` より前）で入れれば、3つとも全部の行に欄が入る。
- 欄が入らない道と K1 の関係:
  - `lock_timeout`（`:306`〜`:307`）: `reason` が K1 の対象外。
  - `local_exception`（`:291`〜`:292`）: `decision=pass` で K1 の対象外。欄は入り、`ref_check=skipped` になる（§5-1 の下の文どおり）。
  - 区分1の道具・`navigate`（区分1）・`browser_batch`: ロックを通らないが、`decision` は `pass` か `block` の別の理由で K1 の対象外。
  - `State._load` の例外: `decide()` の例外の扱い（`:196`〜`:199`）で行そのものが記録されない。K1 の数には入らない（今と同じ）。
  - どれも K1 を壊さない。
- ただし `tab_id` が無い（`tab_id_of` が None を返す。`:36`〜`:39`）か、一度も `tabs_context_mcp` で確かめていないタブでは、`unsure` が偽になる（`:297`〜`:302`）。だから `consent_pass` まで進み、`site=null`・`tab_status=none` になる（仮の実装で確かめた。§2）。→ R2

### (3) §5-1 の理由の名が条件の順と1対1か → 条件の単位で1対1。書き漏れ2つ（L1）

`chrome_op_guard.py` の `return False, None` は 18 か所と `except` の1か所。条件0（`:123`）=`agent`、条件1（`:126`・`:129`）=`shape`、条件2（`:133`・`:136`）=`tab`、条件3（`:140` `no_map`・`:143` (a)・`:146` (b)・`:148` (c)・`:151` (d)・`:154` (e)）、条件4（`:158`）=`not_in_map`、条件6（`:167`）=`deny_word`、条件5（`:172`・`:176`・`:180`・`:183`）=`not_listed`、`:186`=`error`。(a)〜(e) の並びは `docs/handoff/browser-operation-delegation/design-ref-click.md:58` と合う。表に名が無いのは次の2つ（L1）。
- `:160`〜`:161`（覚えの行の役割・名前・住所が文字でない）
- `:145` の `age < 0`（覚えの時刻が未来。今は `too_old` に入る）

### (4) お客さんの文が記録に出る道 → link の `href` が出る（R1）

- 覚えの `href` は、`read_page` の行の `href="..."` の中身全体（`docs/handoff/browser-operation-delegation/hooks/chrome_op_record.py:24`・`:84`・`:92`）。パスだけに整えていない。だから `mailto:宛先`・`tel:`・`?q=検索語`・他のサイトの住所がそのまま入る。
- 今は `ref_href` を記録するのは一覧 `link_paths` に入っているとき（`chrome_op_guard.py:178`〜`:181`）だけ。一覧の外の link は記録に出ない。
- 設計 §4（`design-op-log.md:47`）は「通らなくても … link は `ref_href`」と書いている。§5-2（`:79`）は名前（button）の決まりしか書いていない。仮の実装で `href="mailto:taro@example.com"`・`href="/crm/leads?q=yamada"` を押させると、両方とも `ref_href` にそのまま残った（§2）。→ R1
- 他の道:
  - 覚えに入る役割は button・tab・link だけ（`chrome_op_record.py:23`〜`:24`）。だからそれ以外の役割の名前は来ない。
  - `site` はホストだけ。
  - `site_path` は自社アプリだけで、`?` 以降は含まない（`chrome_common.py:157`〜`:167`）。ただし `unquote` を2回かけるので、パスに文字が入る画面があれば、その文字が読める形で残る。自社アプリにそのような画面の住所があるかは未確認（L3）。
  - 打った文字は今までどおり長さだけ（`chrome_op_guard.py:271`）。
  - ボタンの名前にお客さんの名前が出る件は、設計 §7 の2行目（`design-op-log.md:101`）が残る部分として書いている。

### (5) T-L1〜T-L9 が今のコードで落ち、直した後に通るか → 通る形。T-L7・T-L9 は入力を書き足す（L2）

仮の実装と仮の試験（§2）で、今のコードでは T-L1〜T-L9 の9件とも FAIL、仮の実装では9件とも PASS。ただし次の2件は、設計の書き方のままだと作り方が決まらない。
- T-L7: 確かめていないタブで、同意なしで先に押すと `no_consent` で止まる。その場合 `mark_unknown`（`chrome_op_guard.py:351`〜`:358`）まで進まないので、タブは「不明」にならない。私の最初の仮の試験はこれで落ちた。入力を「同意ありで1回押して通した後、`tabs_context_mcp` を通さずに次を押す」と書く。
- T-L9: 「作り物の状態」で欄の処理だけに例外を起こすのは難しい。状態を壊すと、判定の側の `st.tab()`（`:285`・`:298`）も同じ値を読み、`decide()` が exit 2 になる。欄の処理を名前のある関数（例 `_log_detail`）に分け、試験でその関数を例外を出す物に差し替える形にする。試験は見張りを import して `guard.decide` を呼んでいる（`scripts/dev/chrome-guard-tests.py:38`・`:134`〜`:137`）ので、差し替えはできる。

### (6) 実装カードを書ける粒度か → R1・R2 と L1・L2 を直せば書ける

挿す場所（`:283` の後・`:290` の後）、戻り値、欄の名と値、例外の扱いは決まっている。足りないのは、一覧の外の link の扱い（R1）、数えの台本の K1 の定義（R2）、T-L7・T-L9 の入力（L2）。

## 2. 確かめ方と結果（審査役の手元の作業場所だけ。commit していない）

- 今のコード（3ecd1a668 の4ファイル）で `python3 -I -B scripts/dev/chrome-guard-tests.py <hooks> <consent_check.pyのdir> <tmp>` を流すと、pass=244 fail=2。落ちた2件は T22 で、私の配置に `po-apply-chrome-guard.sh`・`po-rollback-chrome-guard.sh` を写さなかったためのファイル無しで、見張りのコードとは関係ない。
- 設計 §4・§5 のとおりに仮の実装を作った。中身は、`ref_allow_check` の 18+1 か所の戻り値を §5-1 の名にし、ロックの直後で `_log_detail()` を try で呼び、`:290` の後で `ref_check` を入れる。同じ試験は pass=244 fail=2 で、落ちたのは同じ T22 の2件。
- 仮の T-L1〜T-L9: 今のコードでは pass=244 fail=11（T-L の9件と T22 の2件）、仮の実装では pass=253 fail=2（T22 の2件）。
- 乱数の操作列 600 本・4950 操作（`tabs_context_mcp`・`read_page`・場所と番号の押す操作・打つ・key・`form_input`・`navigate`・batch・同意の有無・`agent_id`・時刻の飛び）を今のコードと仮の実装の両方に流した。終了コードと文・`tier`・`decision`・`reason`・`refs_clear`・状態ファイルの中身が違った操作は **0 件**。
- 同じ操作列の仮の実装の記録で、K1 の対象 2134 行のうち `site` か `click_by` の欄が無い行は 0。`site=null` の行は次のとおり。
  - `consent_pass` で `tab_status=none`: 338（`computer_act` 281・`tier2_tool` 50・`back_forward` 7）
  - `no_consent` で `tab_status=none`: 418
  - `tab_unverified`: 689
- 仮の追加の試み: `link "メール" href="mailto:taro@example.com"` と `link href="/crm/leads?q=yamada"` を番号で押すと、`ref_href` に `mailto:taro@example.com` と `/crm/leads?q=yamada` が残り、`ref_check=not_listed` だった。

## 3. 直すこと（R）

### R1. 一覧の外の link の `href` を記録に残さない（`design-op-log.md` §4 の2行目 `:47`・§5-2 `:79`・T-L に1件足す）

- §5-2 に、link の決まりを書く。`href` が `tiers.json` の `ref_allow.link_paths` にちょうど入るときだけ `ref_href` を残す。そうでなければ `ref_href` を残さず、`ref_href_listed: false` だけを残す（覚えの `href` は行の `href="..."` の全体で、`mailto:`・`?` 以降を含む。`chrome_op_record.py:24`・`:92`）。
- §4 の「link は `ref_href`」を「link は一覧に入る `ref_href` か、`ref_href_listed: false`」に直す。
- K2（`:22`）の「link なら `ref_href`」も「`ref_href` か `ref_href_listed`」に直す。
- 試験を1件足す（例 T-L11）。入力は `href="mailto:a@example.com"` と `href="/crm/leads?q=x"` の link を番号で押す。期待は `ref_href` が無く、`ref_href_listed=false` で、記録の生の文に `a@example.com` も `q=x` も無いこと。

### R2. K1 に「サイトが分からない行」を数える（`design-op-log.md` §2 K1 `:21`・§3 R-L8 の後・§12 `:154`）

- 今の K1 は「`site` と `click_by` の欄が無い行」。でも `site=null` は欄がある扱いなので、タブの番号が無い入力や、一度も確かめていないタブで「1」で通した行（§1 (2)・§2 の 338 行）があっても 0 件になる。PO が承認した文（`:15`）は「サイトが … 分からない操作が 0 件」。
- K1 を2つに分ける。
  - K1a: 欄が無い行 0 件（実装の不具合を見る。`log_detail_error=true` の行もここで数えると書く）
  - K1b: `consent_pass` の行のうち `site=null` の行の数。内訳として `tab_status=none` と入力に `tabId` が無いことを出す。
- R-L8 の後に1行足す。R-L8 の 65 回のうち、入力に `tabId` が無かった操作は、この便でもサイトが決まらない。入力に `tabId` があったかどうかは今の記録に無いので、この便の `tab_id` 欄で初めて分かる。
- §12 Q1 に、K1b が 0 にならないときの扱いを足して PO に確かめる。案は「0 にならなくても、表で『不明』の段として出し、その段は『1』なしにする範囲に入れない」。

## 4. 軽い指摘（L）

- L1: §5-1（`design-op-log.md:60`〜`:71`）に2行足す。
  - `chrome_op_guard.py:160`〜`:161`（覚えの行の値が文字でない）の名。`not_in_map` に含めるなら、そう書く。
  - `:145` の `age < 0` も `too_old` に入ると書く。
- L2: 試験の入力（`:123`・`:125`）を直す。
  - T-L7: 「同意ありで1回押して通した後、`tabs_context_mcp` を通さず次を押す」と書く。
  - T-L9: 「欄の処理の関数（名を決める）を試験で例外を出す物に差し替える」と書く（§1 (5)）。
- L3: §7 の表に1行足す。`site_path` は `unquote` を2回かけたパスなので、自社アプリにお客さんの名前などをパスに入れる画面があれば、その文字が読める形で残る。そのような画面があるかは未確認。必要なら、パスの区切りごとの数字の列を `:id` に置き換える案も書く。
- L4: `click_by` の決め方を書く。`ref` と `coordinate` の両方があるとき（条件1で `shape`）と、`left_click_drag` の `start_coordinate` のときにどちらにするか。仮の実装では、`ref` があれば `ref`、無くて `coordinate` があれば `coordinate`、それ以外は `none` にした。
- L5: `scripts/dev/chrome-op-log-count.py` の数えの起点（取り付けの時刻をどこから取るか）と、`log_detail_error` の行の数え方を §8 に書く。
- L6: §5-2 で、一覧の外のボタンの名前（お客さんの名前が出うる）を残すことになる。これは便B の T-B14 が `ref_map` で名前を出さないとした考え（`scripts/dev/chrome-guard-tests.py:838`〜`:840`）からの変更なので、§12 Q1 で PO に一緒に見せる。

## 5. 次

R1・R2 を直した第2版で、もう一度審査する。
