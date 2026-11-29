# recon: LINE取込 空白の外部監視（heartbeat）

## 対象ファイル調査（実装済み・未コミットの変更を読んだ結果）

### 端末側（Termux）: 合図の送信
- `tools/termux-line-import/client.py:22-23` — `HEARTBEAT_ENDPOINT = 'https://api.salesanchor.jp/api/v1/tcg/line-devices/heartbeat'`
- `tools/termux-line-import/client.py:503-514` — `Outbox.check(transport=None, heartbeat=None)` の末尾（:514）で `self._send_heartbeat(heartbeat)` を呼ぶ。`_send_heartbeat()`（:517-539）は:
  - config.json の endpoint/enabled と device.json の存在を見て、未設定/未許諾なら何もしない（いずれも端末のアプリ用ディレクトリに置かれるファイルで、リポジトリには存在しない）
  - `Session(self.base).token()` でトークンを取り、`post_heartbeat(token)`（差し替え可能）を呼ぶ
  - 200-299 なら `record('heartbeat', 'ok', ...)`、それ以外は `record('heartbeat', 'failed', ...)`
  - **例外を外に出さない**（`try/except Exception` で握り、`record()` 自体が失敗しても握る）。通知は出さない
- `tools/termux-line-import/client.py:628-638` — `post_heartbeat(token)`: 本文なし（`data=b''`）POST、応答コードを返す。通信失敗は `post()` と同じ作法で `0`
- `tools/termux-line-import/test_android_import.py` — `check()` を呼ぶ既存テストは軒並み `heartbeat=self._offline_heartbeat`（常に `0` を返す）を渡すよう変更。新規テスト4件（送信される/失敗しても check は完走/無効時は呼ばれない/失敗で通知が出ない）

### サーバー側: 合図の受け口
- `backend/app/routers/line_import_devices.py:86-90` — `POST /heartbeat`（既存ルーターに追記、`status_code=204`）。`device_user` 依存で端末トークン認証、`service.heartbeat(db, user.device_id)` を呼ぶだけ
- `backend/app/services/line_import_devices.py:127-132` — `heartbeat(db, identifier)`: `UPDATE public.line_import_devices SET last_heartbeat_at=now() WHERE id=:id AND revoked_at IS NULL`。既存の `used()`（直前の実装）と違い `expires_at` を更新しない
- `backend/app/services/line_import_devices.py:135-142` — `newest_heartbeat(db)`: `SELECT max(last_heartbeat_at) FROM public.line_import_devices WHERE revoked_at IS NULL AND approved_at IS NOT NULL`。承認済み・失効していない端末のうち最新の合図時刻（無ければ `None`）
- `backend/tests/test_line_import_devices.py` — `test_heartbeat_returns_204_and_records_signal`（204・`Cache-Control: no-store`・`heartbeat()` 呼び出し検証）、`test_heartbeat_rejects_invalid_token_format`（401）
- `backend/tests/test_line_import_devices_pg.py` — `test_heartbeat_records_signal_without_extending_expiry`: 実 Postgres で `last_heartbeat_at` が入ること、`expires_at` が変わらないこと、`revoke()` 後は `newest_heartbeat()` の対象から外れることを検証

### サーバー側: 鮮度の外形監視エンドポイント（新規）
- `backend/app/routers/health_line_import.py`（新規）— `GET /health/line-import`（認証なし）
  - `_stale_minutes()`: 環境変数 `LINE_IMPORT_HEARTBEAT_STALE_MINUTES`（既定 `120`）。空/非数値/0以下は既定にフォールバック（ログ警告のみ、落ちない）
  - `newest_heartbeat(db)` が例外 → `503 {'status':'error'}`
  - 合図が一度も無い（`None`） → `200 {'status':'unknown', ...}`（意図的に200。下記design参照）
  - しきい値超過 → `503 {'status':'stale', ...}`
  - それ以外 → `200 {'status':'ok', ...}`
  - 返す本文は `last_heartbeat_at` / `gap_minutes` / `threshold_minutes` のみ。顧客データは含まない
- `backend/app/main.py:65,261-262` — ルーター登録。コメントで「監視ツールが固定URLを使うためバージョンなし」と明記、`/api/health` プレフィクスに相乗り
- `backend/tests/test_health_line_import.py`（新規）— 6テスト。unknown=200／ok=200／stale=503／db失敗=503(error)／環境変数が数値でない・0以下のときに既定へフォールバックすることをそれぞれ検証

### DB / マイグレーション
- `migrations/20261128_210000_add_line_import_device_heartbeat.sql`（新規）— `ALTER TABLE public.line_import_devices ADD COLUMN IF NOT EXISTS last_heartbeat_at TIMESTAMPTZ`（冪等）＋ `COMMENT ON COLUMN`
- `scripts/run_all_migrations.sh` — 末尾（既存の `run_sql` 列の末尾、集計行の直前）に `run_sql migrations/20261128_210000_add_line_import_device_heartbeat.sql` を追記

### 監視SSOT
- `monitoring/uptime-kuma-monitors.yml` — 既存の監視一覧（`register: true` の行が複数既存）に1行追記: `name: "LINE取込 端末の合図"`, `url: https://api.salesanchor.jp/api/health/line-import`, `interval: 300`, `register: true`
- `monitoring/scripts/register_kuma_monitors.py`（既存・変更なし） — この yml を読み、本番 Uptime Kuma に無ければ `register: true` の行だけ足す（`--apply` が無いと判定表のみ）。削除は行わない。実行自体は本 PR の範囲外（運用操作）

## 保護機構の裏取り
- `backend/app/middleware/rate_limit.py:38` / `backend/app/middleware/session_guard.py:44` — ともに `_SKIP_PATHS = ("/health", "/metrics", "/docs", "/openapi", "/static", "/api/health")`、`:87` / `:146` で `path.startswith(p)` 判定。`/api/health/line-import` は `/api/health` で始まるため、両ミドルウェアのスキップ対象に入る（実装・原本で確認済み）

## 既存テスト実測（私が実行・2026-11-29）
- `cd tools/termux-line-import && python3 -m pytest test_android_import.py -q` → 51 passed
- `cd backend && python3 -m pytest tests/test_line_import_devices.py tests/test_health_line_import.py -q` → 25 passed（カバレッジ60%の門で部分実行時は赤表示になるが、これは全体実行を前提にした門であり全体はCIで走る）
- `cd backend && python3 -m pytest tests/test_line_import_devices_pg.py -q --no-cov` → 6 skipped（手元に postgres が無いため。CI では走る）

## ADR調査
- 新規・既存改修いずれも対象ADRなし。詳細は docs/handoff/line-import-heartbeat/design.md の「対象ADR」に判定理由を記す。
