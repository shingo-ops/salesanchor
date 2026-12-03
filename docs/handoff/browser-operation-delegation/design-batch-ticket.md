# 設計: Chrome の画面操作を「1」1回でまとめて通す票（ADR-1085 便N）

- 状態: **設計案 第1版**（2026-12-04 Opus・設計審査前・PO 承認前）。
- 親: ADR-1085（Chrome の画面操作の区分）・ADR-1033（同意票）。前の便: `docs/handoff/browser-operation-delegation/design-default-no-consent.md`（便M）。
- 基準: `origin/main`（2026-12-04 JST に読んだ。f3aa7fff7）。

## 1. 目的（PO の言葉）

- PO 2026-12-04: 「1をなしで一通りの業務が出来るようにしたい」。
- Opus の案「1枚の票で通せる画面操作を増やす（例 50個まで・1時間）。5種類の確認は消えない。Bash の票は今の10個のまま」に、PO が「1」（2026-12-04）。
- 利用者に見える変化:
  - Opus が仕事の始めに、画面操作の一覧（最大50個）を1枚の票で出す。PO はそれを見て「1」を1回だけ押す。
  - そのあと1時間、Opus は票の操作を順に行い、仕事を最後まで終える。
  - 票に無い操作が要るときは止まり、新しい票を出す（今と同じ）。
  - Bash（コマンド）の票と、PO 本人だけの画面（区分3: 支払い・鍵・2段階認証など）は変わらない。
- 最初に使う仕事: Google の審査に出すデモ動画の撮影と公開（PR 5921 の台本 demo-script.md。まだ合流前）。今の仕組みでは「1」が4〜5回要る（§3 R-N5）。

## 2. 成功条件（PO の承認が要る）

| # | 基準 | 検証方法 |
|---|---|---|
| N1 | 画面同意票1枚（50行）に PO が「1」を1回押すと、50行の操作が全部、それぞれ1回ずつ通る | 試験 T-N1（`scripts/dev/chrome-guard-tests.py`）。○× |
| N2 | 51行以上の画面同意票は、1行も通らない | 試験 T-N2。○× |
| N3 | 「1」から60分を過ぎた画面同意票の操作は通らない（59分は通る） | 試験 T-N3。○× |
| N4 | 同じ文の操作が票に2行あれば、2回まで通り、3回目は止まる | 試験 T-N4。○× |
| N5 | 画面同意票に書いた Bash のコマンドは、Bash の見張りで通らない。今の Bash の同意票の試験は全部合格のまま | 試験 T-N5 と `scripts/dev/consent-unit-tests.py` の全件。○× |
| N6 | 区分3の画面の操作は、画面同意票に書いてあっても止まる | 試験 T-N6。○× |
| N7 | 今の `[同意票]`（10行・30分）の画面操作も、今のまま通る | `scripts/dev/chrome-guard-tests.py` の今の全件。○× |
| N8 | 取り付けの後の最初のデモ動画の撮影で、PO の「1」が1回で撮影と公開が終わる | 撮影の間の `~/.claude/logs/chrome-ops.jsonl` で、`consent_pass` の行が指す「1」の時刻が1種類だけ。○× |

## 3. 現在地（事実）

- R-N1【事実】同意票の形は、見出し `[同意票]`・選択肢の行 `1. 上の同意票の操作を実行する`・操作の行は `操作1:`〜`操作10:` の最大10行（`docs/handoff/conversation-consent/hooks/consent_check.py:23`〜`:25`、`docs/handoff/conversation-consent/design.md:60`）。
- R-N2【事実】「1」から使える時間は30分（`docs/handoff/conversation-consent/hooks/consent_check.py:22`）。
- R-N3【事実】票の照合は、Bash の見張りと Chrome の見張りが同じ部品 `docs/handoff/conversation-consent/hooks/consent_check.py` の `check()` を使う。Chrome の見張りは、操作を1行の文（`chrome <道具> <action> <要約> 文字:<長さ>:<sha8> 回数:<n> 修飾:<m>`）にしてから照らす（`docs/handoff/browser-operation-delegation/hooks/chrome_op_guard.py:24`・`:382`〜`:391`、`docs/handoff/browser-operation-delegation/hooks/chrome_common.py:249`〜`:274`）。
- R-N4【事実】票の1行は1回だけ使える。使った印は `~/.claude/logs/consent-used.jsonl` に（票の sha256・「1」の時刻・操作番号）で残る（`docs/handoff/conversation-consent/hooks/consent_check.py:408`〜`:411`）。同じ文の行が2つあっても、照合は番号の小さい方だけを見る。それが使用済みなら止まる（`:395`〜`:400`）。
- R-N5【事実】デモ動画の撮影と公開の操作は、台本（PR 5921 の台本（demo-script.md §3。まだ合流前））の場面13と YouTube への公開で、数えると約35〜40個。そのうち「1」なしで通るのは文字を打たない画面移動の数個だけ。10個ずつだと「1」が4〜5回要る。
- R-N6【事実】区分3の画面は、票の照合より前に止まる（`docs/handoff/browser-operation-delegation/hooks/chrome_op_guard.py:321`）。票では開けない。
- R-N7【事実】票の1行の文は、押す先（ref）を含まない。だから「この文の操作」として通ったクリックが、どのボタンに当たったかは見張りが知らない（ADR-1085 受け入れるリスク）。
- R-N8【事実】「1」と票の間に人の入力か会話のまとめ（compact）が入ると、票は無効になる（`docs/handoff/conversation-consent/design.md` §4-2 の6）。

## 4. 決め事

### 4-1. 画面同意票の形（新しい見出し）

```
[画面同意票]
操作1: chrome computer left_click Disconnect のボタンを押す 文字:0:e3b0c442 回数:1 修飾:無し
操作2: ...
...
操作50: ...
```

- 見出しの行は `[画面同意票]`。選択肢の行は `1. 上の画面同意票の操作をまとめて実行する` で始まる。
- 操作の行は `操作1:`〜`操作50:`。51行以上あれば票全体が無効。
- どの操作の行も `chrome ` で始まる。1行でも違えば票全体が無効（Bash のコマンドを混ぜられないようにするため）。
- 同じ返事に `[同意票]` と `[画面同意票]` の両方があれば、両方とも無効。
- PO への説明は日常語で、場面ごとにまとめて書く（例「設定の画面で連携を外し、つなぎ直す（8操作）」）。
- 使える時間は「1」から60分。

### 4-2. 照合の変え方（`docs/handoff/conversation-consent/hooks/consent_check.py`）

- `check()` に引数 `kind` を足す。既定は `"bash"` で、今の動きのまま（見出し `[同意票]`・10行・30分）。
- `kind="chrome"` のときだけ、次の2つのどちらかを受ける。
  - 今の `[同意票]`（10行・30分）。今の Chrome の票がそのまま使える（N7）。
  - `[画面同意票]`（50行・60分・全行 `chrome ` で始まる）。
- Bash の見張り（`docs/handoff/conversation-consent/hooks/agent-danger-hook.sh`）は `kind` を渡さないので、`[画面同意票]` を読まない（N5）。
- 同じ文の行が複数あるときは、番号の小さい順に、まだ使っていない行を1つ使う（N4）。この直しは両方の票に効く。Bash の票では、同じコマンドを2行書いた時に2回目も通るようになる。これは PO が2回と書いて見た通りの動きなので、安全側を損なわない。
- 台帳の鍵の形（票の sha256・「1」の時刻・操作番号）は変えない。

### 4-3. Chrome の見張りの変え方（`docs/handoff/browser-operation-delegation/hooks/chrome_op_guard.py`）

- `cc.check(hi, line, now)` を `cc.check(hi, line, now, kind="chrome")` に変える（`:387` の1か所）。
- 区分3・道具の許可表・秘密の形・サブエージェントの止め方は変えない（照合より前のまま）。

### 4-4. Opus の使い方（運用）

- 仕事の前に、台本どおりの操作を `docs/handoff/browser-operation-delegation/chrome-consent-line.py` で1行ずつ作り、票にする（文字を打つ操作は、打つ文字が先に決まっている物だけ書ける）。
- 票に無い画面が出たら（例 再ログイン・予期しない確認窓）、そこで止まり、新しい票を出す。言い換えて通そうとしない。
- 実行中に PO が何か入力すると、票は無効になる（R-N8）。PO には「終わるまで入力しないでください」と票の上に書く。
- 会話のまとめ（compact）が起きても票は無効になる。止まったら新しい票を出す。

## 維持の仕組み

- 守り手: `.github/workflows/agent-hooks-test.yml`（PR のたびに `consent-unit-tests` の仕事（`:116`・`:151`）と `chrome-guard-tests` の仕事（`:166`・`:179`）が試験を流す）。T-N1〜T-N6 を `scripts/dev/chrome-guard-tests.py` に足す。
- 毎週月曜の振り返り（ADR-1085 What 4・design-default-no-consent.md §4-3）に「画面同意票の数・1枚の行数・止まった理由」を足す。
- 上限（50行・60分）を変えるときは、この設計を直して審査をやり直す。

## 5. 代わりの案と選んだ理由

| 案 | 選ばなかった理由 |
|---|---|
| 今の `[同意票]` の上限を10→50にする | Bash の票も広がる。PO の「Bash は今のまま」に反する |
| 全部「1」なし | PO 12/2 の決定（戻せない5種類は「1」を残す）に反する。誤って押したときに止める物がなくなる |
| 文字を打つ・選ぶを「1」なしにする（前の案2） | 撮影の「1」は約3回にしか減らない（R-N5）。PO の目的に届かない |
| 「1」から無制限の時間・無制限の行 | 承認した一覧と実際の作業が離れていく。60分・50行は撮影1回（約40操作・30〜40分）が収まる最小の幅 |

## 6. リスクと対処

| # | リスク | 対処 | 残る部分 |
|---|---|---|---|
| 1 | 票の文と違うボタンを押しても止まらない（R-N7）。1枚の行が多いぶん、起きうる回数が増える | 票の文は台本の場面と1対1にする。区分3は照合の前に止まる（R-N6）。毎週の振り返りで数える | ADR-1085 で PO が受け入れた範囲のまま。回数だけ最大5倍 |
| 2 | ページの文にだまされて、票にある別の操作を早く使う | 文字を打つ操作は打つ文字の sha まで一致が要る（R-N3）。だまされても、票に無い文字は打てない | 押す操作の順番は見張りが知らない |
| 3 | PO が50行を読み切れずに「1」を押す | 票の上に日常語で場面ごとの要約を書く。行数は撮影1回分に絞る | PO の読みに頼る |
| 4 | 実行の途中で票が無効になり、撮影が途中で切れる | 止まったら新しい票を出す。撮影は場面ごとに区切って録る | 撮り直しの手間 |

## 7. 計画

1. この設計の審査（クラウドの architect）→ 指摘を直す。
2. PO に §2 の成功条件と §4-1 の上限（50行・60分）の承認をもらう。
3. 実装カードを書き、クラウドの Sonnet が `docs/handoff/conversation-consent/hooks/consent_check.py`・`docs/handoff/browser-operation-delegation/hooks/chrome_op_guard.py`・試験2本を直す（PO の実装の承認の後）。
4. 取り付け: PO が `!` で `docs/handoff/conversation-consent/po-apply-consent.sh` と `docs/handoff/browser-operation-delegation/po-apply-chrome-guard.sh` を流す（AI は自分の見張りを入れ替えない）。
5. 最初の撮影で N8 を数える。
6. ADR-1085 の備考に便N（PO 2026-12-04「1」）を足す。ADR-1033 には「画面同意票は ADR-1085 便N」と関連の1行を足す。

## 8. 未解決事項

- Q1（PO）: 上限を50行・60分にしてよいか。
- Q2（審査）: `docs/handoff/conversation-consent/hooks/consent_check.py` の `check()` に引数を足す形と、Chrome 専用の部品を別に作る形のどちらが試験と取り付けで安全か。

## 9. 外部・過去事例

- 使わない。理由: 票の上限と時間は、自社の撮影の操作数（R-N5）から決める数で、他社の数は根拠にならない。他社の失敗（確認の飛ばし等）は ADR-1085 の Why と design.md §10 にあり、この便は「確認を残したまま回数をまとめる」だけなので、新しい事例は足さない。
