package jp.salesanchor.phonesecretary;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

/** 再起動後にSecretaryServiceを起動し直すための受信口。 */
public class BootReceiver extends BroadcastReceiver {

    @Override
    public void onReceive(Context context, Intent intent) {
        if (intent == null) {
            return;
        }
        if (Intent.ACTION_BOOT_COMPLETED.equals(intent.getAction())) {
            context.startService(new Intent(context, SecretaryService.class));
        }
    }
}
