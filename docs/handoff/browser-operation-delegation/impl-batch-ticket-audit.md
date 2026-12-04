# 審査記録: 画面同意票（ADR-1085 便N）の実装

- 実装カード: `origin/release/chrome-batch-ticket-card` の `card-batch-ticket.md`（154行・版 919047543）。設計: `design-batch-ticket.md`（第3.1版）。
- 枝: `release/chrome-batch-ticket-impl`（土台 origin/main `dde966535`）。

## 1. 6ファイルの `git diff --stat`

```
 .../browser-operation-delegation/README-hooks.md   |   7 +
 .../hooks/chrome_op_guard.py                       |   4 +-
 .../conversation-consent/hooks/consent_check.py    | 151 +++++++++++++++--
 scripts/dev/chrome-guard-tests.py                  | 100 ++++++++++++
 scripts/dev/consent-audit.py                       |  43 ++++-
 scripts/dev/consent-unit-tests.py                  | 179 ++++++++++++++++++++-
 6 files changed, 457 insertions(+), 27 deletions(-)
```

（この審査記録は7つ目の新しいファイル。）

## 2. 直す前のファイルで新しい試験が FAIL になる生出力

土台（`git archive origin/main docs/handoff scripts/dev` を一時の場所に展開）に、新しい試験の台本を当てた。

`consent-unit-tests.py`（FAIL 13 行・直す前のファイル）:

```
FAIL T0-c     K0: 30分を過ぎた「1」を外す（期待 呼び出し1 (4, 0, 0, 0, 2)・呼び出し2 (2, 0, 0, 0, 2)・控えの窓2つが WINDO…
FAIL T-N3b    画面同意票は4MiBの外でも、45分前の「1」で通る ([(False, "TypeError:check() got an unexpected keyword argument 'kind'")])
FAIL T-N3c    [同意票] は kind=chrome でも31分前なら expired ([(False, "TypeError:check() got an unexpected keyword argument 'kind'")])
FAIL T-N4a    1→3→5番は通り、その後の2・4番は out_of_order …
FAIL T-N4b    3番の後の1・2番は out_of_order・票に無い文は no_match …
FAIL T-N4c    画面同意票でも並行8本で通るのは1本だけ（通った数=0）
FAIL T-N4d    除外の2番は excluded:・3番は通る・台帳に番号2が無い …
FAIL T-N4e    同じ文は2番→4番と進み、その後の3番は out_of_order …
FAIL T-N4f    key[2] が True の壊れた行があれば ledger_corrupt …
FAIL T-N4g    台帳の持ち主が違えば ledger_unavailable …
FAIL T-N9     K0・K79は chrome を60分で数え kind なしは30分で外す・画面同意票の台帳も突き合う・権限の点検は画面同意票を認めな…
FAIL T-N2ok   parse_ticket は正しい画面同意票を (screen, sha, ops) で返す
FAIL T-N2k    kind=other は bad_kind・probe に kind が出る ((False, "TypeError:check() got an unexpected keyword argument 'kind'"), None)
```

（T-N5a・T-N5b・T-N2e〜j は直す前でも「止まる」側なので PASS。止まる向きの試験は直す前に通るのが正しい。）

`chrome-guard-tests.py`（FAIL 11 行・直す前のファイル）:

```
FAIL T-N1 50行の画面同意票に「1」1回で1〜50番が全部通る（通った数=0・consent_pass=0）
FAIL T-N1 2番を飛ばして1→3番も通る
FAIL T-N2a 画面同意票の形が悪い（51行）と1行目から止まる   （止める文に ticket_format が無い）
FAIL T-N2b 画面同意票の形が悪い（番号51）と1行目から止まる
FAIL T-N2c 画面同意票の形が悪い（番号の重なり）と1行目から止まる
FAIL T-N2d 画面同意票の形が悪い（chrome で始まらない行）と1行目から止まる
FAIL T-N3a 画面同意票は「1」から59分は通り、61分は止まる（expired）
FAIL T-N8a 「1」の後に人の入力があると残りの行は止まる
FAIL T-N8b 「1」の後の compact（isCompactSummary）で止まる
FAIL T-N8b 「1」の後の compact（compact_boundary）で止まる
FAIL T-N4h 3番の後の1番は止まり、止める文に out_of_order が出る
```

## 3. 直した後の生出力の最後の15行（CI と同じ引数）

CI の段（`.github/workflows/agent-hooks-test.yml:116`〜`:179`）の引数どおり:

- `python3 -I -B scripts/dev/consent-unit-tests.py docs/handoff/conversation-consent/hooks <一時dir> <作業場所>` → 終了コード 0・PASS 134・FAIL 0・最後の行 `DONE`。
- `python3 -I -B scripts/dev/chrome-guard-tests.py docs/handoff/browser-operation-delegation/hooks docs/handoff/conversation-consent/hooks <一時dir>` → 終了コード 0・最後の行 `DONE pass=290 fail=0`。

consent-unit-tests.py の最後の15行:

```
PASS T-N4e    同じ文は2番→4番と進み、その後の3番は out_of_order
PASS T-N4f    key[2] が True の壊れた行があれば ledger_corrupt
PASS T-N4g    台帳の持ち主が違えば ledger_unavailable
PASS T-N5a    画面同意票を kind なし（Bash）で使うと ticket_format
PASS T-N5b    main() は終了コード2・probe の reason は ticket_format
PASS T-N9     K0・K79は chrome を60分で数え kind なしは30分で外す・画面同意票の台帳も突き合う・権限の点検は画面同意票を認めない
PASS T-N2e    parse_ticket は None: [同意票] と [画面同意票] の両方
PASS T-N2f    parse_ticket は None: [画面同意票] が2つ
PASS T-N2g    parse_ticket は None: 全角の数字の操作の行だけ
PASS T-N2h    parse_ticket は None: 選択肢の行が無い
PASS T-N2i    parse_ticket は None: [同意票] の選択肢の行がある
PASS T-N2j    parse_ticket は None: 操作の行が0
PASS T-N2ok   parse_ticket は正しい画面同意票を (screen, sha, ops) で返す
PASS T-N2k    kind=other は bad_kind・probe に kind が出る
DONE
```

chrome-guard-tests.py の最後の15行:

```
PASS T-M14 設計の一覧と tiers.json の button_names が数も中身も並びも一致（63件）
PASS T-N1 50行の画面同意票に「1」1回で1〜50番が全部通る（通った数=50・consent_pass=50）
PASS T-N1 2番を飛ばして1→3番も通る
PASS T-N2a 画面同意票の形が悪い（51行）と1行目から止まる
PASS T-N2b 画面同意票の形が悪い（番号51）と1行目から止まる
PASS T-N2c 画面同意票の形が悪い（番号の重なり）と1行目から止まる
PASS T-N2d 画面同意票の形が悪い（chrome で始まらない行）と1行目から止まる
PASS T-N3a 画面同意票は「1」から59分は通り、61分は止まる（expired）
PASS T-N6 区分3の操作は画面同意票に書いても止まる
PASS T-N8a 「1」の後に人の入力があると残りの行は止まる
PASS T-N8b 「1」の後の compact（isCompactSummary）で止まる
PASS T-N8b 「1」の後の compact（compact_boundary）で止まる
PASS T-N4h 3番の後の1番は止まり、止める文に out_of_order が出る
DONE pass=290 fail=0
```

今ある試験（T2-c・T19 を含む）は全部通るまま（chrome は 278 → 290、consent は 114 → 134。増えた分は新しい試験だけ）。

## 4. `bash scripts/dev/test-agent-hooks.sh`

引数なしでは使い方を出して終了コード 2（`<フックのあるディレクトリ>` が要る）。`docs/handoff/conversation-consent/hooks` を渡して流した: 終了コード 0・最後の行 `PASS=273 FAIL=0`。

## 5. `_ledger_consume` の JSON でない行の扱い

`_ledger_consume` は、台帳を1行ずつ `json.loads(...).get("key")` で読み、例外（JSON でない行・辞書でない行）は `except Exception: continue` で黙って読み飛ばす。`_ledger_consume_next` も同じ作りで、JSON でない行・辞書でない行は読み飛ばす。違いは、同じ sha・同じ時刻（`key[0]`・`key[1]`）なのに形が壊れた鍵だけを `ledger_corrupt` で止める点（審査3回目 8-1）。開けない・持ち主が違う・ロックが取れないときは `ledger_unavailable`（8-2。`_ledger_consume` 側の理由は変えていない）。

## 6. `grep -n "parse_ticket" -r docs/handoff scripts`（呼ぶ所）

`consent_check.py` の `parse_ticket` を呼ぶのは `_check_inner`（`consent_check.py:473`）だけ。`consent-audit.py` の `_parse_ticket_ops` は別の関数（フックのファイルを import しない写し）で、`record_ok` の道と `consent_ticket_has_hash` から呼ばれる。ほかに呼ぶ所は無い（BLOCKED の条件には当たらない）。

## 7. カードとの違い・メモ

- `consent-audit.py` の「書き写し」の印: `k0_delays`・`k79_counts` の戻り値の形（タプル）は今の試験が決めているため変えず、モジュールの変数 `_WINDOWS_COPIED` に印を残し、報告の文に「（窓は書き写しの値）」と出す。
- `README-hooks.md` の便N は4項目（5行以内）。
- 試験は直す前のファイルでも `FAIL` の行で終わるよう、`TypeError`・ファイル無しを受ける作りにした（出力の形・手助けは今のまま）。
