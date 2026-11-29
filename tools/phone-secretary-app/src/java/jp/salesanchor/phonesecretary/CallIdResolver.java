package jp.salesanchor.phonesecretary;

import android.content.Context;
import android.database.Cursor;
import android.provider.CallLog;

import java.util.HashSet;
import java.util.Set;

/**
 * /callback・/label が受け取るidから正規化済み番号を特定する。idは「正規化済み番号＋
 * 端末固有のソルト」から作る一方向のハッシュで、番号自体はどこにも保存していないため、
 * 直近90日の不在着信＋発信履歴を再度走査して同じidになる番号を探す。
 */
final class CallIdResolver {

    private static final long WINDOW_MILLIS = 90L * 24L * 60L * 60L * 1000L;

    private CallIdResolver() {
    }

    /** 見つからなければnull。 */
    static ResolvedNumber resolveNumberById(Context context, String id, String salt) {
        long cutoffMillis = System.currentTimeMillis() - WINDOW_MILLIS;
        String[] projection = {
                CallLog.Calls.NUMBER,
                CallLog.Calls.CACHED_NAME,
                CallLog.Calls.TYPE,
                CallLog.Calls.DATE,
        };
        String selection = "(" + CallLog.Calls.TYPE + "=? OR " + CallLog.Calls.TYPE + "=?) AND "
                + CallLog.Calls.DATE + ">=?";
        String[] selectionArgs = {
                String.valueOf(CallLog.Calls.MISSED_TYPE),
                String.valueOf(CallLog.Calls.OUTGOING_TYPE),
                String.valueOf(cutoffMillis),
        };

        Cursor cursor = context.getContentResolver().query(
                CallLog.Calls.CONTENT_URI, projection, selection, selectionArgs,
                CallLog.Calls.DATE + " DESC");
        if (cursor == null) {
            return null;
        }
        try {
            int numberIdx = cursor.getColumnIndex(CallLog.Calls.NUMBER);
            int nameIdx = cursor.getColumnIndex(CallLog.Calls.CACHED_NAME);
            Set<String> seen = new HashSet<String>();
            while (cursor.moveToNext()) {
                String rawNumber = cursor.getString(numberIdx);
                String normalized = PhoneNumberUtil.normalize(rawNumber);
                if (!seen.add(normalized)) {
                    continue;
                }
                String candidateId = IdCodec.computeId(normalized, salt);
                if (candidateId.equals(id)) {
                    String cachedName = cursor.getString(nameIdx);
                    return new ResolvedNumber(normalized, cachedName);
                }
            }
        } finally {
            cursor.close();
        }
        return null;
    }

    static final class ResolvedNumber {
        final String normalizedNumber;
        final String cachedName;

        ResolvedNumber(String normalizedNumber, String cachedName) {
            this.normalizedNumber = normalizedNumber;
            this.cachedName = cachedName;
        }
    }
}
