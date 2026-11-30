package jp.salesanchor.phonesecretary;

import android.content.Context;
import android.database.Cursor;
import android.provider.Telephony;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.List;

/**
 * recent_sms の本体（ADR-1094 便D）。受信SMS（content://sms/inbox）を直近N日分
 * 取り出し、3区分に分ける（design.md「3区分（通話の分類と同じ考え方・測れる
 * 形）」）。区分の判定はNumberKind（通話の分類と共通・新しい決め打ちは増やさ
 * ない）を使う。本文は認証コードらしき数字列を伏せてから返す（SmsRedactor）。
 * 電話番号そのものは返さない（マスク済みのみ）。
 *
 *   心当たりのある相手(known) … 差出人が連絡先にいる
 *   要確認(check)             … 連絡先に無い携帯番号（070/080/090）から届いた
 *   お知らせの可能性(notice)  … それ以外（英数字の差出人・0120等・短い番号）
 */
final class SmsRepository {

    private SmsRepository() {
    }

    static String buildRecentSmsJson(Context context, int days) throws Exception {
        long nowMillis = System.currentTimeMillis();
        long cutoffMillis = nowMillis - (long) days * 24L * 60L * 60L * 1000L;
        String salt = SecretFiles.getOrCreateSalt();

        List<JSONObject> known = new ArrayList<JSONObject>();
        List<JSONObject> check = new ArrayList<JSONObject>();
        List<JSONObject> notice = new ArrayList<JSONObject>();
        int redactedCount = 0;

        String[] projection = {
                Telephony.Sms._ID,
                Telephony.Sms.ADDRESS,
                Telephony.Sms.BODY,
                Telephony.Sms.DATE,
        };
        String selection = Telephony.Sms.DATE + ">=?";
        String[] selectionArgs = {String.valueOf(cutoffMillis)};

        Cursor cursor = context.getContentResolver().query(
                Telephony.Sms.Inbox.CONTENT_URI, projection, selection, selectionArgs,
                Telephony.Sms.DATE + " DESC");
        if (cursor != null) {
            try {
                int idIdx = cursor.getColumnIndex(Telephony.Sms._ID);
                int addressIdx = cursor.getColumnIndex(Telephony.Sms.ADDRESS);
                int bodyIdx = cursor.getColumnIndex(Telephony.Sms.BODY);
                int dateIdx = cursor.getColumnIndex(Telephony.Sms.DATE);
                while (cursor.moveToNext()) {
                    long nativeId = cursor.getLong(idIdx);
                    String rawAddress = cursor.getString(addressIdx);
                    String rawBody = cursor.getString(bodyIdx);
                    long date = cursor.getLong(dateIdx);

                    String normalized = PhoneNumberUtil.normalize(rawAddress);
                    String name = ContactNameResolver.resolveName(context, normalized, null);
                    String kind = NumberKind.classify(normalized);

                    SmsRedactor.Result redaction = SmsRedactor.redact(rawBody);
                    if (redaction.redacted) {
                        redactedCount++;
                    }

                    JSONObject item = new JSONObject();
                    item.put("id", SmsIdResolver.computeMessageId(nativeId, salt));
                    item.put("name", name == null ? JSONObject.NULL : name);
                    item.put("masked", PhoneNumberUtil.maskOrUnknown(normalized));
                    item.put("kind", kind);
                    item.put("at", CallLogRepository.formatIso8601(date));
                    item.put("body_masked", redaction.text);
                    item.put("redacted", redaction.redacted);

                    if (name != null) {
                        known.add(item);
                    } else if (NumberKind.MOBILE.equals(kind)) {
                        check.add(item);
                    } else {
                        notice.add(item);
                    }
                }
            } finally {
                cursor.close();
            }
        }

        int total = known.size() + check.size() + notice.size();

        JSONObject root = new JSONObject();
        root.put("window_days", days);
        root.put("generated_at", CallLogRepository.formatIso8601(nowMillis));
        root.put("known", toJsonArray(known));
        root.put("check", toJsonArray(check));
        root.put("notice", toJsonArray(notice));
        root.put("total", total);
        root.put("redacted_count", redactedCount);
        root.put("text", buildSummaryText(days, known.size(), check.size(), notice.size(), total, redactedCount));
        return root.toString();
    }

    /**
     * 便D追記（design.md「答えの作り方を端末側に寄せる」）: 人向けの日本語
     * 1〜数行。受付の汎用の経路（tool_generic）はこの text があればそのまま
     * 答えにするため、件数を省略しない（missed_callsの「伝え方」と同じ方針）。
     * 本文・番号は一切含めない（件数とidの使い方の案内のみ）。
     */
    private static String buildSummaryText(
            int days, int knownCount, int checkCount, int noticeCount, int total, int redactedCount) {
        StringBuilder sb = new StringBuilder();
        sb.append("直近").append(days).append("日の受信SMS: 合計").append(total).append("件\n");
        sb.append("内訳 → 心当たりのある相手 ").append(knownCount).append("件 / 要確認 ")
                .append(checkCount).append("件 / お知らせの可能性 ").append(noticeCount).append("件\n");
        if (redactedCount > 0) {
            sb.append("うち").append(redactedCount)
                    .append("件は認証コードらしき数字を伏せています（金額・日付が伏せられていることもあります）。\n");
        }
        sb.append("全文が必要なら read_sms_full、返信するなら send_sms に、"
                + "各通の id を渡してください（番号は扱いません）。");
        return sb.toString();
    }

    private static JSONArray toJsonArray(List<JSONObject> items) {
        JSONArray array = new JSONArray();
        for (JSONObject item : items) {
            array.put(item);
        }
        return array;
    }
}
