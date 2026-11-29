# 審査: ボタンの名前で通す（ADR-1085 便B）— 設計の審査役（architect）

判定: **REVISE**（High 4件）

- 審査した物: `docs/handoff/browser-operation-delegation/design-ref-click.md`・`docs/handoff/browser-operation-delegation/card-ref-click.md`（全文・枝 `release/chrome-ref-click-allow` の 5cd6bf127）
- 照らした物: `design.md` §4・§5・§7、`hooks/chrome_op_guard.py`・`hooks/chrome_common.py`・`hooks/chrome_op_record.py`・`hooks/tiers.json`・`po-apply-chrome-guard.sh`・`po_chrome_settings.py`・`docs/adr/ADR-1085-browser-operation-delegation.md`・`frontend/src/components/Tabs.tsx`・`frontend/src/locales/ja.json`、ほかに `scripts/dev/chrome-guard-tests.py`・`.github/workflows/agent-hooks-test.yml`・`scripts/dev/consent-audit.py`
- 審査は読むだけ。Chrome の道具の実物の返事は見ていない（下の【未確認】はそのため）。

## 指摘

### High

| # | 場所 | 事実 | 直し方 |
|---|---|---|---|
| H1 | design-ref-click.md:52（§5-4）・:70（覚え方）・card-ref-click.md:27（T-B12） | 「ちょうど1回」は**拾った行の中だけ**で数える決まり。行の形に合わない行（例 `generic "削除" [ref_7]`・`textbox ...`・全体読みの文の行）に出る ref は数えない。名前に改行や `"` が入ったまま返事に出ると、その名前の中に `button "閉じる" [ref_7]` の形の行や `" [ref_9]` の並びを作れる（お客さんが入れた文がボタンや文の名前になる画面がある: design-ref-click.md:89）。本物の ref_7 が拾わない形の行なら、偽の行だけが1回出て通る。返事で名前の改行・`"` がどう書かれるか（逃がし文字の有無）は【未確認】。T-B12 は「その行を覚えない」だけを見て、偽の行が別の行として出る場合を見ない。最大 400 件（:91）で切ると、切った先の重なりも見えない | (a) 数えるのは返事の**全部の塊の全部の文字**に出る `ref_<数>` の回数にする（拾った行に限らない）。2回以上なら、その ref は覚えない。(b) 拾った名前に `\` があれば覚えない。(c) 拾う行が 400 を超える返事は全部覚えない（切らない）。(d) `filter: interactive` の呼び出しの返事だけを使う（全体読みは使わない）。(e) 試験を足す: 名前の中に偽の行を作った返事（本物の ref は拾わない形の行）→ 同意へ。`\"` を含む名前 → 覚えない。401 行 → 覚えない |
| H2 | design-ref-click.md:50（§5-3）・:19（K4）・card-ref-click.md:22〜:24（T-B7〜T-B9） | 覚えを捨てるのは、見張りを通る**AI 自身の**ページに効く操作のときだけ（`chrome_common.py:358`〜`:368` の `mark_unknown` を呼ぶのは `chrome_op_guard.py:239`〜`:242` と `chrome_op_record.py:73`〜`:74`）。道具を通らない画面の切り替え（PO が同じ Chrome で手で押す・読み込み直し・時間で移る・ログイン切れで移る・前に押した操作の遅れた移動）では、タブの「確かめ済み」と覚えがそのまま残る。§5-3 の「覚えたときの住所＝今の確かめ済みの住所」は、`tabs_context_mcp` を呼び直さない限り同じ値どうしを比べるだけで、守りにならない。R-B4（design-ref-click.md:27）のとおり開き直すと番号は ref_1 から振り直す。design.md の §5 にも「読み込みの途中で url が古いまま返るかは【未確認】」とある。`find` は区分1で記録係も読まないが、開き直しの後に `find` を呼ぶと新しいページに番号が振られる（R-B3 は同じページの中の事実だけ）。K4 の試験は AI の操作の後の3つだけ | (a) T20B に足す: 手で読み込み直した後、読み直さずに古い ref を押すと、拡張が失敗を返すか通ってしまうかを確かめて記録する（通ってしまうなら便Bは止める）。(b) 記録係: そのタブの `find` の返事が来たら refs を捨てる。(c) `mark_unknown` に「最後にページに効いた時刻」を残し、`set_refs` はタブの確かめ（`set_verified`）の時刻より後で、かつその確かめが最後のページに効く操作から2秒以上後のときだけ覚える（順は 操作→待つ→`tabs_context_mcp`→`read_page`→押す）。(d) `max_age_sec` を短くする（例 30）。(e) §7 に「道具を通らない画面の切り替え」の残る部分を足し、PO に見せる |
| H3 | design-ref-click.md:39・:95〜:101（計画）・`docs/adr/ADR-1085-browser-operation-delegation.md:17`・:19 | ADR-1085 の決定は「部屋 P: 読む以外の操作は1操作ずつ同意票＋PO の『1』の後だけ…例外として、自社アプリの試しの画面（手元の開発用の住所だけ）」。便B は本番 app.salesanchor.jp の押す操作を区分1にするため、ADR の文と食い違う。AGENTS.md は ADR を優先する決まり。計画に ADR を直す段が無い。あわせて ADR:19 は「evaluator は区分1だけ」。`ref_allow` は区分1に下げるので、今の `agent_id` の止め（`chrome_op_guard.py:218`〜`:220`、区分2の中だけ）を通らず、サブエージェントが本番の押す操作をできるようになる。設計に扱いの記述が無い | (a) §8 の取り付け（手順3）の前に、ADR-1085 の決定1の部屋 P の行へ「例外2: 本番の自社アプリで、tiers.json `ref_allow` の決まりに合う ref の左押し（PO 2026-11-29「1」・design-ref-click.md）」を足す段を入れる（ADR の起案は PO の手続き）。(b) `agent_id` があれば `ref_allow` を使わない、を §5 の条件0として明記し、試験を足す（agent_id ありの「お知らせ」→ 止まる） |
| H4 | card-ref-click.md:11・:30、`.github/workflows/agent-hooks-test.yml:179`・`po-apply-chrome-guard.sh:17`・:72 | 新しい試験の置き場 `hooks/test_ref_click.py` は、CI（`agent-hooks-test.yml:179` は `scripts/dev/chrome-guard-tests.py` だけを流す）でも取り付けの台本（`po-apply-chrome-guard.sh:17` の `TEST`、:72 で流す）でも流れない。K2（必ず止まる）の守りが、取り付けの前と後の変更で検査されない | T-B1〜T-B14 を `scripts/dev/chrome-guard-tests.py` の中に `T-B<n>` として足す（出力の形 `PASS`/`FAIL`/`DONE` は今のまま）。カードの「触るファイル」の `hooks/test_ref_click.py` をこれに置き換える。CI の対象の道（`agent-hooks-test.yml:17`〜:18）は既に入っている |

### Medium

| # | 場所 | 事実 | 直し方 |
|---|---|---|---|
| M1 | card-ref-click.md:9・design-ref-click.md:69 | 記録係は PostToolUse で覚える。`read_page` の呼び出し中に同じタブへ押す操作が入ると（道具の呼び出しが並んで走るかは【未確認】）、押した時の `mark_unknown` の**後**に、押す前のページの覚えが書かれる。その後 `tabs_context_mcp` で確かめ直すと、古い覚えで通る | `mark_unknown` でタブごとの数（epoch）を1つ進める。見張りは `read_page` の PreToolUse でその数を状態に残し（失敗しても止めない・残せなければ覚えない）、記録係は数が変わっていなければだけ `set_refs` する。試験を足す |
| M2 | design-ref-click.md:15（K1）・:100（T20B）、`frontend/src/components/NoticeBell.tsx:189`・:284、`ja.json:6477` | 「お知らせ」のボタンの名前（`aria-label`）は未読があると `お知らせ（未読 N 件）`（`notices.bellLabelUnread`）になり、完全一致に当たらない。本番の K1 の確かめ（T20B）が、未読の有無で落ちる | T20B は未読 0 件のときに行う、と手順に書く。または未読つきの名前も一覧に入れるかを PO が決める（数の部分の型は一覧の外で増やさない） |
| M3 | design-ref-click.md:54・:89、`frontend/src/pages/integrations/FedexEtdSetupGuide.tsx:107`・`frontend/src/pages/super-admin/components/ProductMasterPanel.tsx:110`・`frontend/src/pages/buyback-prices/BuybackByProductPage.tsx:101` | 見張りは「金型 Tabs の tab」か見分けられない（返事は役割だけ）。`role="tab"` は Tabs.tsx:83 のほかに FedexEtdSetupGuide.tsx:107 にもある。タブの名前はデータからも作る（作品名 `workLabel`・買取の区分名 `categoryNames[key] ?? key`）。`key` が外のサイト由来の文かは【未確認】。タブを押した時の `onChange` は16か所の使い手のうち見た物は画面の中の切り替えだけ（下の表）。押した後に `ref_name` を記録に残す決まり（:73）は、タブではお客さんやデータの文をそのまま jsonl に書くことになり、:72 の「名前は書かない」と食い違う。K5（:19）は `ref_name` を一覧と照らすが、タブの名前は一覧に無いので数え方が決まらない | タブは記録に `ref_role=tab` と名前の長さだけを残す。K5 の数え方に「役割 tab は止める語を含まないことだけ確かめる」と書く。`allow_tab_role` の判断に使う「Tabs の使い手の数え」は16か所＋FedexEtdSetupGuide を対象にする（カード:34 を直す） |
| M4 | card-ref-click.md:8・:10 | カードだけでは決まらない所がある。(1) 置き場: タブの項目の中に置くと `set_verified`（`chrome_common.py:370`〜:371）と `mark_unknown` が項目を丸ごと書き換えて消える。上の段の `refs` か決めていない。(2) 条件1は「無い物」を並べる形で、`repeat`・`scroll_parameters` 等の他の鍵を通す。(3) `ref` の形（`^ref_\d+$`）と `tabId` が無いとき（`tab_id_of` が None・`chrome_op_guard.py:34`〜:37）の扱いが無い。(4) 入れる場所が「区分2の判定の前」だけで、ロック（:196）・`tab_unverified`（:211）・batch の枝（:151）との前後が決まらない。(5) refs の形が壊れていると例外 → `decide` が exit 2（:112〜:113）になり、同意の道まで止まる。(6) 時刻の単位（今の状態は `time.time()` の数・見張りは `now` の日時） | カードに書く: (1) 状態の上の段 `refs: {"<sid>:<tabId>": {...}}`。`_load`（:339〜）で dict でなければ `{}` にする。(2) 条件1は入力の鍵が `{action, ref, tabId, action_summary}` の部分集合のときだけ。(3) `ref` は `^ref_[0-9]+$`、`tabId` が None なら使わない。(4) batch でない枝の `if tier == 2:` の `with cm.State()` の中、`verified_local` の判定の直後・`unsure` の前。(5) refs の中身が形に合わなければ「覚え無し」として同意の道へ進む（例外にしない）。試験を足す。(6) 状態には `now.timestamp()` を入れる |
| M5 | card-ref-click.md:16〜:30 | K1〜K4 の判定に足りない試験: 止める語を含むタブ（例「削除済み」）と、全角・空白の入った止める語（例「削 除」）。`ref_allow` で通した押す操作の後、読み直す前の次の押す操作が止まること（`mark_unknown` で覚えが消える）。確かめ直しで住所が変わった後の古い覚え。`tabId` 無し。refs が壊れた状態ファイル。`ref_id` つきの一部読みで覚えが置き換わること | 上の6件を T-B15〜T-B20 として足す |

### Low

| # | 場所 | 事実 | 直し方 |
|---|---|---|---|
| L1 | card-ref-click.md:9、`scripts/dev/consent-audit.py:2050` | 週次点検の G4 は `decision` のある行を数える。`ref_map` の行に `decision` を付けると数がずれる | カードに「`ref_map` の行には `decision` を付けない」と書く |
| L2 | design-ref-click.md:91 | 「セッションが変われば使わない」が、消さないので状態ファイルが増え続ける | `set_refs` のときに `max_age_sec` を過ぎた覚えを全部消す |
| L3 | design-ref-click.md:56・:63 | 「含む」の比べ方（NFKC・空白・幅0の文字）が決まっていない。一覧のボタンは完全一致なので外れても止まる側だが、役割 tab は止める語だけが守り | 名前を NFKC にして空白と幅0の文字を除いてから止める語を当てる、と書く |
| L4 | `frontend/src/pages/super-admin/components/useReviewTiming.ts:64` | 要確認のタブを表示すると計時の値を `api.post` で送る（業務のデータではない） | 「見て回る操作でも計時・既読の書き込みは起きうる」と §7 に1行足す |

## 安全な一覧の各語（見る点4）

| 語 | ja.json の鍵（行） | 押した時の動き（見た所） |
|---|---|---|
| 閉じる | `common.close`(:151)・`channels.close`(:1475)・`analysisRules.dashboard.extractionRankHideDetail`(:5521)・`reviewCsv.done`(:6322) | `common.close` の使い手は25ファイル。見た所はどれも画面の中で閉じるだけ: 確認の窓の取り消し（`features/tcg-analysis-review/ReviewItemDrawer.tsx:240`〜:242・:249〜:251、`pages/inbox/InboxKartePanel.tsx:313`）、予定（`pages/schedule/SchedulePageImpl.tsx:1117`〜:1119・:1817）、帯を消す（`pages/channels/ChannelsPage.tsx:337`・:346）、`reviewCsv.done` は読み直し（`pages/super-admin/components/NeedsReviewTabsPanel.tsx:245`）。25ファイル全部は【未確認】→ カード:35 のとおり実装役が全部見る |
| 前のページ・次のページ | `common.dataTable.previousPage`(:129)・`nextPage`(:130) | 動きは【未確認】 |
| お知らせ | `notices.bellLabel`(:6476)（未読ありは `bellLabelUnread` :6477） | 開くと一覧を取り直すだけ（`components/NoticeBell.tsx:154`〜:160）。既読の書き込み（:178）は中の行を押した時で、行の名前は「お知らせ」ではない |
| ユーザーメニューを開く | `nav.openUserMenu`(:297) | 引き出しを開くだけ（`components/DesktopShell.tsx:414`〜:415） |
| 一覧に戻る | `supplierCsv`・`unitCsv`・`conditionCsv`・`statusMasterCsv`・`productCategoriesCsv`・`noteMasterCsv` の `backToList`(:5801〜:5907)・`supplierExtractionRules.back`(:6225) | 一覧へ移るだけ（例 `pages/super-admin/UnitImportPage.tsx:132`） |
| タブの名前にお客さんの文 | — | Tabs の使い手16か所のうち、データから名前を作るのは `ProductMasterPanel.tsx:110`（作品名）と `BuybackByProductPage.tsx:101`（区分名）。お客さんが入れた文は見つからなかったが、全部の確かめは【未確認】 |

## 見る点ごとのまとめ

1. 一覧の外が「1」なしで通る道: 返事の行の作り込み（H1）と、道具を通らない画面の切り替え・開き直しの後の `find`（H2）、並んだ呼び出し（M1）が残る。batch（`chrome_op_guard.py:169`〜:171 で止まる）・別タブ・別セッション（鍵が `sid:tabId`）・座標は設計どおり塞がる。
2. 今の流れ: `mark_unknown`・`tab_unverified`・同意の道は、M4 の (4)(5) を書けば壊れない。サブエージェントの扱いだけが変わる（H3）。
3. 試験で K1〜K4: 試験が CI と取り付けで流れない（H4）。足りない試験は M5。K1 の本番の確かめは未読で落ちうる（M2）。
4. 一覧の語: 上の表。見た範囲でサーバーへ業務の書き込みをするボタンは無い。
5. カードだけで作れるか: M4 の6点が決まっていないため迷う。

## 未解決事項

- 【未確認】`read_page` の返事で、名前の中の改行・`"` がどう書かれるか（H1 の深さが決まる）。T20B で確かめる。
- 【未確認】手で読み込み直した後に古い ref を押すと、拡張は失敗を返すか（H2）。
- 【未確認】Claude in Chrome の道具の呼び出しが並んで走るか（M1）。
- 【未確認】`read_page` の返事が PostToolUse に届く形（design-ref-click.md:29 の T20B のまま）。
- 【未確認】`common.close` の25ファイル全部・ページ送りのボタンの動き・Tabs の16か所のタブ名の出どころ（カード:34〜:35 の実装役の調べ）。
- ADR-1085 の文を直すのは PO の手続き（H3）。
