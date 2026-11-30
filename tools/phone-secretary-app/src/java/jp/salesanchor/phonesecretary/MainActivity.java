package jp.salesanchor.phonesecretary;

import android.Manifest;
import android.app.Activity;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Bundle;
import android.provider.Settings;
import android.view.View;
import android.widget.Button;
import android.widget.TextView;

import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.Locale;
import java.util.TimeZone;

/** 最小限の操作画面。電話番号は表示しない。 */
public class MainActivity extends Activity {

    private static final int REQUEST_CODE_PERMISSIONS = 1001;

    private TextView statusText;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.activity_main);

        statusText = (TextView) findViewById(R.id.status_text);

        Button requestPermissionsButton = (Button) findViewById(R.id.request_permissions_button);
        requestPermissionsButton.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                requestPermissions(
                        new String[]{
                                Manifest.permission.READ_CALL_LOG,
                                Manifest.permission.READ_CONTACTS,
                                // ADR-1094 便D: recent_sms/read_sms_full/send_sms のために追加。
                                Manifest.permission.READ_SMS,
                                Manifest.permission.SEND_SMS,
                        },
                        REQUEST_CODE_PERMISSIONS);
            }
        });

        Button startServiceButton = (Button) findViewById(R.id.start_service_button);
        startServiceButton.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                startService(new Intent(MainActivity.this, SecretaryService.class));
                refreshStatus();
            }
        });

        Button ignoreBatteryButton = (Button) findViewById(R.id.ignore_battery_button);
        ignoreBatteryButton.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                requestIgnoreBatteryOptimizations();
            }
        });

        // 画面を開いた時点で見張りを立てる。毎回ボタンを押す手間と、
        // 「押し忘れたまま動いているつもりになる」故障要因を無くすため。
        // 起動後はBootReceiverが受け持つので、押すのは異常時のやり直しだけになる。
        startService(new Intent(this, SecretaryService.class));
    }

    @Override
    protected void onResume() {
        super.onResume();
        refreshStatus();
    }

    @Override
    public void onRequestPermissionsResult(int requestCode, String[] permissions, int[] grantResults) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults);
        refreshStatus();
    }

    private void requestIgnoreBatteryOptimizations() {
        try {
            Intent intent = new Intent(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS);
            intent.setData(Uri.parse("package:" + getPackageName()));
            startActivity(intent);
        } catch (Exception e) {
            // 端末によってはこの設定画面を持たない場合がある。クラッシュさせない。
        }
    }

    private void refreshStatus() {
        boolean callLogGranted =
                checkSelfPermission(Manifest.permission.READ_CALL_LOG) == PackageManager.PERMISSION_GRANTED;
        boolean contactsGranted =
                checkSelfPermission(Manifest.permission.READ_CONTACTS) == PackageManager.PERMISSION_GRANTED;
        boolean readSmsGranted =
                checkSelfPermission(Manifest.permission.READ_SMS) == PackageManager.PERMISSION_GRANTED;
        boolean sendSmsGranted =
                checkSelfPermission(Manifest.permission.SEND_SMS) == PackageManager.PERMISSION_GRANTED;
        boolean serviceRunning = SecretaryService.isRunning();

        StringBuilder sb = new StringBuilder();
        sb.append(getString(serviceRunning
                ? R.string.status_service_running
                : R.string.status_service_stopped)).append('\n');
        sb.append(getString(callLogGranted
                ? R.string.status_call_log_granted
                : R.string.status_call_log_denied)).append('\n');
        sb.append(getString(contactsGranted
                ? R.string.status_contacts_granted
                : R.string.status_contacts_denied)).append('\n');
        // ADR-1094 便D（SMSの確認と返信）。
        sb.append(getString(readSmsGranted
                ? R.string.status_read_sms_granted
                : R.string.status_read_sms_denied)).append('\n');
        sb.append(getString(sendSmsGranted
                ? R.string.status_send_sms_granted
                : R.string.status_send_sms_denied)).append('\n');
        sb.append(getString(R.string.status_token_path_format,
                SecretFiles.BASE_DIR.getAbsolutePath() + "/token.txt")).append('\n');

        // ADR-1094: 受付（VPS）へ「取りに行く」の状態。cloud.jsonの中身（prefix・
        // device_token）は表示しない。表示するのはファイルの場所と状態文のみ。
        CloudConfig cloudConfig = CloudConfig.load();
        sb.append(cloudConfig.configured()
                ? getString(R.string.status_cloud_config_present)
                : getString(R.string.status_cloud_config_missing)).append('\n');
        sb.append(getString(R.string.status_cloud_config_path_format,
                CloudConfig.file().getAbsolutePath())).append('\n');
        sb.append(getString(R.string.status_cloud_link_format,
                CloudLinkWorker.Status.statusText())).append('\n');

        long lastPulledAtMillis = CloudLinkWorker.Status.lastPulledAtMillis();
        String lastPulledText = lastPulledAtMillis > 0
                ? formatJst(lastPulledAtMillis)
                : getString(R.string.status_cloud_last_pulled_never);
        sb.append(getString(R.string.status_cloud_last_pulled_format, lastPulledText)).append('\n');
        sb.append(getString(R.string.status_cloud_failures_format,
                CloudLinkWorker.Status.consecutiveFailures()));

        statusText.setText(sb.toString());
    }

    /** "11/29 15:04" 形式（JST）。 */
    private static String formatJst(long millis) {
        SimpleDateFormat sdf = new SimpleDateFormat("MM/dd HH:mm", Locale.JAPAN);
        sdf.setTimeZone(TimeZone.getTimeZone("Asia/Tokyo"));
        return sdf.format(new Date(millis));
    }
}
