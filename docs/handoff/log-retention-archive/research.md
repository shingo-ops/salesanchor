# 記録の保管期間と別保管 外部事例調査

- 調査日: 2026-12-28（指示1: 調査モード。コードは変えていない）
- 題材: Grafana Loki 3.7（単体・ファイル保存・VPS 1台）＋Promtail
- やりたいこと: (a) すぐ見られる場所は90日だけ (b) 古い記録は同じ VPS の別の場所へ移し公開鍵で暗号化、秘密鍵はサーバー外 (c) 送る前と保管前に鍵・パスワードの形を伏せる (d) 取り出しは毎回許可と記録

## 0. 出典の確認度（先に読む）

| 印 | 意味 |
|---|---|
| ◎ | 出典の本文を開いて確認した（取得ツールの要約を読んだ） |
| △ | 検索結果の要約のみ。本文は開いていない。使う前に原文の確認が必要 |

- `grafana.com`・`github.blog`・`about.fb.com` はこのクラウドから開けなかった（名前解決の失敗。環境のネットワーク許可が必要）。それ以後は新しい外部サイトを開くのをやめた。
- GitHub の個人リポジトリの事例は小規模な現場の記録で、第三者の検証はない。

## 1. 成功事例

| # | 誰が | いつ | どこで | 何を | なぜ（成功要因） | どうやって | いくら/どれだけ | 出典 |
|---|---|---|---|---|---|---|---|---|
| S1 | homelab の管理者 | 2026-11-23〜24 | 自宅サーバーの Loki | 効いていなかった30日保管を有効化 | compactor の設定欠落が原因と特定。反映後に容量と最古の行を確認 | compactor を足し retention を有効化（10分ごと・削除は2時間後） | chunks 3.8G → 903M（約2.9GB減） | ◎ [homelab#546](https://github.com/LucasSantana-Dev/homelab/issues/546) |
| S2 | siutsin/otaru | 2026-12-24 | k3s＋Fluent Bit → Loki | 送る前に鍵・パスワード・秘密鍵・URL 内の認証情報を伏せる | 偽の鍵で試験し、実ログで誤って伏せないことも確認 | 送信前フィルタ＋試験コマンド `make test-redaction` | 直近 21,157 行で誤置換 0 | ◎ [otaru#5289](https://github.com/siutsin/otaru/pull/5289) |
| S3 | thaynes43/haynes-ops | 2026-12-15 | Traefik の記録＋Promtail | URL の問い合わせ部分の認証情報を伏せる | 適用前に `-dry-run` で複数の見本を通した | Promtail の置き換え段（対象コンテナ限定） | 17行・29行の見本で漏れ 0。別の32行では対象外の3件が残った。適用後の確認結果は記載なし | ◎ [haynes-ops#5291](https://github.com/thaynes43/haynes-ops/pull/5291) |
| S4 | MattClarke131/project-seeds | 2026-11-20 ほか | k8s の Promtail | URL の apikey・passkey を伏せる | 見本の試験と、実際の行の確認。漏れた形を後続 PR で追加 | `replace` 段を計6段 | 偽の鍵6形式で試験し、保存された鍵入り5行すべて伏せ済み（漏れ0） | ◎ [project-seeds#412](https://github.com/MattClarke131/project-seeds/pull/412) |
| S5 | Trellix | 2025-09-19 | Amazon OpenSearch | 古い記録を安い層（UltraWarm）へ自動で移す | 一定の日数を過ぎた記録を自動で移す方式 | 段階保管（移す日数は未確認） | 費用 35% 減（2024年第3四半期時点。保管費か原価全体かは出典で揺れる） | △ [AWS ブログ](https://aws.amazon.com/blogs/big-data/trellix-achieved-35-cost-savings-and-enhanced-security-with-amazon-opensearch-service) |
| S6 | 匿名（DEV 投稿） | 公開日未確認 | 自社の記録基盤（詳細なし） | 量と費用の削減 | 段階保管に加え、不要な行を捨てた（段階保管だけの効果ではない） | 絞り込み＋段階保管 | 2TB/日→400GB/日、月 $12,000→$3,600 | △ [DEV](https://dev.to/samson_tanimawo/log-management-at-scale-how-we-cut-costs-70-without-losing-signal-1k1j) |

## 2. 失敗事例

| # | 誰が | いつ | どこで | 何を（失敗） | なぜ（失敗要因） | どうやって起きた／対処 | いくら/どれだけ | 出典 |
|---|---|---|---|---|---|---|---|---|
| F1 | Loki 利用者 | 2023-01-31 | EKS・S3・Loki 2.6.1 | 削除を有効にしたら過去の索引が消えた（消えすぎ） | `retention_period: 0s` を無期限と思ったが、当時の既定は744時間 | 索引の作り直し手段なし | 7か月分が検索不能 | ◎ [loki#8359](https://github.com/grafana/loki/issues/8359) |
| F2 | Loki 利用者 | 2024-05-30 | k8s・MinIO | 期限を超えた記録が消えない | 古い方式（boltdb-shipper・table_manager）と設定の食い違い | 解決せず「非推奨」で終了（2026-10-02） | 期限24時間の設定。別の利用者は30日設定で4月分が残存 | ◎ [loki#13072](https://github.com/grafana/loki/issues/13072) |
| F3 | cv-software-factory | 2026-10-17 | クラスタの Loki | 7日保管が一度も効かず全部残った | compactor の retention が無効 | 有効化と `delete_request_store` の設定 | 4Gi 中 227M、約43万行/日 | ◎ [#381](https://github.com/mrogan/cv-software-factory/issues/381) |
| F4 | Grafana Labs の協力者が起票 | 2023-11-02（2025-06 に分析追記） | SSD 構成の Loki | 削除予定の目印が失われ、塊が残り続ける（容量） | 目印が各機の手元ディスクだけにある | 未解決。単体構成＋永続ディスクは影響なし | 想定例: 300GiB のうち約200GiB が残る | ◎ [loki#11119](https://github.com/grafana/loki/issues/11119) |
| F5 | Loki 利用者 | 2026-05-03 | 不明 | compactor のメモリが増え続ける | `retention_period: 0` で全期間の表を走査 | 終了（修正の中身は未確認） | 数値なし | ◎ [loki#21755](https://github.com/grafana/loki/issues/21755) |
| F6 | NOUS-Research-Assistant | 2026-04-23 | 控えの脚本（openssl。age ではない） | 暗号化した控えが復号できない作り | 鍵を包む乱数鍵を保存せず捨てた | 合言葉方式に直し、未設定なら中止 | 被害量は数値なし | ◎ [#378](https://github.com/goodwiins/NOUS-Research-Assistant/issues/378) |
| F7 | haynes-ops（S3 の元） | 2026-12-15 | Traefik の記録 | 鍵入りの URL がそのまま Loki へ | 問い合わせ部分と Referer を無加工で保存 | S3 の置き換えを追加。古い行は90日で消えるのを待つ。鍵の入れ替えはしていない | 24時間で40行（1種類だけの数） | ◎ [haynes-ops#5291](https://github.com/thaynes43/haynes-ops/pull/5291) |
| F8 | project-seeds（S4 の元） | 2026-11 | Promtail | 最初の置き換えを漏れた形があった | 鍵が `?apikey=` でなく URL の道の中にある形を想定せず | 後続 PR で段を追加。保存済みの行は別に削除が必要 | 29行が保存された | ◎ [project-seeds#412](https://github.com/MattClarke131/project-seeds/pull/412) |
| F9 | Alloy 利用者 | 2026-10-02 | Alloy 1.20.0 `loki.secretfilter` | 伏せる部品が黙って働かない | 2つ同時に設定を読むと片方が止まる（原因は推定・未解決） | 1つに統合すると 48/48 を伏せた | 本番で 28件中26件が素通り | ◎ [alloy#7293](https://github.com/grafana/alloy/issues/7293) |
| F10 | market-pulse-bot | 2026-09-28 | 公開の GitHub Actions 記録 | Discord Webhook の鍵が平文で公開 | HTTP ライブラリが URL 全体を記録し、組み直した URL が自動伏せと一致しなかった | 記録の抑止・伏せる整形器を追加。Webhook の作り直しと記録削除が必要 | 数値なし | ◎ [PR#15](https://github.com/Almoon-D/market-pulse-bot/pull/15) |
| F11 | tj-actions 利用者 | 2025-03 | 公開の CI 記録 | 秘密が記録に出力 | 二重 base64 で、完全一致の伏せをすり抜け | 部品が乗っ取られた | 「数十件」（正確な数値なし） | △ [事例](https://www.native.security/attack-reviews/tj-actions-2025) |
| F12 | Twitter | 2018-05-03 | 社内の記録 | パスワードが平文で記録 | 変換（ハッシュ化）前に書き出す不具合 | 修正し全利用者に変更を呼びかけ | 約3.3億は全利用者数。該当数は非公表 | △ [CBS](https://www.cbsnews.com/amp/news/twitter-passwords-glitch-today-2018-05-03) |
| F13 | Facebook（Meta） | 2019-03-21 公表、2024-09-27 制裁 | 社内の記録・保管 | パスワードを平文で保存 | 記録への出力を長年見逃した | 通知。アイルランド当局が制裁 | 匿名情報で2億〜6億人（会社は未確認）。制裁金 €91M | △ [Krebs](https://krebsonsecurity.com/2019/03/facebook-stored-hundreds-of-millions-of-user-passwords-in-plain-text-for-years/)・[DPC](https://www.dataprotection.ie/en/news-media/press-releases/DPC-announces-91-million-fine-of-Meta) |
| F14 | GitHub | 2018-05 | 社内の記録 | 再設定時のパスワードが平文で記録 | 不具合 | 対象者へ通知 | 該当数は数値なし | △ [記事](https://www.infosecurity-magazine.com/news/plain-text-password-problem-for/) |
| F15 | GitHub（npm） | 2022-05-26 | 社内の記録基盤 | npm の鍵・一部のパスワードが記録に混入 | 受け取った認証情報を消さずに記録 | 記録を削除し伏せを改善 | 該当数は数値なし | △ [GitHub](https://github.blog/2022-05-26-npm-security-update-oauth-tokens/) |
| F16 | Travis CI | 2022-06 | 公開の CI 記録 | 過去の記録から鍵が取り出せた | 平文の記録を API で誰でも参照できた | 調査会社（Aqua）が公表。鍵の入れ替えを推奨 | 約800万件の見本に秘密約73,000件 | △ [Aqua](https://www.aquasec.com/blog/travis-ci-security/) |
| F17 | Okta | 2023-10 発覚、2023-11 原因報告 | 問い合わせ窓口に添付された通信記録（HAR） | 中のセッション鍵が悪用された | 添付記録を伏せずに保管。窓口の専用アカウントが悪用 | 鍵の失効・扱いの見直し | 134社（1%未満）のファイルに到達 | △ [Okta](https://sec.okta.com/articles/2023/11/unauthorized-access-oktas-support-case-management-system-root-cause/) |
| F18 | Logz.io | 2026-12-20〜22 | 記録を預かるサービス | 盗まれた API 鍵で顧客の記録に到達 | 記録に鍵が混じると、記録の漏れが鍵の漏れになる。根本原因は未公表 | 全 API 鍵を失効。顧客に記録内の鍵の入れ替えを依頼 | 件数は数値なし。開始時刻は出典で食い違う | △ [記事](https://hol.org/blog/logzio-api-token-log-search-breach) |

## 3. 件数

| 区分 | 件数 | うち数値あり |
|---|---|---|
| 成功 | 6 | 6 |
| 失敗 | 18 | 10（F1・F2・F3・F4・F7・F8・F9・F13・F16・F17） |
| 合計 | 24 | 16 |

本文を確認した事例（◎）は成功4・失敗10。F4 の数値は起票内の想定例で、実測ではない。

## 4. 項目ごとの要点

| 項目 | 分かったこと | 事例が足りないところ |
|---|---|---|
| (1) 削除の有効化 | 公式文書: `compactor.retention_enabled` が無いと永久に残る。`delete_request_store` が必須。索引は24時間単位。期間の変更は保存済み全部に適用され、消したものは戻らない（◎ [retention.md](https://github.com/grafana/loki/blob/main/docs/sources/operations/storage/retention.md)） | compactor のメモリを数値で示した事例は見つからず |
| (2) 段階保管 | 費用減の例はあるが、クラウドの保管層の話 | Loki を1台で「熱い／冷たい」に分けた実測事例は見つからず。失敗事例も見つからず |
| (3) 公開鍵の暗号化 | age は `-r` を重ねると複数の宛先に暗号化でき、各自が単独で復号できる。復号には秘密鍵が必須（◎ [age](https://github.com/FiloSottile/age)） | age・GPG で記録を保管した実例と、鍵紛失の公開事故報告は見つからず（F6 は作りの欠陥で openssl） |
| (4) 伏せ | 正規表現方式は想定外の形を漏らす（F8・F9・F11）。偽の鍵で試験し、適用後に検索で確かめる形が多い | Vector の実例は解説記事のみ |
| (5) 漏洩事故 | 「記録に書いてしまう」事故は大手でも起きている（F12〜F18） | 多くは該当数が非公表 |

## 5. 自社への当てはめ

### 写しで確認した現状（`origin/release/log-retention-archive` の先頭）

| 事実 | 場所 |
|---|---|
| `retention_period: 30d` はあるが `compactor` の節が無い（F3 と同じ形。30日も効かない） | `monitoring/loki/loki-config.yaml` |
| 索引は24時間単位・TSDB（削除を有効にする条件は満たす） | 同上 |
| Promtail に鍵・パスワードを伏せる段が無い | `monitoring/promtail/promtail.yml` |
| Promtail の像は `3.6.11`、Loki は `3.7.2` | `docker-compose.exporters.yml`・`docker-compose.monitoring.yml` |
| `auth_enabled: false` で、Loki の3100番を `"3100:3100"` で公開する指定 | 同上（外から届くかは防火壁次第。未確認） |

本番で実際に動いている設定は確認していない。

### 効く点

| 効くこと | 根拠 |
|---|---|
| compactor を足し `retention_enabled: true`・`delete_request_store: filesystem`・`retention_period: 2160h`（90日）にすれば期限が効く見込み | S1・F3・公式文書 |
| 目印の置き場を永続ボリューム内にする。単体構成なので F4 の切り替わり問題は受けにくい | F4 |
| 送る前の伏せ（Promtail の `replace`、移行後は Alloy）は実績がある。Discord Webhook の形を必ず含め、`/api/v10/` 付きの形も見る | S2〜S4・F10 |
| 偽の鍵の見本で試験し、適用後に LogQL で漏れ0件を確かめる | S3・S4・F9 |
| サーバーには公開鍵だけを置く。宛先を2つ（常用と予備）にし、秘密鍵はサーバー外の2か所に置き、年に数回の復号訓練をする | F6・age の仕様 |

### 効かない点・注意

| 注意 | 理由 |
|---|---|
| **削除を有効にする前に、古い記録の控えを取る** | 最初の実行で90日より古い分が消え、戻らない（S1 の注意・公式文書・F1） |
| `retention_period` に `0`・`0s` を使わない | 版で意味が違い、事故の例がある（F1・F5） |
| 確認した範囲では、Loki に「古い分を暗号化して別の場所へ移す」機能はない（推測を含む） | 削除より前に書き出す別の仕事（例: 日ごとに取り出し→伏せ→圧縮→age）が要る。書き出しの方法と、失敗した日に削除が先に走らない仕組みは設計で決める |
| すでに残っている鍵入りの行は、伏せの追加では消えない | F7・F8。該当の Webhook の作り直しが先。行の削除は削除要求の機能（retention 有効が前提） |
| 保管前にも伏せが要る | 既存の記録は伏せていない状態で入っている |
| 送る前の伏せでは、元の場所（Docker のログ・`/var/log`）の平文は残る | 元のログの保管期間と権限も別に決める（現状は未確認） |
| 伏せは完全ではない | F8・F9・F11。アプリ側で出力しないことも併せる |
| 同じ VPS 内の別の場所は、VPS の故障や乗っ取りによる削除には効かない | 暗号化は読まれるのを防ぐだけ（一般論） |
| (d) 取り出しの許可と記録は、Loki・Grafana の画面や3100番から直接読める経路には効かない | 90日以内の記録は許可なしで読める。必要なら別に閉じる |
| Promtail は 2026-03-02 にサポート終了（△ [Grafana 文書](https://grafana.com/docs/loki/latest/send-data/promtail/)） | 伏せを Promtail に書くか、先に Alloy へ移るかを決める。Alloy の伏せ部品には F9 の未解決の不具合がある |

## 6. 調べられなかった項目

- compactor のメモリ使用量を数値で示す事例
- Loki 単体・1台で段階保管した実測事例と、段階保管の失敗事例
- age・GPG で記録を保管した現場の事例と、鍵紛失の公開事故報告
- Vector の置き換えの実例
- `grafana.com`・`github.blog`・`about.fb.com` の原文（ネットワーク許可が必要）
- (d) 取り出しの許可と記録の外部事例（調査項目に無いため調べていない）
- 本番の実際の設定・容量・残っている鍵入りの行の数（本番には触れていない）
