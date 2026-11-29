package jp.salesanchor.phonesecretary;

/**
 * 正規化済み番号（PhoneNumberUtil.normalize の出力）から、番号の種別を判定する。
 * 「要確認」と「広告・営業の可能性が高い」を分けるための分類はここに集約する
 * （PhoneNumberUtilは正規化・マスクの責務に留め、種別の判定はここに持つ）。
 */
final class NumberKind {

    static final String TOLLFREE = "tollfree";
    static final String NAVIDIAL = "navidial";
    static final String IP = "ip";
    static final String MOBILE = "mobile";
    static final String LANDLINE = "landline";
    static final String UNKNOWN = "unknown";

    private NumberKind() {
    }

    /**
     * 正規化済み番号の先頭から種別を決める。
     *   0120 / 0800 始まり  -> tollfree（フリーダイヤル）
     *   0570 始まり         -> navidial（ナビダイヤル）
     *   050 始まり          -> ip（IP電話）
     *   090/080/070 始まり  -> mobile（携帯）
     *   0 始まり（上記以外）  -> landline（固定電話）
     *   それ以外・空・正規化不能 -> unknown（不明）
     *
     * 判定順が重要: "0800" は "080"（携帯の先頭3桁）にも前方一致するため、
     * tollfree の判定をmobileより先に行う。
     */
    static String classify(String normalizedNumber) {
        if (normalizedNumber == null || PhoneNumberUtil.UNKNOWN.equals(normalizedNumber)
                || normalizedNumber.length() == 0) {
            return UNKNOWN;
        }
        if (normalizedNumber.startsWith("0120") || normalizedNumber.startsWith("0800")) {
            return TOLLFREE;
        }
        if (normalizedNumber.startsWith("0570")) {
            return NAVIDIAL;
        }
        if (normalizedNumber.startsWith("050")) {
            return IP;
        }
        if (normalizedNumber.startsWith("090") || normalizedNumber.startsWith("080")
                || normalizedNumber.startsWith("070")) {
            return MOBILE;
        }
        if (normalizedNumber.startsWith("0")) {
            return LANDLINE;
        }
        return UNKNOWN;
    }

    /**
     * 「広告・営業の可能性が高い」側の種別かどうか（tollfree/navidial/ip）。
     * check / ad_likely の振り分けはここだけで判断する。
     */
    static boolean isAdLikely(String kind) {
        return TOLLFREE.equals(kind) || NAVIDIAL.equals(kind) || IP.equals(kind);
    }
}
