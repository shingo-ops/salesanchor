<!-- バッククォート内のパスはリポジトリルートからのフルパスのみ（ゲートが実在確認する）。
     このPRに含まれないファイル・リポジトリ外のパスはバッククォートを付けない。
     守り手: はファイルパスか「人手で守る」のみ -->
# Phase 3 設計 — 記録（ログ）の保管 90 日・鍵の伏せ字・古い記録の暗号化した別保管

**対象ADR**: ADR-1097（本 PR で Proposed として起案。ADR-080:154 の保管期間の行と `monitoring/tokens.yml` の loki の値を置き換える）  
**recon**: `docs/handoff/log-retention-archive/recon.md`  
**外部事例**: `docs/handoff/log-retention-archive/research.md`（成功 6・失敗 18、数値つき 16）  
**設計審査**: `docs/handoff/log-retention-archive/architect-review.md`（1 回目 REVISE・重大 5／中 8／軽 6 → 第 2 版で反映）、`docs/handoff/log-retention-archive/architect-review-2.md`（2 回目 REVISE・重大 5／中 2／軽 3 → 第 3 版で全件反映）、`docs/handoff/log-retention-archive/architect-review-3.md`（3 回目 REVISE・重大 3／中 6／軽 2 → 第 4 版で全件反映）、`docs/handoff/log-retention-archive/architect-review-4.md`（4 回目 REVISE・重大 4／中 5／軽 3 → 第 5 版で全件反映）、`docs/handoff/log-retention-archive/architect-review-5.md`（5 回目 REVISE・重大 2／中 4／軽 1 → 第 6 版で全件反映）、`docs/handoff/log-retention-archive/architect-review-6.md`（6 回目 REVISE・重大 1／中 3／軽 5 → 第 7 版で全件反映）、`docs/handoff/log-retention-archive/architect-review-7.md`（7 回目 **APPROVE**・軽 4 → 第 7.1 版で反映。§10）  
**日付**: 2026-12-31（第 8.7 版。便2a の試しの前に K5 の基準値を測ったら、直近 3 日の Loki のメモリの最大が 272,977,920 バイトで、止める目安の 214,748,364 バイトを超えていた。prod2 では Loki がメモリ不足で 2 回落ちていた（§11）。決めておいたとおり試しをせずに設計へ戻り、Loki のメモリの上限を 256M から 512M に上げる便2a-M を足した（計画票・§6・§8・K23）。K5 の目安は上限 512M の 80% の 429,496,729 バイトにした。カード `docs/handoff/log-retention-archive/card-bin2a-m.md`。PO 2026-12-31「1」）／2026-12-31（第 8.6 版。便0 の実物（実行 52256222000）で §3 の置き場と道具の入れ方を確定した。`/var/lib` は作業係が書けず sudo にパスワードが要るため、置き場を作業係の家の `/home/ubuntu/salesanchor-log-archive` にした。age 1.4.0 と logcli 3.7.2 の版とハッシュを公式の配布物で決めた。K17 は変更なしで○（§11）。便2a のカード `docs/handoff/log-retention-archive/card-bin2a.md` を書いた）／2026-12-31（第 8.5 版。PO が便P の鍵を 2 本作った。鍵の置き場を PO の決めた形（Mac のファイルと Google Keep）に書き直し（§1-1）、公開鍵 2 本を `monitoring/log-archive/recipients.txt` に置いた。PO 2026-12-31「3→保管した後にGoogle keepに入れる」「2」）／2026-12-31（第 8.4 版。便P の手順書 `docs/handoff/log-retention-archive/runbook-binp-keys.md` を書いた。鍵の種類を age 1.4 の標準の量子計算機に強い形にし（§1-1）、K7 の秘密鍵の形の式をその形にも当たるように直した）／2026-12-30（第 8.3 版。便1b の K4 を本番で 24 時間数えた結果を §11 に記した。鍵ではない表の名前の形 3 行を §2-2 の許可一覧に足して 9 形にした）／2026-12-29（第 8.2 版。R8 の名前に `code_verifier` を足し、便1b のカード `docs/handoff/log-retention-archive/card-bin1b.md` を書いた。§10 低2）／2026-12-29（第 8.1 版。§2-1 に R19、§2-2 に受付の記録の頼まれた道の中の当たりの扱いと許可一覧の 6 形を足した。PO 2026-12-29「1」）／2026-12-28（第 8 版。§2-2 の前の部分の伏せ方は第 7.3 版。設計審査 7 回目 APPROVE の後、prod1 の実物で控えの数え方を 1 点だけ直した。§1-3）  
**担当**: Planner（Opus）。状態: 設計審査済み（7 回目で通過）・PO の実装の了承済み（2026-12-28「1」）・便0〜便1b 済み・便P 済み（鍵 2 本は PO の手元。公開鍵はリポジトリ。2026-12-31）・便2a のカード発行と合流（2026-12-31）・便2a-M のカード発行（2026-12-31。PO「1」）

---

## 0. 目的と成功条件（PO の言葉から）

PO の願い（2026-12-28 の会話の要約）は次の 4 点。

- すぐ見られる所は 90 日だけにする。
- 古い記録は分けて、簡単には見られない所へ移す。
- 90 日以内も、鍵やパスワードは伏せて表示する。
- 同じ VPS でも、ログインを破られただけでは中身を手に入れられないようにする。

| # | 成功条件（○×で判定） |
|---|---|
| S1 | Grafana で 91 日より前を検索すると 0 行。90 日以内は今まで通り見られる |
| S2 | 90 日より古く 1095 日以内の記録は、1 日も欠けずに別保管にある（日ごとの行数が Loki で数えた数と一致）。1095 日より古いファイルは 0 個（PO 2026-12-28「3年分行ける？いけるなら3年分で進める」で 3 年で消すと決定） |
| S3 | 90 日以内の記録にも、別保管の中にも、パスワード・鍵が平文で 0 行（「数える式」§2-2 で 0、または当たりが全部「鍵ではない」の一覧に入る） |
| S4 | すぐ見る用の鍵（Grafana の鍵・読み取り専用の SSH の鍵）では、別保管の中身を読めない |
| S5 | 別保管を開けるのは PO の許可があるときだけで、開けた記録が残る |
| S6 | 別保管は prod2（同じ VPS）に置き、開ける鍵はサーバーの外にだけある。サーバーに入られても、それだけでは読めない |

---

## 外部・過去事例の参照と我々への応用

出典・数値の全文は research.md にある。ここには設計に効いたものだけを書く。

- S1 自宅サーバーの Loki（homelab、2025）: retention を入れて置き場が 3.8G → 903M。→ 応用: retention を入れれば消える。ただし入れる前に書き出す（F1）。
- F1 Loki#8359: `retention_period: 0s` で 7 か月分の索引が消えた。→ 応用: 期間は `2160h` と明記し、0 や空は使わない。消す設定（便3）の前に、毎日の書き出しと欠けの見張りを動かし終える（第 2 版で順番を直した。審査 H1）。
- F2・F3: retention を書いたのに消えなかった（compactor が無効）。F3 は我々と同じ形（recon §3）。→ 応用: `retention_enabled: true` と `delete_request_store` を両方入れ、`/config` を読んで効いたことを確かめる（K9）。
- F5: compactor のメモリ不足。→ 応用: Loki の上限は 256MB（recon §2。第 8.7 版で 512M に上げる。便2a-M）。Loki のメモリを Prometheus で取る道を先に作り（便0.5。審査 H5）、上限の 80% を超えたら戻す。
- S2 otaru（Fluent Bit）: 21,157 行で誤った置き換え 0。S3 haynes-ops: 試しの見本で漏れ 0。→ 応用: 伏せ字は「偽の鍵を入れた見本で 100% 伏せる・普通の行は 1 文字も変えない」を試験の基準にする。
- F9 Alloy の secretfilter: 28 件中 26 件を素通し。→ 応用: 出来合いの判定に頼らない。我々の実物に出た形（recon §8）と審査で漏れた 11 の形（審査 H4）を、式と試験の見本に入れる。伏せる式とは別の広い「数える式」で漏れを数える。
- F7・F8・F10: 鍵入りの URL が記録に入った（24 時間で 40 行、29 行、httpx 経由の Discord の鍵）。F10 は我々の PR #5979 と同じ形。→ 応用: 送る前（Promtail）で伏せる。書き出すときにもう一度伏せて数える（二重）。
- F6: 暗号化した控えが開けなかった。→ 応用: 開ける鍵は 2 つ（主・控え）にする。3 か月ごとに開ける練習をする（K8）。
- F11〜F18（tj-actions・Twitter・Facebook・GitHub・Travis・Okta・Logz.io）: 記録に残った平文の鍵が漏れの元。F11（tj-actions）は**公開リポジトリの作業の記録**に鍵が出た事故。→ 応用: 平文を残さない（S3）。読める人を分ける（S4・S5）。prod2 の作業は行の中身を作業の記録に出さない（§3-1。審査 H3）。
- 過去事例（社内）: PR #5979（celery の記録の Discord の鍵の伏せ字）と `docs/handoff/redis-log-mask/design.md`（redis の URL を `***`）。今回の数え（recon §8）では、redis の 273 行は全部伏せ済みだった。同じやり方を、記録の集め口（Promtail）で全部の係にかける。
- 過去事例（社内）: `.github/workflows/deploy.yml:580-661` の nginx の作り直し（ADR-137）。`git reset --hard` で設定ファイルが入れ替わると、差し込んだ設定は古いまま残る。そのため作り直しが要る。Promtail も同じ単一ファイルの差し込み（`docker-compose.exporters.yml:88`）なので、同じ形（検査 → 作り直し → 確認）を使う（審査 M7）。
- 該当事例が無いもの: 1 台の Loki で「90 日＋暗号化した別保管」を組んだ事例は見つからなかった（research.md 未解決）。そのため成功の証明には外部事例を使わない。下の受け入れ基準を本番で測って判定する。

---

## 1. やること（変更前 → 変更後）

| 部品 | 今（recon） | 変更後 |
|---|---|---|
| Promtail の読んだ位置の控え | 入れ物の中の /tmp/positions.yaml（`monitoring/promtail/promtail.yml:8-9`）。作り直すと消え、記録ファイルを最初から読み直して全部を「今の時刻」で送り直す（審査 H2） | 名前付きの置き場（docker の volume）に移す。移すのは 1 回だけ。今の控えを引き継いでから作り直す（便1a） |
| Promtail の伏せ字 | 無い（`monitoring/promtail/promtail.yml`） | 4 つの係すべての最後に `replace` の段（§2-1 の 19 本）。送る前に伏せる（便1b） |
| Promtail の反映 | `.github/workflows/deploy.yml:570` は `up -d` だけ。設定ファイルが変わっても作り直さない | `.github/workflows/deploy.yml:570` から promtail を外し、promtail 専用の段を足す（§1-3）: 本番と同じ指定で `-stdin -dry-run` → 控えの引っ越し（1 回目だけ）→ 作り直し → 起きているか確認。戻しの段（`.github/workflows/deploy.yml:1366`）からも外す（便1a） |
| Loki のメモリの測り方 | 無い（cAdvisor は無効。`monitoring/prometheus/prometheus.yml:74-77`。Loki は収集の対象外） | Prometheus に `loki` の収集を足す（`process_resident_memory_bytes`・`process_start_time_seconds`）（便0.5） |
| 古い記録 | Loki に入ったまま | 1 日 1 ファイルに書き出す → もう一度伏せる → 数える式で数える（当たっても止めず、件数を残して知らせる）→ 圧縮 → **PO の公開鍵で暗号化** → prod2 の別の置き場へ |
| 毎日の書き出し | 無い | prod2 の GitHub の作業係が毎日、「80 日前より古くて一覧に無い日」を全部書き出す（便2b。**消す設定の前**） |
| 欠けと止まりの見張り | 無い | 欠けの日数・最後に成功した時刻・数える式の当たりの件数を pushgateway に送る。欠け 1 日以上、36 時間成功なし、値が無い（pushgateway が入れ直しで空になった場合も）、当たり 1 件以上で警報（便2b。`or absent(...)` の形） |
| Loki の保管期間 | 消えない（`retention_enabled: false`。`limits_config.retention_period: 30d` は書いてあるが効いていない。recon §3） | 90 日（`retention_period` を `30d` から `2160h` に**書き換え**、compactor を有効にする）（便3） |
| Loki の消す API | 今は使えない（retention 無効のため） | `deletion_mode: disabled` で常に閉じる。一度だけの掃除のときだけ開け、処理が済んでから閉じる |
| 開ける道 | — | PO の Mac で、PO だけが持つ秘密鍵で開ける。開けるたびに台帳に記録を残す |

### 1-1. 置き場と鍵の分け方（S4・S5・S6 の要）

- 暗号化には age を使う。age は公開鍵で閉じ、秘密鍵でしか開けられない道具。閉じるときは公開鍵だけで足りる。公開鍵は人に見せてよい値なので、リポジトリに置く。
- 鍵の種類は、age 1.4 が何も指定しないときに作る量子計算機に強い形（ML-KEM-768 と X25519 の組み合わせ。公開鍵は `age1pq1` で始まり、秘密鍵は `AGE-SECRET-KEY-PQ-1` で始まる）にする（第 8.4 版）。理由: 別保管は 3 年置き、今の形（X25519 だけ）は age の説明書が「将来の量子計算機に対して安全ではない」と書いている。閉じる側には age 1.3.0 以上が要るので、便2a で prod2 に入れる版は 1.3.0 以上を選ぶ（prod2 には今 age が無い。便0 の実行 52256222000 の記録 `cmd_age=no`）。2 本の鍵は同じ形にそろえる（形を混ぜると age は `incompatible` で止まる）。根拠と弊害は `docs/handoff/log-retention-archive/runbook-binp-keys.md` §4。
- 秘密鍵は 2 本作る（主・控え）。置き場は PO が決めた（2026-12-31。第 8.5 版）。2 本とも PO の Mac のファイル（~/.age/salesanchor-log-archive/ の main.txt と backup.txt。手順書 §3(5) の控えのファイルを消す手順は行わない）と、PO の Google Keep のメモ 2 つ（題名「Sales Anchor 記録の別保管の鍵（主）」「同（控え）」）に置く。Google Keep に入った中身が正しいことは、PO が `!` でメモの本文から公開鍵を作り直し、recipients.txt の 1 行目・2 行目とそれぞれ一致（どちらも `1`）で確かめた。**どちらもサーバー・GitHub・AI の手元には置かない**。鍵は PO 本人が `!` で作った。AI は秘密鍵の値を見ない。
- 鍵の置き場の弱み（第 8.5 版。PO に伝えたうえで PO が選んだ）: Google のアカウントに入られると、2 本とも読まれ、別保管を開けられる。Mac と Google Keep の両方が同時に使えなくならない限り、鍵はなくならない。→ 対策: Google のアカウントの 2 段階の確認を PO がオンにしておく（PO 2026-12-31「1」でオンと確かめた。第 8.6 版）。Google Keep の中身が Google 側でも読めない形で保存されるかは確かめていない（未確認）。
- prod2 の置き場には 2 つだけを置く。暗号化したファイル（中身は読めない文字の並び）と、日ごとの行数・ハッシュ・数える式の件数の一覧（中身は含まない）。
- このため、次のどの場合でも別保管の中身は読めない（S4・S6）。prod2 に入られた場合。Grafana の鍵を盗まれた場合。読み取り専用の鍵を盗まれた場合。
- 開けるには PO の秘密鍵が要る（S5）。開けた記録は §5 の手順で残す。

### 1-2. 守れないこと（正直に書く）

- prod2 の root（管理者）になられると、別保管のファイルを**消す**ことはできる。読むことはできない。消されないようにするには、別の場所への控えが要り、費用がかかる。本件の範囲外とし、§9 に選択肢として残す。
- prod2 の作業係（GitHub の self-hosted）の利用者で動く他の作業も、別保管を消せる。さらに 3100 の口から、伏せる前の生の記録を読める。作業係の利用者になられることは、prod2 の利用者になられることと同じ重さとして扱う。
- prod2 の root になられると、Loki の 90 日以内の記録は読める。90 日以内は「すぐ見られる所」なので、これは願いの通りの分け方。
- 90 日以内の記録は、Grafana を見られる人は全員読める。だから伏せ字（S3）で守る。
- 開けた記録（S5）は、手順と台本で守る。PO が台本を使わずに `age -d` を直接打つと、台帳には残らない。これは仕組みでは止められない（秘密鍵は PO の手元にあるため）。
- 伏せないと決めた形もある（§2-3）。その形は数える式で見張り、件数を毎週数える。

### 1-3. 便1a の反映の段（`.github/workflows/deploy.yml`。審査 2 回目 重大1・重大2・中1、審査 3 回目 重大1・重大2・中1・中4・中5・軽1・軽2）

今の `.github/workflows/deploy.yml:570` は `docker compose up -d --no-build --no-deps node-exporter promtail` で、compose の定義が変わると promtail を**先に作り直す**。そこで控えが消える（審査 2 回目で 100 行 → 200 行の読み直しを確認）。また、失敗したときの戻しの段（`.github/workflows/deploy.yml:1366` の `docker compose up -d --no-build --remove-orphans`）も、全部の係を起こすので promtail を作り直す。

第 4 版で直したこと（審査 3 回目）:
- 設定のファイルだけが変わったとき、`docker compose up -d --no-deps promtail` は作り直さない（1 つのファイルを取り付ける形のため、compose は変わったと見ない）。そのため便1b の伏せ字が効かないまま、確かめは通っていた。→ 入れ物の中の設定と、手元の設定の指紋（sha256）を比べ、違えば `--force-recreate` で作り直す（`.github/workflows/deploy.yml:661` の nginx と同じ）。
- promtail の段が「Deploy to VPS」の中で失敗すると、後ろの段（DB の移行を含む）が飛ぶ。backend は先に切り替わっている。prod2 が止まっているだけで反映全体が壊れる。→ 別の段にし、移行・smoke・Finalize の後に置く。`continue-on-error: true` と、最後の「失敗なら止める」段を付ける（nginx の形。`.github/workflows/deploy.yml:600-603` と `.github/workflows/deploy.yml:1443-1444`）。

第 5 版で直したこと（審査 4 回目。下の形に反映済み）:
- 確かめの `docker run` に `PROMTAIL_LOKI_URL` が無く、正しい設定でも番号 1 で止まっていた（重大1）。→ 送らない偽の値 `-e PROMTAIL_LOKI_URL=http://127.0.0.1:1/x` を付ける。
- `docker compose ps -q` は止まった入れ物を返さない（重大2）。→ `ps -aq` にする。
- 失敗時の戻しが、控えの読み直しや伏せ字の外しを起こした（重大3・中4）。→ 戻すのは「起きない・再起動を繰り返す」ときだけにする。戻り先は確かめに通った設定の控え .deploy_promtail_good.yml だけにする。
- 「Fail if promtail apply failed」が `if: failure()` の段（`/design/` の緊急遮断 `.github/workflows/deploy.yml:1685-1686` と失敗の知らせ `:1734-1735`）を動かした（重大4）。→ job の一番最後に置く。
- 控えの行は字下げがある（中1）。→ `^[[:space:]]*/var/` で数える。
- `-dry-run` の出力は先に client の設定の行が出る（中2）。→ 出力の数え方を直した。
- 打ち切りで台本に信号が届くか未確認（中5）。→ 段の中で `timeout 8m` を付けて呼ぶ（`timeout` は TERM を送る。TERM で `trap` が動くことは審査 4 回目で確認）。

第 6 版で直したこと（審査 5 回目。下の形に反映済み）:
- 作り直さない回の確かめが「入れ物の起きた時刻から今まで」を数え、何週間も前からの範囲を Loki に聞いていた。30 日を超えると Loki は 400 を返し、正常でも×になる（重大1）。→ 数える範囲の長さに上限を付ける（作り直した回は起きた時刻から、作り直さない回は直近 60 分）。60 分に 1 行も無い時間帯が本番にあるかは、便1a の前に K21 で数える。
- 過去に 1 回でも再起動した入れ物は、作り直すまで RestartCount が 0 に戻らず、以後の反映が毎回×になる（重大2）。→ 作り直さない回は「60 秒の待ちの間に回数が増えない」で判定する。作り直した回は 0 のまま。
- 「Fail if promtail apply failed」の段で実行全体が失敗になると、次の反映で DB の移行・控え・nginx の作り直しが全部走り、配備後の画面の点検（`.github/workflows/prod-ui-check.yml:33`。成功の時だけ動く）も飛ぶ（中1）。→ 失敗の段をやめる。代わりに job の最後で `::warning::` と Discord の知らせ（今ある FedEx の知らせと同じ形。`.github/workflows/deploy.yml:1266-1274`）を出し、実行全体は成功のままにする。
- `up` 自体が失敗すると古い入れ物が消え、`trap` が消えた入れ物を起こそうとし、promtail が止まったまま残る（中2）。→ `up` を `if !` で受けて 10. の (ア) と同じ扱いにする。`trap` は入れ物を `ps -aq` で取り直してから起こす。
- 便1b を反映した回に Loki に届かないと、控えの設定は伏せ字の無い便1a のまま残り、後の戻しで伏せ字が外れる（中3）。→ 戻してよい条件に「控えの設定の伏せ字の段が、係ごとに今の設定より少なくない」を足す。
- 段の試験が CI で走らない（中4）。→ 便1a で `.github/workflows/monitoring-check.yml` に試験の行を足し、変更の検出の式に \.github/workflows/deploy\.yml を足す。
- (a) の `***` の判定を台本がどう見分けるかが無い（軽1）。→ 読む設定に `replace` の段があるときだけ `***` を求める。

第 7 版で直したこと（審査 6 回目。下の形に反映済み）:
- K21 は「1 時間ごとの数の最小」を見ていたが、Loki は行が 0 の区切りに値を返さない（点が無いだけ）。0 の時間があっても合格になる。時刻の切れ目でそろえた 1 時間では、ずれた 60 分の無音も見つからない（重大1）。→ 式を `sum(count_over_time({job=~".+"}[30m])) or vector(0)`・step 30 分にし、「点が 336 個そろい、最小が 1 以上」で合格にする（30 分の区切りが全部 1 行以上なら、どの 60 分にも 1 行以上ある）。
- `trap` が起こすのは `STOPPED=1` のときだけで、引っ越し済みの回に `up` が失敗すると何もしない（中1）。→ 8. で `up` を呼ぶ直前に `STOPPED=1` を立てる。起こすのに失敗しても後片付けを最後まで行い、「止まったまま」を記録に出す。
- compose の定義だけの変更（送り先の値・メモリの上限・取り付け・起動の引数）で作り直さない（中2）。→ 7. に「入れ物の札 `com.docker.compose.config-hash` と `docker compose config --hash promtail` が違う」を足す。
- 便1a の CI が、便1b の前に作る試験を呼んで落ちる（中3）。→ test_count_suspects.py の行は、その試験を作る便で足す。
- 軽1〜5: 状態は `.State.Status` で見る。行の数の問い合わせの形と空の答えの扱いを決める。`replace:` の数え方を決める。「上の 4 つ」を「上の項目」にする。作り直した回の 60 秒が無音なら聞き直す。

第 8 版で直したこと（2026-12-28。Opus が prod1 の実物を読んで見つけた）:
- 控えの場所の行の数え方が、長い鍵の形（`  ? /var/...`）を数えていなかった。→ 6. の数え方を `^[[:space:]]*(\?[[:space:]]+)?/var/` にした。下の形は第 7 版のまま、この 1 点だけを直した。

第 9 版で直したこと（2026-12-28。便1a の実装役が本物の Docker 29.10.2・promtail 3.6.11 で実測: 手元 NEW・docker exec cat OLD・docker cp NEW）:

- 7. と 9. の入れ物の中の設定は `docker cp` ではなく、動いている入れ物に `docker exec ... cat` で読む。`docker cp` は 1 つのファイルの取り付けで手元の中身を返し、設定だけの変更を見つけられなかった（便1b の伏せ字が効かないまま合格した）。読めなければ作り直す。

第 10 版で直したこと（2026-12-28。便1a の初回の本番反映で Opus が観測）:

- 観測した事実: 反映の実行（2026-12-28 09:38:55 UTC）の「Apply promtail」の段で、確かめ (a) が `番号=0 結果の行=0` になり、作り直さずに失敗で終わった（`recreated=0 migrated=0`。今の promtail は前のまま動いている。知らせの段は動いた）。同じ時刻の後に、Opus が prod1 で同じ命令を手で流すと 10 回とも `番号=0 結果の行=1`。台本の 3. までを `timeout 8m bash`・`bash`・`timeout --foreground 8m bash` の 3 通りで流しても 3 回とも `結果の行=1`。
- 原因はまだ確かめていない。手で流すと再現しない。違いとして残るのは、反映の直後（新しい入れ物が起きる・古い像を消す最中）に、ssh-action の中から動かす点だけ。
- 直し: 確かめ (a) を最大 3 回まで試す（間に 10 秒待つ。回数と待ちは環境変数で変えられる）。合格の条件（番号 0・結果の行がちょうど 1・`replace:` があれば伏せ字）は変えない。毎回、数だけを記録に出す（番号・結果の行・出力の行・誤りの行・`Clients configured:` の行）。中身は出さない。3 回とも合わなければ今と同じく作り直さずに失敗で終える。
- 次の反映で、記録の「確かめ(a) n回目」の行を読み、原因を §11 に記す。

第 7 版の形（第 8 版の直しを含む）:

1. `.github/workflows/deploy.yml:570` から `promtail` を外し、`node-exporter` だけにする。
2. 戻しの段（`.github/workflows/deploy.yml:1366`）は、`docker compose config --services | grep -vx promtail` で出した係だけを起こす（promtail を外す）。
3. 「Finalize (health check + cleanup)」（`.github/workflows/deploy.yml:1289`）の**後**、「Fail if nginx recreate failed」（`.github/workflows/deploy.yml:1443`）の**前**に、promtail 専用の段を足す。段の設定は次の通り。
   - `id: promtail_apply`、「Deploy to VPS (code + env + docker compose)」の段（`.github/workflows/deploy.yml:284`。今は id が無い）に `id: deploy_vps` を足し、`if: ${{ always() && steps.deploy_vps.outcome == 'success' }}` とする（アプリの反映が済んだときだけ動く。移行・smoke の成否には連ねない。審査 4 回目で意図どおりと確認）
   - `continue-on-error: true`、`uses: appleboy/ssh-action@v1`、`command_timeout: 10m`（既定の値に頼らず書く。既定の値は未確認）
   - 台本の本体は monitoring/scripts/promtail_apply.sh（新規）に置き、段からは `timeout 8m bash monitoring/scripts/promtail_apply.sh` で呼ぶだけにする（試験で同じものを流すため。`command_timeout` より先に `timeout` が TERM を送り、`trap` が動く）。
   - `continue-on-error: true` なので、この段が失敗しても後ろの `if: success()` の段（Verify・Stamp）は動き、`if: failure()` の段（`/design/` の緊急遮断・失敗の知らせ）は動かない。
4. 「Notify promtail apply failed」の段を job の**一番最後**（「Deployment Failure Notification」`.github/workflows/deploy.yml:1734` の後）に足す（`if: ${{ always() && steps.promtail_apply.outcome == 'failure' }}`）。中身は 2 つだけ: `::warning::` を出す。`env` の `ROLLBACK_DISCORD_WEBHOOK: ${{ secrets.DISCORD_WEBHOOK_OWNER_PING }}`（今ある secret。`.github/workflows/deploy.yml:1282`）に、決まった文（「記録を集める仕組みの反映に失敗。アプリは動いています」）を `curl ... || true` で送る（`.github/workflows/deploy.yml:1266-1274` と同じ形。URL は記録に出さない）。`exit 1` はしない（審査 5 回目 中1）。
   - こうすると実行全体は成功のままになる。次の反映は差分どおりに動き（`.github/workflows/deploy.yml:84-92`）、配備後の画面の点検も動く。
   - 引き換えに、GitHub の画面では緑になる。気づく手段は Discord の知らせと `::warning::` だけになる（§弊害）。
   - 今ある「Fail if nginx recreate failed」は本件の範囲外として直さない（§7）。
5. 台本 monitoring/scripts/promtail_apply.sh の中身（`set -euo pipefail`。行の中身は記録に出さず、数だけ出す）。
   1. 名前を固定する: 置き場（docker の volume）は `salesanchor-promtail-positions`。compose では `external: true` として書く（compose が名前を変えたり勝手に作ったりしないため）。入れ物の中の取り付け先は `/var/lib/promtail`、`monitoring/promtail/promtail.yml` の `positions.filename` は /var/lib/promtail/positions.yaml に固定する（第 5 版で場所を固定した。10. の戻しの判定にも使う）。
   2. 後片付けの約束: 段の始めに `trap on_exit EXIT` を置く。`on_exit` は、`STOPPED=1` の印があるとき、`docker compose ps -aq promtail` で**今ある** promtail の入れ物を取り直し、動いていなければ `docker start` で起こし、一時ファイルを消す（覚えておいた古い番号は使わない。作り直しの失敗で古い入れ物が消えていることがあるため。審査 5 回目 中2）。打ち切り（`command_timeout`）や途中の失敗でも、promtail が止まったまま残らない（`restart: unless-stopped` は自分で止めた入れ物を起こさないため）。`STOPPED=1` を立てるのは、6. で止めたときと、8. で `up` を呼ぶ直前の 2 か所（審査 6 回目 中1）。`docker start` は原因（取り付けの誤りなど）が残る間は失敗する。失敗しても `on_exit` は `|| true` で受けて一時ファイルの片付けまで終え、「promtail が止まったまま」と記録に出す（段は失敗で終わり、4. の知らせが出る）。`ps -aq promtail` が 2 件以上返したとき（作り直しの最中の打ち切りで、作りかけと古い入れ物が並ぶことがある。審査 7 回目 軽2）は、1 件ずつ `.State.Status` を見て、動いていなければ `docker compose start promtail` を呼ぶ。`start` で直るかは本物の promtail で未確認なので、実装の試験で実物を流して確かめる。
   3. 新しい設定の確かめ（2 つ）。どちらも `docker run --rm`（`docker compose run` は使わない。外の置き場が無いと compose が止まるため）で、新しい版の promtail の像に、新しい設定を読むだけで付け（置き場は付けない）、本番と同じ指定（`-config.file=... -config.expand-env=true`）で動かす。送り先は compose の定義にしか無いので、送らない偽の値 `-e PROMTAIL_LOKI_URL=http://127.0.0.1:1/x` を付ける（付けないと正しい設定でも `client needs target URL` で番号 1 になる。審査 4 回目 重大1 で確認）。
      - (a) `-stdin -dry-run` に見本 1 行（偽の鍵を含む）を流す。終わりの番号が 0 で、`}` の直後にタブが続く出力の行（流した行の結果）が 1 行あること（標準出力には先に client の設定の 15 行が出るので、行の数そのものでは比べない。審査 4 回目 中2）。出力の中身は作業の記録に出さない。読む設定に `replace:` の段が 1 つ以上あるときだけ、出力の鍵の部分が `***` になっていることも求める（便1a の設定では平文のままが正しい。審査 5 回目 軽1）。これは最初の仕事の流れだけを確かめる。
      - (b) `-stdin` を付けない `-dry-run` を `timeout 20` で動かす。4 つの仕事の流れ全部が組み立てられる。20 秒で打ち切られて終わった（番号 124）か、番号 0 なら合格。それ以外の番号（設定の誤りで直ぐ止まる）なら不合格。
      - だめならここで止める（今の promtail はそのまま動いている）。
   4. 今の promtail を探す: `docker compose ps -aq promtail`（止まっている入れ物も返す。`-q` だけでは返さない。審査 4 回目 重大2 で確認）。見つかれば、動いているか止まっているかに関係なく 5. へ進む（`docker cp` は止まった入れ物でも使える）。2 件以上返ったとき（前の回の作り直しの最中の打ち切り。引っ越しの後にしか起きない）は、控えは置き場にあるので 5.〜6. を飛ばして 8. で作り直す（1 件に戻す。審査 7 回目 軽2）。
      - 無いとき（入れ物が無い）: 置き場が無ければ `docker volume create` で空の置き場を作り、7. へ（控えが無いので写すものは無い。1 回分全部の読み直しになることを記録に出す）。
   5. 引っ越しが要るかを、**今の入れ物が置き場を取り付けているか**で決める: `docker inspect` の `Mounts` に `salesanchor-promtail-positions` があれば 7. へ（引っ越し済み）。置き場の中にファイルがあるかでは決めない（写しの途中で失敗すると、壊れた控えが置き場に残り、次から引っ越しが飛ばされるため）。
   6. 控えの引っ越し（今の入れ物が置き場を取り付けていないときだけ）:
      - 動いていれば `docker stop` で止め、`STOPPED=1` にする（止めてから写すので、写した後に位置が進まない）。もともと止まっていたときは `STOPPED` を立てない（`trap` で、もともと止まっていた入れ物を勝手に起こさない）。
      - `docker cp <今の入れ物>:/tmp/positions.yaml <一時ファイル>` で写す。写した控えに、`^[[:space:]]*(\?[[:space:]]+)?/var/`（grep -E）に当たる行（読んでいるファイルの場所。実物の控えは `  /var/log/a.log: "292"` のように字下げがある。審査 4 回目 中1。長い場所は YAML の長い鍵の形 `  ? /var/lib/docker/...` で書かれ、値は次の行に来る。第 8 版で直した。2026-12-28 に prod1 の実物で、この形が 18 件・字下げだけの形が 1 件と数えた）が 1 行以上あることを確かめる。
      - 置き場が無ければ `docker volume create` で作る。promtail の像を一時的に使い、一時ファイルを置き場の positions.yaml に**上書きで**写す。写した後、置き場の中の行の数が写す前と同じことを確かめる。
      - どこかで失敗したら、`trap` が今の promtail を元のまま起こし、段を失敗で終える（作り直さない。控えは今の入れ物の中に残っている。次の反映では 5. でまた引っ越しになり、上書きで写し直す）。
   7. 作り直すかを決める: 次のどれかなら作り直す。
      - 今の入れ物が無い。
      - 今の入れ物が動いていない（`docker inspect` の `.State.Status` が `running` でない。`.State.Running` は再起動を繰り返す入れ物でも `true` なので使わない。審査 6 回目 軽1）。
      - 今の入れ物が置き場を取り付けていない（6. を通った）。
      - 入れ物の中の /etc/promtail/config.yml の sha256 と、手元の `monitoring/promtail/promtail.yml` の sha256 が違う。
      - 入れ物の像と、compose の定義の像が違う。
      - 入れ物の札 `com.docker.compose.config-hash` と、`docker compose config --hash promtail` の値が違う（`--hash` の出力は `promtail <指紋>` の 2 語なので 2 語目を比べる。審査 7 回目 軽3。送り先の値・メモリの上限・取り付け・起動の引数など、`docker-compose.exporters.yml` の定義だけの変更。570 行から promtail を外すので、ここで拾わないと二度と当たらない。変更なしは一致・変更ありは不一致を審査 6 回目に実物で確認。審査 6 回目 中2）。
      - どれでもなければ、作り直さずに 9. の確かめだけをする（`RECREATED=0`）。作り直すときは `RECREATED=1`。
   8. 作り直す: 作り直す前の時刻を `T0` に取る。`STOPPED=1` を立ててから（`up` が古い入れ物を消して失敗しても `trap` が起こしにいくため。審査 6 回目 中1）、`if ! docker compose up -d --no-build --no-deps --force-recreate promtail; then` の形で受ける。
      - 成功したら `STOPPED=0` にする（`trap` が入れ物を二重に起こさないように）。
      - 失敗したら（取り付けの誤りなどで番号 1。古い入れ物は消え、新しい入れ物が `Created` で残ることを審査 5 回目で確認）、9. を飛ばして 10. の (ア) と同じ扱いにする（審査 5 回目 中2）。
   9. 起きているかの確かめ。作り直さない回は、待つ前に今の再起動の回数を `RC0` に取る。それから 60 秒待つ。
      - `docker inspect` の `.State.Status` が `running`（審査 6 回目 軽1）。
      - 再起動の回数（RestartCount）: 作り直した回は 0。作り直さない回は `RC0` と同じ（60 秒の間に増えない）。回数は入れ物を作り直すまで残るので、過去の 1 回で毎回×にならないようにする（審査 5 回目 重大2）。
      - 作り直したときは、入れ物の起きた時刻（`State.StartedAt`）が `T0` より後。
      - 入れ物の中の設定の sha256 が、手元の `monitoring/promtail/promtail.yml` と同じ。
      - prod1 から 13100 の口（Loki）に、`{job=~".+"}` の行の数（リポジトリにある promtail の定義は prod1 の 1 つだけ（`docker-compose.exporters.yml:85`）。その 4 つの job。`monitoring/promtail/promtail.yml:21`・`:30`・`:46`・`:61`）を聞き、0 より大きいこと（記録には数だけ出す）。数える範囲は長さに上限を付ける（審査 5 回目 重大1。本番の Loki は 30 日 1 時間を超える範囲を 400 で断る）。
        - 問い合わせの形: instant の `sum(count_over_time({job=~".+"}[<秒>s]))`。1 回の問い合わせは 30 秒で打ち切り、超えたら「問い合わせの失敗」と同じ扱いにする（返事の来ない口で `timeout 8m` まで待たないため。審査 7 回目 軽4）。答えが `"result":[]`（当たる行が 0 のとき Loki は `0` を返さない。審査 6 回目に実物で確認）なら 0 行として扱う（審査 6 回目 軽2）。
        - 作り直した回: 新しい入れ物の起きた時刻から今までの秒数（60 秒あまり。古い入れ物が送った行を数えないため）。0 行なら、30 秒おきに 4 回まで聞き直す（範囲は起きた時刻から今までなので、聞き直すたびに広がる。最長でも約 3 分で、上限に遠い）。それでも 0 行なら「Loki に届かない」と同じ扱い（審査 6 回目 軽5）。
        - 作り直さない回: 3600 秒（直近 60 分）。どの 60 分にも行があることは、便1a の前に K21 で数えて確かめる（30 分の区切りが全部 1 行以上なら、どの 60 分にも 1 つ以上の区切りが丸ごと入る）。0 の区切りがあれば、便1a に進まずに設計へ戻す。問い合わせは `if ! 数を聞く; then ...` の形で包み、`set -e` で台本が途中で終わらないようにする。問い合わせ自体の失敗（口に届かない・答えが読めない）は「Loki に届かない」と同じ扱いにする（審査 4 回目 重大3 (ウ)）。
      - 上の項目が全部通ったら（審査 6 回目 軽4）、今の `monitoring/promtail/promtail.yml` を /home/ubuntu/salesanchor/.deploy_promtail_good.yml に写す（確かめに通った最後の設定の控え。nginx の `.deploy_nginx_good.conf` と同じ考え方。審査 4 回目 中4）。
   10. 9. がだめなときは、だめな理由で分ける（審査 4 回目 重大3）。
      - (ア) 作り直した回で、`up` が失敗した、または入れ物が起きない・再起動を繰り返す（`.State.Status` が `running` でない、または RestartCount が 0 でない）場合: 次の 2 つが両方そろうときだけ、.deploy_promtail_good.yml を設定のファイルに写して `--force-recreate` で作り直す。
        - 控えがあり、その `positions.filename` が /var/lib/promtail/positions.yaml（1. で固定した置き場の中）。
        - 控えの伏せ字の段（`replace:` の数）が、係（`job_name`）ごとに、今の `monitoring/promtail/promtail.yml` より少なくない（伏せ字の無い古い控えへ戻して平文を送らないため。審査 5 回目 中3）。数えは `awk` で行い、試験で確かめる。数えるのは `^[ \t]*-[ \t]*replace:` に当たる行（段の頭の行だけ。段の中の `replace: '***'` の行と注釈は数えない）。係は `- job_name:` の行で切り替え、今の設定にある係を基準に、係ごとに比べる（控えに無い係は 0 本として比べる。審査 6 回目 軽3。この形で 7 通りの見本が期待どおりになることを審査 6 回目に実物で確認）。
        - そろわなければ戻さず失敗で終える。控えが無い、または控えの場所が `/tmp` の設定（便1a より前の版）へは戻さない（戻すと 1 回分全部の読み直しが起きるため）。戻した後の確かめも 9. と同じにし、結果を記録に出す。
      - (イ) 作り直さない回のだめ（`.State.Status` が `running` でない・回数が増えた・どれでも）と、入れ物は動いているが Loki に行が届かない・問い合わせが失敗した・設定の sha256 が違う: 戻さない（作り直さない回は設定が変わっていないので、戻しても直らない）。失敗の表示だけにする（prod2 や逆トンネルが止まっているだけのときに、伏せ字の無い前の設定へ戻して平文を送らないため。promtail は送れない間、控えの位置を進めないので、届くようになれば続きから送る）。
      - どちらの場合も、段を失敗で終える（4. の段で `::warning::` と Discord の知らせが出る）。`.deploy_prev_sha` は使わない（同じ反映をやり直した回は今回と同じ版を指し、前の回が失敗した版を指すこともあるため）。
6. 段の試験: CI で、台本 monitoring/scripts/promtail_apply.sh を偽の docker（呼ばれた順番と引数を書き出すだけ）で流す（monitoring/scripts/tests/test_promtail_apply.py（新規））。次の場合を全部試す。
   - 1 回目（置き場を取り付けていない）: stop → cp → volume create → 写し → up --force-recreate の順。
   - 写しの失敗: `docker start` が呼ばれ、`up` が呼ばれない。
   - 打ち切り（途中で台本を止める）: `trap` で `docker start` が呼ばれる。
   - 設定だけが変わった（指紋が違う）: `up -d --no-build --no-deps --force-recreate promtail` が呼ばれる。
   - 何も変わらない: `up` が呼ばれない。
   - 入れ物が無い: volume create の後に up が呼ばれる。
   - 確かめ (b) の番号: 124 と 0 は合格、1 は不合格。
   - 止まっている入れ物（`ps -aq` だけが返す）: 引っ越しに進み、`docker stop` を呼ばず、作り直す（審査 4 回目 重大2）。
   - 起きた後に再起動を繰り返す・.deploy_promtail_good.yml があり場所が置き場: 控えの設定に戻して作り直す。
   - 起きた後に再起動を繰り返す・控えが無いか場所が `/tmp`: 戻さず失敗で終える。
   - 入れ物は動いているが Loki に届かない・問い合わせが失敗: 戻さず失敗で終える（`up` は 1 回だけ）。
   - 全部通った: .deploy_promtail_good.yml が書かれる。
   - 確かめの `docker run` に `-e PROMTAIL_LOKI_URL=` が付いている。
   - 作り直さない回で、入れ物の起きた時刻が 60 日前: Loki に聞く範囲が直近 60 分（審査 5 回目 重大1）。
   - 過去に 1 回再起動した入れ物（回数 1）・何も変わらない・60 秒で回数が増えない: 合格。60 秒で回数が増えた: 戻さず失敗（審査 5 回目 重大2）。
   - `up` が失敗した: `trap` は `ps -aq` で取り直した入れ物を起こす。控えがそろえば控えへ戻し、そろわなければ失敗（審査 5 回目 中2）。
   - 控えの伏せ字の段が今の設定より少ない（便1a の控え・便1b の設定）: 戻さず失敗（審査 5 回目 中3）。
   - (a) の `***`: 読む設定に `replace:` があるときだけ求める（審査 5 回目 軽1）。
   - 引っ越し済み・`up` が失敗・控えがそろわない（便1b の反映で控えが便1a の形）: `trap` が `ps -aq` で取り直した入れ物に `docker start` を呼ぶ。`docker start` が失敗しても一時ファイルの片付けまで終わり、「止まったまま」が記録に出る（審査 6 回目 中1）。
   - compose の定義だけが変わった（`config-hash` の札と `docker compose config --hash promtail` が違う。設定の sha256 と像は同じ）: 作り直す（審査 6 回目 中2）。
   - 再起動を繰り返す入れ物（`.State.Status` が `restarting`、`.State.Running` は `true`）: 動いていないと見る（審査 6 回目 軽1）。
   - 行の数の答えが `"result":[]`: 0 行として扱う。作り直した回は 30 秒おきに 4 回まで聞き直し、途中で行が来れば合格（審査 6 回目 軽2・軽5）。
   - `ps -aq promtail` が 2 件（作りかけ `created` と古いもの）: 4. で引っ越しを飛ばして作り直す。`trap` は 1 件ずつ見て、動いていなければ `docker compose start promtail` を呼ぶ（審査 7 回目 軽2）。
   - `docker compose config --hash promtail` が `promtail <指紋>` の 2 語を返す（偽の docker も 2 語で返す）: 2 語目と札が同じなら作り直さない。本物の compose で 1 回比べる試験も足す（審査 7 回目 軽3）。
   - 行の数の問い合わせが返らない: 30 秒で打ち切り「問い合わせの失敗」と同じ扱い（審査 7 回目 軽4）。
   この偽の docker の試験に加えて、同じ試験のファイルで、本物の promtail の像 `grafana/promtail:3.6.11` を使い、確かめ (a)(b) の命令を台本と同じ引数で流す（正しい設定で (a) は 0・(b) は 124、4 つ目の係を壊した設定で (b) は 1。審査 4 回目 重大1 は偽の docker では見つからなかったため）。
7. 2 回目以降の反映では 6.（引っ越し）は動かない。設定・像・compose の定義のどれかが変わったときだけ 8. が動く。9. の確かめは毎回動く（作り直さない回は回数が増えないことと直近 60 分の行を見る）。

- この段は便1a で入れ、便1b（伏せ字）もこの段で反映する。
- promtail の段が失敗しても、アプリの反映・DB の移行・smoke・Verify は今と同じに流れ、`/design/` の緊急遮断は動かない。失敗は job の最後の 4. の段が `::warning::` と Discord で知らせ、実行全体は成功のまま。
- 試験を CI で流すため、便1a で `.github/workflows/monitoring-check.yml` の試験の段に `python3 monitoring/scripts/tests/test_promtail_apply.py -v` の行を足し、「監視関連ファイル変更検出」の式に \.github/workflows/deploy\.yml を足す（試験は 1 本ずつ書かないと拾われず、`.github/workflows/deploy.yml` だけの変更では今は流れない。審査 5 回目 中4）。`python3 monitoring/log-archive/test_count_suspects.py -v` の行は、その試験を作る便（便1b の前）で足す（便1a の時点では `monitoring/log-archive/` が無く、先に足すと CI が落ちる。審査 6 回目 中3。`monitoring/log-archive/` は今の式の `^monitoring/` で拾われる）。
- 便1a の戻しは **Revert ではなく、前へ直す**（第 3 版で変えた）。Revert すると控えの場所が `/tmp` に戻り、1 回分全部の読み直しが起きるため。直す PR を出し、同じ段で反映する。

---

## 2. 伏せ字の規則

### 2-1. 伏せる式（Promtail の `replace` 段。Go の正規表現 RE2）

公式の実装では、**かっこでつかんだ部分だけ**が置き換わる（recon §7。審査で 3.6.11 の実物で確認）。値の部分だけをかっこで囲み、`***` にする。名前・URL の場所・ホストは残す（障害の調べに使う）。各段に `replace: '***'` を必ず書く（省くと値が消えるだけになる。審査 #1）。

**書き方の決まり（第 3 版。審査 2 回目 重大1・軽1）**

- 式の中の `\`（逆斜線）の文字そのものは、必ず `\x5c` と書く。Promtail は `-config.expand-env=true` で動いており、設定ファイルの `\\` は読み込みのときに `\` 1 つに変わる。そのため `\\` と書くと式が壊れ、Promtail が起きなくなる（審査 2 回目で 3.6.11 の実物で `missing closing ]` を確認）。
- `-check-syntax` はこの壊れを見つけられない（審査 2 回目で確認）。確かめは、本番と同じ指定（`-config.expand-env=true`）で `-stdin -dry-run` を流し、見本の行が期待通りに変わることで行う（K1・便1a の段）。
- 式は表に書かず、1 本ずつ下の枠に書く（表の `|` で式が切れるため）。下の枠の文字の並びが正本の写しで、`monitoring/promtail/promtail.yml` にはこの通りに書く（YAML では 1 重引用符 `'...'` で囲み、中の `'` は `''` と 2 つ重ねる）。
- 式の中の名前の組（3 種類）。
  - password 系: `(?:[a-z0-9]+[_-])*(?:pass(?:word|wd)?|secret|api[_-]?key|access[_-]?key|private[_-]?key|credentials?|cookie)`。`DB_PASS`・`client_secret`・`REDIS_PASSWORD` のように、前に語が付いた名前も当たる。
  - token 系: `(?:[a-z0-9]+[_-])*(?:token|refresh)`。`invite_token`・`META_TOKEN`・`access_token` も当たる。
  - `pwd`。
  - どの名前も前に `\b`（語の切れ目）を置く。`compass`・`passed`・`author` には当たらない。

**式（R1〜R19。この順番で固定）**

R1: Discord の送り先の鍵（`/` が `%2F` の形も）

```
(?i)discord(?:app)?\.com(?:/|%2f)api(?:/|%2f)(?:v\d+(?:/|%2f))?webhooks(?:/|%2f)\d+(?:/|%2f)([A-Za-z0-9_-]+)
```

R2: 鍵の名前（password 系・token 系・pwd）のあとの `"` で囲んだ値（`\"` の形、値の中の空白・カンマ・`&`・`'` を含む）

```
(?i)\b(?:(?:[a-z0-9]+[_-])*(?:pass(?:word|wd)?|secret|api[_-]?key|access[_-]?key|private[_-]?key|credentials?|cookie)|(?:[a-z0-9]+[_-])*(?:token|refresh)|pwd)\x5c?["\']?\s*[:=]\s*\x5c?"([^"]*[^"\x5c])\x5c?"
```

R3: 同じく `'` で囲んだ値

```
(?i)\b(?:(?:[a-z0-9]+[_-])*(?:pass(?:word|wd)?|secret|api[_-]?key|access[_-]?key|private[_-]?key|credentials?|cookie)|(?:[a-z0-9]+[_-])*(?:token|refresh)|pwd)\x5c?["\']?\s*[:=]\s*\x5c?'([^']*[^'\x5c])\x5c?'
```

R4: password 系の名前のあとの引用符なしの値（空白か引用符まで。`&`・`,` も含めて伏せる）

```
(?i)\b(?:[a-z0-9]+[_-])*(?:pass(?:word|wd)?|secret|api[_-]?key|access[_-]?key|private[_-]?key|credentials?|cookie)\x5c?["\']?\s*[:=]\s*([^\s"\'\x5c*][^\s"\'\x5c]*)
```

R5: token 系の名前のあと `=` の引用符なしの値（`&` で区切る）

```
(?i)\b(?:[a-z0-9]+[_-])*(?:token|refresh)\x5c?["\']?\s*=\s*([^\s"\'\x5c*&][^\s"\'\x5c&]*)
```

R6: token 系の名前のあと `:` の値（16 文字以上だけ。`token: missing` などを変えない）

```
(?i)\b(?:[a-z0-9]+[_-])*(?:token|refresh)\x5c?["\']?\s*:\s*([A-Za-z0-9._~+/=-]{16,})
```

R7: `pwd` の値（`/` で始まる値は場所なので伏せない。sudo の `PWD=/home/...`）

```
(?i)\bpwd\x5c?["\']?\s*[:=]\s*([^\s"\'\x5c*/][^\s"\'\x5c]*)
```

R8: URL の札（`?`・`&`・`;`・`%3F`・`%26` に続く。`=`・`%3D` の両方。値の中の `%3F`・`%3D` 以外の `%xx` は続ける。第 8.2 版で `code_verifier` を足した。§10 低2）

```
(?i)(?:[?&;]|%3f|%26)(?:[a-z_]*token|key|code_verifier|code|signature|sig|secret|password|pass)(?:=|%3d)((?:[^&\s"\'%]|%(?:[013-9a-f][0-9a-f]|2[0-57-9a-f]))+)
```

R9: URL のパスワード欄（ホストに `_`、後ろに `"`・`.`・`,` が続く形も）

```
(?i)[a-z][a-z0-9+.-]*://[^:/\s@"\']*:([0-9]+|[0-9]*[^\s"\'?#,/0-9][^\s"\'?#,]*)@[A-Za-z0-9._-]+
```

R10: `Authorization:` の Bearer・Basic・Bot・Token・Digest のあとの値

```
(?i)authorization\x5c?["\']?\s*[:=]\s*\x5c?["\']?(?:bearer|basic|bot|token|digest)\s+([A-Za-z0-9._~+/-]+=*)
```

R11: `Authorization:` の名前の無い値（16 文字以上）

```
(?i)authorization\x5c?["\']?\s*[:=]\s*\x5c?["\']?([A-Za-z0-9._~+/-]{16,}=*)
```

R12: 単独の Bearer の札（16 文字以上。`missing bearer token` は変えない）

```
(?i)bearer\s+([A-Za-z0-9._~+/-]{16,}=*)
```

R13: JWT

```
(eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+)
```

R14: 頭の決まった鍵（OpenAI・Google・GitHub・Meta）。前に `\b` を置く（審査 3 回目 中2。`task-…`・`disk-…`・`risk-…` の名前を壊さない）

```
\b(sk-[A-Za-z0-9_-]{20,}|AIza[0-9A-Za-z_-]{35}|gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{20,}|EAA[A-Za-z0-9]{20,})
```

R15: `redis-cli -a`・`--requirepass`・`--pass`・`--password` の値

```
(?i)(?:redis-cli\b[^\n]*?\s-a\s+|--(?:require)?pass(?:word)?[ =])([^\s"\']+)
```

R16: Cookie・Set-Cookie の値（行の終わりか引用符まで）

```
(?i)(?:set-)?cookie["\']?\s*:\s*["\']?([^\n"\']+)
```

R17: Python の bytes で出る `(b'cookie', b'値')`

```
(?i)b["\'](?:set-)?cookie["\'],\s*b["\']([^"\']+)
```

R18: `signature`・`X-Hub-Signature-256` の 16 進の値（`sha256=` の後ろ）

```
(?i)signature(?:-256)?\x5c?["\']?\s*[:=]\s*\x5c?["\']?(?:sha(?:1|256)=)?([A-Fa-f0-9]{16,})
```

R19: Google の表の番号（`spreadsheetId 検証 OK: 値`・`spreadsheet_id=値`。第 8.1 版で追加）

```
(?i)\bspreadsheet_?id\b[^\n]{0,30}?([A-Za-z0-9_-]{25,})
```

- R19 を足した理由（第 8.1 版、2026-12-29 Opus 実測）: 本番の直近 7 日で、数える式 C3 の当たり（名前の無い 40 文字以上）のうち 5,294 件が、表の番号（44 文字）を書いた記録の行だった。書いている所は `backend/app/services/tcg_distribution_svc.py:126`・`backend/app/services/tcg_distribution_svc.py:150`・`backend/app/tasks/tcg_mirror.py:95`・`backend/app/tasks/tcg_mirror.py:319`。表の番号は鍵ではないが、表が「リンクを知っている人は見られる」設定かどうかを確かめていない。そこで許可一覧に載せず、伏せる側に入れる（§2-1 の「迷ったら伏せ過ぎを選ぶ」）。アプリのコードは変えない（記録の文は今のまま。伏せるのは Promtail の段）。
- R19 は「〜を除く」先読みを使わない。前の `[^\n]{0,30}?` は最短で当て、その後の 25 文字以上の並びの頭から伏せる（Go と Python で同じ意味。K18 で確かめる）。

- 順番は R1 → R19 で固定する。引用符つき（R2・R3）を引用符なし（R4〜R7）より先に置く。引用符なしの式は、値の 1 文字目に `*` を許さない。そのため、伏せ済みの `***` を二重に伏せない。
- 置く場所: `containers` の係は、今の最後の `output` 段（`monitoring/promtail/promtail.yml:86-87`）の**後ろ**に置く。`source` を付けない `replace` は、出力された行そのものに効く（審査 #1 で 3.6.11 の実物と `-config.expand-env=true` で確認）。`docker`・`nginx_error`・`ssh_auth` の係も、最後に同じ 19 本を置く。
- 4 つの係の 19 本は同じ文字の並びにする。違いが出たら試験で落とす（K3）。
- 式の正本は `monitoring/promtail/promtail.yml` の 1 か所だけ。書き出しの道具（§3）は、Python でそのファイルを読み、同じ 19 本で伏せ直す。**式を 2 か所に書かない**（データと配線の正本は 1 か所の決まり）。
- Python で同じ式を使うときの決まり（審査 3 回目 重大3）: Go の `\b`・`\s` は英数字（ASCII）だけで判断するが、Python の `re` は日本語も語の文字として扱う。そのため `設定password=値` のように日本語のすぐ後ろの名前を Python だけが見落とす。全角の空白・NBSP も Python だけが空白として扱う。そこで Python では、式を読んだ後に次の 2 つを機械で行ってから使う。(1) `re.ASCII` を付けて組み立てる。(2) 式の中の `\s` を Go と同じ `[\t\n\f\r ]`（角かっこの中では `\t\n\f\r `）に置き換える（`re.ASCII` の `\s` は `\x0b` も含み、Go は含まないため）。19 本は `\S` を使わない（試験で確かめる）。(3) 当てる前に、行の写しの長い s（U+017F）を `s`、ケルビン記号（U+212A）を `k` に置き換えて当て、当たった位置で元の行を伏せる（1 文字対 1 文字なので位置はずれない。Go の `(?i)` はこの 2 文字を s・k と同じに扱い、Python の `re.ASCII` は扱わないため。審査 4 回目 軽1）。この決まりは書き出しの道具（§3）・数える道具（§2-2）・試験の 3 か所で同じ関数を使う（monitoring/log-archive/rx.py（新規）の 1 か所）。
- Go（Promtail）と Python で結果が同じことを、試験で確かめる（K18）。見本の全部の行を両方に流し、1 文字でも違えば落とす。19 本は「〜を除く」先読みを使わないので、両方で同じ意味になる（審査 2 回目の提案）。
- 手元の試し（第 4 版、2026-12-28、Python の re に上の決まりを当てた 18 本）: 偽の鍵の見本 38 形は全部 `***` になった（第 3 版の 32 形に、`設定password=値`・`変更token=値`・`認証pwd=値`・値の後ろに全角の空白・NBSP・`\x0b` が続く形を足した）。普通の行 23 形は 1 文字も変わらなかった（下の 18 形に、`task-celery-worker-heartbeat-check`・`disk-usage-collector-…`・`risk-assessment-…`・`\x0b` を含む行・日本語だけの行を足した）。
- 手元の試し（第 3 版、2026-12-28、Python の re で 18 本）: 偽の鍵の見本 32 形は全部 `***` になった。普通の行 18 形は 1 文字も変わらなかった。普通の行には、sudo の `PWD=/home/...`、sshd の `SHA256:...` と `Failed password for`、メールアドレス入りの URL、`csrf token: missing`、`Invalid token: expired`、`token_refresh: success`、`authorization: required`、`max_tokens=4096`、`missing bearer token`、`author:`、`passed=`、`compass:` を入れた。審査 3 回目で本物の Promtail 3.6.11 に流し、Go と Python の結果は 48 行中 0 行の違いだった（日本語の形を除く。第 4 版で直した）。

**変わってよい行（K2 の見本で固定する。審査 M3・2 回目 重大5）**

普通の文で変わってよいのは次だけ。これ以外が 1 文字でも変われば K2 は×。

- password 系の名前（password・secret・cookie・api_key など）のすぐ後ろの 1 語。普通の語でも `***` になってよい。例: `password: required` → `password: ***`、`cookie: missing` → `cookie: ***`、プログラムの `password: str = Field(...)` → `password: *** = Field(...)`。理由: 値が普通の語か鍵かを式で見分けられない。password 系は漏れたときの害が大きいので、伏せ過ぎを選ぶ。
- URL の札のうち名前に token・key・code・sig・secret・pass を含むものの値。例: `?page_token=abc` → `?page_token=***`。
- token 系の名前・pwd・Authorization のすぐ後ろの値（審査 3 回目 中3。本物の Promtail で確認された形）。普通の語でも `***` になってよい。理由は password 系と同じ。例:
  - `{"token": "missing"}` → `{"token": "***"}`、`token="expired"` → `token="***"`、`refresh: "true"` → `refresh: "***"`（R2。引用符で囲んだ値は語でも伏せる）
  - `max_token=100` → `max_token=***`、`next_token=None` → `next_token=***`（R5）
  - `pwd: command not found` → `pwd: *** not found`（R7）
  - `Authorization: token required` → `Authorization: token ***`（R10）
- Cookie・Set-Cookie の後ろは、行の終わりか引用符まで全部が `***` になる（R16。審査 3 回目 中3）。例: `Cookie: missing from request headers` → `Cookie: ***`。理由: Cookie の値は `;` と空白で区切った複数の札で、どこまでが値かを式で決められない。漏れを防ぐ方を選ぶ。
- 変わらない形（K2 に入れる）: `token: /var/lib/x`（R6 は 16 文字以上の札の文字だけ。`/` で始まる場所は変えない）、`csrf token: missing`、`Invalid token: expired`。

### 2-2. 数える式（漏れを数えるため。伏せる式とは別に、広く当てる）

伏せる式と同じ式で数えると、漏れは 0 に見えてしまう（審査 H4・M3）。そこで、もっと広い式を別に用意し、K4・K14・書き出し時の確認（§3）に使う。

- 数える道具は Python で書く（monitoring/log-archive/count_suspects.py（新規））。Python の式は「〜を除く」先読みが使えるので、伏せ済みの `***`・場所の `/`・Git のハッシュ（16 進 40 字）・docker の番号（16 進 64 字）・`SHA256:` の指紋を外せる（審査 2 回目 重大4）。
- 数える式は 9 本。伏せる式の正本ではない（数えるだけで、行は変えない）。正本は数える道具の中の 1 か所。

C1:

```
(?i)\b(?:[a-z0-9]+[_-])*(?:pass(?:word|wd)?|pwd|secret|api[_-]?key|access[_-]?key|private[_-]?key|credentials?|cookie)\x5c?["']?\s*[:=]\s*\x5c?["']?(?![*/])([^\s"'\x5c,&}<>]+)
```

C2（第 4 版: 単独の `Bearer 値` も見る。`Bearer` の後ろの全角の空白・NBSP も見る。審査 3 回目 中6・重大3）:

```
(?i)\b(?:(?:[a-z0-9]+[_-])*(?:token|refresh|auth(?:orization)?|sig(?:nature)?(?:-\d+)?)\x5c?["']?\s*[:=]\s*\x5c?["']?(?:(?:bearer|basic|bot|token|digest)\s+)?|bearer(?:\s|\u3000|\xa0)+)(?:sha(?:1|256)=)?(?!\*)(?=[^\s"'\x5c,&}<>*=]*[0-9])([^\s"'\x5c,&}<>*=]{8,})
```

C3:

```
(?<![A-Za-z0-9+_-])(?<!SHA256:)(?<!SHA1:)(?![0-9a-f]{40}(?![0-9a-f]))(?![0-9a-f]{64}(?![0-9a-f]))([A-Za-z0-9+_-]{40,}={0,2})(?![A-Za-z0-9+_-])
```

C4（第 4 版: パスワードの中の `/` も見る。審査 3 回目 中6）:

```
(?i)://[^/\s@*"']*:(?!\*)([^@\s"'?#]+)@
```

C5:

```
(?i)(?:[?&;]|%3f|%26)[a-z_]*(?:token|key|code|sig|secret|pass)[a-z_]*(?:=|%3d)(?!\*)([^&\s"']{6,})
```

C6（第 4 版: 前に `\b`。審査 3 回目 中2）:

```
\b(?:sk-|AIza|gh[pousr]_|github_pat_|EAA|eyJ)[A-Za-z0-9_-]{16,}
```

C7:

```
(?i)(?:redis-cli\b.*\s-a|--(?:require)?pass(?:word)?)[ =](?!\*)([^\t\n\f\r ]{4,})
```

C8:

```
(?i)\bpass(?:word)?\s+(?!for\b)(?=[^\t\n\f\r ]*\d)([^\t\n\f\r ]{6,})
```

C9:

```
(?i)b["'](?:set-)?cookie["'],\s*b["'](?!\*)
```

- 数える道具も §2-1 の Python の決まり（`re.ASCII` と `\s` の置き換え）で組み立てる。`\S` は使わず `[^\t\n\f\r ]` と書く（第 4 版で C7・C8 を書き換えた）。C2 の `\u3000`・`\xa0` は、伏せる式（Go）が見落とす全角の空白・NBSP の後ろの札を数えるために、わざと足した。
- 当てる範囲: C1 password 系の伏せていない値（長さを問わない）、C2 token 系・auth 系・sig 系の値で数字を含む 8 文字以上（Bearer・Basic・Bot・Token・Digest の語の後ろも見る）、C3 40 文字以上の切れ目のない並び（名前の無い鍵。16 進 40・64 字と `SHA256:` の後ろは外す）、C4 伏せていない URL のパスワード欄（利用者名が空でも当たる）、C5 URL の札の 6 文字以上の値、C6 頭の決まった鍵と JWT、C7 `redis-cli -a`・`--requirepass` の値、C8 `password 値`（空白だけで区切った形。数字を含む 6 文字以上、`password for` は外す）、C9 bytes の cookie。
- 手元の試し（第 4 版、2026-12-28、Python に上の決まりを当てた 9 本）: 偽の鍵の見本 48 形は、伏せる前に全部当たった。伏せた後は 43 形で 0 件になった。残る 5 件は §2-3 の伏せないと決めた形（`password 値`、URL の道の中の札、16 文字より短い単独の `Bearer 値`、全角の空白の後ろの `Bearer` の札 2 形）で、見張りとして当たり続けるのが正しい。普通の行 39 形（§2-1 の 23 形・Git のハッシュ・docker の番号・`index-AbC123.js`・伏せ済みの行・`missing bearer token`・`Bearer realm=api`・上の変わってよい行を伏せた後の形）は 0 件だった。
- 手元の試し（第 3 版、2026-12-28、Python）: 偽の鍵の見本 37 形は、伏せる前に全部当たった。伏せた後は 35 形で 0 件になった。残る 2 件は、伏せないと決めた形（§2-3 の `password 値` と URL の道の中の札）で、数える式が見張りとして当たり続けるのが正しい。普通の行 23 形（上の 18 形と Git のハッシュ・docker の番号・`index-AbC123.js`・伏せ済みの行）は 0 件だった。
- 数える道具は、当たった行の**中身を出さない**。出すのは次の 5 つだけ: 式の番号、行の前の部分を伏せた形、値の長さ、値の文字の種類（英字・数字・記号の有無）、件数。
- 前の部分を伏せた形は、当たった値の始まりより前の文字を、次の順で伏せて作る（第 7.3 版。第 7.2 版の段2は `=` `:` のすぐ後ろしか見ず、区切りの後に空白や引用符が入る形・`=/`・C9 の後ろの値・短い `Bearer` の値が残ると 2 回目のマージ前の審査で分かったため、「値を探して消す」から「名前だけ残してほかを消す」へ変えた。2026-12-28）。
  1. 同じ行で C1〜C9 のどれかが当てた値の範囲を、ひと続きごとに `#` 1 文字に置き換える。
  2. 区切りの文字（タブ・改行・改ページ・復帰・空白・`:` `=` `"` `'` `{` `}` `[` `]` `(` `)` `,` `;` `&` `<` `>` `#`）を含まない文字の続き（語）を、次の 3 つが全部成り立つときだけ残し、ほかは語ごと `#` 1 文字に置き換える。(a) 語が `[A-Za-z_][A-Za-z0-9_.-]{0,31}` に丸ごと合う (b) 語の直前が行の始まりか、タブ・改行・改ページ・復帰・空白・`{` `(` `[` `,` `;` `&` `"` `'` のどれか（`=` や `:` の直後の語は名前とみなさない） (c) 語の直後に空白・`"`・`'` が 0 個以上続き、その次が `:` か `=`。式は語 `[^\t\n\f\r :="'{}\[\](),;&<>#]+`、直前 `(?:^|[\t\n\f\r {(\[,;&"'])$`、直後 `^[ "']*[:=]`。区切りの文字はそのまま残る。
     - 残してよいと決めた漏れ: 名前の形で直前が区切りの始まり・直後が `:` か `=` の語は、値でも残る（例 `a: b: c` の `b`）。これは入れ子の名前の形と見分けられないため。
  3. 8 文字以上の英数字の続きを `#` に置き換える。
  4. 後ろの 40 文字だけを残し、制御文字を `?` に置き換える。
- 手元の試し（第 7.2 版、2026-12-28、Python）: 試験の見本の全部と 1 行に値が 2 つある行 5 形で、前の部分を伏せた形 42 個に偽の値は 0 個だった。当たる式の番号は前の版と全部同じだった。
- 手元の試し（第 7.3 版、2026-12-28、Python。手元の写し）: 既存の試験 13 件は変えずに ok。2 回目の審査の 19 形（漏れた 7 形を含む）と足した 8 形（`x=abc==`・`a=b=c`・`key: 'q1'`・`name=Bob&pw=x1`・`[q1, w2]`・`Authorization: Basic ab12`・`user:pw1@host`・`v='q 1'`）の 27 形で、前の部分に値が出た行は 0 行。試験の見本と合わせた 110 行で、当たる式の番号は第 7.2 版と全部同じだった。
- 当たりのうち「鍵ではない」と決めたものは、式の番号と前の部分を伏せた形と長さの組で monitoring/log-archive の許可一覧（allowlist.tsv（新規））に書く。
- 便1b の**前に**、C1〜C9 で本番の直近 7 日を数えて基準値を取る（中身は出さない。審査 H4）。結果は §11。

**受付の記録の「頼まれた道」の中の当たり（第 8.1 版。PO 2026-12-29「1」: 外からの攻撃の送りつけは知らせの数に入れない）**

- 対象の行（受付の記録）: 次のどちらかの形の行だけ。式は `re.ASCII` で組み立てる。
  - nginx の受付の記録: `^[^\t\n\f\r ]+ [^\t\n\f\r ]+ [^\t\n\f\r ]+ \[[^\]]*\] "((?:[^"\x5c]|\x5c.)*)" (\d{3}) `
  - uvicorn の受付の記録: `^INFO: +[^\t\n\f\r ]+ - "((?:[^"\x5c]|\x5c.)*)" (\d{3}) `
  - 1 つ目のかっこが「頼まれた道」（引用符の中。`GET /道?問い HTTP/1.1` の形）、2 つ目が返事の番号。
- 外す当たり: 式が **C3 か C8** で、当たった値の始まりが「頼まれた道」の中にあり、次のどれかに当たるもの。
  1. 返事の番号が 300〜499（よそへ回した・断った）。
  2. 「頼まれた道」が `^[A-Z]+ /[^ ]* HTTP/\d(?:\.\d)?$` の形でない（壊れた頼み）。
  3. 当たった値が `?` より前（道の部分）にある。§2-3 で「道の中の札は伏せない」と決めた形。
- 外した当たりは `not_allowlisted` に入れず、表の行にも出さず、別の数 `# request_line_hits=N`（`# not_allowlisted=` の 1 行前）として出す。`# hits` の式ごとの数には入れる。知らせ（Discord）は送らない。毎週の数え（便4）で件数を見る。
- 外さない当たり: C1・C2・C4〜C7・C9 は、頼まれた道の中でも外さない（問いの中の `password=`・`token=`・`?code=` などは今までどおり数える）。返事が 200 番台・500 番台の「問い」（`?` より後ろ）の C3・C8 も外さない。
- 根拠（2026-12-29 Opus 実測。§11）:
  - 本番の直近 7 日（伏せる前）で、受付の記録の C3 の当たりは 1,248 件。返事は、よそへ回した 347・断った 62・無い 252・アプリの表紙だけ 587（中身の無い同じ表紙。大きさ 1,342 か 2,444 バイト。`frontend/nginx.conf:53` の `try_files $uri $uri/ /index.html;` で、無い道にも表紙を返す）。中身を渡した返事は 0 件。§2-1 の 19 本で伏せた後に当てると、この節で外れるのは C3 1,213 件・C8 9 件の計 1,222 件。
  - アプリの画面の道の札は `:id`・`:key`・`:carrier` だけで、鍵を道に入れる画面は無い。サーバー側にも、道に札を入れる受け口は無い。
- 弊害: 将来、道に鍵を入れる受け口を作ると、K4 の知らせが鳴らない。→ 対策: そういう受け口は作らない（§2-3）。作るときは、この節と R に名前つきの式を足す設計を先に通す。`request_line_hits` が週に 2,000 件を超えたら（基準値は 7 日で 1,222）、Opus が形を読む。

**許可一覧に載せる形（第 8.1 版で 6 形、第 8.3 版で 3 形を足して 9 形。どれも鍵ではないと実物で確かめた）**

| 式 | 前の部分を伏せた形 | 長さ | 鍵ではない理由 |
|---|---|---|---|
| C3 | `#:#:#,#: #] # Request: # https:#[#]=#&#[` | 43 | 買取価格の取り込みの問いの名前（`backend/app/services/buyback_scraper/homura.py:96-97` の `product_sub_category_product_category_id_eq`） |
| C5 | `erge_same_post=#&fresh_only=#&work_code=` | 19 | 作品の番号（`frontend/src/pages/inventory/inventoryRowsQuery.ts:37` の `work_code`。画面の言葉は「作品」） |
| C3 | `&client_id=#&#_uri=#&scope=#&#=#&code_#=` | 43 | ログインの受け渡しの照合用の値（code_challenge。仕組み上、公開してよい値） |
| C5 | `&client_id=#&#_uri=#&scope=#&#=#&code_#=` | 43 | 同上 |
| C6 | `#]: # # # # # # #: # # # # # # # offer: ` | 22 | sshd が書く鍵の方式の名前（`sk-ssh-ed25519…` の `sk-` が頭の決まった鍵と同じ形） |
| C8 | `#:#:#:# # #[#]: # # # # # # ` | 14 | sshd が書く相手の番地（`invalid user password` の後ろ） |
| C3 | `# #) # # # # # table_schema='#' # # # ('` | 42 | データベースの見せ物（ビュー）の名前（`tenant_001__tenant_invoice_payment_methods`。名前を作る式は `migrations/20261017_130100_create_ai_ro_views.sql:54` と `migrations/20261024_100000_create_ai_cloud_meta.sql:157` の `vname := t.sch \|\| '__' \|\| t.rel`）。PostgreSQL の記録の表の有無の問い合わせ（第 8.3 版） |
| C3 | ` rows=# ms=# result=# sql=# #(#) # # # #` | 42 | 同上（アプリの問い合わせの記録） |
| C3 | `# #:#:# # [#] LOG:  #: # #(#) # # # #` | 42 | 同上（PostgreSQL の記録） |

- 書く所は monitoring/log-archive/allowlist.tsv（1 行 1 形。4 列目に上の理由を短く書く）。表の文字は試験で allowlist.tsv と 1 文字ずつ比べる（K20）。

**当たりが出たときの扱い（第 3 版で変えた。審査 2 回目 重大4）**

- 書き出し（§3）は、当たりがあっても**止めない**。止めると、その日が書き出されないまま Loki から消える（10 日の余裕を食う）。
- 必ず暗号化して置き、当たりの件数を一覧（`manifest.tsv`）に残す。許可一覧に無い当たりが 1 件でもあれば、pushgateway に `log_archive_suspect_hits` を送り、Discord に知らせる（便2a の間は §3 の手順 5 のとおり Opus が読む）。
- 知らせを受けたら、Opus が当たりの形（中身は出さない）を読む。本物の鍵なら、R に式を足して便1b と同じ道で反映し、10 日以内にその日を書き出し直す（古いファイルは書き出し直しの後で消す）。鍵でなければ許可一覧に足す。

### 2-3. 伏せないと決めた形

- URL の道の中に札が入る形（例: `/register/<札>`、`/bot<番号>:<札>/`）。道の中の長い文字の並びは、入れ物の番号やハッシュと見分けられない。伏せると、障害の調べに要る番号まで消える。→ C3 で数え、毎週の数え（便4）で見張る。新しい形が出たら、名前つきの式を R に足す。受付の記録の頼まれた道の中の C3・C8 の当たりは、K4 の知らせの数から外して別に数える（第 8.1 版。§2-2）。
- `password 値` のように、名前と値の間が空白だけの形。sshd の `Failed password for invalid user` のような普通の文と見分けられない。→ C8 で数える。
- 名前の無い、値だけの鍵（引用符の中に鍵だけがある形）。→ R14 で頭の決まった鍵だけ伏せる。それ以外は C3 で数える。
- 16 文字より短い単独の `Bearer 値`（審査 3 回目 中6）。`missing bearer token` のような普通の文と見分けるため、R12 は 16 文字以上だけを伏せる。→ C2 で数える（数字を含む 8 文字以上）。
- `Bearer` と札の間が全角の空白・NBSP の形（審査 3 回目 重大3）。Promtail（Go）の `\s` は全角の空白を含まないので、R10・R12 が当たらない。→ C2 で数える（`\u3000`・`\xa0` を見る）。
- `token:`・`Authorization:` の後ろが全角の空白・NBSP の形（審査 4 回目 軽3）。同じ理由で Go は伏せない。→ C2・C3 で数える。
- 数える式が当たる普通の行（審査 4 回目 軽2）: 40 文字以上の名前（例: `risk-assessment-pipeline-abcdefghijklmnop`。C3）、`?sort_key=…`・`?keyword=…`（C5）、`ホスト:番号/…@…` の形の URL（C4）。数える式は漏れを見落とさないために広く当てるので、これらは「誤りの当たり」として許可一覧（§2-2）に形で載せる。K20 の普通の行の見本では、この 3 形を「当たってよい行」として別に数え、それ以外の普通の行で 0 件を求める。
- 値の後ろに全角の空白・NBSP が続く形（例: `password=値　残り`）は、伏せ過ぎになる（全角の空白を値の続きとして `***` に含める）。漏れは起きない（審査 3 回目で Go と Python の同じ結果を確認する形。K18）。


---

## 3. 書き出し（別保管）のやり方

- 動かす場所: prod2 で動く GitHub の作業係（`self-hosted, salesanchor-vps`。recon §8b）。設定ファイルを人が prod2 に置かなくても、リポジトリの作業の定義だけで動く。
- 読む所: prod2 の中の `http://127.0.0.1:3100`（Loki の口。外へは出ない）。
- 便0 で分かった作業係の中身（実行 52256222000。第 8.6 版）: 利用者 `ubuntu`（`docker` の組に入っている）、Ubuntu 24.04.4・x86_64、Python 3.12.3、`age` と `logcli` は無い、`gzip`・`sha256sum`・`curl`・`jq`・`docker` はある、`sudo` はパスワードが要る、`/var/lib` は書けない、`/home/ubuntu` と `/opt/salesanchor-monitoring` は書ける、区画は `/` の 1 つだけ（197G のうち空き 154G）、Loki 3.7.2 の `/ready` は 200。PyYAML の有無は調べていない（未確認）→ 作業の最初の段で `python3 -c "import yaml"` を確かめ、無ければ止めて設計に戻す。
- 道具: logcli（Loki 公式の読み出し道具）と age。どちらも公式の配布物を、作業のたびに一時置き場へ取ってきて、SHA-256 が下の値と違えば止める（第 8.6 版。作業係の家に入れっぱなしにしないので、置き換えられても次の回で気づく。取ってくる形は `.github/workflows/monitoring-check.yml:104` の lokitool と同じ）。展開は `tar`・`unzip` の有無を便0で調べていないため、Python の標準の `python3 -m tarfile -e`・`python3 -m zipfile -e` を使う。
  - age 1.4.0: `https://github.com/FiloSottile/age/releases/download/v1.4.0/age-v1.4.0-linux-amd64.tar.gz`、SHA-256 `63d2f666efd5456eff86c956449ecb322f2b6eb6c5a5af4714ebb318650867cd`（GitHub の配布物の記録の値。2026-12-31 Opus が `gh api` で読んだ）。1.3.0 以上なので量子計算機に強い形の鍵で閉じられる（§1-1）。
  - logcli 3.7.2（Loki と同じ版）: `https://github.com/grafana/loki/releases/download/v3.7.2/logcli-linux-amd64.zip`、SHA-256 `7850d566d2af10d7adf255ed9452de632ab20c0f269dc61fac7f70bed4d99e48`（GitHub の配布物の記録の値と、Grafana が載せた `SHA256SUMS` の値が一致。2026-12-31 Opus が両方を読んだ）。
  - logcli 3.7.2 の指定は、公式の元のコード（grafana/loki の v3.7.2 の cmd/logcli/main.go）で確かめた: `--include-common-labels`・`--forward`・`--batch`・`--quiet`・`--addr`・`-o jsonl` がある。`--from`・`--to` は Go の `time.RFC3339Nano` で読むので、`2026-07-25T00:00:00Z` の形（終わりに `Z`）で渡す。`-o jsonl` の 1 行は `{"labels":{…},"line":"…","timestamp":"…"}`（同じ版の pkg/logcli/output/jsonl.go）。
- 1 日分の手順（UTC の 0 時〜24 時）:
  1. 期待の行数を数える。`sum(count_over_time({job=~".+"}[1d]))` を、時刻を「翌日 0 時の 1 ナノ秒前」にして数える（第 8.6 版: `curl` で `http://127.0.0.1:3100/loki/api/v1/query` に `query` と `time`（ナノ秒の整数）を渡し、返事の `data.result[0].value[1]` を読む。結果が空なら 0 行）（logcli は `[開始, 終了)` で読むので、それに合わせる。審査 M1）。
  2. logcli で書き出す。指定は `query '{job=~".+"}' --from=<その日 0 時> --to=<翌日 0 時> --limit=0 --batch=5000 --forward --timezone=UTC --include-common-labels -o jsonl` とする（審査 M1。既定の 30 行打ち切り・同じ時刻 1,000 行超えの失敗・ラベル落ちを防ぐ）。1 時間ずつ順番に流し、同時に流すのは 1 本だけ。logcli の終わりの番号（rc）が 0 でなければ失敗で止める。
  3. 行数を数える。1. と一致しなければ失敗で止める。
  4. §2-1 の 19 本で伏せ直す。当てるのは各行の `line` の値だけ（JSON を読んでから当て、書き戻す。JSON のままの文字に当てると、`\"` などの書き方の違いで Promtail と結果がずれる。第 8.6 版）。`labels` と `timestamp` は変えない。式は `monitoring/promtail/promtail.yml` を Python で読み、monitoring/log-archive/rx.py（新規）で `re.ASCII` と `\s` の置き換えを当ててから使う（§2-1 の決まり。K18 で Promtail と同じ結果を確かめた式）。
  5. 伏せた後の行を §2-2 の数える式で数える。**当たりがあっても止めない**（審査 2 回目 重大4）。件数を一覧に残し、許可一覧に無い当たりがあれば知らせる（§2-2）。便2a の間は Opus が手で流すので、知らせは「Opus が作業の記録の `not_allowlisted` を読み、0 でなければ PO に伝える」で代える。pushgateway と Discord への知らせは毎日の作業と一緒に便2b で作る（第 8.6 版）。
  6. 圧縮し、age で公開鍵 2 本（主・控え）あてに暗号化する。
  7. 置き場 `/home/ubuntu/salesanchor-log-archive/YYYY/MM/YYYY-MM-DD.jsonl.gz.age` に置く（第 8.6 版で確定。便0 で `/var/lib` は書けず、`sudo` はパスワードが要った。作業係の家なら無制限の鍵も PO の同意票も要らない。置き場は権限 700。中は暗号化済みなので、同じ作業係の別の作業から見えても開けない）。書くときは同じ置き場の中の一時の名前に書いてから名前を変える（途中で止まっても壊れたファイルが正しい名前で残らない）。一覧に同じ日がすでにあれば、その日は書かずに飛ばす（上書きしない）。平文の一時ファイルは消す。
  8. 一覧（`manifest.tsv`）に 1 行足す。中身は、日付・期待の行数・書き出した行数・数える式の当たりの件数（式ごと）・許可一覧に無い当たりの件数・暗号化したファイルのハッシュ・書いた時刻・書き出し直しの回数。
- 試験で必ず確かめること: 共通のラベルを含めた書き出しで、`job` と `container_name` が各行に残ること（`--include-common-labels` の出力の形は審査で未確認のため、便2a の最初の 1 日で確かめる）。

### 3-1. 作業の記録に中身を出さない決まり（公開リポジトリのため。審査 H3）

リポジトリは公開で、GitHub の作業の記録は誰でも読める。書き出しの作業は、伏せる前の生の行を扱う。そのため、次を作業の定義の決まりにする。

- 起動は `schedule` と `workflow_dispatch` だけにする。`ref` は main に固定する（PR から起動させない）。
- 作業の記録に出すのは、日付・件数・ハッシュ・式の番号だけ。
- logcli の出力は、直接ファイルへ書く（画面に出さない）。
- `set -x` を使わない。
- 成果物の添付（artifact のアップロード）を使わない。
- 一時置き場は `umask 077` で作った専用の場所にする。`trap` で、成功しても失敗しても必ず片付ける。
- 試験（monitoring/scripts/tests/test_log_archive_workflow.py（新規））で、作業の定義に禁止の形が無いことを確かめる。禁止の形は `set -x`、`upload-artifact`、`pull_request`、logcli の出力を画面に出す形。

### 3-2. 今ある古い分と毎日の分

- 今ある古い分は便2aで、1 日ずつ順番に書き出す。範囲は 2026-07-25 からの約 66 日、約 1.0GB。
- 毎日の分は便2bで動かす。毎日、「80 日前より古くて一覧に無い日」を**全部**書き出す（失敗した日は次の日に自動で取り直す。審査 H1）。
- Loki は 90 日で消す。だから 80 日前の時点で、10 日の余裕がある。
- 別保管は 3 年（1095 日）残して消す（PO 2026-12-28。はじめ「1」で 1 年と決め、同じ日に「3年分行ける？いけるなら3年分で進める」で 3 年に変えた。置き場は prod2 のまま、外のクラウドは使わない）。消すのは便2bの毎日の作業で、書き出しの後に次の決まりで行う。
  - 対象: 置き場の中で名前が `YYYY-MM-DD.jsonl.gz.age` の形に一致し、その日付が「今日（UTC）の 1095 日前」より前のファイルだけ。形に一致しないファイル・置き場の外・一覧（manifest.tsv）は消さない。
  - 1 回に消すのは 3 個まで。4 個以上が対象になったら 1 個も消さずに止めて知らせる（時計の狂いや日付の読み違いで大量に消すのを防ぐ。ふだんは 1 日 1 個）。
  - 消したら一覧のその日の行に「消した時刻」を書き足す（行は消さない）。作業の記録には日付と個数だけ出す。
  - 一番古い 2026-07-25 の分が消えるのは 2029-07-24 ごろ。それまでは消す対象 0 個が続く。
  - 消したファイルは戻せない。この消し方は PO の決定（2026-12-28）に基づくので、毎回の同意票は要らない。年数を変えるときは PO の判断とする。
- 80 日前の日の行はもう増えない。Promtail が送る行の時刻は読んだ時刻で、Loki は 1 週間より古い時刻の行を受け付けない（`reject_old_samples_max_age: 1w`、recon §3）。

---

## 4. Loki の設定の変更（便3）

`monitoring/loki/loki-config.yaml` を次のように変える（審査 #3 で 3.7.2 の `-verify-config` 合格を確認）。

変更前（`monitoring/loki/loki-config.yaml:28-29`）:

```yaml
limits_config:
  retention_period: 30d
```

変更後（`limits_config` は 1 つのまま、30d を書き換える。compactor を足す。1 回の変更で入れる。審査 L2）:

```yaml
compactor:
  working_directory: /loki/compactor
  delete_request_store: filesystem
  retention_enabled: true
  retention_delete_delay: 2h
limits_config:
  retention_period: 2160h
  deletion_mode: disabled
```

- `retention_period` は 0 や空にしない（F1）。
- `deletion_mode: disabled` にすると、消す API（`/loki/api/v1/delete`）は POST・GET とも 403 になる（審査 #3 で実物確認）。3100 や 13100 に届いた人が、監査の記録（ADR-1024）を消せないようにするため。
- prod2 への置き方: 今の決まり通り、人が `/opt/salesanchor-monitoring` に置いて Loki を入れ直す（recon §8b）。**PO の同意票が要る作業**（無制限の鍵・本番の入れ物の入れ直し）。main への合流と prod2 への配置は**同じ日**に行う（置き忘れの見張りが合流の翌日にずれを出さないため。審査 L3）。
- 置いた後は、毎日の置き忘れの見張り（`monitoring/scripts/check_config_drift.sh`）でずれが 0 であることを確かめる。
- **便3を始める条件**（3 つ全部が○のときだけ始める。審査 H1）:
  1. 一覧で、「80 日前まで」の欠けが 0 日。
  2. 毎日の書き出しが、最後に成功してから 36 時間以内。
  3. 止まりの警報が、試しで Discord に届いたことがある（K13）。

### 4-1. いま 90 日以内に残っている鍵の行の片付け（一度だけ）

- 対象は、**形が確かな平文の行だけ**（審査 2 回目 重大5）。直近 7 日で 33 行（Discord 12、password 2、URL の札 19）。消す API の式は次の 3 つの形に限る: R1（Discord の送り先の鍵）、R8（URL の札）、R2〜R4 のうち password 系の名前。`token: missing` のような普通の行まで消さないよう、token 系の `:` の形・cookie・Authorization は消す式に入れない（それらは 90 日で自然に消える。それまでの間は数える式で件数を見張る）。
- 消す前に、消す式ごとの行の数を 2026-09-29〜12-21 の 1 日ずつで数え、その数を PO の同意票に書く。消した後に数え直し、消した数が同意票の数と同じことを確かめる。
- やり方（審査 M2・L5）:
  1. 当たる行だけを書き出す。伏せて暗号化し、別保管の `corrections/` に入れる（行が消えても、伏せた形で残す）。
  2. 一時的に `deletion_mode: filter-and-delete` にする。
  3. 消す API に頼む。依頼の中身（`query`・`start`・`end`）は **URL の後ろに付ける**（本文に入れる形は 400 で失敗する）。
  4. 依頼の状態が `processed` になるまで待つ。そのあと、さらに 2 時間待つ（`retention_delete_delay`）。
  5. `deletion_mode: disabled` に戻す。**戻した後で**数え直し、0 行であることを確かめる（戻す前の 0 は、検索のときの絞り込みだけのことがある）。
  6. 置き忘れの見張りで、ずれが 0 であることを確かめる。

---

## 5. 開ける手順（PO だけ）

1. PO が、開けたい日と理由をチャットで書く（この文が許可の記録になる）。
2. AI が、その日のファイルの名前とハッシュを一覧から示す。
3. PO が `!` で台本（scripts/log-archive/retrieve.sh（新規）、便4で作る）を流す。台本はファイルを Mac に持ってきて、秘密鍵で開ける。そのあと、開けた日付・時刻・ファイル名・ハッシュを、リポジトリの台帳（docs/handoff/log-retention-archive/retrievals.md（新規））に 1 行足す。
4. 開けた平文は Mac の中だけに置き、使い終わったら消す。

- サーバーへファイルを取りに行く道は 2 つ（無制限の鍵、読み取り専用の鍵の `cat`）。どちらの道も prod2 の auth.log に残る。
- 台本を使わずに開けた場合は、台帳に残らない（§1-2）。

---

## 受け入れ基準

| 基準 | 検証方法 |
|------|---------|
| K0 便1a の前後で、Promtail が送る行の 1 時間あたりの数が、前の 2 倍以内。位置の控えが名前付きの置き場にあり、行の数が前の控えと同じ | Grafana 経由の `sum(count_over_time({job=~".+"}[1h]))` を、反映の前 3 時間と後 3 時間で比べる。控えの行の数は、deploy の作業の記録に出す件数で比べる |
| K1 伏せる式 19 本が、偽の鍵の見本を全部 `***` にする。見本は、式ごとに 5 行以上と、審査 H4 で漏れた 11 の形・審査 2 回目 重大3 の形・審査 3 回目 重大3 の形（日本語のすぐ後ろの名前 `設定password=`・`変更token=`・`認証pwd=`、値の後ろの全角の空白・NBSP・`\x0b`）を各 1 行以上 | CI: monitoring/scripts/tests/test_promtail_redact.py（新規）。本物の Promtail の入れ物 `grafana/promtail:3.6.11` に、**係ごとに 1 係だけの設定を作って** `-stdin -dry-run -config.expand-env=true` で流し、伏せた結果を照合する（`-stdin` は最初の係しか使わない。審査 M8）。照合は画面の出力ではなく、試験の中で立てた受け取り口（Loki の push を受ける小さな受け口）に送らせた行の本文で、時刻の順に比べる（画面の出力は `\x0b` がタブになり、行の頭と終わりの空白が消えるため。審査 4 回目 中3）。`-check-syntax` の合格だけでは○にしない（審査 2 回目 重大1） |
| K2 普通の行の見本 200 行（今の本番の行の形を偽の値で作る。審査 2 回目 重大5 の 9 形、審査 3 回目 中2 の `task-…`・`disk-…`・`risk-…` の 3 形、日本語と全角の空白を含む行を含む）は 1 文字も変わらない。ただし §2-1 の「変わってよい行」は、その通りに変わる | 同上 |
| K3 4 つの係の伏せ字の段が同じ並び | 同上（YAML を読んで比べる） |
| K4 便1b の本番反映後 24 時間、新しく入った行で、数える式 C1〜C9 の当たりのうち許可一覧に無いものが 0 件（§2-2 の「受付の記録の頼まれた道の中の当たり」は `request_line_hits` として別に数え、0 件の対象に入れない） | monitoring/log-archive/count_suspects.py（新規）を Grafana 経由で 1 時間ずつ 24 回。出すのは件数と式の番号・名前・長さ・文字の種類だけ |
| K5 書き出しの試し 1 日分の間、Loki のメモリ（`process_resident_memory_bytes{job="loki"}` の最大）が 429,496,729 バイト（便2a-M の後の上限 536,870,912 バイトの 80%。第 8.7 版。前は上限 268,435,456 バイトの 80% の 214,748,364 バイト）以下。Loki の再起動 0 回。試しの前の 3 日の基準値がすでに目安以上なら、試しをせずに設計へ戻す（第 8.6 版までの目安で 2026-12-31 に戻った。§11）（審査 2 回目 軽3） | Prometheus で、試しの間の `max_over_time(process_resident_memory_bytes{job="loki"}[<試しの時間>])` と、`process_start_time_seconds{job="loki"}` が前後で同じこと（便0.5 で収集を足してから測る。審査 H5） |
| K6 古い分の全部の日で、書き出した行数 = 期待の行数 | `manifest.tsv` の 2 つの数の差が 0 の日数 = 全日数 |
| K7 別保管のファイルを、秘密鍵なしでは開けない | prod2 で `age -d` を秘密鍵なしで試し、失敗すること。prod2 の置き場・作業係の家・リポジトリで、鍵の形の式 `AGE-SECRET-KEY-(PQ-)?1[0-9A-Z]{50,}` に当たる文字列が 0 件（審査 M6。第 8.4 版で量子計算機に強い形の `PQ-` にも当たるようにした） |
| K8 PO の Mac で、主の鍵と控えの鍵のどちらでも 1 日分を開けられ、行数が一覧と一致。台帳が 2 行増える | PO が `!` で scripts/log-archive/retrieve.sh（新規）を 2 回（主・控え）流す。台帳の行の数を前後で比べる（審査 M5） |
| K9 Loki の `/config` で `retention_enabled: true`・`retention_period: 90d`・`deletion_mode: disabled` | Grafana 経由で `/config` を読む（3.7.2 は `2160h` を `90d` と表示する。審査 L1） |
| K10 便3の 3 日後、2026-07-25 から 91 日前までの全部の日で 0 行。89 日前の日は行がある | `count_over_time` を 1 日ずつ全部の日で数える（審査 L4） |
| K11 消す API が 403 | prod2 の中から `POST /loki/api/v1/delete?query=...&start=...&end=...` を、期間が未来の 1 秒だけで試す（消す物が無い頼み方） |
| K12 毎日の書き出しが 14 日続けて成功し、欠けは 0 日 | 作業の記録と、pushgateway の欠けの日数の値 |
| K13 欠けがあると知らせが来る。止まっても、値が無くても、数える式の当たりがあっても知らせが来る | 試しの置き場で 1 日分を抜いて見張りを流し、Discord に届くこと。Prometheus の警報の試験（`monitoring/prometheus/tests/alert_rules_test.yml` に、36 時間古い場合・値が無い場合（`or absent(...)`。審査 2 回目 中2）・当たり 1 件の場合の試験を足す）が CI で通ること |
| K14 片付けの後、90 日以内で、数える式 C1〜C9 の当たりのうち許可一覧に無いものが 0 件（§4-1 で消さないと決めた形は、件数が減り続けていれば○。91 日目に 0 件） | monitoring/log-archive/count_suspects.py（新規）を 1 日ずつ 90 日 |
| K15 compactor を入れた後 8 日、Loki のメモリが 429,496,729 バイト（上限 512M の 80%。第 8.7 版で K5 とそろえた。前は 214,748,364 バイト）以下で、再起動 0 回（測る日数は 8 日、書き出しが止まったときに戻すのは 7 日止まったら、に設計書と ADR-1097 をそろえた。審査 2 回目 軽2） | Prometheus の `max_over_time(process_resident_memory_bytes{job="loki"}[8d])` と、`process_start_time_seconds{job="loki"}` の変化の回数（Prometheus の保管は 30 日なので、8 日分はそこに残る） |
| K16 作業の定義に、中身を出す形が無い | CI: monitoring/scripts/tests/test_log_archive_workflow.py（新規）（§3-1 の禁止の形が 0 件） |
| K17 別保管の置き場の区画が、空き容量の警報の対象に入っている | 便0で、今の空き容量の警報の式（`monitoring/prometheus/alert_rules.yml`）が置き場の区画を見ているかを読む。見ていなければ便2aで足す（審査 L6） |
| K18 伏せる式 19 本を、Promtail（Go）と書き出しの道具（Python。§2-1 の `re.ASCII` と `\s` の置き換えの決まりを monitoring/log-archive/rx.py（新規）で当てたもの）に同じ見本で流すと、全部の行で出力が 1 文字も違わない。見本に日本語・全角の空白・NBSP・`\x0b` を含む行を入れる | CI: monitoring/scripts/tests/test_promtail_redact.py（新規）で、K1・K2 の見本を両方に流して比べる（Promtail 側は K1 と同じ受け取り口で受けた本文。長い s・ケルビン記号を含む行も入れる。審査 4 回目 中3・軽1） |
| K19 便1a の段（§1-3 の 5.）: 確かめ (a)(b) で失敗する設定なら作り直さない。引っ越しに失敗・打ち切りなら今の promtail を起こし直す。**設定のファイルだけが変わったときも作り直す**。何も変わらなければ作り直さない。作り直した後 60 秒で、再起動 0 回・起きた時刻が新しい・入れ物の中の設定の sha256 が手元と同じ・新しい入れ物の起きた後の行が Loki に届く。作り直さない回は、60 秒で再起動の回数が増えず・直近 60 分の行が Loki に届く（起きた時刻が 60 日前でも聞く範囲は 60 分）。promtail の段が失敗しても DB の移行・smoke・Finalize・Verify は動き、`/design/` の緊急遮断と失敗の知らせの段は動かず、最後の段が `::warning::` と Discord の知らせを出し、実行全体は成功のまま。`up` の失敗では、引っ越し済みの回でも今ある入れ物を起こしにいく（起こせなくても後片付けを終え「止まったまま」を記録に出す）。compose の定義だけの変更（`config-hash` の札の違い）でも作り直す。状態は `.State.Status` で見る（再起動を繰り返す入れ物は動いていないと見る）。行の数の空の答えは 0 行とし、作り直した回は聞き直す。控えの伏せ字の段が係ごとに今より少なければ戻さない。起きない・再起動を繰り返すときだけ確かめに通った控えの設定へ戻し、Loki に届かないだけなら戻さない | CI: monitoring/scripts/tests/test_promtail_apply.py（新規）（偽の docker で、§1-3 の 6. の場合の呼ばれた順番と引数を照合。止まった入れ物・字下げのある控え・Loki に届かないときは戻さない・控えの場所が `/tmp` なら戻さない、を含む）。同じファイルで本物の像 `grafana/promtail:3.6.11` を使い、確かめ (a)(b) を台本と同じ引数で流す。CI: `.github/workflows/deploy.yml` を YAML で読み、promtail の段が Finalize の後・`continue-on-error: true`・`command_timeout` あり・`timeout 8m` で台本を呼ぶ、「Notify promtail apply failed」の段が job の最後の段で `exit 1` を含まない、ことを確かめる試験（同じ試験のファイル）。`.github/workflows/monitoring-check.yml` にこの試験の行と、変更の検出の式の \.github/workflows/deploy\.yml があることも同じ試験で確かめる（test_count_suspects.py の行は便1b の前に足すので、便1a の試験では求めない）。本番: 便1a と便1b の反映の作業の記録に出る数（再起動の回数・sha256 の一致・起きた後の行の数） |
| K20 数える式 C1〜C9 が、偽の鍵の見本（伏せる前。日本語のすぐ後ろの名前・全角の空白・NBSP・単独の短い `Bearer`・`/` を含む URL のパスワードを含む）に全部当たり、伏せた後・普通の行の見本（`task-…` などを含む）には 0 件（§2-3 の伏せない形と、§2-3 の「数える式が当たる普通の行」3 形を除く。3 形は当たることを別に確かめる）。第 8.1 版で次も足す: (a) 受付の記録で返事 404 の道の中の 40 文字以上の並び・返事 200 の道の部分の並び・壊れた頼みの中の並び・`/pass HTTP/1.1"` の C8 は `request_line_hits` に入り `not_allowlisted` に入らない (b) 返事 200 の問いの部分（`?` より後ろ）の 40 文字以上の並び・受付の記録でない行（アプリの記録）の並び・頼まれた道の中の `?token=値`（C2・C5）は `not_allowlisted` に入る (c) monitoring/log-archive/allowlist.tsv が §2-2 の許可一覧の表の 6 形と 1 文字ずつ同じで、どの行も 4 列 (d) 外した当たりは表の行に出さず、`# hits` の式ごとの数には入れる。R19 の試験は K1・K2・K18（便1b）で行う: `[dist] spreadsheetId 検証 OK: <44 文字> / title=x`・`spreadsheet_id=<44 文字> owners=x` の番号が `***` になり、`spreadsheet` だけの行と 24 文字以下の値は変わらない | CI: monitoring/log-archive/test_count_suspects.py（新規） |
| K22 別保管の消し方: 1095 日より古い形の合ったファイルだけを消し、1095 日以内・形の違うファイル・一覧は残す。対象が 4 個以上なら 1 個も消さずに止まって知らせる。消した日は一覧に時刻が残る | CI: monitoring/scripts/tests/test_log_archive_prune.py（新規）で、偽の置き場（日付を変えたファイル）に流す。本番では 2029-07-25 以降の最初の回に、消えた個数 1・一覧の時刻を読む（2026-07-25 の 1095 日後が 2029-07-24 で、規則は「1095 日前より前」なので 1 日後の回に消える。審査の指摘で直した） |
| K23 便2a-M の後 3 日（72 時間）、Loki がメモリ不足で落ちない。上限が 536,870,912 バイトになっている | Prometheus で、置き直しの時刻から 72 時間の `changes(process_start_time_seconds{job="loki"}[72h])` が 0、`node_vmstat_oom_kill{instance="mgmt-vps"}` の増えが 0、`max_over_time(process_resident_memory_bytes{job="loki"}[72h])` が 429,496,729 バイト以下。置き直しの直後に prod2 で `docker inspect` の `HostConfig.Memory` が 536870912。翌日の置き忘れの見張り `monitoring_config_drift_files` が 0 |
| K21 本番の Loki で、直近 7 日の 30 分ごとの区切りの行の数（`{job=~".+"}`）に 0 の区切りが無い（§1-3 の 5. の 9. の「どの 60 分にも行がある」の前提。30 分の区切りが全部 1 行以上なら、どの 60 分にも区切りが 1 つ丸ごと入る。0 の区切りがあれば便1a に進まず設計へ戻す） | 便1a の前に Grafana 経由で `sum(count_over_time({job=~".+"}[30m])) or vector(0)` を step 30 分で 1 日ずつ 7 回聞き（開始はその日の 00:30、終わりは翌日 00:00（UTC）。0 時〜翌 0 時で聞くと 49 点になるため。審査 7 回目 軽1。1 回 48 点。1 週を 1 回で聞くと時間切れになるため。recon §3）、**点が 336 個そろい、最小が 1 以上**で○（`or vector(0)` が無いと行が 0 の区切りに点が返らず、0 を見落とす。審査 6 回目に Loki 3.7.2 の実物で確認。点が 336 個に足りなければ×として調べる） |

---

## 技術 How・KPI

- KPI-1: 90 日以内に、許可一覧に無い数える式の当たりが 0 件（K4・K14）。伏せる式が Go と Python で同じ（K18）。
- KPI-2: 別保管の欠けた日が 0 日（K6・K12）。
- KPI-3: 91 日より前を Grafana で検索して 0 行（K10）。
- KPI-4: サーバー・GitHub にある秘密鍵が 0 本（K7）。
- 技術選択:
  - 伏せる場所は Promtail にする。理由: 記録が Loki に入る前の 1 か所だから。アプリごとに直すと漏れが出る（PR #5979 と redis-log-mask はアプリ側の 2 か所で、残りの道を塞げない）。
  - 暗号は age の公開鍵方式にする。理由: サーバーは閉じるだけで開けられないので、S6 を満たす。パスワード方式だと、サーバーにパスワードを置くことになる。
  - 書き出しは logcli にする。理由: Loki 公式の読み出し道具で、続きの読み出しや時間の区切りを自分で書かずに済む。
  - 動かす場所は prod2 の GitHub の作業係にする。理由: prod2 に人がファイルを置く作業を毎日にしない。作業の中身はリポジトリで見られる。
  - 位置の控えは名前付きの置き場に移す。理由: 置き場に移せば、何度作り直しても読み直しが起きない。`docker compose restart` で済ませる案は、差し込みの取り直しが未確認なので選ばない（審査 H2・未確認）。
  - Loki のメモリは Prometheus の収集で取る。理由: 7 日分が Prometheus に自動で残る。作業係で 15 秒ごとに取る案は、作業係が 7 日動き続ける必要があり、止まると測れない。
- 選ばなかった案:
  - Loki の 2 つの置き場への振り分け: 1 台の Loki には「古いものを暗号化して別の所へ」の働きが無い（research.md §5）。
  - S3 などの外の置き場: 費用がかかる。PO の願いは同じ VPS。§9 に残す。
  - 書き出しの前に Loki の中身を全部伏せ直す: Loki は行の書き換えができない（消すだけ）。

---

## 弊害・トレードオフ

- 91 日より前は Grafana で見られなくなる。→ 対策: 別保管から PO が開ける（§5）。PO の手間がかかるが、これは願いの通りの分け方。
- 伏せ字で、障害の調べに要る文字まで消える。→ 対策: 値の部分だけを伏せ、名前・URL の場所・ホストは残す。普通の行 200 行で変わらないことを試験する（K2）。password 系の名前のすぐ後ろの 1 語は、普通の語でも伏せる（伏せ過ぎを選ぶ）。変わってよい行は §2-1 で固定する。
- 伏せる式が、新しい形の鍵を取り逃す。→ 対策: 数える式（§2-2）で毎週 90 日以内を数える（便4）。新しい形が出たら式を足す。
- 位置の控えを移す 1 回目（便1a）で失敗すると、記録ファイルを最初から読み直す（今の `.github/workflows/deploy.yml:570` のままだと、引っ越しの前に作り直されて必ず起きる。審査 2 回目 重大2）。読み直した行は「今の時刻」で入り、古い監査の記録が新しい日付で並ぶ。そこからさらに 90 日残る（審査 H2）。→ 対策: `.github/workflows/deploy.yml:570` と戻しの段から promtail を外し、専用の段（§1-3）で「止める → 写す → 行の数を確かめる → 置き場へ写す → 作り直す」の順にする。写せなければ今の promtail を起こし直して作り直さない。K0 で 2 倍を超えたら、便1b に進まずに設計へ戻す。
- compactor でメモリが増える（F5）。→ 対策: K15。429,496,729 バイト（第 8.7 版）を超えたら `retention_enabled: false` に戻す（戻し方 §8）。
- 書き出しの間に Loki が重くなる。→ 対策: 1 時間ずつ・同時 1 本で流す。K5 で測り、超えたら 30 分ずつにする。
- 毎日の書き出しが 10 日止まると、書き出す前に消える。→ 対策は 3 つ。
  - 欠けの見張り（1 日でも欠けたら当日知らせる）。
  - 止まりの警報（36 時間成功が無ければ知らせる。作業そのものが止まると欠けの見張りも黙るため。審査 M4）。
  - 7 日止まったら、`retention_enabled: false` に戻す（§8）。
- 秘密鍵を 2 本ともなくすと、別保管は二度と開けない（F6）。→ 対策: 3 か月ごとに開ける練習をする（K8 を繰り返す）。
- 秘密鍵が Google Keep にあるので、PO の Google のアカウントに入られると別保管を開けられる（第 8.5 版）。→ 対策: 2 段階の確認をオンにしておく。開けた記録は §5 で残る。
- Promtail は保守終了（recon §7）。→ 対策: Alloy への移行は別テーマ。そのときは、同じ 19 本の式と試験の見本を移す。
- 書き出しのとき数える式に当たっても止めないので、本物の鍵が暗号化した別保管に入ることがある。→ 対策: 別保管は PO の鍵でしか開けない（S6）。当たりは当日知らせ、10 日以内に式を足して書き出し直す（§2-2）。
- promtail の反映の失敗で実行全体を失敗にしない（審査 5 回目 中1）。GitHub の画面では緑のままになる。→ 対策: 最後の段が `::warning::` と、PO の Discord に決まった文を送る。伏せ字の無い設定が動き続ける回（便1b の反映の失敗）も、この知らせで気づく。
- prod2 の root になられると、別保管を消される。→ 対策なし（§1-2）。§9 で PO に選んでもらう。

---

## 計画票

1 便ごとに、変更 → 反映 → 測定 → 次。便の順番は変えない。消す設定（便3）は、書き出しと見張りがすべて動いた後に入れる（F1・審査 H1）。

| ステップ | 内容 | 担当 |
|---------|------|------|
| 便0 | 調べ（変更なし）: prod2 の作業係で 1 回だけ作業を流す。出すのは次の項目だけ: 利用者名、`docker` の可否、`age`・`logcli` の有無、OS、書ける場所、`127.0.0.1:3100/ready`、置き場の候補の区画の空き。結果で §3 の置き場と道具の入れ方を確定する。空き容量の警報の対象も読む（K17） | クラウドの Sonnet（作業の定義を書く）→ Opus（読む） |
| 便0.5 | 測る道: `monitoring/prometheus/prometheus.yml` に `loki` の収集（`loki:3100`）を足す。prod2 への配置は今の決まり通り（同意票は Loki の入れ直しを含まないので不要か、便0で確かめる） | クラウドの Sonnet → Opus |
| 便1a | 位置の控えの引っ越し: `docker-compose.exporters.yml` で控えを名前付きの置き場に移し、`monitoring/promtail/promtail.yml` の `positions.filename` をその置き場に向ける。`.github/workflows/deploy.yml:570` と戻しの段（`.github/workflows/deploy.yml:1366`）から promtail を外し、§1-3 の専用の段（Finalize の後・`continue-on-error: true`・最後の「Notify promtail apply failed」の段つき）と台本 monitoring/scripts/promtail_apply.sh（新規）を足す。段の試験 monitoring/scripts/tests/test_promtail_apply.py（新規）も作り、`.github/workflows/monitoring-check.yml` に試験の行と変更の検出の式を足す（§1-3）。前に K21 を数える。**伏せ字は入れない**（1 つずつ変えるため）。危険な道のため GO 手順 | クラウドの Sonnet |
| 便1a 測定 | K21（便1a の前）・K0・K19 | Opus |
| 便1b の前 | 数える道具と試験（K20）を先に作り、C1〜C9 で本番の直近 7 日の基準値を数える（§2-2）。このとき `.github/workflows/monitoring-check.yml` に `python3 monitoring/log-archive/test_count_suspects.py -v` の行を足す（審査 6 回目 中3） | Opus |
| 便1b | 伏せ字: `monitoring/promtail/promtail.yml` に §2-1 の 19 本 × 4 係を足す。試験 monitoring/scripts/tests/test_promtail_redact.py（新規。K1・K2・K3・K18）を作る。`.github/workflows/monitoring-check.yml` に試験の行を足す（足さないと CI で走らない。審査 M8）。反映は便1a の段で行う | クラウドの Sonnet |
| 便1b 測定 | K1〜K3・K18（CI）、K4（反映後 24 時間） | Opus |
| 便P（済み 2026-12-31） | PO が `!` で age の鍵を 2 本作る（手順書 `docs/handoff/log-retention-archive/runbook-binp-keys.md`）。公開鍵 2 本は PO の Mac の公開鍵だけのファイルに書き出し、AI はそのファイルだけを読んで monitoring/log-archive/recipients.txt（新規）に置く（第 8.4 版。約 2,000 文字の公開鍵を手で写さないため） | PO・Opus |
| 便2a | 書き出しの道具（monitoring/log-archive/export_day.sh（新規）・行の伏せ直しと数え monitoring/log-archive/redact_jsonl.py（新規））と、手で流す作業 .github/workflows/log-archive-export.yml（新規。日付の範囲を指定）を作る。数える道具 `monitoring/log-archive/count_suspects.py` は数える部分を関数に分けて使い回す（数え方は変えない）。§3-1 の決まりと K16 の試験 monitoring/scripts/tests/test_log_archive_workflow.py（新規）、書き出しの試験 monitoring/log-archive/test_export_day.py（新規）も作り、`.github/workflows/monitoring-check.yml` に試験の行と変更の検出の式を足す。カード `docs/handoff/log-retention-archive/card-bin2a.md`。まず 1 日だけ流して K5・K7 を測り、出力の形（ラベル）を確かめる。合格したら古い分を 1 日ずつ全部流す | クラウドの Sonnet → Opus が流す |
| 便2a-M | Loki のメモリの上限を上げる: `docker-compose.monitoring.yml` の `loki` の `memory: 256M` を `memory: 512M` にする（1 行だけ）。合流した日に、Opus が prod2 の `/opt/salesanchor-monitoring` に置いて Loki だけを入れ直す（手順はカード `docs/handoff/log-retention-archive/card-bin2a-m.md`）。K23 を 72 時間測る | クラウドの Sonnet（1 行）→ Opus（審査・合流・置き直しは PO の同意票の後） |
| 便2a 測定 | 便2a-M の K23 が合格してから。K5・K6・K7・K8（PO の `!`）・K16・K17 | Opus・PO |
| 便2b | 毎日の書き出し（80 日前より古い欠けを全部。便2a の試験 monitoring/scripts/tests/test_log_archive_workflow.py は `schedule` が無いことを確かめているので、ここで直す）、3 年より古い別保管の消し（§3-2。試験 K22）、欠けの見張り、止まりの警報（pushgateway に最後に成功した時刻 → `monitoring/prometheus/alert_rules.yml` に 36 時間の警報と試験） | クラウドの Sonnet |
| 便2b 測定 | K13。K12 は 14 日続けて見る。便3は K12 を待たず、§4 の 3 つの条件で始めてよい | Opus |
| 便3の前 | 2026-09-29〜12-21 を、§4-1 の消す式と C1〜C9 で 1 日ずつ数える（recon §9）。数は §4-1 の同意票に書く | Opus |
| 便3 | Loki の設定（§4）を合流し、同じ日に prod2 に置いて Loki を入れ直す。片付け（§4-1）。**PO の同意票（無制限の鍵・本番の入れ直し・消したら戻せない）** | Opus（同意票の後） |
| 便3 測定 | K9・K10・K11・K14・K15 | Opus |
| 便4 | 毎週の数える式の数え、開ける台本 scripts/log-archive/retrieve.sh（新規）と台帳 | クラウドの Sonnet |
| ADR | ADR-1097 を Accepted にする。`docs/adr/ADR-080-monitoring-vps-separation.md:154` と `monitoring/tokens.yml:58` を 90d に直す（便3の後） | Opus |

---

## 継続

- 完了後の監視:
  - 毎日の書き出しの成否と欠けの日数（Discord）。
  - 止まりの警報（36 時間）。
  - 毎日の置き忘れの見張り（Loki の設定のずれ 0）。
  - 毎週の数える式の数え（許可一覧に無い当たりが 0 でなければ Discord）。
  - 3 か月ごとの開ける練習（PO の `!`）。
- 次フェーズへの引き継ぎ:
  - Promtail → Alloy の移行（19 本の式・数える式・試験を持っていく）。
  - 別保管を消されない守り（外の置き場）は、§9 の PO の選択次第。
  - prod1 の 13100 の口に外から届くかの確認（recon §8d）。

## 維持の仕組み

- 守り手: monitoring/scripts/check_config_drift.sh（毎日。prod2 の Loki・Prometheus の設定が main とずれると、数が 0 でなくなる）
- 守り手（便1aで作る）: monitoring/scripts/tests/test_promtail_apply.py（CI の monitoring-check で毎回。`.github/workflows/deploy.yml` だけの変更でも流れる。promtail の段の順番が崩れる・失敗や打ち切りのときに起こし直さない・設定だけや compose の定義だけの変更で作り直さない・段が Finalize の前に戻る、のどれでも落ちる）
- 守り手（便1bで作る）: monitoring/scripts/tests/test_promtail_redact.py（CI の monitoring-check で毎回。式が壊れる・係ごとに違う・普通の行が変わる・Go と Python で結果が違うと落ちる）
- 守り手（便1bの前に作る）: monitoring/log-archive/test_count_suspects.py（CI の monitoring-check で毎回。行は同じ便で足す。数える式が見本の鍵を取り逃すと落ちる）
- 守り手（便2aで作る）: monitoring/scripts/tests/test_log_archive_workflow.py（CI で毎回。作業の定義に中身を出す形が入ると落ちる）
- 守り手（便2aで作る）: monitoring/log-archive/test_export_day.py（CI で毎回。行数の食い違い・logcli の失敗・一覧にある日の上書き・一時ファイルの残りのどれかで落ちる）
- 守り手（便2bで作る）: 毎日の書き出しの作業と、`monitoring/prometheus/alert_rules.yml` の止まりの警報（欠けや止まりがあれば Discord）
- 守り手: 人手で守る（3 か月ごとの開ける練習。秘密鍵は PO だけが持つため）

---

## 6. 本番で手を動かす所（PO の同意が要る所）

| 便 | 操作 | 同意 |
|---|---|---|
| 便0・便2a・便2b | prod2 の作業係で、読む作業と別の置き場への書き込みを流す（Loki の中身は変えない）。便2bは 3 年より古い別保管を消す（§3-2） | 委任の範囲（消すのは PO の決定 2026-12-28 に基づく） |
| 便0.5 | prod2 の Prometheus の設定を置き直す | 便0で手順を確かめ、入れ物の入れ直しを含むなら PO の同意票 |
| 便2a-M | prod2 に `docker-compose.monitoring.yml` を置き、Loki だけを入れ直す（`docker compose up -d --no-deps loki`。止まるのは約 1 分） | **PO の同意票**（無制限の鍵・本番の入れ物の入れ直し） |
| 便1a・便1b | `.github/workflows/deploy.yml` の変更を含む PR のマージ（本番反映で promtail を作り直す） | ADR-136 の GO（委任の範囲で Opus が発行・3 行の報告） |
| 便P | 秘密鍵を作る | PO 本人の `!`（AI は値を見ない） |
| 便3 | prod2 に Loki の設定を置く・Loki の入れ直し・消す API で鍵の行を消す | **PO の同意票**（無制限の鍵・本番の入れ物・消したら戻せない） |
| §8 の便3の戻し | 書き出しが 7 日止まったときに `retention_enabled: false` に戻す | PO の同意票（前もって取っておくかは §9） |

## 7. 範囲外（触らない）

- Loki の構成（1 台・ファイル保存）、逆トンネル、Grafana の権限、Prometheus の保管期間（30d のまま）。
- アプリ側の記録の出し方（PR #5979 と redis-log-mask で直したもの）。
- DB の監査表の保管（`scripts/archive_audit_logs.sh`）。
- Promtail → Alloy。

## 8. 戻し方

- 便0.5: `monitoring/prometheus/prometheus.yml` の `loki` の収集を消して置き直す。
- 便2a-M: prod2 に置く前に取った控え（`docker-compose.monitoring.yml.bak-20261231`）を戻し、Loki だけを入れ直す。リポジトリは PR を Revert する（同じ日に行い、置き忘れの見張りを 0 に保つ）。
- 便1a: **Revert しない**。直す PR を出し、§1-3 の段で反映する（前へ直す）。Revert すると控えの場所が `/tmp` に戻り、1 回分全部の読み直しが起きる。名前付きの置き場の控えは消さない。どうしても戻すときは、PO の同意票で「1 回の読み直しが起きる」ことを示してから行う。
- 便1b: PR を Revert して本番反映する（伏せ字の段だけが外れる。控えは置き場に残るので読み直しは起きない）。
- 便2a・便2b: 別保管のファイルを消すだけ（Loki は変えていない）。作業の定義を消す。
- 便3: `monitoring/loki/loki-config.yaml` の `retention_enabled: false` に戻して置き直し、Loki を入れ直す。**すでに消えた記録は戻らない**（別保管から開ける）。
- 書き出しが止まったとき: 止まりの警報（36 時間）が出たら、Opus が原因を調べる。7 日たっても直らなければ、上の便3の戻しを行う（消える 3 日前に止める）。

## 9. PO に決めてもらうこと

- ~~別保管を何年残すか~~ → **決定（PO 2026-12-28）**: prod2 に置き、3 年で消す。外のクラウドは使わない（はじめ「1」で 1 年、同じ日に「3年分行ける？いけるなら3年分で進める」で 3 年に変更）。見積もり（recon §4・§5 の測った値から計算。しまうファイルの大きさは Loki の中の大きさと同じくらいと置いた見込みで、便2aで実測する）: 記録は最近 1 か月約 0.7GB 増える → 3 年分で約 25GB。prod2 の空きは約 165GB（154GiB）、記録以外で月約 2.3GB 減る（月約 3GB の減りから記録の分を引いた値。90 日で区切った後は Loki 自体は増えない）→ 3 年で約 83GB。合わせて約 108GB で空きに収まる。記録の量が 2 倍になっても約 133GB。空きが減ってきたら空き容量の警報（K17）で気づく。便2aの実測が見込みの 2 倍を超えたら、年数を PO に聞き直す。
- 別保管を消されない守りまで要るか（要るなら外の置き場で、月の費用がかかる）。
- 書き出しが 7 日止まったときの戻し（§8）の同意票を、前もって取っておくか。取っておけば、夜中でも消える前に止められる。

## 10. 設計審査（Architect）

- 1 回目（2026-12-28、クラウドの architect。`docs/handoff/log-retention-archive/architect-review.md`）: **REVISE**。重大 5・中 8・軽 6。第 2 版で次のように直した。

| 指摘 | 直したところ |
|---|---|
| H1 書き出されずに消える日 | 毎日の書き出し・欠けの見張り・止まりの警報を便2b に移し、便3の前にした。毎日の作業は「80 日前より古い欠けを全部」にした。便3を始める条件を §4 に 3 つ書いた |
| H2 作り直しで全部読み直し | 便1a（位置の控えを名前付きの置き場へ、写せなければ作り直さない）を伏せ字の前に入れた。K0 を足した。弊害の「最大 1 週間分」を取り下げた |
| H3 公開の作業の記録 | §3-1 の決まりと K16 の試験を足した。§1-2 に作業係の利用者の重さを書いた |
| H4 伏せ漏れ | 式を 7 本から 11 本にし、漏れた 11 の形を K1 の見本に入れた。別の数える式 C1〜C3 と許可一覧（§2-2）を足し、伏せない形を §2-3 に書いた |
| H5 メモリを測れない | 便0.5 で Prometheus に loki の収集を足し、K5・K15 を `process_resident_memory_bytes` にした（第 3 版でバイトの数に直した） |
| M1 logcli の指定 | §3 の手順 1・2 に指定と時刻の合わせ方を書いた |
| M2 片付けの順 | §4-1 を「processed → 2 時間 → disabled → 戻した後で 0 行」にした |
| M3 数える式・変わってよい行 | §2-2 の数える式と、§2-1 の「変わってよい」3 つ |
| M4 止まりで黙る | 止まりの警報（36 時間）と §8 の戻し、§9 の前もっての同意票 |
| M5 S3・S5 の基準 | §3 の手順 5（数える式で 0 でなければ止める）、K8 に台帳 2 行、§1-2 に S5 の限界 |
| M6 K7 は必ず× | 鍵の形の式で数える |
| M7 deploy.yml は 1 行で足りない | 便1a に nginx の段と同じ形を書いた |
| M8 試験の組み方 | K1 に係ごとの設定、便1b に `.github/workflows/monitoring-check.yml` への追加 |
| L1〜L6 | K9 を `90d`、§4 を変更前後で書き換え、合流と配置を同じ日、K10 を全部の日、消す API の呼び方、K17 |

- 審査で未確認のまま残った点と、その扱い:
  - `docker compose restart` での動き → 使わない設計にした（名前付きの置き場）。
  - 本番での読み直しの量 → 便1a は、控えを写せないと作り直さない。K0 で測る。
  - prod2 の作業係の中身 → 便0で調べる。便0の結果が設計の前提と違えば止めて設計に戻す。
  - 期限切れで消える動きと、消す依頼の実際の削除 → 便3の K10・K14 で本番で測る。
  - `--include-common-labels` の出力の形 → 便2a の最初の 1 日で確かめる。違えば止めて設計に戻す。
  - 1 日分の書き出しのメモリと時間 → K5。
- 2 回目（2026-12-28、クラウドの architect。`docs/handoff/log-retention-archive/architect-review-2.md`）: **REVISE**。重大 5・中 2・軽 3。1 回目の指摘は 15 件○・4 件×（H2・H4・M3・M7）。第 3 版で次のように直した。

| 指摘 | 直したところ |
|---|---|
| 重大1 `\\` で Promtail が起きない・`-check-syntax` では見つからない | §2-1 の書き方の決まり（`\x5c` で書く）。確かめは本番と同じ指定の `-stdin -dry-run`（K1・§1-3 の段の 2.）。起きているかの確かめ（§1-3 の段の 8.・K19） |
| 重大2 `.github/workflows/deploy.yml:570` で先に作り直される | §1-3: 570 行と戻しの段（1366 行）から promtail を外し、専用の段で止める → 写す → 数を確かめる → 置き場へ → 作り直す。失敗したら起こし直す。戻しは前へ直す（§8） |
| 重大3 まだ漏れる形 | 式を 11 本から 18 本にした（§2-1）。password 系は `&`・`,` まで伏せる、引用符の中の `'`・`\` も伏せる、`%3F`・`%3D`、URL のパスワードの後ろの `"`・`.`・`,`・ホストの `_`、`--requirepass`、bytes の cookie、`DB_PASS`、`X-Hub-Signature-256` |
| 重大4 数える式の取り逃しと当たり過ぎ・止めると消える | 数える式を Python で 9 本にした（§2-2）。書き出しは当たっても止めず、件数を残して知らせる。試験 K20 |
| 重大5 普通の行が壊れる | `\b` で名前の切れ目を見る、token 系の `:` は 16 文字以上、`pwd` の `/` は伏せない。変わってよい行を §2-1 で固定。片付けは形が確かな行だけで、数を同意票に書く（§4-1） |
| 中1 引っ越しの手順 | §1-3 の 1.〜8.（置き場の名前を固定、`external: true`） |
| 中2 値が無いと警報が黙る | 警報を `or absent(...)` にし、値が無い場合の試験を K13 に足した |
| 軽1 表の `\|` で式が切れる | 式を表から出し、1 本ずつ枠に書いた |
| 軽2 7 日と 8 日 | 測るのは 8 日、止まったときに戻すのは 7 日に、設計書と ADR-1097 をそろえた |
| 軽3 205MB の単位 | 214,748,364 バイトにした。便0.5 の後 3 日の基準値が 80% 以上なら試しをせずに戻る（K5） |

- 2 回目で未確認のまま残った点と、その扱い:
  - 本番の実際の行での当たり → 便1b の前に数える式で直近 7 日を数える（中身は出さない）。
  - 18 本が本物の Promtail 3.6.11 で同じに動くか → 3 回目の審査で実物で流す。実装では K1・K18 で CI が毎回確かめる。
  - prod1 の docker の版・置き場の名前の重なり・控えの大きさ → 便1a の段の 3.〜5. で実物を見て、合わなければ作り直さずに止まる。
  - prod2 の作業係・実際の削除・書き出しのメモリ・age と開ける台本 → 1 回目と同じ扱い（便0・K5・K10・K8）。
- 3 回目（2026-12-28、クラウドの architect。本物の Promtail 3.6.11 を docker で動かした。`docs/handoff/log-retention-archive/architect-review-3.md`）: **REVISE**。重大 3・中 6・軽 2。2 回目の指摘 10 件は全部○。18 本は 4 つの係で起き、漏れの見本 31 行は全部伏せられ、普通の行 13 行は変わらず、Go と Python の違いは 48 行中 0 行だった。第 4 版で次のように直した。

| 指摘 | 直したところ |
|---|---|
| 重大1 設定のファイルだけ変わっても作り直さない（伏せ字が効かないのに確かめが通る） | §1-3 の 5. の 7.〜9.: 入れ物の中と手元の設定の sha256 を比べ、違えば `--force-recreate`。確かめに sha256 の一致と起きた時刻を足した。K19 に設定だけの変更の場合を足した |
| 重大2 promtail の段の失敗で DB の移行などが飛ぶ | §1-3 の 3.・4.: 別の段にして Finalize の後に置き、`continue-on-error: true`・`command_timeout: 10m`・「Fail if promtail apply failed」の段（nginx と同じ形） |
| 重大3 Python が日本語のすぐ後ろの名前を見落とす・全角の空白 | §2-1 の Python の決まり（`re.ASCII` と `\s` を Go と同じ文字の組に置き換え。rx.py の 1 か所）。K1・K2・K18・K20 に見本を足した。全角の空白の後ろの `Bearer` の札は §2-3 に書き、C2 で数える |
| 中1 `-stdin -dry-run` は最初の係だけ | §1-3 の 5. の 3. (b): `-stdin` なしの `-dry-run` を 20 秒で打ち切り（124 か 0 で合格）。起きた後がだめなら `.deploy_prev_sha` の設定に戻す（5. の 10.） |
| 中2 R14 が `task-…` などを壊す | R14 と C6 の前に `\b`。K2 に 3 形を足した |
| 中3 ほかの普通の行も変わる | §2-1 の「変わってよい行」に token 系・pwd・Authorization の 8 形と、R16 が行の終わりまで伏せることを足した |
| 中4 写しの失敗で壊れた控えが残る・打ち切りで止まったまま | §1-3 の 5. の 5.: 引っ越しの要否は今の入れ物が置き場を付けているかで決め、写しは上書き。5. の 2.: `trap ... EXIT` で起こし直す |
| 中5 2 分の数に古い入れ物の行が入る | §1-3 の 5. の 9.: 新しい入れ物の起きた時刻から数える |
| 中6 単独の短い `Bearer`・`/` を含む URL のパスワードを数えない | C2 に単独の `bearer` を足し、C4 の区切りから `/` を外した。短い `Bearer` は §2-3 に書いた |
| 軽1 `docker compose run` は外の置き場が無いと止まる | §1-3 の 5. の 3.: `docker run --rm` で置き場を付けずに確かめる |
| 軽2 写しの確かめ・入れ物が無いとき | §1-3 の 5. の 6.: `/var/` で始まる行が 1 行以上。5. の 4.: 入れ物が無ければ空の置き場を作って作り直しへ |

- 3 回目で未確認のまま残った点と、その扱い:
  - 本番の実際の行・本番の docker の版 → 2 回目と同じ（便1b の前に数える・便1a の段で実物を見る）。
  - 段の台本そのもの → 第 4 版では台本をファイル（monitoring/scripts/promtail_apply.sh）にし、K19 の試験で 8 つの場合を流す。4 回目の審査は設計の手順を読んで確かめる（台本は実装で作る）。
  - `appleboy/ssh-action` の `command_timeout` の既定の値 → 既定に頼らず `10m` を書く。
  - §4-1 の消す依頼の LogQL・prod2 の作業係・実際の削除・書き出しのメモリ・age → 1 回目と同じ扱い（便0・K5・K10・K8）。
- 4 回目（2026-12-28、クラウドの architect。本物の Promtail 3.6.11 を docker で動かした。`docs/handoff/log-retention-archive/architect-review-4.md`）: **REVISE**。重大 4・中 5・軽 3。3 回目の指摘 11 件のうち 9 件は○。伏せる式は 20,112 行で Go と Python の違いが長い s・ケルビン記号の行だけだった（日本語・全角の空白・NBSP・`\x0b`・`task-…` は全部一致）。第 5 版で次のように直した。

| 指摘 | 直したところ |
|---|---|
| 重大1 確かめの `docker run` に送り先の値が無く、正しい設定でも番号 1 | §1-3 の 5. の 3.: `-e PROMTAIL_LOKI_URL=http://127.0.0.1:1/x` を付けた。K19 に本物の像で (a)(b) を流す試験を足した |
| 重大2 `ps -q` は止まった入れ物を返さず、控えを捨てて読み直す | §1-3 の 5. の 4.: `ps -aq`。止まっていても 5.・6. へ進み、止まっていた入れ物は `docker stop` せず、`trap` で起こさない。K19 に止まった入れ物の場合を足した |
| 重大3 戻しが読み直し・伏せ字の外しを起こす・問い合わせの失敗で途中で終わる | §1-3 の 5. の 9.・10.: 戻すのは起きない・再起動を繰り返すときだけ。戻り先は場所が置き場の控えだけ。Loki に届かない・問い合わせの失敗は戻さず失敗の表示。問い合わせは `if !` で包む。K19 に場合を足した |
| 重大4 失敗の段が `if: failure()` の段（`/design/` の緊急遮断・知らせ）を動かし、Verify・Stamp を飛ばす | §1-3 の 4.: 「Fail if promtail apply failed」を job の一番最後に置く。K19 の YAML の試験で最後の段であることを確かめる |
| 中1 控えの行は字下げがある | §1-3 の 5. の 6.: `^[[:space:]]*/var/`（第 8 版で `^[[:space:]]*(\?[[:space:]]+)?/var/` に直した）。試験も字下げのある形にした |
| 中2 `-dry-run` は先に client の設定の行を出す | §1-3 の 5. の 3. (a): `}` の直後にタブが続く行が 1 行。出力は記録に出さない |
| 中3 画面の出力での照合は `\x0b`・行の頭と終わりの空白が変わる | K1・K18: 試験の中の受け取り口で受けた本文を時刻の順に比べる |
| 中4 `.deploy_prev_sha` はやり直しの回で当てにならない | 確かめに通った設定を .deploy_promtail_good.yml に控え、戻すときはそれだけを使う（nginx と同じ考え方） |
| 中5 打ち切りで台本に信号が届くか未確認 | §1-3 の 3.: `timeout 8m bash monitoring/scripts/promtail_apply.sh` で呼ぶ |
| 軽1 長い s・ケルビン記号で Go と Python が違う | §2-1 の決まり (3): 当てる前に s・k に置き換える（1 文字対 1 文字）。K18 の見本に足した |
| 軽2 数える式が当たる普通の行 | §2-3 に 3 形を書き、許可一覧に形で載せる。K20 で別に数える |
| 軽3 `token:`・`Authorization:` の後ろの全角の空白 | §2-3 に書き、C2・C3 で数える |

- 4 回目で未確認のまま残った点と、その扱い:
  - 本番の実際の行・prod1 の docker と compose の版・外の置き場と `COMPOSE_FILE` の順 → 便1a の段の 3.〜5. で実物を見て、合わなければ作り直さずに止まる。便1b の前に数える式で直近 7 日を数える。
  - `appleboy/ssh-action` の打ち切りの動き → 段の中の `timeout 8m` で先に止める（信号の届き方に頼らない）。
  - `/design/` の緊急遮断が本当に動くか → 失敗の段を最後に置き、動く条件そのものを作らない（YAML の試験で確かめる）。
  - 正しくない UTF-8 の行 → 書き出しの道具は Loki の答え（JSON）を読むので、Python には文字として届く。Loki が読めない文字をどう返すかは未確認のため、5 回目の審査で本物の Promtail と Loki に流して確かめる。確かめるまで、この形は §2-3 の扱いを決めない。
  - §4-1 の消す依頼の LogQL・prod2 の作業係・実際の削除・書き出しのメモリ・age → 1 回目と同じ扱い（便0・K5・K10・K8）。
- 5 回目（2026-12-28、クラウドの architect。本物の Promtail 3.6.11・Loki 3.7.2・docker compose 5.8.1 を動かした。`docs/handoff/log-retention-archive/architect-review-5.md`）: **REVISE**。重大 2・中 4・軽 1。4 回目の 12 件は全部○。確かめ (a)(b) は本物の像で (a) 番号 0・1 行、(b) 番号 124、壊した式で 1。正しくない UTF-8 の行は Loki が U+FFFD に置き換えて返し、伏せ字も効いた（Go と Python の違い 0 行）ので、4 回目の未確認は閉じた。第 6 版で次のように直した。

| 指摘 | 直したところ |
|---|---|
| 重大1 作り直さない回の確かめが何週間もの範囲を聞き、30 日を超えて 400 になる | §1-3 の 5. の 9.: 範囲に上限（作り直した回は起きた時刻から、作り直さない回は直近 60 分）。前提を K21 で数える。K19 に「起きた時刻が 60 日前」の場合を足した |
| 重大2 過去の 1 回の再起動で以後毎回× | §1-3 の 5. の 9.: 作り直さない回は「60 秒で回数が増えない」。10. の (ア) は作り直した回だけ。K19 に場合を足した |
| 中1 最後の段の `exit 1` で次の反映が全部実行・画面の点検が飛ぶ | §1-3 の 4.: 失敗の段をやめ、`::warning::` と Discord の知らせ（実行は成功のまま）。§弊害に書いた |
| 中2 `up` の失敗で promtail が止まったまま | §1-3 の 5. の 8.: `if !` で受けて (ア) へ。`trap` は `ps -aq` で取り直して起こす |
| 中3 控えが古いと戻しで伏せ字が外れる | §1-3 の 5. の 10. (ア): 控えの `replace:` の数が係ごとに今より少なくないときだけ戻す |
| 中4 試験が CI で走らない | §1-3 の末尾・計画票 便1a: `.github/workflows/monitoring-check.yml` に試験 2 本の行と \.github/workflows/deploy\.yml の検出を足す |
| 軽1 (a) の `***` の見分け方 | §1-3 の 5. の 3. (a): 読む設定に `replace:` があるときだけ求める |

- 5 回目で未確認のまま残った点と、その扱い:
  - 本番の promtail の起きた時刻・再起動の回数・問い合わせの重さ → 便1a の段の記録に出す数で見る。直近 60 分の前提は K21。
  - 段の台本・偽の docker の試験・受け取り口の試験 → 実装で作り、K19・K1・K18 で確かめる。
  - 本番の `COMPOSE_FILE` 2 本重ねでの外の置き場 → 便1a の段の 4.〜5. で実物を見て、合わなければ作り直さずに止まる。
  - 16KB を超える行・Loki の 1 行の上限を超える行の正しくない UTF-8 → 便1b の後、数える式の毎週の数え（便4）で見る。
  - §4-1 の消す LogQL・prod2 の作業係・実際の削除・書き出しのメモリ・age → 1 回目と同じ扱い（便0・K5・K10・K8）。
- 6 回目（2026-12-28、クラウドの architect。本物の Loki 3.7.2・docker 29.10.2・compose 5.8.1・promtail 3.6.11 と mawk を動かした。`docs/handoff/log-retention-archive/architect-review-6.md`）: **REVISE**。重大 1・中 3・軽 5。5 回目の 7 件のうち 6 件は○（中2 は引っ越しを通らない回で直し残し）。直近 60 分の instant は 200（起きた時刻が何日前でも 400 にならない）、変更なしの `up` の後に回数は増えない、`ps -aq` で取り直せる、awk の係ごとの比べは 7 通りの見本で期待どおり、Notify の段で実行は成功のまま（公式資料）。第 7 版で次のように直した。

| 指摘 | 直したところ |
|---|---|
| 重大1 K21 は行が 0 の区切りに点が返らず、0 の時間を見落とす。ずれた 60 分の無音も見えない | K21: `[30m]`・`or vector(0)`・step 30 分、「点が 336 個そろい最小が 1 以上」。§1-3 の 5. の 9. の文も 30 分の区切りにそろえた |
| 中1 引っ越し済みの回に `up` が失敗すると `trap` が起こさない | §1-3 の 5. の 2.・8.: `up` の直前に `STOPPED=1`。起こせなくても後片付けを終え「止まったまま」を記録。§1-3 の 6. に場合を足した |
| 中2 compose の定義だけの変更で二度と作り直さない | §1-3 の 5. の 7.: `com.docker.compose.config-hash` の札と `docker compose config --hash promtail` の比べを足した。§1-3 の 6. に場合を足した |
| 中3 便1a の CI がまだ無い試験を呼んで落ちる | §1-3 の末尾・計画票: test_count_suspects.py の行は便1b の前に足す |
| 軽1 「`running`」の指す先 | §1-3 の 5. の 7.・9.・10.: `.State.Status` と書いた |
| 軽2 行の数の問い合わせの形・空の答え | §1-3 の 5. の 9.: instant の式を決め、`"result":[]` は 0 行 |
| 軽3 `replace:` の数え方 | §1-3 の 5. の 10. (ア): `^[ \t]*-[ \t]*replace:`、今の設定の係が基準 |
| 軽4 「上の 4 つ」 | 「上の項目」にした |
| 軽5 作り直した回の 60 秒が無音 | §1-3 の 5. の 9.: 30 秒おきに 4 回まで聞き直す |

- 6 回目で未確認のまま残った点と、その扱い:
  - 本番の 30 分・60 秒の無音の有無、`[30m]` の問い合わせの時間 → K21 で数える（時間切れなら止めて設計へ戻す）。
  - 本番の `COMPOSE_FILE` の重ね方での `config-hash` の札 → 便1a の段の記録に札と `--hash` の値を出す。合わなければ毎回作り直しになるだけで、伏せ字や控えは壊れない（K0・K19 で見る）。
  - 段の台本・偽の docker の試験・Notify の段の実際の動き・Discord への到達 → 実装で作り、K19 と便1a の反映で確かめる。
  - §4-1 の消す LogQL・prod2 の作業係・実際の削除・書き出しのメモリ・age → 1 回目と同じ扱い（便0・K5・K10・K8）。
- 7 回目（2026-12-28、クラウドの architect。本物の Loki 3.7.2・docker 29.10.2・compose 5.8.1・promtail 3.6.11 を動かした。`docs/handoff/log-retention-archive/architect-review-7.md`）: **APPROVE**。重大 0・中 0・軽 4（実装の指示に足せば足り、再審査は要らない）。6 回目の 9 件は全部○。K21 の式は 0 の区切りを 0 として返し（`or vector(0)` を外すと 0 を見落とすことも確認）、定義の指紋は 2 本重ねでも変更なしで一致・送り先・上限・引数・取り付けの変更で不一致、`up` の失敗では `trap` が取り直して片付けまで終えた。軽 4 件は第 7.1 版で次のように足した。

| 指摘 | 足したところ |
|---|---|
| 軽1 K21 の開始と終わりが無く、0 時〜翌 0 時だと 49 点 | K21: 開始 00:30・終わり翌日 00:00（UTC） |
| 軽2 作り直しの最中の打ち切りで `ps -aq` が 2 件 | §1-3 の 5. の 2.・4.、§1-3 の 6. に場合 |
| 軽3 `config --hash` の出力は 2 語 | §1-3 の 5. の 7.（2 語目を比べる）、§1-3 の 6. に場合 |
| 軽4 問い合わせ 1 回の時間の上限が無い | §1-3 の 5. の 9.（30 秒で打ち切り）、§1-3 の 6. に場合 |

- 7 回目で未確認のまま残った点（どれも実装か本番の数えで確かめる。設計の合格はこれらの合格を兼ねない）:
  - 本番の 30 分の区切りの 0 の有無・`[30m]` の問い合わせの時間とメモリ → K21（便1a の前）。
  - 本番の docker・compose の版と本番の `.env` での定義の指紋 → 便1a の段の記録に札と `--hash` の値を出す。
  - 段の台本・偽の docker の試験・本物の像で (a)(b) を流す試験、2 件の入れ物を `start` で直せるか、返事の来ない問い合わせ → 実装で作り、K19 で確かめる。
  - Notify の段・Discord への到達 → 便1a の反映で確かめる。
  - §4-1 の消す LogQL・prod2 の作業係・実際の削除・書き出しのメモリ・age → 便0・K5・K10・K8。

- 第 8.1 版の自己審査（2026-12-29、Opus。同じ AI の自己審査で、別の人の審査ではない。マージ前の審査役が PR で見る）: **APPROVE**。確かめたこと: (1) 外す当たりは C3・C8 だけで、問いの中の名前つきの鍵（C1・C2・C5）は外さない (2) 外す範囲は §2-3 で前から伏せないと決めた「道の中の札」と、断った・回した返事・壊れた頼みだけ (3) 7 日の実物で、伏せた後の `not_allowlisted` が毎日 0 (4) R19 は先読みを使わず、Go と Python の差は K18 の試験で落とせる (5) 許可一覧の 6 形は、どれも書いている所のコードか sshd の決まった文で鍵でないと確かめた (6) アプリのコード・DB・権限の配線は変えない。未確認: R19 の Go での動き（便1b の K18 で確かめる）・表の共有の設定（R19 で伏せるので結論に影響しない）。
- 第 8.1 版のマージ前の審査（2026-12-29、審査役 opus。PR の HEAD `b58406e48`）: **REQUEST_CHANGES**。作りは §2-2 のとおりで、外してはいけない当たりは外していない。指摘 4 件の扱い:

| 指摘 | 扱い |
|---|---|
| 中1 K20 (d)「外した当たりも `# hits` に入れる」を確かめる試験が無い（足す 2 行を消しても 17 件 ok） | 試験で出力の最後の 4 行を比べ、`# hits` の行を期待値に入れる。足す 2 行を消した写しで試験が落ちることを Opus が確かめた。カード `docs/handoff/log-retention-archive/card-count-fix4.md` |
| 低2 許可一覧の C3・C5 のログインの形（長さ 43）は `code_challenge` と `code_verifier` を区別できない。`code_verifier` が URL の問いに載ると R8 で伏せられず、許可一覧で通る | このアプリのコードには `code_verifier` を URL に載せる道が無い（審査役の確認。`backend/app/services/google_calendar.py:157`・`backend/app/services/google_drive_oauth.py:187`）。第 8.2 版で R8 の名前に `code_verifier` を足した（`code` より前に置く）。K1 の見本に入れることは `docs/handoff/log-retention-archive/card-bin1b.md` に書いた |
| 低3 受付の記録と同じ形のアプリの行も外れる | §2-2 の式どおり。直さない |
| 低4 外す見本の試験が式の番号まで見ない | 中1 と同じカードで、6 行それぞれの式の番号（`/pass` の行は C8、ほかは C3）を比べる |

## 11. 測定の記録

- K21（便1a の前。2026-12-28 Opus 実測。Grafana 経由で Loki に `sum(count_over_time({job=~".+"}[30m])) or vector(0)`・step 1800 秒・各日 00:30〜翌 00:00 UTC を 7 回）: 2026-12-21〜12-27 の 7 日すべて 48 点・0 の区切り 0 個。合計 336 点、最小 2,290 行（12-23）。→ **合格**。どの 60 分にも行がある前提は本番で成り立つ。生の出力は作業者の手元の k21.out（行数だけで中身は無い）。
- 便1b の前の基準値（第 8.1 版。2026-12-29 Opus 実測。2026-12-21〜12-27 UTC の 7 日・1,326,470 行を Grafana 経由で読み、手元の写しの count_suspects.py で数えた。出したのは件数と形だけ）:
  - 伏せる前: 当たりは 55 形。多いのは C3 のアプリの記録の 44 文字（表の番号）5,294 件、受付の記録の C3 1,248 件、C5 の作品の番号 359 件、C3 の買取の問いの名前 273 件、C6 の sshd 68 件。本物の鍵の形は Discord の知らせ先の札 17 件・招待の札 約 19 件・`?code=` 7 件・攻撃の送りつけのパスワード 2 件で、どれも §2-1 の R1・R4・R5・R8 で伏せる形だった。
  - 伏せた後の試し（§2-1 の 19 本を Python で当て、§2-2 の頼まれた道の中の当たりを外し、許可一覧の 6 形を当てた）: 1 回目は 5 形で当て、C3 のログインの受け渡しの照合用の値 35 件が残った → 許可一覧に C3 の行を足して 6 形にした（表の 3 行目）。足した後の数え直しで、7 日の `not_allowlisted` は 0 件、`request_line_hits` は 1,222 件、許可一覧の当たりは 771 件（日ごとの `not_allowlisted` は 12-21〜12-27 のすべてで 0）。生の出力は作業者の手元の sim2.txt（件数と形だけ）。
- K4（便1b の本番反映後 24 時間。2026-12-30 Opus 実測。反映は 2026-12-29 21:53 JST に合流した PR #6049 の deploy run 52524780794（成功）（promtail の確かめは「伏せ字=効いている」・作り直し 1・再起動 0）。2026-12-29 21:59〜2026-12-30 22:01 JST を約 1 時間ずつ 25 回、Grafana 経由で Loki `{job=~".+"}` を読み、手元の写しの count_suspects.py で数えた。出したのは件数と形だけ）:
  - 読んだ行は 261,188 行。許可一覧の当たりは C3 60・C5 99・C6 19 の計 178 件。`request_line_hits` は 474 件（止める目安の 7 日 2,000 件より下）。
  - 許可一覧に無い当たりは 4 件（2026-12-30 08:49 JST の 1 回の問い合わせ。containerlogs と sshd の 2 つの job に 2 件ずつ）。全部 C3・長さ 42・文字の種類は英字・数字・記号（`_`）。値の形は `tenant_<3 桁>__tenant_invoice_payment_methods` で、読むだけの係のための見せ物（ビュー）の名前（スキーマ名と表の名前を `__` でつなぐ式は `migrations/20261017_130100_create_ai_ro_views.sql:54`・`migrations/20261024_100000_create_ai_cloud_meta.sql:157`）。アプリの `tenant_table_ref`（`backend/app/auth/dependencies.py:454`）は `.` でつなぐため、この形を作らない。どの道がこの問い合わせを出したかは本番の記録で確かめていない。鍵ではない。
  - 扱い: §2-2「当たりが出たときの扱い」の「鍵でなければ許可一覧に足す」に従い、表の 7〜9 行目に足した（PO 2026-12-30「確立したなら進める」）。足す前に、Loki で `tenant_[0-9]{3}__[a-z0-9_]{28,}` に当たる行を直近 7 日（2026-12-23〜12-30）分数え、この 1 回の 4 件だけだった。足した許可一覧で同じ 1 時間（13,514 行）を数え直すと `not_allowlisted` は 0 件。
  - 判定: 足す前の 24 時間の `not_allowlisted` は 4 件で、全部が上の表の名前だった。ほかの 24 回は足す前の許可一覧で 0 件（許可一覧を足しても当たりは増えない）。足した許可一覧では 24 時間で 0 件。→ **合格**。伏せ漏れ（本物の鍵の平文）は 0 件。生の出力は作業者の手元の k4_progress.tsv と h1〜h25.tsv（件数と形だけ）。

- K5 の基準値（第 8.7 版。2026-12-31 11:54 JST Opus 実測。Grafana 経由で Prometheus を読んだ。出したのは数と時刻だけ）: **×（試しをしない）**。
  - `max_over_time(process_resident_memory_bytes{job="loki"}[3d])` = 272,977,920 バイト。止める目安 214,748,364 バイトを超え、上限 268,435,456 バイトも超えていた。今の値は 165,691,392 バイト。
  - 1 時間ごとの最大で 2 億バイトを超えたのは、12-28 20:54・21:54、12-29 07:54・08:54・18:54・19:54、12-30 20:54・21:54、12-31 08:54・09:54（JST）。朝と夜の 8〜9 時台に寄っている。なぜこの時間に増えるかは**未確認**。
  - Loki の起動時刻は 12-28 12:21・12-30 20:42・12-31 08:44（JST）。`changes(process_start_time_seconds{job="loki"}[3d])` = 4。
  - prod2（`mgmt-vps`）の `node_vmstat_oom_kill` は 12-30 20:45 に 54→55、12-31 08:45 に 55→60 と増えた。Loki の起動時刻と同じ時間。同じ時間に GitHub の作業の実行は無かった（`gh run list` で 0 件）。→ Loki はメモリ不足で強制終了され、`restart: unless-stopped` で立ち直っている。便2a の作業は一度も流していない。
  - prod2 の `docker stats`: Loki 105.6MiB / 256MiB。`free -h`: 全体 3.8Gi・使える分 2.3Gi。512M に上げ、Loki が 105.6MiB から上限の 512MiB まで増えても、使える分は約 1.9Gi 残る。
  - 置き忘れの見張り `monitoring_config_drift_files` = 0（prod2 の 6 本は main と同じ）。だから置き直しで変わるのは Loki の上限だけ。
  - 落ちている間に記録が抜けたかは**未確認**（K23 の後に確かめる）。

- K17（第 8.6 版。2026-12-31 Opus が読んだ）: **○（変更なし）**。prod2 の空き容量の警報 `HighDiskUsage`・`CriticalDiskUsage` は `mountpoint="/"` を見ている（`monitoring/prometheus/alert_rules.yml:33`・`monitoring/prometheus/alert_rules.yml:45`）。prod2 の node-exporter は家の機械の `/` を `--path.rootfs=/rootfs` で読み、`/` として出す（`docker-compose.monitoring.yml:88`・`docker-compose.monitoring.yml:92`。prod2 は `monitoring/prometheus/prometheus.yml:29` の `instance: "mgmt-vps"`）。便0 の `df` で `/home/ubuntu` は `/` の区画にあった（区画は 1 つだけ）。だから置き場の増え方は今の警報で見える。便2a で警報は足さない。

- 第 8.6 版の自己審査（2026-12-31、Opus。同じ AI の自己審査で、別の人の審査ではない。マージ前の審査役が PR で見る）: **APPROVE**。確かめたこと: (1) 置き場を作業係の家にしても、無制限の鍵・sudo・PO の同意票は要らず、空き容量の警報の対象の区画のまま（K17） (2) 期待の数の問い合わせ（翌日 0 時の 1 ナノ秒前で `[1d]`）は 0 時ちょうどを含み、logcli の `--from` 含む・`--to` 含まないと同じ範囲になる (3) 道具は毎回取ってきてハッシュで確かめるので、作業係の家の書き換えに左右されない (4) 伏せ直しは JSON を読んでから `line` だけに当てるので Promtail と同じ文字に当たる (5) 作業は手で流すだけで、公開の記録には日付・数・ハッシュだけが出る（§3-1・K16）。未確認: PyYAML の有無（作業の最初の段で確かめ、無ければ止める）・1 日分の書き出しの Loki のメモリ（K5 で測る）。

- 第 8.7 版の自己審査（2026-12-31、Opus。同じ AI の自己審査で、別の人の審査ではない。マージ前の審査役が PR で見る）: **APPROVE**。確かめたこと: (1) 変えるのは Loki の上限の 1 行だけで、Loki の設定（保管期間・消す設定）は変えない（便3 の範囲に入らない） (2) 置き忘れの見張りは `docker-compose.monitoring.yml` も比べる（`monitoring/scripts/check_config_drift.sh:17`）ので、合流と置き直しを同じ日に行う (3) 今の drift は 0 なので、`up -d --no-deps loki` で作り直されるのは Loki だけ (4) Loki の記録は名前付きの置き場 `loki_data` にあり、入れ直しで消えない（`docker-compose.monitoring.yml:235`） (5) 512M で足りるかは、上限で落ちていたため本当の最大が分からない。K23 で測り、429,496,729 バイトを超えたら Opus が設計へ戻す。未確認: prod2 の `/opt/salesanchor-monitoring` に ubuntu が書けるか（カードの手順 1 で確かめ、書けなければ止まって PO に聞く）・朝晩 8 時台に増える理由。
