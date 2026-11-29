package jp.salesanchor.phonesecretary;

import android.util.Log;

import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.net.URI;
import java.util.regex.Pattern;

/**
 * 受付（VPS）への接続設定。/sdcard/salesanchor/phone-secretary/cloud.json を読む
 * （SecretFiles.BASE_DIR配下・同じ流儀）。ファイルのmtimeを見て、変更があれば次の
 * 呼び出しで読み直す（PO が本番の住所に差し替えたら、アプリの再起動なしで次の周回
 * から効く）。
 *
 * prefix・device_tokenは記録にもログにも絶対に出さない（出してよいのはbaseの
 * ホスト名まで）。呼び出し側（CloudLinkWorker/ApprovalActivity）もこの決まりを守る。
 */
final class CloudConfig {

    private static final String TAG = "SAPhoneSecretary";
    private static final File FILE = new File(SecretFiles.BASE_DIR, "cloud.json");
    private static final Pattern PREFIX_PATTERN = Pattern.compile("[A-Za-z0-9_-]{1,64}");

    private static final Object LOCK = new Object();
    private static volatile CloudConfig cached;
    private static volatile long cachedMtime = Long.MIN_VALUE;

    private final boolean configured;
    private final String reason;
    private final String base;
    private final String prefix;
    private final String deviceToken;

    private CloudConfig(boolean configured, String reason, String base, String prefix, String deviceToken) {
        this.configured = configured;
        this.reason = reason;
        this.base = base;
        this.prefix = prefix;
        this.deviceToken = deviceToken;
    }

    /** 設定ファイルの場所（表示用。中身は返さない）。 */
    static File file() {
        return FILE;
    }

    /** 設定ファイルの最終更新時刻（無ければ-1）。長い待ちの打ち切り判定に使う。 */
    static long fileMtime() {
        return FILE.exists() ? FILE.lastModified() : -1L;
    }

    static CloudConfig load() {
        long mtime = FILE.exists() ? FILE.lastModified() : -1;
        synchronized (LOCK) {
            if (cached != null && mtime == cachedMtime) {
                return cached;
            }
            CloudConfig loaded = readAndValidate();
            cached = loaded;
            cachedMtime = mtime;
            return loaded;
        }
    }

    private static CloudConfig readAndValidate() {
        if (!FILE.exists()) {
            return unconfigured("cloud.jsonが見つかりません（" + FILE.getAbsolutePath() + "）");
        }
        JSONObject json;
        try {
            json = readJson(FILE);
        } catch (Exception e) {
            Log.w(TAG, "cloud.json read failed (" + e.getClass().getSimpleName() + ")");
            return unconfigured("cloud.jsonの読み込みに失敗しました（形式が壊れていないか確認してください）");
        }

        String base = json.optString("base", "");
        String prefix = json.optString("prefix", "");
        String deviceToken = json.optString("device_token", "");

        boolean baseOk = base.length() > 0
                && (base.startsWith("https://") || base.startsWith("http://127.0.0.1"));
        if (!baseOk) {
            return unconfigured(
                    "baseはhttps://で始まる必要があります（試験用のhttp://127.0.0.1のみ例外）");
        }
        if (!PREFIX_PATTERN.matcher(prefix).matches()) {
            return unconfigured("prefixの形式が不正です（英数字・ハイフン・アンダースコアのみ・1〜64文字）");
        }
        if (deviceToken.length() == 0) {
            return unconfigured("device_tokenが空です");
        }

        // 末尾スラッシュを落として、URL組み立てを一定にする。
        String normalizedBase = base.endsWith("/") ? base.substring(0, base.length() - 1) : base;
        return new CloudConfig(true, null, normalizedBase, prefix, deviceToken);
    }

    private static CloudConfig unconfigured(String reason) {
        return new CloudConfig(false, reason, null, null, null);
    }

    private static JSONObject readJson(File file) throws Exception {
        FileInputStream in = new FileInputStream(file);
        try {
            ByteArrayOutputStream bos = new ByteArrayOutputStream();
            byte[] buf = new byte[8192];
            int n;
            while ((n = in.read(buf)) != -1) {
                bos.write(buf, 0, n);
            }
            return new JSONObject(new String(bos.toByteArray(), "UTF-8"));
        } finally {
            in.close();
        }
    }

    boolean configured() {
        return configured;
    }

    /** 未設定・無効な理由（人向け日本語）。configured()==trueのときはnull。 */
    String reason() {
        return reason;
    }

    String token() {
        return deviceToken;
    }

    String pullUrl() {
        return base + "/" + prefix + "/device/pull";
    }

    String resultUrl() {
        return base + "/" + prefix + "/device/result";
    }

    String approveUrl() {
        return base + "/" + prefix + "/device/approve";
    }

    /** ADR-1094 便A（道具一覧カタログ化）: 道具の一覧を申告する経路。 */
    String helloUrl() {
        return base + "/" + prefix + "/device/hello";
    }

    /** ログ・記録に出してよい範囲（ホスト名まで）。prefix・device_tokenは絶対に含めない。 */
    String baseHostForLog() {
        if (base == null) {
            return "-";
        }
        try {
            String host = new URI(base).getHost();
            return host != null ? host : "-";
        } catch (Exception e) {
            return "-";
        }
    }
}
