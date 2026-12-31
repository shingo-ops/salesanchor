# 結果: 正規化ルールの画面に残る不具合5つ

実装の commit: `b319b8225`。PR・マージ・本番には触れていない。

## 受入の○×

| 番号 | 結果 | 根拠 |
|---|---|---|
| F1 種類の「使う」は4種類だけ | ○（API の分は手元で未実行） | `test_knowledge_rule_categories.py` は成功。API の試験は DB が無く skip |
| F2 空白だけの語を5つの道で断る | 手元で未確認（CI で流す） | 本物の PostgreSQL の試験が skip |
| F3 前後の空白はそのまま保存 | 手元で未確認（CI で流す） | 同上 |
| F4 新規は種類が空・4種類だけ | ○ | 画面の試験 |
| F5 使われない種類の行の表示 | ○ | 画面の試験 |
| F6 見えない行は削除しない | ○ | 画面の試験（ルール・別名） |
| F7 古い返事を使わない | ○ | 画面の試験（古い成功・古い失敗） |
| F8 一括削除を始めると前の失敗が消える | ○ | 画面の試験（ルール・別名） |
| F9 直す前の画面では赤 | ○ | F4・F6・F7・F8 が赤 |
| F10 対象外に差が無い・API の約束が最新 | ○（CI の確認はこれから） | `git diff --stat`。API の差は `KnowledgeRuleCategoryResponse` だけ |

## 流した命令の終わりの行

- A `python -m pytest …`: `74 passed, 16 skipped in 8.53s`。一部の試験だけを流したため `FAIL Required test coverage of 60% not reached. Total coverage: 6.73%` も出た。
- A `ruff check …`: `All checks passed!`
- B `npx vitest run …`: `Test Files  4 passed (4)` / `Tests  65 passed (65)`
- B `npx eslint --max-warnings=0 …`: 終了コード 0
- C `npx tsc -b`: 終了コード 0
- C `npm run check:all`: 終了コード 0（`✖ 58 problems (0 errors, 58 warnings)`）
- F9（画面の1ファイルだけ origin/main に戻して実行）: `Tests  11 failed | 14 passed (25)`。赤は `(K6) offers the categories…`・F4・F5・F6・F7（成功・失敗）・F8（F6〜F8 はルールと別名の両方）。戻した後、追跡ファイルの差は無い。

## カードと実物の違い

- カードは「`fillKnowledge` は作成と編集の両方で使われる」と書くが、今の呼び出しは作成の時だけ。`fillKnowledge` の中で種類を選ぶ形にした（「作成の時だけ選ぶ」は満たす）。
- 同じ試験の `keeps rule required…` は必須欄の数 3 を見るため、新規の窓で種類を選ぶ手順を足して数は変えていない。

## CI での直し

- 本物の PostgreSQL の試験 F3 が最初の CI で赤になった。
- 別名の登録で source を送らず、NOT NULL の列に空が入って409になった。
- 画面は常に source を送る。試験に source を足した。アプリのコードは変えていない。
