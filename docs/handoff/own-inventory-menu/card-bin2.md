---
mode: handoff
---
# 実装カード 便2: 管理センターの「在庫」の画面

親: [design.md](./design.md)（§1・§5・§6・§7）・[recon.md](./recon.md)

- 状態: PO 実装承認済み（2026-12-23 チャット「1」「PRマージ、デプロイまで完走させてくれ」）。
- 担当: クラウドの Sonnet（実装）。Opus は審査・PR 作成・マージ判断。
- 前提: 便1（受け口）が枝に入っている。サーバー側は変えない。

## 0. カード発行前チェック（docs/ai-agents/design-partner.md §5.5）

| 番号 | 項目 | 結果 |
|---|---|---|
| 1 | 記号はバッククォートで囲む | ○ |
| 2 | PR は ready（Opus が作る） | ○ |
| 3 | 報告の宛先 | ○（§6） |
| 4 | 1便1目的（画面だけ） | ○ |
| 5 | 起点の明示 | ○（手順1） |
| 6 | PR 欄の書式（PR は Opus） | ○ |
| 7 | 合格基準を出力まで縛る | ○ |
| 8 | 件数の停止に名前を出す手順を対で置く | ○（手順5） |
| 9 | 出力量に上限のないコマンドを使わない | ○ |
| 10 | 報告様式3点 | ○（§6） |
| 11 | 行番号を停止条件にしない | ○ |
| 12 | 停止は不可逆・本番影響のもの中心 | ○（§4） |
| 13 | 委任文の定型4点 | ○（§4） |

読んだ節（docs/handoff/design-partner-card-ops/guards/）: 00-common.md・04-worktree.md・11-lint.md。

## 1. 目的

管理センターの「データ管理」に「在庫」を足す。自社在庫を1件ずつでも CSV でも管理できる画面にする。

## 2. 触るファイル（これ以外は触らない）

場所はすべて frontend の下。

- `src/pages/inventory/OwnInventoryPage.tsx`（作り替え）
- `src/pages/inventory/OwnInventoryFormFields.tsx`・`src/pages/inventory/OwnInventoryImportPage.tsx`（新規）
- `src/pages/inventory/OwnInventoryPage.test.tsx`・`src/pages/inventory/OwnInventoryImportPage.test.tsx`（新規）
- 1ファイルが長くなり検査が赤になるときだけ、`src/pages/inventory/` の下に OwnInventory で始まる部品を分けてよい
- `src/App.tsx`・`src/config/routeTitles.ts`
- `src/pages/management-center/ManagementCenterPage.tsx`・`src/pages/management-center/ManagementCenterPage.test.tsx`
- `src/components/AsyncCombobox.tsx`・`src/components/AsyncCombobox.css`・`src/components/AsyncCombobox.test.tsx`（§3-5 の2点だけ）
- `src/lib/query/batch3cPages.test.tsx`（自社在庫の見本と道だけ）
- `src/locales/ja.json`・`src/locales/en.json`
- `tests/prod-check/page-speed-targets.ts`
- `scripts/error-text-next-action-baseline.json`（検査が古い鍵の行を消すよう求めたときだけ）

## 3. 作るもの（design.md が正）

### 3-1. 入口

- `ManagementCenterPage.tsx` の「データ管理」で、suppliers の次に `to: "own-inventory"`、`visible: can("inventory")` を足す。文は新しい鍵で「在庫」/「Inventory」。
- `App.tsx`: 管理センターの枠の中に `own-inventory`、枠の外に `/management-center/own-inventory/import`（`/management-center/conditions/import` と同じ置き方）。`/own-inventory` は `Navigate` の `replace` で `/management-center/own-inventory` へ送る。
- `routeTitles.ts` に `/management-center/own-inventory` を `nav.ownInventory` で足す。
- `page-speed-targets.ts`: `/own-inventory` を転送の扱い（`kind: "redirect"`、`to: "/management-center/own-inventory"`）に直し、新しい道2つを近い並びに足す。

### 3-2. 一覧

- 手本は `src/pages/suppliers/SuppliersPage.tsx`。取得は今と同じ `useApiQuery`・`keepPrevious`・1ページ20件。検索は送信したときに `search` を付け、1ページ目へ戻す。
- 上の操作は新規登録・CSV 取り込み・CSV 書き出し。新規登録は products.create、取り込みは products.create と products.update の両方、書き出しは products.view。権限の無い操作は出さない。
- 列は、商品（名前と番号）・状態・在庫数・引当済み・売れる数・単価・販売の状態。英語表示では英語名を優先し、無ければ日本語名、それも無ければ商品番号。
- 販売の状態は今の `status-badge` の見た目を使う。
- 書き出しは `api.getBlob("/own-inventory/export")` と二重押し止め。仕入先の画面と同じ形にする。
- 失敗の文は `e instanceof Error ? e.message : t(...)` の形。`err.response` を読む古い形は無くす。

### 3-3. 新規登録と編集

- 項目の部品を1つ作り、新規（Modal）と編集（`useRecordDrawer` と Drawer）で共用する。
- 商品は `AsyncCombobox`。`/products?search=…&per_page=20` を引き、名前と番号を候補に出す。検索の文字は `encodeURIComponent` を通す。選ばれていなければ送らず、欄の近くに文を出す。
- 状態は `/own-inventory/condition-options` を選択肢にした Select。保存済みの状態が選択肢に無いときは、その名前も選択肢に足す。
- 在庫数は0以上の整数、単価は0以上で小数2桁まで。空の単価は null で送る。
- メモは日本語と英語の2欄。
- 編集で送るのは変えた項目だけ。何も変えていなければ送らない。商品は文字で見せるだけで変えられない。
- 編集の引き出しに、引当・解除・発送（今ある確認の窓と数の入力）と削除（ConfirmModal の danger）を置く。直すのと3操作は products.update、削除は products.delete。今の画面の権限の条件と違うときは、便1の受け口の権限に合わせる。
- 3操作のあとは、引き出しの中の数が新しくなるか、引き出しが閉じる。古い数を見せたままにしない。
- 二重押しで2件送らない。成功したら一覧を取り直す（`invalidate(["own-inventory"])`）。

### 3-4. 取り込み

- 手本は `src/pages/conditions/ConditionImportPage.tsx` と、その試験。同じ流れ（選ぶ・下見・確定・結果）にする。
- 下見で、追加・更新・変化なし・誤りの数を出す。誤りは「行番号・列・理由・値」の表で出す。誤りが1件でもあれば確定のボタンは押せない。
- 「数は置き換わります。CSV に無い在庫は残ります」を、ファイルを選ぶ前から見える所に書く。
- 誤りのコード13種（design §5）は画面側の文にする。知らないコードが来たときの文も用意する。
- 確定が 409 `own_inventory_csv_changed` のときは、下見とファイルを捨てて選び直しの文を出す。409 `duplicate:own_inventory`（ほかの人の取り込みや登録と重なり、全件取り消し）のときは、サーバーの文ではなく取り込み用の文「同じ在庫がほかの操作で先に登録されたため、1件も取り込みませんでした。もう一度下見してから、取り込んでください。」を出し、下見からやり直せるようにする。422 のときはサーバーの文を出し、下見からやり直せるようにする。
- 文の鍵は `ownInventoryCsv.*` に置く。日英で同じ鍵にする。

### 3-5. 候補の一覧を窓の前に出す（AsyncCombobox）

- 事実: 候補の一覧は `--z-dropdown`（50）、Modal は `--z-modal`（400）、Drawer は `--z-drawer`（301）。今のままだと候補が窓の後ろに隠れる。
- 直し1: `.comp-async-combobox__list` の `z-index` を `var(--z-modal)` にする。前例は `src/components/ContextMenu.css`。後から body に足されるので同じ値でも前に出る。
- 直し2: 候補の一覧が開いているときの Escape は `event.stopPropagation()` も呼び、候補だけを閉じる。開いていないときは今までどおり外へ伝える。

### 3-6. 試験

画面の試験で次を確かめる。サーバーへの本物の通信はしない。

- (1) 「在庫」のリンク先と、権限が無いときに出ないこと
- (2) `/own-inventory` の転送
- (3) 6項目と販売の状態が一覧に出る。英語表示と英語名なしの行の名前
- (4) 商品を探して選び、登録すると POST の中身が正しい。商品を選んでいないと送らない
- (5) 編集で変えた項目だけ PATCH に載る。空の単価は null
- (6) 削除・引当・解除・発送がそれぞれ正しい受け口を1回だけ呼ぶ
- (7) products.view だけの人に、追加・取り込み・直す・消すの操作が出ない
- (8) 取り込みの下見で誤りがあると確定できず、行番号と理由が出る
- (9) 確定の成功と、409 の2種類（ファイルの変更・ほかの操作との重なり）のときのやり直し
- (10) Modal の中で候補を開いて Escape を押すと候補だけ閉じ、もう一度押すと Modal が閉じる
- (11) 書き出しのボタンが受け口を1回呼ぶ

## 4. 守ること

- 担当は sleep しない。
- ファイルの作成と編集は Write／Edit ツールで行い、ヒアドキュメントで書かない。
- フックや自動判定に止められたら、言い換えて再試行せず、止まった手順・最後のコマンド・理由の原文を報告して終える。
- 止まるのは次のとき: 本番への接続・`main` への push・`--force`・ファイルの削除が要るとき／§2 に無いファイルを直さないと通らないとき／design.md どおりに作れないとき。
- 行番号のずれは記録して続行する。
- 画面の文字はすべて `t()` を通す。色・寸法・重なりは既存のトークンだけ。生の button・input・select・textarea を書かない。`style=` の直書きをしない。`ui-allow` で通さない。
- 新しい CSS のファイルを作らない。今ある class と金型で組む。
- 試験を弱めたり飛ばしたりして緑にしない。
- PR を作らない。マージしない。GO 記録に書かない。台帳は commit に足さない。
- commit 文は Write でファイルに書いて `git commit -F` で流す。git は1命令ずつ流す。
- new-worktree.sh が作った枝の名前のまま push する。
- 1つの発言は600文字以内にし、長い報告は番号付きに分ける。

## 5. 手順

手順1 作業場所を作り、枝を origin の先頭に合わせる（以後は毎回、出た作業場所へ cd する）
    cd 取り出した場所 && git fetch origin
    cd 取り出した場所 && bash scripts/new-worktree.sh release/own-inventory-screen
    cd 作業場所 && git switch -C release/own-inventory-screen origin/release/own-inventory-screen
    期待する出力: HEAD と origin 側の番号が同じ。card-bin2.md がある。違えば停止。

手順2 §3-1〜§3-6 を作る。

手順3 画面側の検査（独立しているので同時に流してよい）
    cd 作業場所/frontend && npm ci
    cd 作業場所/frontend && npx tsc --noEmit
    cd 作業場所/frontend && npm run check:all
    cd 作業場所/frontend && npm run test:unit
    cd 作業場所/frontend && npm run build
    期待する出力: どれも exit 0。

手順4 commit
    git add で §2 のファイルだけを足し、`git commit -F` で commit する（1行目 `feat: own inventory screen in management center`、末尾 `Co-Authored-By: Claude Sonnet 5.6 <noreply@anthropic.com>`）。

手順5 点検
    cd 作業場所 && git log -1 --stat
    期待する出力: §2 のファイルだけ。ほかがあれば名前を報告して停止。

手順6 push
    cd 作業場所 && git push -u origin release/own-inventory-screen
    cd 作業場所 && git ls-remote origin release/own-inventory-screen
    期待する出力: 手順4 の commit と同じ番号。

## 6. 報告

- 受領確認: 最初に「カード 便2 を受領」と1行書く。
- 完了報告の冒頭に「本報告はカード 便2（在庫の画面）の実行結果である」と書き、手順3〜6 の生出力の要の行を含める。§3-6 の(1)〜(11)と試験の名前の対応表を書く。
- 止まったときは、止まった手順の番号・最後に実行したコマンド・止まった理由の原文を書く。
- 最後の行は `DONE`、`BLOCKED: 理由`、`NEEDS_DECISION: 内容` のどれか。

END OF CARD
