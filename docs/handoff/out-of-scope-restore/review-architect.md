# review-architect: 受信箱の「対象外」— 既存顧客の確認・アーカイブ表示・戻す道

## 判定: REVISE

- 審査役: architect（読むだけ・クラウド）／審査日: 2026-11-29
- 審査した物: `docs/handoff/out-of-scope-restore/design.md`・`recon.md`（全文）、`docs/adr/ADR-1091-customer-conversion-three-conditions.md` What 9・10（:39-40）と受入条件（:70-71）
- 基準: worktree `release/out-of-scope-restore`（`origin/main` `ae739b855` に `3a8d1e34f` を取り込み）。file:line はこの worktree の物
- 理由: High が 1 件ある（H1: 対象外から「失注」へ変えると、入れた失注の理由を残したまま既存顧客に書き換わる）

## 1. recon の事実の照合（1 件ずつ）

| recon の場所 | 書かれた事実 | 実物 | 結果 |
|---|---|---|---|
| §2-1 | `useInboxState.ts:1047-1056` `handleExclude` は確認なしで PATCH し行を消す | `frontend/src/pages/inbox/useInboxState.ts:1047-1056` 同じ（:1051 PATCH・:1052 filter・:1054 開いた会話を閉じる） | 合う |
| §2-1 | `:1105-1111` `handleBulkExclude` は確認なし | `useInboxState.ts:1105-1111` 同じ（:1107 `Promise.all`） | 合う |
| §2-1 | 削除は `window.confirm`（`:1058-1067`・`:1113-1120`） | `useInboxState.ts:1061`・`:1114` | 合う |
| §2-1 | PC メニュー `InboxMessageThread.tsx:501-505` | `frontend/src/pages/inbox/InboxMessageThread.tsx:501-505`（:502 `handleExclude()`） | 合う |
| §2-1 | PC 一括 `InboxConversationList.tsx:138-140` | `frontend/src/pages/inbox/InboxConversationList.tsx:138-140` | 合う |
| §2-1 | スマホ長押し `InboxConversationListMobile.tsx:53-56`・一括 `:161-163` | `frontend/src/pages/inbox/InboxConversationListMobile.tsx:53-56`・`:161-163` | 合う |
| §2-1 | 渡す所 `InboxPage.tsx:142`・`:154`・`:208` | `frontend/src/pages/inbox/InboxPage.tsx:142`・`:154`・`:208` | 合う |
| §2-1 | `leads.py:543-551` 既存顧客「へ」は 422、「から」は通す | `backend/app/routers/leads.py:544-552`（注釈 :544・条件 :545-548・422 :549-552） | 中身は合う。行が 1 行ずれ（L1） |
| §2-2 | `inbox.types.ts:26` アーカイブは古い 2 つの名前 | `frontend/src/pages/inbox/inbox.types.ts:26` 同じ | 合う |
| §2-2 | 正本 `leadStatus.ts:16`・`schemas/lead.py:39` は `out_of_scope` だけ | `frontend/src/constants/leadStatus.ts:16`・`backend/app/schemas/lead.py:39` | 合う |
| §2-2 | `useInboxState.ts:753-758` タブは段階で絞るだけ | `useInboxState.ts:753-758`（:756 `STATUS_TABS.find`・:758 `includes`） | 合う |
| §2-2 | `inbox.types.ts:37` 未返信から外す段階も古い名前 | `inbox.types.ts:37` 同じ。使う所 `useInboxState.ts:767` | 合う |
| §2-2 | `meta_inbox.py:871-` 段階で絞らず `l.status AS lead_status` | `backend/app/routers/meta_inbox.py:871`（`@router.get`）・:963 `l.status AS lead_status`・:980 `WHERE lat.rn = 1` のみ | 合う（ただし :982 `LIMIT :limit OFFSET :offset` がある・L4） |
| §2-3 | `git grep out_of_scope frontend/src` は §2-2 の 2 行と表示の定義だけ | ほかに `useInboxState.ts:1051`・`:1107`（送る値）、`leadStatus.ts:16`、`InboxKartePanel.tsx:385`（注釈）、試験 `karteLayout.test.ts:57`・`InboxKartePanel.actionBar.test.tsx:65` も出る | 言い方が不正確（L2）。「戻すボタンは無い」という結論は合う |
| §2-3 | `update_lead`（`leads.py:494-776`）は `promote_lead_if_customer` を呼ばない | `leads.py:494-775` の中に呼び出しなし（呼ぶのは :3294 統合だけ） | 合う |
| §2-3 | 判定は `customer_conversion.py:75-148` の 1 か所・SAVEPOINT・`auto_convert` | `backend/app/services/customer_conversion.py:75-148`（:95 `begin_nested`・:113-119 UPDATE・:127 `auto_convert`・:140-148 失敗は False） | 合う |
| §2-4 | 本番の数 | この審査は本番に触らないため照合しない | 未確認（審査の範囲外） |
| §2-5 | `ConfirmModal`（`danger`・`confirmLoading`）・`InboxKartePanel.tsx:15`・`:282` | `frontend/src/components/ConfirmModal.tsx:12`・`:16`、`InboxKartePanel.tsx:15`・`:282` | 合う |
| §2-5 | `icons.tsx:355-370` `INBOX_ACTION_ICONS`・solid 取り込み `:32-54` | `frontend/src/constants/icons.tsx:355-371`・`:32-54` | 中身は合う。閉じは :371（L1） |
| §2-6 | 確認を `useInboxState.ts`・`InboxPage.tsx` に置けばスマホでも出る | §4 の (4) を参照 | 合う |

## 2. 指摘

### High

| # | 場所 | 事実 | 直し方 |
|---|---|---|---|
| H1 | design §3-1（`update_lead` に足す呼び出しの条件「新しい段階が `out_of_scope` 以外」）・ADR-1091 What 9（:39） | `promote_lead_if_customer` は今の段階を問わず `status <> 'existing_customer'` なら書き換える（`customer_conversion.py:113-119`）。`update_lead` で `out_of_scope`→`lost` は失注の理由を必須にし（`leads.py:553-571`）、`deal_close_reasons` に行を入れる（`leads.py:619-643`）。§3-1 をそのまま実装すると、3 条件がそろった人を編集画面で対象外→失注にしたとき、理由の行は残ったまま段階だけ `existing_customer` に書き換わり、返事も既存顧客になる。人が選んだ失注が黙って消える。既存顧客→失注は確かめ直さない（`leads.py:544-552` は「へ」だけ止める）ので、前の段階が対象外かどうかで失注の結果が変わる。K1〜K9 にこの場合の試験が無い | 呼ぶ条件を「前が `out_of_scope` で、新しい段階が `lead`・`negotiating`・`follow_up_short`・`follow_up_long` のどれか」に絞る（`lost` は除く）。ADR-1091 What 9 の「他の段階へ」を同じ言い方に直す。受入条件に K10「3 条件がそろった人を対象外から失注にすると、失注のまま・auto_convert の記録なし（サーバーの試験・PostgreSQL）」を足す。失注も既存顧客に寄せたいなら、理由の行の扱いを含めて PO に選んでもらう（未解決 U1） |

### Medium

| # | 場所 | 事実 | 直し方 |
|---|---|---|---|
| M1 | design §3-2 `handleRestore`・§3-3 `InboxMessageThread` | 戻した後も会話は開いたまま。カルテは `leadDetail` を使い（`InboxPage.tsx` から `InboxKartePanel` に `leadDetail` を渡す）、最初のタブは開いた時の段階で決まる（`useInboxState.ts:660-661` `getKarteLayout(conv?.lead_status)`）。§3-2 は一覧の行の `lead_status` しか書き換えないので、カルテ・メニューの見え方が古い段階のまま残る。商談化は `loadLeadDetail` と一覧の書き換えの両方をしている（`useInboxState.ts:998-1003`） | `handleRestore` は成功後に `await loadLeadDetail(leadId)`（開いている人のとき）と一覧の書き換えの両方をする。段階が変わったらカルテのタブを `getKarteLayout(新しい段階).tabs[0]` に合わせるかを決めて書く。試験に「戻した直後にカルテの段階が新しい値」を足す |
| M2 | design §3-2 `handleExclude(target?)`・§3-3 戻すボタンの出し分け | 段階を読む所が書かれていない。`selectedConversation` は今の一覧の写しから引く（`useInboxState.ts:884-887`）ので、一覧に無い人（URL から開いた・ページの外）では null。そのとき確認が出ない・戻すボタンが出ない | 段階は「一覧の行の `lead_status`、無ければ開いている人の `leadDetail.status`」の順で読む、と書く。どちらも無いときは確認を出す側に倒す（既存顧客かもしれない人に黙って送らない） |
| M3 | design §3-2 `confirmExclude()` | 単独と一括のどちらから来たかを状態に持っていない。§3-2 は「一括の選択は空にする」「開いていた会話は閉じる」と書くが、単独から来た時に選択を空にするのは今の `handleExclude`（:1047-1056）に無い動き。送る途中の失敗（`Promise.all` の拒否）で `excludeSaving` を戻す書き方も無く、確定ボタンが回り続けうる。今の `handleBulkExclude` は失敗を受けない（:1107） | `excludeConfirm` に `source: "single" \| "bulk"` を足し、選択を空にするのは `bulk` だけ。`confirmExclude` は `try/finally` で `excludeSaving` を必ず戻す。失敗時は確認を閉じ、行は書き換えない（今の対象外と同じ「サーバーを正とする」）と書く。試験に「失敗したら段階は書き換わらず回り続けない」を足す |
| M4 | design §1 K9 | 「テナントごとの段階ごとの人数が同じ」は、本番では新しい問い合わせ・入金で人数が動く（recon §2-4 はある時点の数）。反映と無関係な増減で × になり、○×で決まらない | K9 を「反映の後、監査記録 `auto_convert` の `via = leave_out_of_scope` が、実際に戻した人の数と同じ（反映直後は 0 件）。`out_of_scope` 段階の人数が反映の前後で同じ」のように、今回の変更だけで動く物で書き直す |

### Low

| # | 場所 | 事実 | 直し方 |
|---|---|---|---|
| L1 | recon §2-1・§2-5 | `leads.py:543-551` は実物 :544-552、`icons.tsx:355-370` は実物 :355-371 | 行番号を直す |
| L2 | recon §2-3 | grep の結果の言い方が実物と合わない（§1 の表） | 「受信箱の画面の部品に戻すボタンは無い」と言い切る形に直し、grep の出た行を全部書く |
| L3 | design §3-3 アイコン | 登録には取り込み（:32-54）に加え、`hi()` で包む行（例 `icons.tsx:130` `const ArchiveBox = hi(ArchiveBoxIcon)`）が要る。`@heroicons/react` は 2.2.0（`frontend/package-lock.json:1385-1386`）。この worktree には `node_modules` が無く、`ArrowUturnLeftIcon` の有無は手元で確かめていない | 手順に「`const ArrowUturnLeft = hi(ArrowUturnLeftIcon)` を足して `INBOX_ACTION_ICONS.restore` に入れる」を書く。実装の最初に `npm ci` 後の型検査で有無を確かめる |
| L4 | design §3-2・K5 | 一覧は `LIMIT/OFFSET` で区切って返す（`meta_inbox.py:982`）。アーカイブのタブは読み込んだ分の中だけを絞る（`useInboxState.ts:753-758`）。今回の変更と関係なく前からある形 | K5 は「読み込んだ一覧の中で」と書き添える。古い対象外の人を全部見せたい要望が出たら別の便にする |
| L5 | design §3-4 en の `{{count}}` | i18next は `count` を渡すと `_one`/`_other` の鍵を探し、無ければ元の鍵を使う。1 人のとき en が「1 of the selected people are」になる | en に `_one`・`_other` を足すか、数に左右されない文に直す（ja/en の鍵は揃える） |
| L6 | design §3-2 `handleExclude` の段階 | 一覧の `lead_status` は再読み込みまで古いことがある（ポーリング `inbox.types.ts:12-14` 30 秒〜300 秒）。その間に入金で既存顧客になった人には確認が出ない | ADR-1091 What 10 の確認は「画面が知っている段階で出す」ことを design §6 に書く（止める仕組みではない・PO「3」と合う） |

## 3. 見る点ごとの結論

- (1) recon の事実: 中身はすべて合う。行のずれ 2 件と言い方 1 件（L1・L2）。本番の数は範囲外で未確認。
- (2) サーバー: SAVEPOINT（`customer_conversion.py:95`）は `update_lead` の取引の中で入れ子になり、行の鍵（:106-109 `FOR UPDATE`）は同じ取引がもう持つので待たない。読み直しを commit の前（`leads.py:723` より前）にすれば、commit 後の db 使用（ADR-072・`leads.py:724` `reset_tenant_context` の後の :771-773）とは関わらない。監査は `update`（`leads.py:718-722`）と `auto_convert`（`customer_conversion.py:123-131`）の 2 件が同じ取引で残る。SSE は commit 後の 1 回（`leads.py:726-730`）で足りる。読み直した `row` は Discord 同期（:735）と返事（:770-774）が使うので、読み直しは `row` を置き換える形にする。ぶつかるのは対象外→失注だけ（H1）。
- (3) 画面の状態: 行を消さず書き換える形は、一覧の写しの書き換え（`useInboxState.ts:362-366` は条件の違う写しにも当てる）と再読み込み後の見え方（全段階が届く）がそろうので合う。開いた会話の閉じ方・一括の選択は M3、開いたまま戻したときのカルテは M1。送る相手を `excludeConfirm.leadIds` に固定する対処（design §6）は合う。
- (4) スマホ: `InboxPage.tsx:191-195` は一覧だけを `isMobile` で描き分け、`useInboxState` は共通。`ConfirmModal` → `Modal` は `document.body` に描く（`frontend/src/components/Modal.tsx:10`・`:88`）。スマホの長押し（`InboxConversationListMobile.tsx:56`）と一括（:161）は同じ `handleExclude`/`handleBulkExclude` を呼ぶので、`InboxPage.tsx` の描き分けの外に置けばスマホのファイルを変えずに確認が出る。主張は正しい。スマホの会話の見出しは別の部品（`InboxMessageThread.tsx:403-404` `InboxThreadHeaderMobile`）で、戻すボタンは出ない（design §2 の対象外どおり）。
- (5) 決まり: 確認は金型 `ConfirmModal`（ADR-144・`frontend/AGENTS.md:34-36`）、文字は ja/en 同じ鍵（ADR-027・`frontend/AGENTS.md:21-24`）、アイコンは `icons.tsx` に登録（`frontend/AGENTS.md:55-64`）で合う。`frontend/AGENTS.md:64` の「lucide-react で確認」は今の取り込み元（heroicons・`icons.tsx:6`）と食い違う古い書き方で、design の heroicons を使う形のほうが実物に合う。手順の不足は L3。
- (6) 受入条件: K1〜K6 は `useInboxState` の試験（例 `useInboxState.cache.test.tsx`）と `inbox.types.test.ts` で判定できる。K7・K8 は `backend/tests/test_customer_conversion_pg.py` の型で判定できる。K9 は M4 の直しが要る。対象外→失注の試験が無い（H1・K10）。

## 4. 実装で当てる直し方（REVISE を外すのに要るのは H1 だけ）

1. H1: 呼ぶ条件から `lost` を外し、ADR-1091 What 9 の言い方と K10 を足す（PO が別を選べばそれに従う）。
2. M1〜M4・L1〜L6: 上の表の「直し方」を design・recon に書き足してから実装に渡す。

## 5. 未解決事項

- U1（PO に聞く）: 3 条件がそろった人を対象外から「失注」にしたとき、失注のままにするか（H1 の直し方・審査役の推し）、既存顧客に寄せるか（そのとき入れた失注の理由の行をどうするか）。
- U2: recon §2-4 の本番の数は、この審査では照合していない（本番に触らない役割のため）。
- U3: `ArrowUturnLeftIcon` が `@heroicons/react` 2.2.0 にあるかは、この worktree に `node_modules` が無く確かめていない（L3）。
- U4: スマホの戻すボタンを Android 側へ渡す連絡の置き場所（design §2）が決まっていない。
