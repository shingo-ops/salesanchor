package jp.salesanchor.phonesecretary;

import org.json.JSONObject;

final class JsonUtil {

    private JsonUtil() {
    }

    static String error(String message) {
        try {
            JSONObject json = new JSONObject();
            json.put("error", message);
            return json.toString();
        } catch (Exception e) {
            return "{\"error\":\"internal error\"}";
        }
    }
}
