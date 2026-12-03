# 実装カード: 未使用デザイントークンを 0 件にする（監査の数え方の直しと 21 件の削除）

本カードの許可・禁止は過去便の禁止条項をすべて上書きする。

- 設計（正）: docs/handoff/unused-tokens-zero/design.md 「2. 変更前後」。現在地: recon.md。
- PO の実装承認: 2026-12-03 PO「1,このセッションでは素人にも分かるように簡潔に話してくれ、…確立したなら進める。離席するので、このセッションだけで最後まで完結させる。…PRマージ、デプロイまで完走させてくれ。」（選択肢「1. 作り始める」への回答）
- 枝: release/unused-tokens-zero（設計書の commit を push 済み）。
- 実装役: クラウドの Sonnet。役割は「作る・試す・push する」まで。PR の作成・本文の変更・マージはしない（手元の Opus が行う）。
- 触ってよいファイルは 12 本だけ: frontend/scripts/check-unused-tokens.js・frontend/src/tokens.css・frontend/src/index.css・frontend/src/pages/schedule.css・frontend/eslint.config.js・frontend/src/pages/inbox/InboxPage.stories.tsx・frontend/src/pages/inbox/InboxPage.css・docs/adr/ADR-067-design-token-enforcement.md・docs/specs/design-system/design.md・docs/specs/design-system/visual-language/benchmark/whatsapp-reproduction-spec.md・docs/specs/design-system/visual-language/design.md・docs/specs/design-tokens-ssot/color/calendar/design.md（ADR 一覧の再生成で差分が出た場合だけ docs/adr/README.md も）。
- 触らない: 上以外のすべて。backend/・migrations/・.github/・設計書（docs/handoff/）・台帳（.claude-pipeline/ は commit しない）・DesignSystemPage.tsx・--event-color-*・--bg-disabled・--accent-bg。

## 読んだ節と照合（設計担当の書き出し）

- guards/00-common.md: 1手順1命令・出力に上限・sleep しない・報告に無い出力を成功と扱わない。
- guards/03-file.md: 散文で書かせない → 監査台本は下の全文を Write で置く。ほかの変更は下の置き換え台本を流す（変更前の文字列を逐語で数えてから置き換え、1つでも違えば何も書かない）。
- guards/04-worktree.md と scripts/agent-hooks/cloud/rules.md: new-worktree.sh で場所を作り、git switch -C で push 済みの先頭に合わせる。main は取り込まない。push は git push -u origin HEAD。

## 自己点検（設計担当・○×）

| # | 項目 | 判定 |
|---|------|------|
| 1 | 目的は1つ（監査 0 件・見た目は変えない） | ○ |
| 2 | 触るファイルを全部名指しした（12 本＋条件付き1本） | ○ |
| 3 | 変更前の文字列を origin/main 31942f198 の写しで実測し、置き換え台本を写しで流して監査 0 件を確認した | ○ |
| 4 | 期待する出力を書いた | ○ |
| 5 | 止まる条件を2段に分けた | ○ |
| 6 | 危険な道（migrations/・deploy.yml・workflow-lint.yml・本番 scripts/）を含まない | ○ |
| 7 | 秘密の値を扱わない | ○ |

## 止まる条件（2段）

- 停止する（BLOCKED: で報告して終わる）: 場所づくり・switch・commit・push のどれかが失敗した。見張り（フック）に止められた。置き換え台本が「止めました」で終わった。手順4の最後の監査が「未使用トークンはありません」でない。手順6のどれかが失敗した（予定の色の行の数が 0 でない場合を含む）。手順7の数が 0 でない。
- 止まらない（値を記録して先へ進む）: 手順3の件数が 40 と違う。手順4の最初の件数が 20 と違う。build の所要時間。ADR 一覧の再生成で差分が出たかどうか。
- 見張りに止められたら、命令を言い換えない。止められた手順・最後の命令・理由を報告して終わる。
- sleep で待たない。

## ファイルA: frontend/scripts/check-unused-tokens.js（全文で置き換える）

```js
#!/usr/bin/env node
/**
 * check-unused-tokens.js (ADR-073)
 *
 * tokens.css + index.css に定義された CSS カスタムプロパティのうち、
 * src/ 配下のファイルで var(--xxx) として参照されていないものを報告する。
 *
 * 数え方（docs/handoff/unused-tokens-zero/design.md 2-1）:
 *   - 試験ファイル（*.test.ts / *.test.tsx）は数えない。見本（*.stories.tsx）は数える
 *   - コメントを除いてから数える
 *   - var(--頭-${...}) の形があれば、その頭で始まるトークンをすべて使用とする
 *   - 見本ページ DesignSystemPage.tsx の name: "--x" は使用とする（var(${t.name}) で描くため）
 *
 * 注意: CI ブロックなし（終了コード 0）。定期的な監査目的。
 * 使用方法: npm run audit:unused-tokens
 */

import { readFileSync, readdirSync, statSync } from 'fs';
import { join, extname, dirname } from 'path';
import { fileURLToPath } from 'url';

const __dirname = dirname(fileURLToPath(import.meta.url));
const ROOT = join(__dirname, '..');
const SRC_DIR = join(ROOT, 'src');

// トークン定義ファイル
const TOKEN_FILES = [
  join(SRC_DIR, 'tokens.css'),
  join(SRC_DIR, 'index.css'),
];

// 検索対象ファイル拡張子
const SEARCH_EXTS = new Set(['.css', '.tsx', '.ts']);

// デザインシステム専用トークン（DesignSystemPage のデモ用）は除外
const EXEMPT_PREFIXES = [
  '--ds-',
  '--breakpoint-', // JS mirror: constants/breakpoints.ts（CSS @media では変数使用不可のため）
];

// 個別除外トークン
// - JS mirror: CSS変数の値をJS定数がミラーしており var() では参照されない
// - cataloged: DesignSystemPage で展示中の「将来実装予定」トークン
const EXEMPT_NAMES = new Set([
  '--icon-sm',           // JS mirror: constants/iconSizes.ts
  '--icon-md',           // JS mirror: constants/iconSizes.ts
  '--z-sidebar-overlay', // cataloged: sidebar overlay 実装時に使用予定
  '--z-toast',           // cataloged: toast 通知実装時に使用予定
  '--ease-standard',     // cataloged: Motion catalog 展示中
  '--ease-enter',        // cataloged: Motion catalog 展示中
  '--ease-exit',         // cataloged: Motion catalog 展示中
  '--inbox-hover',       // cataloged: Colors catalog 展示中
]);

function extractTokenNames(content) {
  const names = [];
  // "--xxx-yyy:" の形式で定義された変数名を抽出
  const regex = /^\s*(--[\w-]+)\s*:/gm;
  let m;
  while ((m = regex.exec(content)) !== null) {
    names.push(m[1]);
  }
  return names;
}

function collectFiles(dir, results = []) {
  for (const entry of readdirSync(dir)) {
    const full = join(dir, entry);
    const stat = statSync(full);
    if (stat.isDirectory()) {
      collectFiles(full, results);
    } else if (SEARCH_EXTS.has(extname(entry)) && !/\.test\.[jt]sx?$/.test(entry)) {
      results.push(full);
    }
  }
  return results;
}

// 全トークン名を収集
const allTokens = new Map(); // name → source file
for (const tokenFile of TOKEN_FILES) {
  const content = readFileSync(tokenFile, 'utf8');
  for (const name of extractTokenNames(content)) {
    if (!allTokens.has(name)) {
      allTokens.set(name, tokenFile.replace(ROOT + '/', ''));
    }
  }
}

// src/ 配下の全ファイルを検索して var(--xxx) 参照を収集
const allFiles = collectFiles(SRC_DIR);
const usedTokens = new Set();
const usedPrefixes = new Set();

for (const file of allFiles) {
  const content = readFileSync(file, 'utf8')
    .replace(/\/\*[\s\S]*?\*\//g, '')
    .replace(/(^|\s)\/\/.*$/gm, '$1');
  const regex = /var\((--[\w-]+)/g;
  let m;
  while ((m = regex.exec(content)) !== null) {
    usedTokens.add(m[1]);
  }
  const pre = /var\((--[\w-]+-)\$\{/g;
  while ((m = pre.exec(content)) !== null) {
    usedPrefixes.add(m[1]);
  }
  if (file.endsWith(join('design-system', 'DesignSystemPage.tsx'))) {
    const cat = /name:\s*"(--[\w-]+)"/g;
    while ((m = cat.exec(content)) !== null) {
      usedTokens.add(m[1]);
    }
  }
}

// 未使用トークンを報告
const unused = [];
for (const [name, source] of allTokens) {
  if (EXEMPT_PREFIXES.some((p) => name.startsWith(p))) continue;
  if (EXEMPT_NAMES.has(name)) continue;
  if (!usedTokens.has(name) && ![...usedPrefixes].some((p) => name.startsWith(p))) {
    unused.push({ name, source });
  }
}

if (unused.length === 0) {
  console.log('✅ audit:unused-tokens — 未使用トークンはありません');
  process.exit(0);
}

console.log(`⚠️  audit:unused-tokens — ${unused.length} 件の未使用トークンが見つかりました:\n`);
for (const { name, source } of unused) {
  console.log(`   ${name.padEnd(45)} (${source})`);
}
console.log('');
console.log('対処: 不要なトークンは削除、または使用箇所がある場合は検索パターンを確認してください。');
console.log('     意図的に未使用の場合は EXEMPT_PREFIXES に prefix を追加してください。');
// CI ブロックなし
process.exit(0);
```

## ファイルB: /tmp/unused-tokens-apply.py（作業用・commit しない）

```python
#!/usr/bin/env python3
"""未使用トークン 21 件の削除と、名前が残る文の直し（設計 docs/handoff/unused-tokens-zero/design.md 2-2・2-3）。

実行: python3 -I /tmp/unused-tokens-apply.py <リポジトリの根>
各「変更前」がちょうど指定の回数あることを確かめてから置き換える。1つでも違えば何も書かずに終了 1。
"""
import os
import sys

ROOT = sys.argv[1]

# (ファイル, 変更前, 変更後, 変更前の出現回数)
EDITS = [
    # ---- tokens.css ----
    ("frontend/src/tokens.css", "  --space-9:  36px;   /* アイコンボタン・中型クリックターゲット */\n", "", 1),
    ("frontend/src/tokens.css", "  --size-avatar-sm:  32px;   /* センドカード・コンパクトリスト */\n", "", 1),
    ("frontend/src/tokens.css", "  --toggle-height:           22px;   /* トグルスイッチ高さ */\n", "", 1),
    ("frontend/src/tokens.css", "  --inbox-panel-group-heading-size: var(--font-2xs);  /* 11.2px グループ見出し（10px→token化） */\n", "", 1),
    ("frontend/src/tokens.css", "  --schedule-allday-row-h:   24px;   /* 終日エリア固定高（デスクトップ≥1280px） */\n", "", 1),
    ("frontend/src/tokens.css", "  --schedule-cell-border:    var(--schedule-gridline); /* 時間グリッド罫線 */\n", "", 1),
    ("frontend/src/tokens.css", "  --schedule-control-border: var(--border); /* ビュー/操作コントロール枠線 */\n", "", 1),
    ("frontend/src/tokens.css", "  --input-width-qty:       70px;   /* 数量入力フィールド */\n", "", 1),
    ("frontend/src/tokens.css", "  --input-width-product-name: 280px; /* 商品名入力フィールド (見積/明細) */\n", "", 1),
    ("frontend/src/tokens.css", "  --table-col-product-name-min-w: 320px; /* 明細テーブル商品名カラム最小幅 */\n", "", 1),
    ("frontend/src/tokens.css", "  --input-width-weight:    80px;   /* 重量入力フィールド */\n", "", 1),
    ("frontend/src/tokens.css", "  --table-min-width-base:  720px;  /* テーブル最小幅（見積もり等） */\n", "", 1),
    ("frontend/src/tokens.css", "  --table-col-min-width:   280px;  /* テーブルカラム最小幅 */\n", "", 1),
    ("frontend/src/tokens.css", "  --modal-commission-w:    760px;  /* 手数料パネル */\n", "", 1),
    ("frontend/src/tokens.css", "  --modal-detail-max-w:    720px;  /* 売上情報パネル */\n", "", 1),
    ("frontend/src/tokens.css",
     "/* ============================================================\n"
     "   レスポンシブ トークン上書き（受信箱と同一ブレークポイント基準）\n"
     "   ============================================================ */\n"
     "\n"
     "/* タブレット（≤1279px） */\n"
     "@media (max-width: 1279px) {\n"
     "  :root {\n"
     "    --schedule-allday-row-h: 14px;  /* 終日エリア固定高（タブレット） */\n"
     "  }\n"
     "}\n"
     "\n", "", 1),
    # ---- index.css（ライトとダークで 1 回ずつ。値が違うので行ごとに書く） ----
    ("frontend/src/index.css", "  --color-blue-700:      #1d4ed8;  /* ライブバッジ文字 */\n", "", 1),
    ("frontend/src/index.css", "  --color-gray-100:      #f3f4f6;  /* 静的バッジ背景 */\n", "", 1),
    ("frontend/src/index.css", "  --color-gray-600:      #4b5563;  /* 静的バッジ文字 */\n", "", 1),
    ("frontend/src/index.css", "  --color-red-700:       #b91c1c;  /* エラーバナー文字 */\n", "", 1),
    ("frontend/src/index.css", "  --color-amber-800:     #92400e;  /* 警告バナー文字 */\n", "", 1),
    ("frontend/src/index.css", "  --color-border-subtle: #f3f4f6;  /* テーブル行区切り */\n", "", 1),
    ("frontend/src/index.css", "  --color-blue-700:      #93c5fd;  /* ライブバッジ文字 */\n", "", 1),
    ("frontend/src/index.css", "  --color-gray-100:      #1f2937;  /* 静的バッジ背景 */\n", "", 1),
    ("frontend/src/index.css", "  --color-gray-600:      #9ca3af;  /* 静的バッジ文字 */\n", "", 1),
    ("frontend/src/index.css", "  --color-red-700:       #fca5a5;  /* エラーバナー文字 */\n", "", 1),
    ("frontend/src/index.css", "  --color-amber-800:     #fcd34d;  /* 警告バナー文字 */\n", "", 1),
    ("frontend/src/index.css", "  --color-border-subtle: #374151;  /* テーブル行区切り */\n", "", 1),
    # ---- schedule.css ----
    ("frontend/src/pages/schedule.css", "  --schedule-cell-border: var(--schedule-gridline);\n", "", 1),
    ("frontend/src/pages/schedule.css", "  --schedule-control-border: var(--border);\n", "", 1),
    # ---- eslint.config.js（2 か所ずつ） ----
    ("frontend/eslint.config.js",
     "style={{ width: 'var(--input-width-qty)' }}", "style={{ width: 'var(--input-width-price)' }}", 2),
    ("frontend/eslint.config.js",
     "style={{ minWidth: 'var(--table-col-min-width)' }}", "style={{ minWidth: 'var(--min-width-input-sm)' }}", 2),
    # ---- 見本と注記 ----
    ("frontend/src/pages/inbox/InboxPage.stories.tsx",
     " * - --inbox-panel-group-heading-size (11.2px グループ見出し)\n",
     " * - --karte-font-sec (11px グループ見出し)\n", 1),
    ("frontend/src/pages/inbox/InboxPage.stories.tsx",
     ".right-panel-group-heading → var(--inbox-panel-group-heading-size) = var(--font-2xs) ≒ 11.2px",
     ".right-panel-group-heading → var(--karte-font-sec) = 11px", 1),
    ("frontend/src/pages/inbox/InboxPage.css",
     "スマホで 32px（--size-avatar-sm）に縮めていた", "スマホで 32px に縮めていた", 1),
    # ---- ADR-067 表 ----
    ("docs/adr/ADR-067-design-token-enforcement.md", "| `--input-width-qty`   | `70px` | 数量入力 |\n", "", 1),
    ("docs/adr/ADR-067-design-token-enforcement.md", "| `--input-width-weight`| `80px` | 重量・小数点入力 |\n", "", 1),
    ("docs/adr/ADR-067-design-token-enforcement.md", "| `--table-min-width-base` | `720px` | テーブル最小幅（見積等） |\n", "", 1),
    ("docs/adr/ADR-067-design-token-enforcement.md", "| `--table-col-min-width`  | `280px` | テーブルカラム最小幅 |\n", "", 1),
    ("docs/adr/ADR-067-design-token-enforcement.md", "| `--modal-commission-w`   | `760px` | 手数料パネル |\n", "", 1),
    ("docs/adr/ADR-067-design-token-enforcement.md", "| `--modal-detail-max-w`   | `720px` | 売上情報パネル |\n", "", 1),
    # ---- 仕様書 ----
    ("docs/specs/design-system/design.md",
     "（例: --color-blue-700: #1d4ed8）", "（例: --color-red-50: #fef2f2）", 1),
    ("docs/specs/design-system/design.md",
     "（例: --accent: var(--color-blue-700)）", "（例: --color-error-bg: var(--color-red-50)）", 1),
    ("docs/specs/design-system/visual-language/benchmark/whatsapp-reproduction-spec.md",
     "| `--size-avatar-sm` / `--comp-table-row-h-compact` |", "| `--comp-table-row-h-compact` |", 1),
    ("docs/specs/design-system/visual-language/benchmark/whatsapp-reproduction-spec.md",
     "22px がトグルの高さ `--toggle-height` に当たる）",
     "22px がトグルの高さ `--toggle-height` に当たる。`--toggle-height` は 2026-12 に未使用のため削除）", 1),
    ("docs/specs/design-system/visual-language/design.md",
     "22px がトグル高さ `--toggle-height` に当たる）",
     "22px がトグル高さ `--toggle-height` に当たる。`--toggle-height` は 2026-12 に未使用のため削除）", 1),
    ("docs/specs/design-tokens-ssot/color/calendar/design.md",
     "> 1行要約: ",
     "> 状態: 終了。対象の `frontend/src/features/schedule/calendars.config.ts` は 2026-11-25（206b4104e）に削除された。"
     "この仕様が流用先に挙げた `--color-red-700`・`--color-amber-800`・`--color-gray-100`・`--color-gray-600`・"
     "`--color-border-subtle` は使用 0 のため 2026-12 に削除（docs/handoff/unused-tokens-zero/design.md）。\n\n> 1行要約: ", 1),
]

APPEND = (
    "docs/specs/design-system/design.md",
    "\n## 未使用トークン 0 件化（2026-12）\n\n"
    "- PO 決定: 2026-12-03「1」。設計: docs/handoff/unused-tokens-zero/design.md（recon.md 併置）。\n"
    "- 変更: 使用 0 の 21 件を tokens.css・index.css・schedule.css から削除（--space-9・--size-avatar-sm・--toggle-height・"
    "--inbox-panel-group-heading-size・--schedule-allday-row-h・--schedule-cell-border・--schedule-control-border・"
    "--input-width-qty・--input-width-product-name・--table-col-product-name-min-w・--input-width-weight・"
    "--table-min-width-base・--table-col-min-width・--modal-commission-w・--modal-detail-max-w・--color-blue-700・"
    "--color-gray-100・--color-gray-600・--color-red-700・--color-amber-800・--color-border-subtle）。"
    "監査 check-unused-tokens.js の数え方を直した（試験ファイルを数えない・コメントを除く・var(--頭-${ を頭で数える・見本ページの name を数える）。\n"
    "- 上の過去の記録（3306・3488・4102 など）に出る名前は当時の記録として残す。\n",
)


def main():
    texts = {}
    errors = []
    for path, old, new, count in EDITS:
        full = os.path.join(ROOT, path)
        if path not in texts:
            with open(full, encoding="utf-8") as f:
                texts[path] = f.read()
        found = texts[path].count(old)
        if found != count:
            errors.append(f"NG {path}: 変更前が {found} 回（期待 {count} 回）: {old[:60]!r}")
            continue
        texts[path] = texts[path].replace(old, new)
    if errors:
        for e in errors:
            print(e)
        print(f"止めました: 不一致 {len(errors)} 件。何も書いていません。")
        return 1
    path, extra = APPEND
    full = os.path.join(ROOT, path)
    if path not in texts:
        with open(full, encoding="utf-8") as f:
            texts[path] = f.read()
    texts[path] = texts[path].rstrip("\n") + "\n" + extra
    for path, text in texts.items():
        with open(os.path.join(ROOT, path), "w", encoding="utf-8") as f:
            f.write(text)
        print(f"書いた: {path}")
    print(f"置き換え {len(EDITS)} 件・追記 1 件")
    return 0


if __name__ == "__main__":
    sys.exit(main())
```

## 手順（1手順1命令。生の出力をそのまま報告に貼る）

手順0 定型文を読む（読むだけ）
    cd "$(git rev-parse --show-toplevel)" && git show origin/main:docs/ai-agents/executor-preamble.md

手順1 場所を作る
    cd "$(git rev-parse --show-toplevel)" && git fetch origin
    cd "$(git rev-parse --show-toplevel)" && bash scripts/new-worktree.sh release/unused-tokens-zero

手順2 push 済みの先頭に合わせる
    cd ~/worktrees/salesanchor/release-unused-tokens-zero && git switch -C release/unused-tokens-zero origin/release/unused-tokens-zero
    cd ~/worktrees/salesanchor/release-unused-tokens-zero && git rev-parse HEAD origin/release/unused-tokens-zero
    期待する出力: 2行が同じ40文字

手順3 直す前の数（記録）
    cd ~/worktrees/salesanchor/release-unused-tokens-zero/frontend && npm ci
    cd ~/worktrees/salesanchor/release-unused-tokens-zero/frontend && npm run audit:unused-tokens
    期待する出力: 40 件（記録するだけ）

手順4 ファイルAを Write で置き、ファイルBを Write で /tmp/unused-tokens-apply.py に置いてから
    cd ~/worktrees/salesanchor/release-unused-tokens-zero/frontend && npm run audit:unused-tokens
    期待する出力: 20 件（記録。違っても止まらない）
    cd ~/worktrees/salesanchor/release-unused-tokens-zero && python3 -I /tmp/unused-tokens-apply.py "$(pwd)"
    期待する出力: 「書いた:」が 11 行と「置き換え 47 件・追記 1 件」
    cd ~/worktrees/salesanchor/release-unused-tokens-zero/frontend && npm run audit:unused-tokens
    期待する出力: 「✅ audit:unused-tokens — 未使用トークンはありません」（違えば停止）

手順5 差分を見る
    cd ~/worktrees/salesanchor/release-unused-tokens-zero && git diff --stat
    期待する出力: 12 files changed

手順6 見張りを流す
    cd ~/worktrees/salesanchor/release-unused-tokens-zero/frontend && node scripts/check-color-token-sync.js
    cd ~/worktrees/salesanchor/release-unused-tokens-zero/frontend && npm run lint
    cd ~/worktrees/salesanchor/release-unused-tokens-zero/frontend && npm run build
    cd ~/worktrees/salesanchor/release-unused-tokens-zero && git diff -U0 -- frontend/src/tokens.css | grep -c -e '--event-color-'
    （予定の色の行に触れていないことを数える。期待する出力: 0。grep の終了コード 1 は「0 件」の意味なので失敗として扱わない。backend の試験 test_event_colors_tokens.py はクラウドに pytest が無いため流さず、PR の CI の必須チェック pytest で確かめる・設計担当 2026-12-03 改訂）
    cd ~/worktrees/salesanchor/release-unused-tokens-zero && node scripts/generate-adr-index.js
    cd ~/worktrees/salesanchor/release-unused-tokens-zero && git status --short docs/adr/README.md
    期待する出力: 上の数は 0、ほかは成功。README.md に差分が出たら手順8で commit に含める

手順7 配る CSS に消した名前が無いことを数える（K2）
    cd ~/worktrees/salesanchor/release-unused-tokens-zero/frontend && cat dist/assets/*.css | grep -o -E -e '--(space-9|size-avatar-sm|toggle-height|inbox-panel-group-heading-size|schedule-allday-row-h|schedule-cell-border|schedule-control-border|input-width-qty|input-width-product-name|table-col-product-name-min-w|input-width-weight|table-min-width-base|table-col-min-width|modal-commission-w|modal-detail-max-w|color-blue-700|color-gray-100|color-gray-600|color-red-700|color-amber-800|color-border-subtle)[^a-z0-9-]' | wc -l
    期待する出力: 0

手順8 commit。commit 文は Write で /tmp/commit-msg-1.txt に書き、git commit -F で流す
    commit 文の1行目: chore(design-tokens): remove 21 unused tokens and fix the unused-token audit
    cd ~/worktrees/salesanchor/release-unused-tokens-zero && git add frontend/scripts/check-unused-tokens.js frontend/src/tokens.css frontend/src/index.css frontend/src/pages/schedule.css frontend/eslint.config.js frontend/src/pages/inbox/InboxPage.stories.tsx frontend/src/pages/inbox/InboxPage.css docs/adr/ADR-067-design-token-enforcement.md docs/specs/design-system/design.md docs/specs/design-system/visual-language/benchmark/whatsapp-reproduction-spec.md docs/specs/design-system/visual-language/design.md docs/specs/design-tokens-ssot/color/calendar/design.md
    （手順6で README.md に差分が出たときだけ）cd ~/worktrees/salesanchor/release-unused-tokens-zero && git add docs/adr/README.md
    cd ~/worktrees/salesanchor/release-unused-tokens-zero && git commit -F /tmp/commit-msg-1.txt
    cd ~/worktrees/salesanchor/release-unused-tokens-zero && git log -1 --stat

手順9 push（提出前の入口が自動で流れる。× なら止める。--no-verify は使わない）
    cd ~/worktrees/salesanchor/release-unused-tokens-zero && git push -u origin HEAD
    cd ~/worktrees/salesanchor/release-unused-tokens-zero && git ls-remote origin refs/heads/release/unused-tokens-zero
    cd ~/worktrees/salesanchor/release-unused-tokens-zero && git rev-parse HEAD
    期待する出力: 2つの40文字が同じ

## commit 文の結び（最後の行に入れる）

Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>

## 報告の形

- 1行目: 「本報告はカード unused-tokens-zero/card.md の実行結果である」
- 2行目: DONE / BLOCKED: 理由 / NEEDS_DECISION: 理由 のどれか
- その後: 手順0〜9 の各命令と生の出力を順に貼る（要約しない）
- 最後: push した HEAD の40文字
- 1つの発言は600文字以内にし、番号付きの発言に分ける

受領確認: 実行役は着手前に「カード unused-tokens-zero/card.md を受領・手順0〜9」と1行書いてから始める。

END OF CARD
