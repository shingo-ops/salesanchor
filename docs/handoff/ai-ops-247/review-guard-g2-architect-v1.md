# 審査 守衛 便 G2 実装カード（第 1 版）— architect v1

<!-- バッククォート内のパスはリポジトリルートからのフルパス。 -->

- 審査の相手: `docs/handoff/ai-ops-247/card-guard-g2.md`（origin/release/ai-ops-guard-g2-card 1df05c1ff・全文 218 行）
- 正本の設計: 同じ commit の `docs/handoff/ai-ops-247/guard-placement-design.md`（§3-1〜§3-5・§5・§6-1・§10）
- 審査の形: 同じ会社の AI どうしの審査（クラウドの architect）。独立した第三者の審査ではない。読むだけで、製品のコード・DB・本番・secrets には触っていない。
- prod2 の実測値はカード §0 の F1〜F10 を事実として扱った。ただし F5 は同じリポジトリの別の実測と食い違うので R1 に書いた。
- 審査日: 2026-12-02

## 判定: REVISE

- 理由1: 中継の unit の網の設定 `IPAddressAllow=210.224.163.3` では、prod2 の名前を引く先 `127.0.0.53` が `IPAddressDeny=127.0.0.0/8` に当たって塞がれ、中継は保守 API・Discord・GitHub のどれの名前も引けない（R1）。便 G2 の確かめ V1〜V4 は中継を起動しないので、この誤りは便 G3 の後まで見つからない。
- 理由2: カードの書いたとおり `socketserver` の unix ソケットの受け手に `http.server.BaseHTTPRequestHandler` をそのまま載せると、返事を出す前の記録の処理で `IndexError` が起き、つなぎ口の口が全部返事を返せない（R2・手元の Python で再現）。
- 理由3: 状態の流れ・道具と段の表・件の番号を守衛から受けない点・漏れ止め・D1〜D4 は設計と合っており、ほかは軽い指摘（L1〜L10）だけ。R1・R2 を直せば APPROVE できる。

## 見る点ごとの表

| # | 見る点 | 結果 | 一言 |
|---|---|---|---|
| (1) | 設計 §3-1（２）〜（１０）・§3-2・§3-4(c)・§3-5 の中継の部分がカードにあるか | ○ | 全部ある。§3-2 の鍵のファイル「持ち主だけ・0600」が put-keys.sh の欄に無い（L4） |
| (2) | 行番号と ops_guard.py の口の形 | ○ | F7・F8 の行番号は全部合う。409 の出どころ・investigate の 502/503 の記載が無い（L5） |
| (3) | 状態の流れ・同じ段を 2 回渡さない・件を無駄に使わない（D3） | ○ | 止まる所は無い。長い段の後に `no_waker` が出る（L1）・報告待ちの間の 404 以外の扱い（L2）が未定義 |
| (4) | つなぎ口（SO_PEERCRED・0660・組・道具と段の表・件の番号） | × | 形は設計どおり。ただし受け手の記録の処理で全部の返事が落ちる（R2） |
| (5) | 漏れ止めと鍵が記録・Discord・返事に出ない形 | ○ | 形は合う。Discord への送信が失敗した時の試験が G2-2 に無い（L6） |
| (6) | systemd の unit・install.sh・今の ops-agent を壊さないか | × | 名前を引く番地が違う（R1）。立ち上げ直しの回数の上限が無い（L7）・useradd の組（L8） |
| (7) | 試験が CI の Linux で書けるか・workflow の形 | ○ | SO_PEERCRED は Linux で読める（手元で確認）。`timeout-minutes` が無い（L9） |
| (8) | D1〜D4 の妥当さ・実装役が迷う所・範囲の外 | ○ | D1〜D4 は妥当。§2-1 の見出しの「2 つ」の数え違い（L10）・起こし役との約束の不足（L1・L3） |

## 直さないと作れない・壊れる物（R）

### R1 名前を引く番地が違い、中継が外へ出られない（`docs/handoff/ai-ops-247/card-guard-g2.md:23`・`:129`）

- 事実:
  - カード F5（`docs/handoff/ai-ops-247/card-guard-g2.md:23`）は「名前を引く番地は 210.224.163.3（`resolvectl status` の Current DNS Server）」とし、§2-6（`:129`）で `IPAddressDeny=127.0.0.0/8 …` と `IPAddressAllow=210.224.163.3` を書いている。
  - 同じ prod2 の実測で `/etc/resolv.conf` は `nameserver 127.0.0.53`、210.224.163.3 と 210.224.163.4 は上流（`docs/handoff/ai-ops-247/card-trial-install.md:15`）。そのため今の ops-agent の unit は `IPAddressAllow=127.0.0.53`（`docs/handoff/ai-ops-247/trial-install/01-prepare.sh:129-132`・`docs/handoff/ai-ops-247/card-trial-install.md:36`・`:98`）、守衛の試しも同じ（`docs/handoff/ai-ops-247/guard-trial/run-all.sh:77-78`）。担当の設計 G7 も「`/etc/resolv.conf` と `resolvectl status` から読み（Ubuntu では普通 127.0.0.53）、その番地 1 つだけを Allow に」と書く（`docs/handoff/ai-ops-247/server-agent-design.md:121`）。
  - Python の `urllib` は名前を引くのに OS の `getaddrinfo` を使い、`/etc/resolv.conf` の番地（127.0.0.53）へ問い合わせる。127.0.0.53 は Deny の `127.0.0.0/8` に入り、Allow に無いので塞がれる。結果として保守 API・Discord・api.github.com・raw.githubusercontent.com のどれの名前も引けず、take は毎回 `api_error`、Discord への知らせも出せない。
  - 未確認: prod2 の `/etc/nsswitch.conf` が `resolve`（AF_UNIX で systemd-resolved に聞く道）を使っているか。使っていれば塞がれないが、今の ops-agent が 127.0.0.53 を開けて動いている事実に揃えるのが安全。
- 直し方:
  1. `docs/handoff/ai-ops-247/card-guard-g2.md:23` の F5 を「`/etc/resolv.conf` の番地は 127.0.0.53（上流は 210.224.163.3・.4）。根拠 `docs/handoff/ai-ops-247/card-trial-install.md:15`」に直す。
  2. `:129` の `IPAddressAllow=210.224.163.3` を `IPAddressAllow=127.0.0.53` に直す（今の ops-agent の unit と同じ）。
  3. §5 に V5 を足す: install.sh の後、中継の unit と同じ網の値を `systemd-run --uid=ops-relay --wait --pipe -p IPAddressDeny=… -p IPAddressAllow=127.0.0.53 -p ProtectSystem=strict -p ProtectHome=read-only /usr/bin/python3 -I -c '<api.github.com の commits/main を urllib で 1 回取り状態コードだけ出す>'` で流し、200 が出ること（鍵は使わない）。V2 は中継を起動しないので、網の設定の誤りはこれが無いと便 G3 の後まで見つからない。同じ形で `http://49.212.160.98:3000` に届かないことも見る（守りが効いている確かめ）。

### R2 unix ソケットの受け手で全部の返事が落ちる（`docs/handoff/ai-ops-247/card-guard-g2.md:65`・`:67-74`）

- 事実:
  - カードは受け手を `socketserver.ThreadingMixIn` + `UnixStreamServer` + `http.server.BaseHTTPRequestHandler` と決めている（`:65`）。
  - AF_UNIX の受け手では、相手の番地 `client_address` が空の文字 `''` になる。`BaseHTTPRequestHandler.send_response` は返事を書く前に `log_request` → `log_message` → `address_string()` → `self.client_address[0]` を呼び、ここで `IndexError: string index out of range` になって返事が 1 バイトも出ない。
  - 手元（このクラウド・Python 3.11.18）で、`ThreadingUnixStreamServer` + `BaseHTTPRequestHandler` に `GET /job` を送って再現した（`SO_PEERCRED` は読めた・`client_address ''`・`send_response` の中で `IndexError`・返事 `b''`）。prod2・CI の 3.12 でも `address_string` は同じ書き方と見ているが、3.12 では流していない（未確認）。
  - カード §3 は「ここに無い分岐は補わずに止まって報告する」（`:150`）ので、実装役がここで止まる恐れがある。
- 直し方: `docs/handoff/ai-ops-247/card-guard-g2.md` §2-3 の頭（`:69` の前）に 1 行足す。「受け手の `log_message` を上書きし、標準の記録（相手の番地・要求の行）を出さない。記録には method・道の種類（`/job`・`/job/done`・`/tool/<名>`）・状態コード・相手の uid だけを出す（要求の本文と job_id は出さない）」。あわせて §5 KG6 の試験に「`GET /job` が 204 を返し、記録に例外が出ない」を足す。

## 軽い指摘（L）

- L1（D3 と起こし役の約束）`docs/handoff/ai-ops-247/card-guard-g2.md:72`: 「起こし役が来た時刻」を更新するのは `GET /job` だけ。起こし役が段を流している間（最長 600 秒）に `GET /job` を呼ばない作りだと、後半が 120 秒を超えて終わった直後の 1 回目の見回りで `no_waker` が Discord に出る（毎件ありうる）。`POST /job/{id}/done` と `POST /tool/*` でも時刻を更新するか、§2-3 に「起こし役は段を流している間も 30 秒以内ごとに `GET /job` を呼ぶ」と便 G3 への約束として書く。
- L2（報告待ちの間の失敗）`:101`: 報告待ちで `GET /report` が 404 以外（401・403・5xx・届かない）を返したときの扱いが無い。「404 と同じく待ちを続け、`REPORT_WAIT_SEC` で後半へ進む。理由 `auth`/`api_error` の知らせは（３）と同じ決まりで出す」のように 1 行足す。
- L3（段の時間切れの後）`:97`・`:102`: `STAGE_LIMIT_SEC` で中継が段を切った後も、起こし役の `claude -p` が動き続けると、次の段（後半や次の件の前半）と重なる。起こし役が 600 秒で守衛を止めることを便 G3 の約束として §2-3 か「維持の仕組み」に書く。あわせて、時間切れの直前に飛んでいた `write_summary`・`investigate` が保守 API で通った場合（中継はもう手放した後）は「知らせが 1 回余分に出る・後半は起きない」で受け入れる、と §3 に書いておくと実装役が迷わない。
- L4（鍵のファイルの形）`:50`: `put-keys.sh` の中身の決まりが無い。設計 §3-2（`docs/handoff/ai-ops-247/guard-placement-design.md:71`）の「持ち主だけが読める形（0600）」と、前例 `docs/handoff/ai-ops-247/trial-install/03b-put-discord-keys.sh:29-35`・`:43-77` の形（`read -rs`・空白を削る・空なら止める・シンボリックリンクなら止める・`umask 077` の一時ファイルから `mv -fT`・持ち主 `ops-relay:ops-relay`・0600・中身を出さず `ls -l` だけ）に倣うと §2-1 に書く。
- L5（口の形の根拠）`:25`: 「2 回目はどちらも 409」の出どころは一意の索引 `migrations/20261201_100000_add_ops_guard_handout.sql:35-36` と `backend/app/routers/ops_guard.py:220-229`。investigate はほかに 409 `OPS_GUARD_HALTED`（`:446`）・502 `OPS_GUARD_FIRE_FAILED`（`:476-481`・出来事は commit 済み）・503 `OPS_GUARD_FIRE_UNCONFIGURED`（`:241-242`）・422（本文の検査）を返す。F7 に足し、§2-3 の「`investigate` が 200 なら印」はそのままでよい（502 の件は「まとめが無い」の知らせで終わる）と明記する。take の成功の `reason` は `handed`/`rehanded`（`:347`・`:367`）。
- L6（漏れの試験）`:179`: G2-2 は偽の保守 API の失敗だけを試す。Discord の webhook が 4xx/5xx・例外を返す場合も足す。`urllib.error.HTTPError` は文や `url` に webhook の全体（鍵を含む）を持つので、記録に出すのは状態コードと種類の名だけ、を試験で確かめる。
- L7（立ち上げ直しの上限）`:126`: `Restart=on-failure`・`RestartSec=30` だけだと、起動直後に落ち続ける時に 30 秒ごとに立ち上がり、起動のたびに指示書を取り（GitHub の鍵なしの上限は 1 時間 60 回）、起動時の知らせが出続ける。今の ops-agent と同じ `StartLimitIntervalSec=600`・`StartLimitBurst=5`（`docs/handoff/ai-ops-247/server-agent-design.md:128`）を `[Unit]` に足す。
- L8（利用者の組）`:132`: unit は `Group=ops-relay` を使うので、`useradd` に `--user-group` を明示する（`--system` の時の既定に頼らない）。install.sh の最後の表示に `id ops-relay` を入れる（V1 と同じ）。
- L9（workflow）`:141`: `timeout-minutes`（例 10）を足す。`actions/checkout@v5` の段を書く。`paths` で絞るのは必須にしない前提なので可（`.github/workflows/nginx-config-check.yml:13` の注記の理由は必須にした時の話）。試験の unix ソケットの道は 108 字の上限に入るよう `tmp_path` 直下の短い名（`g.sock` など）にする。
- L10（数え違い・細部）`:41`: 「ただし §2-7 の 2 つは除く」とあるが §2-7 のファイルは workflow 1 つで、しかも新しいファイル。見出しを「新しいファイルだけ。既存のファイルは直さない」に直す。`read_report` の args（`:81`）も `read_incident` と同じく「空の `{}` 以外は 400」と揃える。V2（`:183`）の systemd 255 の表示は `start condition unmet` の文言になる見込み（未確認）なので、判定は `ConditionPathExists` の行の有無だけにする。

## 確かめたこと（事実）

- `backend/app/routers/ops_guard.py`（1df05c1ff・540 行）: take `:382-396`・`_none` `:278-280`・get_incident `:398-432`（初回だけ `ai_started_at`）・investigate `:435-482`（成功 `{"incident_id","fired": true}`）・report `:485-513`（無ければ 404 `OPS_GUARD_REPORT_NOT_FOUND` `:505-506`）・summary `:516-540`（成功 `{"incident_id","recorded": true}`）・本文 `InvestigateBody` `:130-147`・`SummaryBody` `:150-160`（どちらも `extra="forbid"`）。カード F7・F8 の行番号と形は合う。
- 中継が自分で `GET /incidents/{id}` を呼ばない作り（カード §2-4 は take の返す件と `GET /report` だけを使う）なので、`ai_started_at`（KG8 の測り）を中継が汚さない。設計 §3-3 の 15 分の渡し直し（`backend/app/routers/ops_guard.py:334-347`）とも食い違わない。
- 道具と段の表（カード `:77-82`）は設計 §3-4（`docs/handoff/ai-ops-247/guard-placement-design.md:95`）の前半 3 つ・後半 3 つと一致。件の番号は守衛から受けない（`:84`）。
- unit の置き場（`StateDirectory`・`RuntimeDirectory`・0755）と `ProtectSystem=strict` は両立する。ソケットの組の付け替えは `SupplementaryGroups=ops-guard-sock` で中継がその組に入っているのでできる。`ConditionPathExists` は systemd 本体が見るので家の 0700 に左右されない。`ProtectHome=read-only` の下で鍵を読めるかはカード §9 のとおり未確認（systemd の資料はこの審査で開いていない）。
- 今の ops-agent への影響は `usermod -aG` で組を 1 つ足すことだけ。動いている `ops-agent.service` の処理の組は立ち上げ直すまで変わらない。
- 手元の再現（R2）で、`socket.getsockopt(SOL_SOCKET, SO_PEERCRED, struct.calcsize("3i"))` が相手の pid・uid・gid を返すことも見た（Linux）。

## 範囲の外（この審査で見ていない）

- 便 G3（起こし役・守衛の unit・中継の道具）の中身。L1・L3 は便 G3 への約束として書いたもの。
- prod2 の実機の値（F1〜F10）を自分で読み直すこと。
