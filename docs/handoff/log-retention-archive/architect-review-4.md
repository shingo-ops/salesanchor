# 設計審査（Architect・4 回目）— 記録の保管 90 日・伏せ字・暗号化した別保管

- 対象: `docs/handoff/log-retention-archive/design.md` 第 4 版（枝 release/log-retention-archive、14ce4492c）
- 審査日: 2026-12-28（UTC）
- 変えたもの: この報告 1 本だけ。コード・設定は変えていない。

## 判定: REVISE（直してから再審査）

伏せる式 18 本と数える式 9 本はほぼ設計どおりに動く。問題は §1-3 の反映の段にある。設計の文のまま実装すると、次が起きる。

1. 新しい設定の確かめが毎回失敗し、promtail が一度も反映されない（実物で確認）。
2. 止まっている promtail を「無い」と見て作り直し、記録を最初から読み直す（実物で確認）。
3. 失敗時の戻しが、読み直しを起こすか、伏せ字を外す（読み直しは実物で確認）。
4. promtail の段が失敗すると `/design/` の緊急遮断が動く（作業の定義で確認）。

件数: 重大 4・中 5・軽 3

## 確かめた方法

| 道具 | 版 | 使い方 |
|---|---|---|
| `grafana/promtail` の入れ物 | 3.6.11 | R1〜R18 を設計の枠から機械で抜き出し、係ごとの設定を作る。`-config.expand-env=true -stdin`。`-dry-run` と、手元の受け口に実際に送らせる形の両方 |
| Python の re | クラウドの Python 3 | §2-1 の決まり（`re.ASCII` と `\s` の置き換え）を当てた 18 本と C1〜C9 |
| Docker・Compose（このクラウドの中だけ） | 29.10.2・5.8.1 | `-dry-run` の終了番号、`ps -q`、控えの引っ越し、作り直し、戻し |
| bash | クラウドの bash | `trap ... EXIT` と信号 |
| リポジトリの作業の定義 | 14ce4492c | `.github/workflows/deploy.yml` の段の順番と条件 |

値はすべて偽の値。本番には触れていない。

## (1) 3 回目の 11 件が §10 のとおり直っているか

| 指摘 | ○× | 確かめた内容 |
|---|---|---|
| 重大1 設定だけの変更で作り直さない | ○ | `up -d` は同じ入れ物のまま、`--force-recreate` で作り直った。入れ物の像に `sha256sum` がある |
| 重大2 段の失敗で移行などが飛ぶ | ○ | Finalize の後の別の段なので移行は飛ばない。別の副作用は重大 4 |
| 重大3 Python が日本語の後ろを見落とす | ○ | (2) のとおり。日本語・全角空白・NBSP・`\x0b` で違い 0 |
| 中1 `-stdin` 無しの確かめ | × | 考え方は正しい（壊れた 4 つ目の係は番号 1）。ただし設計の `docker run` では正しい設定も番号 1（重大 1） |
| 中2 R14 が `task-…` を壊す | ○ | `task-`・`disk-`・`risk-`（日本語・`_` の直後を含む）は不変 |
| 中3 変わってよい行 | ○ | 列挙の 12 形が設計どおりに変わった |
| 中4 壊れた控え・打ち切り | ○ | 取り付けで判定・上書き・`trap`。信号 TERM・HUP・INT・PIPE で `trap` が動いた。打ち切り時に信号が届くかは中 5 |
| 中5 古い入れ物の行が混じる | ○ | 起きた時刻から数える形 |
| 中6 短い `Bearer`・`/` 入りのパスワード | ○ | C2 に `bearer`、C4 の区切りから `/` が外れている |
| 軽1 `docker compose run` | ○ | `docker run --rm` になった |
| 軽2 写しの確かめ・入れ物が無いとき | × | 控えの行は字下げがあり `/var/` で「始まらない」（中 1）。`ps -q` は止まった入れ物を返さない（重大 2） |

## (2) R1〜R18: Promtail 3.6.11 と Python の比べ

見本は 20,112 行（偽の鍵・普通の行・変わってよい行・部品を混ぜた乱数の行 20,000）。係ごとに本物の Promtail に送らせ、受け口で受けた中身と Python の結果を 1 文字ずつ比べた。

| 係 | 違う行 | うち長い s（U+017F）・ケルビン記号（U+212A）を含まない行 |
|---|---|---|
| docker | 8 | 0 |
| nginx_error | 8 | 0 |
| ssh_auth | 8 | 0 |
| containers（`output` の後） | 8 | 0 |

| 確かめた形 | 結果 |
|---|---|
| 日本語のすぐ後ろの名前、全角空白、NBSP、`\x0b` | 一致 |
| `task-`・`disk-`・`risk-` | 一致・不変 |
| 長い s・ケルビン記号 | 違う。Go は伏せ、Python は残す（軽 1） |
| `-dry-run` の画面の出力で比べた場合 | 縦タブがタブに変わり、行頭・行末の空白が消える（中 3） |

## (3) C1〜C9（Python）

| 確かめた点 | 結果 |
|---|---|
| 伏せる前の偽の鍵 71 行 | 当たらない 10 行。内訳は長い s・ケルビン 7、`é_password=` 1（Go も伏せない）、見本が短い 2（`%2F` の Discord、短い JWT） |
| 伏せた後に当たる行 | 4 行。全角空白・NBSP の後ろの札 3 と、ケルビン記号 1 |
| 変わってよい行を伏せた後（12 形） | 当たり 0 |
| 普通の行 29 形 | 当たり 1（`risk-assessment-pipeline-abcdefghijklmnop` が C3） |
| 追加の普通の行 | C3・C4・C5 の誤りの当たりあり（軽 2） |

## (4) §1-3 の段

| 試し | 結果 |
|---|---|
| `-stdin` 無し `-dry-run`、`PROMTAIL_LOKI_URL` 無し（設計の形） | 番号 1、`client needs target URL` |
| 同、URL あり・正しい設定 | 番号 124（20 秒）。入れ物は残らない |
| 同、URL あり・4 つ目の係が壊れた式 | 番号 1 |
| 同、控えの置き場が無い新しい設定 | 番号 124 |
| 設定だけ変えて `up -d --no-build --no-deps` | 作り直されない |
| 同、`--force-recreate` | 作り直される |
| 止めた入れ物の `docker compose ps -q` / `ps -aq` | 0 件 / 1 件 |
| stop → `docker cp` → volume → 写し → 作り直し | 成り立つ。続きの位置（Offset 292）から読んだ |
| その後、前の設定（`/tmp`）に戻して作り直し | Offset 0 から読み直した |
| `set -euo pipefail` と `trap ... EXIT` に TERM・HUP・INT・PIPE | 4 つとも `trap` が動いた |
| Finalize の後の段の `if` 条件 | `always() && steps.deploy_vps.outcome == 'success'` は意図どおり。失敗の段の置き場は重大 4 |

## (5) 指摘（重大）

| # | 指摘 | 根拠 | 直し方 |
|---|---|---|---|
| 重大 1 | **確かめ (a)(b) が必ず失敗する。** §1-3 の 5. の 3. は `docker run --rm` に `-config.file` と `-config.expand-env=true` だけを指定する。`PROMTAIL_LOKI_URL` は compose の定義にしか無いので、URL が空になる。正しい設定でも止まり、便1a が一度も反映されない。K19 の偽の docker の試験では見つからない | (4) の 1 行目。`docker-compose.exporters.yml`（`environment`）、`monitoring/promtail/promtail.yml`（`clients`） | `docker run` に `-e PROMTAIL_LOKI_URL=http://127.0.0.1:1/x`（送らない偽の値）を付けると書く。K19 に、本物の promtail の像で (a)(b) を流す CI の試験を足す |
| 重大 2 | **止まっている promtail を「入れ物が無い」と見る。** 4. の `docker compose ps -q promtail` は止まった入れ物を返さない。前の回の打ち切りなどで止まっていると、引っ越しを飛ばして作り直し、`/tmp` の控えを捨てて全部読み直す（審査 2 回目 重大2 と同じ害） | (4) の `ps -q` 0 件 | `ps -aq` にする。見つかれば状態に関係なく 5.・6. へ進む（`docker cp` は止まった入れ物でも使える）。K19 に「止まっている入れ物」の場合を足す |
| 重大 3 | **10. の戻しが害を起こす。** (ア) 便1a の前の設定は控えが `/tmp`。戻して作り直すと全部読み直す。§8 の「便1a は Revert しない」と矛盾する。(イ) 便1b の前の設定は伏せ字が無い。9. の条件に「Loki に行が届く」が入るので、prod2 や逆トンネルが止まっているだけで伏せ字を外し、戻った後に平文が送られる。(ウ) `set -euo pipefail` なので、Loki への問い合わせ自体が失敗すると 10. に届かず終わる形にもなる（実装次第で動きが変わる） | (4) の Offset 0。design.md §1-3 の 5. の 9.・10.、§8 | 戻すのは「入れ物が起きない・再起動を繰り返す」ときだけにする。Loki に届かないときは戻さず、失敗の表示だけにする。控えの場所が違う版へは戻さない（戻す設定の `positions.filename` は置き場のままにする）。問い合わせの失敗の扱いを文で決め、K19 に足す |
| 重大 4 | **promtail の段の失敗が、`/design/` の緊急遮断を動かす。** 「Fail if promtail apply failed」は Verify の前で `exit 1` する。後ろの「Emergency block /design/ on smoke FAIL」と「Deployment Failure Notification」は `if: failure()` なので動き、`/design/` の htpasswd を消して nginx を作り直す。Verify と記録の段（`if: success()`）は飛ぶ。prod2 が止まっているだけで起きる | `.github/workflows/deploy.yml:1449-1450`・`:1685-1687`・`:1734-1735` | 失敗の段は job の**一番最後**（`failure()` の段より後）に置くか、別の job にする。K19 の YAML の試験に、この順番を足す。今ある nginx の失敗の段も同じ置き方だが、本件の範囲外として直さない |

## 指摘（中）

| # | 指摘 | 根拠 | 直し方 |
|---|---|---|---|
| 中 1 | 6. の「`/var/` で始まる行が 1 行以上」は、実物の控えでは 0 行。行は `  /var/log/a.log: "292"` と字下げがある。文のとおり `^/var/` と書くと引っ越しが毎回失敗する | (4) の控えの中身 | `^[[:space:]]*/var/` と書く。試験の見本は字下げのある実物の形にする |
| 中 2 | 3. (a) の「出力が 1 行」は成り立たない。`-stdin -dry-run` の標準出力には、client の設定の 15 行が先に出る | 実行結果（1 行入力で 16 行） | 「`{` を含むタブ区切りの出力の行が 1 行」と書く。画面の出力は作業の記録に出さない（偽の鍵でも形をそろえる） |
| 中 3 | K1・K18 の試験を `-dry-run` の画面の出力で比べると、設計が求める `\x0b` の行で必ず×になる（タブに変わる）。行頭の空白も消える | (2) の実行結果（`a\x0bb` が `a` タブ `b`） | 試験は、手元の受け口か使い捨ての Loki に送らせて中身を比べる、と書く。`-stdin` はこのまま使える。係にラベルの段があると順番が入れ替わるので、時刻で並べて比べる |
| 中 4 | 戻り先を `.deploy_prev_sha` にすると、同じ反映をやり直した回は、戻り先が今回と同じ版になり戻らない。前の回が失敗した版を指すこともある | `.github/workflows/deploy.yml` の Step 0（`git rev-parse HEAD`） | nginx の段と同じく、確かめに通った設定を `.deploy_promtail_good.yml` に控え、そこへ戻す |
| 中 5 | `command_timeout` で打ち切られたとき、サーバー側の台本に信号が届くかは確かめられていない。届かないと、5. の 2. の「打ち切りでも `trap`」は保証にならない | `trap` は信号が届けば動く（(4)）。`appleboy/ssh-action` の動きは未確認 | 段の呼び方を `timeout 8m bash monitoring/scripts/promtail_apply.sh`（`command_timeout: 10m` より短い）にする |

## 指摘（軽）

| # | 指摘 | 直し方 |
|---|---|---|
| 軽 1 | `paſſword=…` などの長い s・ケルビン記号は、Go の `(?i)` は s・k と同じに扱い、Python の `re.ASCII` は扱わない。別保管にだけ平文が残り、数える式も当たらない。実際の記録に出る可能性は低い | rx.py で、当てる前の写しの U+017F を `s`、U+212A を `k` に置き換え、位置はそのまま元の行に当てる（1 文字対 1 文字） |
| 軽 2 | 普通の行に数える式が当たる: 40 文字以上の名前（C3）、`?sort_key=…`・`?keyword=…`（C5）、`ホスト:番号/…@…` の URL（C4）。K20 の「普通の行は 0 件」と K4 に響く | §2-3 か許可一覧に書き、K20 の見本の扱いを決める |
| 軽 3 | `token:`・`Authorization:` の後ろが全角空白の形も、Go は伏せない（C2・C3 は当たる）。§2-3 は `Bearer` だけを書いている | §2-3 に足す |

## 未確認

| 項目 | 理由 |
|---|---|
| 本番の実際の行での当たり・漏れ | 本番の行は見ていない |
| prod1 の Docker・Compose の版、控えの大きさ、置き場の名前の重なり | 本番に触れていない |
| `appleboy/ssh-action` の打ち切り時の信号と `command_timeout` の既定値 | 原文・実物を確かめていない |
| 段の台本そのものと偽の docker の試験 | まだ無い。要の命令だけを手元で流した |
| `/design/` の遮断が実際に動く様子 | 作業の定義の `if` を読んだだけで、流していない |
| UTF-8 として壊れた行の Go と Python の差 | 流していない |
| 本番の `docker compose` の読み込み順（`.env` の `COMPOSE_FILE`）での external の置き場 | 手元の単独の定義で確かめただけ |
| §4-1 の消す LogQL、prod2 の作業係、実際の削除、書き出しのメモリ、age と開ける台本 | 1〜3 回目と同じ（便0・K5・K10・K8） |

## 出典

- https://docs.docker.com/reference/cli/docker/compose/ps/
- https://docs.docker.com/reference/cli/docker/compose/up/
- https://github.com/grafana/loki/blob/v3.6.11/docs/sources/send-data/promtail/configuration.md
- https://github.com/google/re2/wiki/Syntax
- https://docs.python.org/3/library/re.html#re.ASCII
- https://docs.github.com/en/actions/reference/workflows-and-actions/expressions#status-check-functions
- `.github/workflows/deploy.yml:570`・`:600-603`・`:1289-1290`・`:1366`・`:1443-1450`・`:1685-1687`・`:1734-1735`、`docker-compose.exporters.yml:85-108`、`monitoring/promtail/promtail.yml`
