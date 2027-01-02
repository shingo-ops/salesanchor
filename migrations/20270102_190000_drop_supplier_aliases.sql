-- 目的: 使われていない仕入元別の呼び名の表（public.supplier_aliases）を消す。
--   読む処理は便1（PR #6118）で外し、2027-01-02 に本番反映済み。
--
-- 設計: docs/handoff/remove-supplier-aliases/design.md（便2） / docs/adr/ADR-1103-retire-supplier-aliases.md
-- PO 決定: 2027-01-01（しんごさん）
--
-- 不可逆。適用には PO 本人の GO #番号 が必要（ADR-136、ADR-1003 の例外）。
--
-- 事前確認（2027-01-01 の本番の読み取り）:
--   - 行数 0。
--   - この表を外から参照する外部キー 0 件。
--   - trigger 1 つ。
--   - 依存は ai_ro と ai_cloud のビューだけ。
--
-- ビューは scripts/run_all_migrations.sh の先頭で外れ、最後に作り直される。
-- 変えた SQL だけを流す CI では先頭の手順が流れない。そのため、この表のビュー2つをここでも先に外す。
-- 本番では先頭で外れているので、ビューを外す2文は何もしない。
-- 作成の 057 は migrate_inventory_sprint1.py が、索引の 068 は migrate_inventory_sprint5_to_7.py が流す。
-- この2本の台本は scripts/run_all_migrations.sh の一覧にある。
-- 実行済みの記録があれば、ふだんの反映（record）では流れない。
-- 全件の流し直し（full）では表が作り直され、末尾のこの手順でまた消える。
--
-- 冪等: IF EXISTS を使用。CASCADE は使わない（想定外の連鎖削除を防ぐ）。
-- 順序: ビュー -> 表（trigger も一緒に消える） -> 更新日時の関数。

DROP VIEW IF EXISTS ai_cloud.public__supplier_aliases;
DROP VIEW IF EXISTS ai_ro.public__supplier_aliases;
DROP TABLE IF EXISTS public.supplier_aliases;
DROP FUNCTION IF EXISTS public.set_updated_at_supplier_aliases();
