package jp.salesanchor.phonesecretary;

import android.content.Context;

import org.json.JSONObject;

import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;

/**
 * ADR-1094 便D: ローカルHTTP（手元から試す経路）から requires_human な道具を
 * 呼んだときも、受付経由と同じ強制（ToolApprovalActivityで人が押すまで実行
 * しない）を効かせるための橋渡し。
 *
 * 受付経由（CloudLinkWorker）はdevice/resultをクラウドへPOSTして結果を返すが、
 * ローカル経由はそもそもクラウドの仕事票ではないため、ここで直接「実行する/
 * しない」の結果をローカルのHTTPワーカースレッドに戻す（クラウドには一切
 * 送らない）。job idの先頭が"local_"であることで、ToolApprovalActivity側が
 * どちらの経路かを判別する（RequestRouter.runLocalApprovalが発行する）。
 */
final class LocalApprovalBridge {

    private static final String LOCAL_PREFIX = "local_";
    private static final Map<String, Pending> PENDING = new ConcurrentHashMap<String, Pending>();

    private LocalApprovalBridge() {
    }

    /** ローカル専用のjob idを新規発行し、保留エントリを登録する。 */
    static String register() {
        String localId = LOCAL_PREFIX + System.nanoTime();
        PENDING.put(localId, new Pending());
        return localId;
    }

    static boolean isLocalJobId(String jobId) {
        return jobId != null && jobId.startsWith(LOCAL_PREFIX);
    }

    /**
     * ToolApprovalActivityの決定スレッド（人が許可/拒否を押した後）から呼ぶ。
     * 「許可」なら道具をここで実行し、結果（またはToolException）を保留エント
     * リに記録する。「拒否」は実行しない。どちらも最後にlatchを開ける。
     */
    static void resolve(Context context, String jobId, String decision, Tool tool, JSONObject arguments) {
        Pending pending = PENDING.get(jobId);
        if (pending == null) {
            return;
        }
        if ("allow".equals(decision)) {
            if (tool == null) {
                pending.error = new ToolException(400, "不明な道具が指定されました。");
            } else {
                try {
                    pending.result = tool.execute(context, arguments);
                } catch (ToolException e) {
                    pending.error = e;
                } catch (Exception e) {
                    pending.error = new ToolException(500, "内部エラーが発生しました。");
                }
            }
        } else {
            pending.denied = true;
        }
        pending.latch.countDown();
    }

    /**
     * ローカルのHTTPワーカースレッドから呼ぶ。許可/拒否が決まるか、timeoutMillis
     * が経つまで待つ。時間内に決まらなければtimedOut=trueを返す（G4・G5の
     * 「押さなければ実行されない」をローカルでも確かめられるようにする）。
     */
    static Outcome await(String jobId, long timeoutMillis) {
        // 待っている間もMapに残しておく（resolve()がPENDING.get(jobId)で見つけ
        // られるようにする）。ここで先にremoveすると、人が押した瞬間の
        // resolve()が「もう無い」と早期returnしてしまい、countDown()が呼ばれず
        // 必ずtimedOutになる不具合になる（2026-11-30実機で発見）。除去は待ち終え
        // た後（このメソッドの最後）でよい。
        Pending pending = PENDING.get(jobId);
        if (pending == null) {
            return null;
        }
        try {
            boolean decided = pending.latch.await(timeoutMillis, TimeUnit.MILLISECONDS);
            if (!decided) {
                return new Outcome(false, true, null, null);
            }
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            return new Outcome(false, true, null, null);
        } finally {
            PENDING.remove(jobId);
        }
        return new Outcome(!pending.denied, false, pending.result, pending.error);
    }

    private static final class Pending {
        final CountDownLatch latch = new CountDownLatch(1);
        volatile boolean denied;
        volatile JSONObject result;
        volatile ToolException error;
    }

    static final class Outcome {
        final boolean allowed;
        final boolean timedOut;
        final JSONObject result;
        final ToolException error;

        Outcome(boolean allowed, boolean timedOut, JSONObject result, ToolException error) {
            this.allowed = allowed;
            this.timedOut = timedOut;
            this.result = result;
            this.error = error;
        }
    }
}
