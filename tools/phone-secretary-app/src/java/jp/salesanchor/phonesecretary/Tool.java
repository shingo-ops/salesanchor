package jp.salesanchor.phonesecretary;

import android.content.Context;

import org.json.JSONObject;

/**
 * ADR-1094 便A（道具一覧カタログ化）: 道具1本ごとに「名乗り」（name・title・
 * description・inputSchema・読み取り専用等の annotations・requires_human）と
 * 「実行本体」（execute）を同じ場所（サブクラス1つ）に持たせるための形。
 *
 * 一覧（{@link ToolCatalog}）はこの形で登録された実装そのものを数えて作る。
 * 別表は作らない＝宣言と実装が食い違うことが原理的に起きない。
 *
 * requires_human は「危ない操作だけ人が端末で許可を押す」の印の定義（便A）。
 * 便Aでは{@link #declaration()}に載せて受付へ申告するだけで、実行を止める
 * 強制はしない（強制は便Bで足す）。
 */
abstract class Tool {

    private final String name;
    private final String title;
    private final String description;
    private final JSONObject inputSchema;
    private final boolean readOnlyHint;
    private final boolean destructiveHint;
    private final boolean idempotentHint;
    private final boolean openWorldHint;
    private final boolean requiresHuman;

    Tool(String name, String title, String description, JSONObject inputSchema,
            boolean readOnlyHint, boolean destructiveHint, boolean idempotentHint,
            boolean openWorldHint, boolean requiresHuman) {
        this.name = name;
        this.title = title;
        this.description = description;
        this.inputSchema = inputSchema;
        this.readOnlyHint = readOnlyHint;
        this.destructiveHint = destructiveHint;
        this.idempotentHint = idempotentHint;
        this.openWorldHint = openWorldHint;
        this.requiresHuman = requiresHuman;
    }

    final String name() {
        return name;
    }

    /**
     * 受付の POST /device/hello へ送る名乗り本体。MCP の tools/list が返す形
     * （name/title/description/inputSchema/annotations）に requires_human を
     * 加えたもの。呼ぶたびに新しい JSONObject を組み立てる。
     */
    final JSONObject declaration() throws Exception {
        JSONObject annotations = new JSONObject();
        annotations.put("title", title);
        annotations.put("readOnlyHint", readOnlyHint);
        annotations.put("destructiveHint", destructiveHint);
        annotations.put("idempotentHint", idempotentHint);
        annotations.put("openWorldHint", openWorldHint);

        JSONObject json = new JSONObject();
        json.put("name", name);
        json.put("title", title);
        json.put("description", description);
        json.put("inputSchema", inputSchema);
        json.put("annotations", annotations);
        json.put("requires_human", requiresHuman);
        return json;
    }

    /** 実行本体。失敗は ToolException（素人にも分かる日本語）で表す。 */
    abstract JSONObject execute(Context context, JSONObject arguments) throws ToolException;
}
