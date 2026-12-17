SELECT 'ROWS' AS k, count(*)::text AS v
FROM ai_ro.public__user_inventory_filters
UNION ALL
SELECT 'ENABLED_ROWS', count(*)::text
FROM ai_ro.public__user_inventory_filters
WHERE enabled = true;
