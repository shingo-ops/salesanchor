# 審査3回目: ボタンの名前で通す（ADR-1085 便B）第3版 — 設計の審査役（architect）

判定: **APPROVE**（High 0件・Medium 2件・Low 6件。Medium と Low は実装で当てる。当て方は §2 の表）

- 審査した物: `docs/handoff/browser-operation-delegation/design-ref-click.md`（第3版・全文）・`docs/handoff/browser-operation-delegation/card-ref-click.md`（第3版・全文）・`docs/handoff/browser-operation-delegation/probe-read-page-format.md`（実測）・`docs/adr/ADR-1085-browser-operation-delegation.md:17`（決定1 部屋 P の例外2）。枝 `release/chrome-ref-click-allow` の 4a1a8869c。
- 前回までの指摘: `docs/handoff/browser-operation-delegation/review-ref-click-architect.md`・`docs/handoff/browser-operation-delegation/review-ref-click-architect-r2.md`。
- 照らした物: `docs/handoff/browser-operation-delegation/hooks/chrome_op_guard.py`・`hooks/chrome_common.py`・`hooks/chrome_op_record.py`・`hooks/tiers.json`・`scripts/dev/chrome-guard-tests.py`・`docs/handoff/browser-operation-delegation/po-apply-chrome-guard.sh`・`frontend/src/components/NoticeBell.tsx`。
- 読むだけ。Chrome の道具の実物の返事は見ていない（実測は probe-read-page-format.md の記載だけを根拠にした）。

## 1. 2回目の指摘が塞がったか（見る点1）

| # | ○/× | 根拠 |
|---|---|---|
| H1 | ○（残りは新 M1） | (a) 覚えるのは鍵が `{tabId, filter}`（と `max_chars`）で `filter == "interactive"` の単独の `read_page` だけ（design-ref-click.md:84・card-ref-click.md:26）。T-B12 に filter 無し・`ref_id`・`depth` が入った（card-ref-click.md:46）。(b) 手元の試しの画面で実測した（probe-read-page-format.md:22〜:52）。§8 手順4 に取り付け前の測り直しと「変わっていれば取り付けない」がある（design-ref-click.md:120）。(c) R-B14 は実測を根拠とする書き方に直った（design-ref-click.md:37）。ただし実測は名前の中の LF だけで、他の改行の文字は測っていない（新 M1）。 |
| M1 | ○ | 推しの (i) を選んだ。読む道具は止めず、捨て損ねは印 `chrome-refs-stale` と条件3(e)（design-ref-click.md:58・:70、card-ref-click.md:19・:23）。理由の名は `refs_clear` の `ok`／`marked`／`failed` の1つにそろった（design-ref-click.md:70・card-ref-click.md:23）。T-B26（card-ref-click.md:60）。捕まえる例外の種類が狭い点は新 L1。 |
| M2 | ○ | 条件3(d)「タブの確かめの時刻が覚えの時刻より後」（design-ref-click.md:58・card-ref-click.md:21）。時刻は `now_ts` 引数で `now.timestamp()` にそろえる（card-ref-click.md:17）。T-B25（card-ref-click.md:59）。§7-3 の文も直った（design-ref-click.md:108）。 |
| M3 | ○ | `epoch()` は list を返し、比べは list どうし（card-ref-click.md:13）。 |
| L1 | ○ | T-B24（card-ref-click.md:58）。`ref_id` つきは T-B12 で「覚えない」（card-ref-click.md:46）。 |
| L2 | ○ | `[0-9]` と、`ref_` を含めた文字のまま数える（design-ref-click.md:85）。 |
| L3 | ○ | `set_refs` で期限切れの `refs_pending` も消す（design-ref-click.md:89・card-ref-click.md:18）。 |
| L4 | ○ | 「`hosts` に足すときは ADR-1085 の例外2の文も同じ PR で直す」（design-ref-click.md:80）。 |

8件すべて ○。

## 2. 指摘（第3版）

High は無い。

### Medium

| # | 場所 | 事実 | 直し方（実装で当てる） |
|---|---|---|---|
| M1 | design-ref-click.md:86（「行に分け」）・:37（R-B14）・probe-read-page-format.md:9〜:13・:47 | 実測で試した名前の中の改行は LF（中身の文字と aria-label）だけ（probe:9〜:13・:47）。設計とカードは「行に分け」と書くだけで、分け方を決めていない。Python の `str.splitlines()` は LF のほか CR・U+000B・U+000C・U+001C〜U+001E・U+0085・U+2028・U+2029 でも分ける。名前の中にそれらの文字が逃がされずに残る場合（未確認）、`splitlines()` で分けると名前の途中が行の頭になり、`x<U+2028>button "お知らせ" [ref_98]<U+2028>y` の真ん中が独立した1行になる。その行は `\` を含まず、`[ref_` も1回だけなので、R-B14 の2つの印（design-ref-click.md:88）では落ちない。条件4は、`ref_98` を持つ本物の要素が interactive の返事に出ないとき（例: 先の全体読みで番号が付いた、押せると見えない要素）に1回と数えて通す | (1) 行の分け方を `text.split("\n")` だけと書く（`splitlines()` は使わない）。(2) 返事の全部の文字に CR・U+000B・U+000C・U+001C〜U+001E・U+0085・U+2028・U+2029 のどれかがあれば、その返事では1件も覚えない、を §5「覚え方」の「1件も覚えない」の項に足す。(3) 試験 T-B29: 名前の中に U+2028 で偽の行を作った返事 → 覚えない（`splitlines` で分けた作りなら落ちる形）。(4) §8 手順4 の測り直しの試しの画面に、U+2028 と CR を名前に入れたボタンを足す |
| M2 | design-ref-click.md:71・card-ref-click.md:24・:26 | `refs_pending` の鍵は `"<sid>:<tabId>"` で、呼び出しごとに分かれていない。同じタブへ `read_page` が2つ並んで走ると、2つ目の PreToolUse が1つ目の値を上書きする。並びの例: 読む1の前 → 同じタブへ `navigate` の前（`mark_unknown`。epoch が進み、タブは不明）→ 読む2の前（epoch がさらに進み、`refs_pending` を上書き）→ `tabs_context_mcp` の後（新しい住所で確かめ済み）→ 読む1の後。読む1の後は、上書きされた `refs_pending` が今の epoch と同じで、タブも確かめ済みなので、開き直す前のページの名前と番号が新しい住所で覚えられる（card:26 の決まりどおりに作るとこうなる）。読む2が新しいページで番号を振り直す（R-B4・design-ref-click.md:27）と、覚えた名前と押される要素が食い違う。道具の呼び出しが並んで走るかは未確認（審査1回目 M1 と同じ前提） | (1) 見張りが `read_page` の前で `refs_pending` を書くとき、同じ鍵に期限内の値が既にあれば、その鍵を「使えない」印（例 `{"epoch": null, "ts": …}`）にする。記録係は `epoch` が list でなければ覚えず、鍵も消す（2つとも覚えない側に倒れる）。(2) 試験 T-B30: 同じタブへ `read_page` の前を2回流してから、後を1つ目・2つ目の順に流す → どちらも覚えない。(3) 呼び出しごとの識別子（hook の入力の `tool_use_id`）が前と後の両方に来ることを確かめられれば、鍵をそれにしてもよい（来るかは未確認。確かめずに使わない） |

### Low

| # | 場所 | 事実 | 直し方（実装で当てる） |
|---|---|---|---|
| L1 | card-ref-click.md:11・:23、`hooks/chrome_op_guard.py:110`〜`:113`、design-ref-click.md:39（R-B16） | 捨てるときに捕まえる例外は `LockTimeout`・`OSError`・`ValueError` だけ（card:23）。`_load()` で直すのは `refs`・`refs_pending`・`epochs` が dict でないときだけ（card:11）で、中の値の形（例 `epochs` の値が文字列・`refs` の項目が list）は直さない。`bump` の `+1` 等で `TypeError`・`AttributeError` が出ると、`decide()` の広い except（chrome_op_guard.py:112〜:113）で exit 2 になり、読む道具が止まる（R-B16 の「読む道具は止めない」と食い違う） | 捨てる段は `except Exception` で捕まえて印へ進む。`_load()` で `epochs` の値が bool でない int でない鍵を捨てる。T-B22 に `epochs` の値が文字列の場合の `find` を足す（道具は通る） |
| L2 | card-ref-click.md:27 | 試験の流し方の説明は「`read_page` の返事は `recmod.record(...)` で流す」だけ。`refs_pending` は見張りの `read_page` の前でしか書かれない（card:24）ので、前を流さずに後だけ流すと何も覚えず、T-B1 が理由の分かりにくい形で落ちる。条件3(d)・(e) は「より後」「より前」の厳しい比べなので、偽の時刻を同じ値で流しても落ちる（今の `call()` は既定 70 秒・`ctx_reply()` は既定 71 秒・`scripts/dev/chrome-guard-tests.py:133`・`:139`） | カードに順と時刻を書く: 確かめ（`ctx_reply`）→ 見張りに `read_page`（`call`）→ 記録係に `read_page` の返事 → 確かめ（`ctx_reply`）→ 押す（`call`）。時刻はこの順に1秒ずつ進める |
| L3 | card-ref-click.md:19、`hooks/chrome_common.py:27`・`:288`、`hooks/chrome_op_guard.py:232` | 印の置き場を「`consent_home` の下」と書く。`consent_home` は同意の判定に渡す引数（chrome_op_guard.py:232）で、本番では None。状態ファイルは `logs_dir(h)`（chrome_common.py:27・:288）で、試験は `HOME` を偽の場所にして同じ所を使う | 「`logs_dir()`（`State` と同じ場所）の下」と書く |
| L4 | design-ref-click.md:85・card-ref-click.md:26 | 「text の塊を全部つないだ文」のつなぎ方（区切りの文字）を決めていない。区切り無しでつなぐと、前の塊の終わりと次の塊の頭が1行になる（落ちる側だが、作る人で結果が変わる） | `"\n".join(response_chunks(resp))` と書く |
| L5 | card-ref-click.md:24 | `refs_pending` を書くのが `bump` と同じロックの中かを書いていない。別のロックで書くと、その間に押す操作の `mark_unknown` が入り、押した後の epoch が `refs_pending` に残りうる | 「`bump` と同じ `with cm.State() as st:` の中で書く」と書く |
| L6 | card-ref-click.md:66〜:69、`frontend/src/components/NoticeBell.tsx:153`〜`:158`・`:178` | 押した時のサーバーへの書き込みを調べる対象は「閉じる」「前のページ」「次のページ」だけ。「ユーザーメニューを開く」「一覧に戻る」とタブの `onChange` は調べる対象に無い。「お知らせ」は開くと `load()` で読むだけ（NoticeBell.tsx:153〜:158）で、既読の `api.post` は一覧の行を押したとき（:178）だけ、と読めた | 調べる対象に「ユーザーメニューを開く」「一覧に戻る」と、`Tabs.tsx` の使い手と `FedexEtdSetupGuide.tsx` のタブの `onChange` を足す。書き込みがあれば一覧から外して審査記録に書く |

## 3. 見る点ごとのまとめ

1. 2回目の指摘: 8件すべて ○（§1 の表）。
2. 第3版の新しい決まり:
   - 覚えるのは鍵 `{tabId, filter, max_chars}` の interactive の読みだけ: 一部読み・`depth` つき・全体読みが外れ、2回目 H1 (1) の道は塞がった。
   - 行に `[ref_` が2回の行と `\` を含む行を落とす: 実測の LF の形（b3・b4・b6）は、b6 を含めて落ちる（probe:27・:28・:34 を design-ref-click.md:86 の型に当てると、b3・b4 は型に合わず、b6 は名前 `a\\` で `\` を含み `[ref_` が2回）。T-B27 もある。LF 以外の改行の文字の扱いだけが残る（M1）。
   - 読む道具は止めず、印 `chrome-refs-stale` と条件3(e): 今の「読む道具は状態の不調で止めない」（chrome_op_guard.py:194）を保つ。印は覚えより後に書かれた物だけを使えなくするので、捨て損ねの後に読み直して確かめ直せば通る（安全側の作り）。例外の種類の漏れは L1。
   - 条件3(d) 読む→確かめ直し→押す: 読む前後の道具を通らない切り替えは (a) で落ちる。確かめ直しの後・押す前の手の切り替えは §7-3 に残る部分として書いてある（design-ref-click.md:108）。
   - 時刻を `now_ts` にそろえる: 今の状態ファイルの `ts` を読むのは見張りと記録係だけ（`chrome-tab-state` を名前で使うのは chrome_common.py の他に試験の :615 と見張りの文 :245 だけ）で、他を壊さない。
   - 今の見張り: `ref_allow` は `if tier == 2:` の中の `verified_local` の後に入り（card:22）、通した押す操作も `if affecting:` の `mark_unknown`（chrome_op_guard.py:239〜:242）を通る。区分3・batch・秘密の形の止め（:151〜:187）はその前で、変わらない。`agent_id` の止め（:218〜:220）は区分1では通らないが、条件0で塞いである（design-ref-click.md:55）。
   - 一覧の外を「1」なしで通す道: LF 以外の改行の文字で行を作る道（M1）と、並んだ `read_page` の `refs_pending` の上書き（M2）の2つが、条件つきで残る。どちらも前提（逃がされない文字・並んだ呼び出し）が未確認で、直し方は小さいので Medium とした。
3. カードと試験だけで作れるか: 触るファイル・関数・入れる場所・置き場・例外の扱いは決まっている。迷う所は、試験の順と時刻（L2）、印の置き場（L3）、つなぎ方（L4）、ロックの範囲（L5）。M1・M2 の試験 T-B29・T-B30 を足す。
4. ADR 例外2と §5: 食い違いは無い。ADR-1085:17 の「安全な一覧の名前・タブ・住所」「止める語を含まず」「直前の読み取りで名前を確かめた ref の左押し」「サブエージェントは使えない」は、§5 の条件5・6・3・4・0 と対応する。§5 の https・60秒・確かめ直しの順（3(d)）は ADR の文より厳しい側で、食い違いにならない。ADR:17 の「evaluator は区分1だけ」は、`ref_allow` が区分1に下げる操作でも、同じ行の例外2の「サブエージェントは使えない」が先に効く。

## 4. 実装で当てること（APPROVE の条件）

- M1 (1)〜(4)・M2 (1)〜(2) を実装と試験に入れる（T-B29・T-B30 を足し、試験は T-B1〜T-B30）。
- L1〜L6 をカードの書き足しとして実装で当てる。L6 で一覧から外す語が出れば、`impl-ref-click-audit.md` に書き、取り付けの前に PO に見せる一覧へ反映する。

## 5. 未解決事項

- 【未確認】名前の中の CR・U+2028・U+0085 等が `read_page` の返事でどう書かれるか（M1。§8 手順4 の測り直しで測る）。
- 【未確認】Claude in Chrome の道具の呼び出しが並んで走るか、hook の入力に `tool_use_id` が前と後の両方で来るか（M2）。
- 【未確認】PO が手で読み込み直した後に古い ref を押したときの拡張の返事（R-B10 は AI の `navigate` だけ。T20B で測る・design-ref-click.md:108）。
- 【未確認】`read_page` の返事が PostToolUse に届く形（R-B6。T20B）。
- ADR-1085 は Draft のまま（`docs/adr/ADR-1085-browser-operation-delegation.md:5`）。例外2の文は Opus が書いた。AGENTS.md の「ADR 起案は PO」に照らし、文の承認は PO の手続き。
- 安全な一覧の初版は PO に見せてから取り付ける（design-ref-click.md:73・:120）。この審査は一覧の中身の承認ではない。
