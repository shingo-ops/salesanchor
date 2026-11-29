package jp.salesanchor.phonesecretary;

import android.content.Context;
import android.content.SharedPreferences;

/**
 * 番号ごとの札（important/noise）の保存。キーは "label:<正規化番号>"。clearなら削除する。
 */
final class LabelStore {

    private static final String PREFS_NAME = "sa_phone_secretary_labels";
    private static final String KEY_PREFIX = "label:";

    private LabelStore() {
    }

    static String getLabel(Context context, String normalizedNumber) {
        return prefs(context).getString(KEY_PREFIX + normalizedNumber, null);
    }

    static void setLabel(Context context, String normalizedNumber, String label) {
        SharedPreferences.Editor editor = prefs(context).edit();
        String key = KEY_PREFIX + normalizedNumber;
        if ("clear".equals(label)) {
            editor.remove(key);
        } else {
            editor.putString(key, label);
        }
        editor.apply();
    }

    private static SharedPreferences prefs(Context context) {
        return context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE);
    }
}
