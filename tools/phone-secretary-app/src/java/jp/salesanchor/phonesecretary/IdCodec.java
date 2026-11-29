package jp.salesanchor.phonesecretary;

import java.security.MessageDigest;

/**
 * 正規化済み番号＋端末固有ソルトからidを作る。電話番号そのものをJSONに載せないための
 * 唯一の識別子。同じ番号・同じソルトなら常に同じidになる。
 */
final class IdCodec {

    private static final char[] HEX = "0123456789abcdef".toCharArray();

    private IdCodec() {
    }

    /** "c_" + SHA-256(normalizedNumber + salt) の先頭8文字（16進）。 */
    static String computeId(String normalizedNumber, String salt) {
        try {
            MessageDigest digest = MessageDigest.getInstance("SHA-256");
            byte[] hash = digest.digest((normalizedNumber + salt).getBytes("UTF-8"));
            StringBuilder hex = new StringBuilder(8);
            for (int i = 0; i < 4; i++) {
                int b = hash[i] & 0xff;
                hex.append(HEX[b >>> 4]);
                hex.append(HEX[b & 0x0f]);
            }
            return "c_" + hex;
        } catch (Exception e) {
            throw new RuntimeException("id computation failed", e);
        }
    }
}
