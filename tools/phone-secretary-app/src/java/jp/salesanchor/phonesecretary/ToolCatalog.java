package jp.salesanchor.phonesecretary;

import org.json.JSONArray;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

/**
 * ADR-1094 便A（道具一覧カタログ化）: 道具の一覧の正本。
 *
 * 一覧は、登録された {@link Tool} の実装そのものを数えて作る（別表は作らない）。
 * ここに道具を1本足すだけで、ローカルHTTP（RequestRouter）・受付への申告
 * （CloudLinkWorkerのdevice/hello）・受付からの仕事票（CloudLinkWorkerの
 * device/pull）の3経路すべてに同時に反映される。
 */
final class ToolCatalog {

    static final Tool MISSED_CALLS;
    static final Tool CALL_BACK;
    static final Tool LABEL_CALLER;
    // ADR-1094 便D（SMSの確認と返信）。
    static final Tool RECENT_SMS;
    static final Tool READ_SMS_FULL;
    static final Tool SEND_SMS;

    private static final List<Tool> TOOLS;

    static {
        MISSED_CALLS = new MissedCallsTool();
        CALL_BACK = new CallBackTool();
        LABEL_CALLER = new LabelCallerTool();
        RECENT_SMS = new RecentSmsTool();
        READ_SMS_FULL = new ReadSmsFullTool();
        SEND_SMS = new SendSmsTool();

        List<Tool> list = new ArrayList<>();
        list.add(MISSED_CALLS);
        list.add(CALL_BACK);
        list.add(LABEL_CALLER);
        list.add(RECENT_SMS);
        list.add(READ_SMS_FULL);
        list.add(SEND_SMS);
        TOOLS = Collections.unmodifiableList(list);
    }

    private ToolCatalog() {
    }

    static List<Tool> tools() {
        return TOOLS;
    }

    /** 名前で道具を探す。無ければnull（受付の写しに無い名前の拒否はサーバー側の仕事）。 */
    static Tool find(String name) {
        for (Tool tool : TOOLS) {
            if (tool.name().equals(name)) {
                return tool;
            }
        }
        return null;
    }

    /** 受付へ device/hello で送る名乗りの配列（登録順）。 */
    static JSONArray declarations() throws Exception {
        JSONArray array = new JSONArray();
        for (Tool tool : TOOLS) {
            array.put(tool.declaration());
        }
        return array;
    }

    /**
     * 一覧の指紋（中身から計算するSHA-256・16進小文字）。CloudLinkWorkerが
     * これを使って「見張りの開始時」と「指紋が変わったとき」にdevice/hello
     * を送る（変わっていないときは送らない）。
     */
    static String catalogHash() throws Exception {
        String canonical = declarations().toString();
        MessageDigest digest = MessageDigest.getInstance("SHA-256");
        byte[] hash = digest.digest(canonical.getBytes(StandardCharsets.UTF_8));
        StringBuilder sb = new StringBuilder(hash.length * 2);
        for (byte b : hash) {
            sb.append(String.format("%02x", b));
        }
        return sb.toString();
    }
}
