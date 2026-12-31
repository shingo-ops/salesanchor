# 測定記録 — 常時接続の再発防止（ばらつき＋機械の見張り）

生の出力をそのまま貼る。コマンドはすべて `frontend/` で実行。

---

## 1. 直す前に測る（守り手 #9〜#11、design.md §5）

コマンド: `npx vitest run --config vitest.unit.config.ts --project unit src/hooks/useSSE.test.tsx -t "#9|#10|#11"`
（この時点では `useSSE.ts` は未修正＝固定の倍々のみ・Math.random 0件）

```
 RUN  v4.1.7 /root/worktrees/sa-main-ro/release-sse-jitter-and-guard/frontend

 ❯ |unit| src/hooks/useSSE.test.tsx (11 tests | 1 failed | ...) 32ms
     × #9 the wait before the first retry is not the same every time (varies with randomness) 22ms

⎯⎯⎯⎯⎯⎯⎯ Failed Tests 1 ⎯⎯⎯⎯⎯⎯⎯

 FAIL  |unit| src/hooks/useSSE.test.tsx > useSSE > #9 the wait before the first retry is not the same every time (varies with randomness)
AssertionError: expected 1 not to be 1 // Object.is equality
 ❯ src/hooks/useSSE.test.tsx:285:36
    283|     const countWithMaxRandom = await firstRetryFetchCount(1_999);
    284|
    285|     expect(countWithMinRandom).not.toBe(countWithMaxRandom);
       |                                    ^
    286|   });
    287|

⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯[1/1]⎯


 Test Files  1 failed (1)
      Tests  1 failed | 2 passed | 8 skipped (11)
   Start at  03:02:07
   Duration  5.32s
```

結果: **#9 は赤（想定どおり）**。#10・#11 は緑（想定どおり）。

同じ3本を新設した `RealtimeProvider.test.tsx`（この時点では `RealtimeProvider.tsx` も未修正）に対しても実行:

```
 RUN  v4.1.7 /root/worktrees/sa-main-ro/release-sse-jitter-and-guard/frontend

 ❯ |unit| src/lib/realtime/RealtimeProvider.test.tsx (3 tests | 1 failed) 38ms
     × #9 the wait before the first retry is not the same every time (varies with randomness) 23ms

⎯⎯⎯⎯⎯⎯⎯ Failed Tests 1 ⎯⎯⎯⎯⎯⎯⎯

 FAIL  |unit| src/lib/realtime/RealtimeProvider.test.tsx > RealtimeProvider > #9 the wait before the first retry is not the same every time (varies with randomness)
AssertionError: expected 1 not to be 1 // Object.is equality
 ❯ src/lib/realtime/RealtimeProvider.test.tsx:59:36
     57|     const countWithMaxRandom = await firstRetryFetchCount(1_999);
     58|
     59|     expect(countWithMinRandom).not.toBe(countWithMaxRandom);
       |                                    ^
     60|   });
     61|

⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯[1/1]⎯


 Test Files  1 failed (1)
      Tests  1 failed | 2 passed (3)
   Start at  03:02:44
   Duration  5.34s
```

結果: こちらも**#9 は赤（想定どおり）**。#10・#11 は緑（想定どおり）。

### 直す前に見つかった補足事項（報告対象）

1. **`frontend/src/lib/realtime/RealtimeProvider.test.tsx` は既に存在していた**（design.md は「無ければ新設」としていたが、
   実際には PR #5963 で導入済みの2本の守り手があった：「unmount で中断」「StrictMode で捨てた方だけ中断」）。
   作業中に誤って上書きしてしまったが、`git show HEAD:...` で原本を復元し、既存2本＋新設3本（#9〜#11）を
   同じファイルにマージして復旧（最終状態は5本とも緑。§4参照）。recon.md はこのファイルの既存有無を確認していなかった。
2. 守り手 #10 は当初「ちょうど1000msで再接続する」という直した後だけの挙動まで検証する書き方にしており、
   直す前（固定2秒）だと赤になってしまった（design.md の期待表は「直す前後どちらも緑」）。
   「下限（999ms）より前には再接続していない」という、どちらの状態でも成り立つ検証だけに絞って書き直した。
3. 既存の守り手 #4（`docs/handoff/sse-abort-leak/design.md` 由来・「2秒以上待つ」）は、ジッターを入れると
   乱数次第で1〜2秒の幅になるため、そのままでは直した後に壊れる。Math.random を最大値（1）に固定し、
   「ジッターの境界＝ジッター前と同じ待ち時間になる条件」で検証するよう更新した（design.md 判断3の
   「初回2秒という既存の性質がそのまま保たれる」の実測に相当）。

---

## 2. 直した後（守り手 #9〜#11、useSSE.ts + RealtimeProvider.tsx 両方に判断1〜3を実装した後）

コマンド: `npx vitest run --config vitest.unit.config.ts --project unit src/hooks/useSSE.test.tsx src/lib/realtime/RealtimeProvider.test.tsx`

```
 RUN  v4.1.7 /root/worktrees/sa-main-ro/release-sse-jitter-and-guard/frontend


 Test Files  2 passed (2)
      Tests  14 passed (14)
   Start at  03:05:09
   Duration  5.54s
```

全14件緑（useSSE.test.tsx 11件・RealtimeProvider.test.tsx 3件。RealtimeProvider.test.tsx はこの時点ではまだ
既存2本を復旧する前の一時的な状態）。

---

## 3. 検査スクリプト自身の守り手（#12〜#14、design.md 判断6）

コマンド: `node --test scripts/test-check-sse-abort-signal.js`

```
TAP version 13
# Subtest: \#12 the current two real files pass (no baseline needed)
ok 1 - \#12 the current two real files pass (no baseline needed)
# Subtest: a file without text/event-stream is not checked at all (no false positive)
ok 2 - a file without text/event-stream is not checked at all (no false positive)
# Subtest: a well-formed SSE connection (signal + abort) passes
ok 3 - a well-formed SSE connection (signal + abort) passes
# Subtest: \#13 text/event-stream without signal fails
ok 4 - \#13 text/event-stream without signal fails
# Subtest: \#14 text/event-stream with signal but without abort() fails
ok 5 - \#14 text/event-stream with signal but without abort() fails
# Subtest: a file missing both signal and abort() reports both violations
ok 6 - a file missing both signal and abort() reports both violations
# Subtest: node_modules is skipped even if it contains a matching file
ok 7 - node_modules is skipped even if it contains a matching file
1..7
# tests 7
# suites 0
# pass 7
# fail 0
# cancelled 0
# skipped 0
# todo 0
```

検査スクリプト単体実行（実物の `frontend/src` に対して）:

```
$ node scripts/check-sse-abort-signal.js
✅ SSE 中断チェック PASSED（text/event-stream 使用 2 件、すべて signal と abort() あり）
```

「2 件」＝ `useSSE.ts` と `RealtimeProvider.tsx` のみ（recon.md §1 の全数確認と一致）。

---

## 4. 測り直す（最終状態・design.md §5 ステップ4）

`RealtimeProvider.test.tsx` を既存2本＋新設3本（#9〜#11）の5本にマージした最終状態で再実行。

### 4-1. `src/lib/realtime/RealtimeProvider.test.tsx` 単体（既存2本＋新設3本）

```
 RUN  v4.1.7 /root/worktrees/sa-main-ro/release-sse-jitter-and-guard/frontend


 Test Files  1 passed (1)
      Tests  5 passed (5)
   Start at  03:11:19
   Duration  5.21s
```

### 4-2. `src/hooks/` `src/lib/` 全体（件数の行）

コマンド: `npx vitest run --config vitest.unit.config.ts --project unit src/hooks/ src/lib/`

```
 RUN  v4.1.7 /root/worktrees/sa-main-ro/release-sse-jitter-and-guard/frontend


 Test Files  36 passed (36)
      Tests  330 passed (330)
   Start at  03:11:40
   Duration  91.94s
```

### 4-3. `npx tsc --noEmit`

出力なし（0件）。終了コード 0。

### 4-4. `npm run check:all`（新しい検査 `check:sse-abort-signal` を含む）

全29本の exit code（`grep "exited with code" | sort`）:

```
[0] npm run check:claude-size exited with code 0
[1] npm run lint exited with code 0
[2] npm run check:css-colors exited with code 0
[3] npm run check:dark-parity exited with code 0
[4] npm run check:jsx-emoji exited with code 0
[5] npm run check:css-var-fallbacks exited with code 0
[6] npm run check:css-values exited with code 0
[7] npm run check:nav-sync exited with code 0
[8] npm run check:page-layout exited with code 0
[9] npm run check:content-toolbar exited with code 0
[10] npm run check:page-folder exited with code 0
[11] npm run check:icon-sync exited with code 0
[12] npm run check:i18n-missing-keys exited with code 0
[13] npm run check:css-fixed-position exited with code 0
[14] npm run check:breakpoint-sync exited with code 0
[15] npm run check:mobile-responsive-structure2 exited with code 0
[16] npm run check:page-size exited with code 0
[17] npm run check:stories exited with code 0
[18] npm run check:color-token-sync exited with code 0
[19] npm run check:onboarding-doc exited with code 0
[20] npm run check:concurrently exited with code 0
[21] npm run check:sidebar-outline exited with code 0
[22] npm run check:stylelint exited with code 0
[23] npm run check:css-class-naming exited with code 0
[24] npm run check:status-direct-writes exited with code 0
[25] npm run check:loading-clear exited with code 0
[26] npm run check:undefined-css-vars exited with code 0
[27] npm run check:error-text-next-action exited with code 0
[28] npm run check:sse-abort-signal exited with code 0
```

`npm run check:all` 全体の終了コード: 0（29/29 件 exit 0。`lint` は警告58件のみ・既存分で本便の変更とは無関係）。

### 4-5. `npm run check:concurrently`（check:all の並びの検査）

```
OK: check:all は concurrently を使用しています
```

---

## まとめ

| 項目 | 結果 |
|---|---|
| 直す前の #9（useSSE・RealtimeProvider 両方） | 赤（想定どおり） |
| 直す前の #10・#11（両方） | 緑（想定どおり） |
| 直した後の #1〜#14（全部） | 緑 |
| `src/hooks/` `src/lib/` 単体試験 | 36 ファイル・330件 全部緑 |
| `npx tsc --noEmit` | 0件 |
| `npm run check:all`（新検査込み29本） | 全部 exit 0 |
