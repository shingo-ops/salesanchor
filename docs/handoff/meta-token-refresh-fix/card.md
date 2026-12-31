---
mode: handoff
---
# 実装カード: 接続を勝手に切らない・切れる前に知らせる

親: [design.md](./design.md)

- 状態: カード作成済み（2026-12-31 Opus）。
- PO の承認: 2026-12-31。示した直し方（worker に番号を渡す・設定漏れでは切らない・切れた時は知らせる）に対し「確立したなら進める」。本番反映まで完走する指示は 2026-12-31 の委任の文。
- 担当: クラウドの Sonnet（実装）。PR と本番は Opus。
- 区分: C（DB の形・守るファイル・CI 設定・secrets に触らない）。
- 読んだ節（docs/handoff/design-partner-card-ops/guards/）: 02-db.md・03-file.md・04-worktree.md・05-pr.md（2026-12-31）。

## 1. 触るファイル（これ以外は触らない）

| ファイル | 何をする |
|---|---|
| `docker-compose.yml` | 設計 3-1。celery-worker だけ。なぜ要るかの注記を2行まで |
| `backend/app/log_redaction.py` | 設計 3-2 |
| `backend/app/services/meta_graph.py` | 設計 3-3 と、`refresh_page_access_token` の説明の直し |
| `backend/app/tasks/refresh_meta_tokens.py` | 設計 3-4 |
| `backend/app/services/discord_notifier.py` | 設計 3-5。今ある関数の動きは変えない |
| `backend/tests/test_compose_worker_env.py` | K1 |
| `backend/tests/test_refresh_meta_tokens.py` | K2・K5・K6・K7。今ある試験は新しい動きに合わせる |
| `backend/tests/test_refresh_meta_tokens_pg.py` | 新しく作る。K3・K4 |
| `backend/tests/test_log_redaction.py` | K8 |

触らないもの: `migrations/`・`.github/`・`backend/app/ops/`・画面・`backend/app/tasks/verify_meta_subscriptions.py`・webhook の受け口。

## 2. 作り方の決まり

- `backend/app/tasks/refresh_meta_tokens.py` の失敗の記録は1つの関数にまとめ、理由の名前は定数にする。
- Meta の版・番号・URL を新しく直書きしない。`_request`・`_app_id`・`_app_secret`・`graph_base_url` を使う。
- 番号の漏れと、ほかの素の `MetaGraphError` を文面で見分けない。漏れは今の例外の子の型を1つ足して見分ける（`backend/app/services/meta_graph.py`。親は `MetaGraphError` のまま）。
- `_request` は変えない。
- K1 は `backend/app/services/meta_graph.py` と `backend/app/tasks/verify_meta_subscriptions.py` の `os.getenv` の名前を拾い、worker に全部あることを見る。1つも拾えない時は落とす。
- K3・K4 は `backend/tests/test_ai_uses_pg.py` の使い捨て DB の形に合わせ、Meta の呼び出しだけを差し替える。`_count_recent_failures` と `_deactivate_config` は差し替えない。記録の時刻は1日ずつずらして入れる。
- 画面の呼び名は `frontend/src/locales/ja.json` の実物から写す。
- 試験の札は `test-token-…` のような作り物だけ。

## 3. 手順

1. `bash scripts/new-worktree.sh release/meta-token-refresh-fix` で場所を作り、その中で `git switch -C release/meta-token-refresh-fix origin/release/meta-token-refresh-fix` を流す。clone したままの場所で commit しない。
2. `./scripts/dev/executor-preflight.sh` を流す。GitHub の API と gh の名義だけで落ちる時は、報告に書いて続ける。
3. 試験を先に直し・足し、直す前のコードで落ちることを見てから作る。
4. 流す物: 上の試験4ファイルと、`backend/tests/` の名前に `meta` が付く今ある試験の全部。使い捨ての PostgreSQL 16 で、1ファイルずつ。
5. commit して、この枝だけに送る。PR は作らない。`.claude-pipeline/active-work.d` の登録ファイルは commit しない。

## 3-2. 審査の後の直し（会社の名前の列）

`backend/app/tasks/refresh_meta_tokens.py` の `_company_name` は `public.tenants` の `company_name` を読む。本番の表と `backend/app/models.py` の `Tenant` にこの列は無い。正しい列は `tenant_name`。試験用の表（`backend/tests/rls_bootstrap.py`）にだけ両方の列があり、試験では見つからなかった。

1. 試験を先に足す。`backend/tests/test_refresh_meta_tokens_pg.py` に K13 を1件。会社1の行の `tenant_name` を「試験の会社」、`company_name` を「使わない列」にし、`_night` を1回流す。`summary["notices"]` が1件で、文が「試験の会社（test page）: 」で始まることを見る。直す前のコードで落ちることを見る。
2. `_company_name` の SQL の列を `tenant_name` に替える。ほかの行は変えない。
3. この直しで触るのは上の2ファイルだけ。`backend/tests/rls_bootstrap.py` は変えない。
4. 流す物: `backend/tests/test_refresh_meta_tokens_pg.py` と `backend/tests/test_refresh_meta_tokens.py`。使い捨ての PostgreSQL 16 で。

## 4. 守ること

- 続行してよい: 行番号のずれ、名前の付け方など、設計の意味が変わらないこと。違えた所は報告に書く。
- 止まって聞く: 設計と実物が食い違い、動きの意味が変わる時。§1 に無いファイルを触る必要が出た時は、名前と理由を書いて `NEEDS_DECISION:` で止まる。
- 今ある確かめを消さない・弱めない。本番・本番の DB・本物の Meta に触らない。
- 消す命令は使わない。掃除は不要。
- 見張りに止められたら、別の方法で通さず `BLOCKED:` で停止し、理由を報告に書く。ただし、止めた文が正しい書き方を示していれば、その書き方で1回だけやり直してよい。

## 5. 受入条件

| 基準 | 検証方法 | 担当 |
|---|---|---|
| K1〜K8・K13 | 設計の表のとおり。試験の名前と結果の行を報告に書く | Sonnet |
| 差分が §1 の範囲だけ | `git diff --stat` を読む | Opus |

## 6. 報告

- 受領確認: 最初に「カードを受領」と出す。
- 送った先頭の SHA（40文字）、`git diff --stat` の生出力、試験ごとの合格・不合格・飛ばした数、設計と違えた所、していないことを全文で書く。
- 状態は `DONE` か `BLOCKED:` か `NEEDS_DECISION:` のどれか1つ。最後の行は「報告おわり」。

END OF CARD
