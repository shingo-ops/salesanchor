package jp.salesanchor.phonesecretary;

import android.content.Context;
import android.database.Cursor;
import android.provider.CallLog;

import org.json.JSONArray;
import org.json.JSONObject;

import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.Calendar;
import java.util.Collections;
import java.util.Comparator;
import java.util.Date;
import java.util.HashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.TimeZone;

/**
 * /missed の本体。CallLog.Calls の不在着信を番号ごとに集計し、既知(known)/要確認
 * (check)/広告の可能性が高い(ad_likely)/雑音(noise)の4分類に振り分ける。電話番号は
 * 返却JSONに一切含めない（idとマスク済み表記のみ）。
 *
 * 分類は「表示期間（既定7日、呼び出し元の days）」ではなく、常に直近
 * {@link #CLASSIFY_LOOKBACK_DAYS} 日（90日）の全履歴で行う。表示期間内に1回しか
 * 無い番号でも、90日通算では常連（例: 65回）ということがあるため、表示期間だけの
 * 回数で「要確認」と誤判定しないようにする。
 *   - total90: 90日間の不在着信回数
 *   - windowCount: 表示期間（days）内の回数
 * 表示するのは windowCount >= 1 の番号だけ。分類（known/check/ad_likely/noise の
 * 振り分け）は total90 で行い、応答の count は windowCount のまま、total_90d に
 * total90 を別途入れる。
 */
final class CallLogRepository {

    static final int CLASSIFY_LOOKBACK_DAYS = 90;

    private static final TimeZone JST = TimeZone.getTimeZone("Asia/Tokyo");

    private CallLogRepository() {
    }

    static String buildMissedSummaryJson(Context context, int days) throws Exception {
        long nowMillis = System.currentTimeMillis();
        long windowCutoffMillis = nowMillis - (long) days * 24L * 60L * 60L * 1000L;

        Map<String, Integer> dailyCounts = new HashMap<String, Integer>();
        Map<String, Aggregate> aggregates = collectAggregates(context, days, nowMillis, dailyCounts);
        resolveNames(context, aggregates);

        List<Aggregate> known = new ArrayList<Aggregate>();
        List<Aggregate> check = new ArrayList<Aggregate>();
        List<Aggregate> adLikely = new ArrayList<Aggregate>();
        long noiseCalls = 0;
        int noiseNumbers = 0;

        for (Aggregate agg : aggregates.values()) {
            if (agg.windowCount == 0) {
                // 表示期間内に1回も無い番号は表示しない（90日通算だけの番号を
                // 出してしまわないため）。
                continue;
            }
            agg.label = LabelStore.getLabel(context, agg.normalizedNumber);
            if (agg.name != null || "important".equals(agg.label)) {
                known.add(agg);
            } else if ("noise".equals(agg.label) || agg.total90 >= 2) {
                noiseCalls += agg.windowCount;
                noiseNumbers++;
            } else {
                // ここに来るのは total90 == 1（90日で初めての番号）のみ。
                agg.kind = NumberKind.classify(agg.normalizedNumber);
                if (NumberKind.isAdLikely(agg.kind)) {
                    adLikely.add(agg);
                } else {
                    check.add(agg);
                }
            }
        }

        Collections.sort(known, LAST_AT_DESC);
        Collections.sort(check, LAST_AT_DESC);
        Collections.sort(adLikely, LAST_AT_DESC);

        String salt = SecretFiles.getOrCreateSalt();

        JSONObject root = new JSONObject();
        root.put("window_days", days);
        root.put("generated_at", formatIso8601(System.currentTimeMillis()));

        JSONArray knownJson = new JSONArray();
        for (Aggregate agg : known) {
            JSONObject item = new JSONObject();
            item.put("id", IdCodec.computeId(agg.normalizedNumber, salt));
            item.put("name", agg.name);
            item.put("count", agg.windowCount);
            item.put("last_at", formatIso8601(agg.lastAtMillis));
            item.put("label", agg.label == null ? JSONObject.NULL : agg.label);
            item.put("total_90d", agg.total90);
            knownJson.put(item);
        }
        root.put("known", knownJson);

        JSONArray checkJson = new JSONArray();
        for (Aggregate agg : check) {
            checkJson.put(buildCheckLikeItem(agg, salt));
        }
        root.put("check", checkJson);

        JSONArray adLikelyJson = new JSONArray();
        for (Aggregate agg : adLikely) {
            adLikelyJson.put(buildCheckLikeItem(agg, salt));
        }
        root.put("ad_likely", adLikelyJson);

        JSONObject noiseJson = new JSONObject();
        noiseJson.put("calls", noiseCalls);
        noiseJson.put("numbers", noiseNumbers);
        root.put("noise", noiseJson);

        long totalCalls = 0;
        for (Integer c : dailyCounts.values()) {
            totalCalls += c;
        }
        root.put("total_calls", totalCalls);

        JSONArray byDayJson = new JSONArray();
        for (String dateKey : buildDayKeys(nowMillis, windowCutoffMillis, days)) {
            Integer c = dailyCounts.get(dateKey);
            JSONObject dayItem = new JSONObject();
            dayItem.put("date", dateKey);
            dayItem.put("calls", c == null ? 0 : c.intValue());
            byDayJson.put(dayItem);
        }
        root.put("by_day", byDayJson);

        return root.toString();
    }

    /**
     * 表示期間に含まれる、端末のローカル日付（JST）をすべて列挙する。今日から
     * windowCutoffMillis が指す日まで、新しい日が先頭になる順で並べる（通話の
     * 時刻しだいで window_days 件より1件多くなることがある。例えばカットオフが
     * 日付の途中にあるとき、その日の一部も表示期間に入るため）。
     */
    private static List<String> buildDayKeys(long nowMillis, long windowCutoffMillis, int days) {
        List<String> dayKeys = new ArrayList<String>();
        String oldestDateKey = localDateJst(windowCutoffMillis);

        Calendar cal = Calendar.getInstance(JST);
        cal.setTimeInMillis(nowMillis);
        cal.set(Calendar.HOUR_OF_DAY, 0);
        cal.set(Calendar.MINUTE, 0);
        cal.set(Calendar.SECOND, 0);
        cal.set(Calendar.MILLISECOND, 0);

        // 安全弁：想定外の無限ループを避ける（通常は days または days+1 件になる）。
        int maxEntries = days + 2;
        while (dayKeys.size() < maxEntries) {
            String dateKey = localDateJst(cal.getTimeInMillis());
            dayKeys.add(dateKey);
            if (dateKey.equals(oldestDateKey)) {
                break;
            }
            cal.add(Calendar.DAY_OF_MONTH, -1);
        }
        return dayKeys;
    }

    private static String localDateJst(long millis) {
        SimpleDateFormat sdf = new SimpleDateFormat("yyyy-MM-dd", Locale.JAPAN);
        sdf.setTimeZone(JST);
        return sdf.format(new Date(millis));
    }

    /** check / ad_likely は id/name/count/last_at/label/masked/kind/total_90d の同じ形。 */
    private static JSONObject buildCheckLikeItem(Aggregate agg, String salt) throws Exception {
        JSONObject item = new JSONObject();
        item.put("id", IdCodec.computeId(agg.normalizedNumber, salt));
        item.put("name", JSONObject.NULL);
        item.put("count", agg.windowCount);
        item.put("last_at", formatIso8601(agg.lastAtMillis));
        item.put("label", agg.label == null ? JSONObject.NULL : agg.label);
        item.put("masked", PhoneNumberUtil.maskOrUnknown(agg.normalizedNumber));
        item.put("kind", agg.kind);
        item.put("total_90d", agg.total90);
        return item;
    }

    private static Map<String, Aggregate> collectAggregates(
            Context context, int days, long nowMillis, Map<String, Integer> dailyCountsOut) {
        Map<String, Aggregate> aggregates = new HashMap<String, Aggregate>();
        // 分類用のDB取得は常に90日。表示期間(days)はDB取得後にメモリ上で絞る
        // （total90とwindowCountを両方数えるため、1回の取得で済ませる）。
        long classifyCutoffMillis = nowMillis - (long) CLASSIFY_LOOKBACK_DAYS * 24L * 60L * 60L * 1000L;
        long windowCutoffMillis = nowMillis - (long) days * 24L * 60L * 60L * 1000L;

        String[] projection = {
                CallLog.Calls.NUMBER,
                CallLog.Calls.CACHED_NAME,
                CallLog.Calls.DATE,
        };
        String selection = CallLog.Calls.TYPE + "=? AND " + CallLog.Calls.DATE + ">=?";
        String[] selectionArgs = {
                String.valueOf(CallLog.Calls.MISSED_TYPE),
                String.valueOf(classifyCutoffMillis),
        };

        Cursor cursor = context.getContentResolver().query(
                CallLog.Calls.CONTENT_URI, projection, selection, selectionArgs,
                CallLog.Calls.DATE + " DESC");
        if (cursor == null) {
            return aggregates;
        }
        try {
            int numberIdx = cursor.getColumnIndex(CallLog.Calls.NUMBER);
            int nameIdx = cursor.getColumnIndex(CallLog.Calls.CACHED_NAME);
            int dateIdx = cursor.getColumnIndex(CallLog.Calls.DATE);
            while (cursor.moveToNext()) {
                String rawNumber = cursor.getString(numberIdx);
                String cachedName = cursor.getString(nameIdx);
                long date = cursor.getLong(dateIdx);

                String normalized = PhoneNumberUtil.normalize(rawNumber);

                Aggregate agg = aggregates.get(normalized);
                if (agg == null) {
                    agg = new Aggregate(normalized);
                    aggregates.put(normalized, agg);
                }
                agg.total90++;
                if (date >= windowCutoffMillis) {
                    agg.windowCount++;
                    String dayKey = localDateJst(date);
                    Integer prevCount = dailyCountsOut.get(dayKey);
                    dailyCountsOut.put(dayKey, prevCount == null ? 1 : prevCount + 1);
                }
                if (agg.lastAtMillis == 0) {
                    // DATE DESC で並んでいるため、同じ番号で最初に出てくる行が最新。
                    agg.lastAtMillis = date;
                }
                if (agg.name == null && cachedName != null && cachedName.trim().length() > 0) {
                    agg.name = cachedName.trim();
                }
            }
        } finally {
            cursor.close();
        }
        return aggregates;
    }

    private static void resolveNames(Context context, Map<String, Aggregate> aggregates) {
        for (Aggregate agg : aggregates.values()) {
            if (agg.name == null) {
                agg.name = ContactNameResolver.resolveName(context, agg.normalizedNumber, null);
            }
        }
    }

    private static final Comparator<Aggregate> LAST_AT_DESC = new Comparator<Aggregate>() {
        @Override
        public int compare(Aggregate a, Aggregate b) {
            long diff = b.lastAtMillis - a.lastAtMillis;
            if (diff > 0) {
                return 1;
            }
            if (diff < 0) {
                return -1;
            }
            return 0;
        }
    };

    static String formatIso8601(long millis) {
        SimpleDateFormat sdf = new SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ssZ", Locale.JAPAN);
        String formatted = sdf.format(new Date(millis));
        return formatted.substring(0, formatted.length() - 2) + ":" + formatted.substring(formatted.length() - 2);
    }

    private static final class Aggregate {
        final String normalizedNumber;
        String name;
        int total90;
        int windowCount;
        long lastAtMillis;
        String label;
        String kind;

        Aggregate(String normalizedNumber) {
            this.normalizedNumber = normalizedNumber;
        }
    }
}
