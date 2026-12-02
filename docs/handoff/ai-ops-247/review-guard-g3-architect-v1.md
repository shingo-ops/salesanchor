# 設計審査 守衛 便 G3 カード 第 1 版（architect・v1）

- 審査した物: `origin/release/ai-ops-guard-g3-card` 47d7759ae の `docs/handoff/ai-ops-247/card-guard-g3.md`（全文 246 行）
- 照らした物: `docs/handoff/ai-ops-247/guard-placement-design.md`・`card-guard-g2.md`・`guard-trial-design.md` §11・`guard-trial/`（run-all.sh・relay-mcp.ts・settings.json・mcp.json）・`trial-install/04-check-and-start.sh`・`trial-install/01-prepare.sh`・`monitoring/prod2/ops-relay/`（ops_relay.py・put-keys.sh・test_ops_relay.py・ops-relay.service・install.sh）・`backend/app/routers/ops_guard.py`・`.github/workflows/ops-relay-test.yml`・PR 5897 のコメント（gh api で読んだ）
- 審査役: 同じ会社の AI どうしの審査（Claude・architect の役）。カードを書いた Opus とは別の会話だが、独立した人の審査ではない
- 日付: 2026-12-02

## 判定: REVISE

1. 事実 F1〜F18 と設計の行番号は全部実物と合い、D1〜D7 は設計と G2 の約束を弱めていない（D4・D5 はむしろ狭い）。
2. ただし R4（中継の method の直し）は G2 の約束「ほかの method は 404」と既存の試験 `test_ops_relay.py:649-650` に反し、§3 #7 で実装役が止まる。
3. あわせて、起こし役の「終わって起こし直す」と unit の起動の上限が食い違い（守衛が恒久に止まる道がある）、V3 の probe と G3-9 の比べ方が書いたままでは判定できない。どれも書き直しで直る。

## 見る点ごとの判定

| # | 見る点 | 判定 | 要旨 |
|---|---|---|---|
| (1) | §0 の F1〜F18 の行番号と中身 | ○ | 全 18 件と設計の節の行番号が合う（下の「照合の記録」） |
| (2) | D1〜D7 が設計・G2 の約束と食い違わず守りを弱めないか | ○ | D4 は init の一覧の照合で設計より狭い。D5 540 秒は G2 の 600 秒より短い。軽い指摘 L6 |
| (3) | 起こし役・中継の道具・unit・設定が中継の実際の口と時間で動くか／ReadOnlyPaths の `-`・StateDirectory・子の止め方 | × | R2（起動の上限で守衛が止まったままになる）。L2・L3・L4 |
| (4) | §2-6 の中継の直し R1〜R5 | × | R1（カードの R4 が G2 の約束と既存の試験に反する）。カードの R1・R2・R3・R5 は ○ |
| (5) | 受け入れ基準が○×で判定でき、V3 の probe が動くか | × | R3（probe の起こし直し・結果の置き場・待ち方・台本の名）・R4（G3-9 の比べる相手） |
| (6) | 実装役が迷わず作れるか | × | 上の R1〜R4 のどれも、そのままでは実装役が止まるか、作った物が基準で × になる |

## 照合の記録（(1)）

| # | 判定 | 見たもの |
|---|---|---|
| F1 | ○ | `docs/handoff/ai-ops-247/guard-trial/run-all.sh:144-147`（旗の並び・`--max-turns` は :146 で help にあるときだけ） |
| F2 | ○ | `run-all.sh:71-85`・`trial-install/04-check-and-start.sh:26-39`。`IPAddressDeny=` は 11 個（`run-all.sh:77`） |
| F3 | ○ | `run-all.sh:19-21` |
| F4 | ○ | `guard-trial/settings.json:1-8` |
| F5 | ○ | `guard-trial-design.md:100`（T-g1b）・`:103`（T-g2 の秒）・`:105-108`（T-g4a・b1・c） |
| F6 | ○ | `guard-trial-design.md:109`（T-g4e）・`:116`（`--max-turns` 0 行） |
| F7 | ○ | `run-all.sh:268-277` |
| F8 | ○ | `monitoring/prod2/ops-relay/ops_relay.py:36`・`:66`・`:390-414` |
| F9 | ○ | `ops_relay.py:40-43`・`:188-196`（段の始まりの時刻 `started`）・`:300-303` |
| F10 | ○ | `ops_relay.py:264-268` |
| F11 | ○ | `backend/app/routers/ops_guard.py:130-160`（`extra="forbid"`・`request` 1〜2000・`note` 1〜2000・`detail` 辞書は必須） |
| F12・F13 | ○ | PR 5897 の issue コメント 2026-12-02T03:06:55Z（V1〜V5・2238MB・`ops-guard-sock:x:986:ops-agent`）と 02:09:14Z（止めない指摘 5 件の言葉）。PR に review・行コメントは 0 件で、指摘の本文はこの審査でも読めなかった（カード :38 の断りのとおり） |
| F14 | ○ | `ops_relay.py:341-354`・`:374-384`（lock の中で `_post_summary`・`_no_summary_notice`）・`:45` |
| F15 | ○ | `ops_relay.py:327`・`:600-604` |
| F16 | ○ | `monitoring/prod2/ops-relay/put-keys.sh:24`・`:31` |
| F17 | ○ | `ops_relay.py:555`・`:492-501`（HEAD にも本文を書く） |
| F18 | ○ | `monitoring/prod2/ops-relay/test_ops_relay.py:542` |
| 設計の行 | ○ | `guard-placement-design.md` §3-1 :47・§3-2 :60（`ops-guard.service` の行 :65）・§3-4 :92・§3-5 :101・§5 :155・§6-1 :170・§7 :197・§8 :205 |

## (2) D1〜D7 の確かめ

- D1 ○: 設計 `guard-placement-design.md:65` の 1 行（起こし役＋守衛 `ops-guard.service`）のとおり。同時 1 つは中継の `job()` が同じ段を 1 回だけ返す（`ops_relay.py:394-396`）ことでも保たれる。
- D2 ○: 読み込めるかは V3③（init の一覧）で必ず見える。読み込めなければ init に `mcp__relay__*` が出ず 125 で止まる形なので、閉じる側に倒れる。
- D3 ○: 設計 `:94` が `--restricted`（「loads only managed settings and `--settings`」）を候補に挙げ、試し `guard-trial-design.md:109` で道具は同じだった。deny が効くかは V3④で見る。
- D4 ○: 設計 `:94` の `--disallowedTools <中継の道具のほかの MCP>` は、`--strict-mcp-config` の下では並べる名が無い。init の `tools` をぴったり照らす方が、組み込みが増えた場合も止まる。弱めていない（L6 は記録の話）。
- D5 ○: 中継は段を作った時刻から 600 秒（`ops_relay.py:303`）。起こし役は 10 秒ごとに受け取り、540＋止める 10 秒＝最大約 560 秒で `done` が届く。G2 の約束（`card-guard-g2.md:74`「600 秒で止める」）より短く、約束を破らない。
- D6 ○: 消すのは自分の `StateDirectory` の中だけ。
- D7 ○: job_id と段を引数で渡し、`relay_mcp.py` が形を確かめる（カード :68）。job_id は同じ uid の処理からは見えるが、つなぎ口はもともと uid だけで分けている（`card-guard-g2.md:71`）ので守りは変わらない。

## (3) 動くかの確かめ

- 口と本文: `GET /job` の 200 の本文 4 つ・204・`done` の `exit_code` 整数（真偽は断る `ops_relay.py:407`）・`/tool/<名>` の `{"job_id","args"}`（`:428-446`）は、カード §2-2・§2-3 の書き方と合う。204 は本文なし・`Connection: close`（`:493-499`）で、`http.client` で読める。
- 時間: 起こし役が来たかは 120 秒（`:307`）。手が空いて 10 秒ごと・段の間 20 秒ごとで足りる。
- StateDirectory: `StateDirectory=ops-guard` は `ProtectSystem=strict` の下でも書ける置き場として作られ、持ち主は `User=`。`WorkingDirectory=/var/lib/ops-guard` も起動前に作られる。○。
- ReadOnlyPaths の `-`: 守りの穴は無い。`ProtectSystem=strict` は `/dev`・`/proc`・`/sys` 以外を全部読むだけにする（systemd.exec の説明。prod2 の実物では未確認で、V3 で見られる）ので、控えの置き場は `-` があってもなくても読むだけになる。ただしカード :132 の理由の書き方は直したい（L4）。
- 起動の上限: × → R2。
- 子の止め方: 処理の組へ SIGTERM→SIGKILL は、claude が中継の道具を同じ組で起こす限り足りる。claude が別の組・別のセッションで子を起こすかは未確認。穴を閉じる軽い足し方を L2 に書く。

## R（直さないと作れない・壊れる・守りが弱まる）

### R1 カード §2-6 の R4（:142）と G3-10（:201）: method の直しを G2 の約束に合わせる

- 事実: G2 の約束の正本は「口は 3 種だけ。ほかの道・ほかの method は 404」（`docs/handoff/ai-ops-247/card-guard-g2.md:73`）。既存の試験は `PUT /job`・`DELETE /job` が 404 であることを確かめている（`monitoring/prod2/ops-relay/test_ops_relay.py:649-650`）。カードの R4「ほかは標準の 501」はこの両方に反し、カード §3 #7（:172）「既存の試験が落ちる → 緩めずに止める」で実装役が必ず止まる。
- 直し方: `card-guard-g3.md:142` を次に替える。「`do_GET = do_POST = _dispatch` とし、`do_HEAD`・`do_PUT`・`do_DELETE`・`do_PATCH`・`do_OPTIONS` は相手の uid を確かめた上で 404 を返す別の小さな関数に向ける（本文は HEAD のときだけ書かない。起こし役の時刻は触らない）」。G3-10（:201）の「R4 `HEAD /job` は 501」を「R4 `HEAD /job` は 404 で本文の長さ 0・起こし役の時刻が変わらない。`PUT`・`DELETE` は今の試験のまま 404」に替える。
- なお、今のコードでも `HEAD` は `_dispatch` の 404 の道に落ち、起こし役の時刻は変わらない（`ops_relay.py:527-553`）。直すのは「HEAD に本文を返す」ことだけ、と F17（:34）の書き方も合わせる。

### R2 カード §2-3（１）（２）（:81・:84）と §2-5（:125・:128・:132）: 「終わって 30 秒後に起こし直す」が起動の上限とぶつかる

- 事実: unit は `Restart=on-failure`・`RestartSec=30`・`StartLimitIntervalSec=600`・`StartLimitBurst=5`（カード :125・:128）。控えの置き場が無いと起こし役は終わりのコード 1 で終わる（:81）。30 秒ごとに起こし直すと、600 秒の中で 5 回を超える 6 回目（約 2 分半後）で systemd が起こすのをやめ、unit は failed のまま残る。カード :132 の「無いときは起こし役が（１）で終わり、30 秒後に起こし直す」という前提が 3 分足らずで崩れる。
- 起きる場面: §4（５）で `enable --now ops-relay ops-guard` を同時に流したとき、中継の最初の指示書の取り込み（GitHub へ）が 2 分半より長く失敗すると、中継の控えの置き場は作られず（`ops_relay.py:247-274`。失敗時は置き場を作らない）、守衛は手で起こし直すまで 1 回も起きない。中継は `no_waker` を 1 回 Discord に出すだけ。
- 直し方: `card-guard-g3.md:81` と `:84` の「終わりのコード 1 で終わる」を、「標準エラーに 1 行書き、`GET /job` を呼ばずに 30 秒待ってから確かめ直す（終わらない）」に替える。`GET /job` を呼ばないので中継は件を受け取らず（`ops_relay.py:305-310`）、閉じる側のまま。`:132` の理由の段落も同じ意味に替える。G3-6（:197）は「段を流さず、偽の中継に `GET /job` が 1 回も届かない。判定を戻すと受け取りが始まる」に替える。

### R3 V3・V6（:205・:208）と §2-1（:61）・§4（１）（:178）: probe を 1 回だけ流し、結果を読める形にする

- 事実 1: 頭の unit は `Restart=on-failure`（:128）。probe.conf は `ExecStart=` しか替えないので、`--probe` が 0 以外で終わると 30 秒ごとに起こし直され、本物の claude が何度も起きる。V6 の `is-active` も `inactive` ではなく `failed` か `activating` になる。
- 事実 2: unit は `Type=` を書いておらず simple なので、`systemctl start` はすぐ戻る。`g3-verify.sh` がいつ結果を読めばよいかが書かれていない。
- 事実 3: probe は `ProtectSystem=strict` の下の `ops-agent` で動くので、書ける所は `/var/lib/ops-guard`・`/home/ops-agent`・journal だけ。「○× を書き」（:205）の書き先が無い。
- 事実 4: PO が流す台本は `g3-install-and-verify.sh`（:178）だが、§2-1 の表（:52-64）にこの名が無い（`install.sh`・`g3-verify.sh` だけ）。
- 直し方:
  - `:205` の probe.conf の中身を「`[Service]` に `Restart=no`・`ExecStart=`・`ExecStart=/usr/bin/python3 -I /opt/ops-guard/ops_guard_waker.py --probe`」と書く。`--probe` は○×に関わらず終わりのコード 0 で終わる、と足す。
  - `g3-verify.sh` は `systemctl start ops-guard` の後、`systemctl is-active` が `inactive` か `failed` になるまで 1 秒ごとに最大 300 秒待つ（超えたら `systemctl stop ops-guard` して × と書く）。その後 probe.conf を消し、`daemon-reload` と `systemctl reset-failed ops-guard` を流す、と足す。
  - probe の結果は「journal に `probe <番号> ○|× <数だけの詳しさ>` の形で 1 行ずつ」と決め、`g3-verify.sh` が `journalctl -u ops-guard --since <始めた時刻> -o cat` から `probe ` の行だけを抜く、と書く（鍵の値・ファイルの中身は行に入れない）。
  - §2-1 の表に `g3-install-and-verify.sh`（`install.sh` → 便 G2 の `install.sh` の流し直し → `g3-verify.sh` の順に流し、記録を `/home/ubuntu/ops-guard-src-<頭 7 字>/v-out.txt` に残す。便 G2 と同じ形）を足す。

### R4 G3-9（:200）と「維持の仕組み」（:242）: `ops-agent` の unit の比べ方を決める

- 事実: `ops-agent` の unit の正本はリポジトリでは `docs/handoff/ai-ops-247/trial-install/01-prepare.sh:124-139` の中の文で、`IPAddressDeny=localhost link-local multicast 10.0.0.0/8 …`（:131）と名前で書いてある。カードの守衛の unit は数字の 11 個（:131）。文のまま比べると必ず違い、`InaccessiblePaths` も守衛の方が多い。カードは比べる相手のファイルも、比べ方も書いていない。
- 直し方: `:200` と `:242` に次を書く。「比べる相手は `trial-install/01-prepare.sh` の unit の文。`MemoryHigh`・`MemoryMax`・`MemorySwapMax`・`OOMScoreAdjust`・`IPAddressAllow`・`ProtectSystem`・`ReadWritePaths`・`PrivateTmp`・`NoNewPrivileges` は値が同じ。`IPAddressDeny` は `localhost`→`127.0.0.0/8 ::1/128`・`link-local`→`169.254.0.0/16 fe80::/64`・`multicast`→`224.0.0.0/4 ff00::/8` に広げた集合が同じ（広げ方の根拠 `trial-install/04-check-and-start.sh:31-33`）。`InaccessiblePaths` は `ops-agent` の 3 つを全部含み、加えて `/home/ops-relay` とボットの鍵を持つ」。

## L（軽い指摘。直すと良い）

- L1 `.github/workflows/ops-guard-test.yml`（カード :64）の `paths` に `monitoring/prod2/ops-relay/**` も足す。`test_ops_guard.py` は中継の `TOOLS` を読み込んで比べる（:241）ので、中継だけを直した PR でもこの試験が回らないと、3 か所が同じという守りが働かない。
- L2 段の終わり（普通に終わったときも、止めたときも）に、起こし役が自分の cgroup の `cgroup.procs`（`/proc/self/cgroup` から道を引く）を読み、自分以外の処理が残っていれば SIGKILL して journal に数だけを書く、を §2-3（３）（:94）に足す。claude が中継の道具を別の処理の組で起こした場合の残りを閉じる。G3-3 の「子の処理も残らない」はこの形でも試せる。
- L3 `memory.peak`（:96・:205⑤）は cgroup ができてからの最大で、常に動く起こし役の unit では段ごとの山にならない（初めの probe では足りる）。journal の値の意味を「unit が起きてからの最大」と書くか、段ごとの山は claude が動いている間の `memory.current` の最大を 1 秒ごとに取る形にする。
- L4 :132 の `-` の理由の書き方: `ProtectSystem=strict` で `/var` はもともと読むだけなので、中継が後から作った置き場も読むだけに見える。「起こし直しで読むだけになる」ではなく「`-` は置き場が無いときに起動を失敗させないため。読むだけであることは `ProtectSystem=strict` と起こし役の毎回の確かめで保つ」と書く。
- L5 中継の道具の `inputSchema`（:73）に `required`（`investigate` は `playbook`・`request`、`write_summary` は `note`・`detail`）と `minLength: 1` を足す（保守 API は `detail` を必須にしている `ops_guard.py:154`）。あわせて `relay_mcp.py` は 1 行書くごとに標準出力を flush する、と書く。
- L6 D4 で設計 `guard-placement-design.md:94` の `--disallowedTools` を使わないことを、設計の側にも 1 行の追記（便 G3 で init の照合に替えた・理由はカード D4）として残す。設計とカードの文が食い違ったまま残らないように。
- L7 V3①（:205）は「unit の中で見えない」だけを見る。KG1（設計 `:174`）の「守りを外した同じ命令では見える」側は、`g3-verify.sh` が root で `test -e` を流して対にする、と足す。
- L8 R2（カード :140）は、`current` を書けなかったことを Discord にも 1 回出すかを決めておく（今の案は記録だけ。再起動の知らせが出ない件が人に見えない）。出すなら R1 の形（lock の外で送る）に合わせる。

## 照らしたが問題が無かったもの

- カード §2-6 の R1（lock の中で文を決め、外で送る）・R2（try で囲んで件を手持ちにする）・R3（前後の空白だけを除き、中の空白で止める）・R5（つなげて作る）は、どれも既存の口と状態の持ち方（`ops_relay.py:285-382`・`put-keys.sh:22-35`）を壊さず、安全側。
- 設定（カード :101-119）は試しの `guard-trial/settings.json` の形に deny 2 つを足したもので、F4 と合う。
- unit の守り（:131）は試し `run-all.sh:72-85` の値に `/home/ops-relay` を足したもので、設計 `:65`・`:97` の (a) と合う。

## 次の手順

- Opus がカードを第 2 版に直し（R1〜R4・L は任意）、同じ審査をもう 1 回受ける。
