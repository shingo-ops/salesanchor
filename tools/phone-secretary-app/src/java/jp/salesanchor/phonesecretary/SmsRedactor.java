package jp.salesanchor.phonesecretary;

import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * recent_sms が返す本文から「認証コードらしき数字列」を伏せる（ADR-1094 便D・
 * design.md「認証コードの伏せ方」）。
 *
 * 規則: 本文の中で、前後が数字でない4〜8桁の連続した数字を"****"に置き換える
 * （lookaroundで「9桁以上の連続のうち4〜8桁だけを切り出す」ことを防ぐ＝規則の
 * 文字どおり「4〜8桁の連続」のみを対象にする。固定電話番号などの9桁以上の連続は
 * 対象外）。置き換えが1つでも起きたら、末尾に伏せた旨の注記を付ける（design指示
 * どおり「伏せた事実を隠さない」）。
 *
 * 金額・日付も数字なので伏せ過ぎることは起こる（design承知のうえの割り切り）。
 * 全文がどうしても必要なときは read_sms_full（人の許可が必要）を使う。
 */
final class SmsRedactor {

    private static final Pattern CODE_PATTERN = Pattern.compile("(?<!\\d)\\d{4,8}(?!\\d)");
    private static final String MASK = "****";
    static final String REDACTED_NOTE = "（認証コードらしき数字は伏せています）";

    private SmsRedactor() {
    }

    static Result redact(String body) {
        if (body == null) {
            return new Result("", false);
        }
        Matcher matcher = CODE_PATTERN.matcher(body);
        if (!matcher.find()) {
            return new Result(body, false);
        }
        String replaced = matcher.replaceAll(MASK);
        return new Result(replaced + "\n" + REDACTED_NOTE, true);
    }

    static final class Result {
        final String text;
        final boolean redacted;

        Result(String text, boolean redacted) {
            this.text = text;
            this.redacted = redacted;
        }
    }
}
