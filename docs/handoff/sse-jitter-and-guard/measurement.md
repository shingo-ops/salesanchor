# 測定記録 — 常時接続の再発防止（ばらつき＋機械の見張り）

生の出力をそのまま貼る。コマンドはすべて `frontend/` で実行。

---

## 1. 直す前に測る（守り手 #9〜#11、design.md §5）

コマンド: `npx vitest run --config vitest.unit.config.ts --project unit src/hooks/useSSE.test.tsx -t "#9|#10|#11"`
（この時点では `frontend/src/hooks/useSSE.ts` は未修正＝固定の倍々のみ・Math.random 0件）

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

同じ3本を新設した `frontend/src/lib/realtime/RealtimeProvider.test.tsx`（この時点では `frontend/src/lib/realtime/RealtimeProvider.tsx` も未修正）に対しても実行:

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

「2 件」＝ `frontend/src/hooks/useSSE.ts` と `frontend/src/lib/realtime/RealtimeProvider.tsx` のみ（recon.md §1 の全数確認と一致）。

---

## 4. 測り直す（最終状態・design.md §5 ステップ4）

`frontend/src/lib/realtime/RealtimeProvider.test.tsx` を既存2本＋新設3本（#9〜#11）の5本にマージした最終状態で再実行。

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

## まとめ（独立審査前）

| 項目 | 結果 |
|---|---|
| 直す前の #9（useSSE・RealtimeProvider 両方） | 赤（想定どおり） |
| 直す前の #10・#11（両方） | 緑（想定どおり） |
| 直した後の #1〜#14（全部） | 緑 |
| `src/hooks/` `src/lib/` 単体試験 | 36 ファイル・330件 全部緑 |
| `npx tsc --noEmit` | 0件 |
| `npm run check:all`（新検査込み29本） | 全部 exit 0 |

---

## 5. 独立審査 REQUEST_CHANGES への対応（2027-01-01）

①（ばらつき）は指摘ゼロ。②（機械の見張り）に欠陥が集中していたため、以下を実測で確認しながら直した。
`frontend/src/hooks/useSSE.ts`・`frontend/src/lib/realtime/RealtimeProvider.tsx`（①の実装本体）・守り手 #4・#9〜#11 は**一切変更していない**
（`git diff --stat -- frontend/src/hooks/useSSE.ts frontend/src/lib/realtime/RealtimeProvider.tsx` が空であることを確認済み）。

### 5-1. B-1: 検査自身の試験がどこからも実行されない → 実測で確認してから直した

**直す前**（`checkSseAbortSignal()` の先頭に `return { checked: 2, violations: [] };` を挿入して骨抜きにした状態）:

```
$ node scripts/check-sse-abort-signal.js
✅ SSE 中断チェック PASSED（text/event-stream 使用 2 件、すべて signal と abort() あり）
EXIT=0
```

骨抜きのまま `npm run test:scripts`（新設。このときはまだ `frontend/package.json` に無かったので直接 `node --test`）を実行:

```
# tests 42
# pass 35
# fail 6
# skipped 1
```

骨抜きのまま `npm run check:all` を実行（`test:scripts` を `check:all` に追加した後）:

```
[29] > salesanchor-frontend@1.0.0 test:scripts
[29] npm run test:scripts exited with code 1
check:all EXIT=1
```

→ **検査を骨抜きにすると CI（`check:all`）が赤になることを実測で確認**。直し（`frontend/package.json` に
`"test:scripts": "node --test scripts/test-*.js"` を追加し `check:all` に並べる）の後、骨抜きコードを
元に戻して確認済み（`git diff --stat scripts/check-sse-abort-signal.js` が空）。

### 5-2. B-2: 空振り（対象0件）でも緑 / EventSource 未対応 → 実測で確認してから直した

**直す前**（審査役と同じ2つの再現手順を実行）:

```
split-accept (Accept を "text/event" + "-stream" と分割):
  {"checked":0,"violations":[]}
EventSource without close:
  （checked は走査対象にすら入らず、どちらも検出されない）
```

直し（`checked===0` を違反として扱う・`new EventSource(...)` も対象に加えて `close()` を要求する）の後、
同じ2つの再現手順を再実行:

```
split-accept (checked===0 を異常として検出):
  {"checked":0,"violations":[{"file":"...","reason":"常時接続（text/event-stream・EventSource）の使用箇所が0件。見張りの対象が消えた（検査をすり抜けた可能性と区別できないため、異常として扱う）"}]}
EventSource without close (now fails):
  {"checked":1,"violations":[{"file":".../event-source-no-close.ts","reason":"EventSource の後片付けで .close() を呼んでいない"}]}
```

→ **対象0件で赤になることを実測で確認**。実物の `frontend/src` に対しては引き続き合格（`checked:2`）:

```
$ node scripts/check-sse-abort-signal.js
✅ SSE 中断チェック PASSED（常時接続 使用 2 件、すべて signal/abort・close あり）
```

守り手（`frontend/scripts/test-check-sse-abort-signal.js`、全11件）:

```
# tests 11
# pass 11
# fail 0
```

### 5-3. B-3: 「check:concurrently が外しを止める」は事実と違った → 記録を訂正

`frontend/scripts/check-concurrently-usage.js:22` は `checkAll.startsWith('concurrently ')` しか
見ておらず、並びの中身は照合していないことを確認済み（`frontend/scripts/check-page-header-actions.js`
が `frontend/package.json` から1度も呼ばれていない取り残しが実在することでも裏付けられる）。
design.md の該当行（維持の仕組み・最終行）を事実に合わせて訂正した。
照合の追加（任意）は、既存の取り残しを即座に赤にしてしまう（他人の担当分）ため見送り、
継続 H6 として記録した（PO・担当との合意が先）。

### 5-4. B-4: 「すり抜け方を#13・#14で固定した」は言い過ぎ → 記録を訂正 + (c)型の見本を試験に追加

design.md の弊害・トレードオフ欄を、実際に押さえている2型（signal 文字列が完全に消える／
abort 文字列が完全に消える）だけに限定し、押さえられていない3型（a・b・c）を明示した。
(c) 型（同じファイルの無関係な fetch が条件を満たす）の見本を試験に追加し、
**現状ではすり抜けて合格してしまうこと自体を固定**（直してはいない。継続 H5）:

```
known gap (c): a second, unrelated fetch with signal+abort in the same file lets a non-compliant SSE fetch slip through
ok ({"checked":1,"violations":[]}  ← 本来は赤になるべきだが、現状はすり抜けて合格)
```

### 5-5. その他の記録の訂正

- 対象ADR: `ADR-137` は repo に同番号が3本あり特定できないため `ADR-1016`
  （`frontend/src/lib/realtime/RealtimeProvider.tsx:2` が自ら掲げる「即時反映の合図の標準」）に訂正（design.md・recon.md 両方）
- `frontend/scripts/test-check-sse-abort-signal.js` の `check-content-toolbar.js` への誤った参照を削除

### 5-6. D-7（任意）: 守り手が両端しか測っていない → 中間値のテストを追加して実測で確認

審査役の実測（待ちが1000msか2000msの二択になる壊し方で#9〜#11が16件すべて緑だった）を
自分でも再現してから直した。`frontend/src/hooks/useSSE.ts` の `jitteredDelay` を一時的に
`Math.random() < 0.5 ? delay / 2 : delay` という二択の壊れ方に書き換えて測定:

```
$ npx vitest run ... src/hooks/useSSE.test.tsx
 Test Files  1 failed (1)
      Tests  1 failed | 11 passed (12)
  × D-7 jitter takes the exact midpoint delay for a mid-range random() value (not just the two edges)
    AssertionError: expected "vi.fn()" to be called 2 times, but got 1 times
```

→ **新設した D-7（中間値 rand=0.5 で 1500ms ちょうどを要求）だけが落ち、#9〜#11（既存・変更禁止）は
11件とも緑のまま**。審査役の指摘どおり #9〜#11 は二択の壊し方を検出できず、D-7 がそれを補うことを確認。
`frontend/src/hooks/useSSE.ts` を元に戻して確認済み（`git diff --stat` が空）。`frontend/src/lib/realtime/RealtimeProvider.test.tsx` にも同じ D-7 を追加。

---

## 6. 最終まとめ（独立審査対応後）

`src/hooks/` `src/lib/` 単体試験:

```
 Test Files  36 passed (36)
      Tests  332 passed (332)
```

`npx tsc --noEmit`: 0件。

`npm run check:all`（`test:scripts` を含む30本）: 全部 exit 0（`grep "exited with code" | sort`
で [0]〜[29] の30行すべて `exited with code 0` を確認済み）。

`npm run test:scripts`（検査自身の守り手。46件 = sse-abort-signal 11件 + icon-sizes 35件）:

```
# tests 46
# pass 45
# fail 0
# skipped 1
```

（skipped 1 は root ユーザーで実行しているための chmod 試験の既存スキップで、本件と無関係）

| 項目 | 結果 |
|---|---|
| B-1（検査自身の試験がCIから実行されない） | 直した。骨抜き→赤を実測 |
| B-2（空振り/EventSource未対応） | 直した。審査役と同じ再現手順で赤を実測 |
| B-3（記録の誤り） | 訂正した。照合の追加（任意）は他担当分のため見送り |
| B-4（記録の誤り + (c)型の見本） | 訂正 + 見本追加（検出自体は直していない。継続H5） |
| その他の記録誤り（ADR番号・誤参照） | 訂正した |
| D-7（任意・中間値） | 追加した。二択の壊し方で赤を実測 |
| ①（ばらつき実装・守り手#4・#9〜#11） | 無変更（指摘ゼロのため） |
