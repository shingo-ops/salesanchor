# 実装カード（便1の追加2）: 件数の試験と、ファイル名の大文字小文字

- 枝: `release/remove-supplier-aliases`（PR #6118）。新しい PR は作らない。
- 前提: `card.md` と `card-1b.md` は終わっている。

## 何が足りないか

1. `frontend/src/lib/apiErrorReason.test.ts:76` は、エラー文の表の行数を 87 と決めている。便1で `supplier_alias_text_required` の1行を外したので、実際は 86。CI の画面の試験が1件だけ赤になった。`card.md` がこの試験を挙げていなかったのが原因。
2. `frontend/scripts/check-uncalled-api.js:45` の `isFile` は、Mac では大文字小文字の違う名前も「ある」と答える。`frontend/src/pages/admin/` には `PaymentMethodForm.tsx` と `paymentMethodForm.ts` がある。Mac では `./paymentMethodForm` が前者に当たり、後者を読まずに誤って赤になる。

## 触ってよいファイル

- `frontend/src/lib/apiErrorReason.test.ts`（76行目の数だけ）
- `frontend/scripts/check-uncalled-api.js`
- `docs/handoff/remove-supplier-aliases/result.md`（追記だけ）

## やること

1. `frontend/src/lib/apiErrorReason.test.ts:76` の `87` を `86` にする。ほかの行は変えない。先に、表の行数が本当に 86 であることを数えて確かめる。
2. `isFile` を、フォルダの一覧（`readdirSync`）に同じつづりの名前がある時だけ「ある」と答える形にする。覚えておく仕組み（キャッシュ）は足さない。自己点検がファイルを書き換えるため。
3. 自己点検に1つ足す: `src/Thing.tsx`（呼ぶ所なし）と `src/thing.ts`（`/things/${id}` を呼ぶ）があり、画面が `./thing` を読み込む → 緑（表は空）。足したファイルは、後の自己点検に影響しないようにする。
4. 冒頭の説明に、名前は大文字小文字まで同じ時だけ読むことを1行で書く。

## 確かめ（`frontend/` で）

- `npx vitest run src/lib/apiErrorReason.test.ts` が全部合格。
- そのあと、画面の試験を全部流す（CI と同じ命令。命令は `.github/workflows/frontend-check.yml` で確かめる）。赤が0件。
- `npm run check:uncalled-api` が「基準どおり」。表 `uncalled-api-baseline.json` に差が無いこと。
- `npm run check:all` が終了コード 0。
- クラウドは Linux なので、3 の自己点検は直す前でも緑になる。Mac での確かめは設計担当が行う。`result.md` にそう書く。

## 終わったら

commit は1つ。`result.md` に「追加の直し2」の節を足す。commit の文の末尾は `Co-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>`。

## 停止する時

カードと実物が違う、赤が1回直しても残る、見張りに止められた。このどれかの時は停止し、最後の行に `BLOCKED:` か `NEEDS_DECISION:` と理由を書く。できた時は `DONE`。

END OF CARD
