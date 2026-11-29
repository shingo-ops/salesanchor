package jp.salesanchor.phonesecretary;

import android.app.KeyguardManager;
import android.content.Context;
import android.content.Intent;
import android.net.Uri;
import android.os.PowerManager;
import android.util.Log;

import org.json.JSONObject;

/**
 * missed_calls/call_back/label_callerの実行本体。ローカルHTTP（RequestRouter経由の
 * /missed・/callback・/label）と、受付（VPS）からの仕事票（CloudLinkWorker経由）の
 * 両方が同じコードを通るようにするための切り出し。
 *
 * 失敗はToolExceptionで表す。メッセージは素人にも分かる日本語（受付のdevice/result
 * のerror欄にそのまま載る）。生の電話番号はメッセージにもdataにも絶対に入れない
 * （マスク済みのみ）。
 */
final class ToolExecutor {

    private static final String TAG = "SAPhoneSecretary";

    private static final String ERROR_PERMISSION_DENIED =
            "通話履歴を読む権限が許可されていません。アプリを開いて権限を許可してください。";
    private static final String ERROR_ID_REQUIRED =
            "id を指定してください。missed_calls の結果にある [id: ...] を渡してください。";
    private static final String ERROR_ID_NOT_FOUND =
            "その id の相手が見つかりませんでした。もう一度 missed_calls から選び直してください。";
    private static final String ERROR_LABEL_INVALID =
            "label は important（重要） / noise（雑音） / clear（ラベル解除） の"
                    + "いずれかで指定してください。";

    private ToolExecutor() {
    }

    static JSONObject missedCalls(Context context, int days) throws ToolException {
        try {
            return new JSONObject(CallLogRepository.buildMissedSummaryJson(context, days));
        } catch (SecurityException e) {
            throw new ToolException(403, ERROR_PERMISSION_DENIED);
        } catch (Exception e) {
            Log.e(TAG, "missed call summary failed", e);
            throw new ToolException(500, "不在着信の集計に失敗しました。しばらくしてからもう一度お試しください。");
        }
    }

    static JSONObject callBack(Context context, String id) throws ToolException {
        if (id == null || id.length() == 0) {
            throw new ToolException(400, ERROR_ID_REQUIRED);
        }
        try {
            String salt = SecretFiles.getOrCreateSalt();
            CallIdResolver.ResolvedNumber resolved = CallIdResolver.resolveNumberById(context, id, salt);
            if (resolved == null) {
                throw new ToolException(404, ERROR_ID_NOT_FOUND);
            }
            String name = ContactNameResolver.resolveName(
                    context, resolved.normalizedNumber, resolved.cachedName);
            String masked = PhoneNumberUtil.maskOrUnknown(resolved.normalizedNumber);

            // 2026-11-29実測: 前景サービスからのstartActivity(ACTION_DIAL)はAndroidの
            // 背景起動制限で黙って止まることがある（例外は飛ばない）。なので通知は
            // いつでも必ず出す（これが確実な道）。直接起動は「できるときだけ試す」
            // 追加の近道に位置づけを変える。
            CallbackNotifier.notify(context, name, masked, resolved.normalizedNumber);
            boolean opened = tryDirectOpen(context, resolved.normalizedNumber);

            JSONObject json = new JSONObject();
            json.put("opened", opened);
            json.put("notified", true);
            json.put("name", name == null ? JSONObject.NULL : name);
            json.put("masked", masked);
            return json;
        } catch (ToolException e) {
            throw e;
        } catch (SecurityException e) {
            throw new ToolException(403, ERROR_PERMISSION_DENIED);
        } catch (Exception e) {
            Log.e(TAG, "callback failed", e);
            throw new ToolException(500, "かけ直しの準備に失敗しました。しばらくしてからもう一度お試しください。");
        }
    }

    /**
     * 画面が点いていて鍵が外れているときだけ、ACTION_DIALの直接起動を試す
     * （ACTION_DIALのみ使用。ACTION_CALLは使わない＝発信ボタンは人が押す）。
     * 試さなかった・例外が出たときはfalseを返す（呼び出し元はこれを実態として
     * opened にそのまま使う。通知は既に別途出している）。
     */
    private static boolean tryDirectOpen(Context context, String normalizedNumber) {
        if (!isInteractiveAndUnlocked(context)) {
            return false;
        }
        try {
            Intent intent = new Intent(Intent.ACTION_DIAL,
                    Uri.parse("tel:" + Uri.encode(normalizedNumber)));
            intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            context.startActivity(intent);
            return true;
        } catch (Exception e) {
            Log.w(TAG, "direct dial open failed: " + e);
            return false;
        }
    }

    private static boolean isInteractiveAndUnlocked(Context context) {
        try {
            PowerManager powerManager =
                    (PowerManager) context.getSystemService(Context.POWER_SERVICE);
            KeyguardManager keyguardManager =
                    (KeyguardManager) context.getSystemService(Context.KEYGUARD_SERVICE);
            if (powerManager == null || keyguardManager == null) {
                return false;
            }
            // isKeyguardLockedはAPI22+。minSdk23なのでそのまま使える。
            return powerManager.isInteractive() && !keyguardManager.isKeyguardLocked();
        } catch (Exception e) {
            Log.w(TAG, "screen state check failed: " + e);
            return false;
        }
    }

    static JSONObject labelCaller(Context context, String id, String label) throws ToolException {
        if (id == null || id.length() == 0) {
            throw new ToolException(400, ERROR_ID_REQUIRED);
        }
        if (!"important".equals(label) && !"noise".equals(label) && !"clear".equals(label)) {
            throw new ToolException(400, ERROR_LABEL_INVALID);
        }
        try {
            String salt = SecretFiles.getOrCreateSalt();
            CallIdResolver.ResolvedNumber resolved = CallIdResolver.resolveNumberById(context, id, salt);
            if (resolved == null) {
                throw new ToolException(404, ERROR_ID_NOT_FOUND);
            }
            LabelStore.setLabel(context, resolved.normalizedNumber, label);
            JSONObject json = new JSONObject();
            json.put("saved", true);
            return json;
        } catch (ToolException e) {
            throw e;
        } catch (SecurityException e) {
            throw new ToolException(403, ERROR_PERMISSION_DENIED);
        } catch (Exception e) {
            Log.e(TAG, "label save failed", e);
            throw new ToolException(500, "ラベルの保存に失敗しました。しばらくしてからもう一度お試しください。");
        }
    }
}
