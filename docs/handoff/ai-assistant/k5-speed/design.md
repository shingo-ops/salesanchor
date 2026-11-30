# 設計 — 秘書の速さ（K5）の内訳を測る試し（第2版・審査済み）

- recon: [recon.md](recon.md)（docs/handoff/ai-assistant/k5-speed/recon.md）。全体の設計: [../design.md](../design.md) 第2.11版 §4 K5・§9-3。
- 関わる ADR: ADR-1056（秘書のチャット）・ADR-1087（声の会話の待ちの前提。recon §1）。この試しは ADR を変えない。
- PO の指示: 2026-11-30「1」（遅い返事の内訳を調べてから、prod2 に置く作りを設計する）。
- 区分: 測りの道具（`docs/handoff/ai-assistant/bin0/` の台本と試験）だけを直し、作り物のデータで測る。製品コード・DB・本番・CI は触らない。

## 1. 目的と、PO から見える変化

- 目的: prod2 に置く作りを決める前に、遅い 2 件がどこで遅れたかを数で確かめる（recon §4 の H1・H2）。
- PO から見える変化: 画面は変わらない。「遅いのは AI が考える時間か、別の所か」と「考える量を下げたら線に届くか」が、表で分かる。

## 2. 受け入れ基準（○× で判定する）

| 基準 | 検証方法 |
|---|---|
| T1 内訳が取れる: 69 件×2 組のすべての行に、まとめ役の秒（`coord_seconds`）が数で入り、下書き（5 列目 `coordinator_role` が calendar・invoice）の行には係の秒（`role_seconds`）が数で、下書き以外（`none`）の行には `-` が入る | 出力の表で `-` 以外の数を数える（K1 69/69 のとき下書きは 48 件×2 組） |
| T2 考える量を下げる指定が届く: 組 B の下書きの考える量（`k9_reasoning`＝その件のまとめ役＋係の `reasoning_tokens` の合計。まとめ役は 2 組で変えない）の合計が組 A より小さい。`-` の行が 1 件でもあれば T2 は判定しない | 2 組の `k9_reasoning` の合計と `-` の件数を並べる |
| T3 正しさが落ちない: 組 B の K1 69/69・K2 48/48・K3 81/81 | 9 回目と同じ数え方（`docs/handoff/ai-assistant/bin0/out/measure-b-r9.md` 表 4） |
| T4 線との比べ: 組 A・組 B それぞれ、下書き以外の最長が 5 秒以下か・下書きの最長が 8 秒以下か | 11 列目 `seconds` を組と 5 列目 `coordinator_role` で分けて最長を出す |

- T1〜T3 が ○ なら試しは成立。T4 の ○× は、prod2 の作りの設計で使う材料（この試しの合否には使わない）。
- 69 件 1 回の最長は揺れが大きい（recon §5）。T4 が ○ でも「本番で線を超えない」とは書かない。

## 3. やり方

- 組 A: 9 回目と同じ（`model_options` を送らない）。
- 組 B: 係の部屋への頼みにだけ `reasoning_effort`（受け付ける値のうち小さい順 none＜minimal＜low で最初にあるもの）を足す。値の一覧が無い・どれも無い・送り口に届かないなら、ログインの前に止める。まとめ役は 9 回目に考える量が 21 件すべて 0 だったので変えない（recon §2）。
- 同じ容器・同じログイン・同じ日に A → B の順で流す。
- 台本に足すもの:
  1. まとめ役の秒と係の秒（やり直しを含む合計）を別の列で記録する。今の合計の秒（`seconds`）は形を変えない。
  2. 係の部屋に送る `reasoning_effort` の指定。指定が無いときは今と全く同じ本文を送る。
- 先に完成品のソースを読み、`reasoning_effort` が受け付ける値と openai-codex の送り口まで届く行を確かめる。値が無い・届かないなら、ログインの前に止める。

## 4. 外部・過去事例の参照と我々への応用

- 該当事例なし。理由: 測る相手は Hermes v0.23.4（digest 固定）と、この会社のログインの組み合わせに限られる。他社の数値は、この道の秒の根拠にならない。AI 会社の説明（考える量を下げると速くなる）は仮説の出どころとしてだけ使い、数はこの試しの実測だけを使う。

## 5. 弊害・リスクと対処

- 無料プランのログインで頼みが倍（138 件＋確かめ）になる → 使える回数の上限に当たる恐れ。上限の返事が出たら、その組は最後まで流してから数え、次の組を流さない（カード 8b）。
- 考える量を下げると中身の正しさが落ちる恐れ → T3 で見る。落ちたら組 B のやり方は prod2 の作りに使わない。
- ログインの札が容器に残る → 9 回目と同じ後片付け（ログアウト・容器と置き場の削除）。

## 6. 影響範囲

- 直すファイル: `docs/handoff/ai-assistant/bin0/run_bin0.py`・`docs/handoff/ai-assistant/bin0/test_run_bin0.py`・`docs/handoff/ai-assistant/bin0/README.md`。新しい結果は `docs/handoff/ai-assistant/k5-speed/out/` に置く。
- 呼び出し元: `docs/handoff/ai-assistant/bin0/run_bin0.py` を呼ぶのは README の命令と試験だけ（`git grep -n run_bin0 origin/main` で確かめてからカードを流す）。
- 触らない: `backend/`・`frontend/`・`migrations/`・`.github/`・本番のサーバー。

## 7. 戻し方

- 台本の足しは、指定が無いとき今と同じ本文を送る形にする。戻すときはこの枝の commit を revert する。

## 8. 維持の仕組み

- 守り手: `docs/handoff/ai-assistant/bin0/test_run_bin0.py`（偽の Hermes で、指定が無いと body に `model_options` が無いこと・指定があると係の部屋だけに付くこと・秒の 2 列が入ることを試験する）。
- 関所なしの理由: 測りの道具で、製品の CI の対象ではない。prod2 の作りの設計で、速さの測りを本番の試験に移す。

## 9. 審査の記録

- 1 回目（クラウドの architect・同じ会社の AI どうしの審査）: REVISE（[review-architect-1.md](review-architect-1.md)）。R1 書き出しの list と secretary の行・R2 値が決まらないときの止まり・R3 誤りの見分けを tsv の列で・R4 login-code.txt の例外。L1〜L10 も含め、カード第2版と本書の T1・T2・T4 で直した。
- 2 回目（同じ形の審査）: APPROVE（[review-architect-2.md](review-architect-2.md)）。R なし。軽い指摘 L1〜L6 はカード（4a の 5・4b の 1〜2・4c・8a・8b の注・8d）と本書 §5 で直した。
