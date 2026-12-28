# 設計審査（Architect・6 回目）— 記録の保管 90 日・伏せ字・暗号化した別保管

- 対象: `docs/handoff/log-retention-archive/design.md` 第 6 版（枝 release/log-retention-archive、47047bc0e）
- 審査日: 2026-12-28（UTC）
- 変えたもの: この報告 1 本だけ。コード・設定は変えていない。本番には触れていない。

## 判定: REVISE（直してから再審査）

5 回目の 7 件のうち 6 件は直っている。中 2（`up` の失敗で promtail が止まったまま）は、ふだんの回（引っ越しを通らない回）では直っていない。
加えて、第 6 版の「直近 60 分」の前提を確かめる K21 は、**行が 0 の時間があっても見つけられない測り方**になっている（実物の Loki 3.7.2 で確認）。

件数: 重大 1・中 3・軽 5

## 確かめた方法

| 道具 | 版 | 使い方 |
|---|---|---|
| `grafana/loki` の入れ物（このクラウドの中） | 3.7.2 | リポジトリの `monitoring/loki/loki-config.yaml` のまま。`/config` は `max_query_length: 30d1h`・`query_timeout: 1m` |
| Docker・Compose（このクラウドの中） | 29.10.2・5.8.1 | `alpine:3` の見本の定義で、再起動の回数・`up` の失敗・`ps -aq`・定義の指紋 |
| `grafana/promtail` の入れ物 | 3.6.11 | 18 本 × 4 係の見本の設定を `-stdin -dry-run` で読ませた（起きることの確認だけ） |
| awk | mawk | 今の `monitoring/promtail/promtail.yml` を元に作った見本で、係ごとの数を比べた |
| GitHub の公式資料の原本 | github/docs の main（取得 2026-12-28） | expressions.md・contexts.md・workflow-syntax.md・workflow-commands.md |

値はすべて偽の値。

## (1) 5 回目の 7 件

| 指摘 | ○× | 確かめた内容 |
|---|---|---|
| 重大1 何週間もの範囲を聞いて 400 | ○ | 聞く範囲に上限が付いた。直近 60 分の問い合わせは 200。ただし前提の確かめ（K21）は下の重大 1 |
| 重大2 過去の 1 回の再起動で毎回× | ○ | 1 回落とすと `RestartCount=1`。変更なしの `up -d` の 60 秒後も 1（RC0 と同じ＝合格） |
| 中1 最後の段の `exit 1` | ○ | §1-3 の 4. は `exit 1` なし。実行は成功のまま（(5)） |
| 中2 `up` の失敗で止まったまま | × | `trap` が起こすのは `STOPPED=1` のときだけ。`STOPPED=1` は引っ越し（6.）でしか立たない（中 1） |
| 中3 古い控えで伏せ字が外れる | ○ | awk の比べで、伏せ字なし・1 本少ない・係の偏り・係が無い控えは「戻さない」になった（(4)） |
| 中4 試験が CI で走らない | ○（新しい誤りあり） | 行と検出の式を足すと書かれた。足す時期の誤りは中 3 |
| 軽1 `***` の見分け方 | ○ | `replace:` があるときだけ求める、と書かれた（文の確認） |

## (2) Loki 3.7.2 の問い合わせ

送った行は今の時刻の 20 行。

| 問い合わせ | 結果 |
|---|---|
| instant `sum(count_over_time({job=~".+"}[60m]))`（作り直さない回） | 200・`20` |
| instant `[90s]`（作り直した回の形） | 200・`20` |
| `query_range` 起きた時刻〜今（90 秒。行数の式と行の式） | どちらも 200 |
| `query_range` 60 日分（比較） | 400 `the query time range exceeds the limit … limit: 30d1h` |
| instant `[31d]`・`[60d]`（参考） | 200。30 日の上限で 400 になるのは `query_range` の方だった |
| 当たる行が 0 の instant | 200・`"result":[]`（`0` は返らない） |

→ 起きた時刻が何日前でも、聞く範囲が 60 分なら 400 にならない。○。

## (3) docker の回数の判定と `up` の失敗

| 試し | 結果 |
|---|---|
| 中の処理を 1 回落とす → 変更なしの `up -d` → 60 秒 | `RC0=1`・後も 1。合格になる |
| `docker compose stop` → `docker start` | `RestartCount` は 0 に戻る（判定に害は無い） |
| すぐ落ち続ける入れ物を 60 秒 | `status=restarting`・`running=true`・回数 10（軽 1） |
| 取り付けを壊して `up --force-recreate` | 番号 1。古い入れ物は消え、`ps -q` は 0 件、`ps -aq` は新しい 1 件（`created`） |
| §1-3 の 5. の 2.・8. のとおりの小さな台本（引っ越しを通らない回） | `trap: STOPPED=0`。何も起こさず `created` のまま（中 1） |
| 原因が残る間の `docker start` | 失敗する |
| 原因を直して `up --force-recreate` | `running` |

→ `ps -aq` で取り直せることと、原因が無ければ起こせることは○。設計の条件のままでは呼ばれない。

## (4) 伏せ字の段の数を awk で比べる

見本: 今の設定（伏せ字なし）と、4 係に 18 本ずつ足した形。係は `- job_name:` の行で切り替え、今の設定の係を基準に比べた。

| 控え → 今の設定 | 結果（期待どおり） |
|---|---|
| 伏せ字なし → 18 本 | 戻さない |
| 18 本 → 18 本 | 戻す |
| 1 係だけ 17 本 → 18 本 | 戻さない |
| 1 係に 36 本・別の係 0 本（総数は同じ） → 18 本 | 戻さない |
| 係そのものが無い → 18 本 | 戻さない |
| 注釈に `replace:` を書いただけ → 18 本 | 戻さない |
| 18 本 → 伏せ字なし／伏せ字なし → 伏せ字なし | 戻す |

→ 判定はこの形で成り立つ。○。数える式は軽 3。

## (5) Notify の段（GitHub の公式資料）

| 確かめる点 | 結果 | 出典 |
|---|---|---|
| `continue-on-error` の段の失敗 | `outcome` は `failure`、`conclusion` は `success` | contexts.md の steps の表 |
| `failure()` の段が動くか | `failure()` は前の段が失敗したとき。上の段は `conclusion` が成功なので動かない（2 つの資料を合わせた判断。Actions は流していない） | expressions.md「failure」 |
| `exit 1` なし・`curl … \|\| true` の段 | 台本の終わりの番号が 0 なら段は成功 | workflow-syntax.md「Exit codes and error action preference」 |
| `::warning::` | 注意を出すだけの命令 | workflow-commands.md「Setting a warning message」 |

→ 実行は成功のままになり、`if: failure()` の段は動かない。○。

## (6) K21 の測り方

| 確かめる点 | 結果 |
|---|---|
| `max_query_length` | 1 日ずつなら超えない。○ |
| 時間切れ | recon §6・§8 で 1 週は時間切れ、1 日は通った。本番の `[1h]` の実測は無い（未確認） |
| 0 の時間を見つけられるか | ×（重大 1） |

## (7) 指摘（重大）

| # | 指摘 | 根拠 | 直し方 |
|---|---|---|---|
| 重大 1 | **K21 は 0 の時間があっても合格になる。** `count_over_time` は行が 0 の区切りに値を返さない（`0` ではなく点が無い）。「168 個の値の最小」は、返った点だけを見るので必ず 1 以上になる。丸 1 日 0 行でも点が 0 個になるだけ。また、時刻の切れ目で区切った 1 時間がすべて 1 行以上でも、ずれた 60 分が 0 のことはある（例: 10:05〜11:55 が無音）。確かめる 9. の窓はずれた 60 分 | 3.7.2 の実物で、1 時間だけに行がある 1 日を `[1h]`・step 1h で聞くと `points 1 min 20`。`… or vector(0)` を付けると `points 24 min 0 zeros 23`。行の無い日は点 0 個。design.md の K21（555 行） | 式を `sum(count_over_time({job=~".+"}[30m])) or vector(0)`、step 30 分にし、「**点が 336 個そろい**、最小が 1 以上」で○にする（30 分の区切りが全部 1 行以上なら、どの 60 分にも行がある）。1 日ずつ 7 回のままでよい（1 回 48 点）。§1-3 の 5. の 9. の文も「30 分の区切り」にそろえる |

## 指摘（中）

| # | 指摘 | 根拠 | 直し方 |
|---|---|---|---|
| 中 1 | **`up` の失敗で promtail が止まったまま残る（5 回目 中2 の直し残し）。** `on_exit` は `STOPPED=1` のときだけ起こす。`STOPPED=1` は 6.（引っ越し）でしか立たないので、便1a より後の回（便1b を含む）で `up` が失敗すると何もしない。10.(ア) の控えがそろわない場合（便1b の反映で控えが便1a の形）は、次の反映まで記録が送られない | design.md §1-3 の 5. の 2.・6.・8.。(3) の小さな台本で `created` のまま。K19 の「`up` が失敗した: `trap` は…起こす」は、設計の条件のままでは通らない | 8. で `up` を呼ぶ直前に `STOPPED=1` を立て、成功したら 0 にする。あわせて、`created` の入れ物の `docker start` は原因が残る間は失敗するので、失敗しても `on_exit` が後片付けを最後まで行い、「止まったまま」を記録に出すと書く。K19 に「引っ越し済み・`up` が失敗・控えがそろわない」を明記する |
| 中 2 | **compose の定義だけの変更が、以後 promtail に一度も当たらない。** 570 行と戻しの段から promtail を外すので、当てる道は新しい段だけ。7. の条件は、入れ物が無い・止まっている・置き場が無い・設定の sha256・像の 5 つ。送り先の値（`PROMTAIL_LOKI_URL`）、メモリの上限、取り付け、起動の引数を `docker-compose.exporters.yml` で変えても作り直さず、確かめも通る。今の 570 行では当たっている | design.md §1-3 の 5. の 7.（140〜146 行）、`docker-compose.exporters.yml:85-108`。実物で、環境の値だけを変えると定義の指紋が変わり、設定の sha256 と像は同じまま | 7. に「入れ物の札 `com.docker.compose.config-hash` と `docker compose config --hash promtail` が違う」を足す（実物で、変更なしは一致・変更ありは不一致）。K19 に場合を足す |
| 中 3 | **便1a の CI が、まだ無い試験を呼んで落ちる。** §1-3 の末尾は、便1a で `python3 monitoring/log-archive/test_count_suspects.py -v` の行も足すと書く。このファイルを作るのは「便1b の前」（計画票・維持の仕組み）。`monitoring/log-archive/` は今は無い | design.md 190 行と計画票・643 行。`ls monitoring/log-archive` は No such file | この行は、試験を作る便（便1b の前）で足すと書き直す |

## 指摘（軽）

| # | 指摘 | 直し方 |
|---|---|---|
| 軽 1 | 「状態が `running`」は `.State.Status` を指すと書いていない。再起動を繰り返す入れ物も `.State.Running` は `true`。今の nginx の段は `.State.Running` を使うので、まねると作り直さない回で見落としうる | 9.・10. に `.State.Status` が `running` と書く。7. の「動いていない」も同じ |
| 軽 2 | 行の数の問い合わせの形が決まっていない。0 行の答えは `"result":[]` | instant の `sum(count_over_time({job=~".+"}[<秒>s]))`（作り直した回は起きた時刻からの秒数、ほかは 3600）と書き、空の答えは 0 行として扱う。K19 に空の答えを足す |
| 軽 3 | 「`replace:` の数」は、段の中の `replace: '***'` の行も当たり（2 倍になる）、注釈の書き方しだいで数がずれる | 数えるのは `^[ \t]*-[ \t]*replace:` の行、基準は今の設定の係、と書く |
| 軽 4 | 9. の項目は 5 つあるが、「上の 4 つが全部通ったら」と書いてある | 「上の項目が全部通ったら」にする |
| 軽 5 | 作り直した回は約 60 秒分しか数えない。その間が無音だと、正常でも失敗の知らせになり、控えも更新されない。K21 は 60 秒の無音を見ていない | 1 行も無ければ、間を置いて聞き直す（範囲は起きた時刻から今までなので広がる）と書く |

## 未確認

| 項目 | 理由 |
|---|---|
| 本番の 30 分・60 秒の無音の有無、`[30m]`・`[1h]`・`[60m]` の問い合わせの時間とメモリ | 本番に触れていない |
| 段の台本・偽の docker の試験・受け取り口の試験 | まだ無い。要の動きだけを小さな見本で流した |
| Notify の段と `failure()` の段の実際の動き、Discord への到達 | 公式資料と定義の順番で判断。Actions は流していない |
| 本番の `COMPOSE_FILE` の重ね方での定義の指紋・外の置き場、prod1 の docker と compose の版 | 手元は 1 本の見本で確かめた |
| 確かめ (a)(b) の 3.6.11 での再実測 | 5 回目で確認済み。今回は流し直していない |
| §4-1 の消す LogQL、prod2 の作業係、実際の削除、書き出しのメモリ、age と開ける台本 | 1〜5 回目と同じ（便0・K5・K10・K8） |

## 出典

- https://github.com/github/docs/blob/main/content/actions/reference/workflows-and-actions/expressions.md
- https://github.com/github/docs/blob/main/content/actions/reference/workflows-and-actions/contexts.md
- https://github.com/github/docs/blob/main/content/actions/reference/workflows-and-actions/workflow-syntax.md
- https://github.com/github/docs/blob/main/content/actions/reference/workflows-and-actions/workflow-commands.md
- `.github/workflows/deploy.yml:75-92`・`:284`・`:562-570`・`:605-690`・`:1259-1274`・`:1289`・`:1366`・`:1443-1450`・`:1685-1686`・`:1734-1735`
- `.github/workflows/monitoring-check.yml`、`.github/workflows/prod-ui-check.yml:33`
- `docker-compose.exporters.yml:85-108`、`monitoring/promtail/promtail.yml`、`monitoring/loki/loki-config.yaml`
- `docs/handoff/log-retention-archive/recon.md` §3・§6・§8
