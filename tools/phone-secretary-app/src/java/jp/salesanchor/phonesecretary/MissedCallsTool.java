package jp.salesanchor.phonesecretary;

import android.content.Context;
import android.util.Log;

import org.json.JSONException;
import org.json.JSONObject;

/**
 * missed_calls: 引数なし。直近7日（既定）の不在着信の集計を返す。読み取り専用
 * （read_call_logのみ使う）。生の電話番号は返さない（マスク済みのみ）。
 *
 * 名乗り（description・inputSchema・annotations）は移植元
 * （backend/app/ops/phone_secretary/server.py の旧 TOOL_MISSED_CALLS）から
 * そのまま移した（ADR-1094 便A: 一覧の正本を端末側に移す）。
 */
final class MissedCallsTool extends Tool {

    private static final String TAG = "SAPhoneSecretary";

    private static final String ERROR_PERMISSION_DENIED =
            "通話履歴を読む権限が許可されていません。アプリを開いて権限を許可してください。";

    private static final String TITLE = "Missed calls (last 7 days)";

    private static final String DESCRIPTION =
            "Returns a voice-friendly Japanese summary of missed phone calls from "
                    + "the last 7 days, grouped into four categories: callers the user "
                    + "likely recognizes, callers that need a decision (a mobile/landline/"
                    + "unknown number with no 90-day history before this), numbers likely "
                    + "to be ads/sales calls (a toll-free/navidial/IP number with no 90-day "
                    + "history before this), and routine/noise numbers. Use this when the "
                    + "user asks about missed calls, who called, or whether they need to "
                    + "call anyone back. Takes no parameters. Read-only: it only reads call "
                    + "history on the device and never returns raw phone numbers (numbers "
                    + "are always masked). When reporting to the user, always include the "
                    + "counts of all four categories and today's count; never omit or "
                    + "summarize away the numbers. "
                    + "（直近7日の不在着信を、読み上げやすい日本語の要約にして返す。4区分"
                    + "（心当たり/要確認/広告営業の可能性/いつもの番号）。引数なし・読み取り"
                    + "専用。生の電話番号は出さない。）";

    MissedCallsTool() {
        super("missed_calls", TITLE, DESCRIPTION, buildInputSchema(),
                /* readOnlyHint= */ true,
                /* destructiveHint= */ false,
                /* idempotentHint= */ true,
                /* openWorldHint= */ false,
                /* requiresHuman= */ false);
    }

    private static JSONObject buildInputSchema() {
        try {
            JSONObject schema = new JSONObject();
            schema.put("type", "object");
            schema.put("properties", new JSONObject());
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
        try {
            return new JSONObject(CallLogRepository.buildMissedSummaryJson(context, days));
        } catch (SecurityException e) {
            throw new ToolException(403, ERROR_PERMISSION_DENIED);
        } catch (Exception e) {
            Log.e(TAG, "missed call summary failed", e);
            throw new ToolException(500, "不在着信の集計に失敗しました。しばらくしてからもう一度お試しください。");
        }
    }
}
