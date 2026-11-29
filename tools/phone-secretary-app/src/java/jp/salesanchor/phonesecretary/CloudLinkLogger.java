package jp.salesanchor.phonesecretary;

import android.util.Log;

import org.json.JSONObject;

import java.io.File;
import java.io.FileOutputStream;
import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.Locale;

/**
 * CloudLinkWorkerの動きをcloud.jsonlに1行ずつ追記する。AccessLogger（ローカルHTTP
 * 用）と対になる、受付（クラウド）向けの記録。鍵・prefix・生番号は絶対に書かない
 * （書くのは時刻・事象・kind・name・HTTP status・所要ミリ秒・待ち秒数のみ）。
 * 1 MiBを超えたら.1に回して作り直す。
 */
final class CloudLinkLogger {

    private static final String TAG = "SAPhoneSecretary";
    private static final long MAX_BYTES = 1024 * 1024; // 1 MiB
    private static final Object LOCK = new Object();

    private static final File FILE = new File(SecretFiles.BASE_DIR, "cloud.jsonl");
    private static final File ROTATED_FILE = new File(SecretFiles.BASE_DIR, "cloud.jsonl.1");

    private CloudLinkLogger() {
    }

    static void append(String event, String kind, String name, int httpStatus, long elapsedMs, long waitSeconds) {
        try {
            JSONObject record = new JSONObject();
            record.put("ts", formatIso8601(System.currentTimeMillis()));
            record.put("event", event);
            record.put("kind", kind == null ? JSONObject.NULL : kind);
            record.put("name", name == null ? JSONObject.NULL : name);
            record.put("status", httpStatus);
            record.put("elapsed_ms", elapsedMs);
            record.put("wait_seconds", waitSeconds);
            String line = record.toString() + "\n";

            synchronized (LOCK) {
                File dir = SecretFiles.BASE_DIR;
                if (!dir.exists()) {
                    dir.mkdirs();
                }
                rotateIfNeeded();
                FileOutputStream out = new FileOutputStream(FILE, true);
                try {
                    out.write(line.getBytes("UTF-8"));
                } finally {
                    out.close();
                }
            }
        } catch (Exception e) {
            Log.w(TAG, "cloud link log write failed: " + e);
        }
    }

    private static void rotateIfNeeded() {
        if (FILE.exists() && FILE.length() > MAX_BYTES) {
            if (ROTATED_FILE.exists()) {
                ROTATED_FILE.delete();
            }
            FILE.renameTo(ROTATED_FILE);
        }
    }

    private static String formatIso8601(long millis) {
        SimpleDateFormat sdf = new SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ssZ", Locale.JAPAN);
        String formatted = sdf.format(new Date(millis));
        return formatted.substring(0, formatted.length() - 2) + ":" + formatted.substring(formatted.length() - 2);
    }
}
