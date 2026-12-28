"""在庫表の一覧で混ぜる、在庫の出どころと自社の行（own-inventory-in-list）。

出どころは2つ: A_own（自社在庫。正本は各社の own_inventory）と B_feed（仕入元の在庫）。
配信行の定義は tcg_distribution_svc のまま変えず、合わせるのは一覧の問い合わせの中だけ。
GAS 出力・閲覧ページはこのモジュールを使わない（他社・社外に自社在庫を出さないため）。
"""
from __future__ import annotations

from app.services.tcg_distribution_svc import OFFER_TYPE_TO_STATUS

SOURCE_KIND_OWN = "A_own"
SOURCE_KIND_FEED = "B_feed"
OWN_SUPPLIER_TOKEN = "own"


def own_inventory_rows_select() -> str:
    """自社の行の SELECT。列の名前・順番・型は配信行の最終 SELECT に揃え、末尾に source_kind と own_inventory_id を足す。

    出すのは status='active' で利用可能数が1以上の行だけ。bind は :own_tenant_id。
    own_inventory はスキーマ名を付けない（search_path が会社の部屋を指す）。
    source_kind は列を読まず定数を出す（切替が移行より先に来る間も 500 にしないため。値は CHECK で1つに決まる）。
    """
    status_in_stock = OFFER_TYPE_TO_STATUS["in_stock"]
    return f"""SELECT
            ''::text                                                 AS posted_at,
            COALESCE(p.mark, '')                                     AS mark,
            COALESCE(p.name, '')                                     AS japanese_title,
            COALESCE(p.name_en, '')                                  AS english_title,
            oi.condition                                             AS condition,
            COALESCE(ROUND(oi.unit_price)::bigint::text, '')         AS unit_price,
            oi.available_qty::text                                   AS quantity,
            COALESCE(oi.note_ja, '')                                 AS note_ja,
            '{status_in_stock}'::text                                AS status,
            COALESCE(p.release_date::text, '')                       AS release_date,
            COALESCE(ser.name_ja, '')                                AS series,
            ''::text                                                 AS provider,
            COALESCE((
                SELECT string_agg(psk.keyword, ' | ' ORDER BY psk.position, psk.id)
                FROM public.product_search_keywords psk
                WHERE psk.product_id = p.id
            ), '')                                                   AS search_keywords,
            ''::text                                                 AS ship_ja,
            NULL::timestamptz                                        AS posted_ts,
            CONCAT('own-', oi.id)                                    AS row_key,
            oi.product_id                                            AS product_id,
            NULL::integer                                            AS supplier_id,
            ''::text                                                 AS unit_canonical,
            oi.unit_price                                            AS price_num,
            oi.available_qty::numeric                                AS qty_num,
            1                                                        AS merged_count,
            oi.id::bigint                                            AS sort_ord,
            ARRAY[]::text[]                                          AS extraction_item_ids,
            '{SOURCE_KIND_OWN}'::text                                AS source_kind,
            oi.id                                                    AS own_inventory_id
        FROM own_inventory oi
        JOIN public.products p ON p.id = oi.product_id
        LEFT JOIN public.type_master ser ON ser.id = p.work_id
        WHERE oi.tenant_id = :own_tenant_id AND oi.status = 'active' AND oi.available_qty > 0"""
