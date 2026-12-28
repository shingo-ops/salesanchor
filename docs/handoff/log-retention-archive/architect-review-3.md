# 設計審査（Architect・3 回目）— 記録の保管 90 日・伏せ字・暗号化した別保管

- 対象: `docs/handoff/log-retention-archive/design.md` 第 3 版（枝 release/log-retention-archive、439d9392e）
- 審査日: 2026-12-28（UTC）
- 変えたもの: この報告 1 本だけ。コード・設定は変えていない。

## 判定: REVISE（直してから再審査）

2 回目の 10 件は直っている。18 本の式は本番と同じ指定の Promtail 3.6.11 で起き、用意した漏れの形は全部伏せ、2 回目の普通の行は不変だった。
ただし、設計の文のまま実装すると次の 3 つが起きる。

1. 便1b の伏せ字が本番で効かない（作り直されない）。しかも確かめは全部通る。
2. promtail の段が失敗すると、後ろの段（DB の移行を含む）が飛ぶ。新しいアプリは切り替え済み。
3. 書き出し側（Python）と Promtail（Go）の結果が、日本語に続く鍵で違う。別保管に平文が残り、数える式も気づかない。

件数: 重大 3・中 6・軽 2

## 確かめた方法

| 道具 | 版 | 使い方 |
|---|---|---|
| `grafana/promtail` の入れ物 | 3.6.11 | R1〜R18 を設計の枠から機械で抜き出し、YAML の 1 重引用符で 4 係の設定を作る。`-config.expand-env=true -stdin -dry-run`。起動・`-check-syntax` も |
| Python の re | 3.13 | 同じ 18 本と C1〜C9 |
| Docker・Compose（このクラウドの中だけ） | 29.10.2・5.8.1 | external の置き場、`up -d` の作り直し、控えの引っ越し |
| リポジトリの作業の定義 | 439d9392e | `.github/workflows/deploy.yml` の段の順番と条件 |

値はすべて偽の値。本番には触れていない。

## (1) 2 回目の 10 件

| 指摘 | ○× | 確かめた内容 |
|---|---|---|
| 重大1 `\\` で起きない | ○ | `\x5c` の 18 本は 4 係とも終わりの番号 0。確かめ方の残りは中 1 |
| 重大2 先に作り直される | ○ | §1-3 で 570 行と 1366 行から外す形。新しい問題は重大 1・2 |
| 重大3 伏せ漏れ | ○ | 2 回目の残った形を含む偽の鍵 31 行が全部伏せられた |
| 重大4 数える式 | ○ | 伏せた後の行と普通の行で当たり 0。当たっても止めない形。残る取り逃しは中 6 |
| 重大5 普通の行が壊れる | ○ | sudo の `PWD=`、メール入りの URL など 13 行は不変。「変わってよい行」4 つは固定通り。別の形は中 2・中 3 |
| 中1 引っ越しの手順 | ○ | §1-3 の 1.〜8.。失敗の後の扱いは中 4 |
| 中2 値が無いと黙る | ○ | §1・便2b・K13 に `or absent(...)` |
| 軽1 表で式が切れる | ○ | 枠から 18 本・9 本を欠けなく抜き出せた |
| 軽2 7 日と 8 日 | ○ | 設計と ADR-1097 が「測るのは 8 日・戻すのは 7 日」でそろった |
| 軽3 205MB | ○ | バイトの数と、基準値が 80% 以上なら戻る条件（K5） |

## (2) 伏せる式 R1〜R18 の実行結果

| 確かめる点 | 結果 |
|---|---|
| 本番の指定で起きるか | ○ 4 係（docker・nginx_error・ssh_auth・containers の `output` の後）すべて |
| 漏れの形 31 行 | ○ 平文で残った行 0 |
| 普通の行 13 行 | ○ 不変 |
| 変わってよい行 4 行 | ○ `password: ***`・`cookie: ***`・`password: *** = Field(...)`・`?page_token=***` |
| 上の 48 行で Go と Python の差 | ○ 0 行（4 係とも） |
| 日本語・全角空白などを含む行で Go と Python の差 | × 下の表（重大 3） |

| 行 | Promtail | Python の re（指定なし） |
|---|---|---|
| `設定password=値` | 伏せる | **伏せない** |
| `変更token=値` | 伏せる | **伏せない** |
| `認証pwd=値` | 伏せる | **伏せない** |
| `password=値　残り`（全角空白・改行しない空白） | 行末まで伏せる | **残りが平文** |
| `Bearer　値`（全角空白） | 伏せない | 伏せる |

理由: RE2 の `\b`・`\s` は ASCII だけ、Python は Unicode。`re.ASCII` を付けると上の差は消えた（48 行の結果も変わらない）。残る差は `\x0b`（縦タブ）を含む行だけ。

## (3) 数える式 C1〜C9（Python）

| 確かめる点 | 結果 |
|---|---|
| 伏せた後の行・普通の行・変わってよい行に当たらないか | ○ 0 件 |
| Git のハッシュ・docker の番号・`SHA256:`・`index-AbC123.js` | ○ 0 件 |
| 伏せる前の漏れの形に当たるか | △ 31 行中、当たらないのは 4 行。うち Discord の 2 行は見本が短いためで、長さを本物に近くすると C3 が当たる。残り 2 形は中 6 |
| 日本語に続く鍵 | × `設定password=値` に当たらない。`re.ASCII` を付けると C1・C2 が当たる（重大 3） |

## (4) §1-3 の段の順番

| 試し | 結果 |
|---|---|
| `deploy.yml` の今の形 | 570 行は `set -e` の段「Deploy to VPS」の中。1366 行の戻しは `_rb_build` が true のときの全部起こし |
| 570・1366 から外す | ○ ほかに promtail を作り直す `up` は `.github/workflows` と `scripts/deploy` に見つからなかった |
| stop → `docker cp` → volume → 一時の入れ物で写す → start | ○ 成り立つ。写した行の数 2＝2、起こし直しで `running` |
| external の置き場が無いときの、ほかの係の `up` | ○ 起きる |
| 置き場が無いときの `docker compose run promtail` | × `external volume ... not found`（軽 1） |
| 設定ファイルだけ変えた後の `up -d --no-build --no-deps promtail` | × 作り直されない。起動時刻も同じ。入れ物の中は古い設定のまま（重大 1） |
| 4 つ目の係の式を壊した設定に `-stdin -dry-run` | × 終わりの番号 0 で通る。`-stdin` 無しと本当の起動は `could not compile regular expression` で終了（中 1） |

## (5) 指摘（重大）

| # | 指摘 | 根拠 | 直し方 |
|---|---|---|---|
| 重大 1 | **便1b の伏せ字が効かない。** §1-3 の 7. は `up -d` だけ。便1b は `promtail.yml` の中身だけを変えるので、Compose は作り直さない。2 回目以降の式の追加も同じ。8. の確かめ（running・再起動 0 回・行が届く）は古い入れ物のままで全部○になり、平文が送られ続ける。§1-3 の 5.「設定が変わったときだけ 7.〜8. が動く」には、変わったかを知る方法も書かれていない | (4) の実行結果。`docker-compose.exporters.yml:88`（1 本の差し込み）、`.github/workflows/deploy.yml:570`。[compose up の資料](https://docs.docker.com/reference/cli/docker/compose/up/) | 入れ物の中の `/etc/promtail/config.yml` とリポジトリの `promtail.yml` のハッシュを比べ、違えば `up -d --force-recreate --no-deps promtail`（nginx の段 661 行と同じ指定）。8. に「作り直した後の入れ物の中のハッシュが一致」と「起動時刻が新しい」を足す。K19 の試験に「設定だけ変えた場合」を足す |
| 重大 2 | **段の失敗が、アプリの反映を途中で止める。** 570 行の場所は「Deploy to VPS」の中。ここで失敗すると、`if: success()` の後ろの段（nginx の作り直し・`salesanchor_app` の役の用意・**DB の移行**・smoke など）が飛ぶ。backend の切替は前に済んでいるので、新しいコードが移行前の DB で動く。設計の失敗の条件（dry-run・60 秒後の再起動・prod2 の Loki への問い合わせ）は、アプリと関係ない理由でも起きる。prod2 が落ちているだけで本番の反映が壊れる | `.github/workflows/deploy.yml:309`（`set -e`）・`:603`・`:1108`・`:1170`・`:1225` | promtail の段は別の step にする。位置は移行・smoke・Finalize の後。`continue-on-error: true` を付け、最後に失敗を出す step を置く（nginx の段の `:600-603`・`:1443-1444` と同じ形）。これで作業の記録と通知は失敗になり、アプリの反映は止まらない。`command_timeout` もこの step に指定する |
| 重大 3 | **Python の伏せ直しと数える式が、日本語に続く鍵を取り逃す。** 便1b より前の行（2026-07-25 からの全部）は、伏せるのが書き出し側の Python だけ。`設定password=値` は平文のまま別保管に入り、C1 も当たらないので知らせも出ない。S3 と K18 が満たせない。K18 の見本に日本語の行が無ければ CI は通る | (2)・(3) の実行結果。[RE2 の書き方](https://github.com/google/re2/wiki/Syntax)、[Python re の re.ASCII](https://docs.python.org/3/library/re.html#re.ASCII) | §2-1・§2-2・§3 に「Python は `re.ASCII` を付けて式を組む（書き出し・数える道具・試験の全部）」と書く。K1・K2・K18・K20 の見本に、日本語が直前にある行と全角空白の行を足す。全角空白の後ろが Promtail で伏せられない形（`Bearer　値`）は、C の側に `\s` でなく明示の文字の組を使うか、§2-3 に書く |

## 指摘（中）

| # | 指摘 | 根拠 | 直し方 |
|---|---|---|---|
| 中 1 | §1-3 の 2. の dry-run は最初の係の段しか組まない。ほかの係の壊れは通り、作り直した後に再起動を繰り返して収集が全部止まる。8. で気づいても、前の設定に戻す手順が無い | (4) の実行結果。[configuration.md](https://github.com/grafana/loki/blob/v3.6.11/docs/sources/send-data/promtail/configuration.md)（`-dry-run` の指定） | 2. は「`-stdin` 無しの `-dry-run` を時間を区切って流し、誤りで終わらないこと」を足す（正しい設定は終わらないので、時間切れを合格にする）。8. が×なら、前の版の `promtail.yml`（`.deploy_prev_sha`）で作り直して戻す |
| 中 2 | R14 に語の切れ目が無く、`task-`・`disk-`・`risk-` に 20 文字以上が続く普通の語が壊れる。例: `task-celery-worker-heartbeat-check` → `ta***`。係の名前や作業の名前が消える。§2-1 の「これ以外が 1 文字でも変われば×」に反する | 3.6.11 の実行結果（3 例） | R14 の先頭に `\b` を付ける。見本に 3 例を足す |
| 中 3 | 「変わってよい行」に無い普通の行も変わる。`{"token": "missing"}`・`token="expired"`・`max_token=100`・`next_token=None`・`pwd: command not found`・`Authorization: token required`・`refresh: "true"`・`token: /var/lib/…`。`Cookie: missing from request …` は**行末まで全部**消える（許す一覧は「後ろの 1 語」） | 3.6.11 の実行結果 | §2-1 の「変わってよい行」にこの形を足して K2 で固定する（伏せ過ぎを選ぶなら）。R16 は行末まで消える点を明記するか、値に `=` があるときだけにする |
| 中 4 | 5. で写した後の確かめに失敗すると、置き場に壊れた／古い `positions.yaml` が残る。次の反映は 3. で「ある」と見て引っ越しを飛ばし、古い位置から読み直す。作業の打ち切り（時間切れ）では 6. が動かず、止めた promtail は `restart: unless-stopped` でも起きない | design.md §1-3 の 3.〜6. | 3. の判定は「今の promtail の入れ物が置き場を差し込んでいるか」にする（差し込んでいなければ毎回写し直す）。失敗の後始末は `trap ... EXIT` にする |
| 中 5 | 8. の「直近 2 分の行の数」は、60 秒待っても作り直す前の古い入れ物が送った行を含む。新しい入れ物が何も送れなくても○になる | design.md §1-3 の 8. | 数える開始を、新しい入れ物の起動時刻にする |
| 中 6 | 数える式が取り逃す形が残る。単独の `Bearer 値`（40 文字未満）と、URL のパスワードに `/` がある形。R は伏せるが、伏せ損ねたときに K4・K14 で見えない。K20「伏せる前に全部当たる」は、この 2 形を見本に入れると× | (3) の実行結果 | C2 の名前に単独の `bearer` を足し、C4 の区切りから `/` を外す形にする（誤りの当たりは見本で確かめる）。直さないなら §2-3 に「数えない形」と書く |

## 指摘（軽）

| # | 指摘 | 直し方 |
|---|---|---|
| 軽 1 | 2. の「新しい版の promtail の入れ物」を `docker compose run` で作ると、置き場ができる前の 1 回目は必ず失敗する | `docker run`（置き場を差し込まない）と書く |
| 軽 2 | 4. の「行の数が 0 より大きい」は、中身が空の控え（`positions:` の 1 行）でも通る。promtail の入れ物が無い場合（サーバーの作り直し）の道が無い | 「`/var/` で始まる行が 1 以上」にする。入れ物が無ければ空の置き場を作って 7. へ進む、と書く |

## 未確認

| 項目 | 理由 |
|---|---|
| 本番の実際の行での当たり・漏れ、日本語が鍵の直前に付く行がどれだけあるか | 本番の行は見ていない |
| prod1 の Docker・Compose の版、置き場の名前の重なり、控えの大きさ | 本番に触れていない |
| 段の台本そのもの（偽の docker の試験を含む） | まだ無い。順番の要の命令だけを手元で流した |
| `appleboy/ssh-action` の `command_timeout` の既定値 | 原文を読んでいない |
| LogQL で §4-1 の消す式が同じに当たるか | 流していない |
| prod2 の作業係、実際の削除、書き出し中の Loki のメモリ、age と開ける台本 | 1・2 回目と同じ（便0・K5・K10・K8） |

## 出典

- https://docs.docker.com/reference/cli/docker/compose/up/
- https://github.com/grafana/loki/blob/v3.6.11/docs/sources/send-data/promtail/configuration.md
- https://github.com/grafana/loki/blob/v3.6.11/clients/pkg/logentry/stages/replace.go
- https://github.com/google/re2/wiki/Syntax
- https://docs.python.org/3/library/re.html#re.ASCII
- `.github/workflows/deploy.yml:309`・`:570`・`:600-603`・`:661`・`:1108`・`:1170`・`:1366`・`:1443-1444`、`docker-compose.exporters.yml:85-108`、`monitoring/promtail/promtail.yml`
