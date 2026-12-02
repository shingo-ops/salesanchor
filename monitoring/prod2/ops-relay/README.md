# ops-relay（prod2）

監視のサーバー（prod2）で、保守 API から件を受け取り、守衛（便 G3）を前半・後半の 2 段で起こし、結果を Discord に出す小さなプログラム（AI ではない）。

設計の正本: [`docs/handoff/ai-ops-247/card-guard-g2.md`](../../../docs/handoff/ai-ops-247/card-guard-g2.md)・[`guard-placement-design.md`](../../../docs/handoff/ai-ops-247/guard-placement-design.md) §3

## 状態（便 G2）

**置くだけ。動かさない。** 鍵を置かず、`enable` もしない。守衛（便 G3）がまだ無く、動かすと件が無駄に消費されるため。

## 正本はここ

このディレクトリ（`monitoring/prod2/ops-relay/`）がリポジトリ上の正本。prod2 のファイルは直接直さず、ここを直して `install.sh` で写し直す。

```
scp -r monitoring/prod2/ops-relay ubuntu@49.212.160.98:/tmp/ops-relay-src
ssh ubuntu@49.212.160.98 'sudo bash /tmp/ops-relay-src/install.sh'
```

## 置いた後に見るもの

- `systemctl is-enabled ops-relay` が `disabled`、`systemctl is-active ops-relay` が `inactive`
- `id ops-relay`、`getent group ops-guard-sock` に `ops-agent`
- `/opt/ops-relay/ops_relay.py` が root の 0644
- `systemctl is-active ops-agent.service` が `active` のまま

## 動かし始める条件（便 G3 の後・PO の作業）

1. 守衛の鍵を GitHub secrets `OPS_GUARD_TOKEN` と prod2 の両方に置く（値は AI が見ない）
2. Discord の守衛の部屋の webhook を作る
3. `sudo bash put-keys.sh` を `!` で流し、鍵 2 つを見えない入力で置く（`/home/ops-relay/guard-token`・`discord-webhook`・0600）
4. 下限の時刻を決める（`card-guard-g1.md` §4）
5. 便 G3 が入った後に `sudo systemctl enable --now ops-relay`

## 止め方・外し方

- 止める: `sudo systemctl disable --now ops-relay`
- 外す: `sudo bash uninstall.sh`（unit・`/opt/ops-relay`・`/var/lib/ops-relay`・利用者 `ops-relay`（家と鍵も）・組 `ops-guard-sock` を消し、`ops-agent` を組から外す）

## 試験

```
python3 -m pytest --noconftest -o addopts="" -p no:cacheprovider monitoring/prod2/ops-relay/test_ops_relay.py
```

Linux で回る（`SO_PEERCRED`）。CI は `.github/workflows/ops-relay-test.yml`。

## つなぎ口の約束（便 G3 の起こし役へ）

つなぎ口は `/run/ops-relay/guard.sock`（組 `ops-guard-sock`・0660・`ops-agent` だけ許す）。

| 口 | 中身 |
|---|---|
| `GET /job` | 渡す段があれば 200 `{job_id, incident_id, stage, playbook_version}`、無ければ 204。同じ段は 1 回だけ |
| `POST /job/{job_id}/done` | 本文 `{"exit_code": 整数}`。今の段なら 200、違えば 409 |
| `POST /tool/{name}` | 本文 `{"job_id", "args"}`。道具は `read_incident`・`investigate`（前半）・`read_report`（後半）・`write_summary` |

起こし役は段を流している間も 30 秒以内ごとに `GET /job` を呼ぶこと（直近 120 秒来ないと中継は件を受け取らない）。段は 600 秒で切れる。
