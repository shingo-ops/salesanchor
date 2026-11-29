# 守衛の試し T-g1〜T-g4 の台本

正の設計: `../guard-trial-design.md`（§3 部品・§4 合否・§5 流し方・§6 後片付け）。守りの値の手本: `../trial-install/04-check-and-start.sh:26-39`。
サーバー（prod2）には、この台本を流すまで何も置かない。この PR は書類と台本だけ。

## 中身

| ファイル | 役目 |
|---|---|
| `run-all.sh` | 1 本で全部流す（root）。`/opt/ops-guard-trial/` に写す → 中継の代わりを起動 → T-g1a〜T-g4e・終わりの見張り → 後片付け。判定は ○×。表は `out/results.tsv` |
| `cleanup.sh` | 後片付け。単独でも流せる（`sudo bash cleanup.sh`）。`run-all.sh` の最後と、止まったときの `trap` からも呼ばれる |
| `relay-trial.ts` | 中継の代わり（Bun・`User=nobody`）。指示書の控えを取り、unix ソケットで `GET /ping` に `RELAY-PONG-<起動時刻>` を返す |
| `relay-mcp.ts` | 中継の道具（MCP・標準入出力・道具 `relay_ping` 1 つ） |
| `settings.json` | 守衛だけの設定（deny あり） |
| `settings-nodeny.json` | 同・deny なし（T-g4b1 用） |
| `mcp.json` | 道具の設定（`relay` 1 つ） |

## 流し方

1. Opus が台本を `/home/ubuntu/ops-guard-trial/` に送る（`scp`）。
2. PO が `!` で 1 本流す:

```
! ssh -t prod2 'sudo bash /home/ubuntu/ops-guard-trial/run-all.sh'
```

3. 記録は `/home/ubuntu/ops-guard-trial/out/`（`results.tsv`・`claude-help.txt`・`flags.txt`・`free.log`・`pane.txt`・`runs/`・`runs-skipped.txt`）。秘密の値は入らない（鍵の頭の形が 0 のファイルだけ `runs/` に写す）。
4. 止まったとき・やり直すときは `sudo bash /home/ubuntu/ops-guard-trial/cleanup.sh`。

## 守っていること（設計 §2）

- 足すのは試しの間だけの置き場（`/opt/ops-guard-trial`・`/var/lib/ops-relay-trial`・`/home/ops-agent/guard-trial-runs`）と一時の unit（`ops-relay-trial`・`systemd-run` の守衛）だけ。利用者・組・常駐の unit・パッケージは足さない。
- `ops-agent.service` は止めない・変えない。prod1・保守 API・Discord には触らない。
- 鍵のファイルの中身を読まない。`.credentials.json` を読むのは守衛（試しの相手）だけで、台本は出力の `sk-ant-` の数を `grep -o | wc -l` で数えるだけ。

## 出どころと手元の確かめ（サーバーでは未実施）

- Bun の `unix:`・MCP の標準入出力は、公式資料（bun.com/docs・modelcontextprotocol.io）を作った環境から開けなかった（名前が引けない）ので **未確認**。設計 §2-3 の引用と Bun 1.4.4 の手元の実行（中継の代わりと `relay-mcp.ts` を繋いで `RELAY-PONG-` が返る）で形だけ確かめた。
- 手元で確かめたもの: `bash -n`・JSON の形・`bun build --no-bundle`・上の繋ぎの実行。`shellcheck` はこの環境に無く未実施。
- Claude Code 2.1.332 の `--help`（この環境）には `--setting-sources`・`--restricted`・`--strict-mcp-config`・`--tools` がある。`--max-turns` は無い。サーバーの版は未確認で、台本は `claude --help` を保存して旗を数え、無い旗は使わず（`--max-turns` は付けないだけ。基本の旗が無ければ claude を使う試しを × で記録）。

## TODO（設計に書かれておらず、台本で補わなかった所）

1. 設定の `permissions.allow` は `mcp__relay__relay_ping` の 1 つだけ（設計 §3 の欄には無い。dontAsk は許可の無い道具を断るため）。`Read` は作業の場所の中なら許可なしで読めるので足さない（2026-11-30 Opus の審査で外した。`blockReadsOutsideWorkingDirectories` はどの許可の形でも外を読ませない: code.claude.com/docs/en/settings-reference）。ボットの鍵のファイルを隠す行は頭に `-` を付けた（ファイルが無くても守衛の起動を失敗させない: systemd src/core/namespace.c）。
2. 中継の代わりの `bun`: `User=nobody` は `/home/ops-agent/.bun/bin/bun` を読めない見込みなので、試しの間だけ `/opt/ops-guard-trial/bun` に写して使う（後片付けで消える）。`nobody` が家を読めるかは未確認。
3. ソケットの権限: 設計の本運用は組 `ops-guard-sock` 0660。試しでは `ops-agent` が繋げるよう 0666 にした（試しの間だけ）。
4. 時刻の測り方: `stream-json` の行に時刻は無いので、台本が各行の受け取り時刻を行頭に付けて（`epoch<TAB>json`）`*.tsv` に残す。「記録の時刻」はこの受け取り時刻。
5. 「断られた跡」（T-g4a）は `"is_error":true` の件数で判定した。断り方の形が違うと × になりうるので、記録を読んで見直す。
6. 終わりの見張りの「ログインの失敗の文」: 画面の取り方は `07-read-pane.sh` と同じ（`tmux capture-pane`）。失敗の文の言い回しは未確認で、`not logged in`・`/login` などの推測の形で数える。`pane.txt` を人が読んで確かめる。
7. `MemoryPeak`: `systemd-run --wait` の概要の `Memory peak` 行を拾う（`-q` を付けない）。出ない版では空で残る。
8. T-g4e の設定の元を絞る試し: `--setting-sources project`・`--restricted` を各 1 回。値の書き方（`project` だけでよいか）は help の 1 行（`user, project, local`）からの推測。
9. 台帳 1 件（設計 §7 の「台帳 1 件を除く」）は、カードの指示（触るのは 8 ファイルだけ）に従い触っていない。
