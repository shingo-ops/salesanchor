# recon: 端末通知オフを正本（リポジトリ）へ移す

日付: 2026-11-29 / 担当: Claude Opus（下調べは本人が実機とリポジトリの現物で実施）
対象ADR: ADR-1090（LINE書き出しアプリの電源管理耐性。端末通知の廃止に言及している）

## 発端（一次情報）

PR #5833（heartbeat、2026-11-29 11:39 UTC マージ）の残作業「端末へ `tools/termux-line-import/client.py` を配布」の下調べで、
端末の実物とリポジトリの client.py（バッククォート無しで引くのは、端末側がリポジトリ外のパスで関所の実在確認に当たらないようにするため）が別系統であることが分かった。素直な上書き配布をすると、
2026-11-26 に止めた端末通知が復活する。

端末の実物（リポジトリ外。パスは /data/data/com.termux/files/home/line-import/lib/client.py、2026-11-26 18:17 付、41246 バイト）と
リポジトリ版（`tools/termux-line-import/client.py`、42462 バイト）の差分は次の2種類だけである（`diff -u` の実測・99行）。

| 差分 | 端末の実物 | リポジトリ | 判定 |
|------|-----------|-----------|------|
| 端末通知の無効化（定数 `NOTIFY_ENABLED = False` と `_notify` 冒頭の早期 return） | 有る | **無い** | 端末が先・正本が遅れている（本便で移す） |
| 葉書（heartbeat）の送信 | 無い | 有る | 正本が先（PR #5833。配布で端末へ入る） |

## file:line 引用表

| 場所 | 行 | 事実 |
|------|----|------|
| 端末の実物 client.py | 41-42 | `# 端末通知の有効/無効。2026-11-26 に無効化した（経緯は Outbox._notify のコメント）。` / `NOTIFY_ENABLED = False` が `JOB_ID = 4201` の直後にある |
| 端末の実物 client.py | 113-121 | `_notify` の冒頭に廃止の経緯6行のコメントと `if not NOTIFY_ENABLED:` / `return` がある |
| `tools/termux-line-import/client.py` | 35-40 | `NOTIFY_PROGRESS = 4201` / `NOTIFY_STALL = 4202` / `NOTIFY_NO_IMPORT = 4205` / `JOB_ID = 4201`。`NOTIFY_ENABLED` は存在しない |
| `tools/termux-line-import/client.py` | 113-117 | `_notify` は無条件に `self.notifier(...)` を呼び、失敗時だけ `record('notify','failed')` する |
| `tools/termux-line-import/client.py` | 68-76 | `termux_notify` は `subprocess.run(..., timeout=10)`。無応答のとき1回ごとに約10秒を消費する |
| `docs/adr/ADR-1090-line-export-app-power-management-resilience.md` | 106 | 「端末通知の廃止は 2026-11-26 に PO が別途決定し、client.py の `NOTIFY_ENABLED = False` として実装済み」＝**この記述はリポジトリの現物に対しては偽**だった（本便で真になる） |

`NOTIFY_ENABLED` に言及する箇所はリポジトリ全体で ADR-1090:106 の1か所だけ（grep 実測）。

## 通知を出している場面（`_notify` の呼び出し・リポジトリ版の行）

182 / 198 / 219 / 231（取り込み失敗・取り込み済み）、485 / 490 / 492 / 494 / 496-497（送信結果）、509（点検のエラー）、540（詰まり）、562（取り込み無し）、638（setup エラー）。
通知IDは `NOTIFY_PROGRESS`(4201) / `NOTIFY_STALL`(4202) / `NOTIFY_NO_IMPORT`(4205)。

## 既存テスト（`tools/termux-line-import/test_android_import.py`・全51本）

通知が「出ること」を前提にしている＝本便で手当てが要るもの（9本）:

| 行 | 関数 | assert の中身 |
|----|------|--------------|
| 112-120 | `test_duplicate_of_imported_file_is_notified` | 最後の通知が `(NOTIFY_PROGRESS, 'LINE取込：取り込み済み')` |
| 357-368 | `test_success_events_and_notification` | 通知1件・題に「取り込み完了」 |
| 370-378 | `test_pending_review_notification` | 通知1件・IDが `NOTIFY_PROGRESS` |
| 380-386 | `test_network_failure_reason_and_notification` | 通知1件・題に「失敗」 |
| 388-394 | `test_notify_failure_is_recorded_but_does_not_block_send` | 通知失敗が events に残る |
| 396-402 | `test_notify_exception_is_recorded_but_does_not_block_send` | 通知の例外が events に残る |
| 約722 | `test_enqueue_send_setup_failure_is_notified_and_recorded` | setup 失敗の通知（`termux_notify` を直接差し替えて検証）。2026-11-29 の実装中に判明＝下調べの表から漏れていた1本 |
| 491-502 | `test_check_stall_notification_after_threshold` | `NOTIFY_STALL` が1件 |
| 506-520 | `test_check_no_import_notification_after_threshold` | `NOTIFY_NO_IMPORT` が1件 |

通知が「出ないこと」を assert していて**変更不要**なもの（4本）: 478-482 / 484-489 / 522-526 / 528-539。

## 検査の盲点（実測・本便の前提）

このテストは **CI では1本も走らない**。`.github/workflows/test.yml:225` が `working-directory: backend`、
`backend/pyproject.toml:54` が `testpaths = ["tests"]` のため、pytest の対象は `backend/tests` だけである。
加えて `.github/workflows/test.yml:20-27` の push トリガーのパスに `tools/**` が無いので、`tools/` だけの変更では pytest ジョブ自体が走らない。
`.github/workflows/` 内に `termux-line-import` を名指しするワークフローは存在しない（grep 0件）。
→ 本便の緑は**手元実行の実測でしか得られない**。報告には実行コマンドと件数を必ず載せる。

## 不明点

- 端末の実物に入っている 2026-11-26 の変更が、なぜリポジトリへ入らなかったのかの経緯（記録が無い）。本便で結果として解消するため、原因追跡は行わない。
