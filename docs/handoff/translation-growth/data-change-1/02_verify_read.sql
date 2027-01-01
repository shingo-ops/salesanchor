SELECT 'TOTAL' AS k, count(*)::text AS v FROM ai_ro.public__permissions
UNION ALL SELECT 'NEW', string_agg(key || '|' || resource || '|' || action || '|' || category || '|' || description, ' ; ' ORDER BY key) FROM ai_ro.public__permissions WHERE resource = 'translation'
UNION ALL SELECT 'NEW_COUNT', count(*)::text FROM ai_ro.public__permissions WHERE resource = 'translation';
