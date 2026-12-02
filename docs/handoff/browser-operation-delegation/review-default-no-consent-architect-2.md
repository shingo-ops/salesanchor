# 審査報告 2回目: Chrome の画面操作を原則「1」なしにする設計 第2版（ADR-1085 便M）

- 審査役: Architect（クラウド・読むだけ）。2026-12-02。
- 対象: 枝 `origin/release/chrome-default-no-consent`（先頭 `501e9fe6d78538046066cec999ae31b5a8877005`）の `docs/handoff/browser-operation-delegation/design-default-no-consent.md` 第2版（以下「設計」）。
- あわせて読んだ物: 同じ枝の `survey-m0-allowlist-check.md`（以下「確かめ表」）・`survey-m0-button-names.md`（以下「名前の調べ」）、1回目の審査 `origin/release/chrome-default-no-consent-review1` の `review-default-no-consent-architect-1.md`（以下「審査1」）、origin/main（`6ad2f8d1b92e20660437aa1195e2034d6b6e7736`）の `docs/handoff/browser-operation-delegation/hooks/`（`chrome_op_guard.py`・`tiers.json`・`chrome_op_record.py`・`chrome_common.py`）・`scripts/dev/chrome-op-log-count.py`・`scripts/dev/chrome-guard-tests.py`・`docs/adr/ADR-1085-browser-operation-delegation.md`・`frontend/src`。
- 書き方: 事実には file:line かコマンドを付けた。推測は【推測】と書いた。行番号は特に書かない限り origin/main `6ad2f8d1b` の物。見張りの行番号は `git show origin/main:docs/handoff/browser-operation-delegation/hooks/chrome_op_guard.py | cat -n` の物。

## 0. 結論（先に）

判定: **REVISE**（直しが要る。直しは小さい）。

第2版は、審査1の「直さないと実装できない」4件（space・Tab、カルテの自動保存、選ぶ欄、ADR の外）を、この便を「名前で押すボタンの一覧を68名前に広げる」だけに絞ることで全部ふさいだ。§4-1 の68名前は、確かめ表の「通してよい」75名前から English・基本情報・Discord・会話履歴 の4つと差し込み（`{{...}}`）の7つを除き、今の5つを足した物と、数も中身も機械で一致した（§2）。止める語30語に当たる名前は0、80字を超える名前は0。私が新しく選んだ10名前（押せる使い所 計29か所）にも、押して書き込む所・`window.confirm` は無かった（§4）。

ただし、次の1件は §1 の目的（5つの種類は「1」を残す）にそのまま反する。

- 一覧の「パスワードを表示」は、自社アプリのログインとパスワードの再設定の画面で、パスワードの欄を平文にする。表示の後の `screenshot` は区分1（「1」なし）なので、Chrome が自動で入れた PO のパスワードが AI の画面写しに入りうる。種類4（情報が外へ出る）が「1」なしで通る道になる（指摘1）。

あわせて、§4-4 の2（名前の記録）は main ですでに入っている作りと食い違い、書いてあるとおりに作ると今の試験が落ちる（指摘2）。§2 の M1・M2b は、今の数えの台本では同じ数が出ない／出せない（指摘3）。

## 1. 観点(1) 審査1の指摘1〜14が第2版で直ったか（§10 の表を1行ずつ）

| 指摘 | 設計 §10 の対応 | 実物で照らした結果 | 判定 |
|---|---|---|---|
| 1 space・Tab | キーは全部「1」のまま | 設計 §4-2 共通の行（l.129）・§4-4 の5（l.145）で `computer:key` は触らない。main の見張りでは `computer:key` の下げは手元の例外だけ（`chrome_op_guard.py:63`・`:346`〜`:349`）。自社アプリでは `ref_allow_check()` の条件1（`:125`、`action != "left_click"`）で `shape` になり同意へ回る。試験 §4-4 の4 に `space`・`Tab`・`Down`・`Tab space` がある | 直った |
| 2 カルテの自動保存 | 打つは全部「1」のまま | `computer:type` は区分2で、下げは手元だけ（`:63`・`:346`）。R-M5 の `frontend/src/pages/inbox/useInboxState.ts:566`〜`:578` は main で `handleCardFieldBlur` → `api.patch(\`/leads/${leadDetail.id}\`, payload)`（`:578`）と一致。§6 の3 は「事実」の形に書き直してある | 直った |
| 3 選ぶ欄 | `form_input` は「1」のまま | `form_input` の下げは手元だけ（`:66`・`:346`）。R-M6 の `PreferencesSection.tsx:79` は main で `onChange={(e) => changeLanguage(e.target.value)}` と一致。ただし `LocaleContext.tsx:70`〜`:79` はずれていて、`changeLanguage` は `:64`、`api.patch("/staff/me/locale")` は `:69`（指摘7） | 直った（行番号だけ小さい直し） |
| 4 ADR の外 | 例外2の中身が増えるだけ・§7 の4 | ADR-1085 `:17` の例外2は「`tiers.json` の `ref_allow` の決まり（安全な一覧の名前・タブ・住所で、止める語を含まず、直前の読み取りで名前を確かめた ref の左押し）」。名前の一覧を増やすだけなら文と食い違わない。§7 の4 で備考に便M を足す | 直った |
| 5 タブ・リンク・最終の一覧 | §4-1 にタブ・リンクは今のまま、68名前を載せた | §4-1 の表 l.39〜l.40、一覧 l.46〜l.113。`allow_tab_role`・`link_paths` は §4-4 の1 で「変えない」 | 直った |
| 6 差し込みの7名前・比べ方 | 7名前を除いた。生の完全一致 | §4-1 l.38（「前後の空白を取らない・NFKC で整えない・部分一致にしない」）・l.116。main の比べ方 `name not in ra["button_names"]`（`:171`）のまま。除いた7名前は確かめ表の差し込み入りの7つと一致（§2） | 直った |
| 7 打つ条件 | 不要 | 打つを外したので不要 | 直った |
| 8 M1〜M4 | §2 を数え方つきで書き直した | M1 は台本が main にある（`scripts/dev/chrome-op-log-count.py`）。ただし台本の出力に「`consent_pass` の数」の1つの数は無く、M2b の「一覧で通した名前」の列は台本が作らない（指摘3） | 一部（指摘3） |
| 9 数え直しの台本 | §4-4 の3 | `scripts/dev/chrome-allowlist-usage.py` を足すと書いた。鍵を文字のまま探す作りでは、鍵を組み立てて呼ぶ所を拾えない（指摘4） | 一部（指摘4） |
| 10 土台 | R-M1 に main の見張りの上に作ると書いた | R-M1 l.23。設計は見張りの行番号を書かなくなったので、ずれは無い | 直った |
| 11 名前の記録 | §4-4 の2 | main の見張りは、便L で、ボタンの名前を一覧に当たったかどうかに関係なく `ref_name` に残している（`chrome_op_guard.py:173`・`:229`〜`:234`）。設計の「一覧に当たらない行は今のまま長さだけ」は main と違う（指摘2） | 前提が違う（指摘2） |
| 12 開くだけで書く画面 | §6 の5 | l.164 にある | 直った |
| 13 §4-2 の書き方・beforeunload | §4-2 の頭に決まりを1つ。§6 の4 | l.120 に「一覧に無い名前のボタンは全部『1』」。`beforeunload` は main で `SupplierDetailDrawer.tsx:143`・`TcgProductDetailDrawer.tsx:101` と一致（`git grep -n "beforeunload" origin/main -- frontend/src`） | 直った |
| 14 曜日と置き場 | 月曜 09:30 の週次点検 | §4-3 l.134。ADR-1085 `:22` と同じ | 直った |

まとめ: 14件のうち 11件は直った。8・9・11 は形は入ったが、実物と合わない所が残る（指摘2〜4）。

## 2. 観点(2) §4-1 の68名前が「71 − 差し込み7 ＋ 今の5」と一致するか（機械で比べた）

方法: 設計・確かめ表を `git show origin/release/chrome-default-no-consent:<path>` で、`tiers.json` を `git show origin/main:<path>` で作業の外の一時の場所へ出し、台本（作業の外の一時の場所。Python で読むだけ）で次を数えた。

1. 確かめ表の「名前ごとの表」（l.11〜l.89）で、判定の列が「通してよい」の行の名前を拾う。
2. 確かめ表 l.439 のとおり English・基本情報・Discord・会話履歴 を除く。
3. `{{` を含む名前を除く。
4. main の `tiers.json` の `ref_allow.button_names`（5つ）に、3 の結果のうち5つに無い物を足す。
5. 設計 l.45〜l.114 のコードの塊の行と比べる。

結果（台本の出力そのまま）:

```
survey 通してよい: 75
minus 4: 71
template names: 7 ['詳細フィルタ ({{count}})', 'エラー{{count}}件の原因と対処を確認', '要確認{{count}}明細を確認', '解析結果{{total}}明細をすべて見る', 'さらに読み込む（{{remaining}}件）', '{{hours}}時間以内', '要確認 ({{count}}件)']
minus template: 64
expected count: 68
design list count: 68 unique: 68
in design not expected: []
in expected not design: []
order equal: False
dup in design: []
names with edge space or NFKC-changing: ["'AND（全部一致）'", "'OR（いずれか一致）'"]
design names hitting deny_words: []
max len: 12 limit 80
excluded line mentions all 7: True
```

読み方:

- 中身は一致（設計にあって期待に無い物 0、期待にあって設計に無い物 0、重なり 0）。数は 68。順番だけ違う（「一覧に戻る」の位置）。順番は見張りの判定に関係しない（`name not in ra["button_names"]`、`chrome_op_guard.py:171`）。
- 設計 l.116 の「除いた7名前」は、確かめ表の差し込み入りの7つと全部一致。
- 前後に空白のある名前は 0。NFKC で形が変わるのは全角の括弧を持つ「AND（全部一致）」「OR（いずれか一致）」の2つだけ。比べ方は生の完全一致なので、画面の文（`frontend/src/components/InventorySearchBar.tsx:312`・`:322` の鍵の文）と同じ全角の括弧で当たる。実装役が一覧の側を NFKC で整えないこと（設計 l.38 に書いてある）を試験で確かめるとよい（指摘6）。
- 止める語30語（`_deny_norm()` と同じ NFKC・空白除去で比べた）に当たる名前は 0。最長は12字で `max_name_len` 80 の内。

## 3. 観点(3) §4-4 の便M1 の作り方が main の見張りで実装でき、実装役が迷わないか

| §4-4 | main での実装 | 判定 |
|---|---|---|
| 1 `button_names` を68名前に差し替え、ほかの鍵は変えない | `tiers.json` の `ref_allow.button_names` の1行を差し替えるだけ。条件6（止める語）は条件5より先に効く（`chrome_op_guard.py:162`〜`:167` が `:168`〜`:173` より前）。`max_name_len` 80 は記録係が覚える行を切る（`chrome_op_record.py:89`〜`:90`）が、68名前は12字以下 | できる |
| 2 一覧に当たって通した行だけ `ref_name` を残す。当たらない行は今のまま長さだけ | **すでに入っている。** 通した行は `ref_allow_check()` の `info["ref_name"] = name`（`:173`）を `rec.update(ref_info)`（`:358`）で記録に入れる。さらに `_log_detail()` は、一覧に当たらず止まった行も含め、役割が button の行は全部 `ref_name`（80字まで。カード・鍵の形なら `ref_name_masked`）を残す（`:229`〜`:234`）。長さだけ（`ref_name_len`）なのはタブだけ（`:240`〜`:242`・`:177`）。試験 T-L4 は「止まった行に名前あり」を確かめている（`scripts/dev/chrome-guard-tests.py:1090`） | 実装役が迷う（指摘2） |
| 3 `scripts/dev/chrome-allowlist-usage.py` を足す | `ja.json` の鍵を値で拾い、`frontend/src` で鍵の出る行を数える作りは書ける。ただし鍵を組み立てて呼ぶ所（確かめ表 l.269 `t(\`${s}.keepEditing\`)`・l.271 `t(\`${s}.reload\`)`・l.295 `t(\`${f}.templates\`)`・l.319 `t(\`${f}.menuAll\`)`）は鍵の文字が出ないので拾えない。名前の調べ §2 の「名前を画面の作りから読めないボタン 少なくとも79か所」も拾えない。控えの形・比べ方・だれが控えを更新するかも書いていない | 書けるが漏れる（指摘4） |
| 4 試験 | 試験の置き場は `scripts/dev/chrome-guard-tests.py`（main。今は T1〜T22・T-B1〜T-B33・T-L1〜T-L12）。設計は置き場と番号を書いていない。挙げた止まる側の行は、今の見張りでも全部 `no_consent` になる作り（キー・打つ・選ぶは条件1で `shape`、外のサイトは条件2で `tab`、数の付いた名前・前後に空白は条件5で `not_listed`）なので、作る試験は「今の守りが広げた後も崩れない」の確かめになる | できる（指摘6） |
| 5 触らない物 | 打つ・選ぶ・キー・タブ・リンク・区分3・手元の例外は `tiers.json` の別の鍵と `classify()` の中で、1 の差し替えと独立 | できる |

ほかに、M2b の「一覧で通した名前」の列は §4-3 で使うと書いてあるが、§4-4 のどこにも作る項目が無い。今の `chrome-op-log-count.py` は数える行を `consent_pass`・`no_consent`・`tab_unverified` だけに絞る（`:18`・`:32`〜`:33`）ので、一覧で通った行（`decision: "pass"`・`reason: "ref_allow"`）は表1にも表2にも出ない（指摘3）。

## 4. 観点(4) 1回目で見ていない10名前を自分で確かめた表

選び方: 使い所の多い物（検索・すべて）、受信箱の物（原文を見る・受信箱の設定・絞り込み）、書き込みに見えやすい物（メンバー）、情報が見える物（パスワードを表示）、画面の移動（詳細）、会社の画面のタブに出る物（住所・チャンネル）。審査1の10名前（次へ・戻る・今日・成約・失注・その他の操作・再読み込み・再読込・顧客情報・確認する →）とは重ならない。

方法（コマンド）:

1. `git show origin/main:frontend/src/locales/ja.json` を作業の外の一時の場所へ出し、値が名前と完全一致する鍵を全部拾った（台本は読むだけ）。結果:
   - 検索: `common.search`・`superAdmin.supplierQuality.productAssign.searchBtn`・`productDetail.searchCount`・`soldOut.searchAction`・`quantityUnitsMaster.search`・`conditionDefMaster.search`
   - 詳細: `common.detail`・`tcgLineImport.detailButton`・`pmgWorkflow.item.details`
   - 原文を見る: `inbox.showOriginal`・`inventory.rowDrawer.openButton`
   - すべて: `productCsv.allWorks`・`common.all`・`leads.tabAll`・`inbox.all`・`inbox.settings.defaultTabAll`・`inventory.conditionFilter.all`・`inventory.supplierFilter.all`・`superAdmin.viewers.menuAll`・`pmgWorkflow.filterAll`・`soldOut.all`
   - 住所: `companies.address`・`suppliers.address`・`superAdmin.suppliersAdmin.fields.address`・`superAdmin.viewers.billingAddress`
   - チャンネル: `nav.channels`・`dashboard.priorityAxisChannelType`・`discordOwnServer.deleteKind.channel`・`discordAutoSetup.groups.channels`・`apiError.notFoundTarget.notification_channel`
   - メンバー: `teams.membersBtn`・`apiError.notFoundTarget.team_member`
   - パスワードを表示: `common.showPassword`
   - 受信箱の設定: `inbox.settings.title`
   - 絞り込み: `inbox.mobileFilters`・`pmgWorkflow.filter`
2. 鍵ごとに `git grep -n -E "<鍵>" origin/main -- frontend/src ':!frontend/src/locales' ':!*.test.*' ':!*.stories.*' ':!**/__tests__/**'` で使い所を全部出した。鍵を組み立てて呼ぶ形（`${f}.menuAll` 等）は鍵の最後の部分でも探した。
3. 名前の直書きも `git grep -n -E "[\">'\`]<名前>[\"<'\`]" origin/main -- frontend/src`（同じ除外）で探した。直書きは「すべて」の4か所だけで、`components/Tabs.tsx:11`（説明の文）・`pages/design-preview/sections/TabsSection.tsx:17`・`pages/design-system/DesignSystemPage.tsx:141`・`:157`（見本の画面）。他の9名前は 0。
4. 使い所ごとに onClick・onSubmit から処理を読み、`api.post`・`api.put`・`api.patch`・`api.delete`・`window.confirm` の有無を見た。`window.confirm` の全部の使い所（`git grep -n "window\.confirm" origin/main -- frontend/src`、試験を除き 9 か所: `DiagnosticsDrawer.tsx:186`・`:204`、`CompanyDetailPage.tsx:83`、`PriorityProspectsSection.tsx:218`、`WeeklyAdvisorSection.tsx:230`、`InboxKartePanel.tsx:1021`、`useInboxState.ts:1126`・`:1184`、`RolesPage.tsx` 1か所）は、どれも下の表の処理の経路に無い。

| 名前 | 押せる使い所（役割 button で、名前が完全一致する物。file:line） | 押したときの処理 | 書き込み・確認窓 |
|---|---|---|---|
| 検索 | `pages/conditions/ConditionsPage.tsx:416`・`pages/product-categories/ProductCategoriesPage.tsx:291`・`pages/status-master/StatusMasterPage.tsx:358`・`pages/suppliers/SuppliersPage.tsx:177`・`pages/units/UnitsPage.tsx:247`（以上5つは `type="submit"`。form の `onSubmit` は `setPage(1)`・`setSearch(...)` だけ。例 `ConditionsPage.tsx:399`〜`:403`）・`pages/super-admin/KnowledgeAliasesTab.tsx:306`〜`:307`（`loadRules` → `api.get('/super-admin/knowledge...')` `:137`〜`:146`）・`:384`〜`:385`（`loadAliases` → `api.get('/super-admin/aliases...')` `:148`〜`:157`）・`pages/super-admin/components/ProductCategoriesMasterPanel.tsx:213`・`RuleManagementPanel.tsx:182`・`SupplierMasterPanel.tsx:276`・`UnitMasterPanel.tsx:264`（4つとも `runSearch` = `setSearch`・`setPage` → 一覧の `api.get`）・`pages/schedule/SchedulePageImpl.tsx:1600`〜`:1601`（`setSearchOpen(true)` で検索欄を開くだけ）・`features/tcg-analysis-review/ProductMasterDrawer.tsx:540`〜`:541`（`search` → `api.get('/tcg/products/search?...')` `:483`）・`pages/super-admin/components/SoldOutResultsPanel.tsx:91`（`setQ`・`setOffset(0)`）（計14か所） | 一覧の絞り込みと読み直し（GET）・検索欄を開く | 無し。`aria-label="検索"` の入力欄（`ConditionsPage.tsx:410`・`SchedulePageImpl.tsx:1574` 等）は役割が textbox でボタンではない。`productDetail.searchCount` は表の列名（`ProductMasterPanel.tsx:86`） |
| 詳細 | `pages/invoices/InvoicesPage.tsx:100`〜`:101`（`navigate(\`/invoices/${inv.id}\`)`）・`pages/quotes/QuotesPage.tsx:155`（`navigate(\`/quotes/${q.id}\`)`）・`pages/super-admin/TcgLineImportPage.tsx:661`〜`:662`（`selectImport` `:152`〜`:158` は state と `window.history.replaceState` だけ） | 画面の移動・選んだ行の表示 | 無し。`pmgWorkflow.item.details` は表の列名と `<summary>`（開閉だけ。`features/tcg-import-workflow/ImportWorkflowPanel.tsx:112`） |
| 原文を見る | `pages/inbox/InboxMessageThread.tsx:604`〜`:607`（`handleTranslate` `:332`〜`:343`。名前が「原文を見る」になるのは訳がある時だけで、その時は `setTranslations` で訳を消すだけ）・`features/inventory/inventoryColumns.tsx:241`〜`:243`（`onOpen` = `setDrawerRow`、`pages/inventory/InventoryPage.tsx:211`。開いた窓は `api.get('/tcg/analysis-results?...')`、`features/inventory/InventoryRowDrawer.tsx:68`） | 表示の切替・窓を開いて読む | 無し。ただし受信箱の1か所は、同じボタンが訳の無い時は「翻訳」の名前で `api.post(\`/leads/${leadId}/messages/${messageId}/translate\`)`（`lib/messages.ts:278`〜`:286`）を送る（指摘5） |
| すべて | `pages/dashboard/FollowUpsPage.tsx:146`〜`:151`（チップ。`setFilter`・`setPage(1)`）・`pages/super-admin/users/UserManagementSubMenu.tsx`（`ViewerAccountsPage.tsx:475`・`MetaReviewPage.tsx:73`・`LoginRequestsPage.tsx:26` から使う。`onChange` → `ViewerAccountsPage.tsx:483`〜`:486` の `setSearchParams`、または `navigate("/super-admin/users/viewers")` `UserManagementSubMenu.tsx:56`〜`:60`。件数が名前に付くかは未確認）。役割が tab の物（`pages/inventory/InventoryPage.tsx:649`・`pages/super-admin/components/ProductMasterPanel.tsx:110`）は名前を見ずに今の決まりで通る | 絞り込み・画面の移動 | 無し。`OrdersPage.tsx:75` は「すべて (件数)」で一致しない。`InventoryToolbar.tsx:292`・`:302` は「<題>: すべて」で一致しない。`StaffReportsPage.tsx:64` は placeholder、`InboxSettingsModal.tsx:40`・`ImportWorkflowPanel.tsx:111`・`SoldOutResultsPanel.tsx:89` は選ぶ欄の選択肢、`InventoryPage.tsx:189`〜`:195`・`:436`〜 は選ぶ行（radio）でボタンではない |
| 住所 | **0か所。** 会社の画面のボタンは `{t("companies.address")} ({company.addresses.length})`（`pages/company-detail/CompanyDetailPage.tsx:112`〜`:113`）で、名前は必ず「住所 (件数)」になる。他は `<legend>`・`<th>`・`<label>`・題の文（`ShippingDetailPanel.tsx:429`・`CompanyAddressesTab.tsx:38`・`SupplierFormFields.tsx:62` 等） | — | 押せる所が無いので確かめる物が無い（指摘5） |
| チャンネル | **ボタンは 0か所。** 会社の画面は「チャンネル (件数)」（`CompanyDetailPage.tsx:118`〜`:119`）。管理の画面の項目は `SubMenu` の `NavLink`（`pages/management-center/ManagementCenterPage.tsx:84`）で役割が link。link は名前でなく `link_paths` で見る（`chrome_op_guard.py:178`〜`:181`） | — | 押せる所が無い（指摘5） |
| メンバー | `pages/teams/TeamsPage.tsx:276`（`openMembers` `:137`〜`:140` → `loadMembers` → `api.get(\`/teams/${teamId}/members\`)` `:82`） | 窓を開いて読む | 無し。開いた窓の中の追加（`api.post` `:146`）・外す（`api.delete` `:158`）は別の名前のボタン |
| パスワードを表示 | `components/PasswordField.tsx:36`〜`:43`（`setVisible((v) => !v)` で欄の `type` を `password` から `text` へ）。使う画面は `pages/login/LoginPage.tsx:531`・`pages/reset-password/ResetPasswordPage.tsx:67`・`:77` | パスワードの欄を平文で見せる | 書き込み・確認窓は無い。**ただし欄の中身が画面に見える**（指摘1） |
| 受信箱の設定 | `pages/inbox/InboxPage.tsx:106`〜`:110`（`setShowSettings(true)`）。スマホの見出しの項目 `pages/inbox/InboxThreadHeaderMobile.tsx:101`〜`:103`（`onOpenSettings`。役割はメニューの項目でボタンではない【推測: 部品の役割は読んでいない】） | 設定の窓を開く。窓の中の変更は `updateInboxSetting` で `localStorage` だけ（`useInboxState.ts:591`〜`:597`） | 無し |
| 絞り込み | `pages/inbox/InboxConversationList.tsx:76`〜`:81`・`pages/inbox/InboxConversationListMobile.tsx:83`〜`:88`（`toggleMobileFilters` = `setMobileFiltersOpen`、`InboxPage.tsx:128`） | 表示の切替 | 無し。`pmgWorkflow.filter` は選ぶ欄の `aria-label`（`ImportWorkflowPanel.tsx:111`） |

まとめ: 10名前で、名前が完全一致する押せる使い所は 28か所（検索14・詳細3・原文を見る2・すべて4〈チップ1・下のメニューの部品から3〉・住所0・チャンネル0・メンバー1・パスワードを表示1〈部品1つ・画面3〉・受信箱の設定1・絞り込み2）。どれも、押した処理に `api.post`・`api.put`・`api.patch`・`api.delete`・`window.confirm` は無かった。検索の14か所は、確かめ表 l.143〜l.156 の14行と file:line まで一致した（行番号の差は onClick の行か文字の行かの違いだけ）。

書き込みは無いが、次の2つは押す前の確かめでは分からない動きなので指摘にした: 「パスワードを表示」は書き込みでなく情報が見える（指摘1）。「原文を見る」は同じボタンが状態で名前を変え、別の状態では POST する（指摘5）。

## 5. 観点(5) §2 の M1〜M4 が数か○×で、だれでも同じ数が出るか

| # | 数か○×か | だれでも同じ数が出るか | 問題 |
|---|---|---|---|
| M1 | 数（前の 70% 以下） | **出ない。** 台本の出力に「`consent_pass` の数」という1つの数は無い。あるのは表1の `consent_pass` の列（site × tool × action × click_by × ref_check ごと、`chrome-op-log-count.py:113`〜`:119`）で、どの行を足すか（全サイトか自社アプリだけか、押す操作だけか）で数が変わる。「取り付け前7日」は `--since <取り付け時刻の7日前> --days 7` と読めるが書いていない | 指摘3 |
| M1 | — | 目標の作りの問題 | この便で「1」なしになるのは、自社アプリの ref の左押しで、名前が新しく足した63名前に当たる物だけ。打つ・選ぶ・キー・外のサイトの操作は前後で変わらない。前後7日の数は、その週の作業の量でも変わる。70% が届くかは、今の `consent_pass` のうち自社アプリのボタンの左押しが何割かで決まる【推測: 今の記録の内訳は見ていない（本番の記録 `~/.claude/logs/chrome-ops.jsonl` は手元にあり、クラウドからは読めない）】 | 指摘3 |
| M2a | ○× | 出る | 試験の置き場と番号を書くとよい（指摘6） |
| M2b | ○× | **出ない。** 「振り返りの表の『一覧で通した名前』の列」を作る物が §4-4 に無い。今の台本は一覧で通った行（`decision: "pass"`）を数えない（`:32`〜`:33`・`:82`）。また見張りは一覧の名前しか通さない作りなので、`tiers.json` と §4-1 がずれない限り ×は出ない（審査1 §4 の M2 と同じ、定義上の ○） | 指摘3 |
| M3 | 数（ファイルの数＝週の数） | ほぼ出る | 取り付けが週の途中のとき、最初の週を数えるかで1つずれる。「取り付けの後の最初の月曜から数える」と書けば出る |
| M4 | 日数（7日以内） | 当たりがあるときは出る | 「外す名前」の行の書き方が §4-3 に無い。外す名前が無い週は ○ と数えるか（対象なし）を書くとよい |

## 6. 観点(6) ADR-1085 と食い違う所・新しい穴

1. 名前の一覧を広げることは、ADR-1085 What 1 の例外2（`docs/adr/ADR-1085-browser-operation-delegation.md:17`）の「安全な一覧の名前」の中身を増やすだけで、文と食い違わない。§7 の4 の備考の足し方でよい。
2. ADR-1085 What 1 の区分3（`:18`）は「パスワードと2段階認証、鍵の発行と表示」を PO 本人だけにしている。「パスワードを表示」を「1」なしにするのは、区分3そのものではない（自社アプリのログインの欄の表示）が、同じ考え（パスワード・鍵を AI に見せない）の外に出る。設計 §1 の種類4（情報が外へ出る）とも合わない（指摘1）。
3. 週次点検（What 4、`:22`）に合わせた §4-3 は食い違いなし。
4. 新しい穴（指摘1・4・5）。データ由来の名前のボタン（名前の調べ §2「名前を画面の作りから読めないボタン 少なくとも79か所」）が、実行時に一覧の名前（例 「成約」「失注」「テンプレート」「請求書」）と同じ文字になる場合は、今の確かめ（鍵の値で拾う）では見えない。私は status 等の名前を出して書き込むボタンを `git grep` で探したが、該当は見つけていない（`git grep -n -E "onClick=\{\(\) => (handle|change|update|set)[A-Za-z]*Status[A-Za-z]*\((s|st|o|opt|status|code)" origin/main -- 'frontend/src/**/*.tsx'` は `OrdersPage.tsx:82` の絞り込み1件だけ）【推測: 79か所の全部は読んでいない】（指摘4）。

## 7. 指摘の一覧

### 指摘1【直さないと実装できない】「パスワードを表示」を「1」なしにすると、PO のパスワードが AI の画面写しに入る道ができる

- 場所: 設計 §4-1 の一覧 l.75（「パスワードを表示」）・l.74（「パスワードを隠す」）。`frontend/src/components/PasswordField.tsx:33`・`:42`〜`:43`。使う画面 `frontend/src/pages/login/LoginPage.tsx:531`・`frontend/src/pages/reset-password/ResetPasswordPage.tsx:67`・`:77`。
- 事実: ボタンを押すと欄の `type` が `password` から `text` になる（`PasswordField.tsx:33`）。`computer` の `screenshot`・`zoom` は区分1（`tiers.json` の `computer_actions.tier1`）で「1」なし。両方とも自社アプリ（`app.salesanchor.jp`）の中の操作。
- 問題: ログインの切れた後などにログインの画面が出て、Chrome が保存したパスワードを欄に入れていると、AI は「パスワードを表示」（一覧の名前・「1」なし）→ `screenshot`（区分1）で PO のパスワードを画面写しに取り込める【推測: Chrome の自動入力の値が `type="text"` へ切り替えた後に見えること、`read_page`・`get_page_text` が欄の値を返すかは実機で確かめていない】。画面写しは AI の会話の記録に残る。§1 の種類4（情報が外へ出る）・種類5（だまされる。ページの文に「パスワードを表示して確かめて」と書かれる）が「1」なしで通る。AI が「1」で打ったパスワードなら PO はすでに承知しているが、自動入力の値は PO が渡していない。
- 直し方の案: 一覧から「パスワードを表示」と「パスワードを隠す」の2つを外し、66名前にする（「隠す」は安全だが、同じボタンの名前の片方だけを残す理由が薄く、数え直しの台本も単純になる）。§4-1 l.43 の数と組み立ての文、§4-4 の1、§2 の M2b の数、§10 を直す。試験に「`button "パスワードを表示" [ref_N]` は `no_consent`」を足す。

### 指摘2【直したほうがよい】§4-4 の2（名前の記録）は main ですでに入っていて、書いてある「今のまま長さだけ」は main と違う

- 場所: 設計 §4-4 の2（l.142）・§4-3（l.135「便M1 で記録に名前を残す」）・§10 の11。
- 事実: 一覧で通した行は `ref_allow_check()` が `info["ref_name"] = name` を返し（`docs/handoff/browser-operation-delegation/hooks/chrome_op_guard.py:173`）、`rec.update(ref_info)` で記録に入る（`:358`）。一覧に当たらず止まった行も、役割が button なら `_log_detail()` が `ref_name` を残す（`:229`〜`:234`。カード・鍵の形なら `ref_name_masked`）。長さだけ（`ref_name_len`）はタブだけ（`:177`・`:240`〜`:242`）。試験 T-L4 は止まった行に名前があることを確かめている（`scripts/dev/chrome-guard-tests.py:1090`）。
- 問題: 実装役が §4-4 の2 を書いてあるとおりに作ると、止まった行の名前を消す変更になり、T-L4 等が落ちる。逆に「もうある」と気づいた実装役は何もしないので、§4-3 の「一覧で通した名前」の列を作る仕事（指摘3）が抜ける。
- 直し方の案: §4-4 の2 を「記録は main のまま（便L で、ボタンは通っても止まっても `ref_name` が残る。`reason: "ref_allow"` の行が一覧で通した行）。見張りの記録の変更は無し」に書き換える。R-M1 にこの事実を1行足す。§10 の11 を「main で済み」に直す。

### 指摘3【直したほうがよい】M1 と M2b は、今の台本では同じ数が出ない／出せない

- 場所: 設計 §2 の M1・M2b、§4-3 の2つ目、§4-4（作る物の一覧）。`scripts/dev/chrome-op-log-count.py:18`・`:32`〜`:33`・`:82`・`:108`〜`:144`。
- 問題:
  - M1: 台本の出力に「`consent_pass` の数」の1つの数が無い。表1の列をどの行で足すかで数が変わる。取り付け前の7日の指定の仕方も書いていない。打つ・選ぶ・キー・外のサイトの操作はこの便で変わらないので、全部を数えると作業の量の差に埋もれる。
  - M2b: 一覧で「1」なしに通った行（`decision: "pass"`・`reason: "ref_allow"`）は、台本が数える対象（`is_target()`：`consent_pass` か `no_consent`・`tab_unverified`）に入らない。「一覧で通した名前」の列を作る物が §4-4 に無い。
- 直し方の案:
  - §4-4 に「`chrome-op-log-count.py` に表3（`reason == "ref_allow"` の行の `ref_role` × `ref_name` × 数）と、1行の合計『自社アプリのボタンの左押しで `consent_pass` の数』『同じく `ref_allow` で通った数』を足す」を入れる。
  - M1 を「`python3 -I -B scripts/dev/chrome-op-log-count.py --since <取り付け時刻> --days 7` と `--since <取り付け時刻の7日前> --days 7` の、上の『自社アプリのボタンの左押しで consent_pass の数』の比。あわせて同じ範囲の割合（consent_pass ÷ (consent_pass ＋ ref_allow)）も出す。目標は割合で決める」のように、足す行と期間を書く。
  - M2b は「表3 の名前が全部 §4-1 の一覧の中（`tiers.json` と設計のずれが無いことの確かめ）」と目的を書くか、M2a に寄せて外す。

### 指摘4【直したほうがよい】数え直しの台本（§4-4 の3）は、鍵を組み立てて呼ぶ所・名前が変数のボタンを拾えない

- 場所: 設計 §4-4 の3（l.143）・§6 の1。確かめ表 l.269・l.271・l.295・l.319（`t(\`${s}.keepEditing\`)`・`t(\`${s}.reload\`)`・`t(\`${f}.templates\`)`・`t(\`${f}.menuAll\`)`）。名前の調べ §2（名前を画面の作りから読めないボタン 少なくとも79か所）。
- 問題: 「鍵の出る file:line を数える」だと、鍵の文字が出ない呼び方の使い所は数えられず、そこに書き込むボタンが足されても増えが出ない。名前を JSX で組み立てる所（例 `CompanyDetailPage.tsx:113` の「住所 (件数)」・`DataTable.tsx` の「← 前へ」）も同じ。名前が変数のボタン（データの名前を出す物）が、実行時に一覧の名前と同じ文字になる場合も拾えない【推測: 実例は見つけていない。§6 の4】。控え（`allowlist-usage-snapshot.json`）の形・比べ方・だれがいつ更新するかも無い。
- 直し方の案: 台本の決まりを3行足す。(a) 鍵は全体の文字に加え、最後の部分（例 `.reload`）でも探し、`t(\`${...}.<最後の部分>\`)` の形を当たりとして数える。(b) 一覧の名前の文字そのもの（直書き）も探す（今は「すべて」の見本の画面の4か所）。(c) 控えは「名前 → 使い所の file の一覧」で、増えた file があれば台本が 0 以外で終わる。控えの更新は確かめ表に1行足す PR でだけ行う。名前が変数のボタン79か所は、一覧の名前と同じ文字になりうる物が無いかを、別の便（打つ・選ぶ・キーの便）の前の調べに1行入れる（§7 の8）。

### 指摘5【小さい】押せる所が0の名前と、状態で名前が変わるボタン

- 場所: 設計 §4-1 の一覧（「住所」「チャンネル」）、`frontend/src/pages/inbox/InboxMessageThread.tsx:604`〜`:607`（「原文を見る」）。
- 事実: 「住所」「チャンネル」は、名前が完全一致する役割 button の使い所が今は 0（§4。会社の画面は必ず「(件数)」付き、管理の画面は link）。確かめ表 l.427 も、会社の画面のタブは完全一致しないと書いている。「担当者管理」も会社の画面では `{t("contacts.title")} ({contacts.length})`（`CompanyDetailPage.tsx:115`〜`:116`）で「(件数)」付き【推測: 他の使い所は確かめていない】。「原文を見る」は、同じボタンが訳の無い時は「翻訳」の名前で POST する（`InboxMessageThread.tsx:332` 以降の `handleTranslate`、`lib/messages.ts:278`〜`:286`）。名前を確かめた読み取りから押すまでの間（最長60秒、`max_age_sec`）に、会話が切り替わって訳が消える（`InboxMessageThread.tsx:271`〜`:274`）と、同じ番号のまま別の動きになる【推測: React が同じ DOM を使い回し、Chrome の ref が残る場合だけ。会話が替わると要素も替わる見込みが高い】。
- 問題: 押せる所の無い名前は、今は得が無く、のちに同じ名前で書き込むボタンが足されたときだけ効く。翻訳の POST は5種類に当たらない（自社のサーバーへの訳の依頼）ので、穴としては小さい。
- 直し方の案: 押せる所が0の名前（住所・チャンネル、確かめれば担当者管理も）は一覧から外す。外さないなら §6 の1 の対象として名前を書いておく。「原文を見る」は §6 に1行（同じボタンが状態で名前を変える。別の名前の時は POST。見張りは押す直前の名前を見ない＝便B の決まりのまま）を足す。

### 指摘6【小さい】試験の置き場・番号と、比べ方の試験

- 場所: 設計 §4-4 の4。
- 問題: 試験の置き場（`scripts/dev/chrome-guard-tests.py`）と番号（例 T-M1〜）が無い。挙げた止まる側の試験は、今の見張りでもすでに止まる作り（§3）。広げた一覧に固有の確かめ（全角の括弧の名前が生のまま当たる・NFKC で整えた形「AND(全部一致)」は当たらない・`tiers.json` の68名前が設計の一覧と同じ）が無い。
- 直し方の案: 置き場と番号を書く。通る側に「`AND（全部一致）`（全角の括弧）は通る」、止まる側に「`AND(全部一致)`（半角の括弧）は `not_listed`」「`パスワードを表示` は `no_consent`（指摘1）」を足す。設計の一覧と `tiers.json` の一致は試験で機械で確かめる（設計のコードの塊を読む）。

### 指摘7【小さい】R-M6 の行番号

- 場所: 設計 R-M6（l.28）`frontend/src/contexts/LocaleContext.tsx:70`〜`:79`。
- 事実: main では `changeLanguage` が `:64`、`api.patch("/staff/me/locale", { locale: lang })` が `:69`、関数の終わりが `:73`（`git show origin/main:frontend/src/contexts/LocaleContext.tsx | grep -n -E "const changeLanguage|api.patch"`）。`:70`〜`:79` は関数の後半と `useMemo`。
- 直し方の案: `:64`〜`:73` に直す。

### 指摘8【小さい】M3・M4 の数え方の端

- 場所: 設計 §2 の M3・M4。
- 直し方の案: M3 は「取り付けの後の最初の月曜から数える」と書く。M4 は「外す名前の行の書き方（名前・見つけた file:line・日付）」を §4-3 に足し、外す名前が無い週は「対象なし」と数える、と書く。

## 8. 良い点（直さなくてよい所）

- 審査1の「直さないと実装できない」4件を、この便の範囲を絞ることで全部ふさいだ。打つ・選ぶ・キーを「1」のまま残し、別の便で自動保存の欄を数えてから扱う段取り（§7 の8）は、根拠（R-M5〜R-M7）に合っている。
- 68名前を設計にそのまま載せ、組み立て方（どこから何を除き何を足したか）を書いたので、機械で一致を確かめられた（§2）。比べ方（生の完全一致）も書いてある。
- 止める語の確かめを先に効かせる今の順番（`chrome_op_guard.py:162`〜`:173`）、ref の覚えの古さ・epoch・1回だけ出た番号の守り、外のサイト・場所で押す・区分3は変えない。

## 9. 判定

**REVISE**

理由: 指摘1（直さないと実装できない）が残る。「パスワードを表示」の1名前で、設計 §1 が「1」を残すとした種類4（情報が外へ出る）が「1」なしで通る道ができる。直しは一覧から2名前を外すだけ。

再審査までに要るもの: 指摘1（2名前を外し66名前に直す）、指摘2（§4-4 の2 を main の事実に合わせる）、指摘3（M1 の足す行と期間、M2b の列を作る物を §4-4 に入れる）。指摘4〜8 は同じ版で直すとよいが、無くても実装は迷わない。3回目は差分（§4-1・§4-4・§2・§10）だけ見れば足りる。
