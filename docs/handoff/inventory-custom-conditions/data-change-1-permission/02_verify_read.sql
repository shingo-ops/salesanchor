SELECT 'KEY_ROWS' AS k, count(*)::text AS v
FROM ai_ro.public__permissions
WHERE key = 'inventory.settings.manage'
UNION ALL
SELECT 'KEY_DETAIL', COALESCE(string_agg(key || '|' || resource || '|' || action || '|' || category || '|' || description, ' ; ' ORDER BY key), '')
FROM ai_ro.public__permissions
WHERE key = 'inventory.settings.manage';
