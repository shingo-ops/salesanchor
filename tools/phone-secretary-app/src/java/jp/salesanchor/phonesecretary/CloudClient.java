package jp.salesanchor.phonesecretary;

import android.content.Context;
import android.util.Log;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.SocketTimeoutException;
import java.net.URL;

/**
 * 受付（VPS）へのPOST。HttpURLConnectionで自前実装する（外部ライブラリなし）。
 * setInstanceFollowRedirects(false)で、転送先に鍵（Authorization）が漏れるのを防ぐ。
 *
 * 例外は投げない。失敗はResult.status=-1＋failureKind（timeout/network）で表す。
 * ログには例外のクラス名のみを出す（メッセージにURL・パス（prefixを含む）が
 * 混ざる経路があるため。prefix・device_tokenはログに絶対に出さない）。
 */
final class CloudClient {

    private static final String TAG = "SAPhoneSecretary";
    private static final int CONNECT_TIMEOUT_MS = 10_000;
    // 受付は device/pull を最大25秒待ってから返す（SECRETARY_PULL_WAIT）。
    // それより十分長い読み取りタイムアウトにする。手元の試験（端末内の受付）では
    // 端末が寝ている間にタイマーが伸び、25秒の待ちが41秒かかる実測があった
    // （2026-11-29）。無駄に「通信エラー」にしないため余裕を持たせる。
    private static final int READ_TIMEOUT_MS = 60_000;
    private static final int MAX_RESPONSE_BYTES = 256 * 1024;

    static final String KIND_TIMEOUT = "timeout";
    static final String KIND_NETWORK = "network";

    private CloudClient() {
    }

    static Result post(Context context, String url, String token, String jsonBody) {
        HttpURLConnection connection = null;
        try {
            URL target = new URL(url);
            connection = (HttpURLConnection) target.openConnection();
            connection.setInstanceFollowRedirects(false);
            connection.setRequestMethod("POST");
            connection.setDoOutput(true);
            connection.setConnectTimeout(CONNECT_TIMEOUT_MS);
            connection.setReadTimeout(READ_TIMEOUT_MS);
            connection.setRequestProperty("Authorization", "Bearer " + token);
            connection.setRequestProperty("Content-Type", "application/json");
            connection.setRequestProperty("Accept", "application/json");
            // 1回の要求ごとに繋ぎ直す。受付の応答直後に使い回すと、手元の試験で
            // 「200の直後の pull が2〜3ミリ秒で通信エラー」になり5秒の待ちを
            // 無駄に挟んでいた（2026-11-29 実測。接続の使い回しが原因）。
            connection.setRequestProperty("Connection", "close");
            connection.setRequestProperty("User-Agent", "sa-phone-secretary/" + versionName(context));

            byte[] bodyBytes = jsonBody.getBytes("UTF-8");
            connection.setFixedLengthStreamingMode(bodyBytes.length);
            OutputStream out = connection.getOutputStream();
            try {
                out.write(bodyBytes);
            } finally {
                out.close();
            }

            int status = connection.getResponseCode();
            String body = readBody(connection, status);
            return new Result(status, body, null);
        } catch (SocketTimeoutException e) {
            Log.w(TAG, "cloud request timed out (" + e.getClass().getSimpleName() + ")");
            return new Result(-1, null, KIND_TIMEOUT);
        } catch (IOException e) {
            Log.w(TAG, "cloud request failed (" + e.getClass().getSimpleName() + ")");
            return new Result(-1, null, KIND_NETWORK);
        } catch (Exception e) {
            Log.w(TAG, "cloud request failed unexpectedly (" + e.getClass().getSimpleName() + ")");
            return new Result(-1, null, KIND_NETWORK);
        } finally {
            if (connection != null) {
                connection.disconnect();
            }
        }
    }

    private static String readBody(HttpURLConnection connection, int status) throws IOException {
        InputStream in;
        try {
            in = (status >= 200 && status < 400) ? connection.getInputStream() : connection.getErrorStream();
        } catch (IOException e) {
            in = connection.getErrorStream();
        }
        if (in == null) {
            return "";
        }
        try {
            ByteArrayOutputStream bos = new ByteArrayOutputStream();
            byte[] buf = new byte[4096];
            int total = 0;
            int n;
            while ((n = in.read(buf)) != -1) {
                total += n;
                if (total > MAX_RESPONSE_BYTES) {
                    bos.write(buf, 0, n - (total - MAX_RESPONSE_BYTES));
                    break;
                }
                bos.write(buf, 0, n);
            }
            return new String(bos.toByteArray(), "UTF-8");
        } finally {
            in.close();
        }
    }

    private static String versionName(Context context) {
        try {
            return context.getPackageManager()
                    .getPackageInfo(context.getPackageName(), 0)
                    .versionName;
        } catch (Exception e) {
            return "unknown";
        }
    }

    /** POSTの結果。失敗時はstatus=-1・body=null・failureKindが埋まる。 */
    static final class Result {
        final int status;
        final String body;
        final String failureKind;

        Result(int status, String body, String failureKind) {
            this.status = status;
            this.body = body;
            this.failureKind = failureKind;
        }

        boolean isFailure() {
            return status < 0;
        }
    }
}
