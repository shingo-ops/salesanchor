# 結果: フォーマット設定の選択欄に、保存されている文字をそのまま出す

実装: クラウドの実装役（2026-12-31）。PR・審査・マージ・本番は未実施。

## 受入条件

| 基準 | 結果 |
|---|---|
| D1 | ○（日本語・英語の画面の試験） |
| D2 | ○ |
| D3 | ○ |
| D4 | ○ |
| D5 | ○ |
| D6 | ○（直す前の3ファイルで D1 の2件と D4 が赤。下の出力） |
| D7 | ○（backend・migrations・CSS・部品に差なし。`check:all` は exit 0） |
| D8 | 未実施（本番の画面を見る確かめ。本番に出した後） |

## 流した命令の終わりの行（`frontend/`）

1. `npx vitest run --config vitest.unit.config.ts --project unit <2ファイル>`
   - `Test Files  2 passed (2)` / `Tests  53 passed (53)`
2. `npx eslint --max-warnings=0 <2ファイル>`
   - 出力なし、`eslint exit=0`
3. `npm run prebuild` → `prebuild exit=0`
   - `npx tsc -b` → `tsc exit=0`
   - `npm run check:all` → `✖ 58 problems (0 errors, 58 warnings)` / `npm run lint exited with code 0` / `checkall exit=0`
4. `git diff --stat origin/main...HEAD`
   - カードのファイル・`docs/handoff/supplier-rules-order-display/`・台帳のほかに無し

## D6（画面のファイル・ja.json・en.json を origin/main に戻して D1・D4 を流した）

```
× shows the stored characters as they are: en (D1)
× shows the stored characters as they are: ja (D1)
× lets the stored character be chosen again after choosing another (D4)
AssertionError: expected [ 'Price', 'Quantity', …(5) ] to deeply equal [ 'Price', …(6) ]
AssertionError: expected [ '価格', '数量', '数量', '単位', '数量', …(2) ] to deeply equal [ '価格', …(6) ]
Expected: "["price","/","fx-1","unit","数量","quantity","fx-1"]"
Received: "["price","","fx-1","unit","数量","quantity","fx-1"]"
Test Files  1 failed (1)
     Tests  3 failed | 44 skipped (47)
```

その後 `git checkout HEAD --` で3ファイルを戻し、追跡ファイルに差が無いことを確かめた。

## カードと違えた点

- commit の文の末尾は、カード指定の行の前に、実装した側の `Co-Authored-By` と `Claude-Session` の行も足した。
