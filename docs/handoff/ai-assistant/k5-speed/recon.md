# recon — 秘書の速さ（K5）が本番の線に届かない理由の調べ（第1版）

- 目的: 本番の線（下書き以外は最長 5 秒・下書きは最長 8 秒。PO 決定 2026-11-30・`docs/handoff/ai-assistant/requirements.md` Q15）に届かない 2 件の原因を確かめ、prod2 に置く作りの設計（`docs/handoff/ai-assistant/design.md` §9-3）の前提にする。
- PO の指示: 2026-11-30「1」（遅い返事の内訳を調べてから設計する）。
- 基準: origin/main 94a682fa1。読んだのは git の中の記録だけ。新しい測りはまだしていない。

## 1. 既存 ADR・仕様の検索

- `docs/adr/FEATURE-INDEX.md` と `git grep -i "hermes\|secretary" docs/adr/`: 秘書の作り替え専用の ADR はまだ無い（設計は `docs/handoff/ai-assistant/design.md` 第2.11版・草案）。声の会話の待ちの前提は ADR-1087（`docs/handoff/ai-assistant/design.md:163` が引用）。
- 速さの線の正本: `docs/handoff/ai-assistant/requirements.md:48`（Q15）・`docs/handoff/ai-assistant/design.md:93`（K5）。

## 2. 観測事実（9 回目の束・`docs/handoff/ai-assistant/bin0/out/r9-main.tsv`）

測り方: `docs/handoff/ai-assistant/bin0/run_bin0.py:381` で時計を始め、`:422` で止める。まとめ役への 1 回（`:384`）と係への 1〜2 回（`:404`）の合計で、消す時間は入らない。**まとめ役と係の内訳の秒は記録していない**。

| 組 | 件数 | 中央値 | 最短 | 最長 | 5 秒超 | 8 秒超 |
|---|---|---|---|---|---|---|
| 下書き以外（まとめ役の答えが none） | 21 | 1.28 | 1.07 | 5.58 | 1 | 0 |
| 下書き・考える量（`k9_reasoning`）が 0 | 37 | 4.50 | 3.59 | 6.22 | 3 | 0 |
| 下書き・考える量が 1 以上 | 11 | 5.48 | 4.82 | 9.53 | 10 | 1 |

（数え方: `seconds` 列＝11 列目、`coordinator_role` 列＝5 列目、`k9_reasoning` 列＝24 列目。`k9_reasoning` は、その件の全部の会話（まとめ役＋係）の `reasoning_tokens` の合計（`docs/handoff/ai-assistant/bin0/run_bin0.py:470-471`・`:497`）。下書き以外ではまとめ役だけの量。69 行の並べ直しは `docs/handoff/ai-assistant/k5-speed/raw/r9-ranked.txt`。列は 組・秒・頼み・回・まとめ役の出力・係の出力・考える量・cache・やり直し。）

- 9.53 秒の件（e7・2 回目）は考える量 71。同じ頼み e7 の 1 回目は 5.94 秒・考える量 56、3 回目は 5.29 秒・47。
- 5 秒を超えた下書き 13 件のうち 10 件は考える量が 1 以上。考える量が 0 の下書き 37 件は、全部 8 秒以下（最長 6.22 秒）。
- 5.58 秒の件（r3・1 回目）は、まとめ役の出力 9・考える量 0・やり直し 0。同じ頼み r3 の 2 回目は 1.48 秒・3 回目は 1.13 秒で、入力と出力の量は 3 回とも同じ（入力 727・出力 9）。**量では説明できない 1 回だけの遅れ**。
- まとめ役の考える量は、下書き以外の 21 件すべてで 0。

## 3. 頼みごとに考える量を変える口（ソースの調べ・`docs/handoff/ai-assistant/bin0/out/source-check-b.md:19`）

- Hermes の API の口は、頼みの本文の `model_options` から `reasoning` / `reasoning_effort` / `service_tier` / `fast` を拾う（Hermes の完成品の中の api_server_request_options.py の 11〜60 行目と api_server.py の 1843〜1862 行目。この会社の置き場には無い）。
- 今の台本は `model_options` を送っていない（`docs/handoff/ai-assistant/bin0/run_bin0.py:139` の body は model・provider・stream・messages だけ）。

## 4. 仮説（まだ確かめていない）

- H1: 係が考える頼みで遅くなる。係の考える量を一番小さくすると、下書きの最長が 8 秒以下になる。
- H2: 下書き以外の 5.58 秒は、AI 会社側か道の 1 回だけの遅れ。まとめ役の秒と係の秒を分けて記録すれば、どの呼び出しで遅れたかが分かる。

## 5. 未確認

- `reasoning_effort` が受け付ける値と、openai-codex の送り口まで届くか（Hermes の完成品の中の agent/transports/codex.py。この会社の置き場には無い）。
- 考える量を下げたとき、K1（役の振り分け）・K2（形）・K3（中身）の正しさが落ちないか。
- 69 件 1 回の最長は揺れが大きい。1 回の束で線を超えなくても、本番で超えないとは言えない。
