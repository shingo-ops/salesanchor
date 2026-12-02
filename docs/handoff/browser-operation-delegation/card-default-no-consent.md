# 実装カード: Chrome の画面操作で「1」なしに通すボタンの名前を63に広げる（ADR-1085 便M1）

- 設計: `docs/handoff/browser-operation-delegation/design-default-no-consent.md`（origin/main。§4-4 が決まりの正本）。
- 審査: 同じ場所の `review-default-no-consent-architect-3.md`（APPROVE）。
- PO の承認: 設計（§2 の成功条件・§4-1 の63名前）は 2026-12-02「1」。実装に入ることも、同じ日に「1」。
- 土台: origin/main `e845f3de7cdadfb3f46536c877905a55434d3e83`。行番号はこの commit の物。
- 実装の枝: `release/chrome-default-no-consent-m1-impl`。`bash scripts/new-worktree.sh release/chrome-default-no-consent-m1-impl` で作り、その中で作業する。
- このカードは枝 `origin/release/chrome-default-no-consent-m1` にある。読むときは `git show origin/release/chrome-default-no-consent-m1:docs/handoff/browser-operation-delegation/card-default-no-consent.md`。このカードのファイルは実装の枝に入れない（Opus が後で合わせる）。

## 触るファイル（これ以外は触らない）

### 1. `docs/handoff/browser-operation-delegation/hooks/tiers.json`

- `:47` の `"button_names": [...]` の中身だけを、設計 §4-1 のコードの塊（「通してよい名前の一覧」の行の後の最初の ``` から次の ``` まで・63行）と同じ63名前に差し替える。
- 順番は設計のコードの塊と同じ。行の前後の空白は取らない。1行のまま、今と同じ `","` でつなぐ形で書く。
- ほかの行は1字も変えない。`git diff` が `:47` の1行だけになることを確かめる。
- 確かめ: `python3 -I -B -c` で tiers.json を読み、`button_names` が63件・重なり0・設計の塊と同じ並び、を出す。生出力を審査記録に入れる。

### 2. `scripts/dev/chrome-op-log-count.py`（足すだけ。表1・表2・K1a・K1b・K2・危ない操作の候補・読めない行は変えない）

- 「危ない操作の候補」（`:147`）の前に「表3」、その後に「合計の行」を足す。
- 表3と合計の行は、`tg`（`:82`）ではなく、期間で絞った全部の行 `rows` から数える。`ref_allow` の行は `decision == "pass"` なので `tg` に入らないため。
- 表3: `## 表3: 「1」なしで通した物（ref_allow）`。`reason == "ref_allow"` の行を `site` × `ref_role` × 名前 で数える。
  - 名前の列: `ref_role` が button なら `ref_name`、tab なら「(タブ)」、link なら `ref_href`、それ以外は「(欄なし)」。
  - 列: `| site | ref_role | 名前 | 数 |`。並びは `sorted`。
- 合計の行（2行。数える範囲は `site == "app.salesanchor.jp"`・`tool == "computer"`・`action == "left_click"`・`click_by == "ref"`・`ref_role == "button"` の行）:
  - `自社アプリのボタンを「1」で通した数: N`（`decision == "consent_pass"`）
  - `自社アプリのボタンを一覧で通した数: N`（`reason == "ref_allow"`）
  - `app.salesanchor.jp` は書き写さず、tiers.json の `ref_allow.hosts` の中にあるかで見る（今は1件）。
- 頭の説明文に表3と合計の行を1行ずつ足す。何があってもファイルに書かない、は今のまま。

### 3. `scripts/dev/chrome-allowlist-usage.py`（新しく作る・読むだけ）

- 引数:
  - `--names <path>`: 既定は `docs/handoff/browser-operation-delegation/hooks/tiers.json` の `ref_allow.button_names`。
  - `--src <dir>`: 既定は `frontend/src`。
  - `--ja <path>`: 既定は `<src>/locales/ja.json`。
  - `--snapshot <path>`: 既定は `docs/handoff/browser-operation-delegation/allowlist-usage-snapshot.json`。
  - `--print-json`: 比べずに、結果の JSON を標準出力に出すだけ（控えを作るとき用）。
- 名前ごとに、ja.json（入れ子）から値が名前と完全に一致する鍵を全部拾う。鍵は `a.b.c` の点つなぎ。
- `<src>` の下の `.ts`・`.tsx`・`.js`・`.jsx` を読む。`locales` の下・名前に `.test.`・`.stories.` を含む物・`__tests__` の下は除く。
- 1つのファイルが次のどれかに当たれば、その名前の使い所とする。
  - (a) 鍵の文字全体（例 `common.next`）が、引用符（`"`・`'`・`` ` ``）で囲まれて出る。
  - (b) 鍵の最後の部分 `<last>` について、`` `${ `` で始まり `}.<last>` `` ` `` で終わる形（例 `` t(`${prefix}.next`) ``）がある。
  - (c) 名前の文字そのもの（直書き）が引用符か `>` `<` で囲まれて出る。
- 結果: `{"<名前>": ["<src からの相対パス>", ...]}`。名前もパスも並べ替える。
- 比べる: 控えを読み、名前ごとに「今の一覧にあって控えに無いパス」を出す。
  - 1件でもあれば `## 増えた使い所` の下に `- <名前>: <パス>` を出し、終わりの値 1。
  - 0件なら `増えた使い所 0` を出し、終わりの値 0。
  - 控えに無い名前は、その名前の全部のパスを「増えた」とする。
- 何があってもファイルに書かない（控えは `--print-json` の出力を人が保存する）。

### 4. `docs/handoff/browser-operation-delegation/allowlist-usage-snapshot.json`（新しく作る・控え）

作り方（設計 §4-4 の3）:
1. `git archive 512cd5884 frontend/src | tar -x -C <一時の場所>` で、確かめ表の commit の `frontend/src` を取り出す。
2. `python3 -I -B scripts/dev/chrome-allowlist-usage.py --src <一時の場所>/frontend/src --print-json > docs/handoff/browser-operation-delegation/allowlist-usage-snapshot.json`。
3. 続けて、実装の枝（土台の main）の `frontend/src` で、控えと比べて流す。
4. 増えた使い所が0なら、そのまま。1件でもあれば **止まって** `BLOCKED:` で、増えた名前とパスを返す（確かめ表に行を足すのは Opus がする）。

### 5. `scripts/dev/chrome-guard-tests.py` — 試験 T-M1〜T-M14 を足す

- 末尾の `print("DONE ...")` の前に足す。出力の形 `PASS T-M<n> <名>`／`FAIL …` は今のまま。
- 頭の説明文の試験の範囲に T-M1〜T-M14 を書き足す。
- 今ある手助け（`seq`・`rclick`・`hook`・`call`・`ctx_reply`・`tab`・`last_dec`・`blocked_consent`・`passed_ref`・`newhome`）を使う。
- 試験の入力の決まり:
  - T-M8〜T-M12 の入力には `action_summary` を付ける。付けないと `no_action_summary`（`chrome_op_guard.py:376`〜`:379`）で止まり、`no_consent` にならない。
  - 止まる側は `blocked_consent(h)`（`decision == "block"` かつ `reason == "no_consent"`）で確かめる。
  - ref の左押しの止まる側は、記録の `ref_check` も見る（下の表の「ref_check」の列）。

| # | 入力 | 期待 |
|---|---|---|
| T-M1 | 自社アプリで `button "送信"` を覚えさせ、ref で左押し | 終了コード 2・`blocked_consent`・`ref_check == "deny_word"` |
| T-M2 | 同じく `button "English"` | 2・`blocked_consent`・`ref_check == "not_listed"` |
| T-M3 | 同じく `button "基本情報"` | 2・`blocked_consent`・`ref_check == "not_listed"` |
| T-M4 | 同じく `button "パスワードを表示"` | 2・`blocked_consent`・`ref_check == "not_listed"` |
| T-M5 | 同じく `button " 次へ"`（前に半角空白）。覚えの中の名前が空白つきで残らない場合は、名前に空白を残せる形（例 `button "次へ "` や全角空白）で試し、どちらを使ったかを審査記録に書く | 2・`blocked_consent`・`ref_check` が `not_listed` か `not_in_map` |
| T-M6 | 同じく `button "詳細フィルタ (3)"` | 2・`blocked_consent`・`ref_check == "not_listed"` |
| T-M7 | 同じく `button "AND(全部一致)"`（半角の括弧） | 2・`blocked_consent`・`ref_check == "not_listed"` |
| T-M8 | 自社アプリ（確かめ済みのタブ）で `computer` の `type`（`text` あり・`action_summary` あり） | 2・`blocked_consent` |
| T-M9 | 自社アプリで `form_input`（`action_summary` あり） | 2・`blocked_consent` |
| T-M10 | 自社アプリで `computer` の `key`。`text` が `space`・`Tab`・`Down`・`Tab space` の4つ（1つの試験の中で4回・どれも `action_summary` あり） | 4回とも 2・`blocked_consent` |
| T-M11 | 自社アプリで、一覧の名前「次へ」を覚えさせた後、`coordinate` だけで左押し | 2・`blocked_consent`・`ref_check == "shape"` |
| T-M12 | 住所が `https://example.com/` のタブで `button "次へ"` を返事に入れ、ref で左押し | 2・`blocked_consent`・`ref_check` が `tab` か `no_map` |
| T-M13 | 自社アプリで `button "確認画面へ →"` と `button "AND（全部一致）"`（全角の括弧）をそれぞれ覚えさせ、ref で左押し（2回） | 2回とも 終了コード 0・`passed_ref`・記録の `ref_name` が押した名前 |
| T-M14 | 設計の一覧と tiers.json の一致 | 下の読み方で、数も中身も並びも一致 |

- T-M14 の読み方:
  - 設計: `os.path.join(hookdir, "..", "design-default-no-consent.md")`（`hookdir` は試験の1つ目の引数。`GUARD_DIR` の写しではない）。
  - 「通してよい名前の一覧」を含む行の後の、最初の ``` の行の次から、次の ``` の行の前までを名前とする。行の終わりの改行だけ取り、前後の空白は取らない。
  - tiers.json: `os.path.join(hookdir, "tiers.json")` の `ref_allow.button_names`。
  - 期待: 両方63件・リストとして等しい。

今ある試験（T1〜T22・T-B1〜T-B33・T-L1〜T-L12）が全部通るまま。今の試験で一覧の名前を使っているのは「お知らせ」だけで、63名前にも残る（土台で確かめ済み）。

### 6. `docs/handoff/browser-operation-delegation/README-hooks.md`

便M の説明を5行以内で足す（一覧を63名前に広げた・表3と合計の行・`chrome-allowlist-usage.py` の使い方）。

### 7. `docs/handoff/browser-operation-delegation/impl-default-no-consent-audit.md`（新しく作る・審査記録）

下の「審査記録に書くこと」。

## 触らない物

- `chrome_op_guard.py`・`chrome_op_record.py`・`chrome_common.py`（判定のコードは1字も変えない。一覧は tiers.json だけで広がる）。
- `docs/handoff/conversation-consent/hooks/`・`po-apply-chrome-guard.sh`・`po-rollback-chrome-guard.sh`・`.github/`・ADR・設計書・確かめ表（survey-m0-*.md）・`frontend/`。
- tiers.json の `button_names` 以外の全部（`deny_words`・`link_paths`・`allow_tab_role`・`tier3_urls`・`local_plain_keys` など）。

## 審査記録に書くこと（`impl-default-no-consent-audit.md`）

- tiers.json の `git diff --stat` と、`button_names` の件数・重なり・設計の塊との一致を出した生出力。
- `button_names` の63名前に `deny_words` を含む物が0件であることの生出力（`chrome_op_guard.py` の `_deny_norm` と同じ整え方で比べる）。
- `chrome-allowlist-usage.py` を 512cd5884 で流した件数（名前の数・パスの数）と、土台の main で比べた結果の生出力（`増えた使い所 0` の行）。
- 直す前の tiers.json（土台の物を一時の場所に写す）で試験を流し、T-M13 と T-M14 が `FAIL` になる生出力の行。
- 直した後の試験の生出力の最後の15行（`DONE pass=N fail=0` を含む）。
- `chrome-op-log-count.py` を、試験で作った偽の記録に流した表3と合計の行の生出力（T-M の中で作る偽の記録でも、別に作った偽の記録でもよい。本物の `~/.claude/logs/` は読まない）。

## 止まる条件

- 行番号や形がこのカードと合わない。
- 試験の失敗の理由が分からない。
- 今ある試験が1つでも落ちる。
- 触るファイルの外の変更が要る。
- 控えと比べて増えた使い所が1件でもある。
- 判定のコード（`chrome_op_guard.py`）を変えないと期待どおりにならない。

どれも `BLOCKED: <理由>` で止まる。推測で直さない。

## 仕上げ

- commit 文は Write で書いて `git commit -F`。
- `git push -u origin release/chrome-default-no-consent-m1-impl`。
- PR は作らない（Opus が作る）。
- 最後の返事は1行で `DONE: <sha> pass=<N> fail=0` か `BLOCKED: <理由>`。
