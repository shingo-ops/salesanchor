# Opus 審査記録: 電話秘書の受付を本番VPSに置く（段1）

審査日: 2026-11-29 / 対象 ADR: ADR-1094 / 設計: `docs/handoff/phone-secretary-vps/design.md` / 下調べ: `docs/handoff/phone-secretary-vps/recon.md`
判定: **APPROVE（条件つき）**。条件＝証明書が `/etc/letsencrypt/live/secretary.salesanchor.jp/` に実在することを確かめてからマージする（K7・K8）。

## 自分で測ったこと（報告をそのまま信じていない）

| 測ったこと | 結果 |
|---|---|
| DNS | `secretary.salesanchor.jp` → 49.212.137.46（HTTP は 301・HTTPS は証明書が無く未到達＝予定どおり） |
| 443 を受ける server の数 | 7（`grep -c "listen 443 ssl" nginx/nginx.conf`） |
| 421 の行 | 通常の `if ($is_case_api_sni) { return 421; }` が 6 本（45・87・416・845・903・981 行）＋ case-api 側の `= 0` 版 1 本。**6 ＝ 6 で一致**（非 case-api の 443 は 6 つ） |
| 試験 | `python -m pytest backend/tests/ops/test_phone_secretary.py backend/tests/ops/test_nginx_case_api_guard.py` で **22 passed**（自分で実行） |
| 受付の依存 | `backend/app/ops/phone_secretary/` の import は標準ライブラリと自分の兄弟モジュールだけ（`app.*` のほかのモジュールを読んでいない＝DB・redis に触る経路が無い） |
| deploy の probe | YAML を解釈した後のスクリプトを取り出して確認。`python -c` に渡る中身は字下げが落ちて正しい Python になる（`postgres:5432`・`redis:6379` に届いたら終了コード 1） |
| ADR-133 の参照 | `docs/adr/ADR-133-nginx-resolver-proxy-pass-variable.md` が実在。コメントの参照先は正しい |

## 見つけて直した欠陥（審査で止めた分）

1. **置き場の所有者がずれて、本番の初回起動で落ち続ける**（実装のまま入れると起きた）。
   容器は `appuser`（`backend/Dockerfile:28-31`）で動くのに、起動ステップは置き場を ssh の利用者の所有で作っていた。受付は起動時に `path.txt` を書くので、1文字も書けずに起動を繰り返す。
   直し方: 起動ステップで一度だけ root の使い捨て容器を起こして所有者を `appuser` に合わせ、`chmod 700` にする（`.github/workflows/deploy.yml`）。先例は名前付き volume を image 側の `chown` で合わせる ADR-1055 の考え方。
2. **落ちたときに理由が分からない**。置き場に書けないと Python の内部の記録がそのまま出るだけだった。
   直し方: 置き場の場所と「所有者を確かめてください」を1行で出して終了コード 1 で止める（`backend/app/ops/phone_secretary/server.py`）。実機で文面と終了コードを確認済み。再発を止める試験も足した（`backend/tests/ops/test_phone_secretary.py` の `test_unwritable_data_dir_fails_fast_with_a_readable_reason`）。

## 読んで妥当と判断した設計の選択

- 承認待ちをファイルに残さない（期限2分・再起動で消えても合言葉を入れ直すだけ）。鍵（`tokens.json`）とは保存の方針を分けたのは妥当。
- `device/result`・`device/approve` も `device/pull` と同じ端末の鍵で守る（仕様に明記していなかったが一貫していて良い）。
- 承認の判断は `hmac.compare_digest` で定数時間比較。承認の id は 16 バイトの乱数（当て推量で当たらない）。
- 既存の数え合わせの試験の期待値を 5 → 6 に直したのは、新しい入口を足したことの必然。守りは弱まっていない（「非 case-api の 443 は全部 421 の行を持つ」「421 の行を1本ずつ消すと必ず落ちる」の2つはそのまま残っている）。

## 残っている弱点（記録。本便では直さない）

- 合言葉を知っている相手が承認要求を連打すると、PO 自身の承認待ちが毎回 `expired` にされる（承認は同時に1件のため）。入口のレート制限（2r/s）と5回失敗の凍結で抑えるが、嫌がらせは成立する。
- 承認の画面に出す相手の名前（`client_name`）は相手が自分で名乗った値。端末の「許可」の画面では、名前だけでなく **scope と要求の時刻**も出して人が判断できるようにする（段4の実装条件）。
- `nginx -t` は手元の環境に nginx も docker も無く実行できていない。CI の `nginx-config-check.yml` で確認する（かっこの対応だけは手元で確認済み）。
- `bandit` は手元の Python 3.14 と bandit 1.8.3 の組み合わせで既存ファイルにも例外終了する（本便固有の問題ではない）。CI での確認に委ねる。
