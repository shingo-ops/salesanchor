# demo-script: Google の審査に出すデモ動画の台本（手順5）

- 状態: **台本の草案**（設計案作成済み・PO 承認前）。撮影・公開（手順6）は PO の決定の後。
- 親の手順書: `docs/handoff/google-oauth-verification/design.md` §3 の手順5・§9-3
- 根拠: `docs/handoff/google-oauth-verification/recon.md` §4（Google の決まり: 英語の画面・同意の流れ・同意画面のアプリ名・アドレスバーの OAuth クライアント ID・権限ごとの機能）
- 基準: `origin/main`（2026-12-04 JST に読んだ）

## 1. 目的と合否

Google の審査の人が、動画だけで「アプリ名」「クライアント ID」「2つの権限それぞれの使い道」を確かめられること。

| 基準 | 検証方法 |
|---|---|
| D1 画面の文がすべて英語 | 撮った動画を通して見て、日本語の文字が映る場面を数える（0 件） |
| D2 Google の同意画面で、アプリ名 `Sales Anchor` が読める | 該当の場面で止めて目視（○×） |
| D3 同意画面の間に、アドレスバーの `client_id=730863365967-...` が読める大きさで映る | 該当の場面で止めて目視（○×）。値の全体は伏せない（審査の人が照らすため） |
| D4 同意画面に2つの権限（予定の操作・カレンダーの設定を見る）が出て、両方にチェックが入る | 該当の場面で目視（○×） |
| D5 `calendar.events.owned` の使い道（予定の表示・作成・Meet・色・変更・削除）が各1回以上映る | 場面の表と照らして数える（6/6） |
| D6 `calendar.calendars.readonly` の使い道（Google の予定のラベル24色をアプリで同じ色で出す）が1回以上映る | 該当の場面で目視（○×） |
| D7 連携を外すと Google 側の許可も取り消されることが映る | 該当の場面で目視（○×） |
| D8 個人の予定・顧客名・メールアドレス（撮影するアカウント以外）が映らない | 通して見て数える（0 件） |

## 2. 撮る前の準備（事実と前提）

- 言語の切り替え: 画面右上の利用者の欄（引き出し）の地球の印のボタン（`frontend/src/components/DesktopShell.tsx:473-479`）。押すと英語になる。
- 連携の場所: 予定の設定ページ `https://app.salesanchor.jp/schedule/settings` の「Google Calendar connection」の節（`frontend/src/pages/schedule/ScheduleSettingsPage.tsx:636`、文は `frontend/src/locales/en.json:3650-3659`）。
- 連携できるのは会社の管理者だけ（`backend/app/routers/google_calendar.py:196` `require_tenant_admin`）。撮る人は管理者のアカウントで入る。
- 同意画面は毎回出る（`backend/app/services/google_calendar.py:163` `prompt="consent"`）。同じタブで Google の画面へ移る（`frontend/src/pages/schedule/ScheduleSettingsPage.tsx:305` `window.location.href`）。だからアドレスバーに Google の住所と `client_id` が出る。
- 今つないでいる会社で撮ると、一度「Disconnect」してからつなぎ直すことになる。外している間（1〜2分）は、その会社の予定が Google に送られない。【未確認】つなぎ直しで変更の知らせ（webhook）が自動で付き直るか。撮った後に「Google Calendar connected」と「Last sync」の表示で確かめる。
- この「外す→つなぐ」は、手順4の本番の確かめ（外すと Google の許可が取り消される）も兼ねる。
- Google のアカウント側: 撮影の前に Google の言語を英語にする（myaccount.google.com の言語）。同意画面を英語で映すため。
- Google カレンダー側: 撮影用の予定だけが映る日を選ぶ（D8）。本物のお客さんの予定が並ぶ週は映さない。
- 画面の大きさ: アドレスバーの文字が読めるよう、ブラウザの拡大は 100% 以上。録画は Mac の画面収録（command＋shift＋5）でよい。音声は無しでよい（場面の説明は字幕か画面のタイトルで足りる。recon §4 で読んだ Google の決まりに音声の記載は無い）。

## 3. 場面の順番（目安 3〜4 分）

| 順 | 映すもの | 操作 | 合否の基準 |
|---|---|---|---|
| 1 | アプリにログインした画面（英語） | 地球の印で英語に切り替える | D1 |
| 2 | 予定の設定ページの「Google Calendar connection」 | `/schedule/settings` を開く。つないでいれば「Disconnect」を押し、「This also revokes the permission on Google's side.」の文を映してから外す | D7 |
| 3 | 別のタブで Google アカウントの「Third-party apps & services」 | その一覧に Sales Anchor が無いことを映す（場所は recon §4-3 の最後の行） | D7 |
| 4 | 設定ページに戻り「Connect Google Calendar」 | 押すと「Before you connect Google Calendar」が出る。2つの説明の行（予定の操作・色の設定を見る）を映し「Continue to Google」 | D4 の前ぶれ |
| 5 | Google のアカウントを選ぶ画面 | アドレスバーを拡大して映す（`accounts.google.com/...client_id=730863365967-...`） | D3 |
| 6 | Google の同意画面 | アプリ名「Sales Anchor」を映す。2つの権限の行を映し、両方にチェックを入れて「Continue」 | D2・D4 |
| 7 | アプリに戻った設定ページ | 「Successfully connected」と「Google Calendar connected」「Last sync」を映す | — |
| 8 | 予定の画面 `/schedule`（週の表示） | Google で作った撮影用の予定が、アプリに並んで出ているのを映す | D5（表示） |
| 9 | 予定を作る | 空いた枠を押し、題名を入れ、「Add Google Meet video conferencing」を入れて、色を選んで保存。「Join with Google Meet」が出るのを映す | D5（作成・Meet・色） |
| 10 | Google カレンダーの別タブ | 9 の予定が同じ時刻・同じ色・Meet 付きで出ているのを映す | D5 |
| 11 | Google カレンダーで撮影用の予定の色を予定のラベルで変える | アプリに戻り、同じ色に変わったのを映す（Google のラベルの色を読むのが `calendar.calendars.readonly` の使い道） | D6 |
| 12 | アプリで 9 の予定の題名を変え、その後に消す | Google カレンダー側でも変わる・消えるのを映す | D5（変更・削除） |
| 13 | 終わり | 予定の設定ページを映して止める | — |

- 場面 11 の色の取り込みは、Google で作った予定にだけ効く（ADR-1081 What 4）。撮影用の予定は Google 側で作っておく。
- 【未確認】場面 11 で、Google で色を変えてからアプリに出るまでの秒数。変更の知らせ（webhook）で届く作り（`backend/app/services/google_webhook.py`）だが、実測していない。撮影の前に1回試す。

## 4. 審査に書く権限ごとの説明（手順8で使う下書き・英語）

- `https://www.googleapis.com/auth/calendar.events.owned`: Sales Anchor shows the user's own Google Calendar events on the in-app schedule, and creates, edits and deletes the events the user makes in the app (including Google Meet links and event colors) so both calendars stay the same. A narrower read-only scope cannot write events, and the app only touches calendars the user owns.
- `https://www.googleapis.com/auth/calendar.calendars.readonly`: Sales Anchor reads the calendar's event label settings (the 24 label colors) so that an event colored in Google Calendar shows the same color in the app. The app never changes calendar settings.
- 文は手順8の同意票の前に、Google の入力欄の字数の上限を見て直す。

## 5. 維持の仕組み

- 守り手: Opus（設計担当）。画面の文（`frontend/src/locales/en.json:3650-3659`）か連携の流れが変わったら、撮り直しが要るかをこの台本の場面の表と照らして決める。
- 審査に出した後に Google から動画の直しを求められたら、この台本を直してから撮り直す。

## 6. 決めてもらうこと（PO）

1. 誰がどの会社のアカウントで撮るか（design.md §9-3）。今つないでいる会社で撮るなら、外す1〜2分の間は予定が Google に送られない。
2. いつ撮るか（手順4の本番の確かめを同じ時に行う）。

## 7. 外部・過去事例の参照と我々への応用

- 使わない。理由: 動画の条件は Google の公式の決まり（recon §4）そのもので、他社の動画は条件の証明にならない。
