package jp.salesanchor.phonesecretary;

import android.content.Context;
import android.util.Log;

import org.json.JSONObject;

/**
 * 全エンドポイントの振り分け。/health 以外は X-Secretary-Token ヘッダの一致を要求する
 * （共有鍵による認証。不一致なら401）。
 *
 * 道具（missed_calls/call_back/label_caller）の実行本体はToolCatalogに登録された
 * Tool実装（ADR-1094便A）に切り出してあり、受付（VPS）からの仕事票
 * （CloudLinkWorker）も同じコードを通る。ここではToolExceptionをローカルHTTPの
 * 既存の応答（path・status・JSON）に写すだけで、既存の振る舞いは1文字も変えない。
 */
final class RequestRouter {

    private static final String TAG = "SAPhoneSecretary";
    private static final String TOKEN_HEADER = "x-secretary-token";

    private RequestRouter() {
    }

    static HttpResponse route(Context context, HttpRequest request) {
        try {
            if ("GET".equals(request.method) && "/health".equals(request.path)) {
                return handleHealth(context);
            }

            String expectedToken = SecretFiles.getOrCreateToken();
            String providedToken = request.header(TOKEN_HEADER);
            if (providedToken == null || !providedToken.equals(expectedToken)) {
                return new HttpResponse(401, JsonUtil.error("unauthorized"));
            }

            if ("GET".equals(request.method) && "/missed".equals(request.path)) {
                return handleMissed(context, request);
            }
            if ("POST".equals(request.method) && "/callback".equals(request.path)) {
                return handleCallback(context, request);
            }
            if ("POST".equals(request.method) && "/label".equals(request.path)) {
                return handleLabel(context, request);
            }
            return new HttpResponse(404, JsonUtil.error("not found"));
        } catch (Exception e) {
            Log.e(TAG, "request handling failed", e);
            return new HttpResponse(500, JsonUtil.error("internal error"));
        }
    }

    private static HttpResponse handleHealth(Context context) {
        try {
            JSONObject json = new JSONObject();
            json.put("status", "ok");
            json.put("version", versionName(context));
            json.put("service", "phone-secretary");
            return new HttpResponse(200, json.toString());
        } catch (Exception e) {
            return new HttpResponse(500, JsonUtil.error("internal error"));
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

    private static HttpResponse handleMissed(Context context, HttpRequest request) {
        int days = parseDays(request.query.get("days"));
        try {
            JSONObject args = new JSONObject();
            args.put("days", days);
            JSONObject json = ToolCatalog.MISSED_CALLS.execute(context, args);
            return new HttpResponse(200, json.toString());
        } catch (ToolException e) {
            return localErrorResponse(e);
        } catch (Exception e) {
            Log.e(TAG, "missed request failed", e);
            return new HttpResponse(500, JsonUtil.error("internal error"));
        }
    }

    private static int parseDays(String raw) {
        int days = 7;
        if (raw != null) {
            try {
                days = Integer.parseInt(raw.trim());
            } catch (NumberFormatException ignored) {
                // 既定値のまま
            }
        }
        if (days < 1) {
            days = 1;
        }
        if (days > 90) {
            days = 90;
        }
        return days;
    }

    private static HttpResponse handleCallback(Context context, HttpRequest request) {
        JSONObject body = parseJsonBody(request.body);
        if (body == null) {
            return new HttpResponse(400, JsonUtil.error("invalid json"));
        }
        String id = body.optString("id", "");
        if (id.length() == 0) {
            return new HttpResponse(400, JsonUtil.error("id required"));
        }
        try {
            JSONObject args = new JSONObject();
            args.put("id", id);
            JSONObject json = ToolCatalog.CALL_BACK.execute(context, args);
            return new HttpResponse(200, json.toString());
        } catch (ToolException e) {
            return localErrorResponse(e);
        } catch (Exception e) {
            Log.e(TAG, "callback request failed", e);
            return new HttpResponse(500, JsonUtil.error("internal error"));
        }
    }

    private static HttpResponse handleLabel(Context context, HttpRequest request) {
        JSONObject body = parseJsonBody(request.body);
        if (body == null) {
            return new HttpResponse(400, JsonUtil.error("invalid json"));
        }
        String id = body.optString("id", "");
        String label = body.optString("label", "");
        if (id.length() == 0) {
            return new HttpResponse(400, JsonUtil.error("id required"));
        }
        if (!"important".equals(label) && !"noise".equals(label) && !"clear".equals(label)) {
            return new HttpResponse(400, JsonUtil.error("invalid label"));
        }
        try {
            JSONObject args = new JSONObject();
            args.put("id", id);
            args.put("label", label);
            JSONObject json = ToolCatalog.LABEL_CALLER.execute(context, args);
            return new HttpResponse(200, json.toString());
        } catch (ToolException e) {
            return localErrorResponse(e);
        } catch (Exception e) {
            Log.e(TAG, "label request failed", e);
            return new HttpResponse(500, JsonUtil.error("internal error"));
        }
    }

    /**
     * ToolExecutorの失敗（日本語メッセージ）をローカルHTTPの既存の応答文言に写す。
     * 「ローカルHTTPの振る舞いは1文字も変えない」の指示を守るため、ここでは
     * ToolExceptionのメッセージ自体は使わず、statusから元の英語の文言を復元する
     * （id required・invalid labelは呼び出し側で既に検証済みのため、ここに来るのは
     * 403・404・500のいずれか）。
     */
    private static HttpResponse localErrorResponse(ToolException e) {
        switch (e.httpStatus) {
            case 403:
                return new HttpResponse(403, JsonUtil.error("read_call_log permission not granted"));
            case 404:
                return new HttpResponse(404, JsonUtil.error("id not found"));
            default:
                return new HttpResponse(500, JsonUtil.error("internal error"));
        }
    }

    private static JSONObject parseJsonBody(byte[] body) {
        if (body == null || body.length == 0) {
            return null;
        }
        try {
            String text = new String(body, "UTF-8");
            return new JSONObject(text);
        } catch (Exception e) {
            return null;
        }
    }
}
