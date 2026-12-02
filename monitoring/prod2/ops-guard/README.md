# ops-guard（守衛の起こし役・prod2）

正本の設計: `docs/handoff/ai-ops-247/card-guard-g3.md`（中継との約束は `card-guard-g2.md` §2-3）。

## 何か

中継（`monitoring/prod2/ops-relay/`）から仕事を受け取り、Opus の守衛（`claude -p`）を前半・後半の 2 段で起こす。
常に動くのは AI ではない起こし役（Python 標準だけ）。claude は件のときだけ起きる。

| ファイル | 中身 |
|---|---|
| `ops_guard_waker.py` | 起こし役（`--probe` は `g3-verify.sh` の V3 用） |
| `relay_mcp.py` | 守衛に渡す中継の道具（MCP・標準入出力） |
| `settings.json` | 守衛だけの設定（`/etc/ops-guard/settings.json`） |
| `ops-guard.service` | unit（守りの値は ops-agent と同じ ＋ `/home/ops-relay` を見せない） |
| `install.sh` / `uninstall.sh` | 置く・外す（enable も start もしない） |
| `g3-verify.sh` / `g3-install-and-verify.sh` | prod2 での確かめ V1〜V6 |
| `test_ops_guard.py` | 試験（偽の中継・偽の claude） |

## 置き方（PO・root）

`ssh -t prod2 'sudo bash /home/ubuntu/ops-guard-src-<頭 7 字>/ops-guard/g3-install-and-verify.sh'`
（置く → 中継を置き直す → V1〜V6。enable しない・鍵は使わない）

## 動かし始める条件（この便の後）

鍵と webhook を置き、下限の時刻を決めてから `sudo systemctl enable --now ops-relay ops-guard`（カード §4）。

## 止め方・戻し方

`sudo systemctl disable --now ops-guard ops-relay`。外すときは `sudo bash uninstall.sh`。

## 試験

`python3 -m pytest monitoring/prod2/ops-guard monitoring/prod2/ops-relay -q`
