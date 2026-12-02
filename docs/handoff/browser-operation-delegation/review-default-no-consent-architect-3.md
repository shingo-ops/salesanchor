# 審査報告 3回目: Chrome の画面操作を原則「1」なしにする設計 第3版（ADR-1085 便M）

- 審査役: Architect（クラウド・読むだけ）。2026-12-02。
- 対象: 枝 `origin/release/chrome-default-no-consent`（先頭 `e86fa4f5628e1ff90b8f2f70e5f59eafe4b9e5b7`）の `docs/handoff/browser-operation-delegation/design-default-no-consent.md` 第3版（以下「設計」）。
- あわせて読んだ物: 2回目の審査 `origin/release/chrome-default-no-consent-review2` の `review-default-no-consent-architect-2.md`（以下「審査2」）、同じ枝の `survey-m0-allowlist-check.md`（以下「確かめ表」）、origin/main（`8d7e9654e70f13e42ba5de34ca6673e4b9b1b552`）の `docs/handoff/browser-operation-delegation/hooks/`（`chrome_op_guard.py`・`tiers.json`・`chrome_op_record.py`・`chrome_common.py`）・`scripts/dev/chrome-op-log-count.py`・`scripts/dev/chrome-guard-tests.py`・`.github/workflows/agent-hooks-test.yml`・`docs/adr/ADR-1085-browser-operation-delegation.md`・`frontend/src`。
- 書き方: 事実には file:line かコマンドを付けた。推測は【推測】と書いた。見張りの行番号は `git show origin/main:docs/handoff/browser-operation-delegation/hooks/chrome_op_guard.py | cat -n` の物。設計の行番号は `git show origin/release/chrome-default-no-consent:docs/handoff/browser-operation-delegation/design-default-no-consent.md | cat -n` の物。
- 機械の確かめは、設計・確かめ表・`tiers.json`・試験の台本・`ja.json` を `git show` で作業の外の一時の場所（scratchpad）へ出し、読むだけの Python の台本（`python3 -I -B`）で行った。

## 0. 結論（先に）

判定: **APPROVE**（設計合格。下の指摘は全部「直したほうがよい」か「小さい」で、実装役が迷わず作れる。便M1 の作業の札に書き足せば足りる）。

- 審査2の指摘1〜8は、§10-2 の表のとおり全部直っていた（§1）。
- §4-1 のコードの塊は 63行・重なり0・空行0で、「今の5つ ＋ 確かめ表の71名前 − 差し込み7 − パスワード2 − 押せる所0の3」と、数も中身も機械で一致した（§2）。止める語30語に当たる名前は0、最長12字。
- §2 の M1 と §4-4 の2 の表3・合計の行は、main の記録の項目名だけで作れ、期間の切り方も台本の今の作り（`since` 以上 `until` 未満）でずれない（§3）。
- T-M1〜T-M14 は main の試験の作り（`seq`・`rclick`・`last_dec`・`blocked_consent`・`passed_ref`）で書け、期待はどれも見張りのコードの動きと合う（§4）。63名前に差し替えても、今の試験 T1〜T-L12 は崩れない（§4 の終わり）。
- §6 の6・R-M9・R-M10 ほか、設計の file:line は全部 main と一致した（§5）。
- 新しい穴で「直さないと実装できない」物は見つけていない。直したほうがよい物は、T-M14 が読む設計の置き場、表3 のリンクの行の扱い、使い所の控えの最初の作り方の3つ（§6・§7）。

## 1. 観点(1) 審査2の指摘1〜8が第3版で直ったか（§10-2 の表を1行ずつ）

| 指摘 | 設計 §10-2 の対応 | 実物で照らした結果 | 判定 |
|---|---|---|---|
| 1 パスワードを表示 | 2名前を外した。R-M9・§4-1・§4-2 の4・§5・T-M4 | §4-1 のコードの塊（l.78〜l.140）に「パスワードを表示」「パスワードを隠す」は無い（§2 の機械の確かめ）。R-M9（l.52〜l.54）、§4-1 の外した理由（l.147）、§4-2 の種類4（l.159「パスワードの欄を見せるボタン」）、§5（l.222）、T-M4（l.199）がある。`PasswordField.tsx:42` の `aria-label` が名前なので、Chrome の読み取りの名前も同じ文字になる【推測: Chrome の読み取りの名前の決まりは実機で見ていないが、便B の試験の前提と同じ】 | 直った |
| 2 名前の記録は main で済み | R-M2 を足し、§4-4 の2 で「記録の見張りは変えない」 | R-M2（l.42〜l.45）の `chrome_op_guard.py:173`・`:358`・`:229`〜`:234`・`:240`〜`:242` は全部 main と一致（`:173` `info["ref_name"] = name`、`:358` `rec.update(ref_info)`、`:229`〜`:234` button の `ref_name`／`ref_name_masked`、`:240`〜`:242` tab の `ref_name_len`）。§4-4 の2 の終わり（l.184）と §4-4 の5（l.212）に「`_log_detail()` は変えない」 | 直った |
| 3 M1・M2b を同じ数で出す | 表3・合計の行、M1 を数える範囲と期間つきの割合に、M2b の目的 | §2 M1（l.26）、§4-4 の2（l.179〜l.184）。項目名は全部 main の記録にある（§3）。M2b（l.28）に目的あり。ただし表3 のリンクの行の扱いと、M2b で比べる行の絞り方が書かれていない（指摘2） | 直った（小さい残り: 指摘2） |
| 4 数え直しの台本の漏れ | (a)(b)(c)・控えの更新の決まり | §4-4 の3（l.185〜l.193）にある。名前が変数のボタンは §6 の1（l.235）と §7 の8（l.251〜l.253）。控えの最初の作り方が無い（指摘3） | 直った（小さい残り: 指摘3） |
| 5 押せる所が0の名前・名前が変わるボタン | 住所・チャンネル・担当者管理を外した。§6 の6 | 3名前はコードの塊に無い（§2）。R-M10（l.55）・§6 の6（l.240）の file:line は main と一致（§5） | 直った |
| 6 試験の置き場・番号 | T-M1〜T-M14、全角・半角の括弧、一覧の一致 | §4-4 の4（l.194〜l.211）。置き場 `scripts/dev/chrome-guard-tests.py`、T-M5（前後の空白）・T-M7（半角）・T-M13（全角）・T-M14（一致）。T-M14 が読む設計の置き場が無い（指摘1） | 直った（残り: 指摘1） |
| 7 R-M6 の行番号 | R-M7 で `LocaleContext.tsx:64`〜`:73`（`:69`） | 第3版で番号が R-M7 に繰り下がった。main で `const changeLanguage` が `:64`、`api.patch("/staff/me/locale", ...)` が `:69`、`}, []);` が `:73`（`git show origin/main:frontend/src/contexts/LocaleContext.tsx \| sed -n 64,73p`）。`PreferencesSection.tsx:79` は `onChange={(e) => changeLanguage(e.target.value)}` | 直った |
| 8 M3・M4 の端 | M3「最初の月曜から」、M4・§4-3（外す名前の書き方・対象なし） | §2 M3（l.29）・M4（l.30）、§4-3（l.171） | 直った |

まとめ: 8件とも直った。3・4・6 には実装の札で書き足せば足りる小さい残りがある（指摘1〜3）。

## 2. 観点(2) §4-1 のコードの塊が63行・重なり0で、作り方の説明と機械で一致するか

方法: 
1. 確かめ表の「名前ごとの表」（l.11〜l.89）で、判定の列が「通してよい」の行の名前を拾う。
2. 確かめ表 l.439 のとおり English・基本情報・Discord・会話履歴 を除く（→ 71）。
3. `{{` を含む名前（7）、パスワードを表示・パスワードを隠す（2）、住所・チャンネル・担当者管理（3）を除く。
4. main の `tiers.json` の `ref_allow.button_names`（5つ）に、3 の結果のうち5つに無い物を足す。
5. 設計の「通してよい名前の一覧」の後の最初のコードの塊（l.78〜l.140）と比べる。止める語は `_deny_norm()` と同じく NFKC・空白除去（さらに小文字にして広めに）で比べた。

結果（台本の出力そのまま）:

```
survey 通してよい: 75
minus4: 71
template: 7
pw: ['パスワードを隠す', 'パスワードを表示'] zero: ['住所', '担当者管理', 'チャンネル']
71-7-2-3 = 59
current: 5 ['前のページ', '次のページ', 'お知らせ', 'ユーザーメニューを開く', '一覧に戻る']
overlap cur&rest: ['一覧に戻る']
expected: 63
block lines (1-indexed): 78 .. 140 count 63
unique 63
in design not expected []
in expected not design []
order equal False
edge space []
nfkc changes ['AND（全部一致）', 'OR（いずれか一致）']
empty lines []
deny_words 30
deny hit []
max len 12 limit 80
ref_allow keys ['hosts', 'max_age_sec', 'max_entries', 'max_name_len', 'button_names', 'allow_tab_role', 'link_paths', 'deny_words', 'keep_tools']
```

読み方:

- 5 ＋ 59 − 重なり1（一覧に戻る）＝ 63。設計 l.69〜l.75 の作り方（今の5つ＋71−7−2−3、重なりを1つに）と数も中身も一致。順番だけ違う（設計は「一覧に戻る」を l.138 に置く）。見張りの比べ方は `name not in ra["button_names"]`（`chrome_op_guard.py:171`）なので順番は判定に関係しない。
- 前後に空白のある名前 0、空行 0。NFKC で形が変わるのは全角の括弧の2つだけで、T-M7・T-M13 がこれを確かめる。
- 止める語30語に当たる名前 0。最長12字で `max_name_len` 80（`tiers.json:46`）の内。記録係が覚える名前を切る所（`chrome_op_record.py:89`〜`:90`）にもかからない。
- `"` と `\` を含む名前は0（記録係は `\` を含む名前を覚えない。`chrome_op_record.py:89`）。

## 3. 観点(3) §2 の M1 と §4-4 の2 の表3・合計の行が main の記録の項目名で実装でき、だれでも同じ数が出るか

### 3-1. 項目名が記録にあるか

| 設計で使う項目 | main で記録に入る所 | 通った行（`ref_allow`） | 「1」で通った行（`consent_pass`） |
|---|---|---|---|
| `decision` | `done()` の `rec.update({"tier":…, "decision":…, "reason":…})`（`chrome_op_guard.py:286`〜`:288`）。最後の `done(0, "", tier, decision, reason)`（`:422`） | `"pass"`（`:372`） | `"consent_pass"`（`:392`） |
| `reason` | 同上 | `"ref_allow"`（`:357`） | `"computer_act"`（`classify()` の `:63`。区分2のまま） |
| `tool` | `rec` の作り（`:276`） | `"computer"` | `"computer"` |
| `action` | 同上（`:274`） | `"left_click"` | `"left_click"` |
| `site` | `_log_detail()`（`:206`）。区分2なら必ず呼ぶ（`:337`〜`:341`） | `app.salesanchor.jp`（条件2で `hosts` の内に限る、`:135`） | 確かめ済みのタブならホスト名、そうでなければ `null` |
| `click_by` | `_log_detail()`（`:209`〜`:215`） | `"ref"` | `ref` があれば `"ref"` |
| `ref_role` | `_log_detail()`（`:228`）と `rec.update(ref_info)`（`:358`、`:169`） | `"button"` 等 | 覚えの中に番号があれば入る。無ければ入らない（`:223`〜`:224`） |
| `ref_name` | `_log_detail()`（`:234`）と `ref_info`（`:173`） | 名前 | button なら名前（80字まで） |

→ M1 の2つの数と表3 は、main の記録の項目名だけで作れる。記録の見張りを変える必要は無い（設計 §4-4 の2 l.184 のとおり）。

### 3-2. 期間の切り方

- `chrome-op-log-count.py` は `ts < since` と `ts >= until` を捨てる（`scripts/dev/chrome-op-log-count.py:78`）。後 `--since <取り付け時刻> --days 7`、前 `--since <取り付け時刻の7日前> --days 7` の2回は、前の期間の終わりが取り付け時刻ちょうど（含まない）で、重ならず欠けない。
- `--since` は ISO 時刻（`:27`、`Z` 可）。取り付け時刻を UTC の ISO で書くと決めておけば、だれでも同じ数になる（指摘6）。

### 3-3. 実装の注意（台本の今の作り）

- 今の台本は `tg = [r for r in rows if is_target(r)]`（`:82`）で、表1・表2 を `consent_pass`・`no_consent`・`tab_unverified` の行だけから作る。表3 と合計の行の2つ目（`reason == "ref_allow"`）は `tg` ではなく `rows`（期間で絞った全部の行）から数える必要がある。設計は「`reason == "ref_allow"` の行」と書いているので読み違いは起きにくいが、札に一言あるとよい（指摘2）。
- 表3 は `reason == "ref_allow"` の行を `site × ref_role × ref_name` で数える。タブは「(タブ)」と書く（l.180）。**リンクの行**（`ref_role == "link"`、`ref_name` は無く `ref_href` がある。`chrome_op_guard.py:178`〜`:181`）の書き方が無い（指摘2）。
- M2b（l.28）は「表3 の名前と §4-1 の一覧を比べる」。表3 にはタブとリンクの行も出るので、比べるのは `ref_role == "button"` の行だけ、と書かないと「(タブ)」やリンクが「一覧の外の名前」に数えられ × になる（指摘2）。

### 3-4. M1 の割合の意味

- 分子の `consent_pass` は「PO が『1』を出して通った」行で、「1」を聞いて断られた・あきらめた操作（`no_consent` だけで終わった行）は入らない。式は決まっているので、だれでも同じ数は出る。「『1』を聞いた割合」という言葉と、数えている物（「1」で通った割合）が少しずれる（指摘5）。
- `ref_role` は覚えの中に番号がある時だけ入る（`chrome_op_guard.py:223`〜`:228`）。覚えが無い・古い番号の左押し（`ref_check` が `no_map` 等で、覚えにも無い物）は、前後どちらの期間でも数から外れる。前後で同じ扱いなので比べる上では問題ない。

## 4. 観点(4) §4-4 の3 の台本と、4 の試験 T-M1〜T-M14 が main の試験の作りで書けるか・期待が見張りの動きと合うか

### 4-1. 試験の作り（main）

- 試験は hooks の dir から `tiers.json` を含む4つを一時の場所へ写して使う（`scripts/dev/chrome-guard-tests.py:28`〜`:29`）。つまり T-M1〜T-M13 は、差し替えた本物の `tiers.json` で動く。
- 道具: `seq()`（タブの確かめ → read_page → 返事を記録係へ → 確かめ直し。`:658`〜`:664`）、`rclick()`（ref の左押し。`:667`〜`:672`）、`last_dec()`・`blocked_consent()`・`passed_ref()`（`:675`〜`:693`）。便B の T-B5（`:735`〜`:739`）が「一覧に無い名前は `no_consent`」の型そのもの。

### 4-2. 試験ごとの期待と見張りの動き

| 試験 | 期待 | 見張りの動き（file:line） | 合うか |
|---|---|---|---|
| T-M1 送信 | `no_consent` | 止める語「送信」に当たる（`deny_words`）→ 条件6 `deny_word`（`:162`〜`:167`）→ 同意へ → 同意票なしで `no_consent`（`:391`）。T-B5 と同じ | 合う（理由は `deny_word`。`not_listed` ではない。期待を `no_consent` だけで書けば合う） |
| T-M2 English | `no_consent` | 条件5 `not_listed`（`:171`〜`:172`） | 合う |
| T-M3 基本情報 | `no_consent` | 同上 | 合う |
| T-M4 パスワードを表示 | `no_consent` | 同上 | 合う |
| T-M5「 次へ」 | `no_consent` | 記録係の行の形 `"([^"\n]*)"`（`chrome_op_record.py:23`）は前の空白ごと名前に取る → 条件5 `not_listed` | 合う |
| T-M6 詳細フィルタ (3) | `no_consent` | 条件5 `not_listed` | 合う |
| T-M7 AND(全部一致) | `no_consent` | 生の比べ（`:171`）で全角の一覧と当たらない → `not_listed` | 合う |
| T-M8 `computer:type` | `no_consent` | 条件1 `action != "left_click"` → `shape`（`:125`〜`:126`）。自社アプリは手元の例外でない（`:346`〜`:349`） | 合う |
| T-M9 `form_input` | `no_consent` | 条件1 `t != "computer"` → `shape` | 合う |
| T-M10 key ×4 | 4つとも `no_consent` | `classify()` で `lowerable` は真になりうる（`space`・`Tab`・`Down` は `local_plain_keys`、`tiers.json:18`。`:63`・`:90`〜`:98`）が、下げは手元の例外だけ（`:346`〜`:349`）。条件1 `shape` | 合う |
| T-M11 場所で押す | `no_consent` | 条件1 `set(ti.keys()) <= _REF_KEYS` に `coordinate` が入らない → `shape`。T-B6（`:741`〜）と同じ型 | 合う |
| T-M12 外のサイトで一覧の名前 | `no_consent` | 条件2 `p["host"] not in ra["hosts"]` → `tab`（`:135`〜`:136`）。`seq(..., url=<外のサイト>)` でタブを確かめ済みにすれば `tab_unverified` にはならない（`:360`〜`:368`） | 合う |
| T-M13 確認画面へ →・AND（全部一致） | `pass`・`ref_allow` | 63名前の内・止める語0（§2）→ 条件5 を通る → `tier 1`・`ref_allow`（`:356`〜`:358`）。`passed_ref()` で確かめられる | 合う |
| T-M14 一覧の一致 | 数も中身も一致 | 試験から設計の md を読む作りは main に無い（今ある近い物は T22 が hooks の dir の1つ上の台本を読む型。`card-bin1.md:184`）。読む設計の置き場と、コードの塊の見つけ方が設計に無い（指摘1） | 書けるが置き場の決めが要る |

- 試験はどれも「同意票なし」で `no_consent` を見る作り（`blocked_consent()`）。T-M8〜T-M10 は `action_summary` を付けないと `no_action_summary`（`:377`〜`:379`）で止まり、理由が `no_consent` にならない。`rclick()` は `action_summary` を付ける（`:668`）ので、T-M8〜T-M10 も同じく付けること（小さい。指摘7）。
- 63名前に差し替えた後も今の試験は崩れない: 試験の中で `button "<名前>"` として使う名前は「お知らせ」「削除」「新規登録」ほか（`%s` で入る T-B5 の6語・T-B29 の `x%sy`）で、63名前に入るのは今の5つにもある「お知らせ」だけ（台本で `button \"…\"` を全部拾って63名前と突き合わせた）。T-B5 の6語（削除・統合・保存・送信・登録・下書きを保存）は63名前に無い。`button_names` の形の確かめ（`chrome_common.py:69`、文字の並び）も63名前で満たす。

### 4-3. §4-4 の3 の台本（`chrome-allowlist-usage.py`）

- 新しい台本で、試験の作りには入らない。(a)(b)(c) は `git grep` か Python の文字探しで書ける。終わりの値 1 の決まりもある。
- 控えの最初の作り方が無い（指摘3）。

## 5. 観点(5) §6 の6 と R-M9・R-M10 ほかの file:line が正しいか

| 設計の場所 | 書いてある file:line | main の中身 | 判定 |
|---|---|---|---|
| R-M9 | `PasswordField.tsx:33` | `type={visible ? "text" : "password"}` | 正しい |
| R-M9 | `PasswordField.tsx:42`〜`:43` | `aria-label={visible ? t("common.hidePassword") : t("common.showPassword")}`・`onClick={() => setVisible((v) => !v)}` | 正しい |
| R-M9 | `LoginPage.tsx:531` | `<PasswordFieldControl` | 正しい |
| R-M9 | `ResetPasswordPage.tsx:67`・`:77` | どちらも `<PasswordFieldControl` | 正しい |
| R-M10 | `CompanyDetailPage.tsx:113`・`:116`・`:119` | `{t("companies.address")} ({company.addresses.length})`・`{t("contacts.title")} ({contacts.length})`・`{t("nav.channels")} ({company.sales_channels.length})` | 正しい |
| R-M10 | `contacts.title` の使い所は1か所 | `git grep -n contacts.title origin/main -- frontend/src` で locales を除くと `CompanyDetailPage.tsx:116` の1件 | 正しい |
| §6 の6 | `InboxMessageThread.tsx:332`〜`:343` | `handleTranslate` の始まりと、訳があれば消して返す所 | 正しい |
| §6 の6 | `InboxMessageThread.tsx:604`〜`:607` | `type="button"`・`onClick={() => handleTranslate(...)}`・`aria-label={translationState?.text ? t("inbox.showOriginal") : t("inbox.translate")}` | 正しい（名前は `:607` の `aria-label`） |
| §6 の6 | `lib/messages.ts:278`〜`:286` | `translateMessage` → `api.post(\`/leads/${leadId}/messages/${messageId}/translate\`)` | 正しい |
| §6 の6 | 最長60秒 | `tiers.json:44` `"max_age_sec": 60`、`chrome_op_guard.py:145`〜`:146` | 正しい |
| R-M4 | `InboxMessageThread.tsx:250`〜`:254` | Enter で `checkAndSend()` | 正しい |
| R-M6 | `useInboxState.ts:566`〜`:578` | `handleCardFieldBlur` → `api.patch(\`/leads/${leadDetail.id}\`, payload)`（`:578`） | 正しい |
| R-M7 | `PreferencesSection.tsx:79`・`LocaleContext.tsx:64`〜`:73`（`:69`） | §1 の7の行のとおり | 正しい |
| §5 | `chrome_op_record.py:23`〜`:24` | `_ROW_RE`（button・tab）と `_LINK_RE` | 正しい |
| §6 の4 | `SupplierDetailDrawer.tsx:143`・`TcgProductDetailDrawer.tsx:101` | `window.addEventListener("beforeunload", guard)` | 正しい |
| §4-4 の1 | 止める語の確かめ「条件4、`chrome_op_guard.py:162`〜`:167`」 | 行は正しいが、コードの注は「6（5より先）」（`:162`）。条件4 は覚えの中にあるか（`:155`〜`:161`） | 番号だけ違う（指摘4） |

## 6. 観点(6) 新しい穴

1. **T-M14 が読む設計が main に無い。** 設計は今 `origin/release/chrome-default-no-consent` の枝にだけあり、main の `docs/handoff/browser-operation-delegation/` に `design-default-no-consent.md` は無い（`git ls-tree --name-only origin/main docs/handoff/browser-operation-delegation/`）。便M1 の枝で試験を流すとき・CI（`agent-hooks-test.yml:179`、引数は hooks の dir）で流すとき、設計がそこに無いと T-M14 は FAIL になる。§7 の計画に「設計を main に入れてから便M1」が無い（指摘1）。
2. **使い所の控えの最初の作り方。** 確かめ表は origin/main `512cd5884` で確かめた（確かめ表 l.3）。便M1 で控え（`allowlist-usage-snapshot.json`）を「その時の main」で作ると、`512cd5884` から便M1 までの間に足された使い所は、確かめないまま控えに入り、以後「増えた」と出ない。今は `git diff --stat 512cd5884 origin/main -- frontend/src` が空（45 commits 先でも frontend/src は同じ）なので実害は無いが、便M1 の時点で同じとは限らない（指摘3）。
3. 私が自分で確かめた名前（審査1・2と重ならない物）: 「最新の内容を読み直す」（`TcgProductDetailDrawer.tsx:318`〜`:320`・`SupplierDetailDrawer.tsx:331`〜`:338`。書きかけがあれば画面の中の確認を出し、無ければ `setReload` で読み直すだけ）、「編集に戻る」（同 `:311`・`:317`〜`:318`、`setConfirmation(null)` だけ）、「先頭へ」（`SoldOutResultsPanel.tsx:102`、`setOffset(0)`）、「会社を開く」（`WeeklyAdvisorSection.tsx:345`）、「テンプレート」（`InboxPage.tsx:92`〜`:95`）。押して書き込む所・`window.confirm` は無かった【推測: 「会社を開く」「テンプレート」は onClick の先の画面の移動までは読んでいない。確かめ表の行と同じ結論】。
4. §6 の6 の訳の依頼について【推測】: 自社のサーバーが訳のために外の AI へお客さんの文を送るかは読んでいない。送るとしても、人が押したときと同じ自社アプリの正規の働きで、AI の操作で情報が外へ出る道（種類4）とは別。名前が変わる隙間（最長60秒）だけの話なので、今の §6 の6 の書き方で足りる。
5. 他に、63名前に広げたことで新しく「1」なしで書き込みが起きる道は見つけていない。

## 7. 指摘の一覧

### 指摘1【直したほうがよい】T-M14 が読む設計の置き場と、読み方が決まっていない

- 場所: 設計 §4-4 の4 の T-M14（l.211）・§7 の計画（l.242〜l.253）。
- 事実: 設計は main に無い（§6 の1）。試験の台本は引数の hooks の dir から物を写す作り（`scripts/dev/chrome-guard-tests.py:28`〜`:29`）で、CI は `docs/handoff/browser-operation-delegation/hooks` を渡す（`.github/workflows/agent-hooks-test.yml:179`）。設計の中のコードの塊は1つだけ（「```」の行が l.77・l.141 の2行）。
- 問題: 実装役が「設計をどこから読むか」「どの塊を読むか」を自分で決めることになる。設計が main に入る前に便M1 を合わせると、T-M14 が落ちる。
- 直し方の案: §4-4 の4 に「T-M14 は hooks の dir の1つ上の `design-default-no-consent.md` を読み、『通してよい名前の一覧』の行の後の最初の ``` から次の ``` までの行を名前とする。行の前後の空白は取らない」と書く。§7 に「2.5 設計（第3版と審査）を docs の PR で main に入れる。便M1 はその後」を足す。

### 指摘2【直したほうがよい】表3 のリンクの行・M2b で比べる行・数える元の行

- 場所: 設計 §4-4 の2（l.180〜l.183）・§2 の M2b（l.28）。
- 事実: 一覧で通る行は button・tab・link の3つ（`chrome_op_guard.py:170`〜`:181`）。link の行は `ref_name` を持たず `ref_href` を持つ。今の台本の表1・表2 は `is_target()` で絞った `tg` から作る（`scripts/dev/chrome-op-log-count.py:32`〜`:33`・`:82`）が、`ref_allow` の行（`decision: "pass"`）は `tg` に入らない。
- 問題: (1) 表3 のリンクの行の書き方が無い。(2) M2b の比べに「(タブ)」とリンクの行が入ると、一覧の外の名前として × になる。(3) 実装役が `tg` から表3 を作ると、表3 と合計の2つ目が必ず0になる。
- 直し方の案: 表3 は「`rows`（期間で絞った全部の行）のうち `reason == "ref_allow"` の行。名前の列は button なら `ref_name`、tab なら『(タブ)』、link なら `ref_href`」。M2b は「表3 の `ref_role == "button"` の行の名前を比べる」。合計の行の2つも `rows` から数える、と書く。

### 指摘3【直したほうがよい】使い所の控えの最初の作り方

- 場所: 設計 §4-4 の3（l.192〜l.193）。
- 事実・問題: §6 の2 のとおり。控えの更新は「確かめ表に行を足す PR の中でだけ」とあるが、最初の控えをどの commit で作るかが無い。
- 直し方の案: 「便M1 で最初の控えを作るときは、台本を `512cd5884`（確かめ表の commit）の frontend/src で流した結果を控えにし、続けて便M1 の土台の main で流す。増えた file があれば、便M1 の PR に確かめの行を確かめ表へ足してから控えに入れる」と書く。

### 指摘4【小さい】§4-4 の1 の条件の番号と、変えない鍵の並べ方

- 場所: 設計 §4-4 の1（l.177〜l.178）。
- 事実: 止める語の確かめはコードでは「6（5より先）」（`chrome_op_guard.py:162`）。条件4 は覚えの中にあるか（`:155`〜`:161`）。変えない鍵の並びに `ref_allow` の鍵（`deny_words`・`allow_tab_role`・`link_paths`・`hosts`・`max_name_len`）と、上の段の鍵（`local_plain_keys`、`tiers.json:18`）が混じり、`max_age_sec`・`max_entries`・`keep_tools`（`tiers.json:44`・`:45`・`:51`）が無い。
- 直し方の案: 「条件6（コードの注『6（5より先）』）」に直す。鍵は「`tiers.json` の `ref_allow.button_names` の値だけを変え、ほかは1字も変えない」の1文にする。

### 指摘5【小さい】M1 の言葉と数える物のずれ

- 場所: 設計 §2 の M1（l.26）。
- 事実: 分子の `consent_pass` は「1」で通った行。「1」を聞いて断られた・あきらめた操作（`no_consent` だけの行）は数えない（§3-4）。
- 直し方の案: 条件の言葉を「『1』で通した割合」にするか、式はそのままで「『1』を聞いたが通らなかった物は数えない」と1行足す。数は今の式でだれでも同じに出るので、実装は迷わない。

### 指摘6【小さい】M1・M2a のコマンドの書き方

- 場所: 設計 §2 の M1・M2a（l.26・l.27）。
- 事実: `chrome-guard-tests.py` は引数を3つ取る（`scripts/dev/chrome-guard-tests.py:19`、CI は `.github/workflows/agent-hooks-test.yml:179`）。`--since` は ISO の時刻（`scripts/dev/chrome-op-log-count.py:27`）。
- 直し方の案: M2a を `python3 -I -B scripts/dev/chrome-guard-tests.py docs/handoff/browser-operation-delegation/hooks docs/handoff/conversation-consent/hooks <一時dir>` に直す。M1 の取り付け時刻は「UTC の ISO（例 `2026-12-07T00:30:00Z`）で、取り付けの記録に残した物」と書く。

### 指摘7【小さい】T-M8〜T-M10 の入力に `action_summary` を付ける

- 場所: 設計 §4-4 の4（l.203〜l.205）。
- 事実: `computer`・`form_input` は `action_summary` が無いと `no_action_summary` で止まり（`chrome_op_guard.py:376`〜`:379`）、`no_consent` にならない。
- 直し方の案: 札に「T-M8〜T-M12 の入力には `action_summary` を付け、`blocked_consent()`（理由 `no_consent`）で確かめる。あわせて `ref_check` が `shape`／`not_listed`／`deny_word`／`tab` のどれかも見る」と書く。

## 8. 良い点

- 審査2の「直さないと実装できない」1件（パスワードを表示）を、名前を外すだけで直し、外した理由を §4-1・§4-2・§5 の3か所に書いた。T-M4 で機械でも確かめる。
- 一覧を設計にそのまま載せ、作り方を数で書いたので、だれが数えても63になる（§2）。T-M14 で以後もずれを機械で止められる。
- M1 の数える範囲を「自社アプリ・ref の左押し・button」に絞り、この便で変わらない操作（打つ・選ぶ・キー・外のサイト）の量に数が埋もれないようにした。
- 押せる所が0の名前を外し、得の無い名前を一覧に残さない方針にした（R-M10）。

## 9. 判定

**APPROVE**

理由: §4-1 の63名前は作り方と機械で一致し、止める語・比べ方・押し方の守りは main の見張りのまま崩れない。M1・表3・試験は main の項目名と試験の作りで書け、期待は見張りのコードの動きと合う。残りの指摘1〜7はどれも、便M1 の作業の札（または設計の小さい直し）に書き足せば、実装役が迷わない。PO に §2 と §4-1 を見せる段（§7 の3）へ進めてよい。指摘1（設計を main に入れる順番）だけは、便M1 の前に必ず片付けること。
