package jp.salesanchor.phonesecretary;

import android.app.KeyguardManager;
import android.content.Context;
import android.content.Intent;
import android.net.Uri;
import android.os.PowerManager;
import android.util.Log;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/**
 * call_back: id を受け取り、電話アプリを番号入りで開く（発信はしない。
 * ACTION_DIALのみ使用・ACTION_CALLは使わない＝発信ボタンは人が押す）。
 *
 * 名乗りは移植元（backend/app/ops/phone_secretary/server.py の旧
 * TOOL_CALL_BACK）からそのまま移した（ADR-1094 便A）。
 */
final class CallBackTool extends Tool {

    private static final String TAG = "SAPhoneSecretary";

    private static final String ERROR_PERMISSION_DENIED =
            "通話履歴を読む権限が許可されていません。アプリを開いて権限を許可してください。";
    private static final String ERROR_ID_REQUIRED =
            "id を指定してください。missed_calls の結果にある [id: ...] を渡してください。";
    private static final String ERROR_ID_NOT_FOUND =
            "その id の相手が見つかりませんでした。もう一度 missed_calls から選び直してください。";

    private static final String TITLE = "Open dialer for a missed caller";

    private static final String DESCRIPTION =
            "Opens the phone app's dial screen pre-filled with the number for the "
                    + "caller identified by id (an id returned by missed_calls). Use this "
                    + "when the user wants to call someone back after reviewing missed "
                    + "calls. IMPORTANT: this does NOT place the call — it only opens the "
                    + "dial screen; the user must tap the call button themselves. Requires "
                    + "the id from a recent missed_calls call; raw phone numbers are never "
                    + "passed in or returned. "
                    + "（電話を発信するのではなく、番号入りで電話アプリを開くだけ。発信は"
                    + "本人がタップする。idはmissed_callsで取得したものを使う。）";

    CallBackTool() {
        super("call_back", TITLE, DESCRIPTION, buildInputSchema(),
                /* readOnlyHint= */ false,
                /* destructiveHint= */ false,
                /* idempotentHint= */ false,
                /* openWorldHint= */ false,
                /* requiresHuman= */ false);
    }

    private static JSONObject buildInputSchema() {
        try {
            JSONObject idProperty = new JSONObject();
            idProperty.put("type", "string");
            idProperty.put(
                    "description", "The caller id returned by missed_calls (e.g. 'c_ab12cd34').");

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

    @Override
    JSONObject execute(Context context, JSONObject arguments) throws ToolException {
        String id = arguments != null ? arguments.optString("id", "") : "";
        if (id.length() == 0) {
            throw new ToolException(400, ERROR_ID_REQUIRED);
        }
        try {
            String salt = SecretFiles.getOrCreateSalt();
            CallIdResolver.ResolvedNumber resolved = CallIdResolver.resolveNumberById(context, id, salt);
            if (resolved == null) {
                throw new ToolException(404, ERROR_ID_NOT_FOUND);
            }
            String name = ContactNameResolver.resolveName(
                    context, resolved.normalizedNumber, resolved.cachedName);
            String masked = PhoneNumberUtil.maskOrUnknown(resolved.normalizedNumber);

            // 2026-11-29実測: 前景サービスからのstartActivity(ACTION_DIAL)はAndroidの
            // 背景起動制限で黙って止まることがある（例外は飛ばない）。なので通知は
            // いつでも必ず出す（これが確実な道）。直接起動は「できるときだけ試す」
            // 追加の近道に位置づけを変える。
            CallbackNotifier.notify(context, name, masked, resolved.normalizedNumber);
            boolean opened = tryDirectOpen(context, resolved.normalizedNumber);

            JSONObject json = new JSONObject();
            json.put("opened", opened);
            json.put("notified", true);
            json.put("name", name == null ? JSONObject.NULL : name);
            json.put("masked", masked);
            return json;
        } catch (ToolException e) {
            throw e;
        } catch (SecurityException e) {
            throw new ToolException(403, ERROR_PERMISSION_DENIED);
        } catch (Exception e) {
            Log.e(TAG, "callback failed", e);
            throw new ToolException(500, "かけ直しの準備に失敗しました。しばらくしてからもう一度お試しください。");
        }
    }

    /**
     * 画面が点いていて鍵が外れているときだけ、ACTION_DIALの直接起動を試す
     * （ACTION_DIALのみ使用。ACTION_CALLは使わない＝発信ボタンは人が押す）。
     * 試さなかった・例外が出たときはfalseを返す（呼び出し元はこれを実態として
     * opened にそのまま使う。通知は既に別途出している）。
     */
    private static boolean tryDirectOpen(Context context, String normalizedNumber) {
        if (!isInteractiveAndUnlocked(context)) {
            return false;
        }
        try {
            Intent intent = new Intent(Intent.ACTION_DIAL,
                    Uri.parse("tel:" + Uri.encode(normalizedNumber)));
            intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            context.startActivity(intent);
            return true;
        } catch (Exception e) {
            Log.w(TAG, "direct dial open failed: " + e);
            return false;
        }
    }

    private static boolean isInteractiveAndUnlocked(Context context) {
        try {
            PowerManager powerManager =
                    (PowerManager) context.getSystemService(Context.POWER_SERVICE);
            KeyguardManager keyguardManager =
                    (KeyguardManager) context.getSystemService(Context.KEYGUARD_SERVICE);
            if (powerManager == null || keyguardManager == null) {
                return false;
            }
            // isKeyguardLockedはAPI22+。minSdk23なのでそのまま使える。
            return powerManager.isInteractive() && !keyguardManager.isKeyguardLocked();
        } catch (Exception e) {
            Log.w(TAG, "screen state check failed: " + e);
            return false;
        }
    }
}
