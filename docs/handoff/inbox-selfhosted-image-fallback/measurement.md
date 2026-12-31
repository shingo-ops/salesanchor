# 測定記録 — 自社配信画像の代替表示（継続 E4）

**実行環境**: `/root/worktrees/sa-main-ro/release-inbox-selfhosted-image-fallback`（ブランチ
`release/inbox-selfhosted-image-fallback`）。`frontend/node_modules` が無かったため、
計測前に `npm install` を実行（754 packages / 57s）。

---

## 1. 直す前（守り手 #1〜#4 を追加しただけ・実装は未変更）

コマンド:

```
cd frontend && npx vitest run --config vitest.unit.config.ts --project unit \
  src/pages/inbox/InboxMessageThread.attachmentSigned.test.tsx
```

生の出力（冒頭の件数行と失敗一覧。フル DOM ダンプ部分は省略せず末尾に全文も残す）:

```
 RUN  v4.1.7 /root/worktrees/sa-main-ro/release-inbox-selfhosted-image-fallback/frontend

 ❯ |unit| src/pages/inbox/InboxMessageThread.attachmentSigned.test.tsx (7 tests | 3 failed) 106ms
     × #1 自社配信の <img> が失敗したら代替表示の文言が出る 13ms
     × #2 自社配信の失敗時は api.get を一切呼ばない（独立審査 H1 の再発防止） 11ms
     × #4 住所が変わったら、もう一度読みに行く（古い失敗を引きずらない） 6ms

⎯⎯⎯⎯⎯⎯⎯ Failed Tests 3 ⎯⎯⎯⎯⎯⎯⎯

 FAIL  |unit| src/pages/inbox/InboxMessageThread.attachmentSigned.test.tsx > InboxMessageThread — 自社配信画像の読み込み失敗時の代替表示（継続 E4） > #1 自社配信の <img> が失敗したら代替表示の文言が出る
TestingLibraryElementError: Unable to find an element with the text: inbox.imageUnavailableReload. This could be because the text is broken up by multiple elements. In this case, you can provide a function for your text matcher to make your matcher more flexible.
(... DOM ダンプ省略。失敗理由は一貫して「inbox.imageUnavailableReload のテキストが見つからない」...)

 FAIL  |unit| src/pages/inbox/InboxMessageThread.attachmentSigned.test.tsx > InboxMessageThread — 自社配信画像の読み込み失敗時の代替表示（継続 E4） > #2 自社配信の失敗時は api.get を一切呼ばない（独立審査 H1 の再発防止）
TestingLibraryElementError: Unable to find an element with the text: inbox.imageUnavailableReload. (同上)

 FAIL  |unit| src/pages/inbox/InboxMessageThread.attachmentSigned.test.tsx > InboxMessageThread — 自社配信画像の読み込み失敗時の代替表示（継続 E4） > #4 住所が変わったら、もう一度読みに行く（古い失敗を引きずらない）
TestingLibraryElementError: Unable to find an element with the text: inbox.imageUnavailableReload. (同上)

 Test Files  1 failed (1)
      Tests  3 failed | 4 passed (7)
   Start at  01:47:51
   Duration  6.93s (transform 703ms, setup 74ms, import 2.31s, tests 106ms, environment 3.92s)
```

**判定**: 7件中「#1・#2・#4」の3件が赤、「#3（外部CDNの劣化していないことの確認）」を含む
残り4件（既存3件＋新規#3）が緑。design.md §4 の想定どおり（#1・#2・#4 が赤、#3 が緑）。
想定と異なる結果は無かった。

**試験コードの訂正（実装を直す前に気づいた・設計は変えていない）**: 当初 `toBeInTheDocument()`
（jest-dom）を使ったが、このリポジトリの vitest 設定は jest-dom のマッチャーを読み込んでおらず、
直した後に実行すると `Error: Invalid Chai property: toBeInTheDocument` になった
（直す前は `getByText` 自体が「見つからない」で例外を投げるため、この行までたどり着かず隠れていた）。
同じファイル内の既存試験や他の inbox 配下の試験の書き方（`toBeTruthy()` / `queryByText(...).toBeNull()`）
に合わせて書き直し、**直す前の状態に production コードだけを一時的に戻して**（`git checkout --`
で `InboxMessageThread.tsx` のみを戻し、直した版は退避）再計測した。結果は下（再計測版）のとおり、
最初の計測と同じ「#1・#2・#4 が赤、#3 が緑」。

### 1-b. 試験コードの訂正後に同じ条件で再計測（production コードは直す前のまま）

```
 RUN  v4.1.7 /root/worktrees/sa-main-ro/release-inbox-selfhosted-image-fallback/frontend

 ❯ |unit| src/pages/inbox/InboxMessageThread.attachmentSigned.test.tsx (7 tests | 3 failed) 99ms
     × #1 自社配信の <img> が失敗したら代替表示の文言が出る 13ms
     × #2 自社配信の失敗時は api.get を一切呼ばない（独立審査 H1 の再発防止） 13ms
     × #4 住所が変わったら、もう一度読みに行く（古い失敗を引きずらない） 6ms

⎯⎯⎯⎯⎯⎯⎯ Failed Tests 3 ⎯⎯⎯⎯⎯⎯⎯

 FAIL  |unit| ... > #1 自社配信の <img> が失敗したら代替表示の文言が出る
TestingLibraryElementError: Unable to find an element with the text: inbox.imageUnavailableReload.
(#2・#4 も同じ理由で失敗。DOM ダンプは省略)

 Test Files  1 failed (1)
      Tests  3 failed | 4 passed (7)
   Start at  01:50:xx
```

再計測後、退避していた直した版の `InboxMessageThread.tsx` を復元した。

---

## 2. 直した後

実装は design.md §2 判断1〜4 のとおり（`frontend/src/pages/inbox/InboxMessageThread.tsx` の
自社配信の枝に `onError` を追加・通信は一切しない・鍵は住所の文字列の `useState`・
会話切り替えでリセット・新設した `inbox.imageUnavailableReload` で代替表示）。

### 2-1. 守り手4本（直した後）

コマンド:

```
cd frontend && npx vitest run --config vitest.unit.config.ts --project unit \
  src/pages/inbox/InboxMessageThread.attachmentSigned.test.tsx
```

生の出力:

```
 RUN  v4.1.7 /root/worktrees/sa-main-ro/release-inbox-selfhosted-image-fallback/frontend


 Test Files  1 passed (1)
      Tests  7 passed (7)
   Start at  01:50:48
   Duration  7.41s (transform 774ms, setup 87ms, import 2.61s, tests 106ms, environment 4.14s)
```

**判定**: 7件（既存3件＋新規4件）すべて緑。#1・#2・#4 は赤→緑、#3 は緑のまま（劣化なし）。

### 2-2. 受信箱配下の単体テスト全部

コマンド:

```
cd frontend && npx vitest run --config vitest.unit.config.ts --project unit src/pages/inbox/
```

生の出力（末尾の件数行）:

```
 RUN  v4.1.7 /root/worktrees/sa-main-ro/release-inbox-selfhosted-image-fallback/frontend


 Test Files  25 passed (25)
      Tests  181 passed (181)
   Start at  01:51:06
   Duration  54.74s (transform 62.92s, setup 12.51s, import 131.75s, tests 8.52s, environment 199.37s)
```

**判定**: 25ファイル・181件すべて緑。

### 2-3. tsc --noEmit

**前提の注記**: この作業場所は新規 worktree で `frontend/node_modules` も生成物
（`src/api/generated/schema.d.ts`・`iconSizes.ts`）も無かったため、まず
`npm install` → `npm run generate:icon-sizes` → `npm run generate:api-types` を実行した
（本便の変更とは無関係の、作業場所セットアップの手順）。

コマンド: `cd frontend && npx tsc --noEmit`

生の出力: （標準出力・標準エラーとも空。終了コード 0）

```
EXIT=0
```

**判定**: 0件。

### 2-4. npm run check:all

コマンド: `cd frontend && npm run check:all`

結果: 終了コード 0（全チェック PASSED / exited with code 0）。要点の行（生の出力から抜粋。
全文は本便の作業ログに保持）:

```
[4] ✅ JSX絵文字チェック PASSED
[5] ✅ CSS var フォールバックチェック PASSED
[3] ✅ ダークモード変数パリティチェック PASSED (139 変数すべて対応済み)
[7] ✅ nav-title-sync チェック PASSED
[8] ✅ PageLayout チェック PASSED（raw <h2> なし・subtitleKey 付与済み）
[2] ✅ CSS色チェック PASSED（hex・rgba 違反なし）
[6] ✅ CSS数値ハードコードチェック PASSED
[11] [icon-sync] ✅ All 5 icon sizes in sync (tokens.css ↔ iconSizes.ts)
[10] ✅ ページフォルダ構造チェック PASSED
[12] ✅ i18n key check PASSED (all prefixes)
[9] ✅ 操作台チェック PASSED（page-content-actions の使用なし）
[15] [structure2] PASSED: first-phase scope に 640px の直書きなし
[14] [breakpoint-sync] ✅ All 5 breakpoints in sync (tokens.css ↔ breakpoints.ts)
[13] ✅ CSS position:fixed チェック PASSED
[16] ✅ ページサイズチェック PASSED
[20] OK: check:all は concurrently を使用しています
[18] [color-token-sync] ✅ 全 37 カラートークンが同期済み（index.css ↔ DesignSystemPage COLOR_TOKENS）
[27] ✅ error-text-next-action: 基準どおり（違反 204 件・例外 0 件）
[0] ✅ CLAUDE.md サイズチェック PASSED
[1] ✖ 58 problems (0 errors, 58 warnings)   ← npm run lint exited with code 0（既存の警告のみ。
                                                InboxMessageThread.tsx / ja.json / en.json /
                                                attachmentSigned.test.tsx に起因する警告は0件）
```

**判定**: `check:error-text-next-action` の違反件数 204 件は直す前と同じ（新設した
`inbox.imageUnavailableReload` は「できません」＋「ください」の両方を含むため違反に数えられていない
＝基準表を増やしていない）。`check:i18n-missing-keys` も PASSED（ja/en 両方にキーを入れたため）。
全項目が exited with code 0。
