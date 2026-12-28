# 設計審査（Architect・5 回目）— 記録の保管 90 日・伏せ字・暗号化した別保管

- 対象: `docs/handoff/log-retention-archive/design.md` 第 5 版（枝 release/log-retention-archive、dabf241f9）
- 審査日: 2026-12-28（UTC）
- 変えたもの: この報告 1 本だけ。コード・設定は変えていない。

## 判定: REVISE（直してから再審査）

4 回目の 12 件は、指摘された形としては全部直っている。伏せる式・確かめ (a)(b)・止まった入れ物の扱い・失敗の段の置き場は、実物と公式資料で確認できた。
残る問題は §1-3 の 5. の 9.（起きているかの確かめ）。**設定も像も変わらない回**（ほとんどの反映）に同じ確かめをかけるため、時間がたつと正常なのに×になり、デプロイ全体が失敗の表示になり続ける。

件数: 重大 2・中 4・軽 1

## 確かめた方法

| 道具 | 版 | 使い方 |
|---|---|---|
| `grafana/promtail` の入れ物 | 3.6.11 | R1〜R18 を設計の枠から機械で抜き出し、今の `monitoring/promtail/promtail.yml` に足した設定（控えの場所は `/var/lib/promtail/positions.yaml`）で (a)(b) を流した |
| `grafana/loki` の入れ物 | 3.7.2 | リポジトリの `monitoring/loki/loki-config.yaml` のまま。不正な UTF-8 の行、30 日超の問い合わせ |
| Docker・Compose（このクラウドの中だけ） | 29.10.2・5.8.1 | `ps -q` / `ps -aq`、`docker cp`、作り直しの失敗、再起動の回数 |
| bash | クラウドの bash | `set -euo pipefail`・`if !`・`timeout` と `trap ... EXIT` |
| GitHub の公式資料の原本 | github/docs の 4810584f | `content/actions/reference/workflows-and-actions/` の expressions.md・contexts.md・workflow-syntax.md（docs.github.com はこのクラウドから届かないため、公開の原本を読んだ） |

値はすべて偽の値。本番には触れていない。

## (1) 4 回目の 12 件

| 指摘 | ○× | 確かめた内容 |
|---|---|---|
| 重大1 `PROMTAIL_LOKI_URL` が無い | ○ | 偽の値を付けて (a) は番号 0、(b) は番号 124 |
| 重大2 `ps -q` が止まった入れ物を返さない | ○ | 止めた入れ物で `ps -q` は 0 件、`ps -aq` は 1 件。`docker cp` で控えを写せた |
| 重大3 戻しの害・問い合わせ失敗 | ○ | 「起きない・再起動を繰り返す」だけ戻す形と `if !`。`if ! n=$(…)` は `set -e` の下で止まらずに分岐した。残る穴は中 3 |
| 重大4 失敗の段が `failure()` の段を動かす | ○ | 失敗の段は job の最後。(5) のとおり |
| 中1 控えの字下げ | ○ | 実物の控えは `  /var/log/a.log: "6"`。`^/var/` は 0 行、`^[[:space:]]*/var/` は 1 行 |
| 中2 `-dry-run` の行の数え方 | ○ | 標準出力 16 行のうち `}`＋タブの行は 1 行 |
| 中3 画面の出力で照合しない | ○ | K1・K18 が受け取り口で受けた本文の照合になっている（文の確認。試験は未作成） |
| 中4 戻り先 | ○ | `.deploy_promtail_good.yml` になっている。新しい穴は中 3 |
| 中5 打ち切りの信号 | ○ | `timeout` の TERM で `trap ... EXIT` が動いた（番号 124） |
| 軽1 長い s・ケルビン記号 | ○ | §2-1 の決まり (3) と K18 の見本に足された（文の確認） |
| 軽2 数える式が当たる普通の行 | ○ | §2-3 と K20 |
| 軽3 `token:` の後ろの全角空白 | ○ | §2-3 |

## (2) 確かめ (a)(b) の実測（`-e PROMTAIL_LOKI_URL=http://127.0.0.1:1/x` 付き）

| 設定 | (a) 終了番号 | (a) `}`＋タブの行 | (a) 偽の鍵 | (b) 終了番号 |
|---|---|---|---|---|
| 便1a の形（伏せ字なし） | 0 | 1 行 | 平文のまま（想定どおり） | 124（20 秒） |
| 便1b の形（18 本 × 4 係） | 0 | 1 行 | `password=***` | 124 |
| 4 つ目の係の式を壊した形 | 流していない | — | — | 1（`could not compile regular expression`） |

## (3) compose と控え

| 試し | 結果 |
|---|---|
| 止めた入れ物の `docker compose ps -q` / `ps -aq` | 0 件 / 1 件 |
| 止めた入れ物からの `docker cp …:/tmp/positions.yaml` | 写せた |
| 控えの字下げの判定 | 上の中1 のとおり |
| `config --services \| grep -vx promtail`（profile 付きの係あり） | profile の係は出ない。ほかの係だけが出る |
| 取り付けを壊して `up --force-recreate`（作り直しの失敗） | 番号 1。**古い入れ物は消え**、新しい入れ物が `Created` で残る。古い番号への `docker start` は `No such container`（中 2） |
| 入れ物の中の処理を 1 回落とした後、何も変えずに `up -d` | `RestartCount=1` のまま（重大 2） |

## (4) 10. の戻しの分け方・`set -e` と `if !`

| 点 | 結果 |
|---|---|
| Loki に届かないだけ | 戻さない形。読み直し・伏せ字外しは起きない |
| 起きない・再起動を繰り返す | 戻り先は控えの場所が置き場の設定だけ。読み直しは起きない（4 回目の実測で、置き場の控えの続きから読む） |
| 伏せ字外し | 控えが古いと起きる道が残る（中 3） |
| `if !` | 問い合わせの失敗で台本は止まらない。問い合わせを関数にして `if` で呼ぶと関数の中の `set -e` は効かないので、設計どおり問い合わせだけを包む |
| `up` 自体の失敗 | `set -e` で 10. に届かない（中 2） |

## (5) 失敗の段の置き方（GitHub の公式資料）

| 確かめる点 | 結果 | 出典 |
|---|---|---|
| `failure()` は前の段の失敗だけを見る | ○「Returns `true` when any previous step of a job fails」。最後の段で失敗しても、前にある `/design/` の遮断と失敗の知らせは動かない | expressions.md「Status check functions」 |
| `continue-on-error` の段が失敗した後の扱い | ○ `outcome` は `failure`、`conclusion` は `success`。後ろの Verify・Stamp（`success()`）は動く | contexts.md の steps の表、workflow-syntax.md |
| 最後の段の `exit 1` | job は失敗になる。この影響が中 1 | `.github/workflows/deploy.yml:75-92` |

## (6) 不正な UTF-8 の行（Promtail 3.6.11 → Loki 3.7.2）

| 入れた行 | 伏せ字なしで Loki から返る | 18 本ありで返る |
|---|---|---|
| `bad-\xff\xfe-password=FAKE… tail` | 壊れた各バイトが U+FFFD | `password=***` |
| `password=FAKE\xc3(abc99 tail` | 同上 | `password=***`（値の全部） |
| `\x80token=FAKEtok\xe3\x81 end` | 同上 | `token=***` |
| 日本語を含む行 | そのまま | `password=***` |

- Loki の答えは正しい UTF-8 だった。取りこぼし・起動の失敗・送りの誤りは無い。
- 伏せ字なしで返った 5 行を Python の 18 本（§2-1 の決まり）に通した結果と、Promtail が伏せた結果の違いは 0 行。
- 結論: この形に設計の追加は要らない。§10 の「未確認」はこの結果で閉じてよい。

## (7) 指摘（重大）

| # | 指摘 | 根拠 | 直し方 |
|---|---|---|---|
| 重大 1 | **作り直さない回の確かめが、時間がたつと×になる。** 7. で「どれでもなければ作り直さずに 9. の確かめだけ」とし、9. は「入れ物の起きた時刻から今まで」の行を数える。設定も像も変わらなければ、起きた時刻は何週間・何か月も前。本番の Loki の `max_query_length` は `30d1h`（recon §3）。範囲の問い合わせは 30 日を超えると 400。瞬時の `count_over_time[長い幅]` にしても、幅の分の記録を全部読む。recon では 1 週ずつの数えでも 26 回中 16 回が時間切れだった。×は「Loki に届かない」扱いなので失敗の表示になり、256MB の Loki には毎回の反映で重い読みがかかる | 3.7.2 の実物で `query_range` が `the query time range exceeds the limit … limit: 30d1h`（400）。`docs/handoff/log-retention-archive/recon.md` の「16/26 回が空の応答」の行。design.md §1-3 の 5. の 7.・9. | 数える範囲を短い固定の幅にする。作り直した回は `T0` 以後、作り直さない回は直近 5 分など。K19 の偽の docker の試験に「起きた時刻が 60 日前でも問い合わせの幅が固定」を足す |
| 重大 2 | **1 回でも再起動があると、以後の反映が毎回失敗する。** 9. は `RestartCount` が 0 であることを求める。回数は入れ物を作り直すまで残る。過去に 1 回（メモリ上限 128M の超過など）落ちて今は正常でも、作り直さない回は×。10. の (ア) は「作り直した場合」だけ、(イ) は回数の話ではないので、直る道が無く、設定か像が変わるまで赤が続く。控え `.deploy_promtail_good.yml` も更新されない | 実物で、1 回落とした後の `up -d`（変更なし）で `RestartCount=1` のまま | 作り直さない回は「回数が 0」ではなく「確かめの 60 秒の間に回数が増えない」にする（作り直した回は 0 のまま）。(ア) の条件も同じ言い方にそろえ、K19 に「過去に 1 回再起動した入れ物・変更なし → 合格」を足す |

## 指摘（中）

| # | 指摘 | 根拠 | 直し方 |
|---|---|---|---|
| 中 1 | **promtail の段の失敗が、次の反映と配備後の点検を変える。** 最後の段の `exit 1` で実行全体が失敗になる。次の反映は「前回の成功デプロイ」と合わないので、DB の移行・反映前の DB の控え・nginx の作り直しを全部実行する。配備後の本番の画面の点検（`workflow_run` は成功の時だけ）も飛ぶ。prod2 が止まっている間は毎回こうなる。設計の「アプリの反映は止めない」には書かれていない | `.github/workflows/deploy.yml:84-92`、`.github/workflows/prod-ui-check.yml:33` | どちらかを設計に書く。(a) 実行は失敗にせず、警告と Discord の知らせにする。(b) 今の形を選び、この 2 つの影響を §弊害に書く（重大 1・2 を直せば起きる回は減る）。nginx の失敗の段も同じ影響を持つが、本件の範囲外 |
| 中 2 | **`up` 自体が失敗すると、promtail が止まったまま残り、戻しも動かない。** 8. は「作り直したら `STOPPED=0`」。`up` が失敗すると `set -e` で `trap` に飛び、消えた古い入れ物を `docker start` しようとする。10. には届かない。次の反映まで記録が送られない | (3) の「作り直しの失敗」 | `if ! docker compose up …; then` で受けて 10. の (ア) と同じ扱いにする（nginx の段の `set +e` と同じ考え方）。`trap` の起こし直しは「今ある promtail の入れ物」（`ps -aq` で取り直す）に対して行う。K19 に `up` の失敗の場合を足す |
| 中 3 | **控えの設定が古いと、戻しで伏せ字が外れる。** 控えは 9. の 4 つが全部通った時だけ書く。便1b の反映時に Loki に届かないと、18 本は動き出すが控えは便1a（伏せ字なし）のまま。その後、届くようになる前に、または次の式の追加で再起動の繰り返しが起きると、伏せ字なしの控えに戻る | design.md §1-3 の 5. の 9.・10.(ア) | 戻してよい条件に「控えの伏せ字の段が、今動いている設定より少なくない」を足す（係ごとの `replace` の数を比べる）。満たさなければ戻さず失敗の表示。K19 に場合を足す |
| 中 4 | **K19 の試験が CI で走らない。** `monitoring/scripts/tests/` は自動で拾われず、`.github/workflows/monitoring-check.yml:67` のように 1 本ずつ書く。設計が同ファイルへの追加を書くのは便1b の試験だけ。さらに、同ファイルの変更の検出は `.github/workflows/deploy.yml` を含まないので、段の順番の試験は `deploy.yml` だけの変更では流れない。§維持の仕組みの「CI で毎回」が成り立たない | `.github/workflows/monitoring-check.yml` の「監視関連ファイル変更検出」と試験の段 | 便1a で試験の行を足し、変更の検出の式に `\.github/workflows/deploy\.yml` を足すと書く（`monitoring/log-archive/test_count_suspects.py` も同じく行を足す） |

## 指摘（軽）

| # | 指摘 | 直し方 |
|---|---|---|
| 軽 1 | 3. (a)「便1b 以降は出力が `***`」を、同じ台本がどう見分けるかが無い。便1a の設定では平文のままが正しい | 「読む設定に `replace` の段があるときは `***` を求める」と書く |

## 未確認

| 項目 | 理由 |
|---|---|
| 本番の promtail の起きた時刻と再起動の回数、本番の行の量での問い合わせの時間とメモリ | 本番に触れていない |
| 段の台本そのもの・偽の docker の試験・受け取り口の試験 | まだ無い。要の命令だけを手元で流した |
| 本番の `COMPOSE_FILE` の 2 本を重ねた形での external の置き場 | 手元は 1 本の定義で確かめた（`.github/workflows/deploy.yml:466` は読んだ） |
| `appleboy/ssh-action` の打ち切り時の信号 | 既定の `command_timeout` が `10m` であることは action.yml で確認。信号の届き方は未確認（`timeout 8m` が先に効くので設計に影響しない） |
| `/design/` の遮断が実際に動かない様子 | 公式資料と定義の順番で判断。Actions は流していない |
| 16KB を超えて分かれる行・Loki の 1 行の上限を超える行に不正な UTF-8 がある場合 | 短い行だけを流した |
| §4-1 の消す LogQL、prod2 の作業係、実際の削除、書き出しのメモリ、age と開ける台本 | 1〜4 回目と同じ（便0・K5・K10・K8） |

## 出典

- https://github.com/github/docs/blob/main/content/actions/reference/workflows-and-actions/expressions.md （Status check functions）
- https://github.com/github/docs/blob/main/content/actions/reference/workflows-and-actions/contexts.md （steps context）
- https://github.com/appleboy/ssh-action/blob/v1/action.yml
- `.github/workflows/deploy.yml:75-92`・`:466`・`:570`・`:1289-1290`・`:1366`・`:1443-1450`・`:1685-1687`・`:1734-1735`
- `.github/workflows/prod-ui-check.yml:33`、`.github/workflows/monitoring-check.yml`
- `docker-compose.exporters.yml:85-108`、`monitoring/promtail/promtail.yml`、`monitoring/loki/loki-config.yaml`
- `docs/handoff/log-retention-archive/recon.md`
