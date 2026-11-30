# recon: SECRETARY_HUMAN_WAIT が本番の起こし方に渡っていない／受付が本体の完成品で起きていた

調査日: 2026-11-30（追記: 同日・#5870 マージ後の本番停止を受けて）
調査: Claude Opus 5（本番の MCP 経路の実測・本番停止の真因特定）/ 追記反映: 実装担当
基準: `origin/main`（追記時点で #5870・#5880 マージ後。`docker-compose.phone-secretary.yml` から
backend/app/ops/phone_secretary/server.py 等が削除済みのため、以下の旧コードへの引用は
削除前の内容として記録する）

## 本番での実測（一次情報）

設計担当（Claude Opus）が本番の受付（phone-secretary-mcp・secretary.salesanchor.jp）へ MCP 経由で
`tap_text`（画面のタップ・`requires_human` ではない道具）を呼んだところ、端末に仕事票が積まれる前に
受付が「人の許可を待つ時間（SECRETARY_HUMAN_WAIT）が未設定です。管理者に設定を依頼してください。」
を即時に返した（2026-11-30 15:32 実測）。この文言は受付のコード（下記）の `ERROR_HUMAN_WAIT_UNSET`
と一致する。

## 受付のコードは「未設定なら即エラー」設計（実装は意図どおり）

受付のコードは本便の調査時点（PR #5870 未マージ）で本体リポジトリにも残っていた。
backend/app/ops/phone_secretary/server.py（#5870 で削除済み。以下は削除前の内容。
削除前の全文は本便の最初のコミット `e8a731d97`（マージ前の origin/main）で確認できる）
を読むと:

- 同ファイルの107行目付近で `SECRETARY_HUMAN_WAIT_ENV = "SECRETARY_HUMAN_WAIT"` を定義。
- 同ファイルの124〜127行目付近のコメントと `ERROR_HUMAN_WAIT_UNSET` が、
  未設定時に返す文言そのもの（本番で実測した文言と一致）。既定値をコードに埋め込まない
  （PO の決まり「ハードコード禁止」）とコメントで明記している。
- 同ファイルの489〜500行目付近の `_human_wait_seconds()` が
  `os.environ.get(SECRETARY_HUMAN_WAIT_ENV)` を**都度**読み、未設定・不正値・0以下なら `None` を返す。
- 同ファイルの659〜688行目付近の `call_device_tool()` が、
  `requires_human` な道具のときだけ `_human_wait_seconds()` を呼び、`None` なら
  **仕事票を積まずに** `ERROR_HUMAN_WAIT_UNSET` を返す（686行目付近）。

→ 未設定時に既定値で動かしてしまわない作りは意図どおりで、直す対象ではない。

## 配備側（本体リポジトリ）のどこにも SECRETARY_HUMAN_WAIT を渡す場所が無い

- `docker-compose.phone-secretary.yml:48-52`（本便で直す前の状態）の `environment:` は
  `SECRETARY_HOST` / `SECRETARY_PORT` / `SECRETARY_PUBLIC_BASE` / `SECRETARY_DATA_DIR` の4つだけ。
  `SECRETARY_HUMAN_WAIT` は無い。
- `.github/workflows/deploy.yml:785-811` の「Setup phone-secretary.env from secret (ADR-1094)」の
  段は `SECRETARY_DEVICE_TOKEN`・`SECRETARY_PREFIX` の2つしか書き込まない。
- `.github/workflows/deploy.yml:921-938` の「Setup phone-secretary passphrase from secret」の段も
  `SECRETARY_PASSPHRASE` だけで、`SECRETARY_HUMAN_WAIT` には触れない。
- `git grep -n SECRETARY_HUMAN_WAIT origin/main` の結果は、受付のコード
  （backend/app/ops/phone_secretary/server.py）・その試験（backend/tests/ops/test_phone_secretary.py）・
  端末アプリ（`tools/phone-secretary-app/`）・設計文書（`docs/handoff/phone-secretary-human-approval/design.md`
  等）だけで、**配備側（docker-compose・deploy.yml・env ファイルの書き出し）に渡す行は0件**。

→ 便Bの設計・実装は「値を環境変数から読む」側だけが入り、「その環境変数を本番にどう渡すか」が
抜けたまま本番化されていた。

## 試験での動作確認（コード側が正しいことの裏付け）

調査時点の backend/tests/ops/test_phone_secretary.py（#5870 で削除済み。試験そのものの
正本は組織の非公開リポジトリに移った）の1065行目付近には `SECRETARY_HUMAN_WAIT` を明示的に
設定した試験があった（`_make_server(tmp_path, SECRETARY_HUMAN_WAIT="5")`）。同様に1121行目の
`="1"`、1163行目・1218行目の `="30"` も設定済みの場合の試験。1267行目の
`test_human_wait_unset_returns_clear_error_without_waiting` には**未設定のとき**の試験があり、
1292行目の `assert "SECRETARY_HUMAN_WAIT" in result["content"][0]["text"]` が
`ERROR_HUMAN_WAIT_UNSET` の文言を検証していた。つまり試験は「設定すれば動く・未設定なら
ガードする」の両方を確認しており、コードの欠陥ではなく**配備の抜け**であることを裏付ける。

## 影響範囲（tap_text だけではない）

便Dで `requires_human` が立つ道具は `read_sms_full`（全文）・`send_sms`（送信）の2本
（`docs/handoff/phone-secretary-sms/design.md:20-21` の表に「必要」と記載）。
`tap_text` は本体リポジトリの設計文書には出てこない（Android 側の新規開発は PO 決定により
非公開リポジトリ GEN-RYU-System/phone-secretary で行っているため）が、上の本番実測のとおり
同じ `ERROR_HUMAN_WAIT_UNSET` を返しており、`call_device_tool()` の分岐が道具名に関わらず
共通であることから、`requires_human` が立つ道具は配備側に `SECRETARY_HUMAN_WAIT` が無い限り
本番で呼ぶたびに即エラーになる。

過去に「動いた」記録（端末の `cloud.jsonl` の08:43〜08:46）は、取りに行く間隔が5秒
（試験用の設定）で、本番の既定値25秒（調査時点の backend/app/ops/phone_secretary/server.py
の90行目付近 `PULL_WAIT = float(os.environ.get("SECRETARY_PULL_WAIT", "25"))`）とは異なる
試験用の受付に向けていたときのものであり、本番の受付に対する実測ではない。

## 追記（2026-11-30）: #5870 マージ後の配備で本番の受付が落ちた真因

PR #5870（電話秘書を本体から削除）が `cbed53e91`（PR #5880 経由で `origin/main` へマージ、
マージコミット `94a682fa1`）としてマージされた直後の配備（run `46373909804`・job
`141698467169`）で、**本番の受付（phone-secretary-mcp）が落ちた**。設計担当（Claude Opus）が
実物のコードと配備ログの時刻で真因を特定し、実装担当が下記を一次情報として裏取りした。

### 真因: `docker-compose.phone-secretary.yml` の `image:` 行が一度も直っていなかった

- `git show origin/main:docker-compose.phone-secretary.yml | grep -n image` の結果（本便の
  マージ前時点）は次の2行のみ:
  `7:# 居場所は GitHub の変数 PHONE_SECRETARY_IMAGE で渡す（deploy.yml）。`
  `27:    image: ${BACKEND_IMAGE:-astro-webapp-backend}`
  → `PHONE_SECRETARY_IMAGE` はコメントに書かれているだけで、実際に容器を起こす
  `image:` 行は今も `BACKEND_IMAGE`（本体 backend の完成品）を見ている。
- `.github/workflows/deploy.yml` の「Start phone-secretary-mcp (ADR-1094)」段
  （調査時点で849〜909行目付近）を読むと、`_ps_own`／`_ps_img`（= `PHONE_SECRETARY_IMAGE`）は
  `docker image inspect` での確認・`docker run` での probe・データ置き場の所有者直し
  （chown）にしか使われておらず、実際に容器を起こす
  `docker compose -p astro-webapp-phonesecretary -f docker-compose.phone-secretary.yml up -d --force-recreate --no-build`
  の呼び出しには `_ps_img` を渡す引数・環境変数の上書きが一切無い。compose は自分の
  `image:` 行（＝`BACKEND_IMAGE`）を使って容器を起こす。
- 第3段（#5870）で `backend/app/ops/phone_secretary/` を本体から削除したため、
  `BACKEND_IMAGE` の完成品には起動コマンド `python -m app.ops.phone_secretary.server`
  が無く、容器は起動直後に落ちる。`restart: unless-stopped` により再起動を繰り返す。

### 配備ログ（run 46373909804・job 141698467169）の実測

- `07:34:05.8256007Z` 受付は専用の完成品で起こします:
  `ghcr.io/gen-ryu-system/phone-secretary-reception@sha256:9f9bc9669a1f6a5e512cc5326b8fa3696a62f2f07f4a84d3764759c21252e59a`
  （この echo は `_ps_img` が「手元に在る」ことの確認でしかなく、起こした容器の中身を
  示していない＝今回の誤認の直接原因）
- `07:34:07.1346292Z` ` Container phone-secretary-mcp Recreate` / `07:34:07.4123362Z`
  ` Container phone-secretary-mcp Recreated`（compose up がここで実行され、
  `BACKEND_IMAGE` の完成品で容器が起きた）
- 2秒後の `07:34:09.6194676Z`（「Setup phone-secretary passphrase from secret」段）
  `Error response from daemon: Container 8eb7bd88a59e058e8ff5a1ca0d7f9e83984ea851c0dddf4914485422ce906efb is restarting, wait until the container is running`
  → 容器が **起動直後から再起動を繰り返していた**ことの直接証拠。続く
  `07:34:09.6233795Z` `##[warning]合言葉を設定できませんでした（受付は動いていますが
  認可画面は拒否のままです）` という警告文言は「受付は動いています」と書くが、実際には
  クラッシュループ中だった（警告文言自体も実態とずれていた）。

### 外からの実測（実装担当・2026-11-30T07:45:51Z）

```
curl -s -o /dev/null -w "status=%{http_code}\n" https://secretary.salesanchor.jp/
→ status=503
curl -s -o /dev/null -w "status=%{http_code}\n" https://secretary.salesanchor.jp/nonexistent-path-xyz
→ status=503
```
正しい経路（401）・でたらめな経路（404）のどちらでもなく、両方503。受付が1つも
応答していないことと一致する。

### 第2段の「専用の完成品で動いている」という過去の確認は誤りだった

PR #5870 の recon（`docs/handoff/phone-secretary-remove-from-main/recon.md`）③の
「配備のログに『受付は専用の完成品で起こします: ...』が出た」という確認は、上の
echo の文面だけを読んだものであり、起きた容器の中身（image）を確認していなかった。
`docker compose up` が `image:` 行を使う以上、**本当に専用の完成品で受付が動いたことは
一度も無かった**。

## まとめ（直す範囲）

本便で直すのは「本体リポジトリの起こし方」だけ。`docker-compose.phone-secretary.yml` の
`environment:` に `SECRETARY_HUMAN_WAIT` を追加する。追記（本番停止の直し）で
`image:` 行を `${PHONE_SECRETARY_IMAGE:?...}` に変え、`.github/workflows/deploy.yml` に
起きた容器の完成品を確かめる echo を足す。受付のコード（非公開リポジトリ側に正本が
移る reception/server.py。読み取りのみ・編集しない）は触らない。

## 実測で 60 → 45 に下げた（2026-11-30 夜）

調査: Claude Opus 5（本番の MCP 経路の実測）/ 反映: 実装担当

#5881 で配備した `SECRETARY_HUMAN_WAIT: "60"` について、2026-11-30 夜に本番経路で
設計担当（Claude Opus）が L3（脳側が先に諦めないこと）を実測した（一次情報）。

- **1回目**: `tap_text`（承認が要る対象）を呼ぶ→端末が通知を出した（端末の記録
  `19:27:38 tool_approval tap_text`）→誰も押さなかった→**AI 側には受付の正直な答え
  「人が許可しませんでした」ではなく、通信の時間切れ（The operation timed out）が
  返った**。端末の記録に `result tap_text` は無く、タップは実行されていない
  （画面も変わっていない）。
- **2回目（時刻を測った）**: 呼び出し開始 **19:29:49** →端末が受け取って通知
  **19:29:54**（4〜5秒で届く）→誰も押さない→返ってきたのは再び**通信の時間切れ**で、
  戻ってきた時刻は **19:30:59 より前**。受付が60秒で返すはずの正直な答えは
  **2回とも間に合っていない**。

**結論（測れたこと）**: 脳（Claude のコネクタ）が1回の呼び出しを待てる時間は60秒より
短い。受付の60秒はその我慢より長いため、人が押さなかったときにAIが受け取るのは
「人が許可しませんでした」ではなく意味の分からない時間切れになる。45秒なら受付の答えが
先に返るので、AIは正直な理由を受け取れる。人の持ち時間も、通知が4〜5秒で届くので
約40秒残る（端末の待ち受けの作りにより、最悪で25秒遅れて届く場合は約20秒）。

**副作用の確認**: 承認の期限の正本はこの値1か所で、受付が仕事票に残り秒数を入れて
端末に渡す。だから45に下げると端末側の承認画面の期限も45秒になり、「AIが諦めた後に
人が押して実行される」ずれは起きない（ずれを作らないために正本を1つにしてある）。

60は#5881時点で「脳側の通信の待ちに収まる見込み」という未実測の見積もりで決めた値
だったが、今回の実測でその見込みは外れていたと判明した。直しは別便
（`docs/handoff/phone-secretary-human-wait/design.md` の「実測で 60 → 45 に下げた」節）で
`docker-compose.phone-secretary.yml` の `SECRETARY_HUMAN_WAIT` を `"45"` に変更する。
値の置き場は変えない（正本はこの1か所のまま）。受付のコード（非公開リポジトリ側）・
端末アプリは触らない。
