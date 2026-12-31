# 測定記録 — SSE 接続漏れの直し

対象: `frontend/src/hooks/useSSE.ts`／守り手: `frontend/src/hooks/useSSE.test.tsx`
手順は design.md §4 の計画票どおり：直す前に測る → 直す → 測り直す。

---

## 0. 本番の実測（コーディネーター（Opus・設計担当）が追加で実測したもの）

出どころ: `/root/evidence-inbox-429/2026-12-31-production-measurement.md`（recon.md §1 と同じ控え）、
および本便の作業中にコーディネーターから届いた追加の実測（90秒の測り直し）。
自分（implementer）はこれらの数値を直接測っていないため、一次情報としてではなく
**引き継がれた実測結果**として、出どころ付きでそのまま引用する。

| 測った状況 | API 総数 | 常時接続の回数 | 内訳 |
|---|---|---|---|
| PO のセッション（会話の切り替えが22回） | — | — | 常時接続は200がちょうど10本→以降すべて503（上限到達） |
| 正常系の測り直し（同じ画面を切り替えずに90秒開き直した） | 30回 | 6回 | 6回すべて200。各接続は約30,080msずつ・2本ずつ3周（外枠1本＋受信箱1本が30秒ごとに張り替わる正常な姿） |

**引き金**: 会話を切り替えないと漏れない。現物の連鎖は
`frontend/src/pages/inbox/useInboxState.ts:622-626` の `onUpdate` 相当コールバックの依存に
`selectedLeadId` が入っており、会話を切り替えるたびに関数の同一性が変わる
→ `frontend/src/hooks/useSSE.ts:107`（直す前）の effect 依存にその同一性が入っていたため、
切り替えるたびに接続が作り直されていた → `:45` に `signal` が無く `:104` は印を立てるだけなので、
古い接続が最大30秒残る → 22回切り替えで10本漏れて503。

この実測を受けて、守り手 #6 を追加した（§1-1・§2 参照）。判断1〜3・バックオフ・呼び出し側不変更は変更なし。

---

## 1. 直す前（新設した守り手をまだ直していない `useSSE.ts` に対して実行）

コマンド:
```
cd frontend && npx vitest run --config vitest.unit.config.ts --project unit src/hooks/useSSE.test.tsx
```

生の出力（1回目。#5 の書き方に不備があり赤になったため、テストを直して2回目を取り直した）:

```
 RUN  v4.1.7 /root/worktrees/sa-main-ro/release-sse-abort-leak/frontend

 ❯ |unit| src/hooks/useSSE.test.tsx (5 tests | 4 failed) 629ms
     × #1 画面を離れると、開いている通信が中断される（signal.aborted） 233ms
     × #2 離れたあとに別の接続が始まっても、古いループが onUpdate を呼ばない（ゾンビにならない） 114ms
     × #3 渡す関数の同一性が変わっても、接続が作り直されない 192ms
     × #5 最新の onUpdate が呼ばれる（ref 化しても古い関数を呼び続けない） 66ms

⎯⎯⎯⎯⎯⎯⎯ Failed Tests 4 ⎯⎯⎯⎯⎯⎯⎯

 FAIL  |unit| src/hooks/useSSE.test.tsx > useSSE > #1 画面を離れると、開いている通信が中断される（signal.aborted）
AssertionError: expected undefined to be true // Object.is equality
- Expected:
true
+ Received:
undefined
 ❯ src/hooks/useSSE.test.tsx:77:44

 FAIL  |unit| src/hooks/useSSE.test.tsx > useSSE > #2 離れたあとに別の接続が始まっても、古いループが onUpdate を呼ばない（ゾンビにならない）
AssertionError: expected 1 to be +0 // Object.is equality
- Expected
+ Received
- 0
+ 1
 ❯ src/hooks/useSSE.test.tsx:99:40

 FAIL  |unit| src/hooks/useSSE.test.tsx > useSSE > #3 渡す関数の同一性が変わっても、接続が作り直されない
AssertionError: expected "vi.fn()" to be called 1 times, but got 3 times
 ❯ src/hooks/useSSE.test.tsx:115:23

 FAIL  |unit| src/hooks/useSSE.test.tsx > useSSE > #5 最新の onUpdate が呼ばれる（ref 化しても古い関数を呼び続けない）
AssertionError: expected "vi.fn()" to not be called at all, but actually been called 1 times
Received:
  1st vi.fn() call:
    Array []
Number of calls: 1
 ❯ src/hooks/useSSE.test.tsx:159:23

 Test Files  1 failed (1)
      Tests  4 failed | 1 passed (5)
```

**止まって確認した点**: #5 が想定（緑のはず）に反して赤だった。原因はテストの作り方の不備で、
直す前のコード（effect の依存に `onUpdate` 相当が入っている）では `onUpdate` が変わると
effect 自体が作り直され、**新しい接続（connections[1]）が「第二引数」を正しく掴んで張られる**。
にもかかわらずテストは意図的に**古い接続（connections[0]）**へ送っていたため、
古い（捨てられたはずの）接続が生きていてそこに送った `first` が呼ばれてしまい、
「ゾンビが残っている」こと（#2 と同じ現象）を検出しただけで、
「最新の `onUpdate` を呼ぶか」を測れていなかった。
設計判断そのものの問題ではなく**テストの的の取り方**の不備と判断し、
「今生きている最新の接続」に送るようテストを直して取り直した（下記2回目）。期待値（直す前後どちらも緑）は書き換えていない。

生の出力（2回目・取り直し後。これが正式な「直す前」の記録）:

```
 RUN  v4.1.7 /root/worktrees/sa-main-ro/release-sse-abort-leak/frontend

 ❯ |unit| src/hooks/useSSE.test.tsx (5 tests | 3 failed) 390ms
     × #1 画面を離れると、開いている通信が中断される（signal.aborted） 102ms
     × #2 離れたあとに別の接続が始まっても、古いループが onUpdate を呼ばない（ゾンビにならない） 125ms
     × #3 渡す関数の同一性が変わっても、接続が作り直されない 71ms

⎯⎯⎯⎯⎯⎯⎯ Failed Tests 3 ⎯⎯⎯⎯⎯⎯⎯

 FAIL  |unit| src/hooks/useSSE.test.tsx > useSSE > #1 画面を離れると、開いている通信が中断される（signal.aborted）
AssertionError: expected undefined to be true // Object.is equality
- Expected:
true
+ Received:
undefined
 ❯ src/hooks/useSSE.test.tsx:75:44
     73|     unmount();
     74|
     75|     expect(connections[0].signal?.aborted).toBe(true);
       |                                            ^
     76|   });

 FAIL  |unit| src/hooks/useSSE.test.tsx > useSSE > #2 離れたあとに別の接続が始まっても、古いループが onUpdate を呼ばない（ゾンビにならない）
AssertionError: expected 1 to be +0 // Object.is equality
- Expected
+ Received
- 0
+ 1
 ❯ src/hooks/useSSE.test.tsx:97:40
     95|     await flush();
     96|
     97|     expect(onUpdate.mock.calls.length).toBe(callsBefore);
       |                                        ^
     98|   });

 FAIL  |unit| src/hooks/useSSE.test.tsx > useSSE > #3 渡す関数の同一性が変わっても、接続が作り直されない
AssertionError: expected "vi.fn()" to be called 1 times, but got 3 times
 ❯ src/hooks/useSSE.test.tsx:113:23
    111|     await flush();
    112|
    113|     expect(fetchMock).toHaveBeenCalledTimes(1);
       |                       ^
    114|   });

 Test Files  1 failed (1)
      Tests  3 failed | 2 passed (5)
   Start at  14:28:58
   Duration  10.65s (transform 196ms, setup 117ms, import 1.33s, tests 390ms, environment 7.98s)
```

**結果**: #1・#2・#3 が赤、#4・#5 が緑。design.md §4 の期待どおり。

---

## 2. 直した後

判断1〜3（`AbortController` で中断・「やめた印」を実行ごとに持つ・`onUpdate` を ref 化して依存を `endpoint` だけに）を
`frontend/src/hooks/useSSE.ts` に実装。

### 2-1. 守り手5本

コマンド:
```
cd frontend && npx vitest run --config vitest.unit.config.ts --project unit src/hooks/useSSE.test.tsx --reporter=verbose
```

生の出力（型エラー直後の最終形）:
```
 RUN  v4.1.7 /root/worktrees/sa-main-ro/release-sse-abort-leak/frontend

 ✓ |unit| src/hooks/useSSE.test.tsx > useSSE > #1 画面を離れると、開いている通信が中断される（signal.aborted） 72ms
 ✓ |unit| src/hooks/useSSE.test.tsx > useSSE > #2 離れたあとに別の接続が始まっても、古いループが onUpdate を呼ばない（ゾンビにならない） 120ms
 ✓ |unit| src/hooks/useSSE.test.tsx > useSSE > #3 渡す関数の同一性が変わっても、接続が作り直されない 67ms
 ✓ |unit| src/hooks/useSSE.test.tsx > useSSE > #4 接続が失敗したら、次の試行まで2秒以上待つ（バックオフは変わらない） 10ms
 ✓ |unit| src/hooks/useSSE.test.tsx > useSSE > #5 最新の onUpdate が呼ばれる（ref 化しても古い関数を呼び続けない） 62ms

 Test Files  1 passed (1)
      Tests  5 passed (5)
```

5本とも緑。#1・#2・#3 は直す前の赤から緑に変わった。#4・#5 は直す前後どちらも緑のまま（劣化なし）。

### 2-2. 巻き込み事故が無いことの確認

`src/hooks/` 配下（守り手のファイルを含む全部）:
```
cd frontend && npx vitest run --config vitest.unit.config.ts --project unit src/hooks/
```
```
 Test Files  11 passed (11)
      Tests  104 passed (104)
```
（1回目の実行では `useFocusTrap.test.tsx` の C11（`frontend/src` 全体を同期的に読み歩く既存の無関係な試験）が
5000ms でタイムアウトしたが、単独実行でも・再実行でも通った。`useSSE.ts`／`useSSE.test.tsx` に無関係な
一過性の遅延と判断した。）

`src/pages/inbox/` 配下:
```
cd frontend && npx vitest run --config vitest.unit.config.ts --project unit src/pages/inbox/
```
```
 Test Files  26 passed (26)
      Tests  190 passed (190)
```

### 2-3. `tsc --noEmit`

初回実行時、この作業場所に `frontend/src/api/generated/schema.d.ts`（openapi からの生成物・コミット対象外）が
無く、無関係な既存ファイル群で `Cannot find module '../../api/generated/schema'` 等が多数出た。
`npm run generate:api-types`・`npm run generate:icon-sizes`（読み取り専用のローカル生成・サーバー/DB 非接続）を
実行して解消。加えて自分のテストファイル内で1件、型エラーが出た（`RequestInit.signal` は
`AbortSignal | null | undefined` であり `FakeConnection.signal?: AbortSignal` に代入できない）。
`init?.signal ?? undefined` に直して解消。

最終実行:
```
cd frontend && npx tsc --noEmit
```
出力なし（0件）。

### 2-4. `npm run check:all`（守り手6本にする前の時点）

```
cd frontend && npm run check:all
```
終了コード 0（全28項目が `exited with code 0`）。`npm run lint` は 0 errors・63 warnings
（既存の `*.test.tsx` 群と同種の i18n 警告＝テストの説明文字列が日本語。他の既存テストファイルにも
同じ警告があり、エラーではなく exit code 0 なので基準どおり）。

---

## 3. 守り手 #6 の追加（コーディネーターの本番実測を受けて）

§0 の実測で引き金（会話切り替え → `onUpdate` の同一性変化 → 接続作り直し）が判明したため、
design.md §4 の守り手に #6 を追加した。本番実測の「22回切り替え→10本漏れて503」の回数（22）を
そのまま再現する形にした。

### 3-1. 直す前（#6 だけを測り直す。既に直した `useSSE.ts` を一時的に HEAD の直す前の版に戻して実行）

`git show HEAD:frontend/src/hooks/useSSE.ts` を一時的に `src/hooks/useSSE.ts` に書き戻して実行（直した版は退避してから戻した）。

コマンド:
```
cd frontend && npx vitest run --config vitest.unit.config.ts --project unit src/hooks/useSSE.test.tsx -t "#6" --reporter=verbose
```

生の出力:
```
 RUN  v4.1.7 /root/worktrees/sa-main-ro/release-sse-abort-leak/frontend

 ↓ |unit| src/hooks/useSSE.test.tsx > useSSE > #1 aborts the open connection on cleanup (signal.aborted)
 ↓ |unit| src/hooks/useSSE.test.tsx > useSSE > #2 離れたあとに別の接続が始まっても、古いループが onUpdate を呼ばない（ゾンビにならない）
 ↓ |unit| src/hooks/useSSE.test.tsx > useSSE > #3 渡す関数の同一性が変わっても、接続が作り直されない
 ↓ |unit| src/hooks/useSSE.test.tsx > useSSE > #4 接続が失敗したら、次の試行まで2秒以上待つ（バックオフは変わらない）
 ↓ |unit| src/hooks/useSSE.test.tsx > useSSE > #5 最新の onUpdate が呼ばれる（ref 化しても古い関数を呼び続けない）
 × |unit| src/hooks/useSSE.test.tsx > useSSE > #6 switching conversations 22 times (new onUpdate each time) does not recreate the connection 108ms
   → expected "vi.fn()" to be called 1 times, but got 22 times

⎯⎯⎯⎯⎯⎯⎯ Failed Tests 1 ⎯⎯⎯⎯⎯⎯⎯

 FAIL  |unit| src/hooks/useSSE.test.tsx > useSSE > #6 switching conversations 22 times (new onUpdate each time) does not recreate the connection
AssertionError: expected "vi.fn()" to be called 1 times, but got 22 times
 ❯ src/hooks/useSSE.test.tsx:189:23

 Test Files  1 failed (1)
      Tests  1 failed | 5 skipped (6)
```

赤。しかも `fetch` の呼び出し回数が**ちょうど22回**＝本番実測（会話切り替え22回）と一致する形で再現できた。

### 3-2. 直した後（退避していた直した版を戻す）

コマンド:
```
cd frontend && npx vitest run --config vitest.unit.config.ts --project unit src/hooks/useSSE.test.tsx --reporter=verbose
```

生の出力:
```
 RUN  v4.1.7 /root/worktrees/sa-main-ro/release-sse-abort-leak/frontend

 ✓ |unit| src/hooks/useSSE.test.tsx > useSSE > #1 aborts the open connection on cleanup (signal.aborted) 90ms
 ✓ |unit| src/hooks/useSSE.test.tsx > useSSE > #2 the old read loop does not call onUpdate after a new connection has started (no zombie) 123ms
 ✓ |unit| src/hooks/useSSE.test.tsx > useSSE > #3 does not recreate the connection when the identity of onUpdate changes 68ms
 ✓ |unit| src/hooks/useSSE.test.tsx > useSSE > #4 waits at least 2s before retrying after a failed connection (backoff unchanged) 11ms
 ✓ |unit| src/hooks/useSSE.test.tsx > useSSE > #5 calls the latest onUpdate (ref'd, so it does not keep calling a stale function) 64ms
 ✓ |unit| src/hooks/useSSE.test.tsx > useSSE > #6 switching conversations 22 times (new onUpdate each time) does not recreate the connection 66ms

 Test Files  1 passed (1)
      Tests  6 passed (6)
```

6本とも緑。この時点で #1〜#5 の `it()` 説明文字列を日本語から英語に書き換えた
（`npm run lint --max-warnings=0` が自分のテストファイルの `it()` の日本語リテラルを ADR-027 違反として拾い、
commit 前の `lint-staged` を止めるため。既存の `useExpiryRefresh.test.tsx` 等と同じ型＝説明は英語・コメントは日本語）。
期待値・測る内容は変えていない。

### 3-3. 巻き込み事故・`tsc`・`check:all`（守り手6本の最終状態で取り直し）

`src/hooks/` 配下:
```
 Test Files  11 passed (11)
      Tests  105 passed (105)
```

`src/pages/inbox/` 配下:
```
 Test Files  26 passed (26)
      Tests  190 passed (190)
```

`tsc --noEmit`: 出力なし（0件）。

`npm run check:all`: 終了コード 0（全28項目が `exited with code 0`）。
`npm run lint` は 0 errors・58 warnings（自分のテストファイルの日本語リテラル5件が無くなった分、63→58に減った。
残り58件は既存の無関係なファイルの既存警告）。

---

## 4. 独立審査 REQUEST_CHANGES への対応（H1・H2・守り手 #7・#8）

独立審査が変異試験12通りを実測し、判断1〜3の中心は正しいと確認したうえで、
設計の抜け2点（H1・H2）を指摘した。手本は `frontend/src/lib/realtime/RealtimeProvider.tsx`。

### 4-1. 直す前（H1・H2 を直す前のコミット済みの版）で #7・#8 が赤であることの確認

一時的に直前のコミット（`git show HEAD:frontend/src/hooks/useSSE.ts`）の内容に戻して実行。

コマンド:
```
cd frontend && npx vitest run --config vitest.unit.config.ts --project unit src/hooks/useSSE.test.tsx -t "#7|#8" --reporter=verbose
```

生の出力:
```
 RUN  v4.1.7 /root/worktrees/sa-main-ro/release-sse-abort-leak/frontend

 ↓ |unit| src/hooks/useSSE.test.tsx > useSSE > #1 aborts the open connection on cleanup (signal.aborted)
 ↓ |unit| src/hooks/useSSE.test.tsx > useSSE > #2 the old read loop does not call onUpdate after a new connection has started (no zombie)
 ↓ |unit| src/hooks/useSSE.test.tsx > useSSE > #3 does not recreate the connection when the identity of onUpdate changes
 ↓ |unit| src/hooks/useSSE.test.tsx > useSSE > #4 waits at least 2s before retrying after a failed connection (backoff unchanged)
 ↓ |unit| src/hooks/useSSE.test.tsx > useSSE > #5 calls the latest onUpdate (ref'd, so it does not keep calling a stale function)
 ↓ |unit| src/hooks/useSSE.test.tsx > useSSE > #6 switching conversations 22 times (new onUpdate each time) does not recreate the connection
 × |unit| src/hooks/useSSE.test.tsx > useSSE > #7 connects once hasSession() becomes true after an initial false (reconnect must be scheduled, not dropped) 39ms
   → expected "vi.fn()" to be called 1 times, but got 0 times
 × |unit| src/hooks/useSSE.test.tsx > useSSE > #8 reconnects 2s after a non-abort error mid-stream (recovers instead of dying) 17ms
   → expected "vi.fn()" to be called 2 times, but got 1 times

⎯⎯⎯⎯⎯⎯⎯ Failed Tests 2 ⎯⎯⎯⎯⎯⎯⎯

 FAIL  |unit| src/hooks/useSSE.test.tsx > useSSE > #7 connects once hasSession() becomes true after an initial false (reconnect must be scheduled, not dropped)
AssertionError: expected "vi.fn()" to be called 1 times, but got 0 times
 ❯ src/hooks/useSSE.test.tsx:221:23

 FAIL  |unit| src/hooks/useSSE.test.tsx > useSSE > #8 reconnects 2s after a non-abort error mid-stream (recovers instead of dying)
AssertionError: expected "vi.fn()" to be called 2 times, but got 1 times
 ❯ src/hooks/useSSE.test.tsx:251:23

⎯⎯⎯⎯⎯⎯ Unhandled Errors ⎯⎯⎯⎯⎯⎯

Vitest caught 1 unhandled error during the test run.
This might cause false positive tests. Resolve unhandled errors to make sure your tests are not affected.

⎯⎯⎯⎯ Unhandled Rejection ⎯⎯⎯⎯⎯
Error: stream broke
 ❯ src/hooks/useSSE.test.tsx:242:39

 Test Files  1 failed (1)
      Tests  2 failed | 6 skipped (8)
     Errors  1 error
```

赤。#7 は「fetch が0回のまま＝一生つながらない」、#8 は「2回目の fetch が来ない＝回復しない」。
加えて #8 では **未処理の拒否（Unhandled Rejection: Error: stream broke）が実際に発生**し、
H2 の指摘（`throw err` が `connect()` の外へ抜けて未処理の拒否になる）を裏付けた。

### 4-2. 直した後（H1・H2 を RealtimeProvider.tsx と同じ形に直す）

コマンド:
```
cd frontend && npx vitest run --config vitest.unit.config.ts --project unit src/hooks/useSSE.test.tsx --reporter=verbose
```

生の出力:
```
 RUN  v4.1.7 /root/worktrees/sa-main-ro/release-sse-abort-leak/frontend

 ✓ |unit| src/hooks/useSSE.test.tsx > useSSE > #1 aborts the open connection on cleanup (signal.aborted) 60ms
 ✓ |unit| src/hooks/useSSE.test.tsx > useSSE > #2 the old read loop does not call onUpdate after a new connection has started (no zombie) 110ms
 ✓ |unit| src/hooks/useSSE.test.tsx > useSSE > #3 does not recreate the connection when the identity of onUpdate changes 57ms
 ✓ |unit| src/hooks/useSSE.test.tsx > useSSE > #4 waits at least 2s before retrying after a failed connection (backoff unchanged) 5ms
 ✓ |unit| src/hooks/useSSE.test.tsx > useSSE > #5 calls the latest onUpdate (ref'd, so it does not keep calling a stale function) 58ms
 ✓ |unit| src/hooks/useSSE.test.tsx > useSSE > #6 switching conversations 22 times (new onUpdate each time) does not recreate the connection 57ms
 ✓ |unit| src/hooks/useSSE.test.tsx > useSSE > #7 connects once hasSession() becomes true after an initial false (reconnect must be scheduled, not dropped) 2ms
 ✓ |unit| src/hooks/useSSE.test.tsx > useSSE > #8 reconnects 2s after a non-abort error mid-stream (recovers instead of dying) 2ms

 Test Files  1 passed (1)
      Tests  8 passed (8)
```

8本とも緑。未処理の拒否も出なくなった（H2 の直しで `catch` を抜けるようになったため）。

### 4-3. 巻き込み事故・`tsc`・`check:all`（H1・H2 を含む最終状態）

`src/hooks/` 配下（1回目は `useFocusTrap.test.tsx` の C11 が無関係な一過性の理由でタイムアウトしたため
再実行。単発の事象であることは今回も確認済み＝前回の measurement §2-2 と同じ現象）:
```
 Test Files  11 passed (11)
      Tests  107 passed (107)
```

`src/pages/inbox/` 配下（1回目は `check:all` と同時にバックグラウンド実行したため、
vitest のワーカー起動がリソース競合でタイムアウトし2ファイルが "Unhandled Error" になった
＝テストの赤ではなく環境側の資源競合。単独で取り直して解消を確認）:
```
 Test Files  26 passed (26)
      Tests  190 passed (190)
```

`tsc --noEmit`: 出力なし（0件）。

`npm run check:all`: `EXIT_CODE=0`。全28項目が `exited with code 0`。
`npm run lint` は 0 errors・58 warnings（変化なし。自分のテストファイルに新規警告は無い）。

---

## まとめ（守り手8本の最終状態）

| 検査 | 直す前 | 直した後 |
|---|---|---|
| 守り手 #1 | 赤 | 緑 |
| 守り手 #2 | 赤 | 緑 |
| 守り手 #3 | 赤 | 緑 |
| 守り手 #4 | 緑 | 緑 |
| 守り手 #5 | 緑 | 緑 |
| 守り手 #6（本番の実測後に追加・会話切り替え22回を再現） | 赤（fetch 22回） | 緑（fetch 1回） |
| 守り手 #7（独立審査 H1） | 赤（fetch 0回＝一生つながらない） | 緑 |
| 守り手 #8（独立審査 H2） | 赤（1回のまま＋未処理の拒否） | 緑 |
| `src/hooks/` 全体 | - | 107/107 |
| `src/pages/inbox/` 全体 | - | 190/190 |
| `tsc --noEmit` | - | 0件 |
| `check:all` | - | exit 0（28/28） |

記録の訂正（R1〜R4）は `docs/handoff/sse-abort-leak/recon.md`（§2・§6・§8）と
`docs/handoff/sse-abort-leak/design.md`（§2・§3・§4・受け入れ基準・計画票・継続・維持の仕組み）に反映済み。

本番での測り直し（design.md §4 の表：常時接続の回数・503・毎分あたり）は反映後に別途実施する
（design.md 計画票ステップ6、Planner 担当）。

