# design: 在庫表共有設定のデータ書き換え2件の実行記録

recon: `docs/handoff/inventory-custom-conditions/execution-records/recon.md`
対象ADR: ADR-1007

## 何を変えるか
- `docs/handoff/inventory-custom-conditions/data-change-1-permission/README.md` の記録欄 backup・precheck・dry-run・apply・verify を、日時・実行者・SQL の sha256・出力・控えの名前で埋める
- `docs/handoff/inventory-custom-conditions/data-change-2-delete-user-inventory-filters/README.md` の記録欄 deploy・旧配線不在・backup・precheck・dry-run・apply・verify を同じ形で埋める
- 行の中身（利用者の設定の値）は書かない

## 受入条件
|基準|検証方法|
|---|---|
|両手順書の流した段に「未実行」が残らない|git diff で記録欄を目視|
|記録した sha256 が main の SQL と一致する|shasum -a 256 を main の SQL に流して照合|
|data-change-2 の verify が ROWS=0|本番 reader 鍵で 02_verify_read.sql を流す|

## 外部・過去事例の参照と我々への応用
該当なし。理由: 社内手順書の記録欄を埋めるだけで、新しい仕組みを入れないため。

## 維持の仕組み
守り手: 手順書の記録欄（PR 5936 の設計）と ADR-1007。書き換えを流した人が、同じ便で記録欄を埋める。
