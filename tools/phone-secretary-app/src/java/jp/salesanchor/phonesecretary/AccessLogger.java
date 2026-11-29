package jp.salesanchor.phonesecretary;

import android.util.Log;

import java.io.File;
import java.io.FileOutputStream;
import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.Locale;

/**
 * アクセスログ(access.log)への1行追記。電話番号・名前・トークンは絶対に書かない。
 * ISO8601時刻・メソッド・パス・応答コードのみ。
 */
final class AccessLogger {

    private static final String TAG = "SAPhoneSecretary";
    private static final Object LOCK = new Object();

    private AccessLogger() {
    }

    static void log(String method, String rawTarget, int status) {
        try {
            File dir = SecretFiles.BASE_DIR;
            if (!dir.exists()) {
                dir.mkdirs();
            }
            File file = new File(dir, "access.log");
            String line = formatIso8601(System.currentTimeMillis())
                    + " " + safe(method) + " " + safe(rawTarget) + " " + status + "\n";
            synchronized (LOCK) {
                FileOutputStream out = new FileOutputStream(file, true);
                try {
                    out.write(line.getBytes("UTF-8"));
                } finally {
                    out.close();
                }
            }
        } catch (Exception e) {
            // ログ書き込み失敗でリクエスト処理自体は止めない。
            Log.w(TAG, "access log write failed: " + e);
        }
    }

    private static String safe(String value) {
        if (value == null) {
            return "-";
        }
        // ログ注入防止（メソッド名・パスに改行は含まれない想定だが念のため除去する）。
        return value.replace("\n", "").replace("\r", "");
    }

    private static String formatIso8601(long millis) {
        SimpleDateFormat sdf = new SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ssZ", Locale.JAPAN);
        String formatted = sdf.format(new Date(millis));
        return formatted.substring(0, formatted.length() - 2) + ":" + formatted.substring(formatted.length() - 2);
    }
}
