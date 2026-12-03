# 設計: Chrome の画面操作を「1」1回でまとめて通す票（ADR-1085 便N）

- 状態: **設計案 第2版**（2026-12-04 Opus・設計審査1回目 REVISE の直し・2回目の審査前・PO 承認前）。
- 親: ADR-1085（Chrome の画面操作の区分）・ADR-1033（同意票）。前の便: `docs/handoff/browser-operation-delegation/design-default-no-consent.md`（便M）。
- 基準: `origin/main`（2026-12-04 JST に読んだ。f3aa7fff7）。
- 審査1回目: `origin/release/chrome-batch-ticket-review1` の docs/handoff/browser-operation-delegation/review-batch-ticket-architect-1.md（その枝だけにある）（REVISE・指摘1〜12）。直した対応は §10。

## 1. 目的（PO の言葉）

- PO 2026-12-04: 「1をなしで一通りの業務が出来るようにしたい」。
- Opus の案「1枚の票で通せる画面操作を増やす（例 50個まで・1時間）。5種類の確認は消えない。Bash の票は今の10個のまま」に、PO が「1」（2026-12-04）。
- 利用者に見える変化:
  - Opus が仕事の始めに、画面操作の一覧（最大50個）を1枚の票で出す。PO はそれを見て「1」を1回だけ押す。
  - そのあと60分、Opus は票の操作を**番号の順に**行い、仕事を最後まで終える。
  - 票に無い操作・順番の違う操作が要るときは止まり、新しい票を出す（今と同じ）。
  - PO が途中で何か1文字でも打つと、残りの行は全部使えなくなる（取り消しのやり方）。
  - Bash（コマンド）の票と、PO 本人だけの画面（区分3: 支払い・鍵・2段階認証など）は変わらない。
- 最初に使う仕事: Google の審査に出すデモ動画の撮影と公開（PR 5921 の台本 demo-script.md。まだ合流前）。

## 2. 成功条件（PO の承認が要る）

| # | 基準 | 検証方法 |
|---|---|---|
| N1 | 画面同意票1枚（50行）に PO が「1」を1回押すと、50行の操作が番号の順に全部、それぞれ1回ずつ通る | 試験 T-N1（`scripts/dev/chrome-guard-tests.py`）。○× |
| N2 | 51行以上・番号が1〜50の外・番号の重なり・`chrome ` で始まらない行のどれかがある画面同意票は、1行も通らない | 試験 T-N2a〜T-N2d（`scripts/dev/chrome-guard-tests.py`）。○× |
| N3 | 「1」から59分は通り、61分は止まる。4MiB を超える記録の後でも、45分前の「1」の画面同意票は通る | 試験 T-N3a・T-N3b（`scripts/dev/chrome-guard-tests.py`）。○× |
| N4 | 次に使う番号と違う行の操作は、票にあっても止まる（例 1番を使う前に3番は止まる）。並行8本で同じ番号は1回しか通らない | 試験 T-N4a・T-N4b（`scripts/dev/chrome-guard-tests.py`）。○× |
| N5 | Bash の見張りは画面同意票の行を1つも通さない。今の Bash の同意票の試験は全部合格のまま（T2-c を含む） | 試験 T-N5a・T-N5b と全件（`scripts/dev/consent-unit-tests.py`）。○× |
| N6 | 区分3の画面の操作は、画面同意票に書いてあっても止まる | 試験 T-N6（`scripts/dev/chrome-guard-tests.py`）。○× |
| N7 | 今の `[同意票]`（10行・30分）の画面操作も、今のまま通る | `scripts/dev/chrome-guard-tests.py` の今の全件。○× |
| N8 | 「1」の後に人の入力か会話のまとめ（compact）があれば、画面同意票の残りの行は止まる | 試験 T-N8a・T-N8b（`scripts/dev/chrome-guard-tests.py`）。○× |
| N9 | 週次点検が、画面同意票で通った操作を「票が無い」「30分を過ぎた」と数えない | 試験 T-N9（`scripts/dev/consent-unit-tests.py`。`scripts/dev/consent-audit.py` を呼ぶ）。○× |
| N10 | 取り付けの後の最初の撮影で、Chrome の画面操作（撮影と公開の分）が PO の「1」1回で終わる | 撮影の間の `~/.claude/logs/agent-events.jsonl` の `consent_consumed` のうち、文が `chrome ` で始まる行の `key[1]`（「1」の時刻）が1種類だけ。○× |

## 3. 現在地（事実）

- R-N1【事実】同意票の形は、見出し `[同意票]`・選択肢の行 `1. 上の同意票の操作を実行する`・操作の行は `操作1:`〜`操作10:`（`docs/handoff/conversation-consent/hooks/consent_check.py:23`〜`:25`、`docs/handoff/conversation-consent/design.md:60`）。`parse_ticket`（`:248`〜`:265`）は見出しより後ろの全部の行から操作の行を集め、正規表現に合わない行（`操作11:` など）は黙って飛ばす（`:256`〜`:259`）。
- R-N2【事実】30分の窓 `WINDOW`（`docs/handoff/conversation-consent/hooks/consent_check.py:22`）は3か所で使う。票を読む前の打ち切り2か所（`:341` から `_oldest_ts_expired` `:208`〜`:215`、`:363`〜`:365`）と判定の最後（`:390`）。記録は末尾4MiBから読む（`:20`）。上限64MiB（`:21`）。
- R-N3【事実】Bash の見張りは `docs/handoff/conversation-consent/hooks/consent_check.py` をスクリプトとして走らせる（`docs/handoff/conversation-consent/hooks/agent-danger-hook.sh:54`〜`:56`、呼ぶ所は `:192`・`:616`）。中の `main()`（`docs/handoff/conversation-consent/hooks/consent_check.py:461`〜`:473`）は `check(hook_input, command, now)`（`:467`）を呼ぶ。Chrome の見張りは同じファイルを importlib で読み（`docs/handoff/browser-operation-delegation/hooks/chrome_op_guard.py:24`〜`:31`）、操作を1行の文にして（`:382`、`docs/handoff/browser-operation-delegation/hooks/chrome_common.py:249`〜`:274`）、`check()` を直接呼ぶ（`docs/handoff/browser-operation-delegation/hooks/chrome_op_guard.py:387`）。
- R-N4【事実】票の1行は1回だけ使える。台帳の鍵は（票の sha256・「1」の時刻・操作番号）（`docs/handoff/conversation-consent/hooks/consent_check.py:408`）。照合と追記は1回の flock の中で行う（`_ledger_consume` `:270`〜`:298`）。同じ文の行が2つあっても照合は番号の小さい方だけを見る（`:395`〜`:400`）。試験 T2-c はこれを「1回だけ」と決めている（`scripts/dev/consent-unit-tests.py:158`〜`:160`）。ADR-1033 も「同じ操作は1回だけ」（`docs/adr/ADR-1033-conversation-consent-ticket.md:19`）。
- R-N5【推測・見積もり】撮影と公開の区分2の画面操作の数は約45個（§3-1 の表。台本は未合流の PR 5921）。今の票（10個）だと「1」が5回要る。
- R-N6【事実】区分3の画面は、票の照合より前に止まる（`docs/handoff/browser-operation-delegation/hooks/chrome_op_guard.py:318`〜`:321`、まとめて送る道は `:302`〜`:303`）。票では開けない。
- R-N7【事実】押す操作の1行の文は、AI が書く要約（action_summary）で決まり、押す先（ref）もサイトも入らない（`docs/handoff/browser-operation-delegation/hooks/chrome_common.py:253`〜`:255`）。違うボタンを押しても見張りは止めない（`docs/adr/ADR-1085-browser-operation-delegation.md:33` の受け入れるリスク）。
- R-N8【事実】票から「1」までの間の人の入力・compact は見る（`docs/handoff/conversation-consent/hooks/consent_check.py:379`〜`:381`）。「1」の後ろの compact は見ない。PO が「1」の後に何か打つと、最後の人の入力が変わるので票は見つからない（`:336`〜`:351`）。
- R-N9【事実】週次点検の `scripts/dev/consent-audit.py` が30分（`:33` `K0_WINDOW_SEC`）と票の読み方（`:819`〜`:821`・`:839`〜`:840`）を書き写して持つ。試験が30分の一致を見張る（`scripts/dev/consent-unit-tests.py:326`）。
- R-N10【事実】`~/.claude/logs/chrome-ops.jsonl` の1行に「1」の時刻は入らない（`docs/handoff/browser-operation-delegation/hooks/chrome_op_guard.py:276`・`:287`・`:189`〜`:190`）。「1」の時刻は `~/.claude/logs/agent-events.jsonl` の `consent_consumed` の `key[1]` に残る（`docs/handoff/conversation-consent/hooks/consent_check.py:449`〜`:455`）。

### 3-1. 撮影と公開の操作の見積もり（区分2だけ・台本 §3 の場面から）

| 場面 | 操作 | 数 |
|---|---|---|
| 1 英語に切り替え | 地球の印・English | 2 |
| 2 外す | Disconnect・確認 | 2 |
| 3 Google の連携一覧 | 別タブを開く | 1 |
| 4 つなぐ | Connect・Continue to Google | 2 |
| 5 アカウント選択 | アカウントを押す | 1 |
| 6 同意画面 | 未確認アプリの注意2回・チェック2・Continue | 5 |
| 8 予定の画面 | 開く | 1 |
| 9 予定を作る | 枠・題名を打つ・Meet・色2・保存 | 6 |
| 10・11 Google カレンダー | 開く・予定・色の欄・色・アプリへ戻る | 5 |
| 12 変える・消す | 予定・編集・題名を打つ・保存・消す・確認・Google を見る | 7 |
| YouTube | 作成・ファイル送り・題名・説明・子ども向けでない・次へ3・限定公開・保存 | 10 |
| 合計 | | 42 |

- 予期しない画面（再ログイン等）で足す分を見て、上限は50とする。

## 4. 決め事

### 4-1. 画面同意票の形

```
[画面同意票]
操作1: chrome computer left_click 地球の印を押す 文字:0:e3b0c442 回数:1 修飾:無し
操作2: ...
...
操作42: ...
1. 上の画面同意票の操作をまとめて実行する
```

- 票の上に、場面ごとの日常語の要約と「終わるまで入力しないでください。何か打つと残りは止まります」を書く。
- 使える時間は「1」から60分。

### 4-2. 票の読み方（`docs/handoff/conversation-consent/hooks/consent_check.py` の `parse_ticket`）

1. どの kind でも、まず見出し `[同意票]` と `[画面同意票]` の行を数える。両方が1つ以上あれば票は無し（Bash 側にも効く。止める側への変化。今の Bash の試験で両方の見出しを持つ物は無い【未確認：実装の時に全件で確かめる】）。
2. `[画面同意票]` のとき: 見出しより後ろで `^操作(\d+): (.+)$` に合う行を全部集める。番号が1〜50の外・行の数が50を超える・番号の重なり・`chrome ` で始まらない行が1つでもあれば無し。選択肢の行は `1. 上の画面同意票の操作をまとめて実行する` で始まる行がちょうど1つ、かつ `1. 上の同意票の操作を実行する` で始まる行が0。
3. `[同意票]` のとき: 今の規則のまま（`操作11:` を黙って捨てる今の動きも変えない）。
4. `kind="bash"` では、2 の票は必ず無し（見出しを数えるだけ）。

### 4-3. 照合の変え方（`docs/handoff/conversation-consent/hooks/consent_check.py` の `check`）

- 形: `def check(hook_input, command, now, home=None, *, kind="bash")`。`"bash"`・`"chrome"` 以外は不可（理由 `bad_kind`）。
- `main()` は kind を渡さない。入力の JSON から kind を決めない（Bash の見張りが画面同意票を読まない支え。決まりとしてファイルの頭の注に書く）。
- 窓: `WINDOW`（30分）は Bash と `[同意票]` の名前として残す。`WINDOW_SCREEN = 60分` を足す。`kind="chrome"` のときは票を読む前の打ち切り2か所（`:341`・`:364`）に `WINDOW_SCREEN` を使い、`parse_ticket` の後で見出しごとの窓（`[同意票]` 30分・`[画面同意票]` 60分）を当てる。`kind="bash"` は3か所とも今のまま。
- 順番（画面同意票だけ）: 新しい関数 `_ledger_consume_next(path, sha, h_ts, ops, cmd)` が、1回の flock の中で台帳を読み、この票（sha・「1」の時刻）でまだ使っていない一番小さい番号を求める。その番号の行が cmd と完全一致のときだけ、その鍵を書いて通す。違えば `out_of_order`（次の番号の行と違う）で止める。同じ文の行は番号ごとに別の行として順に使える。
- `[同意票]` の照合（番号の小さい1行だけ・T2-c）は変えない。
- compact（画面同意票だけ）: 「1」から記録の末尾までに compact の行（`_is_compact` `:232`〜`:237`）が1つでもあれば `compact_after_consent` で止める。
- 記録: `consent_consumed` と probe に `"ticket": "screen"` か `"ticket": "standard"` を足す。

### 4-4. Chrome の見張りの変え方（`docs/handoff/browser-operation-delegation/hooks/chrome_op_guard.py`）

- `:387` の2つの呼び方（`consent_home` のあり・なし）の両方に `kind="chrome"` を付ける。
- 区分3・道具の許可表・秘密の形・サブエージェントの止め方は変えない（照合より前のまま）。

### 4-5. 週次点検（`scripts/dev/consent-audit.py`）

- 見出し・窓・操作番号の上限を `docs/handoff/conversation-consent/hooks/consent_check.py` から読む形にし、書き写しをやめる。読めないときは今の値で数え、点検の結果に「書き写し」と書く。
- `"ticket": "screen"` の行は60分で数える。

### 4-6. Opus の使い方（運用）

- 仕事の前に、台本どおりの操作を `docs/handoff/browser-operation-delegation/chrome-consent-line.py` で1行ずつ作り、票にする（文字を打つ操作は、打つ文字が先に決まっている物だけ書ける）。
- 票に無い画面・順番の違う操作が要るときは止まり、新しい票を出す。言い換えて通そうとしない。
- 仕事が早く終わったら、PO に「終わりました」と伝える。PO の次の入力で残りの行は無効になる。
- 録画は Mac の画面収録を Opus が Bash で始める（`screencapture`）。Bash の見張りに止められたら、録画の開始と停止は PO に頼む。N10 は Chrome の画面操作だけを数える。

## 維持の仕組み

- 守り手: `.github/workflows/agent-hooks-test.yml`（PR のたびに `consent-unit-tests` の仕事 `:116`・`:151` と `chrome-guard-tests` の仕事 `:166`・`:179` が試験を流す。起動の paths に両方の hooks と `scripts/dev/consent-audit.py` が入る `:9`〜`:22`）。T-N1〜T-N4・T-N6・T-N8 は `scripts/dev/chrome-guard-tests.py`、T-N5・T-N9 は `scripts/dev/consent-unit-tests.py` に足す。
- 毎週月曜の点検（ADR-1085 What 4）で、画面同意票の数・1枚の行数・`out_of_order` と `compact_after_consent` で止まった数を数える。
- 上限（50行・60分）を変えるときは、この設計を直して審査をやり直す。

## 5. 代わりの案と選んだ理由

| 案 | 選ばなかった理由 |
|---|---|
| 今の `[同意票]` の上限を10→50にする | Bash の票も広がる。PO の「Bash は今のまま」に反する |
| 全部「1」なし | PO 2026-12-02 の決定（戻せない5種類は「1」を残す）に反する |
| 文字を打つ・選ぶを「1」なしにする | 撮影の「1」は約3回にしか減らない。PO の目的に届かない |
| 番号の順を問わない（第1版） | 押す行が「どこでも、いつでも押せる券」になり、1枚に最大50枚・60分ぶん残る（審査 指摘8-1）。順に使う形なら、ページの文にだまされても次の1行しか使えない |
| 押す行の文にサイトを足す | 今の票の行の形と合わなくなる。順に使う形で足りる |
| Chrome 専用の部品を別に作る | 記録の読み方・人の入力の見分け・台帳を写すことになり、片方だけ直される危険が残る（審査 指摘6 の比べ） |

## 6. リスクと対処

| # | リスク | 対処 | 残る部分 |
|---|---|---|---|
| 1 | 票の文と違うボタンを押しても止まらない（R-N7） | 番号の順にだけ使える。区分3は照合の前に止まる（R-N6） | 次の1行の範囲で、違うボタンを押すことは止められない（ADR-1085 で受け入れた範囲） |
| 2 | ページの文にだまされて、票の後ろの行を先に使う | 次の番号の行しか通らない（N4） | なし |
| 3 | PO が多くの行を読み切れずに「1」を押す | 票の上に場面ごとの日常語の要約を書く。行数は仕事1回分に絞る | PO の読みに頼る |
| 4 | 途中で票が無効になり、撮影が切れる | 止まったら新しい票を出す。撮影は場面ごとに区切って録る | 撮り直しの手間 |
| 5 | 60分の間に記録が大きくなり、「1」に届かずに止まる・判定が遅くなる | 取り付けの後・撮影の前に、撮影と同じ量の操作で記録の大きさと1回の判定の時間を測る（§7 の6） | 測った数が64MiBに近ければ止めて審査をやり直す |
| 6 | 新しい Chrome の見張りを古い同意の部品と組むと、今の `[同意票]` の画面操作も全部止まる | 取り付けは同意の部品が先、Chrome の見張りが後。戻すときは逆の順 | 止める側の失敗なので安全 |

## 7. 計画

1. この設計の2回目の審査（クラウドの architect）→ 指摘を直す。
2. PO に §2 の成功条件・上限（50行・60分・番号の順）の承認をもらう。同じ時に ADR-1085 の備考の文案（便N・画面同意票だけの決まり・ADR-1033 の30分と「同じ操作は1回だけ」の例外）と、ADR-1033 の関連の1行を見せる。
3. ADR を直す PR を出して合流する（実装の前）。
4. 実装カードを書き、クラウドの Sonnet が `docs/handoff/conversation-consent/hooks/consent_check.py`・`docs/handoff/browser-operation-delegation/hooks/chrome_op_guard.py`・`scripts/dev/consent-audit.py`・試験2本を直す（PO の実装の承認の後）。
5. 取り付け: PO が `!` で `docs/handoff/conversation-consent/po-apply-consent.sh` を流し、その後に `docs/handoff/browser-operation-delegation/po-apply-chrome-guard.sh` を流す（AI は自分の見張りを入れ替えない）。
6. 撮影の前に、自社アプリの試しの画面で約40操作の画面同意票を1枚使い、記録の大きさと判定の時間を測る（リスク5）。
7. 最初の撮影で N10 を数える。

## 8. 未解決事項

- Q1（PO）: 上限を50行・60分・番号の順にだけ使える、にしてよいか。
- Q2（審査で解決）: `check()` に kind を足す形を採る（審査 指摘6 の比べ）。

## 9. 外部・過去事例

- 使わない。理由: 票の上限と時間は、自社の撮影の操作数（§3-1）から決める数で、他社の数は根拠にならない。他社の失敗（確認の飛ばし等）は ADR-1085 の Why と `docs/handoff/browser-operation-delegation/design.md` §10 にあり、この便は「確認を残したまま回数をまとめる」だけなので、新しい事例は足さない。

## 10. 審査1回目の指摘への対応

| 指摘 | 対応 |
|---|---|
| 1 順に使う直しが Bash に効く | 画面同意票だけの「番号の順」にした。`[同意票]` と T2-c は変えない（§4-3） |
| 2 30分の打ち切り | `WINDOW_SCREEN` を足し、kind="chrome" の読む前の打ち切りに使う。大きい記録の試験 T-N3b（§4-3・§2 N3） |
| 3 consent-audit.py | 直す範囲に足した。値を consent_check.py から読む（§4-5・§2 N9） |
| 4 N8 の数え方 | agent-events.jsonl の consent_consumed の key[1] で数える（§2 N10） |
| 5 parse_ticket | 読み方を4つの規則で決めた（§4-2・§2 N2） |
| 6 kind の足し方・取り付けの順 | キーワード専用・bad_kind・main() は渡さない（§4-3）。取り付けの順（§7 の5・リスク6） |
| 7 compact | 「1」の後の compact で止める（§4-3・§2 N8） |
| 8-1 押す行が券になる | 番号の順にだけ使える（§4-3・§5・リスク2）。PO の Q1 に入れた |
| 8-2 残りの行 | PO の入力で無効、を票の上と運用に書いた（§1・§4-6） |
| 8-3 記録の大きさ | 撮影の前に測る（§7 の6・リスク5） |
| 8-4 録画は Chrome の外 | 録画の扱いと N10 の範囲を書いた（§4-6） |
| 9 ADR の直しを先に | 実装の前に ADR の PR（§7 の2・3） |
| 10 試験の置き場 | T-N5・T-N9 は consent-unit-tests.py（維持の仕組み） |
| 11 R-N5 は見積もり | 【推測・見積もり】にし、§3-1 に表を足した |
| 12 そのほか | R-N6 に `:302`〜`:303`。`:387` の両方の呼び方。probe に票の種類。ADR-1085 の状態は §7 の2で確かめる |
