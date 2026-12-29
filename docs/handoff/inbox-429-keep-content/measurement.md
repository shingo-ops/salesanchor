# measurement: 429 で本文を消さない（design.md §4 の実測）

試験ファイル: `frontend/src/pages/inbox/useInboxState.rateLimit429.test.tsx`
コマンド: `cd frontend && npx vitest run --config vitest.unit.config.ts --project unit src/pages/inbox/useInboxState.rateLimit429.test.tsx`

## 直す前（起点 f43fd0243）

想定（design.md §4）: #1 が赤・#2〜#5 が緑。**実測も一致**。

```
 RUN  v4.1.7 /root/worktrees/salesanchor/release-inbox-429-keep-content/frontend

 ❯ |unit| src/pages/inbox/useInboxState.rateLimit429.test.tsx (5 tests | 1 failed) 689ms
     × #1 keeps the message body when an already-loaded thread hits 429 184ms

⎯⎯⎯⎯⎯⎯⎯ Failed Tests 1 ⎯⎯⎯⎯⎯⎯⎯

 FAIL  |unit| src/pages/inbox/useInboxState.rateLimit429.test.tsx > useInboxState - 429 keeps message body (design.md §4) > #1 keeps the message body when an already-loaded thread hits 429
AssertionError: Target cannot be null or undefined.
 ❯ src/pages/inbox/useInboxState.rateLimit429.test.tsx:129:56
    127|     });
    128|     await waitFor(() => expect(view.result.current.msgError).not.toBe(…
    129|     expect(view.result.current.messagesData?.messages).toHaveLength(1);
       |                                                        ^
    130|     view.unmount();
    131|   });

⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯[1/1]⎯


 Test Files  1 failed (1)
      Tests  1 failed | 4 passed (5)
   Start at  18:04:27
   Duration  16.58s (transform 656ms, setup 318ms, import 2.46s, tests 689ms, environment 11.57s)
```

## 直した後

直し: `frontend/src/pages/inbox/useInboxState.ts` の `loadMessages` の catch で、
429（`ApiError` かつ `status === 429`）のときだけ `setMsgFailedId(leadId)` を呼ばないようにした。
それ以外（`setMsgError` は必ず呼ぶ／`msgTransientErrorCountRef` には触らない／502・503 の経路）は変更なし。

想定: 5本とも緑。**実測も一致**。

```
 RUN  v4.1.7 /root/worktrees/salesanchor/release-inbox-429-keep-content/frontend


 Test Files  1 passed (1)
      Tests  5 passed (5)
   Start at  18:05:49
   Duration  17.67s (transform 1.14s, setup 301ms, import 3.59s, tests 863ms, environment 12.06s)
```

## 検査（§4）

やり直し（`git reset --mixed f43fd0243` で履歴を作り直した）後に、design.md §4 の検査を順に流した。
いずれも作業ツリーは「直した後」の状態（4ファイル・397行追加1行削除）のまま。

### 1. 受信箱配下の単体テスト全部（翻訳の既存テストを含む）

コマンド: `cd frontend && npx vitest run --config vitest.unit.config.ts --project unit src/pages/inbox/`

```
 RUN  v4.1.7 /root/worktrees/salesanchor/release-inbox-429-keep-content/frontend


 Test Files  24 passed (24)
      Tests  171 passed (171)
   Start at  18:51:40
   Duration  90.84s (transform 80.64s, setup 23.06s, import 215.76s, tests 10.96s, environment 300.40s)
```

24 ファイル全部緑・171 件全部緑（守り手の `useInboxState.rateLimit429.test.tsx` の5本を含む）。

### 2. `npm run generate:api-types` → `npx tsc --noEmit`

```
> salesanchor-frontend@1.0.0 generate:api-types
> openapi-typescript api-contract/openapi.json -o src/api/generated/schema.d.ts

✨ openapi-typescript 7.13.0
🚀 api-contract/openapi.json → src/api/generated/schema.d.ts [1.3s]
```

生成後 `git status --short` で `src/api/generated/schema.d.ts` に差分なし（既存のまま）。

`npx tsc --noEmit` の出力:

```
(標準出力・標準エラーともに空。終了コード 0)
```

0件（＝エラーなし）。

### 3. `npm run check:all`

全28項目（`check:claude-size` 〜 `lint` まで concurrently で並列実行）が `exited with code 0`。
件数で確認した行:

- `[3] ✅ ダークモード変数パリティチェック PASSED (139 変数すべて対応済み)`
- `[17] ✅ check:stories — 全 75 コンポーネントに stories が存在します`
- `[18] [color-token-sync] ✅ 全 37 カラートークンが同期済み（index.css ↔ DesignSystemPage COLOR_TOKENS）`
- `[21] [sidebar-outline] ✅ NAV_ICONS 21項目 + LeadChatIcon — 全て outline バリアント`
- `[27] ✅ error-text-next-action: 基準どおり（違反 204 件・例外 0 件）`
- `[26] ✅ undefined-css-vars: 基準どおり（13 ファイル・合計 26）`
- `[25] ✅ loading-clear: 基準どおり（51 ファイル・69 行）`
- `[0] ⚠️  tools/claude-channels/intake/CLAUDE.md: LIMITS 未登録 — check-claude-size.js の LIMITS 配列に追加してください（ADR-076・ADR-1040）`（既存の警告・本便の変更とは無関係）
- `[1] ✖ 58 problems (0 errors, 58 warnings)` → `npm run lint exited with code 0`（警告のみ・エラー0。全て本便の変更と無関係な既存ファイルの警告）

28本全部が `exited with code 0`。Bash の `$?` も `0`。

生の出力全文（抜粋なし・末尾の `lint` の警告一覧まで含む）:

```
> salesanchor-frontend@1.0.0 check:all
> concurrently --kill-others-on-fail --max-processes 6 "npm run check:claude-size" "npm run lint" "npm run check:css-colors" "npm run check:dark-parity" "npm run check:jsx-emoji" "npm run check:css-var-fallbacks" "npm run check:css-values" "npm run check:nav-sync" "npm run check:page-layout" "npm run check:content-toolbar" "npm run check:page-folder" "npm run check:icon-sync" "npm run check:i18n-missing-keys" "npm run check:css-fixed-position" "npm run check:breakpoint-sync" "npm run check:mobile-responsive-structure2" "npm run check:page-size" "npm run check:stories" "npm run check:color-token-sync" "npm run check:onboarding-doc" "npm run check:concurrently" "npm run check:sidebar-outline" "npm run check:stylelint" "npm run check:css-class-naming" "npm run check:status-direct-writes" "npm run check:loading-clear" "npm run check:undefined-css-vars" "npm run check:error-text-next-action"

[5] 
[5] > salesanchor-frontend@1.0.0 check:css-var-fallbacks
[5] > node scripts/check-css-var-fallbacks.js
[5] 
[4] 
[4] > salesanchor-frontend@1.0.0 check:jsx-emoji
[4] > node scripts/check-jsx-emoji.js
[4] 
[5] ✅ CSS var フォールバックチェック PASSED
[4] ✅ JSX絵文字チェック PASSED
[5] npm run check:css-var-fallbacks exited with code 0
[4] npm run check:jsx-emoji exited with code 0
[3] 
[3] > salesanchor-frontend@1.0.0 check:dark-parity
[3] > node scripts/check-dark-parity.js
[3] 
[3] ✅ ダークモード変数パリティチェック PASSED (139 変数すべて対応済み)
[3] npm run check:dark-parity exited with code 0
[7] 
[7] > salesanchor-frontend@1.0.0 check:nav-sync
[7] > node scripts/check-nav-title-sync.js
[7] 
[6] 
[6] > salesanchor-frontend@1.0.0 check:css-values
[6] > node scripts/check-css-hardcoded-values.js
[6] 
[7] ✅ nav-title-sync チェック PASSED
[7] npm run check:nav-sync exited with code 0
[6] ✅ CSS数値ハードコードチェック PASSED
[6] npm run check:css-values exited with code 0
[8] 
[8] > salesanchor-frontend@1.0.0 check:page-layout
[8] > node scripts/check-page-layout.js
[8] 
[8] ✅ PageLayout チェック PASSED（raw <h2> なし・subtitleKey 付与済み）
[8] npm run check:page-layout exited with code 0
[2] 
[2] > salesanchor-frontend@1.0.0 check:css-colors
[2] > node scripts/check-css-hardcoded-colors.js
[2] 
[2] ✅ CSS色チェック PASSED（hex・rgba 違反なし）
[2] npm run check:css-colors exited with code 0
[10] 
[10] > salesanchor-frontend@1.0.0 check:page-folder
[10] > node scripts/check-page-folder.js
[10] 
[10] ✅ ページフォルダ構造チェック PASSED
[10] npm run check:page-folder exited with code 0
[11] 
[11] > salesanchor-frontend@1.0.0 check:icon-sync
[11] > node scripts/check-icon-sync.js
[11] 
[11] [icon-sync] ✅ All 5 icon sizes in sync (tokens.css ↔ iconSizes.ts)
[11] npm run check:icon-sync exited with code 0
[9] 
[9] > salesanchor-frontend@1.0.0 check:content-toolbar
[9] > node scripts/check-content-toolbar.js
[9] 
[9] ✅ 操作台チェック PASSED（page-content-actions の使用なし）
[12] 
[12] > salesanchor-frontend@1.0.0 check:i18n-missing-keys
[12] > node scripts/check-i18n-missing-keys.js
[12] 
[9] npm run check:content-toolbar exited with code 0
[13] 
[13] > salesanchor-frontend@1.0.0 check:css-fixed-position
[13] > node scripts/check-css-fixed-position.js
[13] 
[14] 
[14] > salesanchor-frontend@1.0.0 check:breakpoint-sync
[14] > node scripts/check-breakpoint-sync.js
[14] 
[13] ✅ CSS position:fixed チェック PASSED
[13] npm run check:css-fixed-position exited with code 0
[14] [breakpoint-sync] ✅ All 5 breakpoints in sync (tokens.css ↔ breakpoints.ts)
[14] npm run check:breakpoint-sync exited with code 0
[12] ✅ i18n key check PASSED (all prefixes)
[12]    viewer 入口から届く viewer 外のファイル: 42 件
[12] npm run check:i18n-missing-keys exited with code 0
[17] 
[17] > salesanchor-frontend@1.0.0 check:stories
[17] > node scripts/check-stories-count.js
[17] 
[18] 
[18] > salesanchor-frontend@1.0.0 check:color-token-sync
[18] > node scripts/check-color-token-sync.js
[18] 
[17] ✅ check:stories — 全 75 コンポーネントに stories が存在します
[18] [color-token-sync] ✅ 全 37 カラートークンが同期済み（index.css ↔ DesignSystemPage COLOR_TOKENS）
[18] npm run check:color-token-sync exited with code 0
[17] npm run check:stories exited with code 0
[16] 
[16] > salesanchor-frontend@1.0.0 check:page-size
[16] > node scripts/check-page-size.js
[16] 
[15] 
[15] > salesanchor-frontend@1.0.0 check:mobile-responsive-structure2
[15] > node scripts/check-mobile-responsive-structure2.js
[15] 
[15] [structure2] PASSED: first-phase scope に 640px の直書きなし
[16] ✅ ページサイズチェック PASSED
[15] npm run check:mobile-responsive-structure2 exited with code 0
[16] npm run check:page-size exited with code 0
[21] 
[21] > salesanchor-frontend@1.0.0 check:sidebar-outline
[21] > node scripts/check-sidebar-outline.js
[21] 
[20] 
[20] > salesanchor-frontend@1.0.0 check:concurrently
[20] > node scripts/check-concurrently-usage.js
[20] 
[21] [sidebar-outline] ✅ NAV_ICONS 21項目 + LeadChatIcon — 全て outline バリアント
[21] npm run check:sidebar-outline exited with code 0
[22] 
[22] > salesanchor-frontend@1.0.0 check:stylelint
[22] > stylelint "src/**/*.css"
[22] 
[20] OK: check:all は concurrently を使用しています
[1] 
[1] > salesanchor-frontend@1.0.0 lint
[1] > eslint src
[1] 
[20] npm run check:concurrently exited with code 0
[24] 
[24] > salesanchor-frontend@1.0.0 check:status-direct-writes
[24] > node scripts/check-status-direct-writes.js
[24] 
[24] ✅ status-direct-writes: 違反なし
[24] npm run check:status-direct-writes exited with code 0
[19] 
[19] > salesanchor-frontend@1.0.0 check:onboarding-doc
[19] > node scripts/check-onboarding-doc.js
[19] 
[19] [onboarding-doc] ✅ docs/onboarding/design-system.md が存在します
[23] 
[23] > salesanchor-frontend@1.0.0 check:css-class-naming
[23] > node scripts/check-css-class-naming.js
[23] 
[19] npm run check:onboarding-doc exited with code 0
[23] ✅ css-class-naming: 廃止クラス (mc-*/crm-* shell) の使用なし
[23] npm run check:css-class-naming exited with code 0
[26] 
[26] > salesanchor-frontend@1.0.0 check:undefined-css-vars
[26] > node scripts/check-undefined-css-vars.js
[26] 
[25] 
[25] > salesanchor-frontend@1.0.0 check:loading-clear
[25] > node scripts/check-loading-clear.js
[25] 
[27] 
[27] > salesanchor-frontend@1.0.0 check:error-text-next-action
[27] > node scripts/check-error-text-next-action.js
[27] 
[27] ✅ error-text-next-action: 基準どおり（違反 204 件・例外 0 件）
[27] npm run check:error-text-next-action exited with code 0
[26] ✅ undefined-css-vars: 基準どおり（13 ファイル・合計 26）
[26] npm run check:undefined-css-vars exited with code 0
[25] ✅ loading-clear: 基準どおり（51 ファイル・69 行）
[25] npm run check:loading-clear exited with code 0
[0] 
[0] > salesanchor-frontend@1.0.0 check:claude-size
[0] > node scripts/check-claude-size.js
[0] 
[22] npm run check:stylelint exited with code 0
[0] ⚠️  tools/claude-channels/intake/CLAUDE.md: LIMITS 未登録 — check-claude-size.js の LIMITS 配列に追加してください（ADR-076・ADR-1040）
[0] ✅ CLAUDE.md サイズチェック PASSED
[0] npm run check:claude-size exited with code 0
[1] 
[1] /root/worktrees/salesanchor/release-inbox-429-keep-content/frontend/src/components/PriorityScoreBadge.test.tsx
[1]   15:28   warning  i18n: 文字列リテラル日本語禁止。t("key") を使ってください（ADR-027）     local/no-japanese-literal
[1]   16:33   warning  i18n: 文字列リテラル日本語禁止。t("key") を使ってください（ADR-027）     local/no-japanese-literal
[1]   17:9    warning  i18n: 文字列リテラル日本語禁止。t("key") を使ってください（ADR-027）     local/no-japanese-literal
[1]   17:30   warning  i18n: 文字列リテラル日本語禁止。t("key") を使ってください（ADR-027）     local/no-japanese-literal
[1]   18:9    warning  i18n: 文字列リテラル日本語禁止。t("key") を使ってください（ADR-027）     local/no-japanese-literal
[1]   18:29   warning  i18n: 文字列リテラル日本語禁止。t("key") を使ってください（ADR-027）     local/no-japanese-literal
[1]   19:9    warning  i18n: 文字列リテラル日本語禁止。t("key") を使ってください（ADR-027）     local/no-japanese-literal
[1]   19:30   warning  i18n: 文字列リテラル日本語禁止。t("key") を使ってください（ADR-027）     local/no-japanese-literal
[1]   20:38   warning  i18n: 文字列リテラル日本語禁止。t("key") を使ってください（ADR-027）     local/no-japanese-literal
[1]   21:35   warning  i18n: 文字列リテラル日本語禁止。t("key") を使ってください（ADR-027）     local/no-japanese-literal
[1]   22:35   warning  i18n: テンプレートリテラル日本語禁止。t("key") を使ってください（ADR-027）  local/no-japanese-literal
[1]   22:54   warning  i18n: テンプレートリテラル日本語禁止。t("key") を使ってください（ADR-027）  local/no-japanese-literal
[1]   22:82   warning  i18n: テンプレートリテラル日本語禁止。t("key") を使ってください（ADR-027）  local/no-japanese-literal
[1]   22:105  warning  i18n: テンプレートリテラル日本語禁止。t("key") を使ってください（ADR-027）  local/no-japanese-literal
[1]   30:9    warning  i18n: 文字列リテラル日本語禁止。t("key") を使ってください（ADR-027）     local/no-japanese-literal
[1]   45:6    warning  i18n: 文字列リテラル日本語禁止。t("key") を使ってください（ADR-027）     local/no-japanese-literal
[1]   47:29   warning  i18n: 文字列リテラル日本語禁止。t("key") を使ってください（ADR-027）     local/no-japanese-literal
[1]   50:6    warning  i18n: 文字列リテラル日本語禁止。t("key") を使ってください（ADR-027）     local/no-japanese-literal
[1]   52:29   warning  i18n: 文字列リテラル日本語禁止。t("key") を使ってください（ADR-027）     local/no-japanese-literal
[1]   55:6    warning  i18n: 文字列リテラル日本語禁止。t("key") を使ってください（ADR-027）     local/no-japanese-literal
[1]   56:61   warning  i18n: 文字列リテラル日本語禁止。t("key") を使ってください（ADR-027）     local/no-japanese-literal
[1]   57:36   warning  i18n: 文字列リテラル日本語禁止。t("key") を使ってください（ADR-027）     local/no-japanese-literal
[1]   61:6    warning  i18n: 文字列リテラル日本語禁止。t("key") を使ってください（ADR-027）     local/no-japanese-literal
[1]   63:36   warning  i18n: 文字列リテラル日本語禁止。t("key") を使ってください（ADR-027）     local/no-japanese-literal
[1]   67:6    warning  i18n: 文字列リテラル日本語禁止。t("key") を使ってください（ADR-027）     local/no-japanese-literal
[1]   68:61   warning  i18n: 文字列リテラル日本語禁止。t("key") を使ってください（ADR-027）     local/no-japanese-literal
[1]   69:36   warning  i18n: 文字列リテラル日本語禁止。t("key") を使ってください（ADR-027）     local/no-japanese-literal
[1]   73:6    warning  i18n: 文字列リテラル日本語禁止。t("key") を使ってください（ADR-027）     local/no-japanese-literal
[1] 
[1] /root/worktrees/salesanchor/release-inbox-429-keep-content/frontend/src/i18n.ts
[1]   43:7  warning  Unused eslint-disable directive (no problems were reported from 'no-console')
[1] 
[1] /root/worktrees/salesanchor/release-inbox-429-keep-content/frontend/src/lib/api.no-double-prefix.test.ts
[1]   29:10  warning  i18n: 文字列リテラル日本語禁止。t("key") を使ってください（ADR-027）  local/no-japanese-literal
[1]   30:6   warning  i18n: 文字列リテラル日本語禁止。t("key") を使ってください（ADR-027）  local/no-japanese-literal
[1] 
[1] /root/worktrees/salesanchor/release-inbox-429-keep-content/frontend/src/mocks/funnelFixtures.ts
[1]    33:17  warning  i18n: 文字列リテラル日本語禁止。t("key") を使ってください（ADR-027）  local/no-japanese-literal
[1]    42:17  warning  i18n: 文字列リテラル日本語禁止。t("key") を使ってください（ADR-027）  local/no-japanese-literal
[1]    51:17  warning  i18n: 文字列リテラル日本語禁止。t("key") を使ってください（ADR-027）  local/no-japanese-literal
[1]    60:17  warning  i18n: 文字列リテラル日本語禁止。t("key") を使ってください（ADR-027）  local/no-japanese-literal
[1]    69:17  warning  i18n: 文字列リテラル日本語禁止。t("key") を使ってください（ADR-027）  local/no-japanese-literal
[1]    78:17  warning  i18n: 文字列リテラル日本語禁止。t("key") を使ってください（ADR-027）  local/no-japanese-literal
[1]    87:17  warning  i18n: 文字列リテラル日本語禁止。t("key") を使ってください（ADR-027）  local/no-japanese-literal
[1]   135:14  warning  i18n: 文字列リテラル日本語禁止。t("key") を使ってください（ADR-027）  local/no-japanese-literal
[1]   136:14  warning  i18n: 文字列リテラル日本語禁止。t("key") を使ってください（ADR-027）  local/no-japanese-literal
[1]   137:14  warning  i18n: 文字列リテラル日本語禁止。t("key") を使ってください（ADR-027）  local/no-japanese-literal
[1]   138:14  warning  i18n: 文字列リテラル日本語禁止。t("key") を使ってください（ADR-027）  local/no-japanese-literal
[1]   143:22  warning  i18n: 文字列リテラル日本語禁止。t("key") を使ってください（ADR-027）  local/no-japanese-literal
[1]   144:13  warning  i18n: 文字列リテラル日本語禁止。t("key") を使ってください（ADR-027）  local/no-japanese-literal
[1]   149:22  warning  i18n: 文字列リテラル日本語禁止。t("key") を使ってください（ADR-027）  local/no-japanese-literal
[1]   150:13  warning  i18n: 文字列リテラル日本語禁止。t("key") を使ってください（ADR-027）  local/no-japanese-literal
[1]   158:14  warning  i18n: 文字列リテラル日本語禁止。t("key") を使ってください（ADR-027）  local/no-japanese-literal
[1]   159:14  warning  i18n: 文字列リテラル日本語禁止。t("key") を使ってください（ADR-027）  local/no-japanese-literal
[1]   160:14  warning  i18n: 文字列リテラル日本語禁止。t("key") を使ってください（ADR-027）  local/no-japanese-literal
[1]   165:22  warning  i18n: 文字列リテラル日本語禁止。t("key") を使ってください（ADR-027）  local/no-japanese-literal
[1]   166:13  warning  i18n: 文字列リテラル日本語禁止。t("key") を使ってください（ADR-027）  local/no-japanese-literal
[1]   183:25  warning  i18n: 文字列リテラル日本語禁止。t("key") を使ってください（ADR-027）  local/no-japanese-literal
[1]   223:18  warning  i18n: 文字列リテラル日本語禁止。t("key") を使ってください（ADR-027）  local/no-japanese-literal
[1]   241:25  warning  i18n: 文字列リテラル日本語禁止。t("key") を使ってください（ADR-027）  local/no-japanese-literal
[1]   281:18  warning  i18n: 文字列リテラル日本語禁止。t("key") を使ってください（ADR-027）  local/no-japanese-literal
[1]   299:25  warning  i18n: 文字列リテラル日本語禁止。t("key") を使ってください（ADR-027）  local/no-japanese-literal
[1]   339:18  warning  i18n: 文字列リテラル日本語禁止。t("key") を使ってください（ADR-027）  local/no-japanese-literal
[1] 
[1] /root/worktrees/salesanchor/release-inbox-429-keep-content/frontend/src/pages/oauth-callback/OAuthCallbackPage.tsx
[1]   130:6  warning  React Hook useEffect has a missing dependency: 't'. Either include it or remove the dependency array  react-hooks/exhaustive-deps

[1] ✖ 58 problems (0 errors, 58 warnings)
[1]   0 errors and 1 warning potentially fixable with the `--fix` option.

[1] npm run lint exited with code 0
```

これら 58 件の警告（i18n リテラル・未使用 eslint-disable・useEffect 依存）は
`check:claude-size` の未登録警告と同様、いずれも本便の4ファイルとは無関係な既存ファイル
（`PriorityScoreBadge.test.tsx`・`i18n.ts`・`api.no-double-prefix.test.ts`・`funnelFixtures.ts`・
`OAuthCallbackPage.tsx`）に対するもので、`check:all` は warning では exit code 0 のまま終わる仕様。
エラーは0件。28項目すべて `exited with code 0`。

## 追補（独立審査 F1 対応）

PR #6040 の独立審査が **REQUEST_CHANGES**。F1（カルテ＝右パネルの `leadFailedId` も
同じ429で倒れ、しかも理由が出ない・自力で直らない・入力欄も消える）を現物で確かめて事実と
認め、design.md §7 で範囲を広げた。やることの 1（直す前に測る）と 5（検査）の生の出力を残す。

### 1. 直す前に測る: #6・#7 が赤であることの実測

コマンド: `cd frontend && npx vitest run --config vitest.unit.config.ts --project unit src/pages/inbox/useInboxState.rateLimit429.test.tsx`
（`frontend/src/pages/inbox/useInboxState.ts` の `loadLeadDetail` はまだ直す前＝起点のまま。
`git checkout -- src/pages/inbox/useInboxState.ts` で直し前の状態に一旦戻して実測）。

想定（design.md §7 判断4）: #6・#7 が赤・#1〜#5・#8 が緑。**実測も一致**。

```
 RUN  v4.1.7 /root/worktrees/salesanchor/release-inbox-429-keep-content/frontend

 ❯ |unit| src/pages/inbox/useInboxState.rateLimit429.test.tsx (8 tests | 2 failed) 666ms
     × #6 keeps leadDetail when an already-loaded card hits 429 69ms
     × #7 keeps cardForm when an already-loaded card hits 429 59ms

⎯⎯⎯⎯⎯⎯⎯ Failed Tests 2 ⎯⎯⎯⎯⎯⎯⎯

 FAIL  |unit| src/pages/inbox/useInboxState.rateLimit429.test.tsx > useInboxState - 429 keeps message body (design.md §4) > #6 keeps leadDetail when an already-loaded card hits 429
AssertionError: expected undefined to be 1 // Object.is equality

- Expected:
1

+ Received:
undefined

 ❯ src/pages/inbox/useInboxState.rateLimit429.test.tsx:222:48
    220|     });
    221|
    222|     expect(view.result.current.leadDetail?.id).toBe(1);
       |                                                ^
    223|     view.unmount();
    224|   });

⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯[1/2]⎯

 FAIL  |unit| src/pages/inbox/useInboxState.rateLimit429.test.tsx > useInboxState - 429 keeps message body (design.md §4) > #7 keeps cardForm when an already-loaded card hits 429
AssertionError: expected undefined to be 'Alice' // Object.is equality

- Expected:
"Alice"

+ Received:
undefined

 ❯ src/pages/inbox/useInboxState.rateLimit429.test.tsx:243:56
    241|
    242|     // 中身が在るのに空の欄を見せる（利用者への嘘）を作らない（design.md §7 判断2）
    243|     expect(view.result.current.cardForm.customer_name).toBe("Alice");
       |                                                        ^
    244|     view.unmount();
    245|   });

⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯[2/2]⎯


 Test Files  1 failed (1)
      Tests  2 failed | 6 passed (8)
   Start at  19:41:59
   Duration  9.36s (transform 371ms, setup 121ms, import 1.38s, tests 666ms, environment 6.68s)
```

直し（`git apply` で元の差分を戻す）を適用後、同じコマンドを再実行:

```
 RUN  v4.1.7 /root/worktrees/salesanchor/release-inbox-429-keep-content/frontend


 Test Files  1 passed (1)
      Tests  8 passed (8)
   Start at  19:42:23
   Duration  6.74s (transform 240ms, setup 95ms, import 1.48s, tests 671ms, environment 4.04s)
```

### 5. 検査（全部やる。省かない）の生の出力

#### 受信箱配下の単体テスト全部

コマンド: `cd frontend && npx vitest run --config vitest.unit.config.ts --project unit src/pages/inbox/`

```
 RUN  v4.1.7 /root/worktrees/salesanchor/release-inbox-429-keep-content/frontend


 Test Files  24 passed (24)
      Tests  174 passed (174)
   Start at  19:42:35
   Duration  66.37s (transform 78.07s, setup 12.24s, import 204.31s, tests 7.91s, environment 181.15s)
```

24 ファイル全部緑・174 件全部緑（166本の既存＋本便の守り手 `useInboxState.rateLimit429.test.tsx` の8本。
166＋8＝174。内訳: design.md §4 の #1〜#5 ＋ §7 判断4 の #6・#7・#8。
**訂正**: 以前「169本の既存」と書いたのは書き写し間違い＝正しくは166本）。

#### `npx tsc --noEmit`

```
（標準出力・標準エラーともに空。終了コード 0）
```

0件。

#### `npm run check:all`

全28項目 `exited with code 0`。`grep -c "exited with code 0"` で数えた行数も **28**
（`grep "exited with code" | grep -v "code 0"` は0行）。警告58件（i18n リテラル等・前回と同じ
既存ファイルへの警告のみ・本便の変更ファイルとは無関係）・エラー0件。Bash の `$?` も `0`。
