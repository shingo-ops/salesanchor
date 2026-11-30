package jp.salesanchor.phonesecretary;

import android.telephony.SmsManager;

import java.util.ArrayList;

/**
 * SmsManagerでの実送信（ADR-1094 便D）。長文は自動で分割する
 * （divideMessage + sendMultipartTextMessage）。既定SMSアプリでなくても
 * SEND_SMS権限だけで送れる（Android公式の記述どおり。recon参照）。
 * 送達・受信確認のPendingIntentは使わない（記録には「送った」結果だけを残す
 * 設計のため、個々のパートの配送確認までは追跡しない）。
 */
final class SmsSender {

    private SmsSender() {
    }

    static void send(String normalizedNumber, String body) {
        SmsManager manager = SmsManager.getDefault();
        ArrayList<String> parts = manager.divideMessage(body);
        if (parts.size() <= 1) {
            manager.sendTextMessage(normalizedNumber, null, body, null, null);
        } else {
            manager.sendMultipartTextMessage(normalizedNumber, null, parts, null, null);
        }
    }
}
