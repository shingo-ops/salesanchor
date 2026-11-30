# recon: SECRETARY_HUMAN_WAIT が本番の起こし方に渡っていない

調査日: 2026-11-30 / 調査: Claude Opus 5（本番の MCP 経路を実測）
基準: `origin/main`（PR #5877 マージ後。本便の worktree 作成時点の HEAD）

## 本番での実測（一次情報）

設計担当（Claude Opus）が本番の受付（phone-secretary-mcp・secretary.salesanchor.jp）へ MCP 経由で
`tap_text`（画面のタップ・`requires_human` ではない道具）を呼んだところ、端末に仕事票が積まれる前に
受付が「人の許可を待つ時間（SECRETARY_HUMAN_WAIT）が未設定です。管理者に設定を依頼してください。」
を即時に返した（2026-11-30 15:32 実測）。この文言は受付のコード（下記）の `ERROR_HUMAN_WAIT_UNSET`
と一致する。

## 受付のコードは「未設定なら即エラー」設計（実装は意図どおり）

受付のコードは本便の時点で本体リポジトリにも残っている（削除予定の PR #5870 は未マージ）。
`backend/app/ops/phone_secretary/server.py` を読むと:

- `backend/app/ops/phone_secretary/server.py:103` で `SECRETARY_HUMAN_WAIT_ENV = "SECRETARY_HUMAN_WAIT"` を定義。
- `backend/app/ops/phone_secretary/server.py:124-127` のコメントと `ERROR_HUMAN_WAIT_UNSET` が、
  未設定時に返す文言そのもの（本番で実測した文言と一致）。既定値をコードに埋め込まない
  （PO の決まり「ハードコード禁止」）とコメントで明記している。
- `backend/app/ops/phone_secretary/server.py:489-500` の `_human_wait_seconds()` が
  `os.environ.get(SECRETARY_HUMAN_WAIT_ENV)` を**都度**読み、未設定・不正値・0以下なら `None` を返す。
- `backend/app/ops/phone_secretary/server.py:659-688` の `call_device_tool()` が、
  `requires_human` な道具のときだけ `_human_wait_seconds()` を呼び、`None` なら
  **仕事票を積まずに** `ERROR_HUMAN_WAIT_UNSET` を返す（686行目）。

→ 未設定時に既定値で動かしてしまわない作りは意図どおりで、直す対象ではない。

## 配備側（本体リポジトリ）のどこにも SECRETARY_HUMAN_WAIT を渡す場所が無い

- `docker-compose.phone-secretary.yml:25-29` の `environment:` は
  `SECRETARY_HOST` / `SECRETARY_PORT` / `SECRETARY_PUBLIC_BASE` / `SECRETARY_DATA_DIR` の4つだけ。
  `SECRETARY_HUMAN_WAIT` は無い。
- `.github/workflows/deploy.yml:785-811` の「Setup phone-secretary.env from secret (ADR-1094)」の
  段は `SECRETARY_DEVICE_TOKEN`・`SECRETARY_PREFIX` の2つしか書き込まない。
- `.github/workflows/deploy.yml:911-928` の「Setup phone-secretary passphrase from secret」の段も
  `SECRETARY_PASSPHRASE` だけで、`SECRETARY_HUMAN_WAIT` には触れない。
- `git grep -n SECRETARY_HUMAN_WAIT origin/main` の結果は、受付のコード
  （`backend/app/ops/phone_secretary/server.py`）・その試験（`backend/tests/ops/test_phone_secretary.py`）・
  端末アプリ（`tools/phone-secretary-app/`）・設計文書（`docs/handoff/phone-secretary-human-approval/design.md`
  等）だけで、**配備側（docker-compose・deploy.yml・env ファイルの書き出し）に渡す行は0件**。

→ 便Bの設計・実装は「値を環境変数から読む」側だけが入り、「その環境変数を本番にどう渡すか」が
抜けたまま本番化されていた。

## 試験での動作確認（コード側が正しいことの裏付け）

`backend/tests/ops/test_phone_secretary.py:1065` には `SECRETARY_HUMAN_WAIT` を明示的に設定した
試験がある（`_make_server(tmp_path, SECRETARY_HUMAN_WAIT="5")`）。同様に
`backend/tests/ops/test_phone_secretary.py:1121` の `="1"`、同ファイル1163行目・1218行目の
`="30"` も設定済みの場合の試験。`backend/tests/ops/test_phone_secretary.py:1267` の
`test_human_wait_unset_returns_clear_error_without_waiting` には**未設定のとき**の試験があり、
`backend/tests/ops/test_phone_secretary.py:1292` の
`assert "SECRETARY_HUMAN_WAIT" in result["content"][0]["text"]` が `ERROR_HUMAN_WAIT_UNSET`
の文言を検証している。つまり試験は「設定すれば動く・未設定ならガードする」の両方を確認しており、
コードの欠陥ではなく**配備の抜け**であることを裏付ける。

## 影響範囲（tap_text だけではない）

便Dで `requires_human` が立つ道具は `read_sms_full`（全文）・`send_sms`（送信）の2本
（`docs/handoff/phone-secretary-sms/design.md:20-21` の表に「必要」と記載）。
`tap_text` は本体リポジトリの設計文書には出てこない（Android 側の新規開発は PO 決定により
非公開リポジトリ GEN-RYU-System/phone-secretary で行っているため）が、上の本番実測のとおり
同じ `ERROR_HUMAN_WAIT_UNSET` を返しており、`call_device_tool()` の分岐が道具名に関わらず
共通であることから、`requires_human` が立つ道具は配備側に `SECRETARY_HUMAN_WAIT` が無い限り
本番で呼ぶたびに即エラーになる。

過去に「動いた」記録（端末の `cloud.jsonl` の08:43〜08:46）は、取りに行く間隔が5秒
（試験用の設定）で、本番の既定値25秒（`backend/app/ops/phone_secretary/server.py:90`
`PULL_WAIT = float(os.environ.get("SECRETARY_PULL_WAIT", "25"))`）とは異なる試験用の受付に
向けていたときのものであり、本番の受付に対する実測ではない。

## まとめ（直す範囲）

本便で直すのは「本体リポジトリの起こし方」だけ。`docker-compose.phone-secretary.yml` の
`environment:` に `SECRETARY_HUMAN_WAIT` を追加する。受付のコード（非公開リポジトリ側に正本が
移る `reception/server.py`。読み取りのみ・編集しない）は触らない。
