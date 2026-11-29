package jp.salesanchor.phonesecretary;

import android.app.Notification;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.net.Uri;
import android.util.Log;

/**
 * かけ直し用の通知。前景サービスからのstartActivity(ACTION_DIAL)はAndroidの背景起動
 * 制限で黙って止まることがある（2026-11-29実機ログで確認・例外は飛ばないためアプリは
 * 成功したと思い込む）ため、call_backはいつもこの通知を出す。通知のタップは人の操作
 * なので背景起動の制限にかからず、必ず電話アプリを番号入りで開ける。
 *
 * 通知チャネルphone_secretary_callback（重要度HIGH・音と振動あり）は、常駐通知の
 * phone_secretary_watch（ID=1）・承認通知のphone_secretary_approval（ID=2）とは別の
 * 3本目。通知IDは固定3。生の電話番号は通知の文字には一切出さない
 * （PendingIntentの中のtel:URIにのみ入れる）。
 */
final class CallbackNotifier {

    private static final String TAG = "SAPhoneSecretary";
    private static final String CHANNEL_ID = "phone_secretary_callback";
    // NotificationManager.IMPORTANCE_HIGH（定数自体はAPI26+のstubにしか無いためリテラルで持つ）。
    private static final int IMPORTANCE_HIGH = 4;
    // 常駐通知(ID=1)・承認通知(ID=2)とは別固定ID。
    private static final int NOTIFICATION_ID = 3;

    private CallbackNotifier() {
    }

    /**
     * かけ直し通知を出す。name/maskedは表示用（nameが無ければmaskedのみ）、
     * rawNumberはPendingIntentのtel:URIにのみ使う（通知の文字には出さない）。
     * 失敗しても例外は投げない（道具自体は止めない。Log.wのみ）。
     */
    static void notify(Context context, String name, String masked, String rawNumber) {
        try {
            NotificationCompat.ensureChannel(
                    context, CHANNEL_ID, context.getString(R.string.callback_channel_name),
                    IMPORTANCE_HIGH, true);

            String text = (name == null || name.length() == 0)
                    ? context.getString(R.string.callback_notification_text_masked_only_format, masked)
                    : context.getString(
                            R.string.callback_notification_text_with_name_format, name, masked);

            Intent intent = new Intent(Intent.ACTION_DIAL,
                    Uri.parse("tel:" + Uri.encode(rawNumber)));
            intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            PendingIntent pendingIntent = PendingIntent.getActivity(
                    context, 0, intent, PendingIntent.FLAG_UPDATE_CURRENT);

            Notification notification = NotificationCompat.newBuilder(context, CHANNEL_ID)
                    .setContentTitle(context.getString(R.string.callback_notification_title))
                    .setContentText(text)
                    .setSmallIcon(android.R.drawable.ic_dialog_info)
                    .setContentIntent(pendingIntent)
                    .setAutoCancel(true)
                    .build();

            NotificationManager manager =
                    (NotificationManager) context.getSystemService(Context.NOTIFICATION_SERVICE);
            if (manager != null) {
                manager.notify(NOTIFICATION_ID, notification);
            }
        } catch (Exception e) {
            Log.w(TAG, "callback notification failed: " + e);
        }
    }
}
