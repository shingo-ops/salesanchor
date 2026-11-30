# design — Meta 連携の仕様書づくり（段1 KGI の保存）

> この文書は何か（専門用語なしの1行）:
> PO が承認した段1の目標を、決まった置き場所にどう置くかを決めたもの。

親: [../../specs/meta-integration/README.md](../../specs/meta-integration/README.md)
現在地の記録: [recon.md](./recon.md)（docs/handoff/meta-integration-spec-bin1-kgi/recon.md）

## 1. 目的
PO が 2026-11-30 に承認した段1の KGI を、docs/specs/ の正式な仕様書として残す。次の recon・設計・実装カードは、ここを正本にして作る。

## 2. 対象と対象外
- 対象: docs/specs/meta-integration/ の3ファイルの新設。docs/specs/README.md:80 と docs/adr/FEATURE-INDEX.md:79 の Meta の行からのリンク。
- 対象外: 製品コード・DB・CI・本番。段1の recon・design（次の PR で docs/handoff/meta-integration-bin1/ に作る）。

## 3. 置き方
- 見本の docs/specs/inventory-management/dropship-procurement/ と同じ3ファイルの形にする（recon.md §4）。
- README.md: 表紙・子文書・関連 ADR（ADR-024・ADR-025・ADR-041・ADR-026・ADR-1044・ADR-1055・ADR-095・ADR-098）・境界・維持の仕組み。
- ideal-state.md: PO の言葉だけ（recon.md §3）。言葉の一字一句を確かめられない 11/23 の段の順番は「」を付けずに、出どころを書く。
- kgi.md: A1〜A6・B1〜B4 と、PO に1件ずつ聞くことの一覧。

## 4. 代わりの案と選んだ理由
- docs/handoff/ にだけ置く案: 仕様書の索引から辿れず、CI の doc index reachability の対象にもならない。選ばない。

## 5. 受入条件
| 基準 | 検証方法 |
|---|---|
| 仕様書の索引から3ファイルへ辿れる | `python3 -I scripts/ci/check_doc_index.py --root . --strict` が broken_link=0・unreached=0 |
| 機能の索引に仕様書がある | `python3 -I scripts/ci/check_feature_index.py --root .` が missing_spec=0 |
| KGI の中身が承認した下書きと同じ | kgi.md の A1〜A6・B1〜B4 の表を、承認した下書きと1行ずつ見比べて差が0行 |
| ideal-state.md に PO 以外の言葉が「」で入っていない | 「」の中身が recon.md §3 の出どころと全部一致 |

## 6. リスクと対処
- 11/23 の段の順番の原文が手元に無い → 「」を付けず、確かめていないと書いた。

## 外部・過去事例の参照と我々への応用
該当なし。理由: 今回は承認済みの目標を文書に写すだけで、作り方を選ぶ判断が無いため。WhatsApp の外部事例は docs/handoff/whatsapp-intake/README.md §4-3 にあり、段1の設計で使う。

## 維持の仕組み
- 守り手: 人手で守る。仕様書の中身を機械で照らす関所は無い。変更は PR と PO の承認だけで行う。
- 対象: 段の順番と KGI の数字が、PO の承認なしに変わること。
