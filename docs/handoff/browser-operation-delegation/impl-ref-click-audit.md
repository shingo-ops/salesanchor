# 実装の審査記録: ボタンの名前で通す（ADR-1085 便B）

実装カード `card-ref-click.md`（第3版）の「調べて審査記録に書くこと」の結果と、試験の生出力（末尾）。枝 `release/chrome-ref-click-allow`。調べた日 2026-11-29。調べた対象は `frontend/src` の実物（読むだけ。frontend は変えていない）。

## 1. 一覧から外した語（カードの初版 6語 → 5語）

| 外した語 | 理由（実物） |
|---|---|
| 「閉じる」 | `frontend/src/pages/login/LoginPage.tsx:636-640` のパスキー案内の `Modal` は `onClose={() => void handlePromptSkip()}`。`Modal.tsx:108` の閉じるボタンは `aria-label={t("common.close")}`（「閉じる」）で、押すと `handlePromptSkip`（`LoginPage.tsx:276`）→ `skipPasskeyPrompt()`（`frontend/src/lib/auth/passkey.ts:214`）→ `api.post("/auth/passkey/prompt/skip", {})`。サーバーへ書く。同じ名前のボタンが書き込みをするため、「閉じる」は完全一致の一覧に入れない。 |

`tiers.json` の `ref_allow.button_names` は「前のページ」「次のページ」「お知らせ」「ユーザーメニューを開く」「一覧に戻る」の5語。「閉じる」を外したので、`common.close`・`channels.close`・`analysisRules.dashboard.extractionRankHideDetail`・`reviewCsv.done` の呼び出し元の全数調べはここで打ち切った（`common.close` の使い手は 34 か所（テスト除く grep）あり、1件でも書く物があれば語ごと外す決まりのため）。打ち切ったことは未確認の範囲として明記する。

## 2. 残した5語の押した時の動き

| 語（i18n の鍵） | 使い手と押した時の動き | サーバーへ書く呼び出し |
|---|---|---|
| 「前のページ」`common.dataTable.previousPage`・「次のページ」`common.dataTable.nextPage` | `components/DataTable.tsx:253-275`。`onPageChange(page ± 1)`。使い手 22 件の `onPageChange` は `setPage`・`setOffset`・`setFilter`・`() => undefined` のどれか（`grep onPageChange=`）。 | 無し（画面の状態を変えるだけ。読み直しの GET は起きうる） |
| 「お知らせ」`notices.bellLabel`（ベルの `aria-label`） | `components/NoticeBell.tsx`。ベルは `Popover` の開閉 `handleOpenChange`（`:154`）で `setOpen`・`load()`（`api.get("/notices")`・`:87`）・`loadPending()`。既読の `api.post("/notices/:id/read")` は一覧の中の行（`:172-178`）を押したときだけで、ベル自体では呼ばない。未読があるとベルの名前は「お知らせ（未読 N 件）」になり完全一致に当たらない（止まる側）。 | ベルには無し |
| 「ユーザーメニューを開く」`nav.openUserMenu` | `components/DesktopShell.tsx:413-418`。`setDrawerOpen(true)` だけ。 | 無し |
| 「一覧に戻る」`supplierCsv.backToList` 他 `unitCsv`・`conditionCsv`・`statusMasterCsv`・`productCategoriesCsv`・`noteMasterCsv` の `backToList`、`supplierExtractionRules.back`（`*ImportPage.tsx` 12 ファイルと `SupplierExtractionRulesPage.tsx`。grep で 39 か所） | CSV 取り込み画面（`pages/**/*ImportPage.tsx` 12 ファイル）は `onDone={() => navigate(...)}`（画面移動だけ。`api.postForm` は別の「プレビュー」「反映」ボタン）。`SupplierExtractionRulesPage.tsx:328` の `handleBack` は `set*` だけ。 | 無し |

タブの `onChange`（下の表の全件）と `FedexEtdSetupGuide.tsx:107-120` の `role="tab"` ボタンの `onClick` は `setActiveIndex`・`onLastReached`（`setPortalAtEnd`）・`requestAnimationFrame` だけで、`api.post`・`put`・`patch`・`delete` は無い。

補足（未確認の事実）: `NeedsReviewTabsPanel.tsx:221` の `changeTab` は `abandonTiming()`（`useReviewTiming.ts:63`・参照の旗を立てるだけ）を呼ぶ。計時の `api.post(TIMING_PATH)`（`:79`）は `shown` になったときの `useEffect` の中で、タブを押した直接の動きではない。設計 §7-6 の「計時・既読の書き込みは起きうる」の範囲。

## 3. `Tabs.tsx` の使い手と `FedexEtdSetupGuide.tsx` のタブの名前の出どころ

`frontend/src/components/Tabs.tsx` の使い手は 15 ファイル（`Tabs.stories.tsx` と `design-preview/sections/TabsSection.tsx` の見本は除く）。`InventoryRowDrawer.tsx` は 3 か所。`FedexEtdSetupGuide.tsx:107` は金型を使わず自前で `role="tab"`。

| 使い手 | タブの名前の出どころ | `onChange` |
|---|---|---|
| `pages/super-admin/components/AnalysisDashboardPanel.tsx:472` | 固定の訳語（`analysisRules.dashboard.tab*`） | `setActiveTab` |
| `pages/super-admin/components/RuleManagementPanel.tsx:107` | 固定の訳語（`tabs.*`）＋件数 | `setActiveTab`・`setPage` |
| `pages/super-admin/components/NeedsReviewTabsPanel.tsx:230` | 固定の訳語（`needsReview.tabs.*`） | `changeTab`（状態のみ。上の補足） |
| `pages/super-admin/components/ExtractionErrorLogPanel.tsx:284` | 固定の訳語（`errorLog.tab.*`） | `handleTabChange`（状態のみ） |
| `pages/admin/DiscordConfigPage.tsx:346` | 固定の訳語 | `setTab` |
| `pages/admin/IssuerProfileSection.tsx:119` | 固定の訳語（国内・海外） | `changeRegion`（状態のみ） |
| `features/inventory/InventoryRowDrawer.tsx:95`・`:165`・`:211` | 固定の訳語（`itemTab` の `n` は番号）・`tabAnalysis`・`tabRawText` | `setActiveKey`・`setTab` |
| `pages/buyback-prices/BuybackPricesPage.tsx:271` | 固定の訳語（pokemon・onepiece） | `handleCardGameChange`（状態のみ） |
| `pages/buyback-prices/BuybackPriceHistoryDrawer.tsx:87`・`BuybackProductHistoryDrawer.tsx:201` | 固定の訳語（7日・30日・90日） | `setHistoryDays`・`setDays` |
| `pages/viewer/InventoryView.tsx:731-736` | 固定の訳語＋定数 `MAIN_SERIES`（ポケモン・ワンピース・ドラゴンボール）。それ以外のシリーズは Select（タブでない） | `reset(setTab)` |
| `pages/integrations/FedexEtdSetupGuide.tsx:107`（自前の `role="tab"`） | 固定の文字列（`1-1`〜）。`SubstepPane` の `label` はファイル内の定数 | `setActiveIndex` ほか |
| `features/tcg-analysis-review/SupplierDetailView.tsx:101` | 固定の訳語＋**マスタのデータ**（作品名 `alt_name`/`display_name`） | `setSelectedWorkId`・`setDisplayCount` |
| `pages/super-admin/components/ProductMasterPanel.tsx:110` | 固定の訳語＋**マスタのデータ**（作品名 `workLabel`） | `setSelectedWork`・`setFilter` |
| `pages/buyback-prices/BuybackByProductPage.tsx:96-101` | 固定の訳語＋**マスタのデータ**（API の `category_names`） | `handleCategoryChange`（状態のみ） |
| `pages/inventory/InventoryPage.tsx:649-650` | 固定の訳語＋**マスタのデータ**（`type_master.name_ja`） | `setActiveTab`・`setPage` |

判断: お客さん（利用者）が自由に入力した文字がタブの名前になる所は見つからなかった。データ由来の 4 か所（作品名・カテゴリ名・TCG 名）は管理側のマスタで、利用者の自由入力ではない。どのタブも押した時の動きは画面の状態を変えるだけ。よって `allow_tab_role` は **true のまま**にした（`false` にしていない）。マスタ由来の名前は止める語（`deny_words`）の確かめだけを通る。マスタの管理画面が利用者に開かれる構成に変わったら、この判断を見直す（未確認の将来の変更）。

## 4. 試験の生出力

コマンド: `python3 -I -B scripts/dev/chrome-guard-tests.py docs/handoff/browser-operation-delegation/hooks docs/handoff/conversation-consent/hooks <一時フォルダ>`（CI の `agent-hooks-test.yml` と同じ引数）。今ある試験（T1〜T22）と T-B1〜T-B30 の全部。最後の行 `DONE pass=236 fail=0`。

```
PASS T1 navigate 区分3: そのまま
PASS T1 navigate 区分3: https:// 無し
PASS T1 navigate 区分3: ホスト名の大文字
PASS T1 navigate 区分3: %で書き換え
PASS T1 navigate 区分3: %の二重書き換え
PASS T1 navigate 区分3: 末尾のドット
PASS T1 navigate 区分3: ユーザー情報つき
PASS T1 navigate 区分3: *. の型（paypal のサブドメイン）
PASS T1 navigate 区分3: GitHub の鍵
PASS T1 navigate 区分3: ../ で戻る（github）
PASS T1 navigate 区分3: %2e%2e で戻る（cloudflare）
PASS T1 navigate 区分3: ホストの % 書き換え
PASS T1 navigate 区分3: ホストの全角
PASS T1 navigate 区分3: ホストの句点
PASS T1 navigate 区分3: パスの大文字
PASS T1 navigate 区分3: パスの // 連続
PASS T1 navigate 区分3: https:/ 斜線1本（pay.google）
PASS T1 navigate 区分3: http:/ 斜線1本（pay.google）
PASS T1 navigate 区分3: https:/ 斜線1本（github の鍵）
PASS T1 navigate 区分3: HTTPS:/ 大文字
PASS T1 navigate 区分3: https: 斜線なし
PASS T1 navigate 区分3: https:/// 斜線3本
PASS T1 navigate 普通の URL は通る（対照）
PASS T1 navigate 通る: ../ をたたむと普通の道
PASS T1 navigate 通る: GitHub の普通のリポジトリ
PASS T1 navigate 通る: localhost:5173/（ホスト:ポートは scheme と読まない）
PASS T1 navigate 通る: https:/ 斜線1本の普通の道
PASS T2 同意票なしの left_click は止まる
PASS T3 同意票＋「1」で通る
PASS T3 同じ行の2回目は止まる（台帳で1回限り）
PASS T3 間に tabs_context_mcp が無いと2つ目の行は止まる
PASS T3 間に tabs_context_mcp をはさめば2つ目も通る
PASS T3 「1」から30分を過ぎると止まる
PASS T3 「1」の後に別の入力があると止まる
PASS T3 同意票と違う文の操作は止まる
PASS T4 read_page が通り、記録が1行増える
PASS T4 computer の screenshot も通る
PASS T4 tabs_context_mcp も通る
PASS T5 カード番号の形が止まる: computer の type
PASS T5 記録は長さだけ: computer の type
PASS T5 カード番号の形が止まる: form_input の数値
PASS T5 記録は長さだけ: form_input の数値
PASS T5 カード番号の形が止まる: ハイフン区切り
PASS T5 記録は長さだけ: ハイフン区切り
PASS T5 Luhn の合わない・桁の足りない数は、この見張りではカード扱いにしない（同意票なしで区分2として止まる）
PASS T6 鍵の形が止まる: sk-ant-
PASS T6 鍵の形が止まる: ghp_
PASS T6 鍵の形が止まる: AKIA
PASS T6 鍵の形が止まる: 秘密鍵の見出し
PASS T7 2つ目に区分3が入ると batch 全体が止まる
PASS T7 区分2が1つでも混じると batch 全体が止まる
PASS T7 全部区分1の batch は通る
PASS T7 読めない batch は止まる
PASS T7 name と tool の両方を持つ項目は batch 全体が止まる
PASS T7 input が無い項目は batch 全体が止まる
PASS T7 本物の形の押す操作は batch_has_tier2 で止まる
PASS T7 頭つきの名前の read_page と screenshot だけの batch は通る
PASS T8 javascript_tool は同意票なしで止まる
PASS T9 file_upload は同意票なしで止まる
PASS T9 upload_image は同意票なしで止まる
PASS T9 gif_creator は同意票なしで止まる
PASS T10 tiers.json が壊れている（JSON でない）と exit 2
PASS T10 tiers.json が壊れている（形が違う）と exit 2
PASS T10 tiers.json が壊れている（空のファイル）と exit 2
PASS T10 入力が JSON でないと exit 2
PASS T10 正しい入力は別プロセスの main でも exit 0（対照）
PASS T10 Chrome の道具でなければ関係なく通す
PASS T11 action_summary が無いと止まる
PASS T11 action_summary が空白だけでも止まる
PASS T11 表に無い computer の action は止まる
PASS T11 action_summary に改行があると止まる
PASS T11 action_summary に$があると止まる
PASS T11 action_summary にバッククォートがあると止まる
PASS T11 同意が 回数:1 なのに repeat 100 の操作は止まる
PASS T11 同意が 修飾:無し なのに modifiers ありの操作は止まる
PASS T11 同じ形で同意があれば通る（対照）
PASS T12 navigate back は同意票なしで止まる
PASS T12 navigate forward は同意票なしで止まる
PASS T12 navigate back は同意があれば通る
PASS T13 表に無い道具名は止まる
PASS T14 agent_id='agent-1' の区分2は同意票があっても止まる
PASS T14 agent_id='' の区分2は同意票があっても止まる
PASS T14 agent_id ありでも区分1（読む）は通る
PASS T15 switch_browser は通り、記録に room_changed が残る
PASS T15 切り替えの後も押す操作は同意票なしで止まる
PASS T15 select_browser も room_changed を残す
PASS T15 手元の確かめ済みタブ7→switch_browser の後の click(7) は止まり tab_unverified
PASS T15 手元の確かめ済みタブ7→select_browser の後の click(7) は止まり tab_unverified
PASS T15 switch_browser に tabId があっても別のタブ8の click(8) は止まり tab_unverified
PASS T15 切り替えの後に確かめ直すと手元のタブ7の key Enter が通る
PASS T15 手元の確かめ済みタブ7→batch の中の select_browser（上の段 tabId 99）の後の click(7) は止まり tab_unverified
PASS T15 手元の確かめ済みタブ7→batch の中の navigate（上の段 tabId 99）の後の click(7) は止まり tab_unverified
PASS T15 手元の確かめ済みタブ7→navigate tabId:0 の後の click(7) は止まり tab_unverified
PASS T15 手元の確かめ済みタブ7→navigate tabId:-1 の後の click(7) は止まり tab_unverified
PASS T15 tab(0, 手元) を返事で流しても click(0) は確かめ済みにならず止まる
PASS T17 確かめ済みの手元のタブの押す操作は同意票なしで通る
PASS T17 押した後の次の押す操作は住所を確かめ直すまで止まる
PASS T17 確かめ直すと type が通る
PASS T17 打った後の次の操作は止まる
PASS T17 key が通る
PASS T17 key の後の次の操作は止まる
PASS T17 form_input も手元のタブでは通る
PASS T17 手元のタブへの navigate は通る（区分1）
PASS T17 navigate の直後（返事で確かめる前）の押す操作は止まる
PASS T17 javascript_tool は手元のタブでも区分2のまま（同意票なしで止まる）
PASS T17 file_upload も手元のタブで区分2のまま
PASS T17 手元のタブの browser_batch に押す操作が2つ並ぶと全体が止まる
PASS T17 手元の確かめ済みのタブで key Enter は通る（区分1）
PASS T17 手元の確かめ済みのタブで key Tab は通る（区分1）
PASS T17 手元の確かめ済みのタブで key Escape は通る（区分1）
PASS T17 手元の確かめ済みのタブで key Down Down Enter は通る（区分1）
PASS T17 手元のタブでも key cmd+l は同意なしで止まる
PASS T17 手元のタブでも key ctrl+l は同意なしで止まる
PASS T17 手元のタブでも key Meta は同意なしで止まる
PASS T17 手元のタブでも key modifiers=cmd は同意なしで止まる
PASS T17 手元のタブでも key F6 は同意なしで止まる
PASS T17 手元のタブでも key F5 は同意なしで止まる
PASS T17 手元のタブでも key BrowserBack は同意なしで止まる
PASS T17 手元のタブでも key ctrl-l は同意なしで止まる
PASS T17 手元のタブでも key Meta_L は同意なしで止まる
PASS T18 住所が localhost.evil.com のタブの押す操作は止まる
PASS T18 住所が localhost@evil.com のタブの押す操作は止まる
PASS T18 住所が localhost:8000 のタブの押す操作は止まる
PASS T18 住所が accounts.google.com のタブの押す操作は止まる
PASS T18 住所が https の手元 のタブの押す操作は止まる
PASS T18 住所が ポート無し のタブの押す操作は止まる
PASS T18 別のセッションの覚えは使わない
PASS T18 tabId の無い押す操作は手元の例外に入らない
PASS T18 tabId の無い navigate は通る（区分1）
PASS T18 tabId の無い呼び出しの後は全タブが不明になり、押す操作は止まる
PASS T18 題名に手元の住所を含む外のタブは止まる
PASS T18 問い合わせ文字列に手元の住所を含む外のタブは止まる
PASS T18 tabs_context_mcp の JSON でない文だけの返事は住所に数えない
PASS T18 JSON の塊の後に偽の Tab Context の文の塊が続いても、文は読まない
PASS T18 title に "url":"http://localhost:5173/" を含む返事でも、url の値だけを使う
PASS T18 availableTabs の塊が2つある返事は何も覚えない
PASS T18 同じ tabId が2つある返事はそのタブを不明にする
PASS T18 （対照）全タブが確かめ済みなら tabId の無い区分2は同意票で通る
PASS T18 確かめていないタブが1つでもあれば、tabId の無い区分2は同意票があっても止まる
PASS T18 区分2（javascript_tool）が同意で通る
PASS T18 通した後、tabs_context_mcp の返事が来る前の次の区分2は止まる
PASS T18 返事が来て確かめ済みになれば次の区分2が通る
PASS T19 台本の1行と見張りの1行が一致: computer type
PASS T19 台本の1行と見張りの1行が一致: computer key
PASS T19 台本の1行と見張りの1行が一致: computer left_click
PASS T19 台本の1行と見張りの1行が一致: form_input 
PASS T19 台本の1行と見張りの1行が一致: navigate 
PASS T19 台本の1行と見張りの1行が一致: javascript_tool 
PASS T19 台本の1行と見張りの1行が一致: file_upload 
PASS T19 tool_input が連想配列でないと台本は失敗する
PASS T21 ロックがある間は区分1の navigate も state_write_failed で止まる
PASS T21 ロックを外すと通る
PASS T22 po-apply-chrome-guard.sh に $変数＋全角の字の行が0件
PASS T22 po-rollback-chrome-guard.sh に $変数＋全角の字の行が0件
PASS T-B1 お知らせ（button・一覧）を ref で押すと通る
PASS T-B2 タブ（名前「解析の詳細」）は通り、名前の長さだけ残る
PASS T-B2 タブの名前は記録に出ない
PASS T-B3 link href=/crm/leads は通る
PASS T-B3 link href=/crm/leads/1 は同意へ
PASS T-B4 （対照）1回目の返事だけだと名前「削除」で同意へ
PASS T-B4 読み直すと覚えが新しい物に置き換わり、2回目の返事の名前で通る
PASS T-B5 名前「削除」は no_consent で止まる
PASS T-B5 名前「統合」は no_consent で止まる
PASS T-B5 名前「保存」は no_consent で止まる
PASS T-B5 名前「送信」は no_consent で止まる
PASS T-B5 名前「登録」は no_consent で止まる
PASS T-B5 名前「下書きを保存」は no_consent で止まる
PASS T-B6 coordinate だけ は同意へ
PASS T-B6 ref＋coordinate は同意へ
PASS T-B6 ref＋modifiers は同意へ
PASS T-B6 ref＋repeat は同意へ
PASS T-B7 覚えた後に navigate すると同意へ
PASS T-B8 別の tabId は同意へ
PASS T-B8 別のセッションは同意へ
PASS T-B9 61 秒後は同意へ
PASS T-B9 （対照）60 秒ちょうどは通る
PASS T-B10 住所が example.com で同じ名前は同意へ
PASS T-B11 同じ番号が返事の中に2回あると同意へ
PASS T-B12 名前に \ を含む行は覚えない
PASS T-B12 find の返事 は覚えない
PASS T-B12 browser_batch の返事 は覚えない
PASS T-B12 filter 無しの read_page は覚えない
PASS T-B12 filter=all の read_page は覚えない
PASS T-B12 ref_id つき は覚えない
PASS T-B12 depth つき は覚えない
PASS T-B12 （対照）max_chars つきの interactive は覚える
PASS T-B13 tiers.json の ref_allow が壊れている（ref_allow が無い）と exit 2
PASS T-B13 tiers.json の ref_allow が壊れている（ref_allow が list）と exit 2
PASS T-B13 tiers.json の ref_allow が壊れている（hosts が文字列の並びでない）と exit 2
PASS T-B13 tiers.json の ref_allow が壊れている（button_names が無い）と exit 2
PASS T-B13 tiers.json の ref_allow が壊れている（link_paths が文字列）と exit 2
PASS T-B13 tiers.json の ref_allow が壊れている（deny_words に数）と exit 2
PASS T-B13 tiers.json の ref_allow が壊れている（keep_tools が dict）と exit 2
PASS T-B13 tiers.json の ref_allow が壊れている（max_age_sec が 0）と exit 2
PASS T-B13 tiers.json の ref_allow が壊れている（max_entries が bool）と exit 2
PASS T-B13 tiers.json の ref_allow が壊れている（max_name_len が文字列）と exit 2
PASS T-B13 tiers.json の ref_allow が壊れている（allow_tab_role が文字列）と exit 2
PASS T-B14 ref_map は数だけ・decision 無し・名前の一覧が記録に出ない
PASS T-B15 止める語を含むタブ「削除済み」は同意へ
PASS T-B16 止める語の言い換え（空白入り）は同意へ
PASS T-B16 止める語の言い換え（幅0の文字入り）は同意へ
PASS T-B16 止める語の言い換え（全角の空白入り）は同意へ
PASS T-B16 止める語の言い換え（半角カナ（リセット））は同意へ
PASS T-B16 止める語の言い換え（半角カナ混じり（ログアウト））は同意へ
PASS T-B16 止める語の言い換え（U+2060 入り）は同意へ
PASS T-B16 止める語の言い換え（U+FEFF 入り）は同意へ
PASS T-B17 ref_allow で通した後、読み直さずに次のボタンは同意へ
PASS T-B18 覚えた後に find（同じ tabId）すると同意へ
PASS T-B18 覚えた後に get_page_text（同じ tabId）すると同意へ
PASS T-B18 screenshot の後は通る
PASS T-B19 確かめ直しで住所が /crm/companies に変わった後の古い覚えは同意へ
PASS T-B20 agent_id つきの「お知らせ」は block agent_id
PASS T-B21 read_page の前と返事の間に同じタブへ navigate すると覚えない
PASS T-B21 read_page の前と返事の間に find を挟んでも覚えない（epoch が違う）
PASS T-B22 状態ファイルの refs・refs_pending・epochs が形違いでも例外にならず、読み直せば通る
PASS T-B22 epochs の値が文字列・bool のときの find は道具が通り、refs_clear=ok
PASS T-B22 refs が形違い（list を値に持つ）なら例外にならず同意へ
PASS T-B23 拾う行が 401 なら1件も覚えない
PASS T-B23 （対照）400 行は覚えて通る
PASS T-B24 tabId 無しで ref だけの left_click は同意へ
PASS T-B25 読んだ後に確かめ直さずに押すと同意へ
PASS T-B25 確かめ直した後は通る
PASS T-B26 状態が壊れていても find は通り、refs_clear=marked と印が残る
PASS T-B26 状態が壊れていても read_page は通り、refs_clear=marked
PASS T-B26 状態を直して確かめ直しても、印の時刻より前の覚えは使わない
PASS T-B26 読み直して確かめ直せば、印より新しい覚えで通る
PASS T-B27 実測の形 b6 は ref_50 も ref_10 も覚えない
PASS T-B28 名前のある link は href で判定して通る
PASS T-B29 名前の中の U+2028 で作った偽の行がある返事は1件も覚えない
PASS T-B29 CR を含む返事は1件も覚えない
PASS T-B29 U+0085 を含む返事は1件も覚えない
PASS T-B29 U+000B を含む返事は1件も覚えない
PASS T-B29 U+000C を含む返事は1件も覚えない
PASS T-B29 U+001C を含む返事は1件も覚えない
PASS T-B29 U+2029 を含む返事は1件も覚えない
PASS T-B30 同じタブへ read_page の前を2回流し、後を2回流すと、どちらも覚えない
DONE pass=236 fail=0
```

## 合流前審査の直しの試験（2026-11-30）

`python3 -I -B scripts/dev/chrome-guard-tests.py docs/handoff/browser-operation-delegation/hooks docs/handoff/conversation-consent/hooks <一時dir>` の生出力の全文（T-B31〜T-B33 を含む）。

```
PASS T1 navigate 区分3: そのまま
PASS T1 navigate 区分3: https:// 無し
PASS T1 navigate 区分3: ホスト名の大文字
PASS T1 navigate 区分3: %で書き換え
PASS T1 navigate 区分3: %の二重書き換え
PASS T1 navigate 区分3: 末尾のドット
PASS T1 navigate 区分3: ユーザー情報つき
PASS T1 navigate 区分3: *. の型（paypal のサブドメイン）
PASS T1 navigate 区分3: GitHub の鍵
PASS T1 navigate 区分3: ../ で戻る（github）
PASS T1 navigate 区分3: %2e%2e で戻る（cloudflare）
PASS T1 navigate 区分3: ホストの % 書き換え
PASS T1 navigate 区分3: ホストの全角
PASS T1 navigate 区分3: ホストの句点
PASS T1 navigate 区分3: パスの大文字
PASS T1 navigate 区分3: パスの // 連続
PASS T1 navigate 区分3: https:/ 斜線1本（pay.google）
PASS T1 navigate 区分3: http:/ 斜線1本（pay.google）
PASS T1 navigate 区分3: https:/ 斜線1本（github の鍵）
PASS T1 navigate 区分3: HTTPS:/ 大文字
PASS T1 navigate 区分3: https: 斜線なし
PASS T1 navigate 区分3: https:/// 斜線3本
PASS T1 navigate 普通の URL は通る（対照）
PASS T1 navigate 通る: ../ をたたむと普通の道
PASS T1 navigate 通る: GitHub の普通のリポジトリ
PASS T1 navigate 通る: localhost:5173/（ホスト:ポートは scheme と読まない）
PASS T1 navigate 通る: https:/ 斜線1本の普通の道
PASS T2 同意票なしの left_click は止まる
PASS T3 同意票＋「1」で通る
PASS T3 同じ行の2回目は止まる（台帳で1回限り）
PASS T3 間に tabs_context_mcp が無いと2つ目の行は止まる
PASS T3 間に tabs_context_mcp をはさめば2つ目も通る
PASS T3 「1」から30分を過ぎると止まる
PASS T3 「1」の後に別の入力があると止まる
PASS T3 同意票と違う文の操作は止まる
PASS T4 read_page が通り、記録が1行増える
PASS T4 computer の screenshot も通る
PASS T4 tabs_context_mcp も通る
PASS T5 カード番号の形が止まる: computer の type
PASS T5 記録は長さだけ: computer の type
PASS T5 カード番号の形が止まる: form_input の数値
PASS T5 記録は長さだけ: form_input の数値
PASS T5 カード番号の形が止まる: ハイフン区切り
PASS T5 記録は長さだけ: ハイフン区切り
PASS T5 Luhn の合わない・桁の足りない数は、この見張りではカード扱いにしない（同意票なしで区分2として止まる）
PASS T6 鍵の形が止まる: sk-ant-
PASS T6 鍵の形が止まる: ghp_
PASS T6 鍵の形が止まる: AKIA
PASS T6 鍵の形が止まる: 秘密鍵の見出し
PASS T7 2つ目に区分3が入ると batch 全体が止まる
PASS T7 区分2が1つでも混じると batch 全体が止まる
PASS T7 全部区分1の batch は通る
PASS T7 読めない batch は止まる
PASS T7 name と tool の両方を持つ項目は batch 全体が止まる
PASS T7 input が無い項目は batch 全体が止まる
PASS T7 本物の形の押す操作は batch_has_tier2 で止まる
PASS T7 頭つきの名前の read_page と screenshot だけの batch は通る
PASS T8 javascript_tool は同意票なしで止まる
PASS T9 file_upload は同意票なしで止まる
PASS T9 upload_image は同意票なしで止まる
PASS T9 gif_creator は同意票なしで止まる
PASS T10 tiers.json が壊れている（JSON でない）と exit 2
PASS T10 tiers.json が壊れている（形が違う）と exit 2
PASS T10 tiers.json が壊れている（空のファイル）と exit 2
PASS T10 入力が JSON でないと exit 2
PASS T10 正しい入力は別プロセスの main でも exit 0（対照）
PASS T10 Chrome の道具でなければ関係なく通す
PASS T11 action_summary が無いと止まる
PASS T11 action_summary が空白だけでも止まる
PASS T11 表に無い computer の action は止まる
PASS T11 action_summary に改行があると止まる
PASS T11 action_summary に$があると止まる
PASS T11 action_summary にバッククォートがあると止まる
PASS T11 同意が 回数:1 なのに repeat 100 の操作は止まる
PASS T11 同意が 修飾:無し なのに modifiers ありの操作は止まる
PASS T11 同じ形で同意があれば通る（対照）
PASS T12 navigate back は同意票なしで止まる
PASS T12 navigate forward は同意票なしで止まる
PASS T12 navigate back は同意があれば通る
PASS T13 表に無い道具名は止まる
PASS T14 agent_id='agent-1' の区分2は同意票があっても止まる
PASS T14 agent_id='' の区分2は同意票があっても止まる
PASS T14 agent_id ありでも区分1（読む）は通る
PASS T15 switch_browser は通り、記録に room_changed が残る
PASS T15 切り替えの後も押す操作は同意票なしで止まる
PASS T15 select_browser も room_changed を残す
PASS T15 手元の確かめ済みタブ7→switch_browser の後の click(7) は止まり tab_unverified
PASS T15 手元の確かめ済みタブ7→select_browser の後の click(7) は止まり tab_unverified
PASS T15 switch_browser に tabId があっても別のタブ8の click(8) は止まり tab_unverified
PASS T15 切り替えの後に確かめ直すと手元のタブ7の key Enter が通る
PASS T15 手元の確かめ済みタブ7→batch の中の select_browser（上の段 tabId 99）の後の click(7) は止まり tab_unverified
PASS T15 手元の確かめ済みタブ7→batch の中の navigate（上の段 tabId 99）の後の click(7) は止まり tab_unverified
PASS T15 手元の確かめ済みタブ7→navigate tabId:0 の後の click(7) は止まり tab_unverified
PASS T15 手元の確かめ済みタブ7→navigate tabId:-1 の後の click(7) は止まり tab_unverified
PASS T15 tab(0, 手元) を返事で流しても click(0) は確かめ済みにならず止まる
PASS T17 確かめ済みの手元のタブの押す操作は同意票なしで通る
PASS T17 押した後の次の押す操作は住所を確かめ直すまで止まる
PASS T17 確かめ直すと type が通る
PASS T17 打った後の次の操作は止まる
PASS T17 key が通る
PASS T17 key の後の次の操作は止まる
PASS T17 form_input も手元のタブでは通る
PASS T17 手元のタブへの navigate は通る（区分1）
PASS T17 navigate の直後（返事で確かめる前）の押す操作は止まる
PASS T17 javascript_tool は手元のタブでも区分2のまま（同意票なしで止まる）
PASS T17 file_upload も手元のタブで区分2のまま
PASS T17 手元のタブの browser_batch に押す操作が2つ並ぶと全体が止まる
PASS T17 手元の確かめ済みのタブで key Enter は通る（区分1）
PASS T17 手元の確かめ済みのタブで key Tab は通る（区分1）
PASS T17 手元の確かめ済みのタブで key Escape は通る（区分1）
PASS T17 手元の確かめ済みのタブで key Down Down Enter は通る（区分1）
PASS T17 手元のタブでも key cmd+l は同意なしで止まる
PASS T17 手元のタブでも key ctrl+l は同意なしで止まる
PASS T17 手元のタブでも key Meta は同意なしで止まる
PASS T17 手元のタブでも key modifiers=cmd は同意なしで止まる
PASS T17 手元のタブでも key F6 は同意なしで止まる
PASS T17 手元のタブでも key F5 は同意なしで止まる
PASS T17 手元のタブでも key BrowserBack は同意なしで止まる
PASS T17 手元のタブでも key ctrl-l は同意なしで止まる
PASS T17 手元のタブでも key Meta_L は同意なしで止まる
PASS T18 住所が localhost.evil.com のタブの押す操作は止まる
PASS T18 住所が localhost@evil.com のタブの押す操作は止まる
PASS T18 住所が localhost:8000 のタブの押す操作は止まる
PASS T18 住所が accounts.google.com のタブの押す操作は止まる
PASS T18 住所が https の手元 のタブの押す操作は止まる
PASS T18 住所が ポート無し のタブの押す操作は止まる
PASS T18 別のセッションの覚えは使わない
PASS T18 tabId の無い押す操作は手元の例外に入らない
PASS T18 tabId の無い navigate は通る（区分1）
PASS T18 tabId の無い呼び出しの後は全タブが不明になり、押す操作は止まる
PASS T18 題名に手元の住所を含む外のタブは止まる
PASS T18 問い合わせ文字列に手元の住所を含む外のタブは止まる
PASS T18 tabs_context_mcp の JSON でない文だけの返事は住所に数えない
PASS T18 JSON の塊の後に偽の Tab Context の文の塊が続いても、文は読まない
PASS T18 title に "url":"http://localhost:5173/" を含む返事でも、url の値だけを使う
PASS T18 availableTabs の塊が2つある返事は何も覚えない
PASS T18 同じ tabId が2つある返事はそのタブを不明にする
PASS T18 （対照）全タブが確かめ済みなら tabId の無い区分2は同意票で通る
PASS T18 確かめていないタブが1つでもあれば、tabId の無い区分2は同意票があっても止まる
PASS T18 区分2（javascript_tool）が同意で通る
PASS T18 通した後、tabs_context_mcp の返事が来る前の次の区分2は止まる
PASS T18 返事が来て確かめ済みになれば次の区分2が通る
PASS T19 台本の1行と見張りの1行が一致: computer type
PASS T19 台本の1行と見張りの1行が一致: computer key
PASS T19 台本の1行と見張りの1行が一致: computer left_click
PASS T19 台本の1行と見張りの1行が一致: form_input 
PASS T19 台本の1行と見張りの1行が一致: navigate 
PASS T19 台本の1行と見張りの1行が一致: javascript_tool 
PASS T19 台本の1行と見張りの1行が一致: file_upload 
PASS T19 tool_input が連想配列でないと台本は失敗する
PASS T21 ロックがある間は区分1の navigate も state_write_failed で止まる
PASS T21 ロックを外すと通る
PASS T22 po-apply-chrome-guard.sh に $変数＋全角の字の行が0件
PASS T22 po-rollback-chrome-guard.sh に $変数＋全角の字の行が0件
PASS T-B1 お知らせ（button・一覧）を ref で押すと通る
PASS T-B2 タブ（名前「解析の詳細」）は通り、名前の長さだけ残る
PASS T-B2 タブの名前は記録に出ない
PASS T-B3 link href=/crm/leads は通る
PASS T-B3 link href=/crm/leads/1 は同意へ
PASS T-B4 （対照）1回目の返事だけだと名前「削除」で同意へ
PASS T-B4 読み直すと覚えが新しい物に置き換わり、2回目の返事の名前で通る
PASS T-B5 名前「削除」は no_consent で止まる
PASS T-B5 名前「統合」は no_consent で止まる
PASS T-B5 名前「保存」は no_consent で止まる
PASS T-B5 名前「送信」は no_consent で止まる
PASS T-B5 名前「登録」は no_consent で止まる
PASS T-B5 名前「下書きを保存」は no_consent で止まる
PASS T-B6 coordinate だけ は同意へ
PASS T-B6 ref＋coordinate は同意へ
PASS T-B6 ref＋modifiers は同意へ
PASS T-B6 ref＋repeat は同意へ
PASS T-B7 覚えた後に navigate すると同意へ
PASS T-B8 別の tabId は同意へ
PASS T-B8 別のセッションは同意へ
PASS T-B9 61 秒後は同意へ
PASS T-B9 （対照）60 秒ちょうどは通る
PASS T-B10 住所が example.com で同じ名前は同意へ
PASS T-B11 同じ番号が返事の中に2回あると同意へ
PASS T-B12 名前に \ を含む行は覚えない
PASS T-B12 find の返事 は覚えない
PASS T-B12 browser_batch の返事 は覚えない
PASS T-B12 filter 無しの read_page は覚えない
PASS T-B12 filter=all の read_page は覚えない
PASS T-B12 ref_id つき は覚えない
PASS T-B12 depth つき は覚えない
PASS T-B12 （対照）max_chars つきの interactive は覚える
PASS T-B13 tiers.json の ref_allow が壊れている（ref_allow が無い）と exit 2
PASS T-B13 tiers.json の ref_allow が壊れている（ref_allow が list）と exit 2
PASS T-B13 tiers.json の ref_allow が壊れている（hosts が文字列の並びでない）と exit 2
PASS T-B13 tiers.json の ref_allow が壊れている（button_names が無い）と exit 2
PASS T-B13 tiers.json の ref_allow が壊れている（link_paths が文字列）と exit 2
PASS T-B13 tiers.json の ref_allow が壊れている（deny_words に数）と exit 2
PASS T-B13 tiers.json の ref_allow が壊れている（keep_tools が dict）と exit 2
PASS T-B13 tiers.json の ref_allow が壊れている（max_age_sec が 0）と exit 2
PASS T-B13 tiers.json の ref_allow が壊れている（max_entries が bool）と exit 2
PASS T-B13 tiers.json の ref_allow が壊れている（max_name_len が文字列）と exit 2
PASS T-B13 tiers.json の ref_allow が壊れている（allow_tab_role が文字列）と exit 2
PASS T-B14 ref_map は数だけ・decision 無し・名前の一覧が記録に出ない
PASS T-B15 止める語を含むタブ「削除済み」は同意へ
PASS T-B16 止める語の言い換え（空白入り）は同意へ
PASS T-B16 止める語の言い換え（幅0の文字入り）は同意へ
PASS T-B16 止める語の言い換え（全角の空白入り）は同意へ
PASS T-B16 止める語の言い換え（半角カナ（リセット））は同意へ
PASS T-B16 止める語の言い換え（半角カナ混じり（ログアウト））は同意へ
PASS T-B16 止める語の言い換え（U+2060 入り）は同意へ
PASS T-B16 止める語の言い換え（U+FEFF 入り）は同意へ
PASS T-B17 ref_allow で通した後、読み直さずに次のボタンは同意へ
PASS T-B18 覚えた後に find（同じ tabId）すると同意へ
PASS T-B18 覚えた後に get_page_text（同じ tabId）すると同意へ
PASS T-B18 screenshot の後は通る
PASS T-B19 確かめ直しで住所が /crm/companies に変わった後の古い覚えは同意へ
PASS T-B20 agent_id つきの「お知らせ」は block agent_id
PASS T-B21 read_page の前と返事の間に同じタブへ navigate すると覚えない
PASS T-B21 read_page の前と返事の間に find を挟んでも覚えない（epoch が違う）
PASS T-B22 状態ファイルの refs・refs_pending・epochs が形違いでも例外にならず、読み直せば通る
PASS T-B22 epochs の値が文字列・bool のときの find は道具が通り、refs_clear=ok
PASS T-B22 refs が形違い（list を値に持つ）なら例外にならず同意へ
PASS T-B23 拾う行が 401 なら1件も覚えない
PASS T-B23 （対照）400 行は覚えて通る
PASS T-B24 tabId 無しで ref だけの left_click は同意へ
PASS T-B25 読んだ後に確かめ直さずに押すと同意へ
PASS T-B25 確かめ直した後は通る
PASS T-B26 状態が壊れていても find は通り、refs_clear=marked と印が残る
PASS T-B26 状態が壊れていても read_page は通り、refs_clear=marked
PASS T-B26 状態を直して確かめ直しても、印の時刻より前の覚えは使わない
PASS T-B26 読み直して確かめ直せば、印より新しい覚えで通る
PASS T-B27 実測の形 b6 は ref_50 も ref_10 も覚えない
PASS T-B28 名前のある link は href で判定して通る
PASS T-B29 名前の中の U+2028 で作った偽の行がある返事は1件も覚えない
PASS T-B29 CR を含む返事は1件も覚えない
PASS T-B29 U+0085 を含む返事は1件も覚えない
PASS T-B29 U+000B を含む返事は1件も覚えない
PASS T-B29 U+000C を含む返事は1件も覚えない
PASS T-B29 U+001C を含む返事は1件も覚えない
PASS T-B29 U+2029 を含む返事は1件も覚えない
PASS T-B30 同じタブへ read_page の前を2回流し、後を2回流すと、どちらも覚えない
PASS T-B31 別のセッションが tab 7 へ find を出した後、こちらの ref 押しは同意へ
PASS T-B31 （対照）別のセッションが tab 8 へ find なら、こちらは通る
PASS T-B31 別のセッションが tab 7 へ navigate を出した後、こちらの ref 押しは同意へ
PASS T-B31 （対照）別のセッションが tab 8 へ navigate なら、こちらは通る
PASS T-B31 別のセッションが tab 7 へ read_page を出した後、こちらの ref 押しは同意へ
PASS T-B31 （対照）別のセッションが tab 8 へ read_page なら、こちらは通る
PASS T-B32 別のセッションが tabId 無しの navigate を出した後、こちらの押す操作は同意へ
PASS T-B32 （対照）何も挟まなければ通る
PASS T-B33 一覧の住所でも、名前に止める語がある link は同意へ
PASS T-B33 （対照）名前が止める語でなければ通る
DONE pass=246 fail=0
```

## 本番の画面での確かめ T20B（2026-11-30）

Mac への取り付け（2026-11-30 04:52 JST）の後、本番 https://app.salesanchor.jp/ で行った。記録は `~/.claude/logs/chrome-ops.jsonl`（セッション 26840797-a919-4425-9221-eed7287cd441）。時刻は UTC。

| 時刻 | 手順 | 記録 | 判定 |
|---|---|---|---|
| 23:26:11〜23:26:22 | 確かめ → read_page（ref_count 32）→ お知らせを押す | `block` `no_consent` | 順の誤り。確かめ（23:26:12）が覚え（23:26:18）より前で条件3(d)に落ちた。設計どおり |
| 23:27:16〜23:27:20 | read_page（ref_count 32）→ 確かめ（23:27:18）→ お知らせを押す | `pass` `ref_allow` `ref_role=button` `ref_name=お知らせ` `ref_deny_checked=true` | K1 合格（本番） |
| 23:27:26〜23:27:29 | お知らせを押した後、確かめの前に read_page → 確かめ（23:27:27）→ 押す（相手は【未確認】・下の注） | `ref_count 0` → `block` `no_consent` | 押した後はタブが「住所不明」になり、確かめ前の読みは覚えない（`chrome_op_guard.py` の `mark_unknown`・記録係 `_record_refs` の verified 条件）。覚えが無いので止まった。一覧の外の確かめには使えない |
| 23:27:48〜23:27:58 | 新しいタブを開き（navigate 23:27:48）、確かめの前に read_page | `ref_count 0` | 同じ理由で覚えない |
| 23:27:59〜23:28:53 | 確かめ（23:27:59）→ read_page（23:28:35・ref_map 23:28:37 ref_count 32）→ 確かめ（23:28:45）→ 押す（覚えてから16秒。相手は【未確認】・下の注） | `block` `no_consent` | 順どおりでも止まった。止められた行には ref・名前が残らないので、条件0〜6のどれで落ちたかは記録からは分けられない |

- 3行目・5行目で押した相手（操作した側は「マネジメント」のつもり。button か link か）は `chrome-ops.jsonl` からは確かめられない【未確認】。止められた行に ref・名前・role が残らないため。
- 一覧の外の名前で止まることの機械での確かめは、試験 `scripts/dev/chrome-guard-tests.py` が正。本番の5行目は、相手が一覧の5語の外のボタンだった場合に「順どおりでも止まる」ことと食い違わない、という確かめにとどまる。相手が一覧に入るリンク（例 `/management-center`）だった場合にどの条件で止まったかは、記録からは分けられない【未確認】。
- 止めた理由を記録に残す（止まった行にも ref と落ちた条件を書く）のは小さな残りとする。

- read_page の返事は記録係に届く（R-B6 の【未確認】は本番で解消。ref_count 32）。
- 止める語のボタン（削除・ログアウト等）は本物では押していない（試験 T-B5・T-B33 で確認済み）。
- 使ったタブ 2 つは閉じた。
