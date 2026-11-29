package jp.salesanchor.phonesecretary;

/**
 * ToolExecutorの失敗。日本語メッセージ（受付のdevice/resultのerror欄・クラウド経路
 * で使う）＋ローカルHTTP用のstatus code（RequestRouterが元の英語の文言に写し直す
 * ために使う）を持つ。
 */
final class ToolException extends Exception {

    final int httpStatus;

    ToolException(int httpStatus, String message) {
        super(message);
        this.httpStatus = httpStatus;
    }
}
