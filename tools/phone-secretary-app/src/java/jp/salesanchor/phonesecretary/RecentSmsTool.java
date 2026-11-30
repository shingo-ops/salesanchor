package jp.salesanchor.phonesecretary;

import android.content.Context;
import android.util.Log;

import org.json.JSONException;
import org.json.JSONObject;

/**
 * recent_sms（ADR-1094 便D）: 直近の受信SMSを3区分に分けて返す。読み取り専用
 * （READ_SMSのみ使う・人の許可は不要）。本文は認証コードらしき4〜8桁の数字を
 * 伏せてから返す（SmsRedactor）。電話番号そのものは返さない（マスク済みのみ）。
 *
 * 全文が必要なときは read_sms_full、返信するときは send_sms を使う（どちらも
 * 人の許可が必要）。
 */
final class RecentSmsTool extends Tool {

    private static final String TAG = "SAPhoneSecretary";

    private static final String ERROR_PERMISSION_DENIED =
            "SMSを読む権限が許可されていません。アプリを開いて権限を許可してください。";

    private static final String TITLE = "Recent SMS (last 7 days)";

    private static final String DESCRIPTION =
            "Returns recently received SMS messages (default: last 7 days), grouped "
                    + "into three categories: senders the user likely recognizes (in "
                    + "contacts), senders that need a decision (an unknown mobile number "
                    + "not in contacts), and senders likely to be notifications/ads/OTPs "
                    + "(alphanumeric senders, toll-free/navidial numbers, short codes, "
                    + "etc). SECURITY: runs of 4 to 8 consecutive digits in the message "
                    + "body are replaced with **** because they are commonly one-time "
                    + "passcodes; when anything was redacted, a note is appended to the "
                    + "body saying so. This also means amounts and dates can be "
                    + "over-redacted. If the exact text is needed, use "
                    + "read_sms_full(id) with the id of a message from this list (this "
                    + "requires the user's approval on the device). To reply, use "
                    + "send_sms(id, body) with the same id (also requires approval). "
                    + "Read-only: never returns raw phone numbers. "
                    + "（直近の受信SMSを3区分（心当たりのある相手/要確認/お知らせの可能性）"
                    + "にして返す。認証コードらしき数字は伏せてある。全文が必要なら "
                    + "read_sms_full、返信するなら send_sms を使う（どちらも端末で人の"
                    + "許可が必要）。番号は返さない。）";

    RecentSmsTool() {
        super("recent_sms", TITLE, DESCRIPTION, buildInputSchema(),
                /* readOnlyHint= */ true,
                /* destructiveHint= */ false,
                /* idempotentHint= */ true,
                /* openWorldHint= */ false,
                /* requiresHuman= */ false);
    }

    private static JSONObject buildInputSchema() {
        try {
            JSONObject daysProperty = new JSONObject();
            daysProperty.put("type", "integer");
            daysProperty.put("description", "How many days back to look (default 7, max 90).");

            JSONObject properties = new JSONObject();
            properties.put("days", daysProperty);

            JSONObject schema = new JSONObject();
            schema.put("type", "object");
            schema.put("properties", properties);
            schema.put("additionalProperties", false);
            return schema;
        } catch (JSONException e) {
            // リテラルのみを put しているため、ここに来ることは無い。
            throw new RuntimeException(e);
        }
    }

    @Override
    JSONObject execute(Context context, JSONObject arguments) throws ToolException {
        int days = (arguments != null && arguments.has("days")) ? arguments.optInt("days", 7) : 7;
        if (days < 1) {
            days = 1;
        }
        if (days > 90) {
            days = 90;
        }
        try {
            return new JSONObject(SmsRepository.buildRecentSmsJson(context, days));
        } catch (SecurityException e) {
            throw new ToolException(403, ERROR_PERMISSION_DENIED);
        } catch (Exception e) {
            Log.e(TAG, "recent sms failed", e);
            throw new ToolException(500, "SMSの取得に失敗しました。しばらくしてからもう一度お試しください。");
        }
    }
}
