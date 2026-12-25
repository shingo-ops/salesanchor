# 設計 — 知らせを送る係（celery）の記録から Webhook の鍵を伏せる

状態: 設計審査済み（§10）。PO の承認は 2026-12-25 の選択肢「1. 知らせを送る係の記録から鍵を外す直しを先に進める：今回と同じ流れで、設計から本番反映まで進めます」への「1」。今回と同じ流れ = 2026-12-24 の「PRマージ、デプロイまで完走させてくれ」と同じ範囲。現在地は [recon.md](recon.md)（docs/handoff/httpx-webhook-log-redact/recon.md）。関連: ADR-159（docs/adr/ADR-159-staff-identity-on-discord.md）・ADR-1095（docs/adr/ADR-1095-notice-room-name-sync.md）。

## 1. 目的

- どの係（API・ゲートウェイ・celery の働き手と時計役）が Discord の Webhook に送っても、記録に鍵（URL の後ろ半分）が出ないようにする。
- 記録には「どの番号の Webhook に送ったか」と結果（204 など）は今までどおり残す。

## 2. 対象と対象外

- 対象: 伏せる仕組みを 1 か所の部品に移す。その部品を各係の入口で必ず入れる。試験を足す。
- 対象外: 記録の量や形の変更（httpx の INFO を止めることはしない）。DB・API・画面。Loki・Grafana の設定。
- 今ある 6 行の扱いは §6 で PO に聞く。コードの変更とは別。

## 3. 変更前と変更後

### 3-1. 新しい部品 `backend/app/log_redaction.py`（新規）

`backend/app/services/discord_webhook_sender.py:37-72` の中身を、名前だけ公開用に変えてそのまま移す。

```python
"""記録（logging）に出る Discord Webhook 実行 URL の鍵を伏せる（ADR-159・ADR-1095）。

httpx / httpcore は送った URL を INFO で記録する。Webhook の URL は後ろ半分が鍵なので、
記録を作る時点（LogRecordFactory）で `/webhooks/<番号>/***` に置き換える。
各係の入口（API・ゲートウェイ・celery）で install_webhook_log_redaction() を呼ぶ。何度呼んでも 1 回だけ入る。
"""
from __future__ import annotations

import logging
import re
from typing import Any

_WEBHOOK_URL_TOKEN = re.compile(r"(/webhooks/[^/\s]+/)[^/?\s\"]+")
_REDACTED_LOGGER_PREFIXES = ("httpx", "httpcore")


def redact_webhook_token(message: str) -> str:
    return _WEBHOOK_URL_TOKEN.sub(r"\1***", message)


def install_webhook_log_redaction() -> None:
    （discord_webhook_sender.py:45-69 の _install_log_redaction の本文をそのまま。_redact_webhook_token の呼び出しは redact_webhook_token に読み替える）
```

### 3-2. 送り手 `backend/app/services/discord_webhook_sender.py`

- 変更前: 37-72 行に正規表現・`_redact_webhook_token`・`_install_log_redaction` の本体と、72 行の呼び出し。
- 変更後: 本体を消して、次の 2 行に置き換える。

```python
from app.log_redaction import install_webhook_log_redaction

install_webhook_log_redaction()
```

- import は他の import と同じ並びに置く。`re` を使う箇所が無くなったら import から外す（ruff の指摘に従う）。

### 3-3. celery の入口 `backend/app/celery_app.py`

- 変更前: 9-12 行で os と celery だけを読み込む。
- 変更後: import のあとに次を足す。働き手（ForkPoolWorker は親から分かれるので親の設定を引き継ぐ）と時計役の両方が、この部品を読み込む。

```python
from app.log_redaction import install_webhook_log_redaction

# Webhook の URL の鍵を記録に出さない（celery は送り手を import しないので、ここで必ず入れる）
install_webhook_log_redaction()
```

### 3-4. API とゲートウェイの入口

- `backend/app/main.py`: `_logger = logging.getLogger(__name__)`（10 行）の直後に同じ import と呼び出しを足す。今は送り手の import で偶然入っているだけなので、入口で明示する。
- `backend/app/discord_gateway/main.py`: `_setup_logging()`（28-32 行）の `logging.basicConfig(...)` のあとに `install_webhook_log_redaction()` を足す。import は 7-9 行の並び。

## 4. 影響の範囲

- 置き換わるのは logger の名前が `httpx`・`httpcore` で始まり、文に `/webhooks/` を含む記録だけ。ほかの記録は今と同じ。
- 送り手の試験 `backend/tests/test_discord_webhook_sender.py:462-476` は記録を通して確かめているので、そのまま通る。`_install_log_redaction`・`_redact_webhook_token` を名前で呼んでいる所は無い（`git grep -n "_install_log_redaction\|_redact_webhook_token" -- backend` は送り手の中だけ）。
- 何度呼んでも 1 回だけ入る（目印 `_redacts_webhook_token` で判定。今の作りと同じ）。

## 5. 代替案

| 案 | 中身 | 採らない理由 |
|---|---|---|
| A（採用） | 伏せる仕組みを 1 部品にし、全部の係の入口で入れる | 仕組みが 1 か所。送り手が増えても係の入口で守られる |
| B | celery の入口で送り手を import するだけ | 送り手（DB や暗号化を読む）を celery が丸ごと読み込む。目的と関係ない依存が増える |
| C | httpx の記録を WARNING 以上に絞る | 送った先と結果の記録が全部消え、障害のときに追えなくなる |
| D | 送るたびに各仕事で伏せる | 仕事ごとに直す所が増え、新しい仕事で抜ける |

## 6. リスクと対処・PO に聞くこと

- 部品の読み込みに失敗すると係が起動しない → 部品は標準ライブラリだけを使う。試験で import を確かめる。
- celery が独自に記録の設定をし直す → celery は LogRecordFactory を触らない。本番で 09:05 の記録が `***` になることを K5 で確かめる。
- 今ある 6 行（Loki に 30 日・prod1 の docker の記録）: 社内の見張りの置き場だけにある。消える日は 2027-01-24 ごろ。鍵を Discord で作り直すかは PO に聞く（作り直すと .env の書き換えが要り、秘密の値の変更になるため AI だけでは決めない）。

## 7. 受け入れの条件

| 基準 | 検証方法 |
|---|---|
| K1: celery の入口だけを読み込んだプロセスで、httpx の記録の Webhook の鍵が伏せられる | 試験 `backend/tests/test_log_redaction.py`: 別プロセスで `import app.celery_app` だけを読み込み（送り手が sys.modules に無いことも確かめる）、`logging.getLogger("httpx").info("HTTP Request: POST %s", "https://discord.com/api/webhooks/123/<鍵>")` の出力に鍵が 0 回・`/webhooks/123/***` が 1 回 |
| K2: v10 が無い本番の形（`/api/webhooks/<番号>/<鍵>`）と、`?wait=true` 付きの形の両方が伏せられる | 同じ試験ファイルで `redact_webhook_token` を確かめる |
| K3: 何度呼んでも 1 回だけ入る | 同じ試験ファイルで 2 回呼び、LogRecordFactory が変わらないことを確かめる |
| K4: 送り手の既存の試験がそのまま通る | `backend/tests/test_discord_webhook_sender.py` が全部合格 |
| K5: 本番で、反映のあとの celery の記録に鍵ごとの Webhook の URL が 0 行。09:05 の点検の記録が `/webhooks/<番号>/***` の形で出る | 反映の次の 09:05 JST のあと、Loki で `/api/webhooks/[0-9]+/[A-Za-z0-9_-]{20,}` を反映時刻から数えて 0 行・`/webhooks/` と `***` を含む行が 1 行以上 |
| K6: CI がすべて緑 | PR の CI |

## 8. 外部・過去事例

- 外部事例は使わない。理由: 伏せ方そのものは社内に既にあり（recon §1）、今回はその置き場所を変えて全部の係に効かせるだけ。新しい判断が無い。
- 社内の手本: `backend/app/services/discord_webhook_sender.py:45-69`（今の伏せ方）・`backend/tests/test_discord_webhook_sender.py:462-476`（その試験）。

## 9. 維持の仕組み

- K1 の試験が CI で毎回走る。celery の入口から呼び出しが消えると落ちる。
- 新しい係（別の常駐プロセス）を足すときは、入口で `install_webhook_log_redaction()` を呼ぶ。部品の説明に書く。
- 守り手: `backend/tests/test_log_redaction.py`（CI で毎回）・Discord に送る仕組みを直すときの設計担当（Claude Opus）

## 10. 設計審査（Architect・同じ AI の自己審査）

- 判定: APPROVE（設計合格）。PO の承認は冒頭の「1」。
- 既存の決まりとの整合: ADR-1095:22（token を記録に入れない）と ADR-159:36（webhook token を守る）にそろう。DB・API・権限の正本は変えない。
- 根拠: 抜けの場所（recon §1）と本番の 6 行（recon §2）を行番号と記録の数で確かめた。
- 検証のしかた: K1〜K4 は試験で ○×。K5 は本番の記録の数で ○×。
- 実装の範囲: 新しいファイル 1 つ・既存 4 ファイルの数行・試験ファイル 1 つ。
- 残っていること: §6 の 6 行の扱い（コードとは別。PO に聞く）。
