# chrome-op-guard（画面操作の見張り）置き場・取り付け・戻し方

設計の正本: [design.md](design.md) §4〜§8 / ADR-1085（Draft）/ 実装カード: [card-bin1.md](card-bin1.md)。便1は部屋 P だけ。

## 置き場

| 物 | 場所 |
|---|---|
| 見張り（PreToolUse） | `hooks/chrome_op_guard.py` |
| 住所の記録（PostToolUse） | `hooks/chrome_op_record.py` |
| 共有部品 | `hooks/chrome_common.py` |
| 区分の正本 | `hooks/tiers.json`（文書に書き写さない） |
| 同意票の1行を作る台本 | `chrome-consent-line.py` |
| 試験 | `scripts/dev/chrome-guard-tests.py`（T1〜T15・T17〜T19・T-B1〜T-B33） |
| 週次点検 | `scripts/dev/consent-audit.py --audit` の「5. 画面操作」（G2〜G4） |

取り付け後の本物: `~/.claude/scripts/chrome-op-guard/`（4ファイル・権限 555）。同意の判定は取り付け済みの `~/.claude/scripts/consent_check.py` を使う。

## 取り付け・戻し（PO が `!` で実行）

```
bash docs/handoff/browser-operation-delegation/po-apply-chrome-guard.sh            # 初回（試験 → 反映 → T16 → 不合格なら自動で戻す）
bash docs/handoff/browser-operation-delegation/po-apply-chrome-guard.sh --update   # 中身が違うファイルだけ入れ替える
bash docs/handoff/browser-operation-delegation/po-rollback-chrome-guard.sh         # 登録2件を外し、置き場を消す
```

取り付けの直後に Opus が `tabs_context_mcp` を1回呼び、`~/.claude/logs/chrome-ops.jsonl` の `tab_context_parsed` が `true` であることを確かめる（T20）。`false` なら便1は合格にせず、rollback で戻して設計し直す。

## 同意票の1行

```
python3 docs/handoff/browser-operation-delegation/chrome-consent-line.py '<tool_input の JSON>' <道具の短い名>
```

出力をそのまま同意票の `操作N:` に書く（見張りが作る1行と同じ関数）。

## 便B: ボタンの名前で通す（ADR-1085・設計 [design-ref-click.md](design-ref-click.md) §5・実装カード [card-ref-click.md](card-ref-click.md)）

- 安全な一覧は `hooks/tiers.json` の `ref_allow`（書き写さない）。`read_page`（`filter: interactive`）の返事を記録係が覚え、見張りが ref の `left_click` を条件0〜6で見て、通れば `reason=ref_allow`。
- 覚えは60秒・同じ住所・同じタブだけ。ページに効く操作と `keep_tools` 以外の道具の後は捨てる。捨て損ねの印は `~/.claude/logs/chrome-refs-stale`。
- 試験は `scripts/dev/chrome-guard-tests.py` の T-B1〜T-B33。調べた記録は [impl-ref-click-audit.md](impl-ref-click-audit.md)。
- 押す順（2026-11-30 本番 T20B で実測。この順を外すと「1」を求められる）:
  1. 開いた直後・押した後（ページに効く操作の後）は、先に `tabs_context_mcp` で住所を確かめる（確かめ前の `read_page` は覚えが0件になる。`chrome_op_record.py` の `_record_refs`）。
  2. `read_page`（`tabId` と `filter: "interactive"` だけ。`max_chars` は足してもよい）を1回。返事を待たずに同じタブへ `read_page` を2つ並べると、どちらも覚えない（設計 §5 審査3回目 M2・試験 T-B30）。
  3. もう一度 `tabs_context_mcp`（読んだ後の確かめ。条件3(d)）。`read_page` と並べて出さず、返事を受けてから出す。
  4. 60秒の中で `computer` `left_click`（`ref`・`tabId`・`action_summary` だけ）。間に他の Chrome の道具を挟まない（`keep_tools` は可）。
- 止まったときの文は、タブの住所が未確認なら「前のページ操作の後の住所が未確認です…」（`reason=tab_unverified`）。条件0（サブエージェント）で落ちると「サブエージェントは区分2の操作ができません」（`reason=agent_id`）。`action_summary` が空なら `reason=no_action_summary`。それ以外で条件1〜6のどれで落ちても「同意票に…『1』を」（`reason=no_consent`）で同じ（ふつうの道の場合。ほかに `bad_action_summary`・`bad_line`・`consent_unavailable`・`lock_timeout` の止め方がある。`chrome_op_guard.py`）。止められた行には ref・名前は残らない。理由の手がかりは `~/.claude/logs/chrome-ops.jsonl` の直前の `ref_map` の `ref_count` と時刻。

## 便L: 記録に「どのサイトで・どう押したか・何を押したか」を足す（ADR-1085・設計 [design-op-log.md](design-op-log.md) §4・§5）

- 区分2の候補の行に `tab_id`・`tab_status`・`site`・`site_path`（自社アプリのときだけ）・`click_by`・`ref_check` を足す。番号で押した行は `ref_role` と押した物（`ref_name`／`ref_name_masked`・`ref_href`／`ref_href_listed`・`ref_name_len`）も残る。欄の処理が例外なら `log_detail_error=true`。判定は変わらない。
- 数えは `python3 -I -B scripts/dev/chrome-op-log-count.py [--log <path>] [--since <ISO時刻>] [--days <N>] [--tiers <path>]`（読むだけ）。K1a・K1b・K2 の数、表1・表2、危ない操作の候補を出す。
- 試験は `scripts/dev/chrome-guard-tests.py` の T-L1〜T-L12。調べた記録は [impl-op-log-audit.md](impl-op-log-audit.md)。

## 便M1: 「1」なしの名前を63に広げる（ADR-1085・設計 [design-default-no-consent.md](design-default-no-consent.md) §4-1・§4-4）

- `hooks/tiers.json` の `ref_allow.button_names` を63名前にした（判定のコードは変えていない）。試験は `scripts/dev/chrome-guard-tests.py` の T-M1〜T-M14。調べた記録は [impl-default-no-consent-audit.md](impl-default-no-consent-audit.md)。
- `chrome-op-log-count.py` に表3（`ref_allow` で通した物）と合計の2行（自社アプリのボタンを「1」で通した数・一覧で通した数）を足した。
- `python3 -I -B scripts/dev/chrome-allowlist-usage.py [--src <dir>] [--snapshot <path>] [--print-json]`（読むだけ）。一覧の名前の使い所を `frontend/src` で探し、[allowlist-usage-snapshot.json](allowlist-usage-snapshot.json) と比べる。増えた使い所があれば終わりの値 1。

## 便N: 画面同意票（ADR-1085 What 5・設計 [design-batch-ticket.md](design-batch-ticket.md) §2・§4）

- 見出し `[画面同意票]`・選択肢 `1. 上の画面同意票の操作をまとめて実行する`・操作の行は `操作1:`〜`操作50:`（全部 `chrome ` で始める）。「1」1回で1枚50行・60分まで、番号の昇順に前へだけ通る（戻る・同じ番号は `out_of_order`）。
- 使えるのは Chrome の見張り（`check(..., kind="chrome")`）だけ。Bash の見張り（`main()`）では票が無いのと同じ（`ticket_format`）。`kind` が `bash`・`chrome` 以外は `bad_kind`。
- 止める理由の名前: `ticket_format`・`out_of_order`・`no_match`・`expired`・`compact_after_consent`・`dollar_or_backtick`・`excluded:<名>`・`ledger_corrupt`・`ledger_unavailable`。止める文の頭に `（理由: …）` が付く。
- 試験は `scripts/dev/consent-unit-tests.py` の T-N2〜T-N9 と `scripts/dev/chrome-guard-tests.py` の T-N1〜T-N8。調べた記録は [impl-batch-ticket-audit.md](impl-batch-ticket-audit.md)。
