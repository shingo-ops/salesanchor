---
mode: handoff
---

# カード 便2-API の追加その3 — 試験の準備を1回にまとめて、全部の試験を速くする

- 枝: `release/invoice-order-link-bin2-api`（今ある直しの上に重ねる。新しい枝は作らない）
- 設計（先に読む）: `docs/handoff/invoice-order-link/design.md` の §5（K7 の50回）
- 目的: この枝の新しい試験が、全部の試験の時間を約690秒から約860秒に増やした。遅い機械では20分の上限で打ち切られる。確かめの中身を減らさずに、準備の時間だけを減らす。
- 状態: PO 実装承認済み（2026-12-28 チャット「1,今までの内容はすべて合意する、」と完走の指示。同じ便の合格のための直し）
- 担当: クラウドの Sonnet（実装）。Opus は審査・マージ。実装役は push で終わる。

読んだ節（docs/handoff/design-partner-card-ops/guards/）: 00-common.md・02-db.md・04-worktree.md・10-executor.md。
照合結果: 命令は cd で始める・1手順の命令は1つずつ流す・push は -u を付ける。どれもこのカードに入れた。

受領確認: END OF CARD まで読んだ後、返事の1行目に「カード 便2-API の追加その3を受領」と書く。

「作業場所」は、依頼文の手順で作った場所のフルパスに置き換える。

## 1. 直してよいファイル（これ以外は触らない）

| ファイル | すること |
|---|---|
| `backend/tests/test_tcg_work_matching_integration.py` | `pg` の中身を、DB を作る部分と、試験ごとの差し替えに分ける（§2-1） |
| `backend/tests/test_line_analysis_v102_pg.py` | `v102` を同じように分ける（§2-1） |
| `backend/tests/test_inventory_distribution_rows_pg.py` | `ids` の中身を関数にする（§2-1） |
| `backend/tests/test_item_candidates_pg.py` | `world` をひな形からの複製にする（§2-2）。§3 の試験 |
| `backend/tests/test_archives_pg.py`・`test_item_sources_pg.py`・`test_order_sales_pg.py`・`test_order_flow_pg.py`・`test_paypal_invoice_flow_pg.py` | 準備の部品の import だけ。`test_order_flow_pg.py` は §2-3 も |
| `backend/tests/test_shared_db_cleanup_lock_guard.py` | 登録が要ると出た時だけ、その行 |
| `backend/app/services/order_flow.py` | `void_invoice_row` の説明文だけ（§2-4） |
| `backend/app/routers/order_financials.py` | 先頭の説明文の「権限・テナント」だけ（§2-4） |
| `docs/handoff/invoice-order-link/report-bin2-api-t.md`（新規） | §6 の報告 |

CI の設定と上限の時間は変えない。

## 2. 変更

### 2-1. 今の準備を2つに分ける（今ある約60の試験ファイルの動きは変えない）

- `pg`・`v102`・`ids` を、それぞれ「DB に書く部分の関数」と「その試験の間だけの差し替え（monkeypatch）の関数」に分ける。
- 今の `pg`・`v102`・`ids` の部品は、分けた関数を今と同じ順に呼ぶだけにする。名前・返す値・範囲（試験1本ごと）・終わりに DB を消すこと・始める前の3つの assert は変えない。

### 2-2. `world` をひな形からの複製にする

1. ひな形の部品を、範囲 `module` で新しく作る。中身は、今の `pg` → `v102` → `ids` → `world` と同じ順で、同じ関数を使って1つの使い捨て DB を準備する。`module` の範囲では `monkeypatch` の部品を使えないので、`pytest.MonkeyPatch.context()` を使う。準備が終わったら差し替えは元に戻す。
2. ひな形への接続は、準備が終わったら全部閉じる。複製の間、元の DB への接続が1つでもあると PostgreSQL は断る（公式の説明 https://www.postgresql.org/docs/16/manage-ag-templatedbs.html ）。
3. `world` は試験1本ごとに、別の名前で `CREATE DATABASE` に `TEMPLATE` を付けて複製する。その試験の間だけの差し替えを付け、今と同じ形の値（`pg`・`ids`・`company`・`contact`）を返す。終わったら、複製した DB を今と同じ形で消す。
4. ひな形も、`module` の終わりに同じ形で消す。準備の途中で失敗した時も消す。
5. DB 単位の許可と設定（`GRANT … ON DATABASE`、`ALTER DATABASE … SET`）は複製されない。準備の中で使っていれば、複製した DB にも同じ物を付ける。使っているかを読んで報告に書く。
6. 複製の方式（`STRATEGY`）は既定のままにする。
7. 接続先の3つの assert は、ひな形を作る前にも必ず通す。

### 2-3. くり返しの試験の下ごしらえ（§2-2 の後に測って、§4 の目標に届かない時だけ）

- `test_f_last_one_goes_to_exactly_one_of_two` と `test_f_two_products_in_reverse_order_do_not_deadlock` は、下書き2件を1件ずつ別の接続の土台で作っている。1周の2件を、1つの `run` でまとめて作ってよい。
- 変えない物: 50回と20回の回数、2件の発行を同時に送ること、2つの送信が別々の DB 接続を使うこと、1周ごとの確かめ。

### 2-4. 古い説明文

- `void_invoice_row`: 「PayPal 側の取り下げは B で足す」は古い。今どこで取り下げているかをコードで確かめ、その事実に直す。
- `order_financials.py` の「権限・テナント」: 今の受け口が実際に求めている権限（`orders.view_cost` を含む）に合わせる。
- どちらも動きは変えない。

## 3. 試験

- (a) `world` を使う試験を2本置く。1本目が在庫の行を足し、2本目ではその行が見えない。順番を入れ替えても通る形にするため、2本とも「始めは0件」を確かめてから1件足す。
- (b) 複製した DB の表の数と、守り（RLS）が付いた表の数が、ひな形と同じ。会社の部屋 2社分の両方で数える。
- (c) 今ある試験は、名前も数も確かめの中身も減らさない。

## 4. 目標（同じ機械で、直す前と後を続けて測る）

対象の6ファイル: `test_item_candidates_pg.py`・`test_item_sources_pg.py`・`test_archives_pg.py`・`test_order_flow_pg.py`・`test_order_sales_pg.py`・`test_paypal_invoice_flow_pg.py`。

| 基準 | 検証方法 |
|---|---|
| 6ファイルの合計の秒数が、直す前の半分以下 | 手順1と手順4の pytest の最後の行 |
| 6ファイルの合格数が、直す前の数＋足した試験の数。失敗0・skip の数は同じ | 同上 |
| 終わった後に使い捨て DB が1つも残っていない | DB の一覧で名前の頭 `tcg_work_test_` を数えて0 |
| `pg`・`v102`・`ids` を使うほかの試験が全部合格 | 手順5 |

半分以下に届かない時は、§2-3 まで行った上で、残りの時間の内訳を付けて `NEEDS_DECISION:` で止まる。回数や確かめを減らして届かせない。

## 5. 手順

1. 直す前に、6ファイルを1つの pytest で並列なしで流し、`--durations=40` を付けて秒数を控える。`world` の setup 1本の秒数も控える。
2. §3 の試験を書く。
3. §2-1 と §2-2 を直す。ruff と、`test_shared_db_cleanup_lock_guard.py` を流す。
4. 手順1と同じ命令で測り直す。目標に届かない時だけ §2-3 を行い、もう一度測る。
5. §2-4 を直す。`pg`・`v102`・`ids` を import しているほかの試験ファイルを全部流す。commit して push する。
6. `backend/tests` の全部を、`PATH=/tmp/venv312/bin:$PATH` を付けて流す。10分を超えるので裏で流し、記録のファイルを読む。落ちた物があれば名前と理由を報告に書く。
7. 報告を書いて commit し、push する。

## 6. 報告（`docs/handoff/invoice-order-link/report-bin2-api-t.md`）

直す前と後の秒数の表（6ファイルの合計・setup 1本・くり返しの3本・全部の試験）、合格・失敗・skip の数、DB 単位の許可と設定の有無、残った使い捨て DB の数、確かめていないこと。返事の最後の行は `DONE`・`BLOCKED:`・`NEEDS_DECISION:` のどれか。

## 7. 停止条件

- 表に無いファイルの変更が要る、今の試験の意味を変えないと通らない、設計と実物が食い違う: `NEEDS_DECISION:` で止まる。
- 命令が見張りに止められた: 別の書き方で通さず、止められた命令と文を書いて `BLOCKED:` で止まる。
- 本番・本番の DB には触らない。PR は作らない。

END OF CARD
