package jp.salesanchor.phonesecretary;

import android.util.Log;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.security.SecureRandom;

/**
 * トークン(token.txt)・ソルト(salt.txt)の生成と永続化。初回起動時にSecureRandomで
 * 32文字の英数字を生成し、/sdcard/salesanchor/phone-secretary/ に保存して以後は
 * 再利用する。トークンもソルトも同じ仕組みで扱う（指示: 「tokenと同じ扱い」）。
 */
final class SecretFiles {

    private static final String TAG = "SAPhoneSecretary";
    private static final String ALPHABET =
            "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789";
    private static final int SECRET_LENGTH = 32;

    static final File BASE_DIR = new File("/sdcard/salesanchor/phone-secretary");
    private static final File TOKEN_FILE = new File(BASE_DIR, "token.txt");
    private static final File SALT_FILE = new File(BASE_DIR, "salt.txt");

    private static final Object LOCK = new Object();
    private static volatile String cachedToken;
    private static volatile String cachedSalt;

    private SecretFiles() {
    }

    static String getOrCreateToken() {
        if (cachedToken != null) {
            return cachedToken;
        }
        synchronized (LOCK) {
            if (cachedToken == null) {
                cachedToken = getOrCreate(TOKEN_FILE);
            }
            return cachedToken;
        }
    }

    static String getOrCreateSalt() {
        if (cachedSalt != null) {
            return cachedSalt;
        }
        synchronized (LOCK) {
            if (cachedSalt == null) {
                cachedSalt = getOrCreate(SALT_FILE);
            }
            return cachedSalt;
        }
    }

    private static String getOrCreate(File file) {
        try {
            if (file.exists()) {
                String existing = readFirstLine(file);
                if (existing != null && existing.length() > 0) {
                    return existing;
                }
            }
            String generated = generateRandomSecret();
            writeFile(file, generated);
            return generated;
        } catch (Exception e) {
            Log.e(TAG, "secret file handling failed for " + file, e);
            // ファイルに保存できない場合でも、プロセス内では一貫した値を返す
            // （保存できていないので再起動すれば生成し直しになることは許容する）。
            return generateRandomSecret();
        }
    }

    private static String readFirstLine(File file) throws Exception {
        FileInputStream in = new FileInputStream(file);
        try {
            byte[] buf = new byte[256];
            int len = in.read(buf);
            if (len <= 0) {
                return null;
            }
            String text = new String(buf, 0, len, "UTF-8");
            int newline = text.indexOf('\n');
            if (newline >= 0) {
                text = text.substring(0, newline);
            }
            return text.trim();
        } finally {
            in.close();
        }
    }

    private static void writeFile(File file, String content) throws Exception {
        File dir = file.getParentFile();
        if (dir != null && !dir.exists()) {
            dir.mkdirs();
        }
        FileOutputStream out = new FileOutputStream(file, false);
        try {
            out.write(content.getBytes("UTF-8"));
        } finally {
            out.close();
        }
    }

    private static String generateRandomSecret() {
        SecureRandom random = new SecureRandom();
        StringBuilder sb = new StringBuilder(SECRET_LENGTH);
        for (int i = 0; i < SECRET_LENGTH; i++) {
            sb.append(ALPHABET.charAt(random.nextInt(ALPHABET.length())));
        }
        return sb.toString();
    }
}
