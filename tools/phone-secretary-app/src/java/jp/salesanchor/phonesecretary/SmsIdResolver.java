package jp.salesanchor.phonesecretary;

import android.content.Context;
import android.database.Cursor;
import android.provider.Telephony;

import java.security.MessageDigest;

/**
 * recent_sms が返す id（1通のSMSを指す）の計算・逆引き（ADR-1094 便D）。
 *
 * idはAndroidの内部行ID（Telephony.Sms._ID、単なる連番）＋端末固有ソルトから
 * 作る一方向のハッシュで、本文も番号もidそのものには含まれない。read_sms_full・
 * send_sms はこのidで1通を特定する（CallIdResolverと同じ「番号は保存せず毎回
 * スキャンして同じidになる行を探す」作法）。
 *
 * send_sms の宛先解決（resolveSendTarget）は、まずSMSの送り主として一致するか
 * を見て、無ければ通話履歴（CallIdResolver）を見る。design.md「SMS を受け取った
 * ことがある相手・通話履歴にある相手にしか送れない」をそのまま実装したもの。
 */
final class SmsIdResolver {

    private static final char[] HEX = "0123456789abcdef".toCharArray();
    // recent_smsが対象にする範囲より広く取る（古いやり取りへの返信もできるように）。
    // CallIdResolverの捜索範囲（90日）と揃える。
    private static final long WINDOW_MILLIS = 90L * 24L * 60L * 60L * 1000L;

    private SmsIdResolver() {
    }

    /** "m_" + SHA-256(nativeId + salt) の先頭8文字（16進）。 */
    static String computeMessageId(long nativeId, String salt) {
        try {
            MessageDigest digest = MessageDigest.getInstance("SHA-256");
            byte[] hash = digest.digest((nativeId + salt).getBytes("UTF-8"));
            StringBuilder hex = new StringBuilder(8);
            for (int i = 0; i < 4; i++) {
                int b = hash[i] & 0xff;
                hex.append(HEX[b >>> 4]);
                hex.append(HEX[b & 0x0f]);
            }
            return "m_" + hex;
        } catch (Exception e) {
            throw new RuntimeException("sms id computation failed", e);
        }
    }

    /** 見つからなければnull。直近90日の受信SMSのみを捜索する。 */
    static ResolvedMessage resolveMessageById(Context context, String id, String salt) {
        if (id == null || id.length() == 0) {
            return null;
        }
        String[] projection = {
                Telephony.Sms._ID,
                Telephony.Sms.ADDRESS,
                Telephony.Sms.BODY,
                Telephony.Sms.DATE,
        };
        long cutoffMillis = System.currentTimeMillis() - WINDOW_MILLIS;
        String selection = Telephony.Sms.DATE + ">=?";
        String[] selectionArgs = {String.valueOf(cutoffMillis)};

        Cursor cursor = context.getContentResolver().query(
                Telephony.Sms.Inbox.CONTENT_URI, projection, selection, selectionArgs, null);
        if (cursor == null) {
            return null;
        }
        try {
            int idIdx = cursor.getColumnIndex(Telephony.Sms._ID);
            int addressIdx = cursor.getColumnIndex(Telephony.Sms.ADDRESS);
            int bodyIdx = cursor.getColumnIndex(Telephony.Sms.BODY);
            int dateIdx = cursor.getColumnIndex(Telephony.Sms.DATE);
            while (cursor.moveToNext()) {
                long nativeId = cursor.getLong(idIdx);
                String candidateId = computeMessageId(nativeId, salt);
                if (candidateId.equals(id)) {
                    String normalized = PhoneNumberUtil.normalize(cursor.getString(addressIdx));
                    String body = cursor.getString(bodyIdx);
                    long date = cursor.getLong(dateIdx);
                    return new ResolvedMessage(normalized, body, date);
                }
            }
        } finally {
            cursor.close();
        }
        return null;
    }

    /**
     * send_sms の宛先解決。まずSMSの送り主（1通単位のid）として探し、見つから
     * なければ通話履歴（CallIdResolverの番号単位のid）を見る。どちらにも無ければ
     * null＝「任意の番号には送れない」が成り立つ（design.md G7）。
     */
    static ResolvedTarget resolveSendTarget(Context context, String id, String salt) {
        ResolvedMessage message = resolveMessageById(context, id, salt);
        if (message != null) {
            return new ResolvedTarget(message.normalizedNumber);
        }
        CallIdResolver.ResolvedNumber call = CallIdResolver.resolveNumberById(context, id, salt);
        if (call != null) {
            return new ResolvedTarget(call.normalizedNumber);
        }
        return null;
    }

    static final class ResolvedMessage {
        final String normalizedNumber;
        final String body;
        final long dateMillis;

        ResolvedMessage(String normalizedNumber, String body, long dateMillis) {
            this.normalizedNumber = normalizedNumber;
            this.body = body;
            this.dateMillis = dateMillis;
        }
    }

    static final class ResolvedTarget {
        final String normalizedNumber;

        ResolvedTarget(String normalizedNumber) {
            this.normalizedNumber = normalizedNumber;
        }
    }
}
