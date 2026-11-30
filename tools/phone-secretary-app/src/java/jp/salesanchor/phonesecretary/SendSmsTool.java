package jp.salesanchor.phonesecretary;

import android.content.Context;
import android.util.Log;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/**
 * send_sms（ADR-1094 便D）: idで指定した相手に、AIが作った文面を送る。
 * requires_human=true（便Bの強制で、端末で人が許可を押すまで実際には送信
 * されない）。
 *
 * 宛先はid（recent_sms または missed_calls が返したもの）でしか指定できない
 * ＝生の電話番号は引数として受け付けない（design.md「安全の線」1：AIが任意の
 * 番号に送ることは原理的にできない）。id の解決は SmsIdResolver.resolveSendTarget
 * が行い、SMSを受け取ったことがある相手・通話履歴にある相手のどちらかにしか
 * 解決できない。
 */
final class SendSmsTool extends Tool {

    private static final String TAG = "SAPhoneSecretary";

    private static final String ERROR_PERMISSION_DENIED =
            "SMSを送る権限が許可されていません。アプリを開いて権限を許可してください。";
    private static final String ERROR_ID_REQUIRED =
            "id を指定してください。recent_sms や missed_calls の結果にある "
                    + "[id: ...] を渡してください。";
    private static final String ERROR_BODY_REQUIRED = "送信する文面（body）を指定してください。";
    private static final String ERROR_BODY_TOO_LONG = "文面が長すぎます（2000文字以内にしてください）。";
    private static final String ERROR_ID_NOT_FOUND =
            "その id の相手が見つかりませんでした。SMSを受け取ったことがある相手か、"
                    + "通話履歴にある相手のidだけを送信先にできます。";

    private static final int MAX_BODY_LENGTH = 2000;

    private static final String TITLE = "Send an SMS reply";

    private static final String DESCRIPTION =
            "Sends an SMS text message to a recipient identified by id (an id from "
                    + "recent_sms or missed_calls — i.e. someone the user has received a "
                    + "text from, or has call history with). Raw phone numbers are NEVER "
                    + "accepted as the destination — only an id. Requires the user's "
                    + "approval on the device every time; the approval screen shows the "
                    + "recipient and the exact message text before anything is sent. If "
                    + "denied or not approved in time, nothing is sent (this call reports "
                    + "that honestly rather than pretending success). "
                    + "（idで指定した相手にSMSを送る。生の電話番号は宛先として受け付け"
                    + "ない。送信のたびに端末で人の許可が必要＝承認画面に相手と文面その"
                    + "ままが出る。拒否・時間切れなら送信しない。）";

    SendSmsTool() {
        super("send_sms", TITLE, DESCRIPTION, buildInputSchema(),
                /* readOnlyHint= */ false,
                /* destructiveHint= */ false,
                /* idempotentHint= */ false,
                /* openWorldHint= */ false,
                /* requiresHuman= */ true);
    }

    private static JSONObject buildInputSchema() {
        try {
            JSONObject idProperty = new JSONObject();
            idProperty.put("type", "string");
            idProperty.put("description",
                    "The id of the recipient, from recent_sms or missed_calls (e.g. "
                            + "'m_ab12cd34' or 'c_ab12cd34'). Raw phone numbers are not accepted.");

            JSONObject bodyProperty = new JSONObject();
            bodyProperty.put("type", "string");
            bodyProperty.put("description",
                    "The message text to send, exactly as it will be sent (shown to the "
                            + "user for approval before sending).");

            JSONObject properties = new JSONObject();
            properties.put("id", idProperty);
            properties.put("body", bodyProperty);

            JSONObject schema = new JSONObject();
            schema.put("type", "object");
            schema.put("properties", properties);
            schema.put("required", new JSONArray().put("id").put("body"));
            schema.put("additionalProperties", false);
            return schema;
        } catch (JSONException e) {
            // リテラルのみを put しているため、ここに来ることは無い。
            throw new RuntimeException(e);
        }
    }

    /**
     * 承認画面に出す「相手」と「送る文面そのまま」（design.md「承認画面には
     * 相手…と送る文面そのままが出るようにする」）。相手が解決できないときも
     * 文面は正直に出す（body欄だけを信用して送信してしまう誤解を防ぐため、
     * 「不明な相手」と明示する）。
     */
    @Override
    String approvalSummary(Context context, JSONObject arguments) {
        String id = arguments != null ? arguments.optString("id", "") : "";
        String body = arguments != null ? arguments.optString("body", "") : "";
        try {
            String salt = SecretFiles.getOrCreateSalt();
            SmsIdResolver.ResolvedTarget target = SmsIdResolver.resolveSendTarget(context, id, salt);
            String who;
            if (target == null) {
                who = "不明な相手";
            } else {
                String name = ContactNameResolver.resolveName(context, target.normalizedNumber, null);
                who = (name != null) ? name : PhoneNumberUtil.maskOrUnknown(target.normalizedNumber);
            }
            return who + " へSMSを送信します。\n送る文面: " + body;
        } catch (Exception e) {
            Log.e(TAG, "approvalSummary failed", e);
            return "SMSを送信します。\n送る文面: " + body;
        }
    }

    @Override
    JSONObject execute(Context context, JSONObject arguments) throws ToolException {
        String id = arguments != null ? arguments.optString("id", "") : "";
        String body = arguments != null ? arguments.optString("body", "") : "";
        if (id.length() == 0) {
            throw new ToolException(400, ERROR_ID_REQUIRED);
        }
        if (body.trim().length() == 0) {
            throw new ToolException(400, ERROR_BODY_REQUIRED);
        }
        if (body.length() > MAX_BODY_LENGTH) {
            throw new ToolException(400, ERROR_BODY_TOO_LONG);
        }
        try {
            String salt = SecretFiles.getOrCreateSalt();
            SmsIdResolver.ResolvedTarget target = SmsIdResolver.resolveSendTarget(context, id, salt);
            if (target == null) {
                throw new ToolException(404, ERROR_ID_NOT_FOUND);
            }
            String name = ContactNameResolver.resolveName(context, target.normalizedNumber, null);
            String masked = PhoneNumberUtil.maskOrUnknown(target.normalizedNumber);
            String who = (name != null) ? name : masked;

            SmsSender.send(target.normalizedNumber, body);

            JSONObject json = new JSONObject();
            json.put("sent", true);
            json.put("name", name == null ? JSONObject.NULL : name);
            json.put("masked", masked);
            // 便D追記（design.md「答えの作り方を端末側に寄せる」）: 受付の
            // 汎用の経路がそのまま答えにするための日本語文。本文・番号は
            // 入れない（結果だけを正直に伝える）。
            json.put("text", who + "（" + masked + "）にSMSを送信しました。");
            return json;
        } catch (ToolException e) {
            throw e;
        } catch (SecurityException e) {
            throw new ToolException(403, ERROR_PERMISSION_DENIED);
        } catch (Exception e) {
            Log.e(TAG, "send sms failed", e);
            throw new ToolException(500, "SMSの送信に失敗しました。しばらくしてからもう一度お試しください。");
        }
    }
}
