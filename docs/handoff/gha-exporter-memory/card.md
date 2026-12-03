# gha-exporter メモリ上限 128M と GOMEMLIMIT — 実装カード（クラウド Sonnet 向け）

- 設計: docs/handoff/gha-exporter-memory/design.md（§2・§3 が正。食い違えば design.md に従い報告する）
- 現在地: docs/handoff/gha-exporter-memory/recon.md
- PO 実装承認: 2026-12-03「1」（128M と GOMEMLIMIT を入れ、反映は 12/4 の7日目の確認の後）
- 起票: Claude Opus（設計担当）2026-12-03。クラウドの担当は push まで。PR・マージ・prod2 への反映は手元の Opus が行う

読んだ節（docs/handoff/design-partner-card-ops/guards/）: 00-common.md（全命令を cd で始める・1手順1命令・待たない・commit と push の後に実在を確かめる）、03-file.md（書き換えは1か所ずつ・検算は grep）、04-worktree.md（作業場所は new-worktree.sh・push は -u origin HEAD）。scripts/agent-hooks/cloud/rules.md（push 済みの枝の続きは new-worktree.sh の後 git switch -C で先頭に合わせる・main は取り込まない・reset/rebase/force/merge/pull 禁止）。

## 1. 触るファイル（これ以外は触らない）

| ファイル | 変えること |
|---|---|
| docker-compose.monitoring.yml | gha-exporter の environment に1行足す。gha-exporter の memory を 64M から 128M にする |

触らない: ほかの箱の設定・cpus・command・docker-compose.yml（本番アプリ側）・.github/・monitoring/ 配下・文書。

## 2. 変えること（Edit の道具で1か所ずつ）

変更A: gha-exporter の environment の3行目の直後に1行足す。字下げは上の行と同じ空白6つ。

    変更前の行  - GHA_OWNER=shingo-ops
    足す行      - GOMEMLIMIT=120586240

変更B: gha-exporter の deploy.resources.limits の memory だけ。memory: 64M はファイル中に5か所ある（node-exporter・gha-exporter・pushgateway・github-collector・recovery-check）。gha-exporter 以外の4か所は触らない。Edit の old_string は、gha-exporter の healthcheck の test 行（8080/metrics を含む行・ファイル中に1つだけ）から memory: 64M の行までの9行をまとめて指定し、最後の行の 64M だけを 128M にする。

    old_string の最初の行  test: ["CMD-SHELL", "curl -fs http://127.0.0.1:8080/metrics >/dev/null"]
    old_string の最後の行  memory: 64M
    new_string             同じ9行で、最後の行だけ memory: 128M

行番号は目印（変更A は 111 行の後、変更B は 120〜128 行）。ずれていたら前後の文で探す。

## 3. 手順

手順1 作業場所を作る（クラウドがリポジトリを取り出した最上位の場所を「取り出した場所」と読み替える）

    cd 取り出した場所 && git fetch origin
    cd 取り出した場所 && bash scripts/new-worktree.sh release/gha-exporter-memory-128m

手順2 作った作業場所のパスを報告に書く。以後の「作業場所」はそのパスに読み替える。push 済みの枝の先頭に合わせる

    cd 作業場所 && git switch -C release/gha-exporter-memory-128m origin/release/gha-exporter-memory-128m
    cd 作業場所 && git rev-parse HEAD
    cd 作業場所 && git rev-parse origin/release/gha-exporter-memory-128m

期待する出力: 2つの番号が同じ。違えば停止して BLOCKED: で報告する。

手順3 変える前の点検

    cd 作業場所 && grep -c "memory: 64M" docker-compose.monitoring.yml
    cd 作業場所 && grep -c "8080/metrics" docker-compose.monitoring.yml
    cd 作業場所 && grep -n "GHA_OWNER=shingo-ops" docker-compose.monitoring.yml
    cd 作業場所 && grep -c "GOMEMLIMIT" docker-compose.monitoring.yml
    cd 作業場所 && sed -n 103,131p docker-compose.monitoring.yml

期待する出力: 5、1、111 行の1行、0。sed の出力が gha-exporter: で始まり、memory: 64M を含む。違えば停止して BLOCKED: で報告する。

手順4 §2 の変更A と変更B を Edit の道具で当てる（シェルの sed は使わない）

手順5 変えた後の検算

    cd 作業場所 && grep -n -A1 "GHA_OWNER=shingo-ops" docker-compose.monitoring.yml
    cd 作業場所 && grep -c "memory: 64M" docker-compose.monitoring.yml
    cd 作業場所 && grep -n "memory: 128M" docker-compose.monitoring.yml
    cd 作業場所 && sed -n 103,132p docker-compose.monitoring.yml
    cd 作業場所 && git diff --numstat
    cd 作業場所 && git diff

期待する出力: GHA_OWNER の次の行が - GOMEMLIMIT=120586240、64M が 4（ほかの4つの箱はそのまま）、128M が 129 行の1行だけ、sed の出力で 128M が gha-exporter: の下にある、numstat が「2 1 docker-compose.monitoring.yml」の1行だけ。違えば停止して BLOCKED: で報告する。

commit 文: Write の道具で /tmp/gha-commit-msg.txt に次の3行を書く。
- 1行目「fix(monitoring): gha-exporter のメモリ上限を 128M にし GOMEMLIMIT を入れる」
- 2行目は空行
- 3行目「設計 docs/handoff/gha-exporter-memory/design.md（PO 実装承認 2026-12-03）」

手順6 保存して送る

    cd 作業場所 && git add docker-compose.monitoring.yml
    cd 作業場所 && git commit -F /tmp/gha-commit-msg.txt
    cd 作業場所 && git log -1 --stat
    cd 作業場所 && git push -u origin HEAD
    cd 作業場所 && git ls-remote origin refs/heads/release/gha-exporter-memory-128m

期待する出力: ls-remote の番号が git log の番号と同じ。

## 4. 受入条件

| 基準 | 検証方法 |
|---|---|
| 変更は2か所だけ・ほかの箱の 64M は4か所のまま | 手順5 の numstat が 2 1 の1行 |
| GOMEMLIMIT が gha-exporter の environment に入った | 手順5 の grep -A1 |
| 上限が 128M | 手順5 の grep |
| 送った | 手順6 の ls-remote と git log の番号が一致 |

## 5. 守ること

- sleep で待たない。フックに止められたら言い換えずに BLOCKED: で報告する。
- .claude-pipeline/active-work.d/ の登録ファイルは commit しない。
- reset・rebase・force・merge・pull・--no-verify は使わない。push が断られたら停止して BLOCKED: で報告する。
- PR は作らない。prod2 には触らない。
- 1つの発言は600文字以内にし、番号付きの発言に分ける。

## 6. 報告

- 受け取ったら最初に「カード gha-exporter 128M を受領」と1行書く（受領確認）。
- 手順2・3・5・6 の生出力を報告に書く。
- 停止したら最後の行を BLOCKED: か NEEDS_DECISION: で終える。終えたら DONE: と push した HEAD の40桁。

END OF CARD
