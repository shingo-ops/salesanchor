package jp.salesanchor.phonesecretary;

import android.content.Context;
import android.util.Log;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/**
 * read_sms_full（ADR-1094 便D）: idで指定した1通のSMSの全文を返す（伏せない）。
 * recent_smsの認証コード伏せ（4〜8桁の数字を****化）は金額・日付も伏せてしまう
 * ことがあるため、本当に必要なときだけ人の許可で全文を見る逃げ道にする
 * （design.md「安全の線」4）。requires_human=true。
 */
final class ReadSmsFullTool extends Tool {

    private static final String TAG = "SAPhoneSecretary";

    private static final String ERROR_PERMISSION_DENIED =
            "SMSを読む権限が許可されていません。アプリを開いて権限を許可してください。";
    private static final String ERROR_ID_REQUIRED =
            "id を指定してください。recent_sms の結果にある [id: ...] を渡してください。";
    private static final String ERROR_ID_NOT_FOUND =
            "その id のSMSが見つかりませんでした。もう一度 recent_sms から選び直してください。";

    private static final String TITLE = "Read full SMS text";

    private static final String DESCRIPTION =
            "Returns the UNREDACTED full text of one SMS message identified by id (an "
                    + "id returned by recent_sms). Use this only when the redacted text "
                    + "from recent_sms isn't enough (e.g. it looks like an amount or date "
                    + "got masked, not an actual passcode). Requires the user's approval "
                    + "on the device every time — the approval screen shows who the "
                    + "message is from before showing the text. Raw phone numbers are "
                    + "never returned. "
                    + "（recent_smsのidで指定した1通の全文を、伏せずに返す。端末で人の"
                    + "許可が必要。番号は返さない。）";

    ReadSmsFullTool() {
        super("read_sms_full", TITLE, DESCRIPTION, buildInputSchema(),
                /* readOnlyHint= */ true,
                /* destructiveHint= */ false,
                /* idempotentHint= */ true,
                /* openWorldHint= */ false,
                /* requiresHuman= */ true);
    }

    private static JSONObject buildInputSchema() {
        try {
            JSONObject idProperty = new JSONObject();
            idProperty.put("type", "string");
            idProperty.put(
                    "description", "The message id returned by recent_sms (e.g. 'm_ab12cd34').");

            JSONObject properties = new JSONObject();
            properties.put("id", idProperty);

            JSONObject schema = new JSONObject();
            schema.put("type", "object");
            schema.put("properties", properties);
            schema.put("required", new JSONArray().put("id"));
            schema.put("additionalProperties", false);
            return schema;
        } catch (JSONException e) {
            // リテラルのみを put しているため、ここに来ることは無い。
            throw new RuntimeException(e);
        }
    }

    /**
     * 承認画面に出す「誰のSMSの全文を開こうとしているか」。design.md「承認画面
     * には相手…が出るようにする」。見つからない・失敗したときは汎用文に落とす
     * （approvalSummaryは例外を投げても呼び出し元が握って道具名にフォールバック
     * するが、ここでは可能な範囲で正直な文を返す）。
     */
    @Override
    String approvalSummary(Context context, JSONObject arguments) {
        String id = arguments != null ? arguments.optString("id", "") : "";
        try {
            String salt = SecretFiles.getOrCreateSalt();
            SmsIdResolver.ResolvedMessage resolved = SmsIdResolver.resolveMessageById(context, id, salt);
            if (resolved == null) {
                return "SMSの全文を表示します（相手不明）。";
            }
            String name = ContactNameResolver.resolveName(context, resolved.normalizedNumber, null);
            String who = (name != null) ? name : PhoneNumberUtil.maskOrUnknown(resolved.normalizedNumber);
            return who + " からのSMSの全文を表示します。";
        } catch (Exception e) {
            Log.e(TAG, "approvalSummary failed", e);
            return "SMSの全文を表示します。";
        }
    }

    @Override
    JSONObject execute(Context context, JSONObject arguments) throws ToolException {
        String id = arguments != null ? arguments.optString("id", "") : "";
        if (id.length() == 0) {
            throw new ToolException(400, ERROR_ID_REQUIRED);
        }
        try {
            String salt = SecretFiles.getOrCreateSalt();
            SmsIdResolver.ResolvedMessage resolved = SmsIdResolver.resolveMessageById(context, id, salt);
            if (resolved == null) {
                throw new ToolException(404, ERROR_ID_NOT_FOUND);
            }
            String name = ContactNameResolver.resolveName(context, resolved.normalizedNumber, null);
            String masked = PhoneNumberUtil.maskOrUnknown(resolved.normalizedNumber);
            String who = (name != null) ? name : masked;
            String body = resolved.body == null ? "" : resolved.body;

            JSONObject json = new JSONObject();
            json.put("name", name == null ? JSONObject.NULL : name);
            json.put("masked", masked);
            json.put("at", CallLogRepository.formatIso8601(resolved.dateMillis));
            json.put("body", body);
            // 便D追記（design.md「答えの作り方を端末側に寄せる」）: 受付の
            // 汎用の経路がそのまま答えにするための日本語文。全文はここでは
            // 伏せない（道具の目的どおり）。
            json.put("text", who + " からのSMS（" + CallLogRepository.formatIso8601(resolved.dateMillis)
                    + "）の全文:\n" + body);
            return json;
        } catch (ToolException e) {
            throw e;
        } catch (SecurityException e) {
            throw new ToolException(403, ERROR_PERMISSION_DENIED);
        } catch (Exception e) {
            Log.e(TAG, "read sms full failed", e);
            throw new ToolException(500, "SMS全文の取得に失敗しました。しばらくしてからもう一度お試しください。");
        }
    }
}
