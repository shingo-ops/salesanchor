# 設計: Chrome の画面操作を「1」1回でまとめて通す票（ADR-1085 便N）

- 状態: **第3.1版・PO 承認済み**（2026-12-04 Opus・設計審査3回目 APPROVE（必須0）・勧められた推奨の直しを反映。PO 2026-12-04 08:20 JST ごろ「1」で Q1 の上限とこの設計で作ることを承認）。
- 親: ADR-1085（Chrome の画面操作の区分）・ADR-1033（同意票）。前の便: `docs/handoff/browser-operation-delegation/design-default-no-consent.md`（便M）。
- 基準: `origin/main`（2026-12-04 JST に読んだ。f3aa7fff7）。
- 審査1回目: `origin/release/chrome-batch-ticket-review1` の docs/handoff/browser-operation-delegation/review-batch-ticket-architect-1.md（その枝だけにある）（REVISE・指摘1〜12）。直した対応は §10。
- 審査2回目: `origin/release/chrome-batch-ticket-review2` の docs/handoff/browser-operation-delegation/review-batch-ticket-architect-2.md（その枝だけにある）（REVISE・必須は指摘1・推奨2〜7・小8〜9）。直した対応は §11。
- 審査3回目: `origin/release/chrome-batch-ticket-review3` の docs/handoff/browser-operation-delegation/review-batch-ticket-architect-3.md（その枝だけにある）（**APPROVE**・必須0・推奨7・小6）。直した対応は §12。

## 1. 目的（PO の言葉）

- PO 2026-12-04: 「1をなしで一通りの業務が出来るようにしたい」。
- Opus の案「1枚の票で通せる画面操作を増やす（例 50個まで・1時間）。5種類の確認は消えない。Bash の票は今の10個のまま」に、PO が「1」（2026-12-04）。
- 利用者に見える変化:
  - Opus が仕事の始めに、画面操作の一覧（最大50個）を1枚の票で出す。PO はそれを見て、票1枚につき「1」を1回押す（撮影では YouTube のファイル送りの前で票を分けるので2回。§4-6）。
  - そのあと60分、Opus は票の操作を**番号の順に前へだけ**進めて行い、仕事を最後まで終える。使わずに飛ばした行（出なかった画面・票を使わずに通った操作）は、後ろの行を使った時点で使えなくなる。
  - 票に無い操作・前に戻る操作が要るときは止まり、新しい票を出す（今と同じ）。
  - PO が途中で何か1文字でも打つと、残りの行は全部使えなくなる（取り消しのやり方）。
  - Bash（コマンド）の票と、PO 本人だけの画面（区分3: 支払い・鍵・2段階認証など）は変わらない。
- 最初に使う仕事: Google の審査に出すデモ動画の撮影と公開（PR 5921 の台本 demo-script.md。まだ合流前）。

## 2. 成功条件（PO の承認が要る）

| # | 基準 | 検証方法 |
|---|---|---|
| N1 | 画面同意票1枚（50行）に PO が「1」を1回押すと、50行の操作が番号の順に全部、それぞれ1回ずつ通る。途中の行を飛ばしても（例 2番の操作をせずに3番の操作）、後ろの行は通る | 試験 T-N1（`scripts/dev/chrome-guard-tests.py`）。○× |
| N2 | 51行以上・番号が1〜50の外・番号の重なり・`chrome ` で始まらない行のどれかがある画面同意票は、1行も通らない | 試験 T-N2a〜T-N2d（`scripts/dev/chrome-guard-tests.py`）。○× |
| N3 | 「1」から59分は通り、61分は止まる。4MiB を超える記録の後でも、45分前の「1」の画面同意票は通る。kind="chrome" でも `[同意票]` は「1」から31分で止まる（4MiB を超える記録の後でも） | 試験 T-N3a（`scripts/dev/chrome-guard-tests.py`）・T-N3b・T-N3c（大きい記録の作りがある `scripts/dev/consent-unit-tests.py` に置き、kind="chrome" を渡す）。○× |
| N4 | 画面同意票では、最後に使った番号より前の行は、票にあっても止まる（例 3番を使った後に1番・2番は止まる）。飛ばした行は二度と通らない。並行8本で同じ番号の行はちょうど1回だけ通る。除外・`$` に当たる操作は台帳を進めない。`[同意票]` の照合は今のまま（T2-c） | 試験 T-N4a（飛ばして進める）・T-N4b（戻れない。1〜3番の文は全部違う票で作る）・T-N4c（並行8本でちょうど1本。その文の行が票に1つだけの票で作り、`cc.check(..., kind="chrome")` を直に呼ぶ）・T-N4d（2番が除外に当たる文の票で、2番で止まった後でも3番が通り、台帳に2番の鍵が無い）（`scripts/dev/consent-unit-tests.py`）。○× |
| N5 | Bash の見張りは画面同意票の行を1つも通さない。今の Bash の同意票の試験は全部合格のまま（T2-c を含む） | 試験 T-N5a（`check()` を kind なしで呼ぶと画面同意票は通らない）・T-N5b（`cc.real_home` を一時のホームを返す関数に差し替え、標準入力で画面同意票を渡した `main()` が終了コード 2、かつ一時のホームの probe の `reason` が `ticket_format`）と全件（`scripts/dev/consent-unit-tests.py`）。○× |
| N6 | 区分3の画面の操作は、画面同意票に書いてあっても止まる | 試験 T-N6（`scripts/dev/chrome-guard-tests.py`）。○× |
| N7 | 今の `[同意票]`（10行・30分）の画面操作も、今のまま通る | `scripts/dev/chrome-guard-tests.py` の今の全件。○× |
| N8 | 「1」の後に人の入力か会話のまとめ（compact）があれば、画面同意票の残りの行は止まる | 試験 T-N8a（人の入力）・T-N8b（compact の2つの形 `isCompactSummary`・`compact_boundary` の両方）（`scripts/dev/chrome-guard-tests.py`）。○× |
| N9 | 週次点検が、画面同意票で通った操作を「票が無い」「30分を過ぎた」と数えない。kind="chrome" の probe は60分で数える。画面同意票の鍵を `consent:` に書いた権限の変化の PO 記録は通らない | 試験 T-N9（`scripts/dev/consent-unit-tests.py`。`scripts/dev/consent-audit.py` の `k0_delays`・`k79_counts`・`match_ledger_keys` を直に呼ぶ）。○× |
| N10 | 取り付けの後の最初の撮影で、Chrome の画面操作（撮影と公開の分）が PO の「1」2回以内で終わる（1回目は YouTube のファイル送りの手前まで、2回目はファイル送りから公開まで。§4-6） | 撮影の画面同意票の「1」の時刻から、公開の最後の操作の `~/.claude/logs/chrome-ops.jsonl` の時刻までの、`~/.claude/logs/agent-events.jsonl` の `consent_consumed` のうち、`cmd_head` が `chrome ` で始まる行の `key[1]`（「1」の時刻）が2種類以内。○× |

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
- R-N11【事実】見張りが同意の部品を呼ぶのは、その呼び出しが最後まで区分2のままのときだけ（`docs/handoff/browser-operation-delegation/hooks/chrome_op_guard.py:373`〜`:392`）。区分2の操作でも、`localhost:5173` の確かめ済みのタブ（`:346`〜`:355`）と、名前で通す ref_allow（`:350`〜`:358`。`app.salesanchor.jp` の一覧の名前のボタン・タブの役・一覧の住所への link、read_page から60秒以内。`docs/handoff/browser-operation-delegation/hooks/tiers.json` の `ref_allow`）は区分1に下がり、台帳に何も書かない。どれが下がるかはその場の状態で決まる。見張りは票を使った後に止めることもある（「不明」の印を書けないとき `:414`〜`:420`）。
- R-N10【事実】`~/.claude/logs/chrome-ops.jsonl` の1行に「1」の時刻は入らない（`docs/handoff/browser-operation-delegation/hooks/chrome_op_guard.py:276`・`:287`・`:189`〜`:190`）。「1」の時刻は `~/.claude/logs/agent-events.jsonl` の `consent_consumed` の `key[1]` に残る（`docs/handoff/conversation-consent/hooks/consent_check.py:449`〜`:455`）。

### 3-1. 撮影と公開の操作の見積もり（区分2だけ・台本 §3 の場面から）

| 場面 | 操作 | 数 |
|---|---|---|
| 1 英語に切り替え | 地球の印・English | 2 |
| 2 外す | Disconnect・確認 | 2 |
| 4 つなぐ | Connect・Continue to Google | 2 |
| 5 アカウント選択 | アカウントを押す | 1 |
| 6 同意画面 | 未確認アプリの注意2回・チェック2・Continue | 5 |
| 9 予定を作る | 枠・題名を打つ・Meet・色2・保存（※） | 6 |
| 10・11 Google カレンダー | 予定・色の欄・色・アプリへ戻る | 4 |
| 12 変える・消す | 予定・編集・題名を打つ・保存・消す・確認・Google を見る（※） | 7 |
| YouTube | 作成・ファイル送り（※※）・題名・説明・子ども向けでない・次へ3・限定公開・保存 | 10 |
| 合計 | | 39 |

- 別タブを開く（`tabs_create_mcp`）・ふつうの住所への navigate は区分1なので表に入れない（`docs/handoff/browser-operation-delegation/hooks/tiers.json` の `tier1`）。
- ※ 自社アプリの画面の操作は、ref_allow で区分1に下がる物がありうる（R-N11）。票に書いておけば、下がって使われなくても前へ飛ばせる（§4-3）ので、迷う行は票に書く。
- ※※ ファイル送り（`file_upload`）の1行には、その場でページを読んで付く押す先の番号（ref）が入る（`docs/handoff/browser-operation-delegation/hooks/chrome_common.py:264`〜`:266`）。票を書く時には決められないので、YouTube の場面は「作成」を押した後で止まり、ref を読んでから2枚目の票を出す（§4-6・N10）。
- 予期しない画面（再ログイン・アカウント選択が出る等）の予備の行と、失敗のやり直し用の行（§4-6）を足す分を見て、上限は50とする。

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
2. `[画面同意票]` のとき: 見出しの行がちょうど1つ。見出しより後ろで `^操作([0-9]+): (.+)$` に合う行を全部集める（全角の数字は合わせない）。番号が1〜50の外・行の数が50を超える・番号の重なり・`chrome ` で始まらない行が1つでもあれば無し。選択肢の行は `1. 上の画面同意票の操作をまとめて実行する` で始まる行がちょうど1つ、かつ `1. 上の同意票の操作を実行する` で始まる行が0。
3. `[同意票]` のとき: 今の規則のまま（`操作11:` を黙って捨てる今の動きも変えない）。
4. `kind="bash"` では、2 の票は必ず無し（見出しを数えるだけ）。

### 4-3. 照合の変え方（`docs/handoff/conversation-consent/hooks/consent_check.py` の `check`）

- 形: `def check(hook_input, command, now, home=None, *, kind="bash")`。`"bash"`・`"chrome"` 以外は不可（理由 `bad_kind`）。
- `main()` は kind を渡さない。入力の JSON から kind を決めない（Bash の見張りが画面同意票を読まない支え。決まりとしてファイルの頭の注に書く）。
- 窓: `WINDOW`（30分）は Bash と `[同意票]` の名前として残す。`WINDOW_SCREEN = 60分` を足す。`kind="chrome"` のときは票を読む前の打ち切り2か所（`:341`・`:364`）に `WINDOW_SCREEN` を使い、`parse_ticket` の後で見出しごとの窓（`[同意票]` 30分・`[画面同意票]` 60分）を当てる。`kind="bash"` は3か所とも今のまま。
- 順番（画面同意票だけ・前へだけ進める）: 新しい関数 `_ledger_consume_next(path, sha, h_ts, ops, cmd)` が、1回の flock の中で次を全部行う。
  1. 台帳の全行を読み、鍵の先頭2つ（sha・「1」の時刻）がこの票と同じ行の番号を集める。その最大を「最後の番号」とする（無ければ0）。
  2. 票の行のうち、番号が「最後の番号」より大きく、文が cmd と完全一致する一番小さい番号を探す。
  3. 見つかればその鍵を書いて通す。「最後の番号」より後ろで飛ばした番号は、その番号より小さくなるので以後は使えない（台帳に別の印は書かない。最大の番号だけで決まる）。
  4. 見つからなければ止める。cmd と一致する行が「最後の番号」以下にだけあれば `out_of_order`、票のどこにも無ければ `no_match`。
  - 持ち主の検査・`O_NOFOLLOW`・`fsync` は今の `_ledger_consume`（`docs/handoff/conversation-consent/hooks/consent_check.py:270`〜`:298`）と同じにする。
  - 同じ文の行が後ろに2つあれば、1つ目が使われた後、次の同じ操作で2つ目が使える（やり直し用の行。§4-6）。
- 判定の順（画面同意票）: cmd の `$`・バッククォート（今の `:401`〜`:402`）と除外（`:404`〜`:406`）を先に見て、通った物だけ `_ledger_consume_next` に渡す（使用済みにしてから除外で止めない）。
- `[同意票]` の照合（番号の小さい1行だけ・T2-c）は変えない。
- compact（画面同意票だけ）: 読んだ範囲の「1」より後ろ（`recs[h_idx + 1:]`）に `_is_compact`（`:232`〜`:237`）の行が1つでもあれば `compact_after_consent` で止める。`[同意票]` には当てない。
- 窓の関数: `_oldest_ts_expired`（`:208`〜`:215`）は中で `WINDOW` を直に使うので、窓を引数で受ける形にする（kind="bash" は今と同じ値）。
- 記録: probe に `"kind": "bash"` か `"kind": "chrome"`（`check()` の入口で分かる）を必ず足す。票を読めた後は `"ticket": "screen"` か `"ticket": "standard"` も足す（`consent_consumed` にも）。`out_of_order`・`no_match`・`compact_after_consent`・`bad_kind` は probe の `reason` に出る。

### 4-4. Chrome の見張りの変え方（`docs/handoff/browser-operation-delegation/hooks/chrome_op_guard.py`）

- `:387` の2つの呼び方（`consent_home` のあり・なし）の両方に `kind="chrome"` を付ける。
- 区分3・道具の許可表・秘密の形・サブエージェントの止め方は変えない（照合より前のまま）。

### 4-5. 週次点検（`scripts/dev/consent-audit.py`）

- 権限の点検の道（`parse_consent_ref`・`consent_used_at`・`_parse_ticket_ops`・`_po_bang_in_records`・`consent_ticket_has_hash`・`TICKET_*`。`scripts/dev/consent-audit.py:807`〜`:890`・`:918`〜`:940`、使う所 `record_ok` `:1328`〜`:1340`）は `[同意票]` 専用にする。今の `consent_ticket_has_hash` は見出しを見ないので、画面同意票の本文に item_hash が入ると通りうる（審査3回目 指摘1）。直し: `consent_ticket_has_hash` は、sha が一致した text を `_parse_ticket_ops` で読めたとき（`[同意票]` のとき）だけ真にする（止める側の変化）。`_parse_ticket_ops`・`TICKET_*`・`parse_consent_ref` は広げない。
- K0（`k0_delays` `:410`〜`:433`）・K79（`k79_counts` `:436`〜`:455`）は、probe の `"kind": "chrome"` の行を60分、それ以外を30分で数える。
- 窓の値は、`CHROME_HOOKS`（`:1960`〜`:1970`）と同じく `__file__` から `docs/handoff/conversation-consent/hooks/consent_check.py` を求め、`k0_delays`・`k79_counts` の中で読む（読み込みの時には読まない）。読めない・例外が出たときは控えの値（`_FALLBACK_WINDOW_SEC = 1800`・`_FALLBACK_WINDOW_SCREEN_SEC = 3600`）で数え、結果に「書き写し」と出す。読み込みの時に例外を外へ出さない（`scripts/agent-hooks/install-guard.sh:95`〜`:102` が consent-audit.py を読み込むため）。
- 名前 `K0_WINDOW_SEC` は残す。試験 T0-c（`scripts/dev/consent-unit-tests.py:326`）は、控えの値と `cc.WINDOW`・`cc.WINDOW_SCREEN` の一致を見る形に直す（書き写しの見張りを続ける）。
- `match_ledger_keys`（`:305`〜`:345`）は「同意票」の文字で票を見つけるので、`[画面同意票]` も今のまま数える。T-N9 でこれを決める。
- K0・K79 の出す文（`:2090`「30分を過ぎて外した」・`:2096` の「30分」の文）を、kind で窓が変わることに合わせて直す。

### 4-6. Opus の使い方（運用）

- 仕事の前に、台本どおりの操作を `docs/handoff/browser-operation-delegation/chrome-consent-line.py` で1行ずつ作り、票にする（文字を打つ操作は、打つ文字が先に決まっている物だけ書ける）。
- 票に無い画面・前に戻る操作が要るときは止まり、新しい票を出す。言い換えて通そうとしない。
- 画面同意票の操作は、1つの返事に1つだけ出す（並べると見張りの順が決まらず `out_of_order` になりうる）。
- 出るか分からない画面（アカウント選択・未確認アプリの注意など）の行も票に書く。出なければ次の操作で飛ばされる。
- 道具が失敗した・見張りが使った後に止めた行は戻らない。失敗しやすい操作は同じ行を2つ続けて書いておく。やり直しは、直後の番号に同じ行を書いてあるときだけ行う。直後に無いときはやり直さずに止まり、新しい票を出す（後ろの同じ文の行へ飛んで、間の行を消さないため。審査3回目 指摘4）。
- ファイル送りの行は票を書く時に決められない（§3-1 ※※）。YouTube の場面は「作成」の後で止まり、ページを読んで ref を決めてから、ファイル送りから公開までの2枚目の票を出す。
- 票の行は場面の順に並べる。戻せない操作（外す・消す・公開）を、使う場面より前や票の最後にまとめて置かない（リスク2）。
- 仕事が早く終わったら、PO に「終わりました」と伝える。PO の次の入力で残りの行は無効になる。
- 録画は画面同意票を出す前に始める。Bash の票が要るなら、その票を先に使い終える。PO に録画を頼むときも、PO の返事（入力）は画面同意票を出す前に受ける（「1」の後の人の入力で残りの行が止まるため。審査3回目 指摘7）。止めるのは最後の操作の後。録画は Mac の画面収録を Opus が Bash で始める（`screencapture`）。Bash の見張りに止められたら、録画の開始と停止は PO に頼む。N10 は Chrome の画面操作だけを数える。

## 維持の仕組み

- 守り手: `.github/workflows/agent-hooks-test.yml`（PR のたびに `consent-unit-tests` の仕事 `:116`・`:151` と `chrome-guard-tests` の仕事 `:166`・`:179` が試験を流す。起動の paths に両方の hooks と `scripts/dev/consent-audit.py` が入る `:9`〜`:22`）。T-N1・T-N2・T-N3a・T-N6・T-N8 は `scripts/dev/chrome-guard-tests.py`、T-N3b・T-N3c・T-N4・T-N5・T-N9 は `scripts/dev/consent-unit-tests.py`（大きい記録の作り `big`・`fill_exact` がある）に足す。
- 毎週月曜の点検（ADR-1085 What 4）で、画面同意票の数・1枚の行数・`out_of_order`・`no_match`・`compact_after_consent` で止まった数を数える（probe の `reason`）。
- 上限（50行・60分）を変えるときは、この設計を直して審査をやり直す。

## 5. 代わりの案と選んだ理由

| 案 | 選ばなかった理由 |
|---|---|
| 今の `[同意票]` の上限を10→50にする | Bash の票も広がる。PO が「1」を出した Opus の案（Bash の票は今の10個のまま）に反する |
| 全部「1」なし | PO 2026-12-02 の決定（戻せない5種類は「1」を残す）に反する |
| 文字を打つ・選ぶを「1」なしにする | 撮影の「1」は約3回にしか減らない。PO の目的に届かない |
| 番号の順を問わない（第1版） | 押す行が「どこでも、いつでも押せる券」になり、1枚に最大50枚・60分ぶん残る（審査1回目 指摘8-1） |
| 次の番号の行だけ使える（第2版） | 区分1に下がった行・出なかった画面の行が使われずに残り、後ろが全部止まる。どれが下がるかは前もって当てられない（審査2回目 指摘1） |
| 区分1に下がっても票の行を使う | 区分1の道（便M・便B）の作りが大きく変わり、出なかった画面の問題は解けない（審査2回目 指摘1(b)） |
| 押す行の文にサイトを足す | 今の票の行の形と合わなくなる。前へだけ進める形で足りる |
| Chrome 専用の部品を別に作る | 記録の読み方・人の入力の見分け・台帳を写すことになり、片方だけ直される危険が残る（審査 指摘6 の比べ） |

## 6. リスクと対処

| # | リスク | 対処 | 残る部分 |
|---|---|---|---|
| 1 | 票の文と違うボタンを押しても止まらない（R-N7） | 前へだけ進める。区分3は照合の前に止まる（R-N6） | 使う行の範囲で、違うボタンを押すことは止められない（ADR-1085 で受け入れた範囲） |
| 2 | ページの文にだまされて、票の後ろの行（例 Disconnect）を先に使う | 前に戻る操作は止まる（N4）。行を場面の順に並べる（§4-6） | だまされても、通るのは票に書いた行を番号の昇順にたどる操作だけ。ただし、後ろの行へ飛ぶこと、昇順に続けて何回も飛ぶことは止められない |
| 3 | PO が多くの行を読み切れずに「1」を押す | 票の上に場面ごとの日常語の要約を書く。行数は仕事1回分に絞る | PO の読みに頼る |
| 4 | 途中で票が無効になり、撮影が切れる。道具の失敗・見張りが使った後に止めた行は戻らない（R-N11） | 失敗しやすい行は2つ続けて書く。やり直しは直後に同じ行があるときだけ。止まったら新しい票を出す。撮影は場面ごとに区切って録る | 撮り直しの手間 |
| 5 | 60分の間に記録が大きくなり、「1」に届かずに止まる・判定が遅くなる | 取り付けの後・撮影の前に、撮影と同じ量の操作で記録の大きさと1回の判定の時間を測る（§7 の6） | 測った数が64MiBに近ければ止めて審査をやり直す |
| 6 | 新しい Chrome の見張りを古い同意の部品と組むと、今の `[同意票]` の画面操作も全部止まる | 取り付けは同意の部品が先、Chrome の見張りが後。戻すときは逆の順 | 止める側の失敗なので安全 |

## 7. 計画

1. この設計の3回目の審査（クラウドの architect）→ APPROVE。勧められた推奨を直した（§12）。
2. PO に §2 の成功条件・上限（50行・60分・番号の順に前へだけ・飛ばした行は使えない）の承認をもらう。同じ時に ADR-1085 の備考の文案（便N・画面同意票だけの決まり・ADR-1033 の30分と「同じ操作は1回だけ」の例外）と、ADR-1033 の関連の1行を見せる。
3. ADR を直す PR を出して合流する（実装の前）。
4. 実装カードを書き、クラウドの Sonnet が `docs/handoff/conversation-consent/hooks/consent_check.py`・`docs/handoff/browser-operation-delegation/hooks/chrome_op_guard.py`・`scripts/dev/consent-audit.py`・試験2本を直す（PO の実装の承認の後）。
5. 取り付け: PO が `!` で `docs/handoff/conversation-consent/po-apply-consent.sh` を流し、その後に `docs/handoff/browser-operation-delegation/po-apply-chrome-guard.sh` を流す（AI は自分の見張りを入れ替えない）。
6. 撮影の前に、自社アプリの試しの画面で約40操作の画面同意票を1枚使い、記録の大きさと判定の時間を測る（リスク5）。
7. 最初の撮影で N10 を数える。

## 8. 未解決事項

- Q1（PO・2026-12-04「1」で承認済み）: 上限を50行・60分・番号の順に前へだけ進める（飛ばした行は使えない）、にしてよいか。撮影では YouTube のファイル送りの前で票を分けるので「1」は2回になる。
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
| 8-1 押す行が券になる | 番号の順にだけ使える（§4-3・§5・リスク2）。PO の Q1 に入れた。第3版で「前へだけ進める」に直した（§11） |
| 8-2 残りの行 | PO の入力で無効、を票の上と運用に書いた（§1・§4-6） |
| 8-3 記録の大きさ | 撮影の前に測る（§7 の6・リスク5） |
| 8-4 録画は Chrome の外 | 録画の扱いと N10 の範囲を書いた（§4-6） |
| 9 ADR の直しを先に | 実装の前に ADR の PR（§7 の2・3） |
| 10 試験の置き場 | T-N5・T-N9 は consent-unit-tests.py（維持の仕組み） |
| 11 R-N5 は見積もり | 【推測・見積もり】にし、§3-1 に表を足した |
| 12 そのほか | R-N6 に `:302`〜`:303`。`:387` の両方の呼び方。probe に票の種類。ADR-1085 の状態は §7 の2で確かめる |

## 11. 審査2回目の指摘への対応

| 指摘 | 対応 |
|---|---|
| 1【必須】区分1に下がった行・出なかった画面で詰まる | 審査の勧め (a) を採った。前へだけ進め、飛ばした行は使えない（§1・§4-3・N1・N4・§5・リスク2・Q1）。R-N11 を足した |
| 2 使った後の失敗 | リスク4・§4-6 に「戻らない・2つ続けて書く・新しい票」 |
| 3 並べた呼び出し | §4-6 に「1つの返事に1つだけ」 |
| 4 consent-audit.py | 権限の点検の道は触らない。probe に kind・K0/K79 は kind で60分。控えの値・読み込みで例外を出さない・T0-c を控えと比べる形に（§4-5・N9）（第3.1版で、権限の点検の道は `[同意票]` 専用に直す形に変えた。§12 の1） |
| 5 判定の順 | `$`・除外を先・flock の中の4段・持ち主の検査等は今と同じ（§4-3） |
| 6 試験の抜け | T-N3c を足した。並行はちょうど1本・`cc.check` を直に呼ぶ（T-N4c）。大きい記録の試験は consent-unit-tests.py（N3・維持の仕組み） |
| 7 compact の範囲 | `recs[h_idx + 1:]`・`[同意票]` に当てない・2つの形を試験（§4-3・N8） |
| 8 表の区分1 | 区分1の3行を外し39に。ref_allow で下がりうる行に※（§3-1） |
| 9 そのほか | 9-1 N4 に「画面同意票では」。9-2 見出しちょうど1つ。9-3 `[0-9]`。9-4 N10 の期間。9-5 T-N5b の中身。9-6 reason に出る（§4-3） |

## 12. 審査3回目の指摘への対応

判定は APPROVE（必須0）。審査が PO の承認の前に直すよう勧めた3つ（指摘1・2・3）と、すぐ書ける推奨（指摘4〜7）を本文に入れた。小（指摘8）は実装カードで扱う。

| 指摘 | 対応 |
|---|---|
| 1 権限の点検の道が画面同意票を受け入れうる | `consent_ticket_has_hash` を `[同意票]` のときだけ真にする。範囲を `:807`〜`:890`・`:918`〜`:940` に直した（§4-5・N9） |
| 2 ファイル送りの1行は前もって書けない | YouTube の場面は「作成」の後で止まり2枚目の票。N10 は「1」2回以内（§3-1 ※※・§4-6・N10・Q1） |
| 3 リスク2の「1回だけ」は誤り | 「昇順にたどる範囲で何回でも通る」に直し、行を場面の順に並べる注意を足した（リスク2・§4-6） |
| 4 やり直しが後ろの同じ行へ飛ぶ | やり直しは直後に同じ行があるときだけ（§4-6・リスク4）。止める文に理由を出す件は実装カードで扱う |
| 5 試験の作り方 | T-N5b は `real_home` を差し替え、終了コードと probe の理由の両方を見る。T-N4b・c の票の作り方。T-N4d を足した（N4・N5） |
| 6 読み込みの時機 | `CHROME_HOOKS` と同じく呼ぶ時に読む（§4-5） |
| 7 録画と取り消し | 録画は票の前に始め、PO の返事も票の前に受ける（§4-6） |
| 8 小 | 8-5 は §4-5 に入れた。8-1〜8-4・8-6・8-7 は実装カードと ADR の PR で扱う（8-7 は §4-5 で直した） |
