package jp.salesanchor.phonesecretary;

import android.content.Context;
import android.database.Cursor;
import android.net.Uri;
import android.provider.ContactsContract;

/**
 * 発信者名の解決。CallLog.Calls.CACHED_NAME が空のときだけ PhoneLookup を使う。
 * READ_CONTACTS が許可されていない場合は例外を飲んでnullを返す。
 */
final class ContactNameResolver {

    private ContactNameResolver() {
    }

    static String resolveName(Context context, String normalizedNumber, String cachedName) {
        if (cachedName != null && cachedName.trim().length() > 0) {
            return cachedName.trim();
        }
        if (normalizedNumber == null || PhoneNumberUtil.UNKNOWN.equals(normalizedNumber)) {
            return null;
        }
        try {
            Uri uri = Uri.withAppendedPath(
                    ContactsContract.PhoneLookup.CONTENT_FILTER_URI,
                    Uri.encode(normalizedNumber));
            Cursor cursor = context.getContentResolver().query(
                    uri, new String[]{ContactsContract.PhoneLookup.DISPLAY_NAME}, null, null, null);
            if (cursor == null) {
                return null;
            }
            try {
                if (cursor.moveToFirst()) {
                    int idx = cursor.getColumnIndex(ContactsContract.PhoneLookup.DISPLAY_NAME);
                    String name = idx >= 0 ? cursor.getString(idx) : null;
                    return (name != null && name.trim().length() > 0) ? name.trim() : null;
                }
                return null;
            } finally {
                cursor.close();
            }
        } catch (SecurityException e) {
            // READ_CONTACTS 未許可。例外を飲んでnullを返す（design指示どおり）。
            return null;
        } catch (Exception e) {
            return null;
        }
    }
}
