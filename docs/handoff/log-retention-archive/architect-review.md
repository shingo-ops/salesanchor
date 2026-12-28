# 設計審査（Architect・1 回目）— 記録の保管 90 日・伏せ字・暗号化した別保管

- 対象: `docs/handoff/log-retention-archive/design.md`（枝 release/log-retention-archive、eb34cc7d4）
- 審査日: 2026-12-28（UTC）
- 変えたもの: この報告 1 本だけ。コード・設定は変えていない。

## 判定: REVISE（直してから再審査）

方式（Promtail で伏せる → 90 日で消す → 消える前に age で暗号化して残す）は実装できる。式 7 本は実物で動き、Loki の 3 つの設定も実物で通った。
ただし今の文のまま進めると、(1) 書き出されずに消える日が出る、(2) Promtail の作り直しで古い記録が「今の時刻」で全部入り直す、(3) 公開リポジトリの作業の記録に中身が出る道が塞がれていない、(4)「平文 0」を確かめられない、(5) メモリの基準が測れない。

件数: 重大 5・中 8・軽 6

## 確かめた方法

公式の配布物（promtail 3.6.11 はハッシュ一致を確認、loki 3.7.2、logcli 3.7.2）をこのクラウドの中だけで動かした。記録は偽の値。本番には触れていない。

## 依頼の 8 点

| # | 点 | 結果 |
|---|---|---|
| 1 | replace 段の置き場と RE2 | ○ 7 本とも構文検査と実行が通った。`output` の後の `source` なし replace は行全体に効いた。本番と同じ `-config.expand-env=true` でも同じ結果。ただし `replace: '***'` を各段に書く必要がある（省くと値が消えるだけ）。取りこぼしは H4 |
| 2 | `-stdin`／`-dry-run` で K1 | ○ 組める。ただし係が複数ある設定を渡すと最初の係（docker）の段だけが使われた。係ごとに 1 係の設定を作って流す必要がある（M8） |
| 3 | Loki の 3 設定 | ○ `-verify-config` 合格。`delete_request_store` を抜くと起動前に拒否。`deletion_mode: disabled` で消す API は POST・GET とも 403。`/config` の表示は `retention_period: 90d`（L1） |
| 4 | logcli で行数照合 | △ できるが、書かれた指定のままでは合わない・ラベルが落ちる（M1） |
| 5 | 書き出し前に消える道 | × ある（H1） |
| 6 | 受入基準が○×で測れる | × K5・K15 は測れない（H5）。K4・K14 は式が未定（M3）。K7 は必ず×（M6）。S3 の別保管側と S5 の記録には基準が無い（M5） |
| 7 | 単一ファイル差し込みの反映 | △ 作り直すか再起動しないと効かない前提は正しい。作り直しは H2、deploy.yml の「1 行」は M7 |
| 8 | 足りない危険 | H2・H3・M4 |

## 指摘（重大）

| # | 指摘 | 根拠 | 直し方 |
|---|---|---|---|
| H1 | **書き出されずに消える日が出る**。便2 は「今ある古い分（07-25 から約 66 日＝9 月下旬まで）」だけ。毎日の書き出し（80 日前の 1 日）と欠けの見張りは便4 で、90 日で消す便3 より**後**。便2 の最後の日から「便4 開始日の 80 日前」までの日は、どの便も書き出さない。便3 を入れた時点で 90 日を超えた日は消える。毎日分も 1 日だけなので、失敗した日は自動で取り直されない | design.md §3・計画票 | 毎日の書き出しと欠けの見張り（便4）を便3 の**前**に移す。毎日の作業は「80 日前より古くて一覧に無い日を全部」書き出す。便3 の開始条件に「その日の時点で、80 日前までの欠け 0 日」を入れる |
| H2 | **作り直すと、残っている記録ファイルを最初から読み直し、全部が「今の時刻」で入る**。§弊害の「1 週間より古い行は受け付けないので最大 1 週間分」は誤り。`promtail.yml` のどの係にも timestamp の段が無く、時刻は読んだ時刻になる。重複は別の行として残り、古い監査の記録（ADR-1024）が新しい日付で並ぶ。行数（K6・K12）も狂い、そこからさらに 90 日残る | promtail 3.6.11 docs `stages/timestamp.md:16`「defaults to the time when the log entry is scraped」。実行でも出力の時刻は実行時刻。位置の控えは入れ物の中の `/tmp`（`promtail.yml:8-9`） | 便1 で、読んだ位置の控えを失わない手順を**先に**入れる。候補 A: 作り直さず `docker compose restart promtail`（入れ物の中の控えが残り、差し込みは開始時に取り直される見込み。このクラウドは docker が動かず**未確認**）。候補 B: 控えを外の置き場に移し、移す 1 回は `docker cp` で控えを引き継ぐ。どちらでも「反映後 1 時間の行数が前の 2 倍以内」を○×の基準にする。「位置の控えは別テーマ」は取り下げる |
| H3 | **作業の記録は公開**。リポジトリは public で、書き出しは prod2 の self-hosted の作業係が伏せる前の生の行を扱う。設計に「行を出さない」決まりが無い。誤りの出力や手直し中の表示で、行や鍵が公開の記録に残りうる | `gh api repos/shingo-ops/salesanchor` の visibility = public。`monitoring-config-drift.yml:4` と `check_config_drift.sh:5` は同じ理由で件数とファイル名だけを出している | §3 に決まりを足す: 作業の起動は schedule と workflow_dispatch だけ・ref は main 固定／出すのは日付・件数・ハッシュだけ／logcli の出力は直接ファイルへ／`set -x` 禁止／成果物の添付（artifact）禁止／`umask 077` の専用の一時置き場を `trap` で必ず片付ける。試験で「作業の定義に禁止の形が無い」を確かめる。同じ作業係の利用者で動く他の作業は、別保管を消せ、3100 の生の記録を読めることも §1-2 に書く |
| H4 | **伏せ漏れがあり、K1・K4・K14 では気づけない**。偽の値で次が平文のまま残った: JSON を文字列にした形（引用符の前に `\` が付く password の欄）／値に空白・カンマ・`&` があると後半が残る／`?`・`&` の付かない `token=`／`invite_token=`・`refresh=`／`Authorization: Basic …`・`Bot …`／URL の道の中の札／`%3F` で包まれた URL／`EAA…` 形の値を `META_TOKEN:` に書いた形／URL のパスワードに `/` があると全部残り、`@` があると後半が残る／`redis-cli -a <値>`／Cookie の値。見本は式を書いた側が作り、K4・K14 は同じ 7 本で数えるので、漏れは 0 に見える | promtail 3.6.11 の実行結果 | 式を足し直す（少なくとも: `\` 付きの引用符、引用符で始まる値は閉じ引用符まで、名前の後ろが `token=` の形、`Authorization:` の Basic・Bot、URL のパスワードは最後の `@` まで）。**伏せる式とは別の、広い「数える式」**を用意して K4・K14 に使う。伏せないと決めた形は §1-2 に書く。便1 の前に、広い式で本番の直近の件数（中身は出さない）を数える |
| H5 | **K5・K15 は測れない**。指定の `container_memory_working_set_bytes` は cadvisor が出す値だが、cadvisor は使っていない。Loki 自身も Prometheus の収集の対象に無い | `monitoring/prometheus/prometheus.yml:75-77`（コメントアウト）。収集の対象に loki なし | 測り方を差し替える。例: prod2 の作業で 15 秒ごとに Loki の `/metrics` の `process_resident_memory_bytes` を取る、または `docker stats`（作業係が docker を使えるかは便0 で確認。**未確認**）。K15 の 7 日分をどこに貯めるかも書く。値の種類が変わるので 230MB の線も書き直す |

## 指摘（中）

| # | 指摘 | 根拠 | 直し方 |
|---|---|---|---|
| M1 | logcli の指定不足。(a) 既定は 30 行で打ち切り・終了は成功（1,606 行 → 30 行）。(b) `--limit=0` だけだと、同じ時刻の行が 1,000 を超えると失敗し途中まで（1,106 行・rc=1）。(c) `-o jsonl` は共通のラベルを落とす（`"labels":{}`）。どの係・どの入れ物の行か分からなくなる。(d) 期待の数は `(開始, 終了]`、logcli は `[開始, 終了)` で、0 時ちょうどの行の扱いがずれる | 実行結果。logcli docs `getting-started.md:257`。Loki の `max_entries_limit_per_query` = 5000 | §3 に `--limit=0 --batch=5000 --forward --timezone=UTC --include-common-labels` を明記し、rc≠0 は失敗。期待の数は「翌日 0 時の 1 ナノ秒前」を時刻にして数える。共通ラベルを含めた書き出しで job・container_name が残ることを試験に入れる（この指定の出力は**未確認**） |
| M2 | §4-1 の片付けは「取り消し期間の後に 0 行」では足りない。消す処理は `deletion_mode` が `filter-and-delete` の間だけ走る。済む前に `disabled` に戻すと実体は消されず、検索の絞り込みも外れる。実行でも、依頼が `received` のまま `disabled` にすると対象の行は残った。数が 0 でも検索時の絞り込みだけの場合がある | v3.7.2 `delete_requests_manager.go` の `shouldProcessRequest`。docs `logs-deletion.md:31-34` | 手順を「依頼の状態が `processed` → さらに 2h（`retention_delete_delay`）→ `disabled` に戻す → **戻した後で**数え直して 0 行」にする |
| M3 | K4・K14 の「伏せた `***` を除く式」が書かれていない。そのままの式は伏せた後の `password=***` にも当たる。Go の式は「〜を除く」先読みが使えない。また普通の文も変わる: 「secret: not found」「missing bearer token」「password:  required」の後ろの語が `***` になった。K2 は見本の選び方で○にも×にもなる | 実行結果 | 数える式を設計に 1 本ずつ書く（値の先頭に `*` を含めない文字の組）。K2 の見本に上の 3 行を入れるか、「こう変わるのは許す」と一覧にする |
| M4 | 欠けの見張りは、作業そのものが動かない（作業係が停止・定期実行が止まる）と黙る。10 日で記録が消えるので致命的。「8 日止まったら戻す」手順は §8 に書くと言いながら無い。戻すには prod2 の手作業と PO の同意票が要り、時間がかかる | design.md §弊害・§8 | 最後に成功した時刻を pushgateway に送り、36 時間古ければ Prometheus の警報（`monitoring_config_drift_last_run_timestamp` と同じ形）。§8 に戻す手順を書き、同意票を事前に取るかを PO に決めてもらう |
| M5 | S3 の「別保管の中にも平文 0」と S5 の「開けた記録が残る」に受入基準が無い。`age -d` を直接打てば台帳に残らない | design.md §0・受け入れ基準 | 書き出し時に、伏せた後の行を「数える式」で数えて 0 でなければ止め、件数を `manifest.tsv` に残す。K8 に「台帳に 2 行増える」を足す。S5 の記録は手順で守る（仕組みで強制できない）と §1-2 に書く |
| M6 | K7 の「`AGE-SECRET-KEY-` の文字列が 0 件」は、design.md 自身がその文字列を含むので必ず× | design.md K7 | 鍵の形の式 `AGE-SECRET-KEY-1[0-9A-Z]{50,}` で数える |
| M7 | deploy.yml の変更は「1 行」では足りない。`up -d` は差し込みの中身の変化では作り直さず、`git reset --hard` でファイルの実体が替わる。変わったかの判定（前の版との差分）と失敗時の扱いが要る | `deploy.yml:569-570`、同 nginx の段（650 行付近） | nginx と同じ形（前の版と比べる → 新しい設定を検査 → 反映 → 確認）で設計に書く。反映の命令は H2 で決めたもの。検査は `-check-syntax` が使える |
| M8 | 試験の組み方が足りない。`monitoring-check.yml` は試験を 1 本ずつ名指しで動かすので、足さないと CI で走らない。`-stdin` は最初の係だけを使う | `monitoring-check.yml` の試験の段、実行結果 | 計画票の便1 に `.github/workflows/monitoring-check.yml` への追加を書く。K1 は「係ごとに 1 係の設定を作り、`-stdin -dry-run -config.expand-env=true` で流す」と書く |

## 指摘（軽）

| # | 指摘 | 直し方 |
|---|---|---|
| L1 | `/config` は `2160h` ではなく `90d` と表示した。K9 が字面で×になる | K9 の期待値を `90d` にする |
| L2 | `limits_config` は既にある（`retention_period: 30d`）。§4 を「足す」と同じ鍵が 2 つになる。compactor だけ足して 30d が残ると 30 日超が消える | 「30d を 2160h に**書き換える**」と変更前後で書き、1 回で入れる |
| L3 | main に入ってから prod2 に置くまで、置き忘れの見張りが「ずれ」を出す | 便3 は同じ日に置く、と書く |
| L4 | K10 は 91 日前の 1 日だけで、S1「91 日より前は 0 行」の全体を見ていない | 07-25 から 91 日前までを 1 日ずつ数える（または索引の統計で 0） |
| L5 | 消す API は依頼の中身を URL の後ろに付けないと 400（`query not set`）。本文に入れる形は失敗した | §4-1 と K11 に呼び方を書く（K11 の 403 はどちらでも出る） |
| L6 | 別保管の置き場の空きを見張る項目が無い | 既存の空き容量の警報が置き場の区画を見ていることを便0 で確かめる |

## 未確認

| 項目 | 理由 |
|---|---|
| `docker compose restart` で位置の控えが残り、新しい設定が読まれるか | このクラウドは docker が動いていない |
| 本番で読み直しが起きた場合の量 | prod1 の記録ファイルの大きさと古さを見ていない |
| prod2 の作業係の利用者・docker・age・logcli・書ける場所 | 本番に触れていない（便0 の対象） |
| 90 日を超えた分が実際に消える動き、消す依頼の実体の削除 | 手元では設定と依頼の状態まで。期限切れの削除は再現していない |
| `--include-common-labels` を付けた出力の形 | 実行していない |
| 1 日分を書き出すときの Loki のメモリと時間 | 本番でしか測れない（便2） |
| grafana.com の原文 | GitHub の grafana/loki の同じ版の文書とソースで照合した |

## 出典

- https://github.com/grafana/loki/blob/v3.6.11/clients/pkg/logentry/stages/replace.go
- https://github.com/grafana/loki/blob/v3.6.11/docs/sources/send-data/promtail/stages/replace.md
- https://github.com/grafana/loki/blob/v3.6.11/docs/sources/send-data/promtail/stages/timestamp.md
- https://github.com/grafana/loki/blob/v3.6.11/docs/sources/send-data/promtail/troubleshooting/_index.md
- https://github.com/grafana/loki/blob/v3.6.11/docs/sources/send-data/promtail/configuration.md
- https://github.com/grafana/loki/blob/v3.7.2/docs/sources/operations/storage/retention.md
- https://github.com/grafana/loki/blob/v3.7.2/docs/sources/operations/storage/logs-deletion.md
- https://github.com/grafana/loki/blob/v3.7.2/pkg/compactor/deletion/delete_requests_manager.go
- https://github.com/grafana/loki/blob/v3.7.2/docs/sources/query/logcli/getting-started.md
- https://github.com/grafana/loki/releases/tag/v3.6.11 ・ https://github.com/grafana/loki/releases/tag/v3.7.2
