package jp.salesanchor.phonesecretary;

import android.app.Activity;
import android.content.Intent;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.util.Log;
import android.view.View;
import android.widget.Button;
import android.widget.TextView;

import org.json.JSONObject;

import java.text.SimpleDateFormat;
import java.util.Calendar;
import java.util.Date;
import java.util.HashMap;
import java.util.Locale;
import java.util.Map;
import java.util.TimeZone;

/**
 * 承認待ちの画面。ADR-1094の要件通り3点を必ず出す:
 *   1. 相手の名乗り（client_name）＋「これは相手が自分で名乗った名前です」の注意書き
 *   2. 求めている権限（scope）
 *   3. 要求時刻（created_at、JST）＋残り時間のカウントダウン
 * 期限の正本は受付だけ（端末に決め打ちを持たない）。残り時間は
 * CloudLinkWorkerが受付のexpires_in_secondsから計算したEXTRA_DEADLINE_MILLIS
 * （端末の時計での絶対時刻）をIntentで受け取り、それを表示するだけにする。
 * ボタン「許可」「拒否」を押したら裏のスレッドでdevice/approveを送り、結果を画面に
 * 出して閉じる。電話番号は画面にも通知にも一切出さない。
 */
public class ApprovalActivity extends Activity {

    private static final String TAG = "SAPhoneSecretary";
    static final String EXTRA_JOB_JSON = "job_json";
    // 端末の時計での絶対時刻（long）。CloudLinkWorkerが受付のexpires_in_secondsを
    // 受け取った時刻を起点に計算する。0以下・未指定なら期限不明。
    static final String EXTRA_DEADLINE_MILLIS = "deadline_millis";
    private static final TimeZone JST = TimeZone.getTimeZone("Asia/Tokyo");
    private static final long COUNTDOWN_TICK_MS = 1000L;

    private static final Map<String, String> SCOPE_JA = new HashMap<String, String>();

    static {
        SCOPE_JA.put("calls:read", "不在着信の読み取り・かけ直しの準備・ラベル付け");
    }

    private final Handler handler = new Handler(Looper.getMainLooper());

    private final Runnable countdownRunnable = new Runnable() {
        @Override
        public void run() {
            updateCountdown();
        }
    };

    private String approvalId;
    private long deadlineMillis;
    private boolean decided;

    private TextView clientNameText;
    private TextView scopeText;
    private TextView requestedAtText;
    private TextView countdownText;
    private TextView resultText;
    private Button allowButton;
    private Button denyButton;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.activity_approval);

        clientNameText = (TextView) findViewById(R.id.approval_client_name);
        scopeText = (TextView) findViewById(R.id.approval_scope);
        requestedAtText = (TextView) findViewById(R.id.approval_requested_at);
        countdownText = (TextView) findViewById(R.id.approval_countdown);
        resultText = (TextView) findViewById(R.id.approval_result);
        allowButton = (Button) findViewById(R.id.approval_allow_button);
        denyButton = (Button) findViewById(R.id.approval_deny_button);

        Intent intent = getIntent();
        String jobJson = intent != null ? intent.getStringExtra(EXTRA_JOB_JSON) : null;
        if (!bindJob(jobJson)) {
            finish();
            return;
        }
        deadlineMillis = intent != null ? intent.getLongExtra(EXTRA_DEADLINE_MILLIS, 0L) : 0L;

        allowButton.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                decide("allow");
            }
        });
        denyButton.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                decide("deny");
            }
        });
    }

    /**
     * 開いたままのこの画面に、別の（新しい）承認の通知がタップされて届いたとき。
     * 古い承認のまま「許可」を押させないよう、中身を入れ替えて押せる状態に戻す。
     */
    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        if (intent == null) {
            return;
        }
        setIntent(intent);
        handler.removeCallbacks(countdownRunnable);
        String jobJson = intent.getStringExtra(EXTRA_JOB_JSON);
        if (!bindJob(jobJson)) {
            return;
        }
        deadlineMillis = intent.getLongExtra(EXTRA_DEADLINE_MILLIS, 0L);
        decided = false;
        resultText.setText("");
        setButtonsEnabled(true);
        updateCountdown();
    }

    @Override
    protected void onResume() {
        super.onResume();
        updateCountdown();
    }

    @Override
    protected void onPause() {
        super.onPause();
        handler.removeCallbacks(countdownRunnable);
    }

    private boolean bindJob(String jobJson) {
        if (jobJson == null) {
            return false;
        }
        try {
            JSONObject job = new JSONObject(jobJson);
            approvalId = job.optString("id", "");
            if (approvalId.length() == 0) {
                return false;
            }

            JSONObject arguments = job.optJSONObject("arguments");
            if (arguments == null) {
                arguments = new JSONObject();
            }
            String clientName = arguments.optString("client_name", "");
            if (clientName.length() == 0) {
                clientName = getString(R.string.approval_client_name_unknown);
            }
            String scope = arguments.optString("scope", "");
            String scopeJa = SCOPE_JA.get(scope);

            long createdAtMillis = parseIso8601(job.optString("created_at", ""));
            long effectiveCreatedAtMillis = createdAtMillis > 0 ? createdAtMillis : System.currentTimeMillis();

            clientNameText.setText(getString(R.string.approval_client_name_format, clientName));
            scopeText.setText(getString(
                    R.string.approval_scope_format, scopeJa != null ? scopeJa : scope));
            requestedAtText.setText(getString(
                    R.string.approval_requested_at_format, formatJst(effectiveCreatedAtMillis)));
            return true;
        } catch (Exception e) {
            Log.e(TAG, "approval job parse failed", e);
            return false;
        }
    }

    private void updateCountdown() {
        if (decided) {
            return;
        }
        if (deadlineMillis <= 0) {
            // 受付から残り秒数が届いていない（期限不明）。数字は出さず案内文言
            // のみ出す。本当の期限判定は受付（_maybe_expire）が行うので、
            // ここではボタンは押せるままにする。
            countdownText.setText(getString(R.string.approval_countdown_unknown));
            return;
        }
        long remainingMs = deadlineMillis - System.currentTimeMillis();
        if (remainingMs <= 0) {
            countdownText.setText(getString(R.string.approval_expired));
            setButtonsEnabled(false);
            CloudLinkWorker.Status.setAwaitingApproval(false);
            return;
        }
        long remainingSeconds = (remainingMs + 999) / 1000;
        countdownText.setText(getString(R.string.approval_countdown_format, remainingSeconds));
        handler.postDelayed(countdownRunnable, COUNTDOWN_TICK_MS);
    }

    private void setButtonsEnabled(boolean enabled) {
        allowButton.setEnabled(enabled);
        denyButton.setEnabled(enabled);
    }

    private void decide(final String decision) {
        if (decided) {
            return;
        }
        decided = true;
        setButtonsEnabled(false);
        handler.removeCallbacks(countdownRunnable);
        resultText.setText(getString(R.string.approval_sending));

        final android.content.Context appContext = getApplicationContext();
        new Thread(new Runnable() {
            @Override
            public void run() {
                final String message = sendDecision(appContext, decision);
                handler.post(new Runnable() {
                    @Override
                    public void run() {
                        resultText.setText(message);
                        ApprovalManager.cancel(appContext);
                        CloudLinkWorker.Status.setAwaitingApproval(false);
                        handler.postDelayed(new Runnable() {
                            @Override
                            public void run() {
                                finish();
                            }
                        }, 1500L);
                    }
                });
            }
        }, "approval-decide").start();
    }

    private String sendDecision(android.content.Context appContext, String decision) {
        CloudConfig config = CloudConfig.load();
        if (!config.configured()) {
            return getString(R.string.approval_result_unconfigured);
        }
        JSONObject body = new JSONObject();
        try {
            body.put("id", approvalId);
            body.put("decision", decision);
        } catch (Exception e) {
            return getString(R.string.approval_result_internal_error);
        }
        CloudClient.Result result =
                CloudClient.post(appContext, config.approveUrl(), config.token(), body.toString());
        if (result.isFailure()) {
            return getString(R.string.approval_result_network_error);
        }
        if (result.status == 200) {
            return "allow".equals(decision)
                    ? getString(R.string.approval_result_allowed)
                    : getString(R.string.approval_result_denied);
        }
        if (result.status == 410) {
            return getString(R.string.approval_result_expired);
        }
        if (result.status == 404) {
            return getString(R.string.approval_result_not_found);
        }
        return getString(R.string.approval_result_unexpected_format, result.status);
    }

    /**
     * 受付が返すISO8601（JST、例: "2026-11-29T15:04:00.123456+09:00"）を解釈する。
     * 秒以下の小数部があっても・タイムゾーンがコロン付きでも読めるようにする。
     * 解釈できない場合は-1。
     */
    private static long parseIso8601(String value) {
        if (value == null || value.length() < 19) {
            return -1;
        }
        try {
            int tIndex = value.indexOf('T');
            if (tIndex < 0) {
                return -1;
            }
            int tzIndex = -1;
            for (int i = tIndex + 1; i < value.length(); i++) {
                char c = value.charAt(i);
                if (c == '+' || c == '-') {
                    tzIndex = i;
                    break;
                }
            }
            String datePart = tzIndex >= 0 ? value.substring(0, tzIndex) : value;
            String tzPart = tzIndex >= 0 ? value.substring(tzIndex) : "+0000";

            int dot = datePart.indexOf('.');
            if (dot >= 0) {
                datePart = datePart.substring(0, dot);
            }
            // SimpleDateFormatの"Z"は"+0900"形式（コロン無し）を要求する。
            String tzNormalized = tzPart.replace(":", "");

            SimpleDateFormat sdf = new SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ssZ", Locale.JAPAN);
            Date date = sdf.parse(datePart + tzNormalized);
            return date != null ? date.getTime() : -1;
        } catch (Exception e) {
            return -1;
        }
    }

    /** "11月29日 15時04分" 形式（JST）。 */
    private static String formatJst(long millis) {
        Calendar cal = Calendar.getInstance(JST);
        cal.setTimeInMillis(millis);
        int month = cal.get(Calendar.MONTH) + 1;
        int day = cal.get(Calendar.DAY_OF_MONTH);
        int hour = cal.get(Calendar.HOUR_OF_DAY);
        int minute = cal.get(Calendar.MINUTE);
        return String.format(Locale.JAPAN, "%d月%d日 %d時%02d分", month, day, hour, minute);
    }
}
