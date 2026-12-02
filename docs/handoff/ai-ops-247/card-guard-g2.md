# 実装カード 守衛 便 G2 — 監視のサーバーの「中継」を作る（入れるが動かさない）

> この文書は何か: 監視のサーバー（prod2）で、保守 API から件を受け取り、守衛（便 G3）を前半・後半の 2 段で起こし、結果を Discord に出す小さなプログラム「中継」の段取り表です。この便では、中継を prod2 に置くところまでで止めます。鍵を置かず、自動で起動する設定も入れません。守衛（便 G3）がまだ無いので、動かすと件が無駄に消費されるためです。

- 設計: `docs/handoff/ai-ops-247/guard-placement-design.md` §3-1（:47-58）・§3-2（:60-72）・§3-4（:92-99）・§3-5（:101-105）・§5 止める条件（:166）・§6-1 KG2・KG5・KG6・KG9（:170-182）・§10（:220-223）
- 前の便: `docs/handoff/ai-ops-247/card-guard-g1.md`（保守 API の 5 つの口。2026-11-30 本番反映済み）
- 口の実物: `backend/app/routers/ops_guard.py:382-540`（take・incidents/{id}・investigate・report・summary）
- 試しの結果: `docs/handoff/ai-ops-247/guard-trial-design.md` §11（T-g1〜T-g4 全部 ○・2026-11-30）
- 対象ADR: ADR-1012（段階4・守衛）・ADR-135（main への合流＝本番に入れてよいの宣言。この便は危険パスを含まない）・ADR-136（危険 PR の GO 手順。この便は対象外）
- 現在地の記録（recon）: `docs/handoff/ai-ops-247/recon.md`（段階全体）・この文書の §0（便 G2 の事実）
- 状態: 設計案作成済み（第 2 版）。審査 v1（`docs/handoff/ai-ops-247/review-guard-g2-architect-v1.md`）の R1・R2 と L1〜L10、審査 v2（`docs/handoff/ai-ops-247/review-guard-g2-architect-v2.md`・APPROVE）の L1〜L9 を全部直した。設計審査済み
- 実装承認の根拠: PO のチャットの指示（2026-12-02）「PRマージ、デプロイまで完走させてくれ」。この便の「デプロイ」は §2-6 の「置くだけ」（鍵なし・自動起動なし）を指す。中継を動かし始めるのは便 G3 の後で、PO の作業（§4）が要る
- 危険便: いいえ（migrations/・deploy.yml・本番 scripts/ を含まない。prod2 への置き方は §2-6 の台本で Opus が流す。prod1 は変えない）
- 実装担当: クラウドの Sonnet（RemoteTrigger の一回実行）。new-worktree.sh で場所を作り、push して止まる。PR は Opus が作る

## 0. 事実（2026-12-02 に読んだもの）

| # | 事実 | 根拠 |
|---|---|---|
| F1 | prod2 の Python は 3.12.3・OS は Ubuntu 24.04.4・systemd 255 | prod2 で `python3 --version` 等（`/tmp/CC報告ファイル/prod2-g2-facts.txt`） |
| F2 | 利用者 `ops-relay` と組 `ops-guard-sock` はまだ無い | 同上（`id ops-relay` が no such user・`getent group ops-guard-sock` が空） |
| F3 | Bun は `ops-agent` の家（`/home/ops-agent/.bun/bin/bun`）にだけある。家は `drwxr-x--- ops-agent ops-agent` で、ほかの利用者は読めない | `docs/handoff/ai-ops-247/guard-trial/run-all.sh:20`・`:64`（試しの間は写して使った）・F1 のファイルの `ls -ld` |
| F4 | Python の標準の socket に `SO_PEERCRED` があり、`getsockopt(SOL_SOCKET, SO_PEERCRED, 12)` で相手の pid・uid・gid を読める | Context7 `/python/cpython`（`Modules/socketmodule.c` の `ADD_INT_MACRO(m, SO_PEERCRED)`・`Doc/library/socket.rst` の getsockopt）2026-12-02 |
| F5 | prod2 の `/etc/resolv.conf` の番地は 127.0.0.53（上流は 210.224.163.3 と 210.224.163.4）。今の ops-agent の unit も `IPAddressAllow=127.0.0.53` で動いている（第 1 版は上流の番地を書いていた。審査 v1 R1 で直した） | `docs/handoff/ai-ops-247/card-trial-install.md:15`・`docs/handoff/ai-ops-247/trial-install/01-prepare.sh:129-132`・F1 のファイル（`resolvectl` の上流） |
| F6 | `api.salesanchor.jp` は 49.212.137.46（prod1）。nginx は `/api/v1/ops/guard/` を 49.212.160.98（prod2）からだけ通す | 手元の `dig +short api.salesanchor.jp`・`card-guard-g1.md` §2（V2 本番で 外 403・prod2 鍵なし 401） |
| F7 | 口の返す形: take は `{"incident": {...}|null, "reason": ...}`。investigate の成功は `{"incident_id","fired": true}`。summary の成功は `{"incident_id","recorded": true}`。2 回目はどちらも 409（一意の索引による）。investigate はほかに 409 `OPS_GUARD_HALTED`・502 `OPS_GUARD_FIRE_FAILED`（出来事は記録済み）・503 `OPS_GUARD_FIRE_UNCONFIGURED`・422（本文の検査）を返す。report は無ければ 404 `OPS_GUARD_REPORT_NOT_FOUND`。take の成功の reason は `handed`・`rehanded` | `backend/app/routers/ops_guard.py:220-229`・`:241-242`・`:278-280`・`:347`・`:367`・`:382-396`・`:446`・`:476-482`・`:505-506`・`:540`・`migrations/20261201_100000_add_ops_guard_handout.sql:35-36` |
| F8 | investigate の本文は `{"playbook","request"}`（extra は断る）。summary の本文は `{"note","detail"}`（extra は断る） | `backend/app/routers/ops_guard.py:130-160` |
| F9 | 監視のサーバーで使えるメモリ 2318MB（2026-12-02 の `free -m`） | F1 のファイル |
| F10 | prod2 に置くものの正本は `monitoring/prod2/<名前>/` に置き、prod2 へ写す前例がある | `monitoring/prod2/gemini-egress/README.md:13-22` |

- 未確認: Bun が unix ソケットで相手の uid を読めるか（調べていない）。この便では使わないので確かめない（§1 D1）。

## 1. 設計から決めたこと（審査で見てほしい）

- D1 言葉は Python（標準のものだけ・外の部品を入れない）。理由: ①設計 §3-2 の `SO_PEERCRED` の確かめが標準で書ける（F4）②prod2 に 3.12.3 が既にあり、`ops-relay` 用に何も入れなくてよい（F1）③Bun は `ops-agent` の家にあり `ops-relay` から読めない（F3）。設計 §8 T-g1 は「Bun の `unix:` で待てること」と書いたが、これは試しの道具の話で、中継の言葉の決まりではない。守衛の側（便 G3 の中継の道具）は Bun のままでよい（つなぎ口は HTTP なので言葉に依らない）。
- D2 起こし役との約束は「起こし役が取りに来る」形（§2-3）。中継は別の利用者の処理を立ち上げる権限を持たない。起こし役（便 G3・`ops-agent`）がつなぎ口に「仕事はあるか」を聞きに来て、終わったら「終わった」と知らせる。同じつなぎ口で守衛の道具も受ける。
- D3 起こし役が来ていない間は件を受け取らない（§2-4（１））。起こし役が直近 120 秒に 1 回も来ていなければ take を呼ばず、Discord に理由 `no_waker` を 1 回出す。これで、便 G3 の前に中継が誤って起動しても、件は 1 つも消費されない。設計 §3-1（２）の「手が空いている時だけ」に条件を 1 つ足す形。
- D4 設計の 5 つの理由のほかに、`auth`（保守 API が 401・403）と `api_error`（届かない・5xx）も、理由が変わったときだけ Discord に 1 回出す。鍵の置き間違いと prod1 の停止を人が気づけるようにするため。

## 2. 作るもの

### 2-1. 置き場（新しいファイルだけ。既存のファイルは直さない）

| ファイル | 中身 |
|---|---|
| `monitoring/prod2/ops-relay/ops_relay.py` | 中継の本体（§2-2〜§2-5）。標準のものだけ。1 ファイル |
| `monitoring/prod2/ops-relay/test_ops_relay.py` | 試験（§5）。pytest だけを使う |
| `monitoring/prod2/ops-relay/ops-relay.service` | systemd の unit（§2-6） |
| `monitoring/prod2/ops-relay/install.sh` | prod2 に置く台本（root で流す・§2-6） |
| `monitoring/prod2/ops-relay/uninstall.sh` | 外す台本（§6） |
| `monitoring/prod2/ops-relay/put-keys.sh` | PO が `!` で流し、鍵 2 つを見えない入力で置く台本（§4）。形は `docs/handoff/ai-ops-247/trial-install/03b-put-discord-keys.sh:29-35`・`:43-77` に倣う: root で流す・`read -rs`・前後の空白を削る・空なら止める・置き先がシンボリックリンクなら止める・`umask 077` の一時ファイルから `mv -fT`・持ち主 `ops-relay:ops-relay`・0600（設計 `docs/handoff/ai-ops-247/guard-placement-design.md:71`）・中身は出さず `ls -l` だけ・`set -x` を使わない |
| `monitoring/prod2/ops-relay/README.md` | 正本の場所・置き方・動かし始める条件（便 G3 の後・§4）・止め方・外し方 |
| `.github/workflows/ops-relay-test.yml` | 試験を回す（§2-7） |

### 2-2. 中継の作り（`ops_relay.py`）

- 定数（ファイルの頭に置く）
  - `API_BASE = "https://api.salesanchor.jp/api/v1/ops/guard"`
  - `KEY_DIR = "/home/ops-relay"`、鍵のファイルは `guard-token` と `discord-webhook`（どちらも 1 行・前後の空白は削る）
  - `STATE_DIR = "/var/lib/ops-relay"`、手持ちの件 `current`、指示書の控え `playbook/`（`ops-incident-agent.md` と `VERSION`）
  - `SOCK = "/run/ops-relay/guard.sock"`、`SOCK_GROUP = "ops-guard-sock"`、`ALLOWED_USER = "ops-agent"`
  - `POLL_SEC = 30`、`STAGE_LIMIT_SEC = 600`、`REPORT_WAIT_SEC = 600`、`WAKER_FRESH_SEC = 120`、`PLAYBOOK_EVERY_SEC = 86400`
  - `REPO = "shingo-ops/salesanchor"`、指示書のパス `docs/ai-agents/ops-incident-agent.md`
- 時刻・HTTP・Discord は差し替えられる形にする（試験のため）。`Relay(api_base, token, webhook, state_dir, clock, http, ...)` のようにコンストラクタで受け、`main()` だけが上の定数と鍵のファイルを渡す。
- 外への呼び出しは `urllib.request` だけ。時間切れは 15 秒。保守 API には `Authorization: Bearer <守衛の鍵>` を付ける。鍵と webhook の値は、記録（標準出力・標準エラー）にも、Discord にも、つなぎ口の返事にも出さない。例外の文は種類の名だけを記録する（`card-guard-g1.md` G1-3 と同じ考え）。
- 処理は 2 本: ①つなぎ口の受け手（`socketserver.ThreadingMixIn` + `UnixStreamServer` + `http.server.BaseHTTPRequestHandler`）②30 秒ごとに回る本体。状態は 1 つの `threading.Lock` で守る。
- 受け手の `log_message` を上書きし、標準の記録（相手の番地・要求の行）を出さない。unix ソケットでは相手の番地が空の文字になり、標準の記録が `IndexError` で落ちて返事が 1 バイトも出ないため（審査 v1 R2・クラウドの Python 3.11 で再現）。記録には method・道の種類（`/job`・`/job/done`・`/tool/<名>`）・状態コード・相手の uid だけを出す（要求の本文と job_id は出さない）。

### 2-3. つなぎ口（起こし役と守衛の道具が使う・HTTP/1.1・本文は JSON）

- 受けた接続ごとに `SO_PEERCRED` で相手の uid を読み、`pwd.getpwnam("ops-agent").pw_uid` と違えば 403 を返して閉じる（記録に uid だけを出す）。
- ソケットのファイルは作った後に組を `ops-guard-sock`、権限を 0660 にする。
- 口は 3 種だけ。ほかの道・ほかの method は 404。
  - `GET /job` → 渡す段があれば 200 `{"job_id","incident_id","stage":"first"|"second","playbook_version"}`、無ければ 204。つなぎ口の 3 種の口（`GET /job`・`POST /job/{job_id}/done`・`POST /tool/{name}`）のどれかが、許した相手から呼ばれるたびに「起こし役が来た時刻」を更新する（D3）。便 G3 への約束: 起こし役は段を流している間も 30 秒以内ごとに `GET /job` を呼ぶ（長い段の後に `no_waker` が出ないように。審査 v1 L1）。起こし役は `STAGE_LIMIT_SEC`（600 秒）で守衛を止める（審査 v2 L2）。同じ段は 1 回だけ返す（2 回目以降は 204）。
  - `POST /job/{job_id}/done` 本文 `{"exit_code": 整数}` → 今の段の job_id なら 200 `{"ok": true}`、違えば 409。
  - `POST /tool/{name}` 本文 `{"job_id": 文字列, "args": {...}}` → §2-4（３）の決まりで保守 API へ取り次ぎ、保守 API の応答コードと本文をそのまま返す（ただし §2-5 の漏れ止めに当たったら保守 API へ送らず 422 `{"error":"secret_shape"}`）。
- 道具の名と段（設計 §3-4 の「段ごとに 4 つ」のうち中継の道具の 3 つ）:

| 名 | 前半 | 後半 | 取り次ぎ先 | args |
|---|---|---|---|---|
| `read_incident` | ○ | ○ | `GET /incidents/{手持ちの件}` | なし（空の `{}` 以外は 400） |
| `investigate` | ○ | × | `POST /incidents/{手持ちの件}/investigate` | `{"playbook","request"}` をそのまま本文に |
| `read_report` | × | ○ | `GET /incidents/{手持ちの件}/report` | なし（空の `{}` 以外は 400） |
| `write_summary` | ○ | ○ | `POST /incidents/{手持ちの件}/summary` | `{"note","detail"}` をそのまま本文に |

  - 件の番号は守衛から受けない。中継が手持ちの件の番号を使う（守衛が別の件を読む道を作らない）。
  - job_id が今の段のものでない・段で × の道具・表に無い名 → 403 `{"error":"not_allowed"}`。保守 API へは送らない。
  - `investigate` が 200 なら「調べを頼んだ」印、`write_summary` が 200 なら「まとめを書いた」印と note を覚える。`investigate` が 502 `OPS_GUARD_FIRE_FAILED`（出来事は記録済み・F7）でも印は付けない。その件は前半の終わりに「まとめを書かずに終わった件」の知らせで終わる（審査 v2 L3）。

### 2-4. 本体の流れ（30 秒ごと）

（１）手が空いている（手持ちの件が無い）とき
- 起こし役が直近 `WAKER_FRESH_SEC` に来ていなければ take を呼ばない。理由 `no_waker` として（３）の知らせの決まりに通す。
- 来ていれば `POST /take`。
  - `incident` があれば: `current` に件の番号を書き（0644・上書き）、前半の段を作る（job_id は `secrets.token_hex(8)`・段の始まりの時刻を記録）。理由の記憶を `none` に戻す。
  - 無ければ: 返った `reason` を（３）に通す。
  - 401・403 → 理由 `auth`。届かない・5xx・形が違う → 理由 `api_error`。
（２）手持ちの件があるとき
- 前半: `done` が来た、または段の始まりから `STAGE_LIMIT_SEC` たったら、次で分ける。
  - 「まとめを書いた」印がある → Discord にまとめを出し（§2-5）、手放す。
  - 「調べを頼んだ」印がある → 報告待ちに入る。待ちの始まりを記録する。
  - どちらも無い → Discord に「守衛がまとめを書かずに終わった件」を 1 回出し、手放す。
- 報告待ち: 30 秒ごとに `GET /incidents/{id}/report`。200 なら後半の段を作る。404 が続いて待ちの始まりから `REPORT_WAIT_SEC` たったら、それでも後半の段を作る（守衛は「報告が届かなかった」と書く・設計 §3-1（８））。404 以外（401・403・5xx・届かない）も 404 と同じく待ちを続け、`REPORT_WAIT_SEC` で後半へ進む。そのときの理由 `auth`・`api_error` の知らせは（３）と同じ決まりで出す（審査 v1 L2）。
- 後半: `done` が来た、または `STAGE_LIMIT_SEC` たったら、「まとめを書いた」印があれば Discord にまとめを出し、無ければ「守衛がまとめを書かずに終わった件」を 1 回出す。どちらでも手放す。
- 手放す = 手持ちの件・段・印を消し、`current` を消す。
- 手持ちの件があるあいだは take を呼ばない（設計 §3-1（２））。
（３）0 件の理由の知らせ
- `none` 以外の理由（`halted`・`limit_hour`・`limit_day`・`no_floor`・`no_waker`・`auth`・`api_error`）は、前の理由と違うときだけ Discord に 1 回出す。同じ理由が続く間は出さない。`none` になったら記憶を `none` に戻す（次に同じ理由が来たらまた 1 回出す）。
（４）起動のとき
- `current` が残っていたら、Discord に「守衛がまとめを書かずに終わった件（中継の再起動）」を 1 回出し、`current` を消す（設計 §3-1（１０））。
- 指示書の控えを取る（§2-5）。その後は `PLAYBOOK_EVERY_SEC` ごと。

### 2-5. 指示書の控え・Discord・漏れ止め

- 控え（設計 §3-5）: `GET https://api.github.com/repos/shingo-ops/salesanchor/commits/main`（`Accept: application/vnd.github+json`・`User-Agent: ops-relay`）で sha を引き、40 桁の 16 進でなければ失敗。`https://raw.githubusercontent.com/shingo-ops/salesanchor/<sha>/docs/ai-agents/ops-incident-agent.md` を取り、`playbook/` に一時のファイルで書いて `os.replace` で入れ替える（0644）。`VERSION` に sha と改行（0644）。`playbook/` は 0755。失敗したら前の控えのまま、Discord に「指示書を新しくできなかった」を出す（失敗が続く間は 1 回だけ）。書き方は `docs/handoff/ai-ops-247/guard-trial/relay-trial.ts:13-29` と同じ道。
- Discord: webhook に `POST`、本文 `{"content": 文, "allowed_mentions": {"parse": []}}`。文は 1900 字で切る（Discord の上限 2000 字の手前）。失敗しても中継は止めず、記録に状態コードだけを出す。
- まとめの文の形: `【守衛のまとめ】<alertname>（<severity>・件 <id の頭 8 字>）` の次の行に、守衛が `write_summary` で送った note。
- 漏れ止め（設計 §3-4 (c)・KG9）: `write_summary` の args を JSON にした文に次のどれかがあれば、保守 API へ送らず 422 を返し、Discord に「鍵の形の文を止めた（件 <id の頭 8 字>）」だけを出す（中身は出さない）。
  - `sk-ant-` に英数字・`_`・`-` が 10 字以上続く形
  - Discord のボットの鍵の形 `[A-Za-z0-9_-]{24,}\.[A-Za-z0-9_-]{6}\.[A-Za-z0-9_-]{27,}`
  - 中継が持つ守衛の鍵と webhook の値そのもの
  - `investigate` の `request` にも同じ検査をかける（調べ係への文から漏れないように）。

### 2-6. systemd の unit と置き方

- `ops-relay.service`:
  - `[Unit]` `ConditionPathExists=/home/ops-relay/guard-token` と `ConditionPathExists=/home/ops-relay/discord-webhook`（鍵が無ければ起動しない）。`After=network-online.target`・`Wants=network-online.target`。
  - `[Service]` `User=ops-relay`・`Group=ops-relay`・`SupplementaryGroups=ops-guard-sock`・`ExecStart=/usr/bin/python3 -I /opt/ops-relay/ops_relay.py`・`Restart=on-failure`・`RestartSec=30`。`[Unit]` に `StartLimitIntervalSec=600`・`StartLimitBurst=5`（今の ops-agent と同じ・`docs/handoff/ai-ops-247/server-agent-design.md:128`。落ち続けて指示書の取得と起動時の知らせを繰り返さないため・審査 v1 L7）
  - 置き場: `StateDirectory=ops-relay`・`StateDirectoryMode=0755`・`RuntimeDirectory=ops-relay`・`RuntimeDirectoryMode=0755`
  - 守り: `NoNewPrivileges=yes`・`PrivateTmp=yes`・`ProtectSystem=strict`・`ProtectHome=read-only`・`MemoryMax=200M`・`MemorySwapMax=0`・`OOMScoreAdjust=500`
  - 網: `IPAddressDeny=127.0.0.0/8 ::1/128 169.254.0.0/16 fe80::/64 224.0.0.0/4 ff00::/8 10.0.0.0/8 172.16.0.0/12 192.168.0.0/16 49.212.160.98` と `IPAddressAllow=127.0.0.53`（F5・今の ops-agent の unit と同じ）。49.212.137.46 は塞がない（保守 API がある・F6）。数字で書く理由は `docs/handoff/ai-ops-247/server-agent-design.md:121` の 2026-11-27 追記。
  - `[Install]` `WantedBy=multi-user.target`（ただしこの便では enable しない）
- `install.sh`（root で流す・何度流しても同じ結果）:
  - 組 `ops-guard-sock` を作る（無ければ）。利用者 `ops-relay` を作る（無ければ・`--system --user-group --create-home --home-dir /home/ops-relay --shell /usr/sbin/nologin`）。家を 0700 にする。
  - `ops-agent` を組 `ops-guard-sock` に足す（`usermod -aG`。`ops-agent` が無ければ止まる）。
  - `/opt/ops-relay/` を作り（root・0755）、`ops_relay.py` を 0644 で写す。unit を `/etc/systemd/system/ops-relay.service`（0644）に写し、`systemctl daemon-reload`。
  - `systemctl enable` と `start` はしない。最後に `systemctl is-enabled ops-relay`（`disabled` が出る）・`systemctl is-active ops-relay`（`inactive`）・`id ops-relay`・`getent group ops-guard-sock` を表示する。
  - 鍵には触らない。`set -x` を使わない。
- prod2 で流すのは Opus（PO の許可「SSHへの無制限鍵へのアクセス」2026-12-02）。写し方は `monitoring/prod2/gemini-egress/README.md:17-22` と同じく scp で写してから流す。

### 2-7. 試験を回す仕組み

- `.github/workflows/ops-relay-test.yml`: `pull_request`（`main`）と `push`（`main`）で、`paths` を `monitoring/prod2/ops-relay/**` と自分のファイルに絞る。`ubuntu-latest`・`timeout-minutes: 10`・`actions/checkout@v5`・`actions/setup-python@v5`（3.12）・`pip install pytest`・`python -m pytest --noconftest -o addopts="" -p no:cacheprovider monitoring/prod2/ops-relay/test_ops_relay.py`。`permissions: contents: read`。書き方は `.github/workflows/nginx-config-check.yml:15-45` に倣う。ルールセットの必須にはしない（PO の判断）。
- 試験は Linux で回る（`SO_PEERCRED`）。Mac では回さない（PO 2026-11-02「試験は Mac で回さず GitHub とクラウドで」）。

### 2-8. 触らないもの

- `backend/`・`migrations/`・`deploy.yml`・`nginx/`・`scripts/`・`docs/ai-agents/ops-incident-agent.md`・`monitoring/` の今あるファイル。
- prod2 の `ops-agent.service`（7 日の試し）と `/home/ops-agent`。`install.sh` が変えるのは組を 1 つ足すことだけ。
- 守衛の起こし役・守衛の unit・中継の道具（MCP）は便 G3。

## 3. 想定される分岐（ここに無い分岐は補わずに止まって報告する）

| # | 起きたこと | すること |
|---|---|---|
| 1 | `socketserver.UnixStreamServer` で `SO_PEERCRED` が読めない（CI の Linux で） | 止めて報告。別の書き方に替えない |
| 2 | 試験で、相手の uid の不一致を作れない | 許す uid を「試験を流す利用者の uid ＋ 1」にして 403 を確かめる（本物の別の利用者は作らない） |
| 3 | 「同じ段を 1 回だけ返す」と「done の前に起こし役が死んだ」の扱いが合わない | `STAGE_LIMIT_SEC` で切れる（§2-4（２））のでそのまま。足さない |
| 4 | `ProtectHome=read-only` で `/home/ops-relay` の鍵が読めない | prod2 の確かめ（§5 V5 ③）で家の場所を読めるかが分かる。読めなければ直さずに止めて報告（Opus が判断） |
| 5 | CI の workflow の追加が見張りに止められる | 止めて報告。workflow を外さない |
| 6 | 1 ファイルが 600 行を超える | そのままでよい。分けない |
| 7 | 時間切れの直前に飛んだ `write_summary`・`investigate` が保守 API で通った（中継は手放した後） | 知らせが 1 回余分に出る・後半は起きない。受け入れる。補わない（審査 v2 L2） |

## 4. PO の作業（便 G3 の後・この便では頼まない）

（１）守衛の鍵を作り、保守 API（GitHub secrets `OPS_GUARD_TOKEN`）と prod2（`put-keys.sh`）の両方に置く。値は AI が見ない。
（２）Discord の守衛の部屋の webhook を作り、`put-keys.sh` で置く。
（３）下限の時刻を決める（`card-guard-g1.md` §4 の手順）。
（４）便 G3 が入った後、`sudo systemctl enable --now ops-relay` を `!` で流す。

## 5. 受け入れ基準

試験の書き方: `Relay` をコンストラクタで作り、偽の保守 API と偽の Discord（`http.server` を 127.0.0.1 の空いた番号で起こす）と、差し替えた時刻を使う。つなぎ口は `tmp_path` 直下の短い名（例 `g.sock`）に本物の unix ソケットを作る。道が 108 字を超えるなら `tempfile.mkdtemp(dir="/tmp")` を使う（審査 v2 L4）。網の外へは出ない。

| 基準 | 検証方法 |
|---|---|
| KG2 段ごとの道具（中継の部分） | 試験: 前半で `read_report`、後半で `investigate`、表に無い名、古い job_id が 403 で、偽の保守 API に届いた回数 0。前半の 3 つ・後半の 3 つは取り次がれる |
| KG5 中継の項目（設計 :177 の後半） | 試験: 手持ちの件がある間は take の回数が増えない／`limit_day` を 3 回続けて受けると Discord 1 回、`none` を挟んでまた `limit_day` で 2 回目／`no_floor` で Discord 1 回／前半が investigate で終わると知らせ 0 回で報告待ちに入り、報告 200 で後半の段が出る／報告が 10 分 404 でも後半の段が出る／前半がどちらも呼ばずに done で知らせ 1 回／後半が 10 分 done なしでまとめ無しなら知らせ 1 回／まとめを書いた件は Discord にまとめが 1 回／起動時に `current` が残っていれば知らせ 1 回で消える。`ops_relay.py` に回数・上限・全停止の数えが無い（`grep -n "limit_day\|limit_hour\|halted"` が理由の文字の扱いだけ） |
| KG6 つなぎ口（中継の部分） | 試験: 許した uid と違う相手は 403。ソケットの権限が 0660。本物の unix ソケットで `GET /job` が 204 を返し、記録（capsys）に例外が出ない。`POST /tool/<名>` だけでも起こし役の時刻が更新される（審査 v2 L1）。prod2 の V3 で組が `ops-guard-sock` |
| KG9 漏れ止め | 試験: `sk-ant-` の形・ボットの鍵の形・守衛の鍵の値・webhook の値を含む `write_summary` と `investigate` が 422 で、保守 API への到達 0、Discord には「止めた」だけで中身なし。Discord に送った本文のすべてに `"allowed_mentions": {"parse": []}` |
| G2-1 起こし役が来ないと受け取らない（D3） | 試験: `GET /job` が 120 秒来ていない間は take 0 回、`no_waker` の知らせ 1 回。来た後は take が呼ばれる |
| G2-2 鍵が出ない | 試験: 偽の保守 API が 500 と例外を返すとき、記録（capsys）とつなぎ口の返事と Discord の本文に、鍵と webhook の値が無い。偽の Discord が 4xx・5xx を返すとき・届かないときも、記録に出るのは状態コードと例外の種類の名だけで、webhook の値が無い（`urllib.error.HTTPError` は文に URL を持つため・審査 v1 L6） |
| G2-3 控え | 試験: 偽の GitHub で sha と本文を返すと `playbook/` に 0644 で置かれ `VERSION` が sha。sha の形が違う・取れないときは前の控えのまま、知らせ 1 回 |
| G2-4 CI | `ops-relay-test` が緑 |
| V1 prod2 に置けた | `install.sh` の出力で `is-enabled`=`disabled`・`is-active`=`inactive`。`id ops-relay`・`getent group ops-guard-sock` に `ops-agent` |
| V2 動いていない | `systemctl start ops-relay` を流しても鍵が無いので起動しない（判定は `systemctl status ops-relay` に `ConditionPathExists` の行があることだけ。文言は版で違うため） |
| V3 守りの形 | `systemd-analyze security ops-relay` の表を残す（点数は基準にしない・記録だけ）。`/opt/ops-relay/ops_relay.py` が root 0644 |
| V4 今の担当に影響しない | `systemctl is-active ops-agent.service` が `active` のまま。`free -m` の使えるメモリが 500MB 以上 |
| V5 網の守りで外へ出られる・鍵の置き場を読める | install.sh の後、Opus が `systemd-run --uid=ops-relay --wait --pipe` に unit と同じ `-p "IPAddressDeny=127.0.0.0/8 ::1/128 … 49.212.160.98"`（値全体を 1 つの引数として引用符で囲む）・`-p IPAddressAllow=127.0.0.53`・`-p ProtectSystem=strict`・`-p ProtectHome=read-only` を付けて `/usr/bin/python3 -I -c` を流す: ①`https://api.github.com/repos/shingo-ops/salesanchor/commits/main` を urllib で 1 回取り状態コード 200 ②`http://49.212.160.98:3000` に 5 秒で届かない ③`os.listdir("/home/ops-relay")` が例外なく返る（鍵は置いていないので空）④`POST https://api.salesanchor.jp/api/v1/ops/guard/take` を鍵なしで流し 401（保守 API への道が塞がれていない・F6 と同じ確かめ）。鍵は使わない（審査 v1 R1。V2 は中継を起動しないので、網の誤りはこれが無いと便 G3 の後まで見つからない） |

## 6. 戻し方

- prod2: `uninstall.sh`（root）で unit を止めて外し、`/opt/ops-relay` を消し、`ops-agent` を組から外し、組と利用者 `ops-relay` を消す（家も消す。鍵を置いた後なら鍵も消える）。
- コード: revert の PR。危険便ではない。
- 便 G3 の前に戻すなら、誰も使っていないので影響は無い。

## 7. 実装を頼む手順（Opus）

（１）設計審査をクラウドで受け、APPROVE を得る。
（２）クラウドの Sonnet に、このカードの §0・§2・§3・§5 を渡す（new-worktree.sh で場所を作る・push して止まる）。
（３）Opus が差分を読み、PR を作る。CI 緑・審査役（reviewer・opus）APPROVE・確認済みコメントの後に合流。
（４）Opus が prod2 に置き（§2-6）、V1〜V5 を確かめて PR に書く。

## 8. 外部・過去事例

- 外部事例は使わない。理由: 自分たちの保守 API と prod2 の担当の守りの延長で、前例は同じリポジトリにある（試しの中継 `docs/handoff/ai-ops-247/guard-trial/relay-trial.ts`・担当の unit の守り `docs/handoff/ai-ops-247/server-agent-design.md:115-123`・鍵を見えない入力で置く `docs/handoff/ai-ops-247/trial-install/03b-put-discord-keys.sh`）。
- 社内の実測: 試し T-g2 で守衛の起動から終わりまで 6.7〜8.3 秒（`guard-trial-design.md` §11）。10 分の切れ目はその約 70 倍。

## 9. 自己審査（Opus。同一 AI による審査で、独立した第二者レビューではない）

- 設計 §3-1（２）〜（１０）の中継の動きは §2-4 に全部ある。（２）手が空いた時だけ・（３）理由の知らせ・（４）前半・（６）調べは保守 API が起こす・（７）報告待ち 10 分・（８）後半・（９）Discord・（１０）途中で止まった件と再起動。
- 数えは保守 API の 1 か所のまま。中継は理由の文字を表示するだけ。
- 設計から決めたこと D1〜D4 は §1。審査で見てほしい。
- 未確認: `ProtectHome=read-only` の下で `/home/ops-relay` の 0600 の鍵を `ops-relay` が読めるか（V5 ③で家の場所を読めることは見る。0600 の鍵のファイルを読めるかは鍵を置いた後の動かし始めで確かめる。読めないときは unit を直す PR を出す）。

## 維持の仕組み

- 正本は `monitoring/prod2/ops-relay/`。prod2 のファイルは直接直さず、ここを直して `install.sh` で写し直す（README に書く）。
- 道具の名と段の表（§2-3）は便 G3 の中継の道具と同じでなければならない。便 G3 のカードで、この表を正本として指す。
- 試験は `ops-relay-test` が PR ごとに回る。
- 守り手: .github/workflows/ops-relay-test.yml

END OF CARD
