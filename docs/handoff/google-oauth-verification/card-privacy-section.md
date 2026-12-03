# 実装カード: 個人情報のページに「Google Calendar Integration」の節を足す（審査 手順3）

- 設計: `docs/handoff/google-oauth-verification/design.md` §3 手順3・§4（§4-1 に PO 承認を記録）
- PO 承認: 文案（§4-1）を PO が「1」で承認（このセッション・2026-12-02 JST に受領）。
- 触るファイルは **`lp/src/pages/privacy.astro` の 1 つだけ**。ほかのファイル・画面・裏側・DB は触らない。

## 変更1 見出しの版と日付（`lp/src/pages/privacy.astro:14-16`）

変更前:
```
    Effective Date: December 1, 2026<br>
    Last Updated: November 8, 2026<br>
    Version: 1.8
```
変更後:
```
    Effective Date: December 17, 2026<br>
    Last Updated: December 3, 2026<br>
    Version: 1.9
```

## 変更2 新しい節 14 を足し、今の 14 を 15 にする（`lp/src/pages/privacy.astro:410` の `<h2>14. Contact Information</h2>` の直前）

理由: 節 5〜13 の番号を変えると、本文中の「Section 7」「Section 9」「Section 13」の参照と改定履歴の「§」がずれる。今の 14（連絡先）を参照する文は無い（`grep -n "Section 14\|§14" lp/src/pages/privacy.astro` で 0 件を確かめること）。

`<h2>14. Contact Information</h2>` の直前に、次をそのまま足す（前後に空行 1 つ）:

```html
  <h2>14. Google Calendar Integration</h2>
  <p>This section applies only when a client company connects a Google account to the Service's schedule feature.</p>
  <ul>
    <li><strong>What we access:</strong> When a client company administrator connects a Google account, the Service accesses the events on that account's own calendar (title, date and time, location, description, color, and Google Meet link) and the calendar's color label settings. We request only two permissions: <code>calendar.events.owned</code> and <code>calendar.calendars.readonly</code>.</li>
    <li><strong>How we use it:</strong> We use this data only to show the events on the Service's schedule page and to keep events created or edited in the Service in sync with Google Calendar.</li>
    <li><strong>Storage:</strong> Imported events are stored in the Service's database in Japan (SAKURA internet Inc.). Access tokens are stored encrypted.</li>
    <li><strong>Sharing:</strong> Imported events are visible only to the person who connected the account, unless that person chooses to share a specific event with colleagues in the same client company. We do not sell this data, use it for advertising, use it to train AI models, or send it to any AI service (including Google Gemini).</li>
    <li><strong>Disconnecting and deletion:</strong> An administrator can disconnect at any time from the schedule settings page. Disconnecting revokes the Service's access at Google. Events already imported remain in the Service. They can be deleted in the Service, or on request under Section 9.</li>
    <li><strong>Limited Use:</strong> Sales Anchor's use and transfer to any other app of information received from Google APIs will adhere to the <a href="https://developers.google.com/terms/api-services-user-data-policy">Google API Services User Data Policy</a>, including the Limited Use requirements.</li>
  </ul>
```

続けて、今の連絡先の節の番号だけを変える（中身は変えない）:
- `<h2>14. Contact Information</h2>` → `<h2>15. Contact Information</h2>`
- `<h3>14.1 Inquiries Regarding this Policy</h3>` → `<h3>15.1 Inquiries Regarding this Policy</h3>`
- `<h3>14.2 Supervisory Authority</h3>` → `<h3>15.2 Supervisory Authority</h3>`
- ほかに `14.` で始まる見出しがあれば同じく 15 へ（`grep -n "<h[234]>14" lp/src/pages/privacy.astro` で全部を確かめ、PR 本文に一覧を書く）。

## 変更3 改定履歴に 1 行足す（`lp/src/pages/privacy.astro:395` の 1.8 の行の直後）

```html
      <tr><td>1.9</td><td>2026-12-03</td><td>§14 added: Google Calendar Integration (data accessed, use, storage, sharing, disconnecting, Limited Use statement); former §14 Contact Information renumbered to §15 (effective December 17, 2026)</td></tr>
```

## 触らない
- 節 1〜13 の本文・番号。§7.2 の表。`lp/src/layouts/LegalLayout.astro`。ほかの LP のページ。`frontend/`・`backend/`。

## 確かめ（実装役が行い、生の出力を PR 本文に貼る）
| 基準 | 確かめ方 |
|---|---|
| P1 版が 1.9・効き始め December 17, 2026 | `grep -n "Version: 1.9\|Effective Date: December 17, 2026\|Last Updated: December 3, 2026" lp/src/pages/privacy.astro` が 3 行 |
| P2 新しい節が 14 番で 1 つ | `grep -c "<h2>14. Google Calendar Integration</h2>" lp/src/pages/privacy.astro` が 1 |
| P3 連絡先が 15 番 | `grep -n "<h2>15. Contact Information</h2>\|<h3>15.1\|<h3>15.2" lp/src/pages/privacy.astro` が 3 行・`grep -c "<h[23]>14\.[0-9]" lp/src/pages/privacy.astro` が 0 |
| P4 宣言の文が Google の見本どおり | `grep -c "use and transfer to any other app of information received from Google APIs will adhere to" lp/src/pages/privacy.astro` が 1 |
| P5 LP が組み立てられる | `cd lp && npm ci && npm run build` が成功（出力の最後 20 行を貼る） |
| P6 差分は 1 ファイル | `git diff --name-only origin/main...HEAD` が `lp/src/pages/privacy.astro` とこのカード・設計・台帳だけ |

迷ったら止まり、`NEEDS_DECISION:` で返す。
