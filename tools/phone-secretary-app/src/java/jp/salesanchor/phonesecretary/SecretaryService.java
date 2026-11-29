package jp.salesanchor.phonesecretary;

import android.app.Notification;
import android.app.Service;
import android.content.Intent;
import android.os.IBinder;
import android.util.Log;

import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.net.ServerSocket;
import java.net.Socket;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * フォアグラウンドサービス本体。127.0.0.1:8781 にのみbindするHTTPサーバを建てる
 * （0.0.0.0には絶対にbindしない）。外部ライブラリは使わず標準ライブラリのみでHTTP/1.1
 * を自前処理する（4本の固定スレッドプールで接続を処理）。
 */
public class SecretaryService extends Service {

    private static final String TAG = "SAPhoneSecretary";
    private static final String CHANNEL_ID = "phone_secretary_watch";
    private static final int NOTIFICATION_ID = 1;
    private static final int PORT = 8781;
    private static final int WORKER_THREADS = 4;

    private static volatile boolean running;

    private ServerSocket serverSocket;
    private ExecutorService executor;
    private Thread acceptThread;
    private volatile boolean accepting;

    // ADR-1094: 受付（VPS）へ「取りに行く」専用スレッド1本。
    private CloudLinkWorker cloudLinkWorker;
    private Thread cloudLinkThread;

    static boolean isRunning() {
        return running;
    }

    @Override
    public void onCreate() {
        super.onCreate();
        running = true;

        NotificationCompat.ensureChannel(this, CHANNEL_ID, getString(R.string.app_name));
        Notification notification = NotificationCompat.newBuilder(this, CHANNEL_ID)
                .setContentTitle(getString(R.string.app_name))
                .setContentText(getString(R.string.watch_notification_text))
                .setSmallIcon(android.R.drawable.ic_dialog_info)
                .setOngoing(true)
                .build();
        startForeground(NOTIFICATION_ID, notification);

        // 初回起動時にトークン・ソルトを確定させておく（失敗した場合は早期にログへ残す）。
        SecretFiles.getOrCreateToken();
        SecretFiles.getOrCreateSalt();

        startServer();
        startCloudLink();
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        if (serverSocket == null) {
            startServer();
        }
        startCloudLink();
        return START_STICKY;
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }

    @Override
    public void onDestroy() {
        running = false;
        accepting = false;
        if (serverSocket != null) {
            try {
                serverSocket.close();
            } catch (Exception e) {
                Log.w(TAG, "server socket close failed: " + e);
            }
            serverSocket = null;
        }
        if (executor != null) {
            executor.shutdownNow();
            executor = null;
        }
        stopCloudLink();
        super.onDestroy();
    }

    private void startCloudLink() {
        if (cloudLinkThread != null) {
            return;
        }
        cloudLinkWorker = new CloudLinkWorker(getApplicationContext());
        cloudLinkThread = new Thread(cloudLinkWorker, "phone-secretary-cloud-link");
        cloudLinkThread.setDaemon(true);
        cloudLinkThread.start();
    }

    private void stopCloudLink() {
        if (cloudLinkWorker != null) {
            cloudLinkWorker.stop();
        }
        if (cloudLinkThread != null) {
            // 割り込みで抜ける（sleep中のThread.sleepをInterruptedExceptionで止める）。
            cloudLinkThread.interrupt();
            cloudLinkThread = null;
        }
        cloudLinkWorker = null;
    }

    private void startServer() {
        try {
            ServerSocket socket = new ServerSocket();
            // 127.0.0.1専用。0.0.0.0や他のアドレスには絶対にbindしない。
            socket.bind(new InetSocketAddress(InetAddress.getByName("127.0.0.1"), PORT));
            serverSocket = socket;
        } catch (Exception e) {
            Log.e(TAG, "failed to bind 127.0.0.1:" + PORT, e);
            return;
        }

        executor = Executors.newFixedThreadPool(WORKER_THREADS);
        accepting = true;

        final SecretaryService self = this;
        acceptThread = new Thread(new Runnable() {
            @Override
            public void run() {
                while (accepting) {
                    try {
                        Socket client = serverSocket.accept();
                        executor.execute(new ConnectionHandler(self.getApplicationContext(), client));
                    } catch (Exception e) {
                        if (accepting) {
                            Log.w(TAG, "accept failed: " + e);
                        }
                    }
                }
            }
        }, "phone-secretary-accept");
        acceptThread.setDaemon(true);
        acceptThread.start();
    }
}
