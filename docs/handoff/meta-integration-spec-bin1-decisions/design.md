# design — Meta 連携 段1の送り事項の答えを仕様書へ入れる

> この文書は何か（専門用語なしの1行）:
> PO が答えた5つの問いを、仕様書のどこにどう書くかを決めたもの。

親: [../../specs/meta-integration/README.md](../../specs/meta-integration/README.md)
現在地の記録: [recon.md](./recon.md)（docs/handoff/meta-integration-spec-bin1-decisions/recon.md）

## 1. 目的
段1の設計に入る前に、PO の答え5件と進め方の条件を正本に残す。次の便1-A の recon・設計はこれを前提にする。

## 2. 対象と対象外
- 対象: docs/specs/meta-integration/ の ideal-state.md（§4 に原文）・kgi.md（答えの要約と公式の決まり）・README.md（状態）。
- 対象外: KGI の表（A1〜A6・B1〜B4）の中身・製品コード・DB・CI・本番。

## 3. 書き方
- ideal-state.md: 問いは Opus の要約、答えは「」で PO の原文そのまま（recon.md §2）。
- kgi.md: 答えを日常語で要約し、原文の場所を書く。公式の決まりは出典のページ名を添える（recon.md §3）。確かめていないことは未確認と書く。
- ADR は作らない（recon.md §1。決定の記録で、作り方の判断はまだ無い）。
- 関連 ADR: ADR-024（Meta 連携の受け取り設定。Instagram のリアクションを受ける設定はここ）・ADR-095（多チャネルの取り込みは未設計と書かれた記録）。便1-A の設計でこの2つと照らす。

## 4. 受入条件
| 基準 | 検証方法 |
|---|---|
| 仕様書の索引から辿れる | `python3 -I scripts/ci/check_doc_index.py --root . --strict` が broken_link=0・unreached=0 |
| KGI の表が変わっていない | `git diff origin/main -- docs/specs/meta-integration/kgi.md` に A1〜B4 の行の削除が0行 |
| 「」の中が PO の原文だけ | ideal-state.md §4 の「」を会話の原文と1件ずつ見比べて差が0 |

## 5. リスクと対処
- 問2の答え直し → 両方を書き、言い直した方を答えとした。

## 外部・過去事例の参照と我々への応用
該当なし。理由: PO の答えを写すだけで、作り方を選ぶ判断が無いため。Meta 公式の決まりは kgi.md に出典つきで書いた。

## 維持の仕組み
- 守り手: 人手で守る。仕様書の中身を機械で照らす関所は無い。変更は PR と PO の承認だけで行う。
- 対象: PO の答えが、PO の承認なしに書き換わること。
