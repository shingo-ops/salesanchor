# 現在地: 抽出ルール設定の画面は、読み込みに失敗すると「無い」と見える

調べた元: origin/main `b4144a452`（2026-12-30）。行番号の代わりに関数名で示す。

## 1. 起きていること

本番の画面で、読み込みだけをブラウザの中で失敗させて確かめた（2026-12-30。書き込みは0件）。ルールの2つの箱はどちらも「未設定」と出て、失敗の文は出なかった。

| 読み込み | 場所 | 失敗した時の今の動き |
|---|---|---|
| 仕入元に付いているルール | `frontend/src/pages/super-admin/components/useSupplierKnowledgeRules.ts` の `fetchKnowledgeLinks` | 空の一覧にする。画面は「未設定」 |
| 追加できるルールの一覧 | 同じファイルの `fetchAllKnowledgeRules` | 空の一覧にする。「+ 追加」が理由なしで押せない |
| 原文 | `frontend/src/pages/super-admin/SupplierExtractionRulesPage.tsx` の `fetchMessages` | 空の一覧にする。画面は「メッセージなし」 |
| 設定の本体 | 同じファイルの `fetchDetail` | 「読み込みエラー」が出る（本番で確認済み） |

## 2. 一緒に見つかったこと

- 読み込み中も「未設定」「メッセージなし」が出る。通信の土台 `frontend/src/lib/api.ts:35-41` は、読み取りを最大3回送り直し、1回に最長25秒待つ。失敗と決まるまでの間も、間違った表示が続く。
- 4つの読み込みは、返事が今開いている仕入元の物かを見ない。先に開いた仕入元の返事が遅れて届くと、後から開いた仕入元の画面に入る。設定の本体では、別の仕入元の設定が入力欄に入り、そのまま保存できてしまう。コードを読んで分かったことで、本番で起きた記録は確かめていない。
- 付いているルールが読めないまま1つ追加すると、`linkRule` が空の一覧に1つ足すので、1つだけ付いているように見える。

## 3. 既にある決まりと部品

- ADR-1071: 失敗の文は「何が起きたか＋次にすること」。例外の中身を出さない。新しい部品は作らない。
- ADR-027（ja・en 同じキー）、ADR-144（金型）、ADR-1054（一覧の取り直し）。
- 失敗の帯は `error-message` と `role="alert"`（`frontend/src/components.css:412`）。同じ画面の書き込みの失敗で使っている。
- 読み込み中は `LoadingBlock`（`frontend/src/components/loading/LoadingBlock.tsx`）。この画面で使っている。
- 今開いている仕入元の目印は `openSupplierRef`（`docs/handoff/supplier-rules-save-error/design.md` の直し方6）。
- 画面のファイルは743行。上限は1000行（`frontend/scripts/check-page-size.js`）。
