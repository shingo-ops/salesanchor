# 審査2回目: ボタンの名前で通す（ADR-1085 便B）第2版 — 設計の審査役（architect）

判定: **REVISE**（High 1件・Medium 3件・Low 4件）

- 審査した物: `docs/handoff/browser-operation-delegation/design-ref-click.md`（第2版・全文）・`docs/handoff/browser-operation-delegation/card-ref-click.md`（第2版・全文）・`docs/adr/ADR-1085-browser-operation-delegation.md:17`（決定1 部屋 P の例外2）。枝 `release/chrome-ref-click-allow`（e5913145f を含む先頭）。
- 1回目の指摘: `docs/handoff/browser-operation-delegation/review-ref-click-architect.md`。
- 照らした物: `docs/handoff/browser-operation-delegation/hooks/chrome_op_guard.py`・`hooks/chrome_common.py`・`hooks/chrome_op_record.py`・`hooks/tiers.json`・`scripts/dev/chrome-guard-tests.py`・`docs/handoff/browser-operation-delegation/po-apply-chrome-guard.sh`・`docs/handoff/browser-operation-delegation/po_chrome_settings.py`・`docs/handoff/browser-operation-delegation/design.md`・`.github/workflows/agent-hooks-test.yml`。
- 読むだけ。Chrome の道具の実物の返事は見ていない。

## 1. 1回目の指摘が塞がったか（見る点1）

| # | ○/× | 根拠 |
|---|---|---|
| H1 | × | (a) 全部の文字で数える（design-ref-click.md:57・:83）、(b) `\` を落とす（:86）、(c) 400 超は全部落とす（:85）、(e) 試験 T-B11・T-B12・T-B23（card-ref-click.md:42・:43・:54）は入った。ただし design-ref-click.md:82 が「`ref_id` つきの一部読みも可」とし、R-B14（:37）の「書き方に依らず安全側」が成り立たない（下の新 H1）。 |
| H2 | ○（一部は新 M2 へ） | 読む道具でも捨てる（:67）・`find` を捨てる側（:34・:67）・max_age 60（:56）・R-B10 の実測（:33）・§7-3（:106）は入った。1回目の直し方 (c)「確かめが読む前後のどこか」の順の決まりは入っておらず、住所の比べは古い確かめどうしのまま（新 M2）。手で読み込み直した場合の実測は無く、R-B10 は AI の `navigate` だけ。 |
| H3 | ○ | 条件0（design-ref-click.md:53）・T-B20（card-ref-click.md:51）・ADR の例外2（ADR-1085:17）・§8 手順1（design-ref-click.md:115）。 |
| H4 | ○ | 試験は `scripts/dev/chrome-guard-tests.py`（card-ref-click.md:24）。CI は `.github/workflows/agent-hooks-test.yml:18`・`:179`、取り付けは `po-apply-chrome-guard.sh:17`・`:73` で同じファイルを流す。 |
| M1 | ○ | epoch と `refs_pending`（design-ref-click.md:56・:69、card-ref-click.md:12〜:14・:21・:23）、T-B21（card:52）。値の形は新 M3。 |
| M2 | ○ | K1 と §8-5 に「未読0件のとき」（design-ref-click.md:15・:119）、R-B8（:31）。 |
| M3 | ○ | タブは `ref_name_len`・`ref_deny_checked` だけ（:89）、K5 のタブの数え方（:19）、FedexEtdSetupGuide も数える（:74・card:60）。 |
| M4 | ○ | (1) 上の段 `refs`（design:43・card:11）、(2) 鍵の部分集合（design:54）、(3) `^ref_[0-9]+$` と tabId（:54）、(4) 入れる場所（card:19）、(5) 例外にしない（design:51・card:18・T-B22）、(6) `now.timestamp()`（design:87）。 |
| M5 | × | T-B15〜T-B19・T-B22 は入った。1回目に挙げた「`tabId` 無し」と「`ref_id` つきの一部読みで覚えが置き換わること」の2件の試験が T-B1〜T-B23 に無い（新 L1）。 |
| L1 | ○ | design-ref-click.md:88、T-B14（card:45）。 |
| L2 | ○ | design-ref-click.md:87、card:14。 |
| L3 | ○ | design-ref-click.md:62、T-B16（card:47）。 |
| L4 | ○ | design-ref-click.md:109（§7-6）。 |

## 2. 指摘（第2版）

### High

| # | 場所 | 事実 | 直し方 |
|---|---|---|---|
| H1 | design-ref-click.md:82（「`ref_id` つきの一部読みも可」）・:37（R-B14）・:57（条件4）・:84 | 条件4「番号が返事の全部の文字でちょうど1回」が偽の行を落とせるのは、**その番号を持つ本物の要素が同じ返事に必ず出る**ときだけ。(1) `ref_id` つきの一部読みは木の一部しか返さないので、外にある本物の `ref_N` は返事に出ない。名前の中に作った偽の行 `button "お知らせ" [ref_N]` が1回だけ出て覚えられ、押すと外にある本物の ref_N が押される。(2) `filter: interactive` は押せる部品以外を出さない（R-B2・:25）。R-B3（:26）のとおり番号はページの中で残り、全体読みや `find` が先に振った番号の要素は interactive の返事に出ないことがある。(3) 名前の中の改行・`"` が逃がし文字で書かれるかは【未確認】のまま（:37）。R-B14 の「書き方に依らず安全側」は (1)(2) のため成り立たない。入力の `depth` 等の他の鍵の扱いも書いていない | (a) 覚えるのは `read_page` の入力の鍵が `{tabId, filter}` だけで `filter == "interactive"` のときに限る（`ref_id`・`depth` 等があれば覚えない）。design:82 と card:23 を直し、T-B12 に `ref_id` つき・`depth` つきを足す。(b) §8 の手順4（取り付け）の前に、手元の開発用の住所（`tiers.json` の `local_exception`）に名前へ `"` と改行を入れたボタンを置いた試しの画面で `read_page` の返事の書き方を実測し、R-B14 を【事実】にする段を足す。逃がされず生で出るなら便Bは取り付けない（または (2) の残りを §7 に書いて PO に見せる）。(c) R-B14 の「書き方に依らず安全側」の文を、(a)(b) を条件とする書き方に直す |

### Medium

| # | 場所 | 事実 | 直し方 |
|---|---|---|---|
| M1 | design-ref-click.md:68・card-ref-click.md:20、`hooks/chrome_op_guard.py:194`・`design.md:88`・design-ref-click.md:20（K6） | 今の見張りは区分1の読む道具で状態ファイルに触らない（chrome_op_guard.py:194 の注「読む道具は状態の不調で止めない」・design.md:88「区分3の止めと読む道具は止めない」）。第2版は `keep_tools` 以外の全部の道具（`read_page`・`find`・`get_page_text`・`scroll`・`hover`・`tabs_create_mcp` 等・tiers.json:4・:8）でロックを取り、取れない・書けないと止める。状態ファイルの JSON が壊れると `_load()` が例外を上げる（chrome_common.py:340〜:346）ので、壊れている間は読む道具が全部止まり、AI が自分で直す道を失う。この変更は便1の決まりの書き換えだが、design.md・見張りの注・K6（読む道具の block を0と数える）に当てていない。止めた理由の名も design は `lock_timeout`（:68）、カードは `refs_clear_failed`（card:20）で食い違う | 次のどちらかに決めて書く。(i) 読む道具は止めない: 捨てられなかったときは道具を通し、ロックの要らない印（例 `~/.claude/logs/chrome-refs-stale` を作るだけ）を残す。`ref_allow_check` はその印の時刻が覚えの `ts` 以後なら満たさない。(ii) 止める: design.md:88 の文と chrome_op_guard.py:194 の注を直し、K6 の数えから `refs_clear_failed` を分けて数える、と §2 に書く。理由の名はどちらでも1つにそろえる（推し: (i)。便1の決まりを壊さない） |
| M2 | design-ref-click.md:56（条件3(a)）・:106（§7-3）、`hooks/chrome_common.py:370`〜:371 | 条件3(a) の「今の確かめ済みの住所」は、AI が最後に呼んだ `tabs_context_mcp` の値で、道具を通らない画面の切り替え（PO の手の操作・時間やログイン切れでの移り）があっても変わらない。その後に AI が `read_page` を呼ぶと、新しいページの番号と名前が、古い住所（例 app.salesanchor.jp）のまま覚えられ、条件2（ホスト）・3(a) を通る。§7-3 の「住所が変われば確かめ直しで食い違って止まる」は、読む後に確かめ直す決まりが無いので機械では守られない | 条件3に (d) を足す: タブの確かめ（`set_verified`）の時刻が覚えの時刻より後（順は `read_page` → `tabs_context_mcp` → 押す）。`tabs_context_mcp` は `keep_tools` なので覚えは消えない。時刻は両方 `now.timestamp()` にそろえる（今の `set_verified`・`mark_unknown` は `time.time()`・chrome_common.py:362・:371 で、試験の偽の時刻と比べられない）。試験を足す（読んだ後に確かめ直さず押す → 同意へ）。§7-3 の文を直す |
| M3 | card-ref-click.md:13・:21・:23、design-ref-click.md:56（条件3(c)） | `epoch()` は「値の組」を返すとあり、カード:21 はそれをそのまま `refs_pending` に入れる。状態は JSON で書き戻す（chrome_common.py:325）ので、読み直すと組は list になり、Python では `[1, 0] == (1, 0)` は偽。そのまま作ると `refs_pending` と `set_refs` の比べ・条件3(c) が毎回外れ、T-B1 が落ちて理由が分かりにくい（止まる側なので安全だが、実装役が迷う） | カードに「`epoch()` は `[tab の数, セッション全体の数]` の list を返す。比べは list どうし」と書く |

### Low

| # | 場所 | 事実 | 直し方 |
|---|---|---|---|
| L1 | card-ref-click.md:30〜:54 | 1回目 M5 の「`tabId` 無しの押す操作」「`ref_id` つきの一部読みで覚えが置き換わる」の試験が無い（後者は新 H1 の直し方で「覚えない」の試験に変わる） | T-B24「`tabId` 無しで ref だけの left_click → 同意へ」を足す。後者は H1 (a) の T-B12 に入れる |
| L2 | design-ref-click.md:84（`\d`） | Python の `re` の `\d` は全角の数字（例「７」）にも当たる。番号の鍵を文字のまま扱えば押す側の `^ref_[0-9]+$`（:54）と食い違って止まる側だが、実装役が `int()` で番号にそろえると全角と半角が同じ番号になり、「全部の文字で1回」の数えがずれる | :83・:84 の型を `[0-9]` に直し、番号は文字のまま（`ref_` を含めた文字列）で数えて覚える、と書く |
| L3 | card-ref-click.md:21・:23 | `refs_pending` を消すのは記録係が使ったときだけ。`read_page` が失敗して PostToolUse に来ない場合などに残り続ける | `set_refs` で古い覚えを消すときに、`ts` が `max_age_sec` を過ぎた `refs_pending` も消す |
| L4 | design-ref-click.md:78・ADR-1085:17 | ADR の例外2は「本番の自社アプリ（app.salesanchor.jp）」に限る。設計は「一覧を増やすのは tiers.json を変える PR だけ」とし、`ref_allow.hosts` を増やす場合の ADR の扱いが書いていない | :78 に「`hosts` に足すときは ADR-1085 の例外2も直す」と書く |

## 3. 見る点ごとのまとめ

1. 1回目の指摘: 13件のうち 11件 ○、H1・M5 が ×（上の表）。
2. 新しい決まり: 「1」なしで一覧の外を通す道として、一部読み・interactive に出ない要素への偽の行（H1）と、道具を通らない切り替えの後の古い住所（M2）が残る。読む道具で覚えを捨てる決まりは、今の「読む道具は止めない」を壊す（M1）。`keep_tools` は残す側を並べる形で、足りない道具は捨てる側に倒れる（安全側）。`tab_unverified`・同意の道は、入れる場所（card:19）が `verified_local` の後・`unsure` の前で、`ref_allow` の押す操作も `mark_unknown` を通る（chrome_op_guard.py:239〜:242）ので壊れない。
3. カードだけで作れるか: 入れる場所・関数・置き場は決まっている。迷う所は epoch の形（M3）と止めた理由の名（M1）。試験の漏れは L1。
4. ADR の例外2と §5: 食い違いは無い（ホスト・一覧・止める語・直前の読み・サブエージェント不可が対応）。`hosts` を増やすときの扱いだけ足りない（L4）。

## 4. 未解決事項

- 【未確認】`read_page` の返事で名前の中の改行・`"` がどう書かれるか（H1 (b) で手元の試しの画面で測る）。
- 【未確認】interactive の返事に出ない要素の番号が、先の全体読み・`find` の後に残るか（H1 (2)）。
- 【未確認】PO が手で読み込み直した後に古い ref を押したときの拡張の返事（R-B10 は AI の `navigate` だけ）。
- 【未確認】`read_page` の返事が PostToolUse に届く形（T20B のまま）。
- ADR-1085 の例外2の文は Opus が書いた（design-ref-click.md:115・card:25）。AGENTS.md の「ADR 起案は PO」に照らし、文の承認は PO の手続き。
