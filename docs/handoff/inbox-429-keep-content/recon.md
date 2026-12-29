# recon: 受信箱が「リクエスト数が上限」(429) で本文だけ真っ白になる

起点 origin/main SHA: f43fd0243
きっかけ: PO の実機 2026-12-29 08:50 JST（スレッド TLR-00352・本文が1件も出ず赤帯だけ）。
**なぜ上限に当たるか**（原因）の分析は別便 B の docs/handoff/inbox-attachment-delivery/recon.md。
本便は**当たったときの壊れ方**だけを扱う。

> この recon は一度書き直している。初版は「会話一覧も本文も消える」と書いたが、**誤りだった**。
> 下は全部、起点 f43fd0243 の現物を行番号で確かめ直した内容（`git show f43fd0243:<path>` で確認）。

## §1 壊れるのは「本文」だけ。会話一覧は壊れない

### 本文（右）＝壊れる
`frontend/src/pages/inbox/useInboxState.ts`（起点の行番号）:

| 行 | 内容 |
|---|---|
| :390 | `const messagesData = selectedLeadId === null \|\| msgFailedId === selectedLeadId ? null : messagesQuery.data ?? null;` |
| :460 | 失敗時に `setMsgFailedId(leadId)` |
| :458 | 失敗時に `setMsgError(msg)`（`msg` は **サーバーが返した文**） |

→ **本文を空にしている真犯人は `:460` の `setMsgFailedId`**。キャッシュに中身があっても `:390` で null に倒れる。
表示側は `frontend/src/pages/inbox/InboxMessageThread.tsx:561-562` が `msgError` を赤帯で出すだけ。

### 会話一覧（左）＝壊れない（初版の誤りを訂正）
- 失敗時に呼ぶのは `setConvError(msg)`（`:420`）**だけ**。`conversations` を空にする処理は catch に無い
  （`setConversations` の呼び出しは :508, :1026, :1043 ほかにあるが、いずれも取得失敗の経路ではない）
- 表示側 `frontend/src/pages/inbox/InboxConversationRows.tsx:48-59` は
  **帯を一覧の上に足すだけ**で、一覧（`filteredConversations`）はその下にそのまま描かれる
- 帯の文言は `t("inbox.fetchError")`＝**辞書から**。`convError` の中身は表示に使われていない（長さ>0 の判定だけ）
- 帯には**「再読み込み」ボタン**が付いている（`:50-57`）

## §2 「一時的な不調は3回まで見逃す」仕組みと、その穴

両方の関数に同じ形がある。

| | 関数 | 判定の行 | カウンタ |
|---|---|---|---|
| 一覧 | `loadConversations` | :408-411 | `transientErrorCountRef`（:405 成功時 0、:413 加算、:415 で3未満なら return、:417 で 0） |
| 本文 | `loadMessages` | :447-449 | `msgTransientErrorCountRef`（:441 成功時 0、:445 で 0、:451 加算、:453 で3未満なら return、:455 で 0、**:661 でも 0**） |

対象は `TypeError`・502・503 のみで **429 は入っていない**。

**穴（審査で判明・現物で確認済み）**: `msgTransientErrorCountRef` は
**`selectLead`（:661）でスレッドを切り替えるたびに 0 に戻る**。
よって「未読を次々に開く」＝今回の操作では、**3回方式は成立しない**。
429 をこの仕組みに足す設計は、この操作で「本文が空なのに理由も出ない」状態を作る＝**今より分かりにくくなる**。

## §3 放っておくと直るか → 直る（最長でも約60秒）

`frontend/src/pages/inbox/useInboxState.ts:620-649` の自動更新が30秒ごとに `loadMessages` を呼び、
成功すれば `:435` の `setMsgError("")` と `:439` の `setMsgFailedId(prev => prev === leadId ? null : prev)` で元に戻る。
`loadMessages` は例外を投げ直さないので間隔は延びない（確認済み）。
サーバー側の窓は60秒（`backend/app/middleware/rate_limit.py:31`）。

## §4 429 は「上限」以外の意味でも使われている

`frontend/src/pages/inbox/translationError.ts` の合図の表に `translation_budget_exceeded` があり、
`frontend/src/pages/inbox/translationRequests.test.tsx:77` と
`frontend/src/pages/inbox/translationError.test.ts:33,50` が 429 で検査している。
ただし翻訳の呼び出しは `loadMessages` / `loadConversations` の catch を**通らない**
（`frontend/src/pages/inbox/useInboxState.ts` に `translat` を含む行は0件）。
→ 本便の変更が翻訳のお知らせを握りつぶすことは無い。ただし
**`frontend/src/lib/api.ts` の共通再試行（`RETRYABLE_STATUS = [502,503,504]`・:34）に 429 を足すのは禁物**。

## §5 サーバー側の事実

- 429 と一緒に `Retry-After: 60` を返している（`backend/app/middleware/rate_limit.py:102-108`）が、
  画面は読んでいない（`frontend/src/lib/api.ts` に `Retry-After` は0件）
- 429 の本文は `{"detail": "リクエスト数が上限に達しました。…"}` で、**機械が読める合図（code）が無い**。
  翻訳側は `detail.code` を持つ（ADR-1071）のと対照的
- 赤帯にはこのサーバーの日本語がそのまま出る（`frontend/src/pages/inbox/InboxMessageThread.tsx:562`）＝
  **英語で使う利用者にも日本語が出る**（辞書を通していない）。本便の対象外だが記録に残す

## §6 既存の守り手

受信箱配下に「レート制限の429」を扱うテストは無い（429 を含む3件はすべて翻訳予算の話）。
