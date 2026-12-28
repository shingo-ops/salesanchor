# 設計審査（Architect・2 回目）— 記録の保管 90 日・伏せ字・暗号化した別保管

- 対象: `docs/handoff/log-retention-archive/design.md` 第 2 版（枝 release/log-retention-archive、6762da0f0）
- 審査日: 2026-12-28（UTC）
- 変えたもの: この報告 1 本だけ。コード・設定は変えていない。

## 判定: REVISE（直してから再審査）

方式は引き続き実装できる。Loki の設定、logcli の指定、メモリの測り方、控えの引っ越し（止めて写す形）は実物で通った。
ただし設計の文のまま実装すると、次の 5 つが起きる。

1. Promtail が起動せず、記録の収集が全部止まる。
2. 便1a の本番反映で、控えを写す前に Promtail が作り直され、全部読み直しになる。
3. よくある形の鍵が平文で残る。
4. 数える式が漏れを見逃し、伏せた行と普通の行に当たる。
5. 普通の行（sudo の監査の行など）が伏せ字で壊れる。

件数: 重大 5・中 2・軽 3

## 確かめた方法

| 道具 | 版 | 使い方 |
|---|---|---|
| promtail（公式の配布物・ハッシュ一致） | 3.6.11 | 設計 §2-1 の式をそのまま読み込み、`-stdin -dry-run` と `-check-syntax` |
| logcli（同上） | 3.7.2 | §3 の指定をそのまま実行 |
| docker の入れ物（このクラウドの中だけ） | Docker 29.10.2・Compose 5.8.1、promtail 3.6.11・loki 3.7.2・prometheus 3.11.3 | 控えの引っ越し、`/metrics` の収集、`/config`、消す API |
| Python の re | — | 数える式 C1〜C3（Go・LogQL では試していない） |

値はすべて偽の値。本番には触れていない。

## (1) 1 回目の 19 件

| 指摘 | ○× | 確かめた内容 |
|---|---|---|
| H1 書き出されずに消える日 | ○ | 順番と開始条件は直った。ただし重大 4 により、書き出しが毎日止まりうる |
| H2 作り直しで全部読み直し | × | 重大 2。`deploy.yml:570` が先に作り直す |
| H3 公開の作業の記録 | ○ | §3-1 と K16。logcli の画面への出力は問い合わせの URL 1 行で、記録の中身は 0 行だった |
| H4 伏せ漏れ | × | 重大 3・4 |
| H5 メモリを測れない | ○ | (5) で実測 |
| M1 logcli の指定 | ○ | 1,502 行中 1,502 行。同じ時刻 1,500 行も通り、`job`・`container_name` が残った。0 時ちょうどの扱いも数えと一致 |
| M2 片付けの順 | ○ | §4-1 の手順 |
| M3 数える式・変わる行 | × | 重大 4・5 |
| M4 止まりで黙る | ○ | 36 時間の警報を書いた。指標が無い場合は中 2 |
| M5 S3・S5 の基準 | ○ | §3 手順 5、K8 |
| M6 K7 は必ず× | ○ | 鍵の形の式で、リポジトリの当たり 0 件 |
| M7 deploy.yml の反映の段 | × | 重大 2（今ある `up -d` の扱いが無い）。検査の弱さは重大 1 |
| M8 試験の組み方 | ○ | K1 と `monitoring-check.yml` への追加 |
| L1 `90d` | ○ | `/config` は `retention_period: 90d` |
| L2 30d の書き換え | ○ | §4 |
| L3 同じ日に置く | ○ | §4 |
| L4 K10 は全部の日 | ○ | K10 |
| L5 消す API の呼び方 | ○ | §4-1。URL に付ける形で 403（`disabled` のとき） |
| L6 置き場の空き | ○ | K17 |

○ 15 件・× 4 件（H2・H4・M3・M7）。

## (2) 伏せる式 R1〜R11（promtail 3.6.11 の実行結果）

**設計の式のままでは、本番と同じ `-config.expand-env=true` で起動しない**（重大 1）。
下の 2 つの表は、`\\` を `\\\\` に直して「設計が意図した動き」にした版の結果。

### 1 回目に漏れた 11 の形

| # | 形 | 伏せた形 | 平文で残った形 |
|---|---|---|---|
| 1 | JSON を文字列にした password・token | ○ | — |
| 2 | 値に空白・カンマ・`&` | 引用符ありは ○ | 引用符なしの `password=abc&残り`・`password=abc,残り` は後半が残る。`"abc'残り"` と `"abc\\残り"` も後半が残る |
| 3 | `?`・`&` の無い `token=` | ○ | — |
| 4 | `invite_token=`・`refresh=` | ○ | — |
| 5 | `Authorization: Basic`・`Bot` | ○ | — |
| 6 | URL の道の中の札 | 伏せない（§2-3 の通り） | 40 文字未満の札は C2 でも数えられない |
| 7 | `%3F` で包んだ URL | `%3Ftoken=` は ○ | `%3Ftoken%3D値`（全部包んだ形）は残る |
| 8 | `META_TOKEN: EAA…` | ○ | — |
| 9 | URL のパスワードに `/`・`@` | 後ろが `/`・空白・行末なら ○ | ホストの後ろが `"`・`.`・`,` のとき、ホストに `_` があるときは**丸ごと残る** |
| 10 | `redis-cli -a` | ○ | `--requirepass 値` は残る（`docker-compose.yml:487` が使う指定） |
| 11 | Cookie の値 | ○ | `(b'cookie', b'sid=値')` は残る |

ほかに残った形: `DB_PASS=値`、`X-Hub-Signature-256: sha256=値`、`password 値`。

### 普通の行

| 変わった行（設計の「変わってよい 3 つ」以外） | 変化 |
|---|---|
| sudo の監査の行 `PWD=/home/ubuntu/salesanchor ;` | `PWD=***` |
| `http://backend:8000/api/users?email=someone@example.com` | `http://backend:***@example.com`（ポート・道が消える） |
| `csrf token: missing`・`Invalid token: expired`・`token_refresh: success` | 後ろの語が `***` |
| `authorization: required`・`cookie: missing` | 後ろの語が `***` |
| `password: str = Field(...)` | `str` が `***` |
| `?page_token=abc` | `***`（ページ送りの値） |

不変だった行: sshd の失敗・鍵ログイン、`max_tokens=4096`、celery の成功の行、nginx の open 失敗、traceback のファイルの行、`missing bearer token`。

## (3) 数える式 C1〜C3

| 確かめる点 | 結果 |
|---|---|
| 漏れに当たるか | × 上の「残った形」のうち、当たったのは `DB_PASS=`（C1）だけ |
| `redis://:値@redis`（利用者名が空） | × C3 は当たらない（`[^/\s@*]+` が 1 文字以上を求める） |
| 伏せた後の行に当たらないか | × `authorization: Bearer ***` に C1 が当たる（`Bearer` が 6 文字） |
| 普通の行に当たらないか | × C2 が SSH の鍵ログインの `SHA256:…`、API の道、ファイルの道、Git の 40 文字に当たる。C1 が `author: shingo-ops`・`auth: authentication_failed`・`passed=123456` に当たる |

## (4) 便1a の控えの引っ越し

| 試し | 結果 |
|---|---|
| 控えを写さず、新しい compose で `up -d`（`deploy.yml:570` の形） | × Loki の行が **100 → 200**（全部読み直し） |
| `docker stop` → `docker cp 旧:/tmp/positions.yaml .` → `docker volume create` → 一時の入れ物で置き場へ写す → `up -d` | ○ 1 行足して 101。重複 0。もう一度作り直しても 101 |
| 名前付きの置き場と `positions.filename` | ○ 成り立つ。Compose は「compose が作っていない置き場」の警告を出すが起動する |

手順そのものは成り立つ。設計に足りないのは、止める順番と、`deploy.yml` の今ある段の扱い（重大 2・中 1）。

## (5) Prometheus から Loki のメモリを取る

○。同じ compose の中で `loki:3100` を収集でき、`process_resident_memory_bytes` と `process_start_time_seconds` が取れた。
`docker-compose.monitoring.yml` はネットワークを指定していないので、本番でも名前で届く。
`prometheus.yml` はフォルダごと差し込みなので、置き直して reload すれば効く。

## (6) 指摘（重大）

| # | 指摘 | 根拠 | 直し方 |
|---|---|---|---|
| 重大 1 | **R2・R3 の `\\` で Promtail が起動しない。** `-config.expand-env=true`（本番の指定）は `\\` を `\` に変えるため、`[^"'\\]` が壊れて `missing closing ]` で終了する。**`-check-syntax` は同じ設定を「合格」と出す**。便1a の形の検査では止められず、作り直した後は再起動を繰り返して、監査の記録を含む全部の収集が止まる | 実行結果。[Promtail の configuration.md](https://github.com/grafana/loki/blob/v3.6.11/docs/sources/send-data/promtail/configuration.md) の注「expand-env では `\` を `\\` と書く」 | `\\` を `\x5c` に書き換える（expand-env の有無どちらでも同じに動くことを確認。書き出し側が YAML を直接読んでも意味が変わらない）。反映の段の検査は `-check-syntax` でなく、**本番と同じ指定の `-stdin -dry-run`** にする。起動の確認は「数十秒後も再起動 0 回」と「新しい行が Loki に届く」にする |
| 重大 2 | **控えを写す前に作り直される。** `deploy.yml:570` の `up -d --no-build --no-deps node-exporter promtail` は、`docker-compose.exporters.yml` が変わると promtail をすぐ作り直す。設計の新しい段はその後ろに置く形で、旧い入れ物はもう無い。`/tmp` の控えは失われる | `.github/workflows/deploy.yml:569-570`、(4) の 100 → 200 | 便1a の計画票に「570 行から promtail を外す（または引っ越しの段を 570 行の前に置く）」と書く。順番は「控えが置き場に無ければ: 旧を stop → cp → 行の数を確認 → 置き場へ写す → `up -d`。どこかで失敗したら旧を start して止める」。便1a の反映が失敗して前の版へ戻す場合、`deploy.yml:1366` の `up -d` で控えの無い構成に戻り、読み直しが起きる。これも扱いを書く |
| 重大 3 | **伏せ漏れが残る（H4）。** (2) の表。特に URL のパスワードの後ろが `"`・`.`・`,` の形は接続の失敗の文でよく出る。`--requirepass` は自社の指定 | 実行結果 | R5 を後ろの文字で縛らない形にする。例 `(?i)[a-z][a-z0-9+.-]*://[^:/\s@"']*:([^\s"'?#,]+)@[A-Za-z0-9._-]+`（`"`・`.`・`,`・`_`・`/`・`@`・`?email=` の見本は Python で期待通り。道に `@` がある URL は誤って伏せる。Promtail では未試験）。R10 に `--requirepass` を足す。R3 の値の区切りから `&`・`,` を外すかを決め、`%3D`・bytes の cookie・`DB_PASS` を足すか、§2-3 に「伏せない」と書く。(2) の残った形を K1 の見本に入れる |
| 重大 4 | **数える式が測定になっていない（M3）。** 漏れを見逃し、伏せた行と普通の行に当たる。このため K4・K14 は漏れがあっても通りうる一方、§3 手順 5 は SSH の鍵ログインやファイルの道で**毎日の書き出しを止める**。許可一覧は「名前・長さ・文字の種類」の組なので、名前の無い C2 は一覧にできないか、本物の鍵も通す。止まった日の解き方も無く、便3 が始められないか、便3 の後は 10 日で記録が消える | (3) の表 | C3 は利用者名を 0 文字以上にする。C1 は `Bearer`・`Basic`・`Bot` を飛ばして値を見る。C2 は対象を絞る（`/` を外す、`SHA256:`・Git・入れ物の番号を形で除く）。**書き出しは数える式の当たりで止めない**: 暗号化して置くことは必ず行い、当たりは件数を一覧に残して知らせる。止めるなら、誰が何日以内にどう解くかを書く。式の見本の試験を C1〜C3 にも置く（漏れに当たる・伏せた行に当たらない） |
| 重大 5 | **普通の行が壊れる。** sudo の監査の `PWD=` が消える（ADR-079・ADR-1024 の監査の行）。メール入りの URL はポートと道が消える。K2 は本番の形の 200 行を使うので不合格になる。**§4-1 は「R1〜R11 に当たる行」を消すので、sudo の行などが戻せない形で消える** | (2) の「普通の行」 | R3 の `pwd` は値が `/` で始まるものを除く別の式にする。R5 は重大 3 の形にする。`token:` などの後ろの語をどこまで変えてよいかを決め直す。§4-1 の消す対象は、R の当たりでなく「平文の鍵と確かめた形（Discord・URL の札・password）の絞り込み」にし、消す前に行数を見て PO の同意票に書く |

## 指摘（中）

| # | 指摘 | 根拠 | 直し方 |
|---|---|---|---|
| 中 1 | 控えを写す前に旧い入れ物を止める、と書いていない。動いたまま写すと、写した後に読んだ分が重なる。置き場へ写す具体的な方法も無い（旧い入れ物には置き場が付いていないので、`docker cp` だけでは入らない） | design.md 計画票の便1a、(4) | (4) の○の手順（stop → cp → volume create → 一時の入れ物で写す → up）を書く。置き場の名前は compose の project 名つきになるので、名前を固定する |
| 中 2 | 止まりの警報は、指標そのものが無いと黙る。pushgateway は保存の指定が無く、作り直すと値が消える。一度も成功していない場合も同じ | `docker-compose.monitoring.yml` の pushgateway（`--persistence.file` なし）、`alert_rules.yml:324` は `or absent(...)` を付けている | §1・便2b に `or absent(...)` を書き、指標が無い場合の試験も足す |

## 指摘（軽）

| # | 指摘 | 直し方 |
|---|---|---|
| 軽 1 | §2-1 の表の式は、`|` が `\|` になっていないので、GitHub の表の表示で列が割れる。写し間違いの元 | 式は表の外のコードの枠に 1 本ずつ書く |
| 軽 2 | 戻すまでの日数が、design.md は「7 日」、ADR-1097 は「8 日」 | そろえる |
| 軽 3 | K5・K15 の 205MB は、単位（MB か MiB）と今の値が書いていない。このクラウドのほぼ空の Loki でも約 149,000,000 バイトだった | 便0.5 の後に今の値を数日取り、バイトで線を書く |

## 未確認

| 項目 | 理由 |
|---|---|
| 本番の記録の行で、伏せる式がどこまで当たるか・漏れるか | 本番の行は見ていない。試しは偽の行 |
| C1〜C3 の Go・LogQL での動き | Python の re で試した |
| 重大 3 の直しの例が Promtail で同じに動くか | Python で試しただけ |
| prod1 の Docker・Compose の版、project 名と置き場の名前 | 本番に触れていない |
| prod1 の今の `positions.yaml` の大きさと、引っ越し中に止まる時間の影響 | 同上 |
| prod2 の作業係の利用者・docker・age・logcli・書ける場所 | 便0 の対象 |
| 90 日を超えた分の実際の削除、消す依頼の実際の削除 | 手元では設定と 403 まで |
| 1 日分の書き出し中の Loki のメモリと時間 | 本番でしか測れない |
| age の暗号化と復号、`retrieve.sh`・台帳 | 道具がまだ無い |

## 出典

- https://github.com/grafana/loki/blob/v3.6.11/docs/sources/send-data/promtail/configuration.md （expand-env と `\\` の注）
- https://github.com/grafana/loki/releases/tag/v3.6.11 ・ https://github.com/grafana/loki/releases/tag/v3.7.2
- `.github/workflows/deploy.yml:569-570`・`:1366`、`docker-compose.yml:487`、`docker-compose.monitoring.yml`、`monitoring/prometheus/alert_rules.yml:324`
