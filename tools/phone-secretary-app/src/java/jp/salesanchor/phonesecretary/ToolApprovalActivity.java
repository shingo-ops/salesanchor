package jp.salesanchor.phonesecretary;

import android.app.Activity;
import android.content.Context;
import android.content.Intent;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.util.Log;
import android.view.View;
import android.widget.Button;
import android.widget.TextView;

import org.json.JSONObject;

/**
 * ADR-1094 便B: 危ない操作（requires_human な道具）の承認画面。
 *
 * 強制するのは端末（CloudLinkWorker#handleJob が Tool#requiresHuman() を見て
 * 実行前に止める）。この画面は「許可」を押したときだけ道具を実行し、
 * device/result を送る役目を持つ（CloudLinkWorker.runAndPostToolResult）。
 * 「拒否」は実行せずに device/result で拒否を即座に返す
 * （CloudLinkWorker.postToolDenied）。期限切れは何も送らない（受付自身の
 * SECRETARY_HUMAN_WAIT のタイムアウトが「人が許可しませんでした」を正直に
 * 答える＝OAuthの承認の期限切れと同じ作法。recon参照）。
 *
 * OAuthの承認（ApprovalActivity・鍵を出す）とは見た目で区別できるようにする
 * （押し間違い防止）: 背景色・通知チャネル・アイコン・文言をすべて分ける。
 * 出すのは4点だけ: 何をしようとしているか（道具が作った日本語1行）・
 * 誰の依頼か（脳の名乗り＋注意書き）・残り時間・許可/拒否。電話番号は
 * 画面にも通知にも一切表示しない。
 */
public class ToolApprovalActivity extends Activity {

    private static final String TAG = "SAPhoneSecretary";
    static final String EXTRA_JOB_JSON = "tool_job_json";
    // 端末の時計での絶対時刻（long）。CloudLinkWorkerが受付のexpires_in_secondsを
    // 受け取った時刻を起点に計算する。0以下・未指定なら期限不明。
    static final String EXTRA_DEADLINE_MILLIS = "tool_deadline_millis";
    // 「何をしようとしているか」の日本語1行（道具自身が作った文。正本は端末）。
    static final String EXTRA_SUMMARY = "tool_summary";
    private static final long COUNTDOWN_TICK_MS = 1000L;

    private final Handler handler = new Handler(Looper.getMainLooper());

    private final Runnable countdownRunnable = new Runnable() {
        @Override
        public void run() {
            updateCountdown();
        }
    };

    private JSONObject job;
    private long deadlineMillis;
    private boolean decided;

    private TextView summaryText;
    private TextView clientNameText;
    private TextView countdownText;
    private TextView resultText;
    private Button allowButton;
    private Button denyButton;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.activity_tool_approval);

        summaryText = (TextView) findViewById(R.id.tool_approval_summary);
        clientNameText = (TextView) findViewById(R.id.tool_approval_client_name);
        countdownText = (TextView) findViewById(R.id.tool_approval_countdown);
        resultText = (TextView) findViewById(R.id.tool_approval_result);
        allowButton = (Button) findViewById(R.id.tool_approval_allow_button);
        denyButton = (Button) findViewById(R.id.tool_approval_deny_button);

        Intent intent = getIntent();
        if (!bindFromIntent(intent)) {
            finish();
            return;
        }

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
     * 開いたままのこの画面に、別の（新しい）承認待ちの通知がタップされて
     * 届いたとき。古い承認待ちのまま「許可」を押させないよう、中身を
     * 入れ替えて押せる状態に戻す（OAuthの承認と同じ「同時に1件」の作法）。
     */
    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        if (intent == null) {
            return;
        }
        setIntent(intent);
        handler.removeCallbacks(countdownRunnable);
        if (!bindFromIntent(intent)) {
            return;
        }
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

    private boolean bindFromIntent(Intent intent) {
        if (intent == null) {
            return false;
        }
        String jobJson = intent.getStringExtra(EXTRA_JOB_JSON);
        String summary = intent.getStringExtra(EXTRA_SUMMARY);
        deadlineMillis = intent.getLongExtra(EXTRA_DEADLINE_MILLIS, 0L);
        return bindJob(jobJson, summary);
    }

    private boolean bindJob(String jobJson, String summary) {
        if (jobJson == null) {
            return false;
        }
        try {
            JSONObject parsedJob = new JSONObject(jobJson);
            String id = parsedJob.optString("id", "");
            if (id.length() == 0) {
                return false;
            }
            job = parsedJob;

            JSONObject arguments = job.optJSONObject("arguments");
            if (arguments == null) {
                arguments = new JSONObject();
            }
            String clientName = arguments.optString("client_name", "");
            if (clientName.length() == 0) {
                clientName = getString(R.string.approval_client_name_unknown);
            }

            String summaryText2 = (summary != null && summary.length() > 0)
                    ? summary : job.optString("name", "");
            summaryText.setText(getString(R.string.tool_approval_summary_format, summaryText2));
            clientNameText.setText(getString(R.string.tool_approval_client_name_format, clientName));
            return true;
        } catch (Exception e) {
            Log.e(TAG, "tool approval job parse failed", e);
            return false;
        }
    }

    private void updateCountdown() {
        if (decided) {
            return;
        }
        if (deadlineMillis <= 0) {
            // 受付から残り秒数が届いていない（期限不明）。本当の期限判定は
            // 受付（SECRETARY_HUMAN_WAIT のタイムアウト）が行うので、ここでは
            // ボタンは押せるままにする（ApprovalActivityと同じ作法）。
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

        final Context appContext = getApplicationContext();
        final JSONObject jobSnapshot = job;
        new Thread(new Runnable() {
            @Override
            public void run() {
                final String message = sendDecision(appContext, decision, jobSnapshot);
                handler.post(new Runnable() {
                    @Override
                    public void run() {
                        resultText.setText(message);
                        ToolApprovalManager.cancel(appContext);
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
        }, "tool-approval-decide").start();
    }

    /**
     * 「許可」: 実行してdevice/resultを送る。「拒否」: 実行せずに拒否の
     * device/resultを即座に送る（受付を待たせない＝F3）。どちらも
     * CloudLinkWorkerの静的メソッドを呼ぶ（通常経路と呼び出し元を1つに
     * そろえる）。
     *
     * ADR-1094 便D: job idが"local_"で始まるものは、受付（クラウド）経由では
     * なくローカルHTTP（手元から試す経路）からの仕事票（RequestRouter.
     * runLocalApproval）。クラウドには何も送らず、LocalApprovalBridge経由で
     * ローカルのHTTPワーカースレッドに結果を返す（requires_humanな道具でも
     * ローカルから「押さなければ実行されない」ことを確かめられるようにする）。
     */
    private String sendDecision(Context appContext, String decision, JSONObject job) {
        String jobId = job.optString("id", "");
        if (LocalApprovalBridge.isLocalJobId(jobId)) {
            Tool tool = ToolCatalog.find(job.optString("name", ""));
            JSONObject arguments = job.optJSONObject("arguments");
            if (arguments == null) {
                arguments = new JSONObject();
            }
            LocalApprovalBridge.resolve(appContext, jobId, decision, tool, arguments);
            return "allow".equals(decision)
                    ? getString(R.string.tool_approval_result_allowed)
                    : getString(R.string.tool_approval_result_denied);
        }

        CloudConfig config = CloudConfig.load();
        if (!config.configured()) {
            return getString(R.string.approval_result_unconfigured);
        }
        if ("allow".equals(decision)) {
            CloudLinkWorker.runAndPostToolResult(appContext, config, job);
            return getString(R.string.tool_approval_result_allowed);
        }
        CloudLinkWorker.postToolDenied(
                appContext, config, job, getString(R.string.tool_approval_denied_message));
        return getString(R.string.tool_approval_result_denied);
    }
}
