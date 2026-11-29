package jp.salesanchor.lineexport;

import android.app.AlarmManager;
import android.app.KeyguardManager;
import android.app.Notification;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.os.PowerManager;
import android.util.Log;

import java.util.Calendar;

/**
 * 段階3: アプリ内タイマー（design.md「追補 2026-10-08 段階3の方式変更：固定間隔から
 * 『投稿の通知で起動』へ（PO決定A）」、および追補「取り込みの時間規則」PO決定
 * 2026-10-09）。4つの引き金をすべてAlarmManagerで予約する（Handler#postDelayedは
 * 使わない。NotificationListenerServiceのプロセスはOSに殺されうるため、プロセスを
 * またいで生き残る必要がある）。発火時は{@link AlarmReceiver}を経由して
 * （{@link RunReceiver}は経由しない）{@link UnlockAccessibilityService#requestRunAll}を
 * 直接呼ぶ。
 *
 * <pre>
 * 引き金            動作
 * 対象グループの通知  最初の通知から30秒後に実行。その30秒の間に来た通知で予約を延ばさない
 * 最短間隔（床）      前回の実行開始から3分未満なら、3分経過時点へ予約を延ばす
 * 補完（旧:保険タイマー）最後の取り込み（起点）から、起点の時刻帯で決まる間隔が空いたら実行。
 *                   コアタイム(7:00以上)は30分、コア外(0:00〜6:59)は60分。通知等で取り込みが
 *                   起きるたびに起点が更新され、補完の予約はその時刻から数え直して張り替わる
 *                   （＝通知が頻繁な時間帯は補完が一度も発動しない）
 * 使用中で見送ったとき 5分後に再試行を予約（使用中が続く間は5分ごと）
 * </pre>
 */
final class RunScheduler {

    private static final String TAG = "SALineExport";

    /**
     * コアタイムの境目（この時刻以上24:00未満がコア、0:00〜6:59がコア外）。
     * 実測根拠（design.md追補「取り込みの時間規則」）: 投稿3,306件のうちコアタイム内が
     * 96.9%、0:00〜6:59は3.1%（1日あたり約2.5件）。
     */
    static final int CORE_START_HOUR = 7;
    /** 補完の間隔（起点がコアタイムのとき）。 */
    static final long CORE_COMPLEMENT_INTERVAL_MS = 30L * 60L * 1000L;
    /** 補完の間隔（起点がコア外のとき）。 */
    static final long OFF_PEAK_COMPLEMENT_INTERVAL_MS = 60L * 60L * 1000L;
    /**
     * 計算した次回がすでに過去だった場合に代わりに使う間隔（タイトループ防止）。
     * design.md追補「取り込みの時間規則」規則5。
     */
    static final long COMPLEMENT_PAST_DUE_RETRY_MS = 60L * 1000L;
    /** 最短間隔（床）。前回の実行開始からこの時間未満なら予約を延ばす。 */
    static final long FLOOR_INTERVAL_MS = 3L * 60L * 1000L;
    /** 対象グループの通知が来てから実行するまでの待ち（バーストをまとめる）。 */
    static final long NOTIFICATION_DEBOUNCE_MS = 30L * 1000L;
    /** 使用中で見送ったときの再試行間隔。取り込み失敗後の再試行にも同じ間隔を使う。 */
    static final long RETRY_INTERVAL_MS = 5L * 60L * 1000L;
    /**
     * 取り込み失敗後の再試行を連続で張る回数の上限。design.md追補 2026-10-09「取り込み失敗後に
     * 30分空いていた問題」で導入した当初は、失敗の型のひとつ「PIN入力後もロック中」による
     * Android側のロックアウト（誤入力の連続で待たされる状態）を避けるため1回に絞っていた。
     *
     * design.md追補 2026-10-11「遮断モードを常時有効にし、再試行を3回にする」（PO決定）で
     * 1→2に変更した。端末の管理ポリシーが{@code maximumFailedPasswordsForWipe=0}（誤入力に
     * よる初期化は設定されていない。実機確認済み）であるため、PIN入力を伴う失敗を3回試しても
     * 初期化のリスクは無い。Android標準の一時的な待ち時間（誤入力が連続した場合の猶予）が
     * 増える可能性はあるが、初期化のリスクが無い前提でPOが許容した。
     *
     * 失敗の型で分けない（PO決定）: どのパターンも一律この上限まで再試行する。
     *
     * 数え方（カウンタは「張った再試行の回数」。{@link #scheduleRetryAfterFailure}が
     * {@link SchedulerStore#getConsecutiveRetryCount}をインクリメントする値）:
     * 初回の実行 → 失敗 → 再試行1回目を張る（count=1） → 失敗 → 再試行2回目を張る
     * （count=2、上限） → 失敗 → count&gt;=MAX_CONSECUTIVE_RETRIESのため再試行を張らず
     * "retry_capped" → 元から張られている補完に任せる。
     * ＝上限2のとき、初回を含めて合計3回試す。成功すれば{@link #recordSuccessfulImport}の
     * {@link SchedulerStore#clearConsecutiveRetryCount}によりカウンタがリセットされる
     * （既存のまま）。
     */
    static final int MAX_CONSECUTIVE_RETRIES = 2;

    // 引き金の種別。AlarmReceiverが受けたIntentのextraで渡し、結果通知の「引き金」表示と
    // 床判定の対象選別（補完には床を適用しない。下記onAlarmFired参照）に使う。
    // "insurance"から"complement"へ改名（design.md追補「取り込みの時間規則」:
    // 固定間隔の保険から、最後の取り込みを起点に数え直す補完へ意味が変わったため）。
    static final String TRIGGER_NOTIFICATION = "notification";
    static final String TRIGGER_COMPLEMENT = "complement";
    static final String TRIGGER_RETRY = "retry";

    /** {@link #checkStaleScheduledFires}が全引き金を順に確認するための一覧。 */
    private static final String[] ALL_TRIGGERS = {TRIGGER_NOTIFICATION, TRIGGER_COMPLEMENT, TRIGGER_RETRY};

    /**
     * 空振り（予約した発火予定時刻を過ぎても発火しない）とみなすしきい値。design.md追補
     * 「電池最適化で後回しにされたことを検知・記録・復旧できる仕組み」(2026-11-26。PO決定)。
     * 実機2026-11-26で確認した48分の空振り（予約4回・実行0回）を踏まえた値。
     */
    static final long STALE_FIRE_THRESHOLD_MS = 120L * 1000L;

    /**
     * 使用中は短く見送る（design.md追補 2026-11-28 その2「使用中は短く見送る（画面の
     * 取り合いを減らす）」、PO決定）。見送れる上限。これを超えたら見送らず強行する
     * （強行した回は遮断する。{@link UnlockAccessibilityService#requestRunAll(Context, String,
     * boolean)}参照）。design.md追補「2026-11-29 使用中の見送りを2分に縮め、強行時は遮断に
     * 戻す」（PO決定）: 実機実測で3分以内に手が空いた区切りが0/12だった一方、覆いを外した
     * 強行回の失敗率が30%（v29前の3.0%比）に悪化したため、10分→2分に縮める
     * （DEFER_RECHECK_MSは変えないため見送りは最大2回）。
     */
    static final long DEFER_MAX_MS = 2L * 60L * 1000L;
    /** 使用中の見送りを再確認する間隔（通知・再試行のみ。補完は再武装しない）。 */
    static final long DEFER_RECHECK_MS = 60L * 1000L;
    /**
     * この仕組み全体を止める定数（{@link MaintenanceChannel#SELF_RECOVERY_ENABLED}と同じ
     * 作法）。falseにすると判定ごと素通しし、旧挙動（使用中でも即実行）に戻る。
     */
    static final boolean DEFER_WHILE_IN_USE_ENABLED = true;

    static final String EXTRA_TRIGGER = "trigger";

    // 3つの引き金は互いに独立のアラームとして共存させるため、requestCodeを別にする
    // （PendingIntentの同一性はaction+component+requestCodeで決まり、extraは含まれない。
    // requestCodeが同じだと互いの予約を上書きしてしまう）。
    private static final int REQUEST_CODE_NOTIFICATION = 2;
    private static final int REQUEST_CODE_COMPLEMENT = 1;
    private static final int REQUEST_CODE_RETRY = 3;

    private static final int NOTIFICATION_ID_SCHEDULER = 1004;

    private RunScheduler() {
    }

    // ---- ON/OFF・再起動・サービス接続時の入口 ---------------------------------------------

    /**
     * ONなら補完の次回を、保存された起点（{@link SchedulerStore#getLastImportAt}。無ければ
     * "今"）から計算して張る（無ければ新規、あれば上書き）。OFFなら3つとも解除する。
     * BOOT_COMPLETEDと{@link UnlockAccessibilityService#onServiceConnected()}の両方から呼ぶ
     * （design.md: 再起動・アプリ更新・プロセス再生成を安全に拾うための二重化）。
     * 通知引き金・再試行は発生時に都度予約するものなので、ここでは補完だけ扱う。
     */
    static void rescheduleIfEnabled(Context context) {
        if (!SchedulerStore.isEnabled(context)) {
            cancelAll(context);
            return;
        }
        // スケジューラの入口を通るたびに空振りを確認する（design.md追補「電池最適化で
        // 後回しにされたことを検知・記録・復旧できる仕組み」2026-11-26）。
        checkStaleScheduledFires(context);
        long nextAt = computeNextComplementAt(context);
        scheduleAt(context, REQUEST_CODE_COMPLEMENT, nextAt, TRIGGER_COMPLEMENT);
        SchedulerStore.setPendingNextTrigger(context, TRIGGER_COMPLEMENT, nextAt);
    }

    /** 設定画面でONにしたときの入口。 */
    static void enable(Context context) {
        // スケジューラの入口を通るたびに空振りを確認する（design.md追補参照、上記と同じ）。
        checkStaleScheduledFires(context);
        SchedulerStore.setEnabled(context, true);
        long nextAt = computeNextComplementAt(context);
        scheduleAt(context, REQUEST_CODE_COMPLEMENT, nextAt, TRIGGER_COMPLEMENT);
        SchedulerStore.setPendingNextTrigger(context, TRIGGER_COMPLEMENT, nextAt);
    }

    /**
     * 設定画面でOFFにしたときの入口。3つとも解除する（design.md: 「ON/OFFトグルは通知起動と
     * 補完の両方を支配する（OFFなら何も起きない）」。再試行もOFF中は起こしたくないため
     * 同様に解除する）。暴走時に利用者が自分で止められる手段。
     */
    static void disable(Context context) {
        // cancelAll（下記）が空振り検知用の保存値も一緒に消すため、本当に空振りだったものを
        // 記録として残すならここで先に確認する（design.md追補参照、上記と同じ）。
        checkStaleScheduledFires(context);
        SchedulerStore.setEnabled(context, false);
        cancelAll(context);
    }

    // ---- 対象グループの通知が来たとき（LineNotifyListenerServiceから呼ぶ） -------------------

    /**
     * 対象グループの、かつconversationTitleが空でない通知が来たときに呼ぶ
     * （呼び出し側=LineNotifyListenerService#handleで両条件を確認済みであること）。
     * OFF中は何もしない。既に通知引き金が予約済み（このバーストの最初の通知で既に予約した）
     * なら延ばさない。未予約なら30秒後に予約する。
     *
     * 「予約済みか」の判定は{@link SchedulerStore#getNotificationReservedAt}に保存した
     * 発火予定時刻が未来かどうかで行う（design.md追補 2026-10-09「通知起動が捨てられていた
     * 原因」。{@code PendingIntent}の有無では判定しない。理由は{@link #buildPendingIntent}
     * 付近のコメント参照）。{@code reservedAt > now}が要点: 過去（＝予定時刻を過ぎたのに
     * 何らかの理由で未発火の残骸）は「予約中」とみなさず、ここで次の通知が来れば張り直す
     * （自己修復する）。
     */
    static void onQualifyingNotification(Context context) {
        if (!SchedulerStore.isEnabled(context)) {
            return;
        }
        // スケジューラの入口を通るたびに空振りを確認する（design.md追補「電池最適化で
        // 後回しにされたことを検知・記録・復旧できる仕組み」2026-11-26）。
        checkStaleScheduledFires(context);
        long now = System.currentTimeMillis();
        long reservedAt = SchedulerStore.getNotificationReservedAt(context);
        if (reservedAt > now) {
            // バースト中の2件目以降。予約を延ばさない（長いバーストで遅延が無限に伸びるのを防ぐ）。
            RunLogger.logSchedulerEvent(context, "skip_reserved", labelFor(TRIGGER_NOTIFICATION),
                    null, Long.valueOf(reservedAt));
            return;
        }
        long at = now + NOTIFICATION_DEBOUNCE_MS;
        scheduleAt(context, REQUEST_CODE_NOTIFICATION, at, TRIGGER_NOTIFICATION);
        SchedulerStore.setNotificationReservedAt(context, at);
        RunLogger.logSchedulerEvent(context, "reserve", labelFor(TRIGGER_NOTIFICATION), Long.valueOf(at), null);
    }

    // ---- 使用中で見送ったとき（UnlockAccessibilityServiceから呼ぶ） --------------------------

    /**
     * 見送り（使用中スキップ）が起きたときに呼ぶ。OFF中は何もしない。
     *
     * PO決定（実機運用）: 通知／補完／再試行／RUN_ALL（runAll=true）は使用中でも即実行する
     * よう変更され、UnlockAccessibilityService#startUnlockFlowのキーガード判定で見送りに
     * なることが無くなった。このメソッド自体は削除しない（将来使う可能性と、RUN単体
     * （手動のロック解除機構検証、runAll=false）の受け皿のため）。現時点ではRUN単体の
     * 見送り経路からしか呼ばれない。
     */
    static void scheduleRetryAfterSkip(Context context) {
        if (!SchedulerStore.isEnabled(context)) {
            return;
        }
        // スケジューラの入口を通るたびに空振りを確認する（design.md追補「電池最適化で
        // 後回しにされたことを検知・記録・復旧できる仕組み」2026-11-26）。
        checkStaleScheduledFires(context);
        long nextAt = System.currentTimeMillis() + RETRY_INTERVAL_MS;
        scheduleAt(context, REQUEST_CODE_RETRY, nextAt, TRIGGER_RETRY);
        // 実行ログ診断用。見送りで再試行を張ったことを今回の実行チェーンに残す
        // （補完発火が見送りになった場合は、直前にonAlarmFiredが設定した
        // complement向けのpending-nextをここで再試行向けに上書きする。どちらが先に発火するか
        // という意味では再試行(5分)の方が早いため、診断上はこれで十分という判断）。
        SchedulerStore.setPendingNextTrigger(context, TRIGGER_RETRY, nextAt);
    }

    // ---- 取り込みが失敗したとき（UnlockAccessibilityService/LineExportFlowから呼ぶ） ---------

    /**
     * 取り込み（ロック解除またはLINE操作）が失敗したときに呼ぶ。design.md追補 2026-10-09
     * 「取り込み失敗後に30分空いていた問題」: {@link #onAlarmFired}が補完の発火時に必ず
     * {@link SchedulerStore#setLastComplementAttemptAt}を記録するため、{@link
     * #recordSuccessfulImport}のjavadocが意図する「失敗時は起点を更新しない＝早めに次が来る」
     * が実際には効かず、失敗しても次の補完までフルの間隔（30分/60分）が空いてしまっていた
     * （実機2026-10-09 17:25:09で確認）。このメソッドは{@link #scheduleRetryAfterSkip}
     * （使用中見送り用、RUN単体からしか呼ばれない既存メソッド）とは役割が違うため統合せず
     * 別メソッドにした：見送りは「使用中が続く限り5分ごとに無制限に再試行する」のに対し、
     * こちらは「失敗後の連続再試行を{@link #MAX_CONSECUTIVE_RETRIES}回までに制限する」
     * （理由は同定数のjavadoc参照。PINロックアウト対策）。
     *
     * OFF中は何もしない。連続再試行回数が上限に達していれば予約せず（元から張られている
     * 補完に任せる）、実行ログに"retry_capped"を残す。上限未満なら5分後に再試行を張り、
     * 回数を1つ増やす。
     */
    static void scheduleRetryAfterFailure(Context context) {
        if (!SchedulerStore.isEnabled(context)) {
            return;
        }
        // スケジューラの入口を通るたびに空振りを確認する（design.md追補「電池最適化で
        // 後回しにされたことを検知・記録・復旧できる仕組み」2026-11-26）。
        checkStaleScheduledFires(context);
        int count = SchedulerStore.getConsecutiveRetryCount(context);
        if (count >= MAX_CONSECUTIVE_RETRIES) {
            RunLogger.logSchedulerEvent(context, "retry_capped", labelFor(TRIGGER_RETRY), null, null);
            return;
        }
        long nextAt = System.currentTimeMillis() + RETRY_INTERVAL_MS;
        scheduleAt(context, REQUEST_CODE_RETRY, nextAt, TRIGGER_RETRY);
        SchedulerStore.setConsecutiveRetryCount(context, count + 1);
        // 既存のscheduleRetryAfterSkipと同じ扱い（実行ログ診断用のpending-next）。
        SchedulerStore.setPendingNextTrigger(context, TRIGGER_RETRY, nextAt);
        RunLogger.logSchedulerEvent(context, "retry_armed", labelFor(TRIGGER_RETRY), Long.valueOf(nextAt), null);
    }

    // ---- アラーム発火の処理（AlarmReceiverから呼ぶ） ----------------------------------------

    /**
     * {@link AlarmReceiver}が受けた発火の処理。
     * 補完は次回をここで即座に張り直す（design.md: 「次回を張るのは、実行を始める前」）。
     * 張り直す前に、今回の発火自体を試行時刻として{@link SchedulerStore#setLastComplementAttemptAt}
     * へ記録する（design.md追補「取り込みの時間規則」の欠陥修正、PO確認 2026-10-09）:
     * これを記録せずに起点（最後の取り込み）だけを基準にすると、発火直後は起点がまだ
     * 動いていないため計算結果が「すでに過去」になり、その回の実行が失敗・見送りで終わると
     * 起点も動かないままなので、1分後フォールバック→失敗→1分後フォールバック…と1分ごとに
     * 発火し続ける不具合になる（実機で確認）。試行時刻を記録しておけば、{@link
     * #computeNextComplementAt}が「起点とこの試行時刻の遅い方」を基準に計算するため、
     * 失敗・見送りが続いても次回は正しく30分/60分後になる。今回の発火が成功すれば
     * {@link #recordSuccessfulImport}が起点（lastImportAt）を更新し、そちらが新しくなる
     * ためさらに前に進む。補完自身はこの仕組みで自己再アームするため、床の対象外（同じ
     * requestCodeに床判定分の予約を重ねると補完自身の張り直しが乱れるため）。
     * 通知/再試行は前回の実行開始から3分未満なら、3分経過時点へ同じ予約を延ばして今回は
     * 実行しない。
     * 実行に進む場合、通知引き金は自分の予約をここでcancelする（次のバーストのために
     * 「予約済みか」の判定をリセットする。補完/再試行は元から一回限りの予約で、発火した
     * 時点でAlarmManager内部では消費済みのため明示cancelは不要）。
     */
    static void onAlarmFired(Context context, String triggerType) {
        // 実際に発火を受けたので、空振り検知用に保存していた発火予定時刻を消す（design.md追補
        // 「電池最適化で後回しにされたことを検知・記録・復旧できる仕組み」2026-11-26）。
        // OFF中でも（通常は起きない経路だが）念のため先に消す。
        SchedulerStore.clearScheduledFireAt(context, triggerType);

        if (!SchedulerStore.isEnabled(context)) {
            return;
        }
        // 他の引き金が空振りのまま残っていないかも、この入口で確認する。
        checkStaleScheduledFires(context);

        // 実行ログ診断用。このチェーンで新たに張るアラームをここから書き込み直すので、
        // 前回のチェーンの残り（古いnextTrigger）が今回のログに混ざらないよう先に消す。
        SchedulerStore.clearPendingNextTrigger(context);

        long now = System.currentTimeMillis();

        if (TRIGGER_COMPLEMENT.equals(triggerType)) {
            // 必ず試行時刻を記録してから次回を計算する（上記javadocの欠陥修正の要）。
            SchedulerStore.setLastComplementAttemptAt(context, now);
            long nextAt = computeNextComplementAt(context);
            scheduleAt(context, REQUEST_CODE_COMPLEMENT, nextAt, TRIGGER_COMPLEMENT);
            SchedulerStore.setPendingNextTrigger(context, TRIGGER_COMPLEMENT, nextAt);
        } else {
            long lastRunStartedAt = SchedulerStore.getLastRunStartedAt(context);
            if (lastRunStartedAt > 0 && now - lastRunStartedAt < FLOOR_INTERVAL_MS) {
                long deferredAt = lastRunStartedAt + FLOOR_INTERVAL_MS;
                int requestCode = TRIGGER_NOTIFICATION.equals(triggerType)
                        ? REQUEST_CODE_NOTIFICATION : REQUEST_CODE_RETRY;
                scheduleAt(context, requestCode, deferredAt, triggerType);
                if (TRIGGER_NOTIFICATION.equals(triggerType)) {
                    // 延ばした先に予約を更新する（延ばしたのに古い予定時刻が残ると、次の通知が
                    // 「予約済みでない」と誤判定して割り込む恐れがある）。
                    SchedulerStore.setNotificationReservedAt(context, deferredAt);
                }
                RunLogger.logSchedulerEvent(context, "defer_floor", labelFor(triggerType),
                        Long.valueOf(deferredAt), null);
                return;
            }
        }

        // 使用中は短く見送る（design.md追補 2026-11-28 その2「使用中は短く見送る（画面の
        // 取り合いを減らす）」、PO決定）。床の判定の直後・fireログの直前に置く。
        boolean forcedWhileInUse = false;
        if (DEFER_WHILE_IN_USE_ENABLED && isInUse(context)) {
            long deferStartedAt = SchedulerStore.getDeferInUseStartedAt(context);
            if (deferStartedAt <= 0) {
                // 未設定なら今の時刻を入れる（既に入っていれば上書きしない。引き金をまたいで
                // 1つを共有する）。
                deferStartedAt = now;
                SchedulerStore.setDeferInUseStartedAt(context, deferStartedAt);
            }
            long deferredSinceMs = now - deferStartedAt;
            if (deferredSinceMs < DEFER_MAX_MS) {
                Long rearmedAtMs = null;
                if (TRIGGER_NOTIFICATION.equals(triggerType) || TRIGGER_RETRY.equals(triggerType)) {
                    // 通知・再試行は既存のdefer_floorと同じ流儀で、その引き金自身の要求コードで
                    // 再武装する。
                    long recheckAt = now + DEFER_RECHECK_MS;
                    int requestCode = TRIGGER_NOTIFICATION.equals(triggerType)
                            ? REQUEST_CODE_NOTIFICATION : REQUEST_CODE_RETRY;
                    scheduleAt(context, requestCode, recheckAt, triggerType);
                    if (TRIGGER_NOTIFICATION.equals(triggerType)) {
                        // defer_floorと同じ理由: 古い予約が残ると次の通知が「予約済みでない」と
                        // 誤判定して割り込んでしまう。
                        SchedulerStore.setNotificationReservedAt(context, recheckAt);
                    }
                    rearmedAtMs = Long.valueOf(recheckAt);
                }
                // 補完は再武装しない: 要求コードを奪うと直前に張った「次回の補完」が消えるため
                // （次回の補完に任せる）。
                RunLogger.logDeferInUse(context, labelFor(triggerType), rearmedAtMs, deferredSinceMs);
                return;
            }
            // 上限に達したので見送らず強行する。強行した回は遮断しない
            // （UnlockAccessibilityService#requestRunAllへforcedWhileInUse=trueを渡す）。
            forcedWhileInUse = true;
            RunLogger.logForcedInUse(context, labelFor(triggerType), deferredSinceMs);
        }
        // 強行・通常実行のいずれでも、実行に進む時点でクリアする。
        SchedulerStore.clearDeferInUseStartedAt(context);

        if (TRIGGER_NOTIFICATION.equals(triggerType)) {
            cancel(context, REQUEST_CODE_NOTIFICATION, TRIGGER_NOTIFICATION);
            SchedulerStore.clearNotificationReservedAt(context);
        }
        RunLogger.logSchedulerEvent(context, "fire", labelFor(triggerType), null, null);

        UnlockAccessibilityService.requestRunAll(context, labelFor(triggerType), forcedWhileInUse);
    }

    /**
     * 利用者が使用中かどうかの判定（design.md追補 2026-11-28 その2）。画面ON
     * （{@link PowerManager#isInteractive()}）かつ非施錠（{@link
     * KeyguardManager#isKeyguardLocked()}）のときだけ使用中とみなす。画面ONでも施錠中
     * （実測2%・ポケット等）は使用中ではない（従来どおり実行する）。
     */
    private static boolean isInUse(Context context) {
        PowerManager pm = (PowerManager) context.getSystemService(Context.POWER_SERVICE);
        KeyguardManager km = (KeyguardManager) context.getSystemService(Context.KEYGUARD_SERVICE);
        boolean interactive = pm != null && pm.isInteractive();
        boolean locked = km != null && km.isKeyguardLocked();
        return interactive && !locked;
    }

    /** 結果通知の本文に出す引き金の日本語ラベル（診断用）。 */
    static String labelFor(String triggerType) {
        if (TRIGGER_NOTIFICATION.equals(triggerType)) {
            return "通知";
        }
        if (TRIGGER_COMPLEMENT.equals(triggerType)) {
            return "補完";
        }
        if (TRIGGER_RETRY.equals(triggerType)) {
            return "再試行";
        }
        return triggerType;
    }

    // ---- 補完（design.md追補「取り込みの時間規則」PO決定 2026-10-09） ------------------------

    /**
     * 書き出しフローが成功したときだけ呼ぶ（{@link LineExportFlow#finish}から。失敗時は
     * 呼ばない＝起点が変わらない＝早めに次の補完が来る、安全側）。起点を今の時刻に更新し、
     * 補完の次回を新しい起点から計算して張り直す（＝通知等で取り込みが起きるたびに、補完の
     * 予約はその時刻から数え直して張り替わる）。
     *
     * OFF中でも起点自体は更新する（将来ONにしたときに正しい起点を使えるようにするため）。
     * 補完アラームの張り直しはON中だけ行う。
     */
    static void recordSuccessfulImport(Context context) {
        // 取り込み失敗後の連続再試行の回数をリセットする（design.md追補 2026-10-09
        // 「取り込み失敗後に30分空いていた問題」。成功したので次に失敗したときまた1回だけ
        // 再試行できるようにする）。
        SchedulerStore.clearConsecutiveRetryCount(context);
        SchedulerStore.setLastImportAt(context, System.currentTimeMillis());
        if (!SchedulerStore.isEnabled(context)) {
            return;
        }
        // スケジューラの入口を通るたびに空振りを確認する（design.md追補「電池最適化で
        // 後回しにされたことを検知・記録・復旧できる仕組み」2026-11-26）。
        checkStaleScheduledFires(context);
        long nextAt = computeNextComplementAt(context);
        scheduleAt(context, REQUEST_CODE_COMPLEMENT, nextAt, TRIGGER_COMPLEMENT);
        SchedulerStore.setPendingNextTrigger(context, TRIGGER_COMPLEMENT, nextAt);
    }

    /**
     * 補完の次回発火時刻を計算する。基準時刻は「{@link SchedulerStore#getLastImportAt}
     * （最後に取り込みが成功した時刻）」と「{@link SchedulerStore#getLastComplementAttemptAt}
     * （補完が最後に発火を試みた時刻）」の遅い方（どちらも無ければ"今"）。この遅い方を
     * 基準時刻の時刻帯で間隔を決める（PO決定・案A: 発火時刻ではなく基準時刻で決める。
     * 例: 基準時刻が23:50（コア内）→+30分→0:20に発火、発火時刻がコア外でも60分にしない。
     * 計算を1回で済ませ挙動を読みやすくするため）。
     *
     * 「遅い方」を使う理由（design.md追補「取り込みの時間規則」の欠陥修正、PO確認
     * 2026-10-09）: lastImportAtだけを基準にすると、補完が発火した直後はまだlastImportAtが
     * 動いていないため計算結果が常に過去になり、その発火が失敗・見送りで終わると
     * lastImportAtも動かないため、1分後フォールバック→失敗→1分後フォールバック…と
     * 1分ごとに発火し続けてしまう（実機で確認した本物の欠陥）。lastComplementAttemptAtを
     * 合わせて基準にすることで、失敗・見送りが続いても次回は正しく30分/60分後になる。
     *
     * 1分後フォールバック（規則5、タイトループ防止）は、この「遅い方」を使ってもなお
     * 結果が過去になる場合（基準時刻が古すぎる・端末時計が進んだ等）だけに限定される。
     * 通常経路では使われない。
     */
    private static long computeNextComplementAt(Context context) {
        long lastImportAt = SchedulerStore.getLastImportAt(context);
        long lastAttemptAt = SchedulerStore.getLastComplementAttemptAt(context);
        long anchor = Math.max(lastImportAt, lastAttemptAt);
        if (anchor <= 0) {
            anchor = System.currentTimeMillis();
        }
        long intervalMs = isCoreTime(anchor) ? CORE_COMPLEMENT_INTERVAL_MS : OFF_PEAK_COMPLEMENT_INTERVAL_MS;
        long nextAt = anchor + intervalMs;
        long now = System.currentTimeMillis();
        if (nextAt <= now) {
            nextAt = now + COMPLEMENT_PAST_DUE_RETRY_MS;
        }
        return nextAt;
    }

    /** ローカル時刻でCORE_START_HOUR（7時）以上24時未満かどうかを判定する。 */
    private static boolean isCoreTime(long epochMs) {
        Calendar cal = Calendar.getInstance();
        cal.setTimeInMillis(epochMs);
        int hour = cal.get(Calendar.HOUR_OF_DAY);
        return hour >= CORE_START_HOUR;
    }

    // ---- AlarmManager操作の共通処理 ---------------------------------------------------------

    private static void scheduleAt(Context context, int requestCode, long triggerAt, String triggerType) {
        AlarmManager am = (AlarmManager) context.getSystemService(Context.ALARM_SERVICE);
        if (am == null) {
            Log.w(TAG, "AlarmManager unavailable, cannot schedule");
            return;
        }
        PendingIntent pendingIntent = buildPendingIntent(context, requestCode, triggerType);
        boolean exact = trySetExactAndAllowWhileIdle(am, triggerAt, pendingIntent);
        if (!exact) {
            // Android 12+ の正確アラーム制限などでsetExactAndAllowWhileIdleが使えない場合の
            // フォールバック（不正確。setAndAllowWhileIdle自体はAPI23から存在し直接呼べる）。
            am.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, triggerAt, pendingIntent);
        }
        notifyIfExactModeChanged(context, exact);
        SchedulerStore.setLastScheduleWasExact(context, exact);
        // 電池最適化の除外が変化していないかもここで確認する（design.md追補「電池最適化で
        // 後回しにされたことを検知・記録・復旧できる仕組み」2026-11-26。notifyIfExactModeChanged
        // と同じ「毎回ではなく変化時だけ記録する」作り）。
        checkBatteryOptimizationExemptionChanged(context);
        // 合図ファイル（maintenance-open）があれば強制的に開け閉め(cycle)する（design.md追補
        // 「保守口（無線デバッグ）の強制開け直し」②）。ensureOpenより前に確認する（合図が
        // あればensureOpenの「0なら1を書く」より強い手段で開け直すため）。
        MaintenanceChannel.checkSignalFile(context);
        // 保守口（無線デバッグ）が切れていたら開き直す（ADR-1092、design.md追補 2026-11-27）。
        // 全ての予約がここを通るため、通常運転はこれで覆える。cycleとは違い、値が1なら何もしない
        // （毎回はcycleしない。design.md追補「保守口（無線デバッグ）の強制開け直し」③）。
        MaintenanceChannel.ensureOpen(context);
        // 空振り検知用に、今回予約した発火予定時刻を引き金ごとに保存する（design.md追補参照、
        // 上記と同じ）。発火を受けたらonAlarmFiredが消す。
        SchedulerStore.setScheduledFireAt(context, triggerType, triggerAt);
    }

    /**
     * setExactAndAllowWhileIdleを試す。成功したらtrue。SecurityException等で使えない場合は
     * falseを返し、呼び出し側でsetAndAllowWhileIdleへ落とす。
     *
     * 判定にAlarmManager#canScheduleExactAlarms()（API31で追加）を使う案もあったが、
     * android.jarはAPI23のため参照にはリフレクションが必要になる。setExactAndAllowWhileIdle
     * 自体はAPI23から存在し直接呼べるため、ここでは「実際に呼んで失敗を検知する」方式にして
     * リフレクションを避けた（結果は同じ: 使えなければ不正確な代替へ落とす）。
     */
    private static boolean trySetExactAndAllowWhileIdle(AlarmManager am, long triggerAt, PendingIntent pendingIntent) {
        try {
            am.setExactAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, triggerAt, pendingIntent);
            return true;
        } catch (RuntimeException e) {
            Log.w(TAG, "setExactAndAllowWhileIdle failed, falling back to inexact: " + e);
            return false;
        }
    }

    /**
     * 「予約済みか」の判定に{@code PendingIntent.getBroadcast(..., FLAG_NO_CREATE)}の非nullを
     * 状態として使ってはいけない（旧isPending()。design.md追補 2026-10-09「通知起動が
     * 捨てられていた原因」で削除）。
     *
     * 理由: {@link AlarmManager#cancel}は**アラームを消すだけでPendingIntent自体は残す**。
     * さらに{@link #buildPendingIntent}は{@code FLAG_UPDATE_CURRENT}のため、cancelの直前に
     * PendingIntentを作り直す。このため一度でも通知引き金のアラームを張ると、FLAG_NO_CREATEは
     * 以後ずっと非nullを返し続け、{@code isPending()}は常にtrueを返してしまう。
     *
     * 実機（2026-10-09）で確定した事実: 対象グループの該当通知71件に対し、通知引き金の実行は
     * 9回のみだった。requestCode 2のPendingIntentの実体は15:48の{@code PI:aeb8457}から
     * 18:46の{@code PI:90af5ff}へ変わっていた（その間に再インストールは無い。
     * {@code lastUpdateTime=2026-10-09 13:40:34}）。この実体が変わったとき＝OSが残骸を
     * 解放したときだけ、通知引き金の実行が復帰していた。{@code dumpsys alarm}のAddition
     * historyにも、捨てられていた時間帯の通知に対応する予約行が無かった。
     *
     * 代わりに{@link SchedulerStore#getNotificationReservedAt}に保存した発火予定時刻
     * （絶対epoch ms）で判定する（{@link #onQualifyingNotification}参照）。
     */
    private static PendingIntent buildPendingIntent(Context context, int requestCode, String triggerType) {
        Intent intent = new Intent(AlarmReceiver.ACTION_SCHEDULED_RUN);
        intent.setClass(context, AlarmReceiver.class);
        intent.putExtra(EXTRA_TRIGGER, triggerType);
        return PendingIntent.getBroadcast(context, requestCode, intent, PendingIntent.FLAG_UPDATE_CURRENT);
    }

    private static void cancel(Context context, int requestCode, String triggerType) {
        AlarmManager am = (AlarmManager) context.getSystemService(Context.ALARM_SERVICE);
        if (am == null) {
            return;
        }
        am.cancel(buildPendingIntent(context, requestCode, triggerType));
    }

    private static void cancelAll(Context context) {
        cancel(context, REQUEST_CODE_COMPLEMENT, TRIGGER_COMPLEMENT);
        cancel(context, REQUEST_CODE_NOTIFICATION, TRIGGER_NOTIFICATION);
        cancel(context, REQUEST_CODE_RETRY, TRIGGER_RETRY);
        // OFFにする・再起動時に再構成する際は、通知引き金の予約状態も一緒に消す
        // （design.md追補 2026-10-09。disable()はここを経由する）。
        SchedulerStore.clearNotificationReservedAt(context);
        // 空振り検知用の発火予定時刻も一緒に消す（design.md追補「電池最適化で後回しにされた
        // ことを検知・記録・復旧できる仕組み」2026-11-26）: ここでcancelした分は「OSが発火を
        // 遅らせた空振り」ではなく「意図してcancelした」だけなので、消さずに残すと次にONに
        // した時や次の入口チェックで本物の空振りと誤判定してしまう。呼び出し元（disable等）
        // が本物の空振りを記録したい場合は、cancelAllを呼ぶ前にcheckStaleScheduledFiresを
        // 呼んでおくこと（disable()参照）。
        for (String triggerType : ALL_TRIGGERS) {
            SchedulerStore.clearScheduledFireAt(context, triggerType);
        }
    }

    /**
     * 正確/不正確の状態が切り替わったときだけ通知する（毎回の発火ごとに出すとコアタイムで
     * 積まれてしまうため）。design.md: 「黙って精度が落ちるのを防ぐ」。
     */
    private static void notifyIfExactModeChanged(Context context, boolean nowExact) {
        boolean previouslyExact = SchedulerStore.wasLastScheduleExact(context);
        if (nowExact == previouslyExact) {
            return;
        }
        String title = nowExact
                ? "アプリ内タイマー: 正確なアラームに復帰"
                : "アプリ内タイマー: 不正確なアラームに切替";
        String body = nowExact
                ? "setExactAndAllowWhileIdleが使えるようになりました。"
                : "setExactAndAllowWhileIdleが使えないため、setAndAllowWhileIdle（不正確）に"
                        + "切り替えました。発火の間隔がずれる場合があります。";
        NotificationCompat.ensureChannel(context, UnlockAccessibilityService.CHANNEL_ID, "SA LINE Export");
        Notification.Builder builder = NotificationCompat.newBuilder(context, UnlockAccessibilityService.CHANNEL_ID)
                .setContentTitle(title)
                .setContentText(body)
                .setSmallIcon(android.R.drawable.ic_dialog_info)
                .setAutoCancel(true);
        NotificationManager nm = (NotificationManager) context.getSystemService(Context.NOTIFICATION_SERVICE);
        if (nm != null) {
            nm.notify(NOTIFICATION_ID_SCHEDULER, builder.build());
        }
    }

    // ---- 電池最適化の除外（design.md追補「電池最適化で後回しにされたことを検知・記録・
    //      復旧できる仕組み」2026-11-26） --------------------------------------------------

    /**
     * 電池最適化の除外（{@code PowerManager#isIgnoringBatteryOptimizations}）の現在値を取る。
     * {@code isIgnoringBatteryOptimizations}はAPI23で追加されたメソッドのため、minSdk 23の
     * android.jar(API23)から直接呼べる（{@link #trySetExactAndAllowWhileIdle}付近のコメントに
     * あるcanScheduleExactAlarms（API31）のようなリフレクションは不要）。
     * {@link PowerManager}が取得できない場合や例外時はnull（「不明」）を返す。呼び出し元は
     * 必ずnullを扱い、落ちないこと。
     */
    static Boolean isIgnoringBatteryOptimizations(Context context) {
        PowerManager pm = (PowerManager) context.getSystemService(Context.POWER_SERVICE);
        if (pm == null) {
            return null;
        }
        try {
            return Boolean.valueOf(pm.isIgnoringBatteryOptimizations(context.getPackageName()));
        } catch (RuntimeException e) {
            Log.w(TAG, "isIgnoringBatteryOptimizations failed: " + e);
            return null;
        }
    }

    /**
     * 電池最適化の除外状態が変化したときだけ{@link RunLogger}へ記録する。design.md追補
     * 「電池最適化で後回しにされたことを検知・記録・復旧できる仕組み」(2026-11-26):
     * 現在はADBで除外済みだが、ユーザー操作やSamsungのスリープ機能で失われうる。失われても
     * 今は誰も気づけないため、{@link #notifyIfExactModeChanged}と同じ「前回値と比較し、
     * 変わったときだけ記録する」作りで検知する（毎回記録するとログが膨らむため）。
     * 不明（{@link #isIgnoringBatteryOptimizations}がnull）のときは前回値も変えず、何もしない。
     */
    private static void checkBatteryOptimizationExemptionChanged(Context context) {
        Boolean nowIgnoring = isIgnoringBatteryOptimizations(context);
        if (nowIgnoring == null) {
            return;
        }
        boolean previouslyIgnoring = SchedulerStore.wasLastIgnoringBatteryOptimizations(context);
        if (nowIgnoring.booleanValue() == previouslyIgnoring) {
            return;
        }
        SchedulerStore.setLastIgnoringBatteryOptimizations(context, nowIgnoring.booleanValue());
        RunLogger.logBatteryExemptionChanged(context, nowIgnoring.booleanValue());
    }

    // ---- 空振り検知（design.md追補「電池最適化で後回しにされたことを検知・記録・復旧できる
    //      仕組み」2026-11-26） ----------------------------------------------------------------

    /**
     * 予約・発火などスケジューラの入口を通るたびに呼び、引き金（{@link #ALL_TRIGGERS}）ごとに
     * 保存されている発火予定時刻（{@link SchedulerStore#getScheduledFireAt}）が現在より
     * {@link #STALE_FIRE_THRESHOLD_MS}以上過去のまま残っていないかを確認する。
     *
     * 省電力区分が上がるとAlarmManagerの発火が（この端末では）1時間に1回などに制限され、
     * 予約した時刻を過ぎても発火しない「空振り」が起きる（実機2026-11-26で48分・予約4回・
     * 実行0回を確認）。見つかった空振りは{@link RunLogger#logMissedFire}へ1行記録し、
     * 保存値を消す（消さないと次の入口チェックで何度も記録してしまう）。
     *
     * 既存の予約間隔・タイミング（FLOOR_INTERVAL_MS等）には一切影響しない（記録を足すだけ）。
     */
    private static void checkStaleScheduledFires(Context context) {
        long now = System.currentTimeMillis();
        for (String triggerType : ALL_TRIGGERS) {
            long scheduledAt = SchedulerStore.getScheduledFireAt(context, triggerType);
            if (scheduledAt <= 0) {
                continue;
            }
            long lateByMs = now - scheduledAt;
            if (lateByMs >= STALE_FIRE_THRESHOLD_MS) {
                RunLogger.logMissedFire(context, labelFor(triggerType), scheduledAt, lateByMs);
                SchedulerStore.clearScheduledFireAt(context, triggerType);
            }
        }
    }
}
