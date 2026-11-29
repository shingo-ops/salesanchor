package jp.salesanchor.phonesecretary;

import android.app.Notification;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.util.Log;

import org.json.JSONObject;

/**
 * 承認待ちの仕事票を通知にする。通知チャネルphone_secretary_approval（重要度HIGH・
 * 音と振動あり）は、既存の常駐通知のチャネル（phone_secretary_watch）とは別。
 * 通知IDは固定（新しい承認が来たら差し替える）。電話番号は通知にも一切出さない。
 */
final class ApprovalManager {

    private static final String TAG = "SAPhoneSecretary";
    private static final String CHANNEL_ID = "phone_secretary_approval";
    // NotificationManager.IMPORTANCE_HIGH（定数自体はAPI26+のstubにしか無いためリテラルで持つ）。
    private static final int IMPORTANCE_HIGH = 4;
    // SecretaryServiceの常駐通知（ID=1）とは別固定ID。
    private static final int NOTIFICATION_ID = 2;

    private ApprovalManager() {
    }

    /**
     * 承認待ちの仕事票を通知する。タップでApprovalActivityを開く。
     * deadlineMillisは端末の時計での絶対時刻（受付のexpires_in_secondsを
     * 受け取った時刻を起点に変換済み）。0以下なら期限不明。
     */
    static void show(Context context, JSONObject job, long deadlineMillis) {
        JSONObject arguments = job.optJSONObject("arguments");
        if (arguments == null) {
            arguments = new JSONObject();
        }
        String clientName = arguments.optString("client_name", "");
        if (clientName.length() == 0) {
            clientName = context.getString(R.string.approval_client_name_unknown);
        }

        ensureApprovalChannel(context);

        Intent intent = new Intent(context, ApprovalActivity.class);
        intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        intent.putExtra(ApprovalActivity.EXTRA_JOB_JSON, job.toString());
        intent.putExtra(ApprovalActivity.EXTRA_DEADLINE_MILLIS, deadlineMillis);

        PendingIntent pendingIntent = PendingIntent.getActivity(
                context, 0, intent, PendingIntent.FLAG_UPDATE_CURRENT);

        Notification notification = NotificationCompat.newBuilder(context, CHANNEL_ID)
                .setContentTitle(context.getString(R.string.approval_notification_title))
                .setContentText(context.getString(R.string.approval_notification_text_format, clientName))
                .setSmallIcon(android.R.drawable.ic_dialog_info)
                .setContentIntent(pendingIntent)
                .setAutoCancel(true)
                .build();

        notify(context, notification);
    }

    /** 端末の鍵が違う等、承認以外の単発通知もこのチャネルで出す。 */
    static void notifyPlain(Context context, String title, String text) {
        ensureApprovalChannel(context);
        Notification notification = NotificationCompat.newBuilder(context, CHANNEL_ID)
                .setContentTitle(title)
                .setContentText(text)
                .setSmallIcon(android.R.drawable.ic_dialog_info)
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
            Log.w(TAG, "approval notification cancel failed: " + e);
        }
    }

    private static void ensureApprovalChannel(Context context) {
        NotificationCompat.ensureChannel(
                context, CHANNEL_ID, context.getString(R.string.approval_channel_name),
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
            Log.e(TAG, "approval notification failed", e);
        }
    }
}
