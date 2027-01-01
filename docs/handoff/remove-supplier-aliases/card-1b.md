# 実装カード（便1の追加）: 頭に `/api/v1` を付けて呼ぶ所も数える

- 枝: `release/remove-supplier-aliases`。PR は作らない。
- 前提: `docs/handoff/remove-supplier-aliases/card.md` の便1は終わっている。

## 何が足りないか

`frontend/scripts/check-uncalled-api.js` は、`openapi.json` の道からだけ頭の `/api/v1` を外す。画面には `"/api/v1/events/stream"` のように頭を付けて書く所がある（例: `frontend/src/lib/realtime/RealtimeProvider.tsx:11`）。呼んでいるのに「呼ぶ所が見つからない」になる。便1の設計で、画面の側の書き方を書き落としたのが原因。

## 触ってよいファイル

- `frontend/scripts/check-uncalled-api.js`
- `frontend/scripts/uncalled-api-baseline.json`
- `docs/handoff/remove-supplier-aliases/result.md`（追記だけ）

## やること

1. 画面の側の文字列からも、頭の `/api/v1` を外して比べる。頭を外す処理は、API の側と同じ1つの関数にまとめる。`/api/v1` の後ろが `/` でない時は外さない。
2. 冒頭の説明「見るもの」に、画面の側も頭を外すことを1行で書く。
3. 自己点検に1つ足す: 画面が `/api/v1/things/${id}` と頭を付けて呼ぶ → 緑（表は空）。
4. `node scripts/check-uncalled-api.js --write` で表を作り直す。減る行だけのはず。増える行があれば停止する。残る行の理由は変えない。

## 確かめ（`frontend/` で）

- `npm run check:uncalled-api` と `npm run check:all` が終了コード 0。
- 直す前のプログラムに足した自己点検だけを入れると赤になることを、一時の写しで確かめる。
- 表の差が、消える行だけであること。消えた道を全部 `result.md` に書く。

## 終わったら

commit は1つ。`result.md` に「追加の直し」の節を足す。commit の文の末尾は `Co-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>`。

## 停止する時

カードと実物が違う、赤が1回直しても残る、見張りに止められた。このどれかの時は停止し、最後の行に `BLOCKED:` か `NEEDS_DECISION:` と理由を書く。できた時は `DONE`。

END OF CARD
