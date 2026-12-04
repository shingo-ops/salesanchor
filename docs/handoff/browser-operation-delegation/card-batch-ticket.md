# 実装カード: Chrome の画面操作だけの画面同意票（1枚50行・60分・番号の順に前へだけ）（ADR-1085 便N）

- 設計: `docs/handoff/browser-operation-delegation/design-batch-ticket.md`（第3.1版。origin/main に合流後の物が正本）。決まりの正本は §2（N1〜N9）・§4-2〜§4-5。§4-6 は運用で、このカードでは作らない。
- 審査: クラウドの architect 3回目 APPROVE（必須0）。報告は `git show origin/release/chrome-batch-ticket-review3:docs/handoff/browser-operation-delegation/review-batch-ticket-architect-3.md`。小の指摘 8-1〜8-4 と指摘4の止める文は、このカードの「足す決まり」に入れた。
- PO の承認: 2026-12-04「1」（上限とこの設計で作り、クラウドで作ること）。ADR-1085 What 5・ADR-1033 What 1 の例外は PR 5923 で合流済み。
- 土台: origin/main（PR 5923 の合流の後）。行番号は origin/main `4bac18d48` の物で、対象の6ファイルは設計の土台 `f3aa7fff7` から変わっていない（Opus が `git diff --stat` で0行を確かめた）。
- 実装の枝: `release/chrome-batch-ticket-impl`。`bash scripts/new-worktree.sh release/chrome-batch-ticket-impl` で作り、その中で作業する。clone したままの場所で commit しない。
- このカードは枝 `origin/release/chrome-batch-ticket-card` にある。実装の枝には入れない（Opus が後で合わせる）。

## 触るファイル（これ以外は触らない）

### 1. `docs/handoff/conversation-consent/hooks/consent_check.py`

(a) 定数（`:22` の下）
- `WINDOW_SCREEN = datetime.timedelta(minutes=60)` を足す。`WINDOW` は変えない。
- `SCREEN_MAX_OPS = 50` を足す。
- ファイルの頭の注に1行: 「`main()`（Bash の見張り）は `check()` に kind を渡さない。入力の JSON から kind を決めない。画面同意票は kind="chrome" のときだけ使える（ADR-1085 What 5）」。

(b) `_oldest_ts_expired`（`:208`〜`:215`）: 引数 `window=WINDOW` を足し、中の `WINDOW`（`:214`）をそれに替える。呼ぶ所は窓を渡す（下の (d)）。

(c) `parse_ticket`（`:248`〜`:265`）: 戻り値を `(種類, sha, ops)` にする。種類は `"standard"` か `"screen"`。
- 先に、行頭から `[同意票]` だけの行と `[画面同意票]` だけの行を数える（今の見出しの見つけ方 `:23` と同じ厳しさ）。両方が1つ以上あれば `None`。
- `[同意票]` のとき: 今の読み方のまま（`操作11:` を黙って捨てる動きも変えない）。sha も今と同じ作り方。
- `[画面同意票]` のとき: 見出しの行がちょうど1つ。見出しより後ろで `^操作([0-9]+): (.+)$` に合う行を全部集める（`[0-9]` で、全角の数字は合わせない）。次のどれかで `None`:
  - 番号が1〜50の外／行の数が50を超える／番号の重なり／`chrome ` で始まらない行が1つでもある／操作の行が0。
  - 選択肢の行 `1. 上の画面同意票の操作をまとめて実行する` で始まる行がちょうど1つでない／`1. 上の同意票の操作を実行する` で始まる行が1つ以上ある。
  - sha は今と同じ作り方（text 全体）。
- `parse_ticket` を呼ぶ所は `_check_inner` だけであることを `grep -n "parse_ticket" -r docs/handoff scripts` で確かめる。ほかにあれば止まる（BLOCKED）。

(d) `_check_inner`（`:316` から）: 引数に `kind` を足す。
- `kind == "chrome"` のときは、票を読む前の打ち切り2か所（`:341` の `_oldest_ts_expired`・`:364` の `WINDOW`）に `WINDOW_SCREEN` を使う。`kind == "bash"` は3か所とも今のまま。
- `parse_ticket` の後: 種類が `"screen"` で `kind != "chrome"` なら `ticket_format` で止める（Bash では画面同意票は無いのと同じ）。
- 窓（`:390`）は種類で決める: `"standard"` は `WINDOW`、`"screen"` は `WINDOW_SCREEN`。
- `info["ticket"]` に種類を入れる（probe に出すため）。
- 種類が `"standard"` のとき: `:393` から `:413` は1字も変えない（T2-c）。
- 種類が `"screen"` のとき、この順:
  1. compact: `recs[h_idx + 1:]` に `_is_compact` の行が1つでもあれば `compact_after_consent`。
  2. `cmd` に `$`・バッククォートがあれば `dollar_or_backtick`。除外 `excluded(command)` に当たれば `excluded:<名>`。台帳は読まない・書かない。
  3. `_ledger_consume_next(ledger, sha, H.get("timestamp"), ops, cmd, now)` を呼ぶ。戻り値 `(ok, reason, key)`。通れば `info["consumed_key"] = key` で `True, "ok"`。
- 順の注: 画面同意票では「文が票にあるか」を台帳の前に見ない（`out_of_order` と `no_match` の区別は台帳の中で決まるため）。

(e) 新しい関数 `_ledger_consume_next(ledger_path, sha, h_ts, ops, cmd, now)`
- 開き方・持ち主の検査・`O_NOFOLLOW`・flock・追記・`fsync` は `_ledger_consume`（`:270`〜`:298`）と同じにする。共通の部分を関数に出してよいが、`_ledger_consume` の動きは変えない。
- 開けない・持ち主が違う・ロックが取れないときは `ledger_unavailable` で止める（審査3回目 8-2。`_ledger_consume` の側の理由 `already_used` は変えない）。
- 1回の flock の中で:
  1. 台帳の全行を読む。`key` が「長さ3の list・`key[0] == sha`・`key[1] == h_ts`・`key[2]` が bool でない int」の行の `key[2]` の最大を「最後の番号」とする（無ければ0）。`key[0] == sha` かつ `key[1] == h_ts` なのに形が壊れている行（長さが違う・`key[2]` が bool か int でない）が1つでもあれば `ledger_corrupt` で止める（審査3回目 8-1。止める側）。JSON でない行は今の `_ledger_consume` と同じ扱いにする（今の扱いを読んで合わせ、審査記録に書く）。
  2. `ops` のうち、番号が「最後の番号」より大きく、文が `cmd` と完全一致する一番小さい番号を探す。
  3. あれば鍵 `[sha, h_ts, 番号]` を今と同じ形で追記して `(True, "ok", key)`。
  4. 無ければ: `cmd` と一致する行が「最後の番号」以下にだけあれば `out_of_order`、どこにも無ければ `no_match`。

(f) `check`（`:416`）: 形を `def check(hook_input, command, now, home=None, *, kind="bash")` にする。
- `kind` が `"bash"`・`"chrome"` 以外なら `_check_inner` を呼ばずに `bad_kind`。
- probe（`:432`〜`:447`）に `"kind": kind` を必ず足す（`bad_kind` のときは渡された値を `str()` で120字まで）。`info["ticket"]` があれば `"ticket"` を足す。`consent_consumed`（`:449`〜`:455`）にも `"kind"` と `"ticket"` を足す。
- `main()`（`:461`〜`:473`）は変えない（kind を渡さない）。

### 2. `docs/handoff/browser-operation-delegation/hooks/chrome_op_guard.py`

- `:387` の2つの呼び方（`consent_home` のあり・なし）の両方に `kind="chrome"` を付ける。
- `:387` の `_why` を捨てずに、`:391` の止める文の**頭**に `（理由: <_why>）` を足す（審査3回目 指摘4）。形は `"（理由: %s）同意票に次の1行を書いて PO の『1』をもらってください: %s" % (_why, line)`。同意票の1行は今までどおり文の最後に置く（今の試験 T19 `scripts/dev/chrome-guard-tests.py:607` が `ください: ` の後ろ全部を1行として読むため。後ろに足すと T19 が7件落ちる。2026-12-04 実装1回目の NEEDS_DECISION を受けて Opus が決めた。T19 は変えない）。`done(...)` の最後の引数 `"no_consent"` は変えない（週次の数えと今の試験の `blocked_consent` が読むため）。
- ほかは1字も変えない。

### 3. `scripts/dev/consent-audit.py`

(a) 窓の読み方（設計 §4-5）
- `_FALLBACK_WINDOW_SEC = 1800`・`_FALLBACK_WINDOW_SCREEN_SEC = 3600` を足す。`K0_WINDOW_SEC`（`:33`）の名前と値は残す。
- 関数 `_consent_windows()` を足す: `CHROME_HOOKS`（`:1960`〜`:1970`）と同じく `__file__` から `docs/handoff/conversation-consent/hooks/consent_check.py` を求め、importlib で読み、`WINDOW`・`WINDOW_SCREEN` の秒数を返す。読めない・例外のときは控えの値と「書き写し」の印を返す。呼ぶのは `k0_delays`・`k79_counts` の中だけ。ファイルの読み込みの時には読まない（`scripts/agent-hooks/install-guard.sh:95`〜`:102` が consent-audit.py を読み込むため）。
- `k0_delays`（`:410`〜`:433`）・`k79_counts`（`:436`〜`:455`）: probe の `"kind": "chrome"` の行は60分、それ以外は30分で数える。控えの値で数えたときは結果に「書き写し」と出す。
- 出す文（`:2090` の「30分を過ぎて外した」と `:2096` の文）を、「窓（Bash 30分・画面60分）を過ぎて外した」の形に直す。

(b) 権限の点検の道（審査3回目 指摘1）
- `consent_ticket_has_hash`（`:918`〜`:940`）は、sha が一致した text を `_parse_ticket_ops`（`:839`）で読めたときだけ真にする。`_parse_ticket_ops`・`TICKET_*`・`parse_consent_ref`・`consent_used_at`・`_po_bang_in_records`（`:807`〜`:890`）は広げない・変えない。
- `match_ledger_keys`（`:305`〜`:345`）は変えない。

### 4. `scripts/dev/consent-unit-tests.py` — 試験を足す

- 出力の形・手助けは今のまま。大きい記録は今の `big`・`fill_exact` を使う。
- 足す試験:

| # | 中身 | 期待 |
|---|---|---|
| T-N3b | 4MiB を超える記録の後、45分前の「1」の画面同意票で `cc.check(..., kind="chrome")` | 通る |
| T-N3c | 4MiB を超える記録の後、31分前の「1」の `[同意票]` で `kind="chrome"` | `expired` |
| T-N4a | 1〜5番が全部違う文の票で、1番→3番→5番 | 3回とも通る。その後の2番・4番は `out_of_order` |
| T-N4b | 1〜3番が全部違う文の票で、3番の後に1番・2番 | 両方 `out_of_order`。票に無い文は `no_match` |
| T-N4c | その文の行が票に1つだけの票で、並行8本（今の並行の試験の作り方）が `cc.check(..., kind="chrome")` を直に呼ぶ | 通るのはちょうど1本 |
| T-N4d | 2番が除外に当たる文（今の除外の一覧から選ぶ・`chrome ` で始まる形にする）の票で、2番→3番 | 2番は `excluded:`、3番は通る。台帳に番号2の鍵が無い |
| T-N4e | 後ろに同じ文の行が2つある票（2番と4番が同じ）で、2番→その文→3番 | 2回目のその文は4番として通り、3番は `out_of_order` |
| T-N4f | 台帳に同じ sha・同じ時刻で `key[2]` が `True` の行がある | `ledger_corrupt` |
| T-N4g | 台帳の持ち主が違う（今の持ち主の試験の作り方） | `ledger_unavailable` |
| T-N5a | 画面同意票で `check()` を kind なしで呼ぶ | `ticket_format` で止まる |
| T-N5b | `cc.real_home` を一時のホームを返す関数に差し替え、標準入力で画面同意票の操作を渡した `main()` | 終了コード 2、かつ一時のホームの probe の `reason` が `ticket_format` |
| T-N9 | `k0_delays`・`k79_counts` に `kind: chrome` の probe（45分）と kind なしの probe（45分）を渡す／`match_ledger_keys` に画面同意票の台帳行を渡す／`consent_ticket_has_hash` に画面同意票の text を渡す | chrome は数え、kind なしは期限切れ／画面同意票も数える／偽 |
| T-N2e〜 | `parse_ticket` に: 両方の見出し・`[画面同意票]` が2つ・全角の数字の操作の行・選択肢の行が無い・`[同意票]` の選択肢の行がある・操作の行が0 | どれも `None`（審査3回目 8-3） |
| T-N2k | `check(..., kind="other")` | `bad_kind`。probe に kind が出る |

- T0-c（`:326`）を、`_FALLBACK_WINDOW_SEC == cc.WINDOW` の秒数、かつ `_FALLBACK_WINDOW_SCREEN_SEC == cc.WINDOW_SCREEN` の秒数を見る形に直す。
- 今ある試験（T2-c を含む）は全部通るまま。

### 5. `scripts/dev/chrome-guard-tests.py` — 試験を足す

- 今の `consented()`（`:116`〜`:121`）・`call()`（`:136`〜`:139`）に画面同意票の作りを足す（今の物は変えない）。
- ページに効く操作の後は住所が「不明」になり、次の区分2の操作が `tab_unverified` で止まる（`chrome_op_guard.py:360`〜`:368`・`:414`〜`:417`）。画面同意票の試験では操作ごとに `ctx_reply`（`:142`〜`:148`）を挟む（審査3回目 8-4）。

| # | 中身 | 期待 |
|---|---|---|
| T-N1 | 50行（文は全部違う）の画面同意票に「1」1回。1〜50番を順に。別の票で2番を飛ばして1→3番 | 50回とも終了コード 0・`consent_pass`。飛ばした票の3番も通る |
| T-N2a〜d | 51行／番号51／番号の重なり／`chrome ` で始まらない行 | どれも1行目から止まる |
| T-N3a | 「1」から59分は通り、61分は止まる | ○ |
| T-N6 | 区分3の画面の操作を画面同意票に書く | 止まる（照合の前） |
| T-N8a | 「1」の後に人の入力 | 残りの行は止まる |
| T-N8b | 「1」の後に compact（`isCompactSummary` の形と `compact_boundary` の形の2つ） | 両方 止まる。理由に `compact_after_consent` |
| T-N4h | 3番の後に1番 | 止まり、止める文に `out_of_order` が出る |

- 今ある試験（T1〜T22・T-B・T-L・T-M）は全部通るまま。

### 6. `docs/handoff/browser-operation-delegation/README-hooks.md`

便N の説明を5行以内で足す（画面同意票の形・50行・60分・前へだけ・Bash には使えない・止める理由の名前）。

### 7. `docs/handoff/browser-operation-delegation/impl-batch-ticket-audit.md`（新しく作る・審査記録）

下の「審査記録に書くこと」。

## 触らない物

- `docs/handoff/conversation-consent/hooks/` の `consent_check.py` 以外・`agent-danger-hook.sh`・`po-apply-*.sh`・`po-rollback-*.sh`・`chrome_common.py`・`chrome_op_record.py`・`tiers.json`。
- `.github/`・ADR・設計書・`~/.claude/` の下（取り付けは PO 本人が `!` で行う）。
- `consent_check.py` の `[同意票]` の照合（`:393`〜`:413`）・`main()`・`_ledger_consume`。

## 審査記録に書くこと（`impl-batch-ticket-audit.md`）

- 6ファイルの `git diff --stat`。
- 直す前のファイル（土台の物を一時の場所に写す）で新しい試験を流し、新しい試験が `FAIL` になる生出力の行。
- 直した後の `python3 -I -B scripts/dev/consent-unit-tests.py` と `python3 -I -B scripts/dev/chrome-guard-tests.py`（今の CI と同じ引数。`.github/workflows/agent-hooks-test.yml:116`〜`:179` を読んで合わせる）の生出力の最後の15行（fail 0 を含む）。
- `bash scripts/dev/test-agent-hooks.sh` が手元で流せるならその最後の15行。流せないなら流せない理由。
- `_ledger_consume` の JSON でない行の扱いと、`_ledger_consume_next` で同じにしたこと（(e) の1）。
- `grep -n "parse_ticket"` の結果（(c) の最後）。

## 止まる条件

- 行番号や形がこのカードと合わない。
- 今ある試験が1つでも落ちる。理由が分からない試験の失敗がある。
- 触るファイルの外の変更が要る。
- `[同意票]` の照合・`main()` を変えないと期待どおりにならない。
- 設計 §2・§4 とこのカードが食い違う。

どれも `BLOCKED: <理由>` で止まる。推測で直さない。

## 仕上げ

- commit 文は Write で書いて `git commit -F`。
- `git push -u origin release/chrome-batch-ticket-impl`。
- PR は作らない（Opus が作る）。
- 最後の返事は1行で `DONE: <sha> unit=<pass>/<fail> chrome=<pass>/<fail>` か `BLOCKED: <理由>`。
