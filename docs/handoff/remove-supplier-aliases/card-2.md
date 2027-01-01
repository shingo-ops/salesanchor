# 手順書: 便2 使われていない表 supplier_aliases を消す

- 設計: `docs/handoff/remove-supplier-aliases/design.md`・`docs/adr/ADR-1103-retire-supplier-aliases.md`
- PO 承認: 2027-01-01「1,DBも整備」。合流と本番への適用は、あとで PO 本人の番号つき GO を得てから設計担当が行う。
- 実装役は PR の作成・マージ・本番に触らない。別の担当を起動しない。

## 3. 新しい migration

新規 `migrations/20270102_190000_drop_supplier_aliases.sql` を作る。見本は `migrations/20261013_180000_drop_extraction_shadow_tables.sql`。冒頭の説明に書くこと:

- 目的: 使われていない仕入元別の呼び名の表を消す。読む処理は便1（PR #6118）で外し、2027-01-02 に本番反映済み。
- 設計の場所と ADR-1103。PO 決定 2027-01-01。
- 不可逆。適用には PO 本人の GO #番号 が必要（ADR-136、ADR-1003 の例外）。
- 事前確認（2027-01-01 の本番の読み取り）: 行数0、外から参照する外部キー0、trigger 1つ、依存は ai_ro と ai_cloud のビューだけ。
- ビューは `scripts/run_all_migrations.sh` の先頭で外れ、最後に作り直される。
- 変えた SQL だけを流す CI では先頭の手順が流れないので、この表のビュー2つをここでも先に外す。本番では何もしない。
- 作成の 057 は migrate_inventory_sprint1.py が、索引の 068 は migrate_inventory_sprint5_to_7.py が流す。
- この2本の台本は scripts/run_all_migrations.sh の一覧にある。
- 実行済みの記録があれば、ふだんの反映（record）では流れない。
- 全件の流し直し（full）では表が作り直され、末尾のこの手順でまた消える。
- full が途中で失敗すると、空の表が残ることがある。full を最後まで流し直せば消える。
- 冪等。CASCADE は使わない。

## 4. 中身と登録

SQL の中身は次の4文だけ。この順番を守る。

```sql
DROP VIEW IF EXISTS ai_cloud.public__supplier_aliases;
DROP VIEW IF EXISTS ai_ro.public__supplier_aliases;
DROP TABLE IF EXISTS public.supplier_aliases;
DROP FUNCTION IF EXISTS public.set_updated_at_supplier_aliases();
```

- `scripts/run_all_migrations.sh`: `run_` の並びの末尾、「# 実行済みの記録の集計」の行より上に、説明1行と `run_sql` 1行を足す。ほかの行は変えない。
- `migrations/20261024_100300_create_ai_cloud_views.sql`: supplier_aliases の3行（239〜241行目あたり）を消す。冒頭の説明の行数（今は 1215）を3引いた数に直す。
- `backend/tests/ops/test_ai_cloud_views.py`: `n0 ==` の数を同じ数に直す。
- `scripts/migration-guard/reference-allowlist.tsv`: 同じ SQL の行の sha256 を、直した後の中身で計算し直す。その行の最後の列の末尾に「 / remove-supplier-aliases card-2（分類3行削除）」を足す。前例は `70f1772e9`。

## 5. 表の一覧

- `scripts/migration-guard/protected-tables.txt`: supplier_aliases の行を消す。経緯の末尾に「ADR-1103 で supplier_aliases を外した（29 表）。」を足す。数は実際に数えて合わせる。
- `scripts/tests/test_migration_value_writes.py`: `test_protected_tables_include_the_four_added_masters` の組から supplier_aliases を外す。名前を `test_protected_tables_include_the_three_added_masters` に変える。
- `.github/workflows/migration-guard.yml`: `PUBLIC_TABLES` から supplier_aliases の1語だけを外す。
- `backend/tests/test_inventory_sprint1_migrations.py`: 冒頭の説明に次の1文を足す。試験の中身は変えない。「supplier_aliases は ADR-1103 で消した。ここは 057 単独の試験で、今の表がある保証ではない」

## 6. 説明の直しとカード

- `backend/requirements-dev.txt` 14行目: 「alias_text が PDF に含まれる」を「標準名が PDF に含まれる」に直す。版の指定は変えない。
- `frontend/scripts/check-uncalled-api.js` 22行目: 「上の赤と緑を確かめる」を「上の赤（1〜3）と緑を確かめる」に直す。
- `docs/handoff/remove-supplier-aliases/design.md` のリスクに次を1行足す（表ならその形に合わせる）: 「check:uncalled-api は、API の {id} を画面のどんな語とも合うと数える。/things/export を呼ぶだけで /things/{id} も呼ばれた扱いになる」
- `docs/handoff/remove-supplier-aliases/card-2.md`（新規）: この依頼の3〜7の中身を、手順書として見出しつきで書き写す。
- 触らない物: 057・058・065・068 の migration、`scripts/migrate_inventory_sprint1.py`、`docs/handoff/cloud-case-ai/stage1-column-class.tsv`、権限 `central.aliases.edit`。

## 7. 確かめと送信

- `python3 scripts/check-migration-value-writes.py repo`
- `python3 scripts/tests/test_migration_value_writes.py`
- `bash -n scripts/run_all_migrations.sh`
- `git grep -n supplier_aliases` で残りを見て、触らない物と説明だけであることを確かめる。
- 本物の PostgreSQL が要る試験は CI に任せる。
- git は1命令ずつ。文はファイルに書いて `git commit -F`。末尾に `Co-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>`
- `git diff origin/main --stat` を見て、12ファイルと card-2.md と台帳だけであることを確かめる。
- `git push -u origin release/drop-supplier-aliases` を単独で。force push はしない。push 前の点検で止まったら、その文をそのまま貼って BLOCKED。
- 最後に、上の結果の行と `git log -3 --stat` を貼り、最後の行に DONE・BLOCKED:・NEEDS_DECISION: のどれかを書く。
