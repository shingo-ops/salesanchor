package jp.salesanchor.phonesecretary;

/** ルーティングの結果。bodyは既にシリアライズ済みのJSON文字列。 */
final class HttpResponse {

    final int status;
    final String body;

    HttpResponse(int status, String body) {
        this.status = status;
        this.body = body;
    }
}
