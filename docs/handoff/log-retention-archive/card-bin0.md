# 実装カード 便0: 監視用サーバー（prod2）の作業係を調べる作業を 1 本足す

- 親: `docs/handoff/log-retention-archive/design.md`（正）の計画票「便0」・§3・§3-1
- 状態: PO 実装承認済み（2026-12-28「1」。同じ文で「確立したなら進める」）。担当はクラウドの Sonnet。PR・審査・マージ・作業の起動・結果の読み取りは Opus が行う。
- 読んだ節: docs/handoff/design-partner-card-ops/guards/00-common.md・guards/03-file.md・guards/04-worktree.md・guards/10-executor.md。
- 最初に「受領確認: 記録の保管 便0」と報告する。報告の冒頭に「本報告はカード 記録の保管 便0 の実行結果である」と書く。
- 本カードの許可・禁止は過去便の禁止条項をすべて上書きする。
- 1便1目的。調べる作業の定義を 1 本足すだけ。

## カード発行前チェック（design-partner.md §5.5）

| 項目 | 結果 |
|---|---|
| 1 記号をバッククォートで囲む | ○ |
| 2 PR は作らせない（Opus が作る） | ○ |
| 3 報告の宛先（完了報告の本文に生出力を全文） | ○ |
| 4 1便1目的 | ○ |
| 5 新しい枝（new-worktree.sh で main から作る） | ○ |
| 6 書式は実例で示す（下の作業の定義の全文） | ○ |
| 7 合格基準を出力まで縛る（確かめること 1〜4） | ○ |
| 8 数だけで止めない（違反した行の名前を出す） | ○ |
| 9 出力量に上限 | ○ |
| 10 報告様式 3 点 | ○ |
| 11 期待値は実測から（行数は全文の実測） | ○ |
| 12 止めるのは push の前だけ | ○ |
| 13 委任文の定型 4 点 | ○ |

## 触るファイル

- `.github/workflows/log-archive-probe.yml`（新規。下の全文のとおり）

これ以外は触らない。`.github/workflows/deploy.yml`・`.github/workflows/workflow-lint.yml`・`monitoring/`・`migrations/`・`backend/`・`frontend/` は触らない。

## 守る決まり（design.md §3-1。公開リポジトリのため）

- 起動は `workflow_dispatch` だけ。`pull_request`・`push`・`schedule` は書かない。`ref: main` に固定する。
- `set -x` を書かない。成果物の添付（`upload-artifact`）を書かない。secrets を使わない。
- 出すのは「名前・有無・数・版・はい/いいえ」だけ。ファイルの中身・記録の行・環境変数の一覧は出さない。

## やること

1. `.github/workflows/log-archive-probe.yml` を、次の全文のとおり Write ツールで作る（1 文字も変えない）。

```yaml
name: Log archive probe (read-only)

# 記録の保管 便0（ADR-1097・docs/handoff/log-retention-archive/design.md 計画票「便0」）
# prod2 の作業係で、書き出しに要る道具・権限・空きを読むだけ。何も書き込まない
# 公開リポジトリの self-hosted runner なので workflow_dispatch だけで動かす。secrets は使わない
# 記録に出すのは名前・有無・数・版だけ（design.md §3-1）
on:
  workflow_dispatch: {}

permissions:
  contents: read

concurrency:
  group: log-archive-probe
  cancel-in-progress: false

jobs:
  probe:
    name: 作業係の道具と権限を読む
    runs-on: [self-hosted, salesanchor-vps]
    timeout-minutes: 5

    steps:
      - name: Checkout
        uses: actions/checkout@v5
        with:
          ref: main
          persist-credentials: false

      - name: 利用者・OS・道具
        run: |
          echo "user=$(id -un)"
          echo "groups=$(id -Gn)"
          echo "arch=$(uname -m)"
          echo "os=$(. /etc/os-release && echo "$PRETTY_NAME")"
          for c in age logcli gzip sha256sum python3 curl jq docker; do
            if command -v "$c" >/dev/null 2>&1; then echo "cmd_$c=yes"; else echo "cmd_$c=no"; fi
          done
          echo "python3_version=$(python3 --version 2>&1 || echo none)"
          if sudo -n true >/dev/null 2>&1; then echo "sudo_nopass=yes"; else echo "sudo_nopass=no"; fi
          if docker version --format '{{.Server.Version}}' >/dev/null 2>&1; then
            echo "docker_access=yes"
            echo "docker_server=$(docker version --format '{{.Server.Version}}')"
            echo "containers=$(docker ps --format '{{.Names}}' | grep -E 'loki|prometheus|pushgateway' | sort | tr '\n' ' ')"
          else
            echo "docker_access=no"
          fi

      - name: 書ける場所と空き
        run: |
          for d in /var/lib /var/lib/salesanchor-log-archive /opt/salesanchor-monitoring /opt/salesanchor-monitoring/monitoring/prometheus "$HOME"; do
            if [ -e "$d" ]; then e=yes; else e=no; fi
            if [ -w "$d" ]; then w=yes; else w=no; fi
            echo "path=$d exists=$e writable=$w"
          done
          for f in /opt/salesanchor-monitoring /opt/salesanchor-monitoring/monitoring/prometheus/prometheus.yml; do
            if [ -e "$f" ]; then echo "owner $f $(stat -c '%U:%G %a' "$f")"; fi
          done
          echo "home=$HOME"
          df -BG --output=target,size,used,avail / /var/lib /opt "$HOME" 2>/dev/null || true
          free -m | head -2

      - name: Loki と Prometheus の口
        run: |
          echo "loki_ready=$(curl -s -m 5 -o /dev/null -w '%{http_code}' http://127.0.0.1:3100/ready || echo fail)"
          curl -s -m 5 http://127.0.0.1:3100/loki/api/v1/status/buildinfo \
            | python3 -c "import sys,json; print('loki_version=' + json.load(sys.stdin).get('version','?'))" || echo "loki_version=fail"
          echo "prometheus_ready=$(curl -s -m 5 -o /dev/null -w '%{http_code}' http://127.0.0.1:9090/-/ready || echo fail)"
          curl -s -m 5 http://127.0.0.1:9090/api/v1/status/flags \
            | python3 -c "import sys,json; d=json.load(sys.stdin)['data']; print('prometheus_lifecycle=' + d.get('web.enable-lifecycle','?'))" || echo "prometheus_lifecycle=fail"
```

## 確かめること（出力を全部、完了報告の本文に貼る）

1. `grep -cE 'set -x|upload-artifact|pull_request|schedule|secrets\.' .github/workflows/log-archive-probe.yml` が `0`。0 でなければ `grep -nE 'set -x|upload-artifact|pull_request|schedule|secrets\.' .github/workflows/log-archive-probe.yml` で当たった行も貼る。
2. `python3 -c "import yaml; d=yaml.safe_load(open('.github/workflows/log-archive-probe.yml')); print(list(d[True].keys()), d['jobs']['probe']['runs-on'])"` が `['workflow_dispatch'] ['self-hosted', 'salesanchor-vps']`。
3. `wc -l .github/workflows/log-archive-probe.yml` の行数を貼る（記録だけ。止めない）。
4. `git diff --stat origin/main` に出るファイルが `.github/workflows/log-archive-probe.yml` の 1 本だけで、削除の行が 0。

1・2・4 のどれかが合わない時は、push しないで `NEEDS_DECISION:` と生の出力を返す。3 は記録だけで続ける。

## 想定される分岐

- `new-worktree.sh` の最後に Claude Code 起動のエラーが出る → 無視して `git worktree list` で場所の実在を確かめて続ける。
- pre-commit や見張りに止められる → 言い換えずに止まり、止まった手順の番号・最後のコマンド・理由の原文を書いて `BLOCKED:` で終える。

## 提出

commit の文はファイルに Write で書き、`git commit -F` で渡す。文は次のとおり。

```
ci: add read-only probe workflow for log archive (bin 0)

Co-Authored-By: Claude Sonnet 5.6 <noreply@anthropic.com>
```

`git push -u origin release/log-archive-probe` を単独で流す。この名前の枝以外には送らない。force push はしない。PR は作らない。
送った後に `git log origin/release/log-archive-probe -2 --oneline` を流し、出力を貼る。
最後の行に `DONE` か `BLOCKED:` か `NEEDS_DECISION:` を書く。

END OF CARD
