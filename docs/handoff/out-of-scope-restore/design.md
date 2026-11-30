# design: 受信箱の「対象外」— 既存顧客の確認・アーカイブ表示・戻す道

- 作成: 2026-11-30（Opus・設計担当）／調査: `docs/handoff/out-of-scope-restore/recon.md`（同じフォルダ）
- 関係 ADR: ADR-1091（既存顧客は 3 条件で自動・今回 What 9・10 を足す）、ADR-109（段階の名前）、ADR-027（i18n）、ADR-144（UI 金型）

## 1. KGI（PO 承認済み: テーマ「1」・確認の形「3」・戻し先「1」）

| 番号 | 基準 | 検証方法 |
|---|---|---|
| K1 | 既存顧客の人に「対象外にする」を押すと、確認の画面が出る。「やめる」を押すと段階は既存顧客のまま | 画面の試験（vitest）＋本番で試しの人に押して画面を見る |
| K2 | 確認の画面で「対象外にする」を押すと、段階が対象外になる | 画面の試験＋サーバーの記録 |
| K3 | 既存顧客でない人は、今までどおり確認なしで対象外になる | 画面の試験 |
| K4 | 一括で選んだ中に既存顧客がいれば、人数を示して確認が出る。いなければ確認なし | 画面の試験 |
| K5 | 読み込んだ一覧の中で、対象外の人が「アーカイブ」タブに出る。「未返信」の絞り込みには出ない | 画面の試験（inbox.types） |
| K6 | 対象外の人の会話メニュー（PC）に「対象外から戻す」が出る。押すと段階がリードになり、開いたままのカルテの段階も新しい値になる | 画面の試験＋本番で試しの人 |
| K7 | 3 条件がそろった人を対象外から戻すと、既存顧客に戻る | サーバーの試験（PostgreSQL） |
| K8 | 3 条件がそろわない人を戻すと、リードのまま | サーバーの試験 |
| K9 | 反映の直後に、(a) 対象外の段階の人数が全テナントで 0 人のまま (b) 監査記録の `auto_convert` のうち `via = leave_out_of_scope` が 0 件 | 本番の読み取り専用の鍵で数える（recon §2-4 と比べる） |
| K10 | 3 条件がそろった人を対象外から失注にすると、失注のまま。`auto_convert` の記録は増えない | サーバーの試験（PostgreSQL） |
| K11 | 対象外にする送信が失敗したら、段階は書き換わらず、確定ボタンは回り続けない | 画面の試験 |

## 2. 対象と対象外

- 対象: PC の会話メニュー・PC の一括・スマホの長押しと一括（確認の画面は共通の所に置くので、スマホのファイルは変えずに出る）。サーバーの「対象外から出るとき」の 3 条件の確かめ直し。
- 対象外: スマホの画面のファイル（`frontend/src/pages/inbox/InboxConversationListMobile.tsx`・`frontend/src/pages/inbox/InboxThreadHeaderMobile.tsx`。Android 側の担当・recon §2-6）。スマホに戻すボタンを出すのは Android 側へ渡す。一括で戻すボタン。表の形（migration なし）。古い段階名を表示の定義から消すこと（`frontend/src/utils/statusPresentation.ts:71-72` はそのまま）。

## 3. 変更前と変更後

### 3-1. サーバー（`backend/app/routers/leads.py` `update_lead`）

- 変更前: 対象外から他の段階へ変えても、3 条件は確かめない（recon §2-3）。
- 変更後: 前の段階が `out_of_scope` で、新しい段階が `lead`・`negotiating`・`follow_up_short`・`follow_up_long` のどれかのとき、UPDATE（`backend/app/routers/leads.py:596-616` で `row` を得た所）の後・監査記録と commit（`backend/app/routers/leads.py:718-723`）の前に `promote_lead_if_customer(db, tenant_id, lead_id, actor_user_id=current_user.id, via="leave_out_of_scope")` を呼ぶ。True が返ったら、`row` を読み直した行で置き換える（`SELECT {_LEAD_COLUMNS} FROM {leads_t} WHERE id = :id`）。Discord 同期（:735）と返事（:770-774）はこの `row` を使う。
- 失注（`lost`）へ変えるときは呼ばない（審査 H1）。理由: 失注は人が理由を付けて選ぶ段階で、理由の行（`backend/app/routers/leads.py:619-643`）を残したまま既存顧客に書き換えると、選んだ失注が黙って消える。既存顧客から失注へ変えるのも確かめ直さない（`backend/app/routers/leads.py:544-552`）ので、同じ扱いにそろえる。PO の 11/30「1」は「戻す」ときの決めで、失注を選ぶ場合はその外。
- 判定の条件はここに写さない（ADR-1091 What 3）。呼ぶだけ。
- 受信箱の戻すボタンも、リードの編集画面で対象外から段階を変えるのも、同じこの道を通る。道は 1 つ。

### 3-2. 画面（`frontend/src/pages/inbox/useInboxState.ts`）

- 変更前: `handleExclude` / `handleBulkExclude` は確認なしで送り、一覧から行を消す。
- 変更後:
  - 新しい状態 `excludeConfirm: { leadIds: number[]; existingCount: number; source: "single" | "bulk" } | null`。
  - 段階の読み方（審査 M2）: 「一覧の行の `lead_status`」、無ければ「開いている人の `leadDetail.status`」の順。どちらも無いときは既存顧客かもしれないとみなし、確認を出す。
  - `handleExclude(target?)`: その人の段階が `existing_customer`（または上の読み方で分からない）なら `excludeConfirm` を入れて止まる。違えば今までどおり送る。
  - `handleBulkExclude()`: 選んだ人のうち既存顧客の数を数える。1 人以上なら `excludeConfirm` を入れて止まる。0 人なら送る。
  - `confirmExclude()`: `excludeConfirm.leadIds` に送る。`try/finally` で `excludeSaving` を必ず false に戻す。成功したら閉じて、下の「送ったあと」をする。失敗したら確認を閉じ、行は書き換えない（サーバーを正とする・審査 M3）。`cancelExclude()`: 閉じるだけ。
  - 送ったあとは行を消さず、その行の `lead_status` を `out_of_scope` に書き換える（アーカイブのタブにすぐ出す・すべてのタブは再読み込み後と同じ見え方になる）。開いていた会話が対象なら今までどおり閉じる。一括の選択を空にするのは `source === "bulk"` のときだけ（単独のときは今の `handleExclude` と同じく触らない）。確認を出さずに送る道（既存顧客がいない）も、同じ「送ったあと」をする。
  - 新しい `handleRestore(target?)`: `PATCH /leads/{id} {status:"lead"}` を送り、返事の `status`（`lead` か `existing_customer`）でその行の `lead_status` を書き換える。開いている人なら `await loadLeadDetail(leadId)` もして、カルテのタブを `getKarteLayout(新しい段階).tabs[0]` に合わせる（`selectLead` の `frontend/src/pages/inbox/useInboxState.ts:660-661` と同じ決め方・審査 M1）。商談化（`frontend/src/pages/inbox/useInboxState.ts:998-1003`）と同じ作法。失敗は今までの対象外と同じく何もしない。
- `frontend/src/pages/inbox/inbox.types.ts:26` アーカイブのタブの段階を `["lost","out_of_scope"]` にする。`:37` 未返信から外す段階も同じにする（古い名前は本番 0 人・recon §2-4）。

### 3-3. 画面の部品

- `frontend/src/pages/inbox/InboxPage.tsx`: `ConfirmModal`（金型）を 1 つ置く。`open={excludeConfirm !== null}`・`danger`・`confirmLoading={excludeSaving}`・題名と本文は i18n。
- `frontend/src/pages/inbox/InboxMessageThread.tsx:501-505`: 開いている人の段階が `out_of_scope` なら、「対象外にする」の代わりに「対象外から戻す」を出し `handleRestore()` を呼ぶ。
- `frontend/src/constants/icons.tsx`: heroicons solid の取り込み（:32-54）に `ArrowUturnLeftIcon` を足し、`const ArrowUturnLeft = hi(ArrowUturnLeftIcon)`（`:130` の `ArchiveBox` と同じ形）を作って `INBOX_ACTION_ICONS.restore` に入れる。部品はこれを使う。`@heroicons/react` 2.2.0 に `24/solid/ArrowUturnLeftIcon.js` があることは手元の部品集で確かめた（審査 U3）。
- 色・余白の直値は書かない。新しい CSS は足さない（ConfirmModal と既存のメニューの見た目をそのまま使う）。

### 3-4. 言葉（ja / en 同じキー）

| キー | ja | en |
|---|---|---|
| `inbox.restoreFromOutOfScope` | 対象外から戻す | Restore from out of scope |
| `inbox.confirmExcludeExistingTitle` | 既存顧客を対象外にしますか | Mark this existing customer as out of scope? |
| `inbox.confirmExcludeExistingMessage` | この人は既存顧客です。対象外にすると、既存顧客のタブから外れます。あとで「対象外から戻す」で戻せます。 | This person is an existing customer. They will leave the Existing customers tab. You can bring them back later with "Restore from out of scope". |
| `inbox.confirmBulkExcludeExistingMessage` | 選んだ中に既存顧客が {{count}} 人います。対象外にすると、既存顧客のタブから外れます。あとで「対象外から戻す」で戻せます。 | Existing customers among the selected: {{count}}. They will leave the Existing customers tab. You can bring them back later with "Restore from out of scope". |

- en の文は人数で形が変わらない言い方にする（i18next の `_one`/`_other` を増やさない・審査 L5）。

- 確定のボタンは既存の `inbox.exclude`（対象外にする）を使う。やめるは金型の既定。

### 3-5. ADR-1091 に足すこと

- What 9: 対象外から他の段階へ変えるときは、その場で 3 条件を確かめ直す。そろっていれば自動で既存顧客に戻る（PO 11/30「1」）。
- What 10: 既存顧客を対象外にするときは確認を出す。止めはしない（PO 11/29「3」）。

## 4. 影響範囲（呼び元の全走査）

- `handleExclude` / `handleBulkExclude` を呼ぶ所は recon §2-1 の 4 か所だけ。引数の形は変えない（スマホのファイルを変えずに済む）。
- `update_lead` の PATCH を使う所: 受信箱・リードの編集画面・カルテ。対象外から出るときだけ動きが足される。他の段階どうしの変更は変わらない。
- `STATUS_TABS` を読む所: `frontend/src/pages/inbox/useInboxState.ts:755`・`frontend/src/pages/inbox/InboxPage.tsx` のタブと絞り込みシート。`FOLLOWUP_EXCLUDED` を読む所: `frontend/src/pages/inbox/useInboxState.ts:766`。

## 5. 代わりの案と選んだ理由

- 戻す専用の窓口を新しく作る: 編集画面から戻す道が 3 条件を通らず残る。道が 2 つになる。選ばない。
- 前の段階を表に覚える: PO が選ばなかった（選択肢 2）。表の形が変わる。
- 既存顧客は対象外にできないようにする: PO が「止めずに確認」を選んだ（選択肢 3）。

## 6. リスクと対処

- 戻したとき 3 条件の確かめに失敗する: `promote_lead_if_customer` は SAVEPOINT だけ戻して False を返す。戻しそのものは残り、リードになる。記録にエラーが残る。
- 確認を出したまま一覧が更新される: 送る相手は `excludeConfirm.leadIds` に固定する。選択が変わっても押した時の人に送る。
- 一括の途中で一部が失敗: `Promise.all` は今までと同じ。確認を通った送信は失敗時に行を書き換えず、ボタンも戻す（K11）。
- 確認は「画面が知っている段階」で出す（審査 L6）。一覧の段階は再読み込みまで最長 300 秒古いことがある（`frontend/src/pages/inbox/inbox.types.ts:12-14`）。その間に入金で既存顧客になった人には確認が出ないことがある。PO の「3」は止める仕組みではなく注意の確認なので、これで足りる。
- アーカイブのタブは読み込んだ分の中だけを絞る（`backend/app/routers/meta_inbox.py:982` の `LIMIT/OFFSET`・前からある形・審査 L4）。古い対象外の人を全部見せたい要望が出たら別の便にする。

## 7. 実装の計画

1. サーバー §3-1 と試験（PostgreSQL の試験 `backend/tests/test_customer_conversion_pg.py` の型で K7・K8・K10）。
2. 画面 §3-2・§3-3・§3-4 と試験（K1〜K6・K11）。
3. ADR-1091 §3-5、`node scripts/generate-adr-index.js`。

## 8. 維持の仕組み

- 段階の名前のずれ: `frontend/src/pages/inbox/inbox.types.test.ts` に「アーカイブと未返信の除外の段階はすべて `LEAD_STATUS_CODES` に含まれる」試験を足す。古い名前がまた入れば CI で落ちる。
- 判定の 1 か所: ADR-1091 受入条件「判定の条件が書かれているのは customer_conversion.py だけ」をそのまま守る（呼ぶだけ）。
- i18n: 既存の ja/en キー一致の点検と ADR-027 の見張り。

守り手: frontend/src/pages/inbox/inbox.types.test.ts（段階の名前のずれ）、frontend/src/pages/inbox/useInboxState.excludeRestore.test.tsx（確認を出す・戻す・失敗で段階を変えない）、backend/tests/test_customer_conversion_pg.py（戻すときに 3 条件を確かめ直す・失注へは呼ばない）。どれも CI の必須チェックで毎回流れる。

## 9. 外部・過去事例の参照と我々への応用

- 参考にした型: メールの「アーカイブ」と「受信箱に戻す」（Gmail 等の一般的な UI）。外す操作を取り消せる形にすると、誤操作の害が小さくなる。
- 数値の根拠となる外部事例は使わない。理由: 今回の判断は PO の選択と本番の記録（既存顧客から外した記録 0 件・対象外 0 人）で決まる。外の数字で成功を示す必要がない。

## 10. 審査

### 10-1. 第1回（architect・クラウド・2026-11-29）: REVISE

- 記録: `docs/handoff/out-of-scope-restore/review-architect.md`（同じフォルダ）。High 1・Medium 4・Low 6。
- H1（対象外→失注で失注が消える）: §3-1 で失注を呼ぶ条件から外した。ADR-1091 What 9 と受入条件、K10 を足した。U1 は設計担当が決めた。理由は §3-1 のとおり（PO の「1」は戻すときの決め・失注は既存顧客→失注と同じ扱い）。
- M1: `handleRestore` に `loadLeadDetail` とカルテのタブ合わせを足した。K6 に足した。
- M2: 段階の読み方と、分からないときは確認を出すことを §3-2 に足した。
- M3: `source` と `try/finally`・失敗時に書き換えないことを §3-2 に足した。K11 を足した。
- M4: K9 を今回の変更だけで動く数に書き直した。
- L1・L2: recon の行番号と言い方を直した。L3: §3-3 に `hi()` の行と部品集の確かめを足した。L4・L6: §6 に足した。L5: en の文を直した。
- U2（本番の数）: 設計担当が読み取り専用の鍵で数えた物（recon §2-4）。反映の直前にもう一度数える。U4（Android 側への連絡）: PO への完了報告で伝える。

### 10-2. 判定

- 残った High は 0。Medium 以下は上で設計に入れた。設計担当の自己審査で APPROVE（同じ AI の審査で、別の人の審査ではない）。

## 11. 本番反映と残り（2026-11-30）

### 11-1. 済んだこと

- PR #5851 は 2026-11-30 02:59 JST に main へ合流した（merge commit `1d6e52eca7ce2d0b1681edcfc521adf26556e332`）。本番反映は Deploy to VPS run 46292645175 が success。
- K9: 2026-11-30 03:07 JST に読み取り専用の鍵で数えた。対象外の人は tenant 001・003・004・005・006 すべて 0 人。`auto_convert` かつ `via = leave_out_of_scope` は 0 件。
- K2〜K5・K7・K8・K10・K11 は §8 の守り手の試験で合格（CI の必須チェック）。

### 11-2. 残り

| 番号 | 残り | やり方 |
|---|---|---|
| R1 | K1・K6 を本番の画面で見る | 試験用の会社 tenant_001（ADR-1093。2026-11-30 時点で既存顧客 151 人・リード 2 人・対象外 0 人）で行う。K1 は既存顧客の人で「対象外にする」を押し、確認の画面を見て「やめる」を押す（段階は変わらない）。K6 はリードの人を対象外にし、「対象外から戻す」が出て押すとリードに戻るのを見る。本番の Chrome の押す操作は ADR-1085 により PO の「1」の後だけ |
| R2 | スマホ幅に「対象外から戻す」を出す | Android 側の担当へ渡す（`frontend/src/pages/inbox/InboxConversationListMobile.tsx`・`frontend/src/pages/inbox/InboxThreadHeaderMobile.tsx`）。サーバーの道（`PATCH /leads/{id} {status:"lead"}`）と `frontend/src/pages/inbox/useInboxState.ts` の `handleRestore(targetLeadId?)`（`frontend/src/pages/inbox/useInboxState.ts:1107`）は出来ている。スマホの部品から `handleRestore` を呼べば、3 条件の確かめ直しも同じ道を通る。確認の画面は `frontend/src/pages/inbox/InboxPage.tsx` にあるのでスマホでも出る |
| R3 | 審査役の急がない提案3つ | (a) K6 の画面の試験を厳しくする (b) 一括で対象外にする時、段階が読めない人を既存顧客の人数に数えるか (c) 一括の操作で一部だけ失敗した時の扱い。`tasks/todo.md` に PO待ちで載せた |

## 12. 広い画面（1280px 以上）にも「対象外にする」「対象外から戻す」を出す（2026-11-30 追加）

### 12-1. 見つかった抜け（観測事実）

- 2026-11-30 08:2x JST、本番の Chrome（画面の幅 1284px）で K1・K6 を見ようとした。会話の上の「その他の操作」ボタンは隠れていた（Chrome の要素検索で `button "その他の操作" (hidden)`）。
- 理由: `frontend/src/pages/inbox/InboxPage.css:899` が `.inbox-header-menu-btn { display: none; }`（1280px 以上）。表示は `@media (max-width: 1279px)` の中（`frontend/src/pages/inbox/InboxPage.css:966`）だけ。
- 「対象外から戻す」は、この隠れるメニューの中（`frontend/src/pages/inbox/InboxMessageThread.tsx:502-507`）にしか無い。一覧側（`frontend/src/pages/inbox/InboxConversationList.tsx`）に戻す道は無い（`git grep handleRestore` で一覧のファイルに 0 件）。
- 広い画面の会話の上に出るのは `.inbox-thread-actions`（`frontend/src/pages/inbox/InboxMessageThread.tsx:469-475`）の「未読にする」ボタン 1 つだけ。
- よって PC の広い画面では、対象外の人を戻せない。§2 の「PC の会話メニュー」の対象を、画面の幅ごとに確かめていなかった（設計の入れ忘れ）。

### 12-2. PO の決め

- 2026-11-30 PO「1」: 広い画面でも会話の上に「対象外にする」「対象外から戻す」を出すよう直し、本番に入れてから K1・K6 を確かめる。

### 12-3. 変更（画面 1 ファイル＋試験 1 ファイル）

- 変更前（`frontend/src/pages/inbox/InboxMessageThread.tsx:469-475`）:

```tsx
        <div className="inbox-thread-actions">
          <button type="button" className="inbox-thread-action-btn"
            onClick={() => handleMarkUnread()}
            aria-label={t("inbox.markUnread")} data-tooltip={t("inbox.markUnread")}>
            <INBOX_ACTION_ICONS.markUnread size={ICON.base} weight="fill" aria-hidden="true" />
          </button>
        </div>
```

- 変更後: 「未読にする」ボタンの後ろに、メニューと同じ条件（`(selectedConversation?.lead_status ?? leadDetail?.status) === "out_of_scope"`）で 1 つを足す。

```tsx
          {(selectedConversation?.lead_status ?? leadDetail?.status) === "out_of_scope" ? (
            <button type="button" className="inbox-thread-action-btn"
              onClick={() => handleRestore()}
              aria-label={t("inbox.restoreFromOutOfScope")} data-tooltip={t("inbox.restoreFromOutOfScope")}>
              <INBOX_ACTION_ICONS.restore size={ICON.base} weight="fill" aria-hidden="true" />
            </button>
          ) : (
            <button type="button" className="inbox-thread-action-btn"
              onClick={() => handleExclude()}
              aria-label={t("inbox.exclude")} data-tooltip={t("inbox.exclude")}>
              <INBOX_ACTION_ICONS.exclude size={ICON.base} weight="fill" aria-hidden="true" />
            </button>
          )}
```

- 部品・色・文言は既存の物だけを使う: 枠 `.inbox-thread-action-btn`（`frontend/src/pages/inbox/InboxPage.css` の既存の決まり）、絵 `INBOX_ACTION_ICONS.exclude` / `.restore`（メニューで使用中）、文言キー `inbox.exclude` / `inbox.restoreFromOutOfScope`（ja/en にある）。CSS・文言表・絵の表は変えない。
- 1279px 以下では `.inbox-thread-actions` が隠れ（`frontend/src/pages/inbox/InboxPage.css:964`）、今までどおりメニューの方が出る。二重には出ない。
- 押した後の動き（確認の画面・3 条件の確かめ直し）は `handleExclude` / `handleRestore`（`frontend/src/pages/inbox/useInboxState.ts:1083` / `:1107`）をそのまま呼ぶので変わらない。道は 1 つのまま。
- 試験: `frontend/src/pages/inbox/InboxMessageThread.wideActions.test.tsx` を新しく作る（作法は `frontend/src/pages/inbox/InboxMessageThread.discordSendError.test.tsx` と同じモック）。(a) 段階がリードの人で `inbox.exclude` のボタンが 1 つあり、押すと `handleExclude` が 1 回呼ばれ、`inbox.restoreFromOutOfScope` のボタンは無い。(b) `selectedConversation.lead_status = "out_of_scope"` で `inbox.restoreFromOutOfScope` のボタンがあり、押すと `handleRestore` が 1 回呼ばれ、`inbox.exclude` は無い。
- 触らない: スマホの 2 ファイル（Android 側）・CSS・サーバー・ja/en・一括の棒・削除ボタン（広い画面に削除を出すかは今回の外）。

### 12-4. 受入条件

| 基準 | 検証方法 |
|---|---|
| K12: 広い画面（1280px 以上）で、対象外でない人の会話の上に「対象外にする」ボタンが出る。押すと既存顧客なら確認の画面が出る（K1） | 試験 (a)＋本番の Chrome（tenant_001 の既存顧客で押し「やめる」） |
| K13: 広い画面で、対象外の人の会話の上に「対象外から戻す」ボタンが出る。押すと 3 条件で段階が決まる（K6） | 試験 (b)＋本番の Chrome（tenant_001 のリード 1 人を対象外にして戻す） |
| K14: 1279px 以下の見え方は変わらない（ボタン列は隠れ、メニューが出る） | CSS を変えないことを差分で確かめる |

### 12-5. 戻し方・測り方

- 戻し方: この PR を戻す（画面 1 ファイル・試験 1 ファイル。データ・表は変えない）。
- 測り方: 本番反映後、tenant_001 で K12・K13 を Chrome で見る。読み取り専用の鍵で、戻した人の段階と監査記録を確かめる。

### 12-6. 本番での結果（2026-11-30）

- PR #5866 は 2026-11-30 11:15 JST に main へ合流した（merge commit `ef0c306597116e2038490e0ce32b2573ab42af22`）。本番反映は Deploy to VPS run 46339778216 が success（11:20 JST）。
- 押す操作はすべて PO の「1」（同意票）の後に行った（ADR-1085）。画面の幅は 1284px。

| 基準 | 結果 | 根拠 |
|---|---|---|
| K12・K1 | 合格 | 既存顧客 Akane（lead 4）の会話の上に「対象外にする」が出た（「その他の操作」は隠れたまま）。押すと確認の画面「既存顧客を対象外にしますか」が出た。閉じるボタンの名前は「キャンセル」（設計の言葉「やめる」と同じ働き）。押して閉じた。読み取り専用の鍵で lead 4 の段階は `existing_customer`・更新時刻 2026-11-24 17:40 UTC のまま |
| K13・K6 | 合格 | リード TLR-00470（lead 946）で「対象外にする」を押した。確認の画面は出なかった（リードのため）。段階は `out_of_scope` になった（監査記録 id 159・05:26:01 UTC）。会話を開き直すと、会話の上に「対象外から戻す」が出て、カルテの札は「対象外」。押すと段階は `lead` に戻った（監査記録 id 160・05:28:10 UTC・old `out_of_scope` → new `lead`）。カルテの札も「リード」に戻った |
| K14 | 合格 | PR #5866 の差分に CSS は無い |

- 観測事実: 「対象外にする」を押した後、選んでいる会話が一覧の先頭（Akane）へ移った。対象外の人は一覧から外れるため。開き直しは `?lead_id=946` で行えた。設計の変更は要らない。
- 残り: §11-2 の R2（スマホ幅は Android 側）と R3（PO待ち）。
