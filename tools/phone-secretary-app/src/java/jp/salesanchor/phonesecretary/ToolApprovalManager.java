package jp.salesanchor.phonesecretary;

import android.app.Notification;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.util.Log;

import org.json.JSONObject;

/**
 * ADR-1094 便B: requires_human な道具の承認待ちを通知にする。
 *
 * OAuth の承認（ApprovalManager・鍵を出す）とは、通知チャネル
 * （phone_secretary_tool_approval）・通知ID（3。ApprovalManagerのID=2とは別）・
 * アイコン（ic_dialog_alert＝注意喚起。OAuthはic_dialog_info）・文言のすべてを
 * 分ける（押し間違い防止。見た目で区別できるようにする設計）。電話番号は
 * 通知にも一切出さない。
 */
final class ToolApprovalManager {

    private static final String TAG = "SAPhoneSecretary";
    private static final String CHANNEL_ID = "phone_secretary_tool_approval";
    // NotificationManager.IMPORTANCE_HIGH（定数自体はAPI26+のstubにしか無いためリテラルで持つ）。
    private static final int IMPORTANCE_HIGH = 4;
    // ApprovalManagerの常駐通知(ID=1)・OAuth承認(ID=2)とは別固定ID。
    private static final int NOTIFICATION_ID = 3;

    private ToolApprovalManager() {
    }

    /**
     * 危ない操作の承認待ちを通知する。タップでToolApprovalActivityを開く。
     * summary は道具自身が作った「何をしようとしているか」の日本語1行
     * （正本は端末の Tool#approvalSummary）。deadlineMillis は端末の時計での
     * 絶対時刻（受付の expires_in_seconds を受け取った時刻を起点に変換済み）。
     * 0以下なら期限不明。
     */
    static void show(Context context, JSONObject job, long deadlineMillis, String summary) {
        JSONObject arguments = job.optJSONObject("arguments");
        if (arguments == null) {
            arguments = new JSONObject();
        }
        String clientName = arguments.optString("client_name", "");
        if (clientName.length() == 0) {
            clientName = context.getString(R.string.approval_client_name_unknown);
        }

        ensureToolApprovalChannel(context);

        Intent intent = new Intent(context, ToolApprovalActivity.class);
        intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        intent.putExtra(ToolApprovalActivity.EXTRA_JOB_JSON, job.toString());
        intent.putExtra(ToolApprovalActivity.EXTRA_DEADLINE_MILLIS, deadlineMillis);
        intent.putExtra(ToolApprovalActivity.EXTRA_SUMMARY, summary);

        PendingIntent pendingIntent = PendingIntent.getActivity(
                context, 0, intent, PendingIntent.FLAG_UPDATE_CURRENT);

        Notification notification = NotificationCompat.newBuilder(context, CHANNEL_ID)
                .setContentTitle(context.getString(R.string.tool_approval_notification_title))
                .setContentText(context.getString(R.string.tool_approval_notification_text_format, clientName))
                .setSmallIcon(android.R.drawable.ic_dialog_alert)
                .setContentIntent(pendingIntent)
                .setAutoCancel(true)
                .build();

        notify(context, notification);
    }

    static void cancel(Context context) {
        try {
            NotificationManager manager =
                    (NotificationManager) context.getSystemService(Context.NOTIFICATION_SERVICE);
            if (manager != null) {
                manager.cancel(NOTIFICATION_ID);
            }
        } catch (Exception e) {
            Log.w(TAG, "tool approval notification cancel failed: " + e);
        }
    }

    private static void ensureToolApprovalChannel(Context context) {
        NotificationCompat.ensureChannel(
                context, CHANNEL_ID, context.getString(R.string.tool_approval_channel_name),
                IMPORTANCE_HIGH, true);
    }

    private static void notify(Context context, Notification notification) {
        try {
            NotificationManager manager =
                    (NotificationManager) context.getSystemService(Context.NOTIFICATION_SERVICE);
            if (manager != null) {
                manager.notify(NOTIFICATION_ID, notification);
            }
        } catch (Exception e) {
            Log.e(TAG, "tool approval notification failed", e);
        }
    }
}
