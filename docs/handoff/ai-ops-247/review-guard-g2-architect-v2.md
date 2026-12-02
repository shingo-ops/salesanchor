# 審査 守衛 便 G2 実装カード（第 2 版）— architect v2

<!-- バッククォート内のパスはリポジトリルートからのフルパス。行番号は origin/release/ai-ops-guard-g2-card e24c97ded のもの。 -->

- 審査の相手: `docs/handoff/ai-ops-247/card-guard-g2.md`（e24c97ded・全文 220 行）
- 前回の審査: `docs/handoff/ai-ops-247/review-guard-g2-architect-v1.md`（REVISE・R1 R2・L1〜L10）
- 正本の設計: `docs/handoff/ai-ops-247/guard-placement-design.md`
- 照らした物: `backend/app/routers/ops_guard.py`・`migrations/20261201_100000_add_ops_guard_handout.sql`・`docs/handoff/ai-ops-247/trial-install/01-prepare.sh`・`docs/handoff/ai-ops-247/trial-install/03b-put-discord-keys.sh`・`docs/handoff/ai-ops-247/card-trial-install.md`・`docs/handoff/ai-ops-247/server-agent-design.md:100-130`
- 審査の形: 同じ会社の AI どうしの審査（クラウドの architect）。独立した第三者の審査ではない。読むだけで、製品のコード・DB・本番・secrets には触っていない。prod2 の実測値（F1〜F10）は自分で読み直していない。
- 審査日: 2026-12-02

## 判定: APPROVE

- 理由1: v1 の R1（名前を引く番地）は F5（`docs/handoff/ai-ops-247/card-guard-g2.md:23`）と unit の網（`:130` `IPAddressAllow=127.0.0.53`）が今の ops-agent の unit（`docs/handoff/ai-ops-247/trial-install/01-prepare.sh:131-132`）と同じ値に直り、確かめ V5（`:185`）も足された。
- 理由2: v1 の R2（unix ソケットで記録の処理が落ちる）は `log_message` の上書き（`:66`）で直った。F7 の行番号（`:25`）は全部 `backend/app/routers/ops_guard.py` の実物と合う。新しく作れない・壊れる所は見つからなかった。
- 理由3: ただし v1 の L のうち L3・L5 の後半・L9 の後半・R2 の試験の追加が反映されず、理由も書かれていないのに `:10` は「L1〜L10 を直した」とする。V5 が §7 の手順（`:200`）に入っていないなど軽い食い違いもある。どれも実装役が作るのを止めないので L とし、実装に渡す前に直すことを勧める。

## 見る点ごとの表

| # | 見る点 | 結果 | 一言 |
|---|---|---|---|
| (1) | v1 の R1・R2 が直り、直し方が正しいか | ○ | 127.0.0.53・`log_message` の上書き・V5 は正しい。R2 で頼んだ試験（`GET /job` が 204・記録に例外なし）が KG6（`:177`）に無い（L1） |
| (2) | L1〜L10 の反映・反映しない物の理由 | × | L1・L2・L4・L6・L7・L10 は反映。L3 は無し・L5 は後半が無し・L8 と L9 は一部だけ。理由の記載が無く、`:10` の「直した」と合わない（L2〜L5） |
| (3) | 直しで新しい食い違い・抜け・矛盾が無いか | ○（軽い物あり） | F7 の行番号・時刻の更新・報告待ちの失敗・StartLimit は矛盾なし。V5 が §7 に無い・§3 #4 の参照先が V3 のまま・V5 の `-p` の値の書き方（L6〜L8） |
| (4) | 実装役が迷わず作れるか | ○ | 中継の本体・つなぎ口・unit・install.sh・試験は書いたとおりに作れる。試験のソケットの道の長さで CI が落ちうる（L4） |

## 直さないと作れない・壊れる物（R）

なし。

## (1) R1・R2 の確かめ（事実）

- R1:
  - F5（`docs/handoff/ai-ops-247/card-guard-g2.md:23`）は「`/etc/resolv.conf` の番地は 127.0.0.53（上流は 210.224.163.3 と 210.224.163.4）」。根拠の `docs/handoff/ai-ops-247/card-trial-install.md:15` と一致。
  - unit の網（`:130`）は `IPAddressDeny=127.0.0.0/8 … 49.212.160.98`・`IPAddressAllow=127.0.0.53`。今の ops-agent の unit（`docs/handoff/ai-ops-247/trial-install/01-prepare.sh:131-132`）と同じ Allow。中継は保守 API に出るので 49.212.137.46 を塞がない（`:130`・F6）のは正しい差。数字で書く理由は `docs/handoff/ai-ops-247/server-agent-design.md:121` の 2026-11-27 追記と合う。
  - V5（`:185`）は `systemd-run --uid=ops-relay --wait --pipe` に unit と同じ網と守りを `-p` で付け、①api.github.com に 200 ②49.212.160.98:3000 に届かない ③`/home/ops-relay` を読める、の 3 つを見る。②の確かめ方は担当の G7 の確かめ（`docs/handoff/ai-ops-247/server-agent-design.md:121` の右の欄）と同じ番地・番号で、v1 R1 の直し方 3 と合う。
- R2:
  - `:66` に「受け手の `log_message` を上書きし、標準の記録を出さない。記録は method・道の種類・状態コード・相手の uid だけ（本文と job_id は出さない）」が入った。v1 の直し方の文と同じ。`send_error` の記録も `log_error` → `log_message` を通るので、この 1 か所の上書きで足りる（Python の `http.server` の作り。3.12 の版では流していない・未確認）。
  - 置き場所は v1 が頼んだ §2-3 の頭ではなく §2-2 の最後（`:66`）。§2-2 が受け手の作りの節（`:65`）なので、こちらの方が自然。問題なし。
  - 抜け: v1 の直し方の後半「§5 KG6 の試験に `GET /job` が 204 を返し、記録に例外が出ない を足す」が KG6（`:177`）に無い（L1）。

## (2) L1〜L10 の反映

| v1 | 反映 | 場所・抜け |
|---|---|---|
| L1 起こし役の時刻 | ○ | `:73`。3 種の口のどれでも時刻を更新＋便 G3 への約束（30 秒以内ごとに `GET /job`）の両方を書いた |
| L2 報告待ちの 404 以外 | ○ | `:102` |
| L3 段の時間切れの後 | × | 「起こし役が 600 秒で守衛を止める」約束も、時間切れの後に保守 API で通った `write_summary`・`investigate` を受け入れる旨も、§2-3・§3・「維持の仕組み」のどこにも無い。理由の記載も無い（L2） |
| L4 put-keys.sh の形 | ○ | `:50`。`docs/handoff/ai-ops-247/trial-install/03b-put-discord-keys.sh:29-35`・`:43-77` の形（`read -rs`・空白を削る・空なら止める・シンボリックリンクなら止める・`mv -fT`・0600）と設計 `docs/handoff/ai-ops-247/guard-placement-design.md:71` の 0600 を指す。前例は `umask 077` ではなく `mktemp` の後に `chmod 600`（`03b-put-discord-keys.sh:70-75`）だが、カードの書き方で同じ結果になる |
| L5 口の形の根拠 | △ | 前半（F7 に 409・502・503・422・handed/rehanded と行番号）は `:25` に入った。後半「§2-3 の `investigate` が 200 なら印はそのまま、502 の件はまとめ無しの知らせで終わる」の明記が `:87` に無い（L3） |
| L6 Discord の失敗の試験 | ○ | G2-2（`:180`） |
| L7 StartLimit | ○ | `:127`。`[Unit]` に `StartLimitIntervalSec=600`・`StartLimitBurst=5`。今の ops-agent の値（`docs/handoff/ai-ops-247/server-agent-design.md:128`）と同じ |
| L8 利用者の組 | △ | `--user-group` は `:133` に入った。install.sh の最後の表示（`:136`）に `id ops-relay` が無い（V1 `:183` が install.sh の出力で見る形なので、表示が無いと V1 は別に命令を流すことになる。L5） |
| L9 workflow | △ | `timeout-minutes: 10`・`actions/checkout@v5` は `:142` に入った。試験の unix ソケットの道を短くする件が無い（L4） |
| L10 数え違い・細部 | ○ | 見出し（`:41`）・`read_report` の args（`:82`）・V2 の判定（`:184`） |

## (3) 直しで生まれた物の確かめ

- F7 の行番号（`:25`）: e24c97ded の `backend/app/routers/ops_guard.py` で全部合う。`:220-229`（`_fail_db` が一意の索引で 409 `OPS_GUARD_ALREADY`）・`:241-242`（503 `OPS_GUARD_FIRE_UNCONFIGURED`）・`:278-280`（`_none`）・`:347`（`rehanded`）・`:367`（`handed`）・`:382-396`（take）・`:446`（409 `OPS_GUARD_HALTED`）・`:476-482`（502 `OPS_GUARD_FIRE_FAILED` と成功の返事）・`:505-506`（404）・`:540`（`recorded`）。`migrations/20261201_100000_add_ops_guard_handout.sql:35-36` も一意の索引。
- §2-3 の時刻の更新（`:73`）: 3 種の口のどれでも更新する形と、G2-1 の試験（`:179`）の「`GET /job` が 120 秒来ていない間」は矛盾しない。ただし `POST /tool` だけで時刻が更新される試験が無い（L1 に含めた）。
- 報告待ちの失敗（`:102`）: 404 以外も待ちを続け `REPORT_WAIT_SEC` で後半へ、知らせは（３）の決まり。（３）の理由の記憶は件を受けた時に `none` に戻る（`:94`）ので、件ごとに 1 回出る形で矛盾しない。
- unit の StartLimit（`:127`）: 行の頭が `[Service]` で、同じ行の後ろで `[Unit]` に置くと書く。どちらに置くかは明記されているので作れる。`ConditionPathExists` が満たされない起動は失敗に数えられず、`Restart=on-failure` の立ち上げ直しも起きないので、V2 の後に上限へ当たる心配は無い（systemd の資料はこの審査で開いていない・未確認）。
- V5 の systemd-run の形（`:185`）: 抜け 3 つ（L6〜L8）。①§7（４）（`:200`）は「V1〜V4 を確かめて PR に書く」のままで V5 が入っていない。②§3 #4（`:158`）は鍵を読めるかを「§5 V3 で分かる」とするが、V3（`:186`）は `systemd-analyze security` で、読めるかを見るのは V5 ③。§9（`:212`）も「V2 では確かめられない」のまま。③`-p IPAddressDeny=…` は空白を含む 1 つの値なので、1 つの引数として引用符で囲む必要がある。
- 表の順が V1・V2・V5・V3・V4（`:183-187`）。読み違いのもとにはなるが、作るのは止めない。

## (4) 実装役が迷わず作れるか

- 中継の本体（§2-2〜§2-5）・つなぎ口・道具と段の表・unit・install.sh・uninstall.sh・put-keys.sh・workflow は書いたとおりに作れる。§3 の「ここに無い分岐は補わずに止まって報告する」（`:151`）に当たりそうな穴は見つからなかった。時間切れの後に古い job_id で来た道具の呼び出しは 403 `not_allowed`（`:86`）で決まっている。
- 試験のソケットの道（L4）は、pytest の `tmp_path` が長い試験名を含むと unix ソケットの道の上限（Linux で 108 字）を超えて CI が落ちうる。実装役は名前を短くして避けられるので L とした。

## 軽い指摘（L）（実装に渡す前に直すことを勧める）

- L1（R2 の試験）`docs/handoff/ai-ops-247/card-guard-g2.md:177` KG6: 「本物の unix ソケットで `GET /job` が 204 を返し、記録（capsys）に例外が出ない」と「`POST /tool/<名>` だけでも起こし役の時刻が更新される」を足す。`log_message` の上書きを忘れると全部の口が落ちるので、それを捕まえる試験を 1 つ置く。
- L2（v1 L3 の未反映）`:73` の便 G3 への約束に 1 文足す: 「起こし役は `STAGE_LIMIT_SEC`（600 秒）で守衛を止める」。§3 の表に 1 行足す: 「時間切れの直前に飛んだ `write_summary`・`investigate` が保守 API で通った（中継は手放した後）→ 知らせが 1 回余分に出る・後半は起きない。受け入れる。補わない」。
- L3（v1 L5 の後半）`:87` に 1 文足す: 「`investigate` が 502 `OPS_GUARD_FIRE_FAILED`（出来事は記録済み・F7）でも印は付けない。その件は前半の終わりに『まとめを書かずに終わった件』の知らせで終わる」。
- L4（v1 L9 の後半）`:171` の試験の書き方に「つなぎ口のソケットは `tmp_path` 直下の短い名（例 `g.sock`）。道が 108 字を超えるなら `tempfile.mkdtemp(dir="/tmp")` を使う」を足す。
- L5（v1 L8 の後半）`:136` の install.sh の最後の表示に `id ops-relay` と `getent group ops-guard-sock` を足す（V1 `:183` が install.sh の出力で見る形と揃える）。
- L6（V5 が手順に無い）`:200` §7（４）の「V1〜V4」を「V1〜V5」に直す。表の順（`:183-187`）を V1・V2・V3・V4・V5 に並べ直すとよい。
- L7（参照先の食い違い）`:158` §3 #4 の「§5 V3」を「§5 V5 ③」に直す。`:212` §9 の未確認を「V5 ③で家の場所を読めることは見る。0600 の鍵のファイルを読めるかは鍵を置いた後の動かし始めで確かめる」に直す。
- L8（V5 の書き方）`:185` に「`-p "IPAddressDeny=127.0.0.0/8 ::1/128 … 49.212.160.98"` のように値全体を 1 つの引数として引用符で囲む」と書く。あわせて④として「`POST https://api.salesanchor.jp/api/v1/ops/guard/take` を鍵なしで流し 401」を足すと、保守 API（49.212.137.46）への道が網の守りで塞がれていないことも見られる（F6 の「prod2 鍵なし 401」と同じ確かめ。鍵は使わない）。
- L9（状態の行）`:10` の「L1〜L10 を直した」を、L を直した後の実態に合わせる（直さない物があればその理由を書く）。

## 範囲の外（この審査で見ていない）

- 便 G3（起こし役・守衛の unit・中継の道具）の中身。L2 は便 G3 への約束として書いたもの。
- prod2 の実機の値（F1〜F10）を自分で読み直すこと。systemd の資料・Python 3.12 での R2 の再現。
