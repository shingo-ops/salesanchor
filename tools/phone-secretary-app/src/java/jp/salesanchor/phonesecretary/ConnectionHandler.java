package jp.salesanchor.phonesecretary;

import android.content.Context;
import android.util.Log;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.Socket;
import java.net.URLDecoder;
import java.util.HashMap;
import java.util.Locale;
import java.util.Map;

/**
 * 1接続=1リクエストとして処理するワーカー。HTTP/1.1のリクエストラインとヘッダーのみを
 * 自前でパースする（外部ライブラリは使わない）。レスポンスは常に Connection: close で
 * 返し、処理後に接続を閉じる（keep-aliveは実装しない。127.0.0.1への単発リクエストのみを
 * 想定するため十分）。
 */
final class ConnectionHandler implements Runnable {

    private static final String TAG = "SAPhoneSecretary";
    private static final int MAX_LINE_BYTES = 8192;
    private static final int MAX_BODY_BYTES = 64 * 1024;
    private static final int SOCKET_TIMEOUT_MS = 10000;

    private final Context context;
    private final Socket socket;

    ConnectionHandler(Context context, Socket socket) {
        this.context = context;
        this.socket = socket;
    }

    @Override
    public void run() {
        String method = null;
        String rawTarget = null;
        int status = 500;
        boolean handled = false;
        try {
            socket.setSoTimeout(SOCKET_TIMEOUT_MS);
            InputStream in = socket.getInputStream();
            OutputStream out = socket.getOutputStream();

            String requestLine = readLine(in);
            if (requestLine == null || requestLine.trim().length() == 0) {
                return; // リクエストが来なかった接続。ログ対象外。
            }

            String[] parts = requestLine.split(" ");
            if (parts.length < 2) {
                method = parts.length > 0 ? parts[0] : "-";
                rawTarget = "-";
                status = 400;
                handled = true;
                writeResponse(out, new HttpResponse(400, JsonUtil.error("bad request")));
                return;
            }
            method = parts[0];
            rawTarget = parts[1];

            Map<String, String> headers = new HashMap<String, String>();
            while (true) {
                String line = readLine(in);
                if (line == null || line.length() == 0) {
                    break;
                }
                int idx = line.indexOf(':');
                if (idx > 0) {
                    String key = line.substring(0, idx).trim().toLowerCase(Locale.US);
                    String value = line.substring(idx + 1).trim();
                    headers.put(key, value);
                }
            }

            int contentLength = 0;
            String clHeader = headers.get("content-length");
            if (clHeader != null) {
                try {
                    contentLength = Integer.parseInt(clHeader.trim());
                } catch (NumberFormatException e) {
                    contentLength = 0;
                }
            }

            if (contentLength > MAX_BODY_BYTES) {
                status = 413;
                handled = true;
                writeResponse(out, new HttpResponse(413, JsonUtil.error("payload too large")));
                return;
            }

            byte[] body = new byte[0];
            if (contentLength > 0) {
                body = readExactly(in, contentLength);
            }

            String path = rawTarget;
            Map<String, String> query = new HashMap<String, String>();
            int qIdx = rawTarget.indexOf('?');
            if (qIdx >= 0) {
                path = rawTarget.substring(0, qIdx);
                parseQuery(rawTarget.substring(qIdx + 1), query);
            }

            HttpRequest request = new HttpRequest(method, path, query, headers, body);
            HttpResponse response = RequestRouter.route(context, request);
            status = response.status;
            handled = true;
            writeResponse(out, response);
        } catch (Exception e) {
            Log.w(TAG, "connection handling failed: " + e);
            status = 500;
            handled = (method != null);
            try {
                writeResponse(socket.getOutputStream(), new HttpResponse(500, JsonUtil.error("internal error")));
            } catch (IOException ignored) {
                // 応答すら書けない場合は諦めて接続を閉じるだけ。
            }
        } finally {
            if (handled) {
                AccessLogger.log(method, rawTarget, status);
            }
            try {
                socket.close();
            } catch (IOException ignored) {
            }
        }
    }

    private static void parseQuery(String query, Map<String, String> out) {
        String[] pairs = query.split("&");
        for (String pair : pairs) {
            if (pair.length() == 0) {
                continue;
            }
            int eq = pair.indexOf('=');
            try {
                if (eq >= 0) {
                    String key = URLDecoder.decode(pair.substring(0, eq), "UTF-8");
                    String value = URLDecoder.decode(pair.substring(eq + 1), "UTF-8");
                    out.put(key, value);
                } else {
                    out.put(URLDecoder.decode(pair, "UTF-8"), "");
                }
            } catch (Exception ignored) {
                // 壊れたクエリパラメータは無視する。
            }
        }
    }

    private static String readLine(InputStream in) throws IOException {
        ByteArrayOutputStream buf = new ByteArrayOutputStream();
        boolean sawAny = false;
        int count = 0;
        int b;
        while ((b = in.read()) != -1) {
            sawAny = true;
            count++;
            if (count > MAX_LINE_BYTES) {
                throw new IOException("header line too long");
            }
            if (b == '\n') {
                break;
            }
            if (b != '\r') {
                buf.write(b);
            }
        }
        if (!sawAny) {
            return null;
        }
        return new String(buf.toByteArray(), "UTF-8");
    }

    private static byte[] readExactly(InputStream in, int length) throws IOException {
        byte[] data = new byte[length];
        int offset = 0;
        while (offset < length) {
            int read = in.read(data, offset, length - offset);
            if (read == -1) {
                throw new IOException("unexpected end of stream");
            }
            offset += read;
        }
        return data;
    }

    private static void writeResponse(OutputStream out, HttpResponse response) throws IOException {
        byte[] bodyBytes = response.body.getBytes("UTF-8");
        StringBuilder header = new StringBuilder();
        header.append("HTTP/1.1 ").append(response.status).append(' ')
                .append(reason(response.status)).append("\r\n");
        header.append("Content-Type: application/json; charset=utf-8\r\n");
        header.append("Content-Length: ").append(bodyBytes.length).append("\r\n");
        header.append("Connection: close\r\n");
        header.append("\r\n");
        out.write(header.toString().getBytes("UTF-8"));
        out.write(bodyBytes);
        out.flush();
    }

    private static String reason(int status) {
        switch (status) {
            case 200:
                return "OK";
            case 400:
                return "Bad Request";
            case 401:
                return "Unauthorized";
            case 403:
                return "Forbidden";
            case 404:
                return "Not Found";
            case 413:
                return "Payload Too Large";
            default:
                return "Internal Server Error";
        }
    }
}
