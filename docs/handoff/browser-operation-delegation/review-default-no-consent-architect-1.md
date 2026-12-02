# 審査報告 1回目: Chrome の画面操作を原則「1」なしにする設計（ADR-1085 便M）

- 審査役: Architect（クラウド・読むだけ）。2026-12-02。
- 対象: 枝 `origin/release/chrome-default-no-consent`（先頭 `edc516438000ce6c8459fc2b59bcd9096e54f595`）の
  - `docs/handoff/browser-operation-delegation/design-default-no-consent.md`（以下「設計」）
  - `docs/handoff/browser-operation-delegation/survey-m0-allowlist-check.md`（以下「確かめ表」）
  - `docs/handoff/browser-operation-delegation/survey-m0-button-names.md`（以下「名前の調べ」）
- 照らし合わせた物: 同じ枝の `hooks/chrome_op_guard.py`・`hooks/tiers.json`・`hooks/chrome_op_record.py`・`hooks/chrome_common.py`・`design.md`、origin/main（`6ad2f8d1b92e20660437aa1195e2034d6b6e7736`）の `design-op-log.md`・`hooks/chrome_op_guard.py`・`docs/adr/ADR-1085-browser-operation-delegation.md`・`frontend/src`。
- 書き方: 事実には file:line かコマンドを付けた。推測は【推測】と書いた。行番号は、見張りは枝の物、アプリは origin/main `6ad2f8d1b` の物（確かめ表の 512cd5884 とずれる所がある）。

## 0. 結論（先に）

判定: **REVISE**（直しが要る）。

目的（自社アプリの中の安全な操作だけ「1」なし、5種類は「1」を残す）と、ボタンを「確かめた名前の一覧」で通す形は正しい。名前で押すボタンの一覧（§4-1 の1行目）は、今の見張りの `ref_allow_check()` の形のまま実装でき、私が10名前を選んで全部の使い所を読んだ結果も、押して書き込む所は無かった（§3）。

ただし §4-1 の2行目・3行目（自社アプリで「打つ・選ぶ」と「Enter 以外のキー」を「1」なしにする）に、5種類が「1」なしで通る道が残る。

- キー「space」と「Tab」が「1」なしだと、Tab で任意のボタン（削除・送信も）に光を当て、space で押せる。名前の一覧を通らない（指摘1）。
- 受信箱のカルテは、欄から光が外れたとき（blur）に自動でお客さんの記録を書き換える（`api.patch`）。§6 の3 は「未確認」のまま §4-1 で打つ操作を通している（指摘2）。
- 「選ぶ」（`form_input`）は、見張りが選ぶ欄の種類を知る手段を持たない。選んだだけで書き込む欄が実在する（指摘3）。
- 打つ・キーを「1」なしにすることは ADR-1085 の部屋 P の決まり（例外は手元の画面と名前で押す左押しだけ）の外。ADR を先に直す段取りが計画に無い（指摘4）。

直し方は、この便では「名前で押すボタンの一覧の拡大」だけを取り付け、打つ・キー・選ぶは別の便に分ける（または下の指摘1〜3の条件を付ける）のがいちばん短い。

## 1. 観点(1) §4-1・§4-2 の決まりが今の見張りで実装できるか

| §の行 | 決まり | 今の見張りでの実装 | 判定 |
|---|---|---|---|
| §4-1 1行目（ボタン） | 名前が一覧と完全一致なら通す | `ref_allow_check()` の条件5 `name not in ra["button_names"]`（`hooks/chrome_op_guard.py:170`〜`:173`）の一覧を差し替えるだけ。名前は `read_page`（`filter=interactive`）の返事の `button "<名前>" [ref_N]` の行から取る（`hooks/chrome_op_record.py:23`・`:113`）。押し方は ref の左押しだけ（`:125`〜`:129`、`_REF_KEYS` に `coordinate`・`repeat`・`modifiers` が無い `:106`） | できる |
| §4-1 1行目（タブ） | 名前が一覧と完全一致なら通す | 今はタブは名前を見ずに通す（`allow_tab_role` が true なら名前が空でなければ通る `hooks/chrome_op_guard.py:174`〜`:177`、`hooks/tiers.json` の `"allow_tab_role": true`）。設計の「完全一致」にするには条件5のタブの枝を書き換える必要があるが、設計に書いていない | 直しが要る（指摘5） |
| §4-1 1行目（リンク） | 名前が一覧と完全一致なら通す | 今はリンクは名前でなく住所 `href` が `link_paths` にあるかで見る（`hooks/chrome_op_guard.py:178`〜`:181`）。設計は名前で見るように読める | 直しが要る（指摘5） |
| §4-1 2行目 | 自社アプリで打つ・選ぶ（改行なし） | `computer:type` と `form_input` は区分2。下げてよい印 `lowerable` は付く（`hooks/chrome_op_guard.py:63`・`:66`）が、下げる先は手元の例外だけ（`:284`〜`:287`）。自社アプリへ下げる枝を新しく作る必要がある。タブの確かめ・サイトの見分けは今の部品（`st.tab()`・`cm.parse_url()`・`ra["hosts"]`）で書ける。打つ文字は `cm.typed_text()`（`hooks/chrome_common.py:230`〜`:244`）で取れるので改行は見られる。**選ぶ欄の種類（文字の欄か・選ぶ欄か・チェックか）は見張りに分からない**: ref の覚えは button・tab・link の行しか作らない（`hooks/chrome_op_record.py:23`〜`:24`）。`computer:type` は ref を持たず、光が当たっている物に打つ | 打つ: 条件の書き足しが要る（指摘7）。選ぶ: このままでは作れない（指摘3） |
| §4-1 3行目 | Enter 以外のキー | `key_is_plain()`（`hooks/chrome_op_guard.py:90`〜`:98`）の許す語を別の一覧にすれば書ける。修飾キーは今も断る（`:95`）。ただし語の選び方に穴（指摘1） | 直しが要る |
| §4-1 4行目 | 読む・画面の移動は全サイト（今と同じ） | 今のまま（`hooks/chrome_op_guard.py:45`〜`:57`） | できる |
| §4-2 送る | Enter・改行・外のサイト | Enter は許す語から外せば止まる。外のサイトは `ra["hosts"]` の外なので今のまま区分2 | できる（改行の定義は指摘7） |
| §4-2 外へ出る・だまされる | ファイルを上げる・`javascript_tool` | どちらも区分2で下げない（`lowerable` は `form_input` だけ `hooks/chrome_op_guard.py:66`） | できる |
| §4-2 共通 | 場所で押す・サイト不明 | ref の無い押し方は条件1で落ちる（`:125`）。タブ未確認は条件2で落ちる（`:131`〜`:136`） | できる |
| §4-2 区分3 | 今と同じ | `tier3_urls` 20行（`hooks/tiers.json`）。変えない | できる |

補足（事実）: 枝の見張りは main より古い。main には便L（記録を細かくする）の `_log_detail()` と `ref_check` が入っている（`git diff origin/release/chrome-default-no-consent origin/main -- docs/handoff/browser-operation-delegation/hooks/chrome_op_guard.py` で +103行）。便M1 は main の見張りの上に作る必要がある（指摘10）。

## 2. 観点(2) 5種類が「1」なしで通る道が残っていないか

| 道 | 結果 | 根拠 |
|---|---|---|
| 名前の前後の空白・見えない文字 | 塞がっている。一覧は生の文字の完全一致（`hooks/chrome_op_guard.py:171`）なので、空白が付けば一致せず「1」に倒れる。止める語は NFKC・空白除去で先に見る（`:110`〜`:114`・`:163`〜`:167`）。実装役が一覧の側も整える（strip・NFKC）と広がる向きなので、「一覧は生の完全一致のまま」と設計に書くとよい（指摘6） | 左のとおり |
| 件数付きの名前（例 `住所 (3)`） | 塞がっている（一致しない → 「1」）。ただし一覧の中に `{{count}}` 等の差し込みを含む名前が7つあり、完全一致では永遠に当たらない（指摘6） | 確かめ表 §直した後の数・名前の調べ §5 |
| 同じ名前の別ボタン | 今は塞がっている（私の10名前の確かめ §3）。将来、同じ名前で書き込むボタンが足されると機械では止まらない。設計は毎週の数え直し（§4-3・§6 の1）に頼るが、数え直しの台本がリポジトリに無い（指摘9） | 確かめ表 l.417「台本 cover3.py、結果 `/tmp/CC報告ファイル/...`」 |
| 場所で押す | 塞がっている（ref の左押しだけ `hooks/chrome_op_guard.py:125`。`coordinate` は `_REF_KEYS` に無い `:106`） | 左のとおり |
| 続けて押す（`repeat`・二度押し・三度押し） | 押す側は塞がっている（`repeat` は `_REF_KEYS` に無い・`double_click` 等は条件1で落ちる `:125`）。押した後はタブが「不明」になり ref の覚えも捨てる（`:351`〜`:358`・`hooks/chrome_common.py:375`〜`:387`）ので、次の押しは読み直しが要る。キーの `repeat` は `key_is_plain()` が見ていない（`:90`〜`:98`）が、許す語が安全なら問題は小さい | 左のとおり |
| **キー space** | **開いている。** §4-1 3行目は `local_plain_keys` から Enter・Return・KP_Enter・Delete を除いた語を通すので `space` と `Tab` が残る（`hooks/tiers.json` の `local_plain_keys`）。Tab で光をボタンへ移し、space を送ると、HTML のボタンは押される（ブラウザの決まり）。名前の一覧も止める語も通らない。`key_is_plain()` は空白で区切った複数の語も許す（`:98`）ので `"Tab Tab space"` の1回で届く | 指摘1 |
| **キーの矢印・Tab で選ぶ欄が変わる** | **開いている。** 光が当たった選ぶ欄（`<select>`）は矢印で値が変わり change が走る【推測: Chrome の閉じた select の動き。実機では未確認】。言語の選ぶ欄は change で `api.patch("/staff/me/locale")`（`frontend/src/pages/account-settings/PreferencesSection.tsx:79` → `frontend/src/contexts/LocaleContext.tsx:64`〜`:71`）。設計は同じ動きの「English」ボタンを「1」を残す側にした（確かめ表 l.424）ので食い違う | 指摘1・3 |
| **選ぶだけで書き込む欄（`form_input`）** | **開いている。** 上の言語の欄に `form_input` で `en` を入れると、同じ `api.patch` が走る【推測: `form_input` が change を起こすこと。Claude in Chrome の作りは未確認】。見張りは `form_input` の相手の欄の種類を知らない（§1） | 指摘3 |
| **入力欄の自動保存** | **開いている（事実）。** 受信箱のカルテと顧客情報の窓は、欄から光が外れると `handleCardFieldBlur` が `api.patch(\`/leads/${leadDetail.id}\`, payload)` を送る（`frontend/src/pages/inbox/useInboxState.ts:566`〜`:578`。使い所 `frontend/src/pages/inbox/InboxKartePanel.tsx:521`〜`:777` の18か所、`frontend/src/pages/inbox/InboxProfileModal.tsx:120`〜`:186`）。「打つ（1なし）→ Tab（1なし）」または「打つ → 一覧の名前のボタンを押す（1なし。押すと光がボタンへ移り blur が走る）」で、全員が見るお客さんの記録が書き換わる。受信箱 `/lead-chat`（`frontend/src/App.tsx:221`）はお客さんの LINE の文が出る画面で、§6 の2 の「だまされて行われうる」がそのまま書き込みになる。§6 の3 は「未確認」のままで、§6 の2 の「打った文は送らない限り外へ出ない」は外へは出ないが自社の記録は書き換わる | 指摘2 |
| ページの中の確認窓（アプリの確認の窓） | 塞がっている。確認の窓の「はい」側の名前（例 統合する・削除する）は一覧に無いので「1」。私の10名前では、確認の窓を開くだけのボタン（`frontend/src/components/MergeLeadModal.tsx:347` の「次へ」→ `setStage('confirm')`）はあるが、窓の中の書き込むボタンは別の名前 | §3 |
| ブラウザの確認窓（`window.confirm`・`beforeunload`） | 一覧の名前からは届かない（基本情報・Discord・会話履歴を外した後）。`window.confirm` の使い所12か所（`git grep -n "window\.confirm" origin/main -- frontend/src`）は、会社の画面のタブの切替（`frontend/src/pages/company-detail/CompanyDetailPage.tsx:83`）・削除・上書き・ロールの切替（`frontend/src/pages/roles/RolesPage.tsx:258`）等で、どれも一覧の外の名前の押下から。`beforeunload` は2か所（`frontend/src/features/supplier-master/SupplierDetailDrawer.tsx:143`・`frontend/src/features/tcg-product-import/TcgProductDetailDrawer.tsx:101`）で、書きかけのまま `navigate`（区分1）すると Chrome が止まる。安全の穴ではなく作業が止まる話（指摘13） | 左のとおり |
| タブの役割（`role="tab"`）の押下 | 今の `allow_tab_role: true` のままだと、名前の一覧を見ずに全部のタブが通る（`hooks/chrome_op_guard.py:174`〜`:177`）。共通の部品 `frontend/src/components/Tabs.tsx:83` が `role="tab"` で、17ファイルが使う。切替の処理は使う側の `onChange` 次第。私が読んだ5か所（`DiscordConfigPage`・`IssuerProfileSection`・`PaymentMethodList`・`InventoryRowDrawer`・`RuleManagementPanel`）は画面の中の切替だけだった | 指摘5 |

## 3. 観点(3) 通してよい71名前から10個を自分で確かめた表

選び方: 使い所が多い物（次へ・戻る）、お金や状態の名前に見えて書き込みが疑わしい物（成約・失注）、受信箱の物（その他の操作・顧客情報）、読み込み（再読み込み・再読込）、画面の移動（今日・確認する →）。

方法（コマンド）:
1. `git show origin/main:frontend/src/locales/ja.json` を手元へ出し、値が名前と完全一致する鍵を全部拾った（台本は作業の外の一時の場所。鍵は下の表の2列目）。
2. 鍵ごとに `git grep -n -E "[\"'\`](<鍵>)[\"'\`]" origin/main -- frontend/src`（試験・stories・locales を除く）で使い所を全部出した。名前の文字そのものの直書きも `git grep -n -E "\"成約\"|>成約<|..." origin/main -- frontend/src` で探した（直書きは `design-preview` の「次へ」1か所だけで、本番の画面の外）。
3. 使い所ごとに `onClick` から処理を読み、`api.post`・`api.put`・`api.patch`・`api.delete`・`window.confirm` の有無を見た。

| 名前 | ja.json の鍵 | 押せる使い所（file:line） | 押したときの処理 | 書き込み・確認窓 |
|---|---|---|---|---|
| 次へ | `common.next`・`mergeLead.nextStep`・`schedule.nextPeriod`・`pmgWorkflow.next`・`soldOut.next`・`productCsv.next`・`analysisRules.dashboard.aiJobs.next` | `components/MergeLeadModal.tsx:347`・`features/tcg-analysis-review/SourceRawPane.tsx:52`・`features/tcg-import-workflow/ExtractionAttemptHistory.tsx:56`・`features/tcg-import-workflow/ImportWorkflowPanel.tsx:107`・`:113`・`pages/integrations/FedexEtdSetupGuide.tsx:597`・`pages/inventory/InventoryPage.tsx:710`・`pages/schedule/SchedulePageImpl.tsx:1539`・`pages/super-admin/SupplierExtractionRulesPage.tsx:567`・`pages/super-admin/components/AiJobsSection.tsx:266`・`pages/super-admin/components/ProductMasterPanel.tsx:129`・`pages/super-admin/components/SoldOutResultsPanel.tsx:101`（12か所。確かめ表の12と同じ数） | 段の切替（`setStage('confirm')`・`setStep("confirm")`）・頁送り（`setOffset`・`setPage` → GET）・画面の中の移動（`moveToMatch`）・`advance`（`FedexEtdSetupGuide.tsx:309`〜`:311` は `setActiveStepIndex` だけ。最後の段では名前が別の鍵に変わる `:595`〜`:597`）・`navigatePeriod`（`SchedulePageImpl.tsx:1250`〜`:1260` は `setAnchorDate` だけ） | 無し |
| 戻る | `common.back`・`translation.outbound.back`・`reviewItem.wizard.back`・`analysisRules.dashboard.aiJobs.back` | `components/MergeCompanyModal.tsx:331`・`components/MergeContactModal.tsx:322`・`components/MergeLeadModal.tsx:429`・`features/auth/LoginRequestDecision.tsx:146`・`features/tcg-analysis-review/ReviewFixWizard.tsx:111`・`pages/coming-soon/ComingSoonPage.tsx:43`・`pages/inbox/InboxKartePanel.tsx:155`・`pages/inbox/OutboundTranslationPreview.tsx:171`・`pages/super-admin/components/AiJobsSection.tsx:272`・マスタの画面（`ConditionDefsMasterPanel.tsx:182`・`ConditionsMasterPanel.tsx:316`・`NoteMasterPanel.tsx:249`・`ProductCategoriesMasterPanel.tsx:244`・`ProductFormatsMasterPanel.tsx:316`・`ProductKindsMasterPanel.tsx:179`・`ProductLinesMasterPanel.tsx:238`・`QuantityUnitsMasterPanel.tsx:189`・`SupplierMasterPanel.tsx:305`・`TypeMasterPanel.tsx:213`・`UnitIgnorePhrasesPanel.tsx:143`・`UnitMasterPanel.tsx:295`・`WeightClassesMasterPanel.tsx:193` の13か所。いずれも `pages/super-admin/components/`）（計22か所。確かめ表の22と同じ数） | `setStage("select")`・`setStep("ask")`・`setChoice(null)`・`navigate(-1)`・`closeKartePanel`（`pages/inbox/useInboxState.ts:341`〜`:344` は state と body の style だけ）・`onClose`・`setShowForm(false)` | 無し（ただし `InboxKartePanel.tsx:155` はカルテを閉じる。カルテの欄に光があるときは押した瞬間に blur で保存が走る → 指摘2） |
| 今日 | `schedule.today` | `pages/schedule/SchedulePageImpl.tsx:1535` | `navigatePeriod("today")` → `setAnchorDate(new Date())`（`:1251`〜`:1253`）→ 読み直し | 無し |
| 成約 | `funnel.won`（ほか `dashboard.dealWon`・`goals.advisorWins`・`deals.status_won`・`deals.stage_won` は押せる所なし） | `pages/dashboard/FunnelReasonsPage.tsx:46` | `setReasonType("won")` → `useApiQuery(reasonsPath(...))`（GET、`:28`） | 無し。`goals.advisorWins` は入力欄の題（`pages/goal-setting/GoalSettingPage.tsx:422`）、`deals.status_won` はバッジの文字（`utils/statusPresentation.ts:95`） |
| 失注 | `funnel.lost`・`leads.statusCode.lost`・`deals.status_lost` 等 | `pages/dashboard/FunnelReasonsPage.tsx:53` | `setReasonType("lost")` → GET | 無し。`leads.statusCode.*` は選ぶ欄の選択肢（`pages/leads/LeadsPage.tsx:283`〜`:287` は絞り込み、`:349`〜`:352` は新規の下書き、`pages/leads/LeadEditPage.tsx:202`・`pages/leads/LeadFormFields.tsx:106`）でボタンではない。`FunnelSection.tsx:225` は文の中 |
| その他の操作 | `inbox.moreActions` | `pages/inbox/InboxMessageThread.tsx:502`・`pages/inbox/InboxKartePanel.tsx:402`・`pages/inbox/InboxThreadHeaderMobile.tsx:175`（`InboxThreadHeaderMobile.tsx:188`・`InboxConversationListMobile.tsx:231` は窓の名前で押せない） | `setMenuOpen` の開閉・`openMoreMenu` | 無し。開いた窓の中の項目（未読にする・除外・削除 等 `InboxMessageThread.tsx:511`〜`:535`）は別の名前で、一覧に無い |
| 再読み込み | `common.reload`・`channels.reload`・`productCsv.retry` | `pages/inbox/InboxConversationRows.tsx:56`・`pages/channels/ChannelsPage.tsx:398`・`pages/super-admin/components/ProductMasterPanel.tsx:117` | `loadConversations`（`useInboxState.ts:402`〜 `cache.fetch` で GET）・`loadChannels`（`ChannelsPage.tsx:177` は `invalidate` で読み直し）・`setRetry`（`ProductMasterPanel.tsx:40`・`:74` の読み直し） | 無し |
| 再読込 | `soldOut.reload` | `pages/super-admin/components/SoldOutResultsPanel.tsx:91` | `setReload(value => value + 1)` → 読み直し | 無し |
| 顧客情報 | `inbox.karteToggle`（ほか `common.company`・`nav.companies`・`inbox.sectionCustomer` は押せる所なし） | `pages/inbox/InboxMessageThread.tsx:492`（aria-label と `:494` の文字は同じボタン）・`:537`（窓の中の項目）・`pages/inbox/InboxThreadHeaderMobile.tsx:165` | `openKartePanel`／`closeKartePanel`（`useInboxState.ts:337`〜`:344`） | 無し（閉じるとき blur 保存の可能性は「戻る」と同じ → 指摘2）。`InboxKartePanel.tsx:175` は題の文字、`CompanyContactSelector.tsx:190` は欄の題、`ContactsPage.tsx:385` は表の列名、`CustomerHubPage.tsx:37` は小さな見出しの一覧（画面の移動） |
| 確認する → | `analysisRules.dashboard.importReviewCta` | `pages/super-admin/components/AnalysisDashboardPanel.tsx:937` | `onNavigate("needs-review")`（`:935`） | 無し |

まとめ: 10名前・押せる使い所 46か所（次へ12・戻る22・今日1・成約1・失注1・その他の操作3・再読み込み3・再読込1・顧客情報3・確認する →1）すべてで、押した処理に `api.post`・`api.put`・`api.patch`・`api.delete`・`window.confirm` は無かった。確かめ表の数（次へ12・戻る22）と私の数は一致した。
例外として残るのは、押したボタン自体ではなく「押すと光が移り、カルテの欄の blur 保存が走る」間接の書き込み（指摘2）。

## 4. 観点(4) §2 の成功条件が数か○×で測れるか

| # | 測れるか | 問題 |
|---|---|---|
| M1 | 数で測れる形だが、数え方の出典が無い | 「`agent-events.jsonl` の数え方は proposal-20261201 §1 と同じ」の proposal-20261201 はリポジトリに無い（`git ls-tree -r --name-only origin/main \| grep -i proposal-20261201` は0件。design-op-log.md R-L8 は `/tmp/CC報告ファイル/autonomy-widen/proposal-20261201.md` と書く）。R-M5 の数も同じ出典。実装役も PO も同じ数え方を再現できない |
| M2 | ○×の形だが、本番の記録では 0 以外が出ない作り | 記録で「1なしで通った」行は、見張りが一覧に合うと判定した行だけなので、記録を数えれば定義上 0 になる。本当に起きうる失敗（一覧の名前が書き込む・blur 保存・選ぶ欄の書き込み）は記録に出ない。試験の○×（§4-2 の行ごとに「1」を求める）は測れるので、M2 を「試験の行ごとの○×」と「サーバーの書き込みの記録との突き合わせ」に分けるとよい（指摘8） |
| M3 | 測りにくい | 「PO への返事の記録」の置き場が決まっていない。何をもって「届いた」とするか（ファイル・会話・通知）を決めないと、欠け 0 週を数えられない |
| M4 | 成功条件ではなく動き方の決まり | 「やってはいけない操作」の定義（§4-2 の行のどれに当たるか）と「その週に PR を出す」の数え方（件数・日数）が要る |
| 全体 | Q2（§8）で PO の承認前 | 状態の行（l.3）は「審査前」。PO の○×のためには、M1〜M4 をそれぞれ「何を数え、どの数なら合格」で1行に直すとよい |

## 5. 観点(5) ADR-1085 と食い違う所

1. ADR-1085 What 1（`docs/adr/ADR-1085-browser-operation-delegation.md:17`）は部屋 P を「読む以外の操作は1操作ずつ同意票＋PO の『1』の後だけ」とし、例外は (a) 手元の試しの画面、(b) 本番の自社アプリで `ref_allow` の決まりに合う「ref の左押し」の2つだけ。§4-1 の2行目（打つ・選ぶ）と3行目（キー）は、本番の自社アプリで ref の左押し以外を「1」なしにするので、ADR の外。AGENTS.md は「食い違いは必ず ADR を優先」。設計 §7 の計画に ADR-1085 の書き換え（例外3の追加・PO 2026-12-02 の言葉）が無い（指摘4）。
   1つ目の行（ボタンの一覧を広げる）は、ADR の例外2の「安全な一覧の名前」の中身を増やすだけなので、ADR の文と食い違わない【ADR の文の読み方としての判断】。
2. ADR-1085 What 4（`:22`）は、週次点検（ADR-1033 の月曜 09:30）に「画面操作」の節を足すとする。設計 §4-3 は「取り付けから7日ごとに Opus が流す」で、曜日と置き場が ADR と別。どちらかにそろえる（指摘14）。
3. ADR-1085 What 1 の「サブエージェントは使えない」（`:17`）は、§4 に打つ・キーについての記述が無い。今の `ref_allow_check()` は条件0で `agent_id` を断る（`hooks/chrome_op_guard.py:122`〜`:123`）が、新しく作る打つ・キーの枝にも同じ条件が要る（指摘7）。
4. ADR-1085 Why（`:28`）は「画面の文で AI が操られる攻撃が約1%〜16.7% 残る」を理由に部屋 P を1操作ずつにした。§6 の2 はこれを受けて「打った文は送らない限り外へ出ない」として打つ操作を通すが、指摘2の blur 保存で、だまされた打つ操作がそのまま自社の記録の書き換えになる。ADR の受け入れるリスク（`:33`）の範囲を超える。

## 6. 指摘の一覧

### 指摘1【直さないと実装できない】キー space と Tab で、名前の一覧を通らずに任意のボタンを押せる

- 場所: 設計 §4-1 3行目（「`local_plain_keys` から Enter・Return・KP_Enter・Delete を除いた語」）。`hooks/tiers.json` の `local_plain_keys`（`space`・`Tab`・矢印・`Home`・`End` 等を含む）。`hooks/chrome_op_guard.py:90`〜`:98`（複数の語を1回で許す）。
- 問題: Tab で光を任意のボタン（削除・送信・BAN・全件配信）へ移し、space で押せる。§4-2 の5種類が全部「1」なしで通る。矢印は光が当たった選ぶ欄の値を変えうる【推測】。Tab は欄の blur を起こし、カルテの自動保存を走らせる（事実・指摘2）。
- 直し方の案: 「1」なしのキーを、画面の中身を変えない語だけに絞る。案: `Escape`・`Esc`・`Page_Up`・`Page_Down`・`PageUp`・`PageDown` の6語（新しい一覧 `ref_allow.plain_keys` として `local_plain_keys` と分ける）。`space`・`Tab`・矢印・`Home`・`End` は「1」を残す。`repeat` が付いたキーは「1」を残す。試験: `"Tab space"`・`"space"`・`"Tab"`・`"Down"` がそれぞれ `no_consent` になること。

### 指摘2【直さないと実装できない】受信箱のカルテの自動保存で、打つ操作（1なし）がお客さんの記録の書き換えになる

- 場所: 設計 §4-1 2行目・§6 の3（「未確認」）・§7 の1（「自動保存の入力欄も探す」が名前の調べ・確かめ表のどちらにも無い）。
- 事実: `frontend/src/pages/inbox/useInboxState.ts:566`〜`:578`（`handleCardFieldBlur` → `api.patch(\`/leads/${leadDetail.id}\`, payload)`）。使い所 `frontend/src/pages/inbox/InboxKartePanel.tsx:521`〜`:777`、`frontend/src/pages/inbox/InboxProfileModal.tsx:120`〜`:186`（`git grep -n "onBlur={handleCardFieldBlur}" origin/main -- frontend/src`）。受信箱の住所は `/lead-chat`（`frontend/src/App.tsx:221`）。
- 問題: 「カルテの欄に打つ（1なし）」の後、Tab（1なし・指摘1）か、一覧の名前のボタン（例「戻る」`InboxKartePanel.tsx:155`・「顧客情報」`InboxMessageThread.tsx:492`）を押す（1なし）だけで、光が外れて PATCH が走る。全員が見る記録の書き換えで、§4-2 の「3 全員に効く」に近く、戻すには前の値が要る。お客さんの LINE の文が同じ画面に出るので、§6 の2 のだまされる経路がそのまま書き込みになる。
- 直し方の案（どれか1つ）:
  - A（いちばん短い）: この便では打つ・選ぶを「1」なしにしない。§4-1 は1行目（ボタンの一覧）と4行目だけにする。打つは、自動保存の欄を全部数えてから別の便で。
  - B: 打つを「1」なしにする住所を、自動保存の欄が無いと確かめた住所の一覧（`site_path` の完全一致）に限る。`/lead-chat` は外す。自動保存の欄の探し方（`onBlur`・`useEffect` の保存・debounce の保存を `git grep` で全部拾う台本）をリポジトリに置き、確かめ表と同じ形で結果を残す。
- どちらでも §6 の3 を「事実（file:line）」に書き換える。

### 指摘3【直さないと実装できない】「選ぶ」（`form_input`）は見張りが欄の種類を知らず、選んだだけで書き込む欄がある

- 場所: 設計 §4-1 2行目（「入力欄に文字を打つ・選ぶ」）。
- 事実: ref の覚えは button・tab・link の行しか作らない（`hooks/chrome_op_record.py:23`〜`:24`）。`form_input` の相手が文字の欄か選ぶ欄かチェックかは、見張りの入力（ref と value）からは分からない。選んだだけで書き込む欄の実例: 言語の選ぶ欄 `frontend/src/pages/account-settings/PreferencesSection.tsx:79` → `changeLanguage` → `api.patch("/staff/me/locale")`（`frontend/src/contexts/LocaleContext.tsx:64`〜`:71`）。設計は同じ書き込みの「English」ボタンを「1」を残す側にしている（確かめ表 l.424）ので、選ぶ欄だけ「1」なしは食い違う。
- 直し方の案: この便では `form_input` は「1」を残す（区分2のまま）。将来通すなら、ref の覚えに `textbox`・`searchbox` 等の行を足し、役割が文字の欄で、名前が「打ってよい欄の一覧」に完全一致するときだけ通す（選ぶ欄・チェック・ラジオ・ファイルは「1」）。その前に Claude in Chrome の `form_input` が change・blur を起こすかを、probe-read-page-format.md と同じ形で実物で確かめる。

### 指摘4【直さないと実装できない】打つ・キーを「1」なしにするのは ADR-1085 の部屋 P の決まりの外。ADR の書き換えが計画に無い

- 場所: 設計 §7・§8。`docs/adr/ADR-1085-browser-operation-delegation.md:17`。
- 問題: §5 の1のとおり。AGENTS.md「ADRと実装の優先順位」により、ADR を直さずに見張りを変えると ADR と食い違う。
- 直し方の案: §7 に「便M1 の前（または同じ PR）で ADR-1085 What 1 の部屋 P に例外3（本番の自社アプリで、§4-1 の決まりに合う打つ・キー）を足す。PO 2026-12-02 の言葉を備考に足す」を入れる。指摘2・3で打つ・選ぶを外す（案A）なら、例外2の一覧の中身が増えるだけになり、ADR の書き換えは要らない（備考に便M を足す程度）。

### 指摘5【直したほうがよい】タブとリンクの扱いが、設計の文（名前の完全一致）と今のコード（タブは名前を見ない・リンクは住所）で違う。最終の一覧も設計に無い

- 場所: 設計 §4-1 1行目。`hooks/chrome_op_guard.py:174`〜`:181`。`hooks/tiers.json` の `allow_tab_role`・`link_paths`・`button_names`。
- 問題: (a) `allow_tab_role: true` のままなら、名前の一覧に無いタブも通る。`role="tab"` の共通部品 `frontend/src/components/Tabs.tsx:83` を17ファイルが使い、切替の処理は使う側次第。(b) リンクを名前で見るのか住所で見るのかが読めない。一覧の名前のうち、`<Link>` で作られた物（例「取引先の画面を開く」「会社を開く」）は役割が link になり、住所が `link_paths` に無ければ名前が一覧にあっても通らない【推測: どれが link かは1つずつは確かめていない】。(c) 今の `button_names` の5つ（前のページ・次のページ・お知らせ・ユーザーメニューを開く・一覧に戻る）を残すのか置き換えるのかが無い。71名前そのものも設計に無く、確かめ表の「75 から4を除いた物」から実装役が組み立てることになる。
- 直し方の案: §4-1 に「button は `button_names` の完全一致（今の5つ＋71＝重なり「一覧に戻る」を除き75）。tab は名前を見ない今の決まりのまま（便B で承認済み）か、`button_names` と同じ一覧で見るかを書く。link は今の `link_paths` のまま」と書き、最終の一覧をコードの塊で1行1名前で載せる。タブを今のまま通すなら、`Tabs` を使う17ファイルの `onChange` を確かめ表と同じ形で確かめる。

### 指摘6【直したほうがよい】差し込みを含む7名前は、完全一致では当たらない

- 場所: 確かめ表の「通してよい」のうち `詳細フィルタ ({{count}})`・`エラー{{count}}件の原因と対処を確認`・`要確認{{count}}明細を確認`・`解析結果{{total}}明細をすべて見る`・`さらに読み込む（{{remaining}}件）`・`{{hours}}時間以内`・`要確認 ({{count}}件)`。判定は `name not in ra["button_names"]`（`hooks/chrome_op_guard.py:171`）。
- 問題: 画面に出る名前は数が入った文（例「詳細フィルタ (3)」）なので、一覧に `{{count}}` のまま入れても当たらない。実装役が `{{...}}` を何でも当たる形（`.*`）に直すと、別の名前が混じる。
- 直し方の案: この便では7名前を一覧から外す（「1」が残るだけで安全側）。通すなら「`{{...}}` は ASCII の数字1〜6けた（3けた区切りのカンマを許すかも決める）だけ・全体の完全一致・正規化なし」と設計に書き、試験で `詳細フィルタ (3)` は通り `詳細フィルタ (3) 削除` 等は通らないことを確かめる。あわせて「一覧の比べ方は今の生の完全一致のまま（strip・NFKC をしない）」と書く。

### 指摘7【直したほうがよい】打つ操作を通す条件が、実装役が迷わない形で書かれていない

- 場所: 設計 §4-1 2行目・§4-2 共通。
- 問題: 便B の設計（design-ref-click.md §5）のような番号つきの条件が無い。決めていない点: タブの番号が要るか・タブが `verified` か・住所が `https` で `ra["hosts"]` か・`agent_id` を断るか・`action_summary` が要るか・「改行」は `\n` だけか（覚えの側は `\r` `\x0b` `\x0c` `\x1c`〜`\x1e` `\x85` ` ` ` ` も改行扱い `hooks/chrome_op_record.py:27`）・カード番号と鍵の形は今どおり止めるか（`hooks/chrome_op_guard.py:270`〜`:273`）・記録の `reason` の名。もう1点、`computer:type` が1文字ずつキーの出来事を起こすのか、まとめて差し込むのかは未確認。前者なら、光がボタンにあるときに空白を打てば押され、光が選ぶ欄にあるときに文字を打てば頭文字で選ばれる【推測】。
- 直し方の案: 打つを残すなら、条件0〜7を番号で書く（例: 0 `agent_id` なし／1 `computer` の `type` だけ・鍵は `action`・`text`・`tabId`・`action_summary` だけ／2 タブ確かめ済み・`https`・`ra["hosts"]`・`site_path` が指摘2の一覧／3 文字に上の改行の文字が無い／4 カード・鍵の形でない／5 理由 `type_allow` で記録）。取り付け前に `type` の動きを実物で調べる便を1つ入れる。

### 指摘8【直したほうがよい】成功条件 M1〜M4 の測り方

- 場所: 設計 §2。
- 問題: §4 の表のとおり（M1 の数え方の出典がリポジトリに無い・M2 は記録では定義上 0・M3 の置き場が無い・M4 は決まり）。
- 直し方の案: M1 は数え方を `scripts/dev/chrome-op-log-count.py` か新しい台本に入れ、リポジトリから再現できるようにする。M2 は「(a) 試験: §4-2 の行ごとに `no_consent` になる試験が全部合格（○×）」と「(b) 毎週: 『1』なしで通った行の時刻の前後 N 秒に、PO の利用者でサーバーに書き込み（POST・PUT・PATCH・DELETE）が記録されていれば候補として数え、0件」に分ける（サーバー側の記録の置き場は便L の後で決める）。M3 は振り返りの表の置き場（例 `docs/handoff/browser-operation-delegation/weekly/<日付>.md`）を決め、ファイルの数で数える。M4 は §4-2 の行の名で「当たった件数」と「PR を出すまでの日数（7日以内）」にする。

### 指摘9【直したほうがよい】一覧の名前の使い所の数え直しが、リポジトリから再現できない

- 場所: 設計 §4-3・§6 の1。名前の調べ l.10（台本は `/tmp/CC報告ファイル/chrome-default-no-consent/`）・確かめ表 l.417（`cover3.py`）。
- 問題: 毎週の数え直しに使う台本がリポジトリに無い。クラウドの担当は毎回作り直しになり、数え方がぶれる。新しい使い所が足されたことは、毎週の人の目より前に機械で分かるほうがよい。
- 直し方の案: 台本を `scripts/dev/` に置く。一覧の名前の ja.json の鍵と、その使い所の file の一覧を控え（スナップショット）として置き、使い所が増えたら落ちる検査を CI か pre-push に足す（落ちたら確かめ表に1行足すまで通らない）。

### 指摘10【小さい】見張りの行番号と土台が古い

- 場所: 設計 R-M1（`hooks/chrome_op_guard.py:117`〜`:186`）。
- 事実: 枝は main と分かれた後で、main の見張りには便L の `_log_detail()` と `ref_check` が足されている（§1 の補足）。確かめ表の行番号は 512cd5884 の物で、今の main では例えば会社の画面のタブの切替は `frontend/src/pages/company-detail/CompanyDetailPage.tsx:109`〜`:126`（Discord は `:121`・会話履歴は `:124`）・`window.confirm` は `:83`（確かめ表は `:156`〜`:172`・`:130`）。
- 直し方の案: 便M1 のカードに「main の見張りの上に作る」と書き、行番号を main の物に直す。

### 指摘11【小さい】タブを通した記録に名前が残らない

- 場所: main の `_log_detail()`（タブは名前の長さだけ `ref_name_len`）。
- 問題: タブを名前の一覧で通すようにしても、毎週の振り返りでどのタブを押したかが分からない。
- 直し方の案: 一覧に当たって通したタブだけ `ref_name` を残す（一覧の名前はお客さんの入れた文ではないので、design-ref-click.md §5 の心配に当たらない）。

### 指摘12【小さい】開くだけで書き込む画面への `navigate`（区分1）

- 場所: 設計 §4-1 4行目（今と同じ）。
- 問題: 開いたときに書き込む画面がある場合、`navigate` は全部のサイトで「1」なし（`hooks/chrome_op_guard.py:47`〜`:57`）。自社アプリには `/channels/oauth/callback`（`frontend/src/App.tsx:303`）・`/staff-join`（`:185`）のような住所がある。開いただけで書き込むかは確かめていない【推測】。今の決まりのままで、この便で悪くなる所ではない。
- 直し方の案: 便M0 の確かめに「開くだけで POST する画面」を1行足す。

### 指摘13【小さい】§4-2 の文と PO の○×の読みやすさ・ブラウザの確認窓

- 場所: 設計 §4-2 1〜3行目。
- 問題: 一覧の形に変えた後も「名前に『送信・返信・送る』等を含むボタン」と書いてあり、「等」の範囲が○×で決まらない。一覧の形では「一覧に無い名前は全部『1』」が正しい決まり。`beforeunload`（`SupplierDetailDrawer.tsx:143`・`TcgProductDetailDrawer.tsx:101`）は、書きかけのまま `navigate` すると Chrome の確認窓で作業が止まる（安全の穴ではない）。
- 直し方の案: §4-2 の各行の先頭に「自社アプリ: 一覧（§4-1）に無い名前のボタンは全部」と書き、止める語の例は括弧に下げる。§6 に `beforeunload` の2か所を1行足す。

### 指摘14【小さい】毎週の振り返りの曜日と置き場が ADR-1085 What 4 と別

- 場所: 設計 §4-3・ADR-1085 `:22`。
- 直し方の案: 月曜 09:30 の週次点検の「画面操作」の節で行う、と書く（または ADR の側を直す）。

## 7. 良い点（直さなくてよい所）

- 止める語の形をやめ、確かめた名前だけを通す一覧の形にした判断は、名前の調べ（止める語に当たらないのに戻せない名前が69種類・89か所）の事実に合っている。
- 確かめ表は、名前ごとに使い所の数と経路を残し、Opus が漏れを点検して4名前を直した記録まで残している。私の10名前の数（次へ12・戻る22）は表と一致した。
- 外のサイトの押す・打つは全部「1」を残し、場所で押す・サイト不明・ファイル・`javascript_tool` も「1」を残す。区分3は変えない。今の見張りの守り（ref の覚えの古さ・epoch・一度だけ出た番号）をそのまま使う。

## 8. 判定

**REVISE**

理由: 指摘1〜4（直さないと実装できない）が残る。特に指摘1（Tab＋space）と指摘2（カルテの blur 保存）は、§4-1 の決まりのとおりに作ると、§4-2 の5種類（削除・送信・全員に効く書き換え）が「1」なしで通る。

再審査までに要るもの: 指摘1〜4の直し（いちばん短いのは、この便を「ボタンの名前の一覧の拡大」だけにし、打つ・キー・選ぶは別の便に分ける）。指摘5・6（最終の一覧を設計に載せ、差し込みの名前の扱いを決める）。指摘8（M1〜M4 の測り方）。
