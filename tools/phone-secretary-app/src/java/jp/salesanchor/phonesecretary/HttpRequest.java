package jp.salesanchor.phonesecretary;

import java.util.Locale;
import java.util.Map;

/** パース済みのHTTPリクエスト。パスにはクエリ文字列を含まない。 */
final class HttpRequest {

    final String method;
    final String path;
    final Map<String, String> query;
    final Map<String, String> headers;
    final byte[] body;

    HttpRequest(String method, String path, Map<String, String> query,
            Map<String, String> headers, byte[] body) {
        this.method = method;
        this.path = path;
        this.query = query;
        this.headers = headers;
        this.body = body;
    }

    String header(String name) {
        return headers.get(name.toLowerCase(Locale.US));
    }
}
