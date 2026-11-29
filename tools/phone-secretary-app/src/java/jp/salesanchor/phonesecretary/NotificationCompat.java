package jp.salesanchor.phonesecretary;

import android.app.Notification;
import android.content.Context;
import android.os.Build;
import android.util.Log;

import java.lang.reflect.Constructor;
import java.lang.reflect.Method;

/**
 * NotificationChannel(API26+)への対応をリフレクションで行う小さなシム。このビルド
 * 環境のandroid.jarはminSdk23に合わせてAPI23固定のため、NotificationChannelクラスや
 * Notification.Builder#setChannelId(String)を直接参照できない。実機（Android 16 =
 * API26+）ではチャンネルが無いと通知が出ないため、リフレクションでAPI26+のときだけ
 * チャンネルを作る（line-auto-export-appのNotificationCompat.javaと同じ方式）。
 */
final class NotificationCompat {

    private static final String TAG = "SAPhoneSecretary";

    // NotificationManager.IMPORTANCE_DEFAULT（定数自体はAPI26+のstubにしか無い）。
    private static final int IMPORTANCE_DEFAULT = 3;

    private NotificationCompat() {
    }

    static void ensureChannel(Context context, String channelId, CharSequence channelName) {
        ensureChannel(context, channelId, channelName, IMPORTANCE_DEFAULT, false);
    }

    /**
     * 重要度・音と振動を指定できる版。承認チャネル（phone_secretary_approval）は
     * 常駐通知のチャネル（phone_secretary_watch、IMPORTANCE_DEFAULT）とは別に、
     * IMPORTANCE_HIGH＋音と振動ありで作る。
     */
    static void ensureChannel(
            Context context, String channelId, CharSequence channelName,
            int importance, boolean soundAndVibration) {
        if (Build.VERSION.SDK_INT < 26) {
            return;
        }
        try {
            Object notificationManager = context.getSystemService(Context.NOTIFICATION_SERVICE);
            Class<?> channelClass = Class.forName("android.app.NotificationChannel");
            Constructor<?> channelCtor =
                    channelClass.getConstructor(String.class, CharSequence.class, int.class);
            Object channel = channelCtor.newInstance(channelId, channelName, importance);
            if (soundAndVibration) {
                Method enableVibration = channelClass.getMethod("enableVibration", boolean.class);
                enableVibration.invoke(channel, true);
                Method setVibrationPattern = channelClass.getMethod("setVibrationPattern", long[].class);
                setVibrationPattern.invoke(channel, new Object[]{new long[]{0L, 300L, 200L, 300L}});
                // サウンドはNotificationChannelの既定（通知音あり）のままにする。
            }
            Method createChannel = notificationManager.getClass()
                    .getMethod("createNotificationChannel", channelClass);
            createChannel.invoke(notificationManager, channel);
        } catch (ReflectiveOperationException e) {
            Log.w(TAG, "notification channel setup skipped: " + e);
        }
    }

    static Notification.Builder newBuilder(Context context, String channelId) {
        @SuppressWarnings("deprecation")
        Notification.Builder builder = new Notification.Builder(context);
        if (Build.VERSION.SDK_INT >= 26) {
            try {
                Method setChannelId = Notification.Builder.class.getMethod("setChannelId", String.class);
                setChannelId.invoke(builder, channelId);
            } catch (ReflectiveOperationException e) {
                Log.w(TAG, "setChannelId skipped: " + e);
            }
        }
        return builder;
    }
}
