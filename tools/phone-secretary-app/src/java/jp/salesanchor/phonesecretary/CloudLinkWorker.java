package jp.salesanchor.phonesecretary;

import android.content.Context;
import android.util.Log;

import org.json.JSONArray;
import org.json.JSONObject;

/**
 * ADR-1094: 端末は受付（VPS）へ取りに行くだけ（外向き通信のみ）。SecretaryServiceが
 * 専用スレッド1本でこのRunnableを回す。ローカルHTTPの/missed・/callback・/labelと
 * 同じ道具（ToolCatalogに登録されたTool実装）を、受付から来た仕事票に対しても使う。
 *
 * 流れ:
 *   1. 設定が未設定 → 60秒待って最初へ。
 *   2. 道具一覧の指紋が変わっていれば device/hello で申告する（便A）。
 *   3. device/pull を叩く。
 *   4. 200 → jobsを取り出す。kind=="tool"なら実行してdevice/resultを送りすぐ次の
 *      pullへ（待たない）。kind=="approval"ならApprovalManagerに渡してすぐ次の
 *      pullへ戻る（人を待つ間pullを止めない）。jobsが空ならすぐ次のpull（長い
 *      待ちはサーバー側がやっている）。成功したらbackoffを初期化。
 *   5. 401 → 「端末の鍵が違います」にし、通知を一度だけ出して600秒待つ。
 *   6. 503 → 「受付が未準備（管理者の設定待ち）」にして300秒待つ。
 *   7. それ以外 → 5→10→20→40→60秒（上限60秒）で待って再試行。
 */
final class CloudLinkWorker implements Runnable {

    private static final String TAG = "SAPhoneSecretary";

    // call_backの結果data.openedがfalseのとき（画面ロック中/消灯中で直接起動が
    // できなかった）に返すerror文。受付側(本番稼働中)の文言は変えられないため、
    // 端末側がok:falseで正直に答える（「開きました」と嘘をつかないための本体）。
    private static final String ERROR_CALLBACK_NOT_OPENED =
            "端末の画面がロック中（または消灯中）のため、電話アプリを直接は開けませんでした。"
                    + "端末に「かけ直す」の通知を出しました。通知をタップすると番号入りで電話アプリが"
                    + "開きます（発信はされません）。";

    private static final long CONFIG_MISSING_WAIT_MS = 60_000L;
    private static final long UNAUTHORIZED_WAIT_MS = 600_000L;
    private static final long NOT_CONFIGURED_SERVER_WAIT_MS = 300_000L;
    private static final long[] BACKOFF_STEPS_MS = {5_000L, 10_000L, 20_000L, 40_000L, 60_000L};

    private final Context context;
    private volatile boolean running = true;
    private boolean unauthorizedNotified;
    // ADR-1094 便A: 最後に送れたhelloの指紋。nullなら一度も送れていない
    // （見張りの開始時は必ず送る）。送信に失敗したときは更新しない（次の
    // ループでまた送る）。
    private String lastSentCatalogHash;

    CloudLinkWorker(Context context) {
        this.context = context.getApplicationContext();
    }

    void stop() {
        running = false;
    }

    @Override
    public void run() {
        int backoffIndex = 0;
        while (running) {
            CloudConfig config = CloudConfig.load();
            if (!config.configured()) {
                Status.setUnconfigured(config.reason());
                if (!sleepUntilConfigChanges(CONFIG_MISSING_WAIT_MS)) {
                    return;
                }
                continue;
            }

            // ADR-1094 便A: 見張りの開始時と、道具一覧の指紋が変わったときに
            // device/hello で申告する（指紋が変わっていなければ送らない）。
            maybeSendHello(config);

            long startedAt = System.currentTimeMillis();
            CloudClient.Result result = CloudClient.post(context, config.pullUrl(), config.token(), "{}");
            long elapsedMs = System.currentTimeMillis() - startedAt;

            if (result.isFailure()) {
                Status.setError("受付に取りに行けませんでした（通信エラー）");
                // 原因の種別（timeout/network）を事象名に残す（鍵・経路名は出さない）。
                CloudLinkLogger.append(
                        "pull_" + (result.failureKind != null ? result.failureKind : "error"),
                        null, null, -1, elapsedMs, nextBackoffWaitMs(backoffIndex) / 1000);
                backoffIndex = sleepBackoff(backoffIndex);
                if (!running) {
                    return;
                }
                continue;
            }

            if (result.status == 401) {
                Status.setError("端末の鍵が違います");
                CloudLinkLogger.append("pull", null, null, 401, elapsedMs, UNAUTHORIZED_WAIT_MS / 1000);
                notifyUnauthorizedOnce();
                if (!sleepUntilConfigChanges(UNAUTHORIZED_WAIT_MS)) {
                    return;
                }
                continue;
            }

            if (result.status == 503) {
                Status.setError("受付が未準備（管理者の設定待ち）");
                CloudLinkLogger.append(
                        "pull", null, null, 503, elapsedMs, NOT_CONFIGURED_SERVER_WAIT_MS / 1000);
                if (!sleepUntilConfigChanges(NOT_CONFIGURED_SERVER_WAIT_MS)) {
                    return;
                }
                continue;
            }

            if (result.status != 200) {
                Status.setError("受付からの応答が異常でした（status=" + result.status + "）");
                CloudLinkLogger.append(
                        "pull", null, null, result.status, elapsedMs, nextBackoffWaitMs(backoffIndex) / 1000);
                backoffIndex = sleepBackoff(backoffIndex);
                if (!running) {
                    return;
                }
                continue;
            }

            // 成功: 鍵の通知フラグ・backoffを初期化する。
            unauthorizedNotified = false;
            backoffIndex = 0;
            Status.setPulled();
            CloudLinkLogger.append("pull", null, null, 200, elapsedMs, 0);

            JSONObject job = extractFirstJob(result.body);
            if (job == null) {
                // jobsが空。サーバー側が最大25秒待っているので、すぐ次のpullでよい。
                continue;
            }

            handleJob(config, job);
            // 処理後はすぐ次のpullへ（待たない）。
        }
    }

    /**
     * ADR-1094 便A（道具一覧カタログ化）: 道具の一覧（ToolCatalog）の指紋が
     * 前回送れたものと違うときだけ device/hello で申告する。見張りの開始時
     * （lastSentCatalogHashがnull）は必ず送る。送信に失敗したら
     * lastSentCatalogHashを更新しない（次のループでまた送る＝再試行）。
     */
    private void maybeSendHello(CloudConfig config) {
        String hash;
        JSONObject body;
        try {
            hash = ToolCatalog.catalogHash();
            if (hash.equals(lastSentCatalogHash)) {
                return;
            }
            body = new JSONObject();
            body.put("catalog_hash", hash);
            body.put("tools", ToolCatalog.declarations());
        } catch (Exception e) {
            Log.e(TAG, "tool catalog declaration build failed", e);
            return;
        }

        CloudClient.Result result = CloudClient.post(context, config.helloUrl(), config.token(), body.toString());
        if (result.status == 200) {
            lastSentCatalogHash = hash;
            CloudLinkLogger.append("hello", null, null, 200, 0, 0);
        } else {
            // result.status は失敗時すでに-1（CloudClient.Result）。lastSentCatalogHash
            // は更新しない＝次のループでまた送る（再試行）。
            CloudLinkLogger.append("hello", null, null, result.status, 0, 0);
        }
    }

    private void handleJob(CloudConfig config, JSONObject job) {
        String kind = job.optString("kind", "");
        String name = job.optString("name", "");
        JSONObject arguments = job.optJSONObject("arguments");
        if (arguments == null) {
            arguments = new JSONObject();
        }

        if ("approval".equals(kind)) {
            // 期限の正本は受付（expires_in_seconds）。受け取ったこの時刻を
            // 起点に絶対時刻へ変換する＝受付と端末の時計を突き合わせない。
            long expiresInSeconds = arguments.optLong("expires_in_seconds", 0L);
            long deadlineMillis = expiresInSeconds > 0
                    ? System.currentTimeMillis() + expiresInSeconds * 1000L
                    : 0L;
            try {
                ApprovalManager.show(context, job, deadlineMillis);
            } catch (Exception e) {
                Log.e(TAG, "approval notification failed", e);
            }
            CloudLinkLogger.append("approval", kind, name, 0, 0, 0);
            Status.setAwaitingApproval(true);
            return;
        }

        if (!"tool".equals(kind)) {
            // 未知のkind。記録だけして次へ（受付が決める契約を広げすぎない）。
            CloudLinkLogger.append("unknown_kind", kind, name, 0, 0, 0);
            return;
        }

        // ADR-1094 便B: 道具を実行する直前に、自分の名乗りの印
        // （requires_human）を見る。印が立っていれば実行せずに承認待ちにし、
        // 通知を出す（人が押せる画面へ）。受付が写しの印を落としても
        // （requires_human を渡さなくても）、ここで立っていれば止まる＝
        // 強制するのは端末（このToolインスタンスの実装）。
        Tool tool = ToolCatalog.find(name);
        if (tool != null && tool.requiresHuman()) {
            long expiresInSeconds = arguments.optLong("expires_in_seconds", 0L);
            long deadlineMillis = expiresInSeconds > 0
                    ? System.currentTimeMillis() + expiresInSeconds * 1000L
                    : 0L;
            String summary;
            try {
                summary = tool.approvalSummary(context, arguments);
            } catch (Exception e) {
                Log.e(TAG, "approvalSummary failed: " + name, e);
                summary = name;
            }
            try {
                ToolApprovalManager.show(context, job, deadlineMillis, summary);
            } catch (Exception e) {
                Log.e(TAG, "tool approval notification failed", e);
            }
            // 実行も device/result の送信もしない（人が許可/拒否するまで保留）。
            // 待っている間もpullを止めない（人を待つ間止めない作りは便A以前
            // から入っている）。CloudLinkLoggerにはここで一度だけ記録する
            // （結果が届くのはToolApprovalActivityが別スレッドから送った後）。
            CloudLinkLogger.append("tool_approval", kind, name, 0, 0, 0);
            Status.setAwaitingApproval(true);
            return;
        }

        runAndPostToolResult(context, config, job);
    }

    /**
     * 道具を実行し、device/result を送る（requires_human=false の道具の通常
     * 経路。requires_human=true は許可された後にToolApprovalActivityの
     * 背景スレッドから呼ぶ＝呼び出し元を1つにそろえる）。
     */
    static void runAndPostToolResult(Context context, CloudConfig config, JSONObject job) {
        String id = job.optString("id", "");
        String name = job.optString("name", "");
        JSONObject arguments = job.optJSONObject("arguments");
        if (arguments == null) {
            arguments = new JSONObject();
        }

        long toolStartedAt = System.currentTimeMillis();
        JSONObject resultBody = new JSONObject();
        try {
            JSONObject data = runTool(context, name, arguments);
            if ("call_back".equals(name) && !data.optBoolean("opened", false)) {
                // dataのopenedが実態（false）。受付には「開きました」と言わせない。
                putErrorSafely(resultBody, id, ERROR_CALLBACK_NOT_OPENED);
            } else {
                resultBody.put("id", id);
                resultBody.put("ok", true);
                resultBody.put("data", data);
            }
        } catch (ToolException e) {
            putErrorSafely(resultBody, id, e.getMessage());
        } catch (Exception e) {
            Log.e(TAG, "tool execution failed unexpectedly: " + name, e);
            putErrorSafely(resultBody, id, "内部エラーが発生しました。しばらくしてからもう一度お試しください。");
        }
        long toolElapsedMs = System.currentTimeMillis() - toolStartedAt;

        long postStartedAt = System.currentTimeMillis();
        CloudClient.Result postResult =
                CloudClient.post(context, config.resultUrl(), config.token(), resultBody.toString());
        long postElapsedMs = System.currentTimeMillis() - postStartedAt;

        // 404は「もう生きていない（時間切れ等）」だけで異常ではない。記録して次へ。
        CloudLinkLogger.append("result", "tool", name, postResult.status, toolElapsedMs + postElapsedMs, 0);
        Status.incrementJobsProcessed();
    }

    /**
     * ADR-1094 便B: 人が「拒否」を押した道具の仕事票に、実行せずに拒否の
     * device/result を送る（ToolApprovalActivityの背景スレッドから呼ぶ）。
     */
    static void postToolDenied(Context context, CloudConfig config, JSONObject job, String message) {
        String id = job.optString("id", "");
        String name = job.optString("name", "");
        JSONObject resultBody = new JSONObject();
        putErrorSafely(resultBody, id, message);

        long postStartedAt = System.currentTimeMillis();
        CloudClient.Result postResult =
                CloudClient.post(context, config.resultUrl(), config.token(), resultBody.toString());
        long postElapsedMs = System.currentTimeMillis() - postStartedAt;
        CloudLinkLogger.append("result", "tool", name, postResult.status, postElapsedMs, 0);
        Status.incrementJobsProcessed();
    }

    private static void putErrorSafely(JSONObject resultBody, String id, String message) {
        try {
            resultBody.put("id", id);
            resultBody.put("ok", false);
            resultBody.put("error", message);
        } catch (Exception ignored) {
            // JSONObject#put がここで失敗することは通常無い。失敗しても応答自体は送る。
        }
    }

    private static JSONObject runTool(Context context, String name, JSONObject arguments) throws ToolException {
        // ADR-1094 便A: 一覧の正本はToolCatalog（登録された実装そのもの）。
        // ここで道具名をハードコードしないことで、道具を1本足すだけで
        // ローカルHTTP・device/hello・device/pullの3経路に同時に反映される。
        Tool tool = ToolCatalog.find(name);
        if (tool == null) {
            throw new ToolException(400, "知らない道具（" + name + "）が指定されました。アプリの更新が必要かもしれません。");
        }
        return tool.execute(context, arguments);
    }

    private static JSONObject extractFirstJob(String body) {
        try {
            JSONObject json = new JSONObject(body);
            JSONArray jobs = json.optJSONArray("jobs");
            if (jobs == null || jobs.length() == 0) {
                return null;
            }
            return jobs.optJSONObject(0);
        } catch (Exception e) {
            Log.w(TAG, "pull response parse failed: " + e);
            return null;
        }
    }

    private void notifyUnauthorizedOnce() {
        if (unauthorizedNotified) {
            return;
        }
        unauthorizedNotified = true;
        ApprovalManager.notifyPlain(context, "端末の鍵が違います",
                "cloud.jsonのdevice_tokenを確認してください。");
    }

    private long nextBackoffWaitMs(int index) {
        int clamped = Math.min(index, BACKOFF_STEPS_MS.length - 1);
        return BACKOFF_STEPS_MS[clamped];
    }

    private int sleepBackoff(int index) {
        long waitMs = nextBackoffWaitMs(index);
        sleep(waitMs);
        return Math.min(index + 1, BACKOFF_STEPS_MS.length - 1);
    }

    /** trueなら継続可。falseなら割り込みで終了すべき（runningをfalseにしてから返す）。 */
    private boolean sleep(long millis) {
        try {
            Thread.sleep(millis);
            return running;
        } catch (InterruptedException e) {
            running = false;
            Thread.currentThread().interrupt();
            return false;
        }
    }

    /**
     * 長い待ち（鍵が違う600秒・受付が未準備300秒・未設定60秒）の間、cloud.json が
     * 書き換えられたらすぐ気づいて待つのをやめる。そうしないと「鍵を直したのに
     * 10分動かない」ことになる（アプリを開き直す必要があった）。
     */
    private boolean sleepUntilConfigChanges(long millis) {
        long slice = 10_000L;
        long waited = 0;
        long mtimeAtStart = CloudConfig.fileMtime();
        while (waited < millis) {
            long chunk = Math.min(slice, millis - waited);
            if (!sleep(chunk)) {
                return false;
            }
            waited += chunk;
            if (CloudConfig.fileMtime() != mtimeAtStart) {
                return running;
            }
        }
        return running;
    }

    // ---------------------------------------------------------------------
    // MainActivityが読む状態のスナップショット（static）。
    // ---------------------------------------------------------------------

    static final class Status {
        private static final Object LOCK = new Object();
        private static volatile long lastPulledAtMillis = -1;
        private static volatile String statusText = "未開始";
        private static volatile int consecutiveFailures = 0;
        private static volatile int jobsProcessed = 0;
        private static volatile boolean awaitingApproval = false;

        private Status() {
        }

        static void setUnconfigured(String reason) {
            synchronized (LOCK) {
                statusText = "未設定: " + reason;
            }
        }

        static void setError(String message) {
            synchronized (LOCK) {
                statusText = message;
                consecutiveFailures++;
            }
        }

        static void setPulled() {
            synchronized (LOCK) {
                lastPulledAtMillis = System.currentTimeMillis();
                statusText = "取りに行けています";
                consecutiveFailures = 0;
            }
        }

        static void incrementJobsProcessed() {
            synchronized (LOCK) {
                jobsProcessed++;
            }
        }

        static void setAwaitingApproval(boolean value) {
            synchronized (LOCK) {
                awaitingApproval = value;
            }
        }

        static long lastPulledAtMillis() {
            synchronized (LOCK) {
                return lastPulledAtMillis;
            }
        }

        static String statusText() {
            synchronized (LOCK) {
                return statusText;
            }
        }

        static int consecutiveFailures() {
            synchronized (LOCK) {
                return consecutiveFailures;
            }
        }

        static int jobsProcessed() {
            synchronized (LOCK) {
                return jobsProcessed;
            }
        }

        static boolean awaitingApproval() {
            synchronized (LOCK) {
                return awaitingApproval;
            }
        }
    }
}
