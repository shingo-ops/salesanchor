# 設計: 電話秘書の受付を本番VPSに置き、端末は取りに行く向きだけにする

対象 ADR: ADR-1094（`docs/adr/ADR-1094-phone-secretary-vps-reception.md`）
下調べ: `docs/handoff/phone-secretary-vps/recon.md`
起案日: 2026-11-29 / 決定者: Shingo（PO）

## 1. 何を作るか

ChatGPT のカスタム MCP が叩く「受付」を、端末内 Termux の使い捨てトンネルから、本番 VPS の容器 `phone-secretary-mcp` と固定の住所 `secretary.salesanchor.jp` に移す。

- 受付のコード: `backend/app/ops/phone_secretary/`（標準ライブラリだけ・`app.*` の他モジュールを import しない）
- 容器: `docker-compose.phone-secretary.yml`（本体と同じ完成品を別コマンドで起こす。先例は `docker-compose.ai-reader-http.yml:1-59`）
- 入口: `nginx/nginx.conf` に vhost 2つ（80 と 443）とレート制限ゾーン1行を足す
- 起動: `.github/workflows/deploy.yml` に起動ステップ1つ（データベース・redis に届かない検査込み）

## 2. 向きを逆にする（設計の芯）

VPS からは端末に届かない。端末に外から入る口を作らないことが本機能の価値なので、**通信は端末から外へ出る向きだけ**にする。

- 道具の呼び出しは受付で「仕事票」にして行列に積む。
- 端末は `device/pull`（最大25秒待つ）で取りに来て、`device/result` で答えを返す。
- 端末が取りに来ていない（最後の `pull` から60秒超）なら、道具は待たずに「端末が取りに来ていません」と答える。
- 端末の認証は ChatGPT 向けの OAuth とは別系統の専用の鍵（`SECRETARY_DEVICE_TOKEN`）。

## 3. 二段構えの承認（PO 決定）

固定の住所は証明書の公開記録から必ず見つかる。合言葉だけでは漏れた時点で終わるため、**人が端末のボタンを押す**一手を最後に挟む。

1. 合言葉が合っても鍵（authorization code）は出さず、承認待ちを作って同じ行列で端末に流す。
2. 端末で「許可」が押されたときに初めて code を発行して戻す。
3. 拒否・2分の期限切れは `access_denied`。承認待ちは同時に1件だけ。
4. 合言葉の5回失敗で凍結は今のまま維持する。

## 4. 受け入れ基準

| 基準 | 検証方法 |
|---|---|
| K1: 受付の容器から postgres:5432 と redis:6379 に届かない | デプロイの起動ステップが完成品を使い捨てで起こして接続を試し、届いたら warning（`.github/workflows/deploy.yml:753-757` と同じ考え方） |
| K2: 容器が止まっていても nginx は起動し、入口は 503 を返す | 上流を変数で送る書き方（`nginx/nginx.conf:640-668` を踏襲）＋ CI の `nginx -t`（`.github/workflows/nginx-config-check.yml:69-79`） |
| K3: 443 を受ける入口の数 ＝ return 421 の行の数 | CI の数え合わせ（`.github/workflows/nginx-config-check.yml:42-43`）。手元でも grep で同じ数を数える |
| K4: 端末が取りに来ていないとき、道具は待たずに日本語で理由を答える | pytest（受付を一時ポートで起こし、pull 無しで道具を呼んで即時応答と文面を確認） |
| K5: 合言葉が合っても、端末で許可が押されるまで code が出ない | pytest（authorize に合言葉を出し、status が pending のままで code が無いことを確認。allow 後に code が出ることも確認） |
| K6: 拒否と期限切れは access_denied になる | pytest（deny と期限切れの2経路で redirect の error を確認） |
| K7: 端末の鍵が違う pull は 401、鍵が未設定なら 503 | pytest（鍵を変えた要求と未設定での起動の2通り） |
| K8: 証明書が存在することを、入口の設定を反映する前に確認する | PO が VPS で certbot を実行し `Successfully received certificate` を確認 → 反映の PR をマージ（順番を守る。根拠は `nginx/nginx.conf:689-692`） |
| K9: 受付が外に出す住所が固定の住所になっている | 受付の `.well-known/oauth-authorization-server` の issuer が `https://secretary.salesanchor.jp` であることを外から確認 |

## 5. 段取り

| 段 | 内容 | 誰が | 状態 |
|---|---|---|---|
| 0 | DNS の A レコード追加 | PO | 完了（2026-11-29・解決を現物で確認） |
| 1 | 受付のコード・容器・取りに行く経路・二段構え・試験 | Claude | 本便 |
| 2 | 証明書の一度きり取得 | PO | 未 |
| 3 | 入口と起動ステップを本番に反映 | Claude | 段2のあと |
| 4 | 端末アプリに「取りに行く」と「許可」を実装 | Claude | 未 |
| 5 | ChatGPT を固定の住所で登録し直す | PO | 段4のあと |
| 6 | Termux の受付とトンネルを撤去 | Claude | 段5のあと |

## 6. 外部・過去事例の参照と我々への応用

- **我々の過去事例（ADR-1042 の読み取り窓口）**: 本体と同じ完成品を別コマンドで起こし、`ports` を公開せず nginx からだけ届かせ、容器が落ちていても nginx が起動するよう上流を変数で送る（`docker-compose.ai-reader-http.yml:1-59`・`nginx/nginx.conf:640-668`）。本便はこの形をそのまま踏襲し、新しいビルドと配布の仕組みを増やさない。
- **我々の過去事例（ADR-1056 の秘書容器）**: データを持たない容器は frontnet だけに入れ、「データベースと redis に届いたら不合格」をデプロイのたびに機械で測る（`.github/workflows/deploy.yml:753-757`）。本便も同じ検査を python 版で持つ。
- **我々の過去事例（ADR-069 の monitor）**: 新しいサブドメインは「DNS 追加 → certbot で一度きり取得 → 入口の反映」の順。順番を崩すと nginx が起動せず入口が全部止まる（`nginx/nginx.conf:689-692`）。本便は PO の作業を段2に切り出してこの順を守る。
- **外部事例（ChatGPT のカスタム MCP の要件）**: 公開 HTTPS が必須で、認証は OAuth か認証なし（bearer token 単体は未対応）。接続できた表示と実際に道具が呼べることは別で、判定はサーバー側の `tools/call` の記録でしか確かめられない（2026-11-28 に実測。登録直後は `initialize` と `tools/list` だけで呼び出しは0件だった）。本便でも合否は受付の記録で測る。
- **外部事例（固定の住所は隠せない）**: 公開 HTTPS の証明書は Certificate Transparency に載るため、住所は必ず発見される。2026-11-27 に使い捨てトンネルを開けた直後30秒で外部からの探査が来て認証で弾いた実績がある。だから「見つからないこと」には頼らず、二段構えを足す。

## 7. 維持の仕組み

守り手: `.github/workflows/nginx-config-check.yml`（入口の数え合わせ・`nginx -t`・421 の守りの実機試験）、`.github/workflows/deploy.yml` の起動ステップ（データベース・redis への不達を毎デプロイ測る）、本便で足す pytest（取りに行く経路・二段構え・端末の鍵の4観点）。

人手で守る部分と理由:
- 証明書の初回取得（段2）と ChatGPT の登録（段5）は VPS と ChatGPT の画面の操作で、CI からは行えない。どちらも一度きりで、失敗しても本番サイトには影響しない（証明書が無い間は入口を反映しない）。
- 二段構えの「許可を押す」は人の動作そのものなので、機械では代行しない。試験では端末の代わりに `device/approve` を叩いて経路だけを確かめる。

## 8. やり残し（本便では扱わない）

- 端末アプリ側の「取りに行く」と「許可」の実装（段4）
- 記録（通話の相手の番号を含む）の保存期間の方針
- 端末が長時間取りに来ないときの外部監視への連絡（LINE取込の葉書方式と同じ考え方を流用できる見込み）
