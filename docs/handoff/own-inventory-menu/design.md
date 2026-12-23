# design — own-inventory-menu（管理センターに「在庫」を足す）

**仕事名**: own-inventory-menu
**日付**: 2026-12-23
**対象ADR**: ADR-099（追記）、ADR-072・ADR-1037・ADR-1071・ADR-144・ADR-027 を守る
**recon**: [docs/handoff/own-inventory-menu/recon.md](./recon.md)
**状態**: PO が成功条件7つと実装・マージ・本番反映までを承認（2026-12-23 チャット「1」「PRマージ、デプロイまで完走させてくれ」）。

## 目次

- 1. 目的と成功条件
- 2. 対象と対象外
- 3. 決めたこと
- 4. 受け口（API）
- 5. CSV の決まり
- 6. 画面
- 7. 受け入れ基準
- 8. 弊害と対処
- 9. 分け方と順番・戻し方
- 10. 外部・過去事例の参照と我々への応用
- 維持の仕組み
- 12. 設計審査

## 1. 目的と成功条件

自社で持っている在庫を、1件ずつでも、まとめてでも、アプリだけで管理できるようにする。

| 番号 | できること | 合格の線 |
|---|---|---|
| K1 | 管理センターの「データ管理」に「在庫」が出て、押すと自社在庫の一覧が開く | 1回押すだけ |
| K2 | 一覧に商品名・状態・在庫数・引当済み・売れる数・単価が出る | 6項目 |
| K3 | 「新規登録」から商品を名前で探して1件追加できる | 一覧に出る |
| K4 | 数・単価・状態を直せて、削除もできる | 4操作 |
| K5 | CSV で書き出し、そのまま取り込み直しても変わらない | 変わる行0件 |
| K6 | CSV に間違いがあれば行番号と理由を出し、1件も取り込まない | 取り込み0件 |
| K7 | 同じ商品・同じ状態が2行に分かれない | 重複0件 |

CSV の数は置き換える。CSV に無い在庫はそのまま残す（PO 決定）。

## 2. 対象と対象外

- 対象: 会社ごとの表 own_inventory と、その受け口・画面。
- 対象外: 共用の在庫表・仕入元の在庫（ADR-099 の B）、GAS の在庫一覧（共用在庫表の話）、引当・解除・発送の計算、スマホ専用画面。dropship-procurement の A4 は共用在庫の棚の話で、本件と衝突しない。

## 3. 決めたこと

| 決定 | 理由 | 採らなかった案 |
|---|---|---|
| 新しい表を作らず own_inventory を使う | 正本を1つに保つ（ADR-099） | 在庫用の別表。正本が割れる |
| 商品名は商品マスタから都度引く | 写しを持たない | 在庫の行に名前を保存。改名で食い違う |
| 状態は正本 public.line_conditions の名前で保存し、サーバーが照合する | ADR-099 の項目の決まり。見積・請求も名前で持つ | 番号で持つ。同じ名前が2組あり、2行に分かれ得る |
| 一意の索引を (tenant_id, product_id, condition) に張る。NULLS NOT DISTINCT | 画面の確認だけでは同時の登録を防げない | アプリ側の確認だけ |
| 重複は 409 で断り、足し込まない | 二重登録に気づける | 自動で合算 |
| 引当済みがある行は削除できない | 引当の根拠が消える | 無条件に削除 |
| 画面は /management-center/own-inventory の1つだけ。/own-inventory は転送 | 同じ画面を2つ持たない | 両方に置く |
| メニューの権限は既存の「在庫」（inventory）を使う | 権限の対応を増やさない | 新しい権限の項目 |

## 4. 受け口（API）

すべて backend/app/routers/own_inventory.py。固定の道は /own-inventory/{own_inventory_id} より前に宣言する。SQL と CSV の処理は新しい backend/app/services/own_inventory_svc.py に置く。

| 受け口 | 権限 | 中身 |
|---|---|---|
| GET /own-inventory | products.view | 配列のまま。search（商品名・英語名・商品番号・状態の部分一致。% と _ は文字として扱う）を足す。行に product_code・product_name_ja・product_name_en を足す。並びは id の大きい順 |
| GET /own-inventory/condition-options | products.view | 状態の名前の配列。有効・配信対象・FLAG_SINGLE でないもの。同じ名前は1つ |
| GET /own-inventory/export | products.view | CSV（§5） |
| POST /own-inventory/import/preview | products.create と products.update の両方 | 何も書かない |
| POST /own-inventory/import/commit | 同上 | 指紋が違えば 409。誤りが1つでもあれば 422 で0件。1つの取引で書く |
| POST /own-inventory | products.create | 状態は必須で正本に照合。商品が無ければ 404 not_found:product。重複は 409 |
| PATCH /own-inventory/{id} | products.update | physical_qty（置き換え）を足す。行を FOR UPDATE で押さえ、引当済みより小さければ 422。状態は変わるときだけ照合。重複は 409 |
| DELETE /own-inventory/{id} | products.delete | 行を押さえ、引当済み>0 なら 409。監査記録。204 |

- 権限2つは Depends を2つ並べる（1つの require_permission に2つ渡すと「どちらか」になる）。
- PATCH で null を受けてよいのは unit_price・note_ja・note_en・antique_ledger_id だけ。physical_qty・condition・status の null は 422。
- 重複の判定は一意の索引の名前で見分け、ほかの整合性の誤りを「重複」と言わない。
- 新しい理由コード（英小文字・コロンの後は対象）: `duplicate:own_inventory`・`own_inventory_reserved`・`own_inventory_qty_below_reserved`・`own_inventory_condition_unknown`・`own_inventory_csv_not_csv`・`own_inventory_csv_empty`・`own_inventory_csv_too_large`・`own_inventory_csv_not_utf8`・`own_inventory_csv_changed`・`own_inventory_csv_has_errors`。文は「起きたこと＋次にすること」（ADR-1071）。
- commit の直後に reset_tenant_context。書き込みは監査記録を残す。取り込みは変えた行ごとに、直す前と後を1件ずつ残す。
- 新しい書き込み口3つ（DELETE・preview・commit）を backend/app/realtime/topics.py の NO_SIGNAL_ROUTES に、既存と同じ保留の扱いで足す。

## 5. CSV の決まり

- 列: product_id, product_code, product_name, condition, physical_qty, unit_price, status, note_ja, note_en。引当済みは載せない。product_name は見るためだけで、取り込みでは使わない。
- 書き出し: 全行を id 順。UTF-8（BOM 付き）。
- 取り込みの上限: 2MB・5000行。UTF-8（BOM の有無は問わない）だけ。列は product_name 以外すべて必須。
- 商品の決め方: product_id が正。空なら product_code。両方あって食い違えば誤り。廃番の商品も受け付ける（書き出した物を戻せるように）。
- 数: 0以上の整数。単価: 0以上・小数2桁まで、空は「なし」。どちらも桁区切りのカンマは受け付ける。上限は列の型の範囲。
- 状態: 必須。正本に照合する。ただし同じ商品・同じ名前の行が既にあれば、正本から外れた名前でも受け付ける。
- status: active・inactive・sold_out のどれか。
- 同じ商品・同じ状態が CSV の中に2回あれば誤り。在庫数が引当済みより小さければ誤り。
- 空の行は飛ばす。行番号は表計算の行番号（見出しが1）。改行を含む欄があっても、データの並び順で数える。
- 書くのは中身が違う行だけ。同じ行は unchanged に数え、更新日時も変えない。
- 数式の無害化: 文字の欄が `'` 0個以上のあとに `=` `+` `-` `@` タブ 復帰 で始まるとき、先頭に `'` を1つ足して書き出す。取り込みでは `'` 1個以上のあとに同じ文字が続くときだけ1つ外す。足す・外すが必ず対になり、往復で変わらない。
- 下見の応答: digest, total, inserts, updates, unchanged, errors。errors は {row, code, column, value} の配列で、文は画面側で日英に訳す。value は50文字まで。
- 誤りのコード: missing_columns・too_many_rows・product_required・product_not_found・product_mismatch・condition_required・condition_unknown・qty_invalid・price_invalid・status_invalid・duplicate_row・qty_below_reserved・text_too_long。
- 確定は下見と同じ判定をもう一度やり、対象の行を id 順に押さえてから書く。下見のあとに引当が増えていれば誤りになり、0件のまま終わる。

## 6. 画面

- 管理センターの「データ管理」で「仕入元」の次に「在庫」。ページの題は「自社在庫」。
- 部品は既存の金型だけ: PageLayout・HeaderButton・ContentToolbar・DataTable・Drawer・Modal・ConfirmModal・TextField・Select・Textarea・AsyncCombobox・Button。色・寸法・文字の直書きは0件。
- 上の操作: 新規登録・CSV 取り込み・CSV 書き出し。検索1つ。
- 一覧の列: 商品（名前と番号）・状態・在庫数・引当済み・売れる数・単価・販売の状態。英語表示では英語名を優先し、無ければ日本語名。
- 新規登録: 商品（打って探す）・状態（選ぶ）・在庫数・単価・販売の状態・メモ。
- 行を押すと編集の引き出し。数・単価・状態・販売の状態・メモを直す。商品は変えられない。引当・解除・発送の3操作と削除もここに置く（今ある操作を失わない）。
- 権限が無い操作のボタンは出さない。
- 取り込みの画面は /management-center/own-inventory/import（枠の外の道。条件マスタと同じ型）。下見で「追加・更新・変化なし・誤り」の数を出し、誤りがあれば取り込めない。「数は置き換わります。CSV に無い在庫は残ります」と書く。

## 7. 受け入れ基準

| 基準 | 検証方法 |
|---|---|
| K1 メニューから1回で開く。/own-inventory は転送 | 画面の試験＋本番の画面 |
| K2 6項目が出る | 画面の試験＋本番の画面 |
| K3 1件追加できる・状態は正本以外を断る | 本物の PostgreSQL の試験＋画面の試験 |
| K4 数・単価・状態の変更と削除。引当済みより小さい数と、引当済みの行の削除は断る | 同上 |
| K5 数式で始まるメモ・`'` で始まるメモ・カンマ・改行・空の単価を含む行で往復し、unchanged が全行 | 本物の PostgreSQL の試験 |
| K6 誤り1行と正しい行を混ぜて、行番号と理由が返り、表の中身が前と同じ | 同上 |
| K7 同時に2つ登録しても1行。移行を2回流しても成功 | 同上 |
| ほかの会社の在庫が一覧・書き出し・変更・削除に出ない | 同上（会社2つ） |
| 直書き0件・日英の鍵が同じ | npm run check:all |

## 8. 弊害と対処

| 弊害 | 対処 |
|---|---|
| 一意の索引を作るとき重複があると反映が止まる | 本番は5社とも0件。マージ直前にもう一度数える |
| 索引作成のロック | 0件の表なので一瞬。待ちは ADR-1037 の1秒と流し直し |
| 正本の状態の名前を変えると、保存済みの行は古い名前のまま | 見積・請求と同じ既存の性質。CSV と編集は古い名前のままでも通る |
| 新規登録で状態が必須になる | この受け口を使う画面は今は無い（recon）。試験を直す |
| CSV の下見のあとに在庫が動く | 確定で判定をやり直し、行を押さえる |

## 9. 分け方と順番・戻し方

- 便1: DB の索引と受け口（backend/・migrations/・型の生成物・理由コードの文）。先に本番へ入れても今の画面は動く（配列のまま・項目が増えるだけ）。
- 便2: 画面（frontend/）。
- 戻し方: 便2は PR の取り消し。便1は PR の取り消しと、手動用の移行で索引を外す（データは消えない）。

## 10. 外部・過去事例の参照と我々への応用

- OWASP「CSV Injection」（https://owasp.org/www-community/attacks/CSV_Injection 2026-12-23 閲覧）: `=` `+` `-` `@` などで始まる欄は表計算で式として動き得るため、先頭に `'` を付けると説明している。応用: 書き出しで付け、往復で変わらないよう取り込みで対に外す。
- 社内の条件マスタの取り込み（`backend/app/routers/conditions.py:412`）: 下見と指紋の照合。応用: 同じ型を使う。
- 他社の在庫 CSV の数の扱いは、公式ページから本文を取れず確かめていない。置き換えは PO の決定によるもので、事例を根拠にしていない。

## 維持の仕組み

守り手: `.github/workflows/api-contract-check.yml`

- 重複は DB の一意の索引が常に断る。往復・誤り・会社の分離は新しい試験が PR のたびに確かめる。
- 状態の選択肢は正本から都度引くので、別の一覧の手入れは要らない。

## 12. 設計審査

同一AI（Opus）による自己審査。独立した第二者の審査ではない。

- 判定: APPROVE（2026-12-23）
- 根拠: 既存の表・権限・部品だけで成り立つ。一意の索引は本番0件・版16で作れる。表の CHECK（数は0以上・引当≦在庫・status 3種）を、追加・変更・取り込みの全部の道で先に判定する。K1〜K7 に検証方法がある。
- 直した点: 権限2つを1つの部品に渡すと「どちらか」になる問題、`'` で始まるメモが往復で変わる問題、確定時の判定のやり直しを設計に入れた。
- 未解決: なし。
