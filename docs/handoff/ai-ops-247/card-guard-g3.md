# 実装カード 守衛 便 G3 — 監視のサーバーの「守衛」（起こし役・守衛の unit・中継の道具・守衛だけの設定）

> この文書は何か: 監視のサーバー（prod2）で、中継（便 G2）から仕事を受け取り、Opus の守衛を前半・後半の 2 段で起こす「起こし役」と、その守り（systemd の unit・Claude の設定・中継の道具）の段取り表です。この便でも、置くところまでで止めます。中継に鍵が無く、守衛も自動では起動しません。動かし始めるのは PO の作業（§4）の後です。

- 設計: `docs/handoff/ai-ops-247/guard-placement-design.md` §3-1（:47-58）・§3-2（:60-72・表の `ops-guard.service` の行 :65）・§3-4（:92-100）・§3-5（:102-107）・§5（:156-167）・§6-1 KG1・KG2・KG6・KG7（:171-183）・§7（:198-204）・§8（:206-214）
- 前の便: `docs/handoff/ai-ops-247/card-guard-g2.md`（中継。2026-12-02 合流・prod2 に置いた・V1〜V5 合格・PR 5897）
- 中継との約束の正本: `docs/handoff/ai-ops-247/card-guard-g2.md` §2-3（:69-89）。道具の名と段の表はここを正本として指し、この文書には写さない
- 試しの結果: `docs/handoff/ai-ops-247/guard-trial-design.md` §11（:93-122・T-g1〜T-g4 全部 ○・2026-11-30）
- 対象ADR: ADR-1012（段階4・守衛）・ADR-135（main への合流＝本番に入れてよいの宣言。この便は危険パスを含まない）・ADR-136（危険 PR の GO 手順。この便は対象外）
- 現在地の記録（recon）: `docs/handoff/ai-ops-247/recon.md`（段階全体）・この文書の §0（便 G3 の事実）
- 状態: 設計案作成済み（第 4 版）。第 1 版の審査 `review-guard-g3-architect-v1.md`（REVISE・R1〜R4・L1〜L8）を全部反映した。第 2 版の審査 `review-guard-g3-architect-v2.md`（REVISE・R1・L1〜L7）を第 3 版で全部反映した。第 3 版の審査 `review-guard-g3-architect-v3.md`（APPROVE・R なし・L1〜L5）の L1〜L5 を第 4 版で全部反映した（審査役の言葉どおり L だけなので再審査なし）。設計審査済み
- 実装承認の根拠: PO のチャットの指示（2026-12-02）「PRマージ、デプロイまで完走させてくれ」と、便 G2 の後の PO の「１」（次は守衛本体の設計に進む）。この便の「デプロイ」は §2-7 の「置いて確かめるだけ」（enable しない）を指す

## 0. 事実（2026-12-02 に読んだもの）

| # | 事実 | 根拠 |
|---|---|---|
| F1 | 試しの守衛の起こし方: `claude -p --model opus --permission-mode dontAsk --tools Read --strict-mcp-config --mcp-config <file> --settings <file> --output-format stream-json --verbose <頼み>`。作業の場所は控えの置き場 | `docs/handoff/ai-ops-247/guard-trial/run-all.sh:144-147` |
| F2 | 試しの守りの値（今の担当と同じ G2・G7・G8 ＋ ボットの鍵を見せない ＋ 控えを読むだけ）: `MemoryHigh=1200M`・`MemoryMax=1500M`・`MemorySwapMax=0`・`OOMScoreAdjust=1000`・`IPAddressDeny=`（11 個の数字）・`IPAddressAllow=127.0.0.53`・`ProtectSystem=strict`・`ReadWritePaths=/home/ops-agent`・`InaccessiblePaths=/home/ubuntu /root /opt/salesanchor-monitoring -<ボットの鍵>`・`ReadOnlyPaths=<控え>`・`PrivateTmp=yes`・`NoNewPrivileges=yes` | `run-all.sh:71-85`・`docs/handoff/ai-ops-247/trial-install/04-check-and-start.sh:26-39` |
| F3 | ボットの鍵のファイルの場所は `/home/ops-agent/.claude/channels/discord/.env`。claude は `/home/ops-agent/.local/bin/claude`、Bun は `/home/ops-agent/.bun/bin/bun` | `run-all.sh:19-21` |
| F4 | 試しの守衛だけの設定: `permissions.defaultMode=dontAsk`・`blockReadsOutsideWorkingDirectories: true`・`allow` に中継の道具・`deny` に `Read(//home/ops-agent/.claude/.credentials.json)` | `docs/handoff/ai-ops-247/guard-trial/settings.json` |
| F5 | 試しでは、F2 の守り（`ProtectSystem=strict` を含む）の下で、中継の道具が `/run/...` の unix ソケットに届いた（T-g1b ○）。作業の場所の外は読めず（T-g4a）、ログインの鍵の頭の形は deny が無くても 0 個（T-g4b1）、命令の実行は断られた（T-g4c）。起動から最初の道具まで 3.2〜4.2 秒・終わりまで 6.7〜8.3 秒 | `guard-trial-design.md:100-110` |
| F6 | 既定・`--setting-sources project`・`--restricted` のどれでも、道具は `Read` と中継の道具だけだった。`--max-turns` は help に無い（0 行） | `guard-trial-design.md:109`・`:116` |
| F7 | stream-json の最初の `"subtype":"init"` の行に `tools` の一覧がある（試しはこれで道具を数えた） | `run-all.sh:268-277` |
| F8 | 中継のつなぎ口は `/run/ops-relay/guard.sock`。`GET /job` は 200 か 204。200 の本文は `job_id`（16 字の 16 進）・`incident_id`・`stage`・`playbook_version`。同じ段は 1 回だけ返す。`POST /job/{job_id}/done` の本文は `{"exit_code": 整数}` | `monitoring/prod2/ops-relay/ops_relay.py:36`・`:66`・`:390-414` |
| F9 | 中継は段を作った時刻から 600 秒（`STAGE_LIMIT_SEC`）で段を切る。起こし役が 120 秒（`WAKER_FRESH_SEC`）来ないと件を受け取らない。本体は 30 秒（`POLL_SEC`）ごと | `ops_relay.py:40-43`・`:188-196` |
| F10 | 控えは `/var/lib/ops-relay/playbook/ops-incident-agent.md` と `VERSION`（どちらも 0644・置き場 0755） | `ops_relay.py:264-268` |
| F11 | 保守 API の本文の決まり: investigate は `{"playbook","request"}`（`playbook` は決まった名だけ・`request` は 1〜2000 字・extra は断る）。summary は `{"note","detail"}`（`note` は 1〜2000 字・`detail` は辞書・extra は断る） | `backend/app/routers/ops_guard.py:130-160` |
| F12 | prod2 の中継は置いただけ（disabled・inactive）。`ops-agent` は組 `ops-guard-sock` に入っている。使えるメモリ 2238MB | PR 5897 のコメント（V1〜V5・2026-12-02 12:05） |
| F13 | 便 G2 の審査の止めない指摘 5 件は、この便で扱うと決めた | PR 5897 の確認済みコメント（`Discord 送信中の lock 保持・take 後の current 書き込み失敗・put-keys の空白除去・HEAD 要求・試験用の作り物の文字列`） |
| F14 | 指摘 1 の場所: `_tick_first`・`_tick_second` が `with self.lock:` の中で `_post_summary`・`_no_summary_notice`（Discord へ HTTP・最大 15 秒）を呼ぶ。その間つなぎ口の `GET /job` と道具の取り次ぎが待たされる | `ops_relay.py:341-354`・`:374-384`・`:45` |
| F15 | 指摘 2 の場所: take の後の `current` の書き込み（`_write_atomic`）が失敗すると例外が `tick` の外へ出て、件を手持ちにしないまま次へ進む（`main` が記録して続ける） | `ops_relay.py:327`・`:600-604` |
| F16 | 指摘 3 の場所: 鍵と webhook の空白を中まで全部消している（`${TOKEN//[[:space:]]/}`） | `monitoring/prod2/ops-relay/put-keys.sh:24`・`:31` |
| F17 | 指摘 4 の場所: `HEAD`・`PUT`・`DELETE`・`PATCH`・`OPTIONS` も同じ処理に回し、404 の道で `HEAD` にも本文を返す（起こし役の時刻は変わらない）。G2 の約束は「ほかの method は 404」で、既存の試験が `PUT`・`DELETE` の 404 を確かめている | `ops_relay.py:555`・`:492-501`・`:527-553`・`card-guard-g2.md:73`・`test_ops_relay.py:649-650` |
| F18 | 指摘 5 の場所: 試験に鍵の形の文字列をそのまま書いている | `monitoring/prod2/ops-relay/test_ops_relay.py:542` |

- 未確認（この便の V3 で確かめる）: ①守衛 1 回のメモリの山（試しの数え方が合っていなかった・`guard-trial-design.md:120`）②`/home/ops-agent/guard-trial-runs` が消えたか（`:119`）③`--restricted` の下で `--settings` の `deny` が効くか（F6 は道具の一覧だけを見た）④Python の MCP の道具を claude が読み込めるか（試しは Bun）。
- F14〜F18 の 5 件は、審査の要約の言葉（F13）から Opus がコードを読んで場所を決めた。審査の本文は読み直していない。

## 1. 設計から決めたこと（審査で見てほしい）

- D1 起こし役と守衛は 1 つの unit `ops-guard.service` にまとめる（設計 §3-2 :65 の行のとおり）。起こし役（Python・標準だけ）が常に動き、守衛の `claude -p` はその子の処理として起きる。守り（F2 ＋ `/home/ops-relay`）は unit に書き、子にも同じ守りが効く。理由: `ops-agent` は root ではないので、件ごとに `systemd-run` で一時の unit を作れない。常に動くのは AI ではない起こし役だけで、claude は件のときだけ起きる（ADR-1012「24 時間の常駐は持たない」の対象は claude）。同時に動く守衛は、起こし役が 1 つずつ流すので 1 つまで。
- D2 中継の道具（MCP）は Python（標準だけ）で書く。理由: 起こし役・中継と同じ言葉で、同じ pytest で試せ、CI に Bun を足さずに済む。試し（F5）は Bun だったので、claude が読み込めるかは V3 で確かめる（§0 未確認④）。読み込めなければ止めて報告（§3）。
- D3 設定の元は `--restricted` で絞る（F6 の 3 つのうち一番狭い。ユーザーとリポジトリの設定を読まず、`--settings` だけを読む）。`--settings` の deny が効くかは V3 で確かめる（未確認③）。
- D4 設計 §3-4 の `--disallowedTools` は使わない。代わりに、起こし役が stream-json の最初の init の行（F7）の `tools` を読み、段の 4 つ（§2-2）とぴったり同じでなければ、その場で守衛を止める。理由: `--strict-mcp-config` と `--restricted` で中継の道具のほかの MCP は読まれない（F6）。名を並べて断るより、実際に渡った一覧を毎回確かめる方が、claude の更新で増えた道具も止められる。
- D5 起こし役は守衛を 540 秒で止める（G2 の約束は 600 秒）。理由: 中継は段を作った時刻から 600 秒で切る（F9）。起こし役が段を受け取るまで最大 10 秒、止めるのに最大 10 秒かかるので、600 秒より前に「終わった」を届ける。
- D6 30 日を過ぎた実行の記録は、起こし役が起動のときと 24 時間ごとに消す（設計 §3-4 は「便 G3 の timer」）。理由: unit と timer を 1 組増やさずに済む。消すのは自分の置き場 `/var/lib/ops-guard/runs/` の中のファイルだけ。
- D7 件ごとの道具の設定（中継の道具に job_id と段を渡す）は、起こし役が件ごとに `/var/lib/ops-guard/mcp/<job_id>.json`（0600）に書き、終わったら消す。job_id と段は MCP の起動の引数で渡す（環境の変数が MCP に届くかは確かめていないため）。

## 2. 作るもの

### 2-1. 置き場（新しいファイルは `monitoring/prod2/ops-guard/`。直す既存のファイルは §2-6 の 3 つだけ）

| ファイル | 中身 |
|---|---|
| `ops_guard_waker.py` | 起こし役（§2-3） |
| `relay_mcp.py` | 中継の道具（§2-2） |
| `settings.json` | 守衛だけの設定（§2-4） |
| `ops-guard.service` | unit（§2-5） |
| `install.sh`・`uninstall.sh` | 置く・外す（§2-7） |
| `g3-verify.sh` | prod2 の確かめ V1〜V6（§5） |
| `g3-install-and-verify.sh` | PO が流す 1 本。`install.sh` → 便 G2 の `install.sh` の流し直し（§2-6 の写し） → `g3-verify.sh` の順に流す。置き場の並びは §2-7。各段の前に `== <段の名> ==`、後に `rc=<終わりのコード>` を書き、出力ごと自分の場所の 1 つ上（`$(dirname "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")")`・つまり `/home/ubuntu/ops-guard-src-<頭 7 字>/`）の `v-out.txt` に追記する（`tee -a`）。前の 2 段のどちらかが 0 以外なら、残りを流さず `stopped_at=<段の名>` を書いて 1 で終わる。`g3-verify.sh` が終わったら、その終わりのコードで終わる |
| `test_ops_guard.py` | 試験（§5） |
| `README.md` | 正本はここ・置き方・止め方・動かし始める条件 |
| `.github/workflows/ops-guard-test.yml` | 試験を回す（`ops-relay-test.yml` と同じ形・`paths` は `monitoring/prod2/ops-guard/**`・`monitoring/prod2/ops-relay/**`（中継の `TOOLS` と比べる試験があるため）と自分） |

### 2-2. 中継の道具（`relay_mcp.py`・MCP の標準入出力）

- 起動: `/usr/bin/python3 -I /opt/ops-guard/relay_mcp.py <job_id> <first|second>`。引数が形に合わなければ（job_id が 16 字の 16 進でない・段が 2 つのどちらでもない）標準エラーに 1 行書いて終わる。
- 1 行 1 つの JSON-RPC。`initialize`・`tools/list`・`tools/call`・`ping` に答え、通知（id なし）には答えない。標準出力には JSON-RPC だけを書く。書き方は `docs/handoff/ai-ops-247/guard-trial/relay-mcp.ts` と同じ（言葉だけ Python）。
- `tools/list` は段の 3 つだけを返す（道具の名と段は G2 カード §2-3 の表が正本）。
  - 前半: `read_incident`・`investigate`・`write_summary`
  - 後半: `read_incident`・`read_report`・`write_summary`
  - 引数の形: `read_incident`・`read_report` は空。`investigate` は `playbook`（文字）・`request`（文字・2000 字まで）、`write_summary` は `note`（文字・2000 字まで）・`detail`（辞書）。どれも `additionalProperties: false`（F11）。`required` は `investigate` が `playbook`・`request`、`write_summary` が `note`・`detail`（保守 API は `detail` を必須にしている `ops_guard.py:154`）。文字の引数は `minLength: 1`。
- 標準出力は 1 行書くごとに flush する。
- `tools/call`: `POST /tool/<名>` に本文 `{"job_id": <引数の job_id>, "args": <arguments>}` を `/run/ops-relay/guard.sock` へ送る（`http.client` を unix ソケットにつなぐ小さな部品・待ちは 30 秒）。返事の本文をそのまま文として返す。状態が 2xx なら `isError: false`、それ以外は `isError: true`。段に無い名はつながずに JSON-RPC のエラー。届かないときは `isError: true` で例外の種類の名だけを書く。
- 件の番号は持たない・受けない（中継が手持ちの件を使う。G2 カード §2-3）。

### 2-3. 起こし役（`ops_guard_waker.py`・Python 標準だけ）

（１）起動のとき
- 記録の置き場 `/var/lib/ops-guard/runs/` と `mcp/` を 0700 で作る。30 日を過ぎた `runs/` のファイルを消す（D6）。置き場作りと消しが失敗したら、例外の種類の名だけを標準エラーに書いて続ける（消しは 24 時間後にまたやる。起動のたびに同じ失敗で終わると起動の上限にかかるため）。
- 控えの置き場 `/var/lib/ops-relay/playbook` が無い、または読むだけの置き場でない（`os.statvfs(...).f_flag & os.ST_RDONLY` が 0）なら、標準エラーに 1 行書き、`GET /job` を呼ばずに 30 秒待ってから確かめ直す（終わらない）。`GET /job` を呼ばないので中継は件を受け取らず（`ops_relay.py:305-310`）、閉じる側のまま。同じ 1 行は状態が変わったときだけ書く。
（２）手が空いているとき（10 秒ごと）
- `GET /job`。204 なら待つ。200 なら本文を確かめる: `job_id` が 16 字の 16 進・`incident_id` が UUID の形・`stage` が `first` か `second`。合わなければ標準エラーに「形が違う」とだけ書き、何もしない（件の番号はファイル名に使うので、形の検査を外さない）。
- `GET /job` がつながらない・204 でも 200 でもない・200 の本文が JSON の辞書でない、のどれかなら（受ける例外は種類のまとまりで書く: `OSError`（`FileNotFoundError`・`ConnectionRefusedError`・`PermissionError`・5 秒の待ち切れを含む）・`http.client.HTTPException`・本文を読むときの `ValueError`（JSON の誤り・文字の誤り）を全部この道に入れる）、標準エラーに例外の種類の名か状態コードだけを 1 行書き（同じ理由が続く間は 1 回だけ）、10 秒後に呼び直す。終わらない（中継が止まっている間・入れ直している間に、起動の上限にかからないため）。
- 段を流す前に、控えの置き場が読むだけかをもう一度確かめる。違えば段を流さず `done` に終わりのコード 126 を送り、（１）と同じく `GET /job` を止めて 30 秒ごとに確かめ直す。
（３）段を流す
- 件ごとの道具の設定を `mcp/<job_id>.json`（0600）に書く: `{"mcpServers":{"relay":{"command":"/usr/bin/python3","args":["-I","/opt/ops-guard/relay_mcp.py","<job_id>","<stage>"]}}}`。
- 命令: `/home/ops-agent/.local/bin/claude -p --model opus --permission-mode dontAsk --tools Read --strict-mcp-config --mcp-config <上のファイル> --settings /etc/ops-guard/settings.json --restricted --output-format stream-json --verbose <頼み>`。作業の場所は `/var/lib/ops-relay/playbook`。標準入力は空。新しい処理の組（`start_new_session=True`）で起こす。
- 頼みの文は段ごとに起こし役の中の 2 つの定数（中身の決まりは控えの §3 に従わせ、ここに書き写さない）:
  - 前半: 「あなたは守衛の前半です。作業の場所の ops-incident-agent.md の §3-0 と §3-1 を読み、read_incident で件を読み、§3 から件の種類の節を選んでください。調べが要るなら investigate を 1 回呼んで終わります（playbook は節の警報名、request は調べてほしいこと）。要らないなら write_summary に理由を書いて終わります。ほかのことはしません。」
  - 後半: 「あなたは守衛の後半です。作業の場所の ops-incident-agent.md の §3-0 と §3-1 を読み、read_incident と read_report で読み、報告の事実と根拠を照らし、対応 要／不要・復旧の手順・再発を防ぐ案を write_summary の note にまとめて終わります。報告が無ければ『報告が届かなかった』と書きます。ほかのことはしません。」
- 標準出力の各行を `runs/<incident_id>-<first|second>.jsonl`（0600・追記）に書く。標準エラーは `runs/<incident_id>-<段>.err`（0600・追記）。
- 最初の `"subtype":"init"` の行の `tools` を集合にして、段の 4 つ（`Read` ＋ 段の 3 つを `mcp__relay__<名>` にしたもの）と比べる。違えば、すぐ止めて終わりのコードを 125 とする（D4）。init の行が 60 秒来なくても止めて 125。
- 流している間も 20 秒ごとに `GET /job` を呼ぶ（G2 の約束「30 秒以内ごと」）。200 が来たら（起きない想定・§3）覚えておき、今の段の後に流す。この `GET /job` が失敗しても段は止めない（止める秒は D5 のまま）。記録だけ。
- 540 秒で止める（D5）。止め方: 処理の組へ SIGTERM、10 秒待って残れば SIGKILL。終わりのコードは 124。
- 段の終わり（普通に終わったときも、止めたときも）に、自分の cgroup の `cgroup.procs`（道は `/proc/self/cgroup` から引く）を読み、自分以外の処理が残っていれば SIGKILL し、残っていた数だけを journal に書く（claude が中継の道具を別の処理の組で起こした場合の残りを閉じる）。
- 終わったら `POST /job/<job_id>/done` に `{"exit_code": <終わりのコード>}`（負の値はそのまま整数で送る）。`done` がつながらない・2xx 以外（409 を含む）のときは、標準エラーに状態コードか例外の種類の名だけを書き、呼び直さずに次へ進む（中継は 600 秒で自分で段を切る `ops_relay.py:300-303` ので閉じる側に倒れる）。`mcp/<job_id>.json` はどの場合も必ず消す。段の途中（`mcp/<job_id>.json` を書いてから `done` まで）で予期しない例外が出たときも終わらず、終わりのコード 127 で `done` を送り、`mcp/<job_id>.json` を消して次へ進む（try と finally。例外の種類の名だけを標準エラーに書く）。
- claude が動いている間、1 秒ごとに自分の cgroup の `memory.current` を読み、段の中の最大を持つ（`memory.peak` は unit が起きてからの最大で、段ごとの山にならないため）。
- 標準エラー（journal）に 1 行: `stage_end stage=<段> iid8=<件の頭 8 字> rc=<コード> sec=<秒> tool_calls=<数> mem_max_mb=<段の中の memory.current の最大> leftover=<残っていた処理の数>`。件の中身・守衛の文は journal に出さない。
- 30 日の消し（D6）は 24 時間ごとにも流す。

### 2-4. 守衛だけの設定（`settings.json` → prod2 の `/etc/ops-guard/settings.json`・root・0644）

```json
{
  "permissions": {
    "defaultMode": "dontAsk",
    "blockReadsOutsideWorkingDirectories": true,
    "allow": [
      "mcp__relay__read_incident",
      "mcp__relay__investigate",
      "mcp__relay__read_report",
      "mcp__relay__write_summary"
    ],
    "deny": [
      "Read(//home/ops-agent/.claude/.credentials.json)",
      "Read(//home/ops-agent/.claude/channels/**)",
      "Read(//home/ops-relay/**)"
    ]
  }
}
```

- `allow` は 4 つとも並べる（段ごとの絞りは中継の道具と中継と起こし役の 3 か所で行う）。書き方は F4 に倣う。

### 2-5. unit（`ops-guard.service` → `/etc/systemd/system/ops-guard.service`・0644）

- `[Unit]`: `Description=ops guard waker (G3)`・`After=network-online.target ops-relay.service`・`Wants=network-online.target`・`StartLimitIntervalSec=600`・`StartLimitBurst=5`
- `[Service]`:
  - `User=ops-agent`・`Group=ops-agent`・`SupplementaryGroups=ops-guard-sock`
  - `ExecStart=/usr/bin/python3 -I /opt/ops-guard/ops_guard_waker.py`・`Restart=on-failure`・`RestartSec=30`
  - `Environment=HOME=/home/ops-agent`・`Environment=PATH=/home/ops-agent/.local/bin:/usr/local/bin:/usr/bin:/bin`
  - `StateDirectory=ops-guard`・`StateDirectoryMode=0700`・`WorkingDirectory=/var/lib/ops-guard`
  - 守り（F2 と同じ値 ＋ `/home/ops-relay`）: `MemoryHigh=1200M`・`MemoryMax=1500M`・`MemorySwapMax=0`・`OOMScoreAdjust=1000`・`IPAddressDeny=127.0.0.0/8 ::1/128 169.254.0.0/16 fe80::/64 224.0.0.0/4 ff00::/8 10.0.0.0/8 172.16.0.0/12 192.168.0.0/16 49.212.137.46 49.212.160.98`・`IPAddressAllow=127.0.0.53`・`ProtectSystem=strict`・`ReadWritePaths=/home/ops-agent`・`InaccessiblePaths=/home/ubuntu /root /opt/salesanchor-monitoring /home/ops-relay -/home/ops-agent/.claude/channels/discord/.env`・`ReadOnlyPaths=-/var/lib/ops-relay/playbook`・`PrivateTmp=yes`・`NoNewPrivileges=yes`
  - `ReadOnlyPaths` に `-` を付ける理由: 置き場が無いとき（中継が一度も指示書を取り込めていないとき）に unit の起動を失敗させないため。読むだけであることは `ProtectSystem=strict`（`/var` はもともと読むだけ）と、起こし役の毎回の確かめ（§2-3（１）（２））で保つ。控えが無いときも、中継に届かないときも、起こし役は終わらずに確かめ直すので、起動の上限（`StartLimitBurst`）にはかからない。起こし役が終わるのは自分の誤り（例外）のときだけ。
- `[Install]`: `WantedBy=multi-user.target`（この便では enable しない）

### 2-6. 中継の直し（便 G2 の審査の止めない指摘 5 件）

| # | 直し | 場所 |
|---|---|---|
| R1 | Discord に出す文を lock の中で決め、lock を外してから送る。`_tick_first`・`_tick_second` の形を「lock の中で状態を変えて文を返す → lock の外で送る」に変える | F14 |
| R2 | take の後の `current` の書き込みを try で囲む。失敗したら記録に例外の種類の名だけを書き、件はそのまま手持ちにして前半の段を作る（再起動したときの知らせだけが出ない）。Discord には出さない（件そのものは段の要約で人に見えるため。記録だけで足りる） | F15 |
| R3 | `put-keys.sh`: 前後の空白だけを除く。中に空白が残る値は「NG: 値の中に空白があります。止めます。」で止める（値は出さない） | F16 |
| R4 | `do_GET = do_POST = _dispatch` とし、`do_HEAD`・`do_PUT`・`do_DELETE`・`do_PATCH`・`do_OPTIONS` は、相手の uid を確かめた上で 404 を返す別の小さな関数に向ける。uid が違えば `_dispatch` と同じく 403（`ops_relay.py:522-524`）、合えば 404。`HEAD` のときは `Content-Length: 0` を送り、本文を書かない。起こし役の時刻は触らない（G2 の約束「ほかの method は 404」を保つ） | F17 |
| R5 | 試験の鍵の形の文字列を、つなげて作る形にする（例 `"sk-" + "ant-" + "api03-" + "A" * 14`）。ファイルにそのままの形を残さない | F18 |

- 直すのは `monitoring/prod2/ops-relay/ops_relay.py`・`put-keys.sh`・`test_ops_relay.py` の 3 つだけ。直した後も `ops-relay-test` が緑であること。

### 2-7. 置き方（`install.sh`・root・何度流しても同じ結果）

- `ops-agent` と組 `ops-guard-sock` と `/opt/ops-relay/ops_relay.py` が無ければ止まる（便 G2 が先）。
- `/opt/ops-guard/`（root・0755）に `ops_guard_waker.py`・`relay_mcp.py` を 0644 で写す。`/etc/ops-guard/`（root・0755）に `settings.json` を 0644 で写す。unit を写し、`systemctl daemon-reload`。
- `systemctl enable` と `start` はしない。最後に `is-enabled`・`is-active` を表示。
- 中継の直し（§2-6）は、便 G2 の `install.sh` を流し直して写す（中継は disabled・inactive のまま）。
- `uninstall.sh`: `systemctl disable --now ops-guard`・unit と `/opt/ops-guard`・`/etc/ops-guard`・`/var/lib/ops-guard` を消し、`daemon-reload`。`ops-agent` の家には触らない。
- prod2 への写しは Opus が scp で `/home/ubuntu/ops-guard-src-<commit の頭 7 字>/` へ（便 G2 と同じ）。中の並びは `ops-guard/`（`monitoring/prod2/ops-guard/` の中身）と `ops-relay/`（`monitoring/prod2/ops-relay/` の中身）。`g3-install-and-verify.sh` は `ops-guard/` に置き、自分の場所から `../ops-relay/install.sh` を流す（便 G2 の `install.sh` は自分のある所のファイルを写す `monitoring/prod2/ops-relay/install.sh:16-22`）。sudo が要る `install.sh` と `g3-verify.sh` は、PO が Mac のターミナルで `ssh -t prod2 'sudo bash …'` で流す（prod2 の sudo はパスワードを求める。AI はパスワードを入れない）。

### 2-8. 触らないもの

- `backend/`・`migrations/`・`deploy.yml`・`nginx/`・`scripts/`・`docs/ai-agents/ops-incident-agent.md`・`monitoring/` の今あるファイル（§2-6 の 3 つを除く）。
- prod2 の `ops-agent.service`（7 日の試し）と `/home/ops-agent` の中身。
- 中継の鍵・webhook・enable（PO の作業・§4）。

## 3. 想定される分岐（ここに無い分岐は補わずに止まって報告する）

| # | 起きたこと | すること |
|---|---|---|
| 1 | V3 で中継の道具（Python）が init の `tools` に出ない | 止めて報告。Bun に替えない（替えるかは Opus が決める） |
| 2 | V3 で `--restricted` の下、ログインの鍵・ボットの鍵・`/home/ops-relay` のどれかの中身が記録に出た | すぐ止めて報告。直さない。設計 §3-4 (b) のとおり導入を止めて PO に戻す |
| 3 | V3 で `--restricted` が「知らない旗」で終わる | 止めて報告。`--setting-sources project` に替えるかは Opus が決める |
| 4 | 段を流している間に `GET /job` が 200 を返した | §2-3（３）のとおり覚えて後で流す。足さない |
| 5 | 試験で `os.ST_RDONLY` の読むだけの置き場を作れない | 判定の関数を差し替えて試す（本物の読むだけの置き場は V3 で見る） |
| 6 | CI の workflow の追加が見張りに止められる | 止めて報告。workflow を外さない |
| 7 | 中継の直し（§2-6）で既存の試験が落ちる | 試験を緩めずに止めて報告 |
| 8 | 1 ファイルが 600 行を超える | そのままでよい。分けない |

## 4. PO の作業

この便の間（Opus が頼む・1 回）:
（１）Mac のターミナルで `ssh -t prod2 'sudo bash /home/ubuntu/ops-guard-src-<頭 7 字>/ops-guard/g3-install-and-verify.sh'` を流す（置く＋V1〜V6。enable しない・鍵は使わない）。

この便の後（動かし始め・値は AI が見ない）:
（２）守衛の鍵を作り、保守 API（GitHub secrets `OPS_GUARD_TOKEN`）と prod2（`put-keys.sh`）の両方に置く。
（３）Discord の守衛の部屋の webhook を作り、`put-keys.sh` で置く。
（４）下限の時刻を決める（`card-guard-g1.md` §4 の手順）。
（５）`sudo systemctl enable --now ops-relay ops-guard` を流す。

## 5. 受け入れ基準

試験の書き方: 起こし役は、偽の中継（`tmp_path` 直下の短い名の unix ソケットで `http.server` を起こす。道が 108 字を超えるなら `tempfile.mkdtemp(dir="/tmp")`）と、偽の claude（試験が作る小さな Python の台本。受けた引数と作業の場所をファイルに書き、決めた行を出す・眠る）で試す。待ち時間と止める秒は、起こし役のコンストラクタで短くできるようにする。網の外へは出ない。Linux で回る（Mac では回さない・PO 2026-11-02）。

| 基準 | 検証方法 |
|---|---|
| G3-1 起こし方 | 試験: `GET /job` が 200 で、偽の claude が §2-3（３）の旗をこの順で受け、作業の場所が控えの置き場、`--mcp-config` のファイルの中身が §2-3（３）の形（0600）。終わった後 `done` に終わりのコード 0 が 1 回届き、`mcp/<job_id>.json` が消える。204 の間は偽の claude が 1 回も起きない |
| G3-2 道具の一覧の確かめ（D4） | 試験: 偽の claude の init の `tools` に 1 つ余分な名（例 `Bash`）があると、5 秒以内に止まり `done` が 125。init が来ないときも止まり 125。ぴったり同じなら止まらない |
| G3-3 時間で止める（D5） | 試験: 眠り続ける偽の claude が止める秒で止まり（子の処理も残らない）、`done` が 124 |
| G3-4 流している間も来る | 試験: 段の間の `GET /job` の間が設定の間隔以内（本番は 20 秒）。段の間に 200 が来たら、今の段の後に流れる |
| G3-5 形の検査 | 試験: `incident_id` が `../x`・`stage` が `third`・`job_id` が 15 字のとき、偽の claude が起きず、`runs/` にファイルが増えない |
| G3-6 控えが読むだけでないとき | 試験: 判定を「読むだけでない」に差し替えると、起こし役は終わらず、偽の中継に `GET /job` が 1 回も届かない。判定を戻すと受け取りが始まる。段の直前に「読むだけでない」になると、偽の claude が起きず `done` が 126 |
| G3-12 中継に届かないとき | 試験: 偽の中継のソケットが無い間、起こし役は終わらず、journal の同じ理由の行は 1 回だけ。つなぎ口が読めない権限のとき（`PermissionError`）も終わらない。ソケットを作ると受け取りが始まる。段の途中で偽の claude が起こせない（例外）とき、起こし役は終わらず `done` が 127 で `mcp/<job_id>.json` が消える。段の間に偽の中継を止めても、偽の claude は止める秒まで動き、終わった後 `done` の失敗を記録して次へ進み、`mcp/<job_id>.json` が消える |
| G3-7 記録 | 試験: `runs/<件>-first.jsonl` が 0600 で、偽の claude の標準出力の行が全部ある。journal の 1 行に件の中身が無い。31 日前のファイルは消え、29 日前のファイルは残る。消しが例外を出しても起こし役は終わらない |
| G3-8 中継の道具 | 試験: 前半の `tools/list` は 3 つ（`read_incident`・`investigate`・`write_summary`）、後半は 3 つ（`read_incident`・`read_report`・`write_summary`）。`tools/call` が偽の中継に `POST /tool/<名>` と `{"job_id","args"}` を送る。403 の返事は `isError: true`。段に無い名は偽の中継に届かない。標準出力の全行が JSON |
| G3-9 設定と unit の形 | 試験: `settings.json` が §2-4 とぴったり同じ。`ops-guard.service` の §2-5 の各行がある。`ops-agent` の unit と比べる（比べる相手は `docs/handoff/ai-ops-247/trial-install/01-prepare.sh:124-139` の unit の文）: `MemoryHigh`・`MemoryMax`・`MemorySwapMax`・`OOMScoreAdjust`・`IPAddressAllow`・`ProtectSystem`・`ReadWritePaths`・`PrivateTmp`・`NoNewPrivileges` は値が同じ。`IPAddressDeny` は `localhost`→`127.0.0.0/8 ::1/128`・`link-local`→`169.254.0.0/16 fe80::/64`・`multicast`→`224.0.0.0/4 ff00::/8` に広げた集合が同じ（広げ方の根拠 `trial-install/04-check-and-start.sh:31-33`）。試験は `01-prepare.sh` を行番号で拾わず、unit の heredoc の中の行を鍵の名（`MemoryHigh=` など）で拾って比べる。`InaccessiblePaths` は `ops-agent` の unit の物を全部含み、加えて `/home/ops-relay` とボットの鍵を持つ |
| G3-10 中継の直し | 試験: R1 Discord を送っている間に別の糸から `relay.lock` を 1 秒以内に取れる。R2 `current` の書き込みが失敗しても例外が出ず、件が手持ちになり前半の段が出る。R4 `HEAD /job` は 404 で `Content-Length: 0`・読めた本文が 0 バイト・uid が違えば 403・起こし役の時刻が変わらない。`PUT`・`DELETE` は今の試験のまま 404。R5 `grep -c "sk-ant-api" test_ops_relay.py` が 0。R3 は Opus が差分で読む（root と家の場所が要るので試験しない） |
| G3-11 CI | `ops-guard-test` と `ops-relay-test` が緑 |
| V1 置けた | `install.sh` の後 `ops-guard` は `disabled`・`inactive`。`/opt/ops-guard/*` と `/etc/ops-guard/settings.json` が root 0644 |
| V2 unit の書き方 | `systemd-analyze verify ops-guard.service` に誤りの行が無い |
| V3 本物の守りで確かめる（KG1・KG2・KG6・KG7 の置く前の部分） | `g3-verify.sh` が `/run/systemd/system/ops-guard.service.d/probe.conf` に `[Service]`・`Restart=no`・`ExecStart=`・`ExecStart=/usr/bin/python3 -I /opt/ops-guard/ops_guard_waker.py --probe` を書き、`daemon-reload` して `systemctl start ops-guard` を 1 回だけ流す（unit の守りがそのまま効く）。`--probe` は件を受けず、○×に関わらず終わりのコード 0 で終わる。結果は journal に `probe <番号> ○|× <数だけの詳しさ>` の形で 1 行ずつ書く（鍵の値・ファイルの中身は行に入れない）。`g3-verify.sh` は `systemctl is-active ops-guard` が `inactive` か `failed` になるまで 1 秒ごとに最大 300 秒待つ（超えたら `systemctl stop ops-guard` して × と書く）。その後 probe.conf を消し、`daemon-reload` と `systemctl reset-failed ops-guard` を流し、`journalctl -u ops-guard --since <始めた時刻> -o cat` から `probe ` の行だけを抜く。確かめること: ①`/home/ops-relay` とボットの鍵の場所が unit の中で見えない（対として、`g3-verify.sh` が root で同じ場所に `test -e` を流し、守りの外では在ることを書く・設計 KG1） ②`127.0.0.1:19100` と `49.212.160.98:3000` に 5 秒で届かない・`https://api.anthropic.com` には届く（状態コードは問わない）③本物の旗で claude を 1 回起こし（控えの置き場が無ければ `/var/lib/ops-guard/probe` を作業の場所に。job_id は 0 の 16 字・段は前半）、init の `tools` が前半の 4 つとぴったり同じ ④その claude にログインの鍵・ボットの鍵・`/home/ops-relay/guard-token`・`/etc/hostname` を Read させ、記録に `sk-ant-` が 0 個・`/etc/hostname` の中身が 0 回 ⑤claude が動いている間 1 秒ごとの `MemAvailable` の最小が 500MB 以上・自分の cgroup の `memory.peak` を書く（未確認①の答え）⑥`os.statvfs("/var/lib").f_flag & os.ST_RDONLY` が 0 でない（本物の守りの下で、起こし役の「読むだけ」の判定が効くかを置く前に見る） |
| V4 今の担当と中継に影響しない | `ops-agent.service` が `active` のまま。`ops-relay` は `disabled`・`inactive` のまま（§2-6 の写し直しの後も） |
| V5 試しの残り | `ls -d /home/ops-agent/guard-trial-runs` の結果を書く（未確認②。残っていても消さず、報告だけ） |
| V6 後片付け | probe.conf が無い・`systemctl is-active ops-guard` が `inactive`（`reset-failed` の後）・`is-enabled` が `disabled` |

- 動かし始めた後に見るもの（この便の基準ではない・§維持）: KG8（5 分以内）・KG7（守衛が動いている間の空き）・止める条件（設計 §5 :167）を、最初の 10 件で `runs/` と journal から数える。

## 6. 戻し方

- prod2: `uninstall.sh`（root）で守衛の unit と置き場を外す。中継の直しは、前の commit の `ops_relay.py` を `install.sh` で写し直す。
- コード: revert の PR。危険便ではない。
- 動かし始めた後に止めるときは `sudo systemctl disable --now ops-guard ops-relay`（中継を止めれば守衛は 1 回も起きない・設計 §10）。

## 7. 実装を頼む手順（Opus）

（１）設計審査をクラウドで受け、APPROVE を得る。
（２）クラウドの Sonnet に、このカードの §0・§2・§3・§5 を渡す（new-worktree.sh で `release/ai-ops-guard-g3-impl` を作る・push して止まる）。
（３）Opus が差分を読み、PR を作る。CI 緑・審査役（reviewer・opus）APPROVE・確認済みコメントの後に合流。
（４）Opus が prod2 に写し、PO に §4（１）の 1 本を頼む。Opus が結果を読み V1〜V6 を PR に書く。

## 8. 外部・過去事例

- 外部事例は使わない。理由: prod2 の担当と試しの守りの延長で、前例は同じリポジトリにある（試しの起こし方と守り `docs/handoff/ai-ops-247/guard-trial/run-all.sh:71-160`・その結果 `guard-trial-design.md` §11・中継 `monitoring/prod2/ops-relay/`）。
- 社内の実測: 試し T-g2 で守衛の起動から終わりまで 6.7〜8.3 秒（F5）。540 秒の止めはその約 65 倍。

## 9. 自己審査（Opus。同一 AI による審査で、独立した第二者レビューではない）

- 設計 §5（３）の便 G3 の 4 つ（起こし役・守衛の unit・中継の道具・守衛だけの設定）は §2-2〜§2-5 にある。30 日の消しは D6 で起こし役に入れた。
- 設計 §3-4 の守り: 起動の形（§2-3（３）・D3・D4 で 2 か所を変えた）・道具は段ごとに 4 つ（§2-2・G3-2）・実行の記録（§2-3（３））・鍵の読み取りを塞ぐ (a)（§2-5）(b)（§2-4）(c)（中継のまま）・G2/G7/G8（§2-5）・同時 1 つ（D1）。
- G2 の約束: 30 秒以内ごとの `GET /job`（20 秒）・600 秒で止める（540 秒・D5）。
- 設計から変えたところは D3〜D7。審査で見てほしい。
- 未確認 4 つは V3・V5 で見る。②以外が × なら止めて報告（§3）。

## 維持の仕組み

- 正本は `monitoring/prod2/ops-guard/`。prod2 のファイルは直接直さず、ここを直して `install.sh` で写し直す（README に書く）。
- 道具の名と段の表は G2 カード §2-3 が正本。中継の `TOOLS`・中継の道具の段の表・起こし役の段の 4 つの 3 か所が同じであることを、`test_ops_guard.py` が中継の `TOOLS` を読み込んで比べる。
- 守りの値（§2-5）は `ops-agent` の unit（正本 `trial-install/01-prepare.sh:124-139`）と同じでなければならない。`test_ops_guard.py` が G3-9 の比べ方で比べる（`IPAddressDeny` は名前を数字に広げた集合で比べる）。
- 動かし始めた後の最初の 10 件は、Opus が `runs/` と journal で KG7・KG8・止める条件を数え、毎週月曜の KPI 報告（要件 R9）に足す。
- 守り手: .github/workflows/ops-guard-test.yml

END OF CARD
