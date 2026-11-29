package jp.salesanchor.phonesecretary;

import android.content.Context;
import android.util.Log;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/**
 * label_caller: id と label（important/noise/clear）を受け取り、ラベルを保存する。
 *
 * 名乗りは移植元（backend/app/ops/phone_secretary/server.py の旧
 * TOOL_LABEL_CALLER）からそのまま移した（ADR-1094 便A）。
 */
final class LabelCallerTool extends Tool {

    private static final String TAG = "SAPhoneSecretary";

    private static final String ERROR_PERMISSION_DENIED =
            "通話履歴を読む権限が許可されていません。アプリを開いて権限を許可してください。";
    private static final String ERROR_ID_REQUIRED =
            "id を指定してください。missed_calls の結果にある [id: ...] を渡してください。";
    private static final String ERROR_ID_NOT_FOUND =
            "その id の相手が見つかりませんでした。もう一度 missed_calls から選び直してください。";
    private static final String ERROR_LABEL_INVALID =
            "label は important（重要） / noise（雑音） / clear（ラベル解除） の"
                    + "いずれかで指定してください。";

    private static final String TITLE = "Label a caller";

    private static final String DESCRIPTION =
            "Marks a caller (identified by id, from missed_calls) as 'important' "
                    + "(always show by name), 'noise' (routine/spam — fold into the noise "
                    + "count), or 'clear' (remove any existing label). Use this when the "
                    + "user wants to remember a caller as important, or to stop a number "
                    + "from showing up for review. Requires the id from a recent "
                    + "missed_calls call; raw phone numbers are never passed in or "
                    + "returned. "
                    + "（相手を『重要』『雑音』『ラベル解除』のいずれかに分類する。idは"
                    + "missed_callsで取得したものを使う。）";

    LabelCallerTool() {
        super("label_caller", TITLE, DESCRIPTION, buildInputSchema(),
                /* readOnlyHint= */ false,
                /* destructiveHint= */ false,
                /* idempotentHint= */ true,
                /* openWorldHint= */ false,
                /* requiresHuman= */ false);
    }

    private static JSONObject buildInputSchema() {
        try {
            JSONObject idProperty = new JSONObject();
            idProperty.put("type", "string");
            idProperty.put(
                    "description", "The caller id returned by missed_calls (e.g. 'c_ab12cd34').");

            JSONObject labelProperty = new JSONObject();
            labelProperty.put("type", "string");
            labelProperty.put("enum", new JSONArray().put("important").put("noise").put("clear"));
            labelProperty.put(
                    "description",
                    "important: always show by name. noise: routine/spam, "
                            + "folded into the noise count. clear: remove the label.");

            JSONObject properties = new JSONObject();
            properties.put("id", idProperty);
            properties.put("label", labelProperty);

            JSONObject schema = new JSONObject();
            schema.put("type", "object");
            schema.put("properties", properties);
            schema.put("required", new JSONArray().put("id").put("label"));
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
        String label = arguments != null ? arguments.optString("label", "") : "";
        if (id.length() == 0) {
            throw new ToolException(400, ERROR_ID_REQUIRED);
        }
        if (!"important".equals(label) && !"noise".equals(label) && !"clear".equals(label)) {
            throw new ToolException(400, ERROR_LABEL_INVALID);
        }
        try {
            String salt = SecretFiles.getOrCreateSalt();
            CallIdResolver.ResolvedNumber resolved = CallIdResolver.resolveNumberById(context, id, salt);
            if (resolved == null) {
                throw new ToolException(404, ERROR_ID_NOT_FOUND);
            }
            LabelStore.setLabel(context, resolved.normalizedNumber, label);
            JSONObject json = new JSONObject();
            json.put("saved", true);
            return json;
        } catch (ToolException e) {
            throw e;
        } catch (SecurityException e) {
            throw new ToolException(403, ERROR_PERMISSION_DENIED);
        } catch (Exception e) {
            Log.e(TAG, "label save failed", e);
            throw new ToolException(500, "ラベルの保存に失敗しました。しばらくしてからもう一度お試しください。");
        }
    }
}
