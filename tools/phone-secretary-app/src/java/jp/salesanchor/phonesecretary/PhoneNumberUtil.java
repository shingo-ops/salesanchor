package jp.salesanchor.phonesecretary;

/**
 * 電話番号の正規化・マスク処理。電話番号そのものはレスポンスJSONに含めないため、
 * ここでの処理がid生成・表示マスクの唯一の入口になる。
 */
final class PhoneNumberUtil {

    static final String UNKNOWN = "unknown";

    private PhoneNumberUtil() {
    }

    /**
     * 数字以外を除去し、元の文字列が "+81" で始まる場合は先頭の国番号(81)を "0" に
     * 置き換える（日本の番号を同一視するため）。正規化できない/空の番号は "unknown"。
     */
    static String normalize(String raw) {
        if (raw == null) {
            return UNKNOWN;
        }
        String trimmed = raw.trim();
        boolean plus81 = trimmed.startsWith("+81");

        StringBuilder digits = new StringBuilder();
        for (int i = 0; i < trimmed.length(); i++) {
            char c = trimmed.charAt(i);
            if (c >= '0' && c <= '9') {
                digits.append(c);
            }
        }
        String result = digits.toString();
        if (plus81 && result.startsWith("81")) {
            result = "0" + result.substring(2);
        }
        return result.length() == 0 ? UNKNOWN : result;
    }

    /**
     * 先頭3桁・末尾4桁だけ残し、中間を"*"で埋める。それだけの桁数が無い番号は全て"*"に
     * する（実装判断: head(3)+tail(4)=7桁ちょうどだと中間が0文字になり実質マスク無しに
     * なってしまうため、8桁未満は全てマスクする扱いにした）。"unknown"はそのまま返す。
     */
    static String maskOrUnknown(String normalizedNumber) {
        if (normalizedNumber == null || UNKNOWN.equals(normalizedNumber)) {
            return UNKNOWN;
        }
        int len = normalizedNumber.length();
        if (len < 8) {
            return repeat('*', len);
        }
        String head = normalizedNumber.substring(0, 3);
        String tail = normalizedNumber.substring(len - 4);
        int maskedLen = len - 7;
        return head + repeat('*', maskedLen) + tail;
    }

    private static String repeat(char c, int count) {
        StringBuilder sb = new StringBuilder();
        for (int i = 0; i < count; i++) {
            sb.append(c);
        }
        return sb.toString();
    }
}
