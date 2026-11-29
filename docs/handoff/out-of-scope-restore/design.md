# design: 受信箱の「対象外」— 既存顧客の確認・アーカイブ表示・戻す道

- 作成: 2026-11-30（Opus・設計担当）／調査: `recon.md`（同じフォルダ）
- 関係 ADR: ADR-1091（既存顧客は 3 条件で自動・今回 What 9・10 を足す）、ADR-109（段階の名前）、ADR-027（i18n）、ADR-144（UI 金型）

## 1. KGI（PO 承認済み: テーマ「1」・確認の形「3」・戻し先「1」）

| 番号 | 基準（○×で判定） | 検証方法 |
|---|---|---|
| K1 | 既存顧客の人に「対象外にする」を押すと、確認の画面が出る。「やめる」を押すと段階は既存顧客のまま | 画面の試験（vitest）＋本番で試しの人に押して画面を見る |
| K2 | 確認の画面で「対象外にする」を押すと、段階が対象外になる | 画面の試験＋サーバーの記録 |
| K3 | 既存顧客でない人は、今までどおり確認なしで対象外になる | 画面の試験 |
| K4 | 一括で選んだ中に既存顧客がいれば、人数を示して確認が出る。いなければ確認なし | 画面の試験 |
| K5 | 対象外の人が「アーカイブ」タブに出る。「未返信」の絞り込みには出ない | 画面の試験（inbox.types） |
| K6 | 対象外の人の会話メニュー（PC）に「対象外から戻す」が出る。押すと段階がリードになる | 画面の試験＋本番で試しの人 |
| K7 | 3 条件がそろった人を対象外から戻すと、既存顧客に戻る | サーバーの試験（PostgreSQL） |
| K8 | 3 条件がそろわない人を戻すと、リードのまま | サーバーの試験 |
| K9 | 反映の前後で、テナントごとの段階ごとの人数が同じ | 本番の読み取り専用の鍵で数える（recon §2-4 と比べる） |

## 2. 対象と対象外

- 対象: PC の会話メニュー・PC の一括・スマホの長押しと一括（確認の画面は共通の所に置くので、スマホのファイルは変えずに出る）。サーバーの「対象外から出るとき」の 3 条件の確かめ直し。
- 対象外: スマホの画面のファイル（`InboxConversationListMobile.tsx`・`InboxThreadHeaderMobile.tsx`。Android 側の担当・recon §2-6）。スマホに戻すボタンを出すのは Android 側へ渡す。一括で戻すボタン。表の形（migration なし）。古い段階名を表示の定義から消すこと（`statusPresentation.ts:71-72` はそのまま）。

## 3. 変更前と変更後

### 3-1. サーバー（`backend/app/routers/leads.py` `update_lead`）

- 変更前: 対象外から他の段階へ変えても、3 条件は確かめない（recon §2-3）。
- 変更後: 前の段階が `out_of_scope` で、新しい段階が `out_of_scope` 以外のとき、UPDATE の後・commit の前に `promote_lead_if_customer(db, tenant_id, lead_id, actor_user_id=current_user.id, via="leave_out_of_scope")` を呼ぶ。True が返ったら、返事に使う行を読み直す（`SELECT {_LEAD_COLUMNS} FROM {leads_t} WHERE id = :id`）。
- 判定の条件はここに写さない（ADR-1091 What 3）。呼ぶだけ。
- 受信箱の戻すボタンも、リードの編集画面で対象外から段階を変えるのも、同じこの道を通る。道は 1 つ。

### 3-2. 画面（`frontend/src/pages/inbox/useInboxState.ts`）

- 変更前: `handleExclude` / `handleBulkExclude` は確認なしで送り、一覧から行を消す。
- 変更後:
  - 新しい状態 `excludeConfirm: { leadIds: number[]; existingCount: number } | null`。
  - `handleExclude(target?)`: その人の `lead_status` が `existing_customer` なら `excludeConfirm` を入れて止まる。違えば今までどおり送る。
  - `handleBulkExclude()`: 選んだ人のうち既存顧客の数を数える。1 人以上なら `excludeConfirm` を入れて止まる。0 人なら送る。
  - `confirmExclude()`: `excludeConfirm.leadIds` に送る。送り終わるまで `excludeSaving` を true。終われば閉じる。`cancelExclude()`: 閉じるだけ。
  - 送ったあとは行を消さず、その行の `lead_status` を `out_of_scope` に書き換える（アーカイブのタブにすぐ出す・すべてのタブは再読み込み後と同じ見え方になる）。開いていた会話は今までどおり閉じる。一括の選択は今までどおり空にする。
  - 新しい `handleRestore(target?)`: `PATCH /leads/{id} {status:"lead"}` を送り、返事の `status`（`lead` か `existing_customer`）でその行の `lead_status` を書き換える。失敗は今までの対象外と同じく何もしない。
- `frontend/src/pages/inbox/inbox.types.ts:26` アーカイブのタブの段階を `["lost","out_of_scope"]` にする。`:37` 未返信から外す段階も同じにする（古い名前は本番 0 人・recon §2-4）。

### 3-3. 画面の部品

- `frontend/src/pages/inbox/InboxPage.tsx`: `ConfirmModal`（金型）を 1 つ置く。`open={excludeConfirm !== null}`・`danger`・`confirmLoading={excludeSaving}`・題名と本文は i18n。
- `frontend/src/pages/inbox/InboxMessageThread.tsx:501-505`: 開いている人の段階が `out_of_scope` なら、「対象外にする」の代わりに「対象外から戻す」を出し `handleRestore()` を呼ぶ。
- `frontend/src/constants/icons.tsx`: heroicons solid の `ArrowUturnLeftIcon` を取り込み、`INBOX_ACTION_ICONS.restore` に登録する。部品はこれを使う。
- 色・余白の直値は書かない。新しい CSS は足さない（ConfirmModal と既存のメニューの見た目をそのまま使う）。

### 3-4. 言葉（ja / en 同じキー）

| キー | ja | en |
|---|---|---|
| `inbox.restoreFromOutOfScope` | 対象外から戻す | Restore from out of scope |
| `inbox.confirmExcludeExistingTitle` | 既存顧客を対象外にしますか | Mark this existing customer as out of scope? |
| `inbox.confirmExcludeExistingMessage` | この人は既存顧客です。対象外にすると、既存顧客のタブから外れます。あとで「対象外から戻す」で戻せます。 | This person is an existing customer. They will leave the Existing customers tab. You can bring them back later with "Restore from out of scope". |
| `inbox.confirmBulkExcludeExistingMessage` | 選んだ中に既存顧客が {{count}} 人います。対象外にすると、既存顧客のタブから外れます。あとで「対象外から戻す」で戻せます。 | {{count}} of the selected people are existing customers. They will leave the Existing customers tab. You can bring them back later with "Restore from out of scope". |

- 確定のボタンは既存の `inbox.exclude`（対象外にする）を使う。やめるは金型の既定。

### 3-5. ADR-1091 に足すこと

- What 9: 対象外から他の段階へ変えるときは、その場で 3 条件を確かめ直す。そろっていれば自動で既存顧客に戻る（PO 11/30「1」）。
- What 10: 既存顧客を対象外にするときは確認を出す。止めはしない（PO 11/29「3」）。

## 4. 影響範囲（呼び元の全走査）

- `handleExclude` / `handleBulkExclude` を呼ぶ所は recon §2-1 の 4 か所だけ。引数の形は変えない（スマホのファイルを変えずに済む）。
- `update_lead` の PATCH を使う所: 受信箱・リードの編集画面・カルテ。対象外から出るときだけ動きが足される。他の段階どうしの変更は変わらない。
- `STATUS_TABS` を読む所: `useInboxState.ts:755`・`InboxPage.tsx` のタブと絞り込みシート。`FOLLOWUP_EXCLUDED` を読む所: `useInboxState.ts:766`。

## 5. 代わりの案と選んだ理由

- 戻す専用の窓口を新しく作る: 編集画面から戻す道が 3 条件を通らず残る。道が 2 つになる。選ばない。
- 前の段階を表に覚える: PO が選ばなかった（選択肢 2）。表の形が変わる。
- 既存顧客は対象外にできないようにする: PO が「止めずに確認」を選んだ（選択肢 3）。

## 6. リスクと対処

- 戻したとき 3 条件の確かめに失敗する: `promote_lead_if_customer` は SAVEPOINT だけ戻して False を返す。戻しそのものは残り、リードになる。記録にエラーが残る。
- 確認を出したまま一覧が更新される: 送る相手は `excludeConfirm.leadIds` に固定する。選択が変わっても押した時の人に送る。
- 一括の途中で一部が失敗: 今までと同じ（`Promise.all`）。今回は変えない。

## 7. 実装の計画

1. サーバー §3-1 と試験（PostgreSQL の試験に K7・K8、SQLite でも動く所は通常の試験）。
2. 画面 §3-2・§3-3・§3-4 と試験（K1〜K6）。
3. ADR-1091 §3-5、`node scripts/generate-adr-index.js`。

## 8. 維持の仕組み

- 段階の名前のずれ: `inbox.types.test.ts` に「アーカイブと未返信の除外の段階はすべて `LEAD_STATUS_CODES` に含まれる」試験を足す。古い名前がまた入れば CI で落ちる。
- 判定の 1 か所: ADR-1091 受入条件「判定の条件が書かれているのは customer_conversion.py だけ」をそのまま守る（呼ぶだけ）。
- i18n: 既存の ja/en キー一致の点検と ADR-027 の見張り。

## 9. 外部事例

- 参考にした型: メールの「アーカイブ」と「受信箱に戻す」（Gmail 等の一般的な UI）。外す操作を取り消せる形にすると、誤操作の害が小さくなる。
- 数値の根拠となる外部事例は使わない。理由: 今回の判断は PO の選択と本番の記録（既存顧客から外した記録 0 件・対象外 0 人）で決まる。外の数字で成功を示す必要がない。

## 10. 審査

（下に記録する）
