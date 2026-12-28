# 実装カード 便1a: Promtail の読んだ位置の控えを名前付きの置き場へ移す

- 親: `docs/handoff/log-retention-archive/design.md`（正）の §1-3「第 7 版の形」1.〜7.、計画票「便1a」、K0・K19・K21
- 状態: PO 実装承認済み（2026-12-28「1」）。K21 は合格済み（Opus 実測）。担当はクラウドの Sonnet。PR・審査・GO 記録・マージ・本番の確かめは Opus が行う。`.github/workflows/deploy.yml` を含む危険な道のため、マージは ADR-136 の GO 手順（委任 GO）で Opus が行う。
- 読んだ節: docs/handoff/design-partner-card-ops/guards/00-common.md・guards/03-file.md・guards/04-worktree.md・guards/10-executor.md。
- 最初に「受領確認: 記録の保管 便1a」と報告する。報告の冒頭に「本報告はカード 記録の保管 便1a の実行結果である」と書く。
- 本カードの許可・禁止は過去便の禁止条項をすべて上書きする。1便1目的。**伏せ字（`replace` の段）は入れない**（便1b で入れる）。

## カード発行前チェック（design-partner.md §5.5）

| 項目 | 結果 |
|---|---|
| 1 記号をバッククォートで囲む | ○ |
| 2 PR は作らせない（Opus が作る） | ○ |
| 3 報告の宛先（完了報告の本文に生出力を全文） | ○ |
| 4 1便1目的（控えの引っ越しと専用の反映の段だけ） | ○ |
| 5 新しい枝（new-worktree.sh で main から作る） | ○ |
| 6 書式は実例で示す（足す段の全文） | ○ |
| 7 合格基準を出力まで縛る | ○ |
| 8 数だけで止めない | ○ |
| 9 出力量に上限 | ○ |
| 10 報告様式 3 点 | ○ |
| 11 期待値は実測から（prod1 の実物を Opus が 2026-12-28 15:38 JST に読んだ） | ○ |
| 12 止めるのは push の前だけ | ○ |
| 13 委任文の定型 4 点 | ○ |

## 根拠（Opus が origin/main と prod1 の実物で確かめた事実。2026-12-28）

- prod1: Docker Compose v5.1.1・Docker 29.4.0。`/usr/bin/python3`・`/usr/bin/curl`・`/usr/bin/timeout` がある。promtail の入れ物は 1 つ、`running`、RestartCount 0、取り付けは `/etc/promtail/config.yml`・`/var/lib/docker/containers`・`/var/log` の 3 つ（置き場は無い）。入れ物の中の利用者は root（`id -u` が 0）。
- prod1 の `docker compose config --hash promtail` は標準出力に `promtail <64 文字>` を返す。標準エラーに `version is obsolete` の警告が 2 行出る（**指紋を読むときは標準エラーを捨てる**）。入れ物の札 `com.docker.compose.config-hash` も 64 文字。
- prod1 の今の控え `/tmp/positions.yaml` は、長い場所（docker の記録ファイル）を `  ? /var/lib/docker/...` の形（YAML の長い鍵の書き方）で書き、値を次の行の `  : "数"` に書く。この形が 18 件、`  /var/log/auth.log: "数"` の形が 1 件。**設計の数え方 `^[[:space:]]*/var/` では 1 件しか数えない**。本カードでは数え方を `grep -cE '^[[:space:]]*(\?[[:space:]]+)?/var/'` にする（両方の形を数える。design §1-3 の 5. の 6. を第 8 版で直した）。
- prod1 は反映のたびに `git fetch origin main` → `git reset --hard origin/main`（`.github/workflows/deploy.yml` の「Deploy to VPS (code + env + docker compose)」の段）。新しい台本は main に入れば prod1 の `/home/ubuntu/salesanchor/monitoring/scripts/` に届く。
- `.env` の `COMPOSE_FILE=docker-compose.yml:docker-compose.exporters.yml`（`.github/workflows/deploy.yml:466`）。
- 審査 7 回目: 外の置き場がまだ無い間も、係の名前を挙げた `up`・`run`・`config`・`ps -aq` は通る。名前を挙げない `up -d` だけが止まる。

## 触るファイル（これ以外は 1 文字も変えない）

- `docker-compose.exporters.yml`
- `monitoring/promtail/promtail.yml`（`positions.filename` の 1 行だけ）
- `.github/workflows/deploy.yml`
- `.github/workflows/monitoring-check.yml`
- `monitoring/scripts/promtail_apply.sh`（新規）
- `monitoring/scripts/tests/test_promtail_apply.py`（新規）

## やること

### 1. `docker-compose.exporters.yml`

(1) promtail の `volumes:` の 3 行目 `      - /var/lib/docker/containers:/var/lib/docker/containers:ro` の直後に、次の 1 行を足す。

```
      - salesanchor-promtail-positions:/var/lib/promtail
```

(2) ファイルの最後（最後の係の定義の後）に、空行 1 行と次の 5 行を足す（今このファイルに最上位の `volumes:` は無い。あれば `NEEDS_DECISION:`）。

```
# ADR-1097 便1a: promtail の読んだ位置の控え。名前を固定し compose に作らせない（design §1-3 の 5. の 1.）
volumes:
  salesanchor-promtail-positions:
    external: true
    name: salesanchor-promtail-positions
```

### 2. `monitoring/promtail/promtail.yml`

`  filename: /tmp/positions.yaml` を `  filename: /var/lib/promtail/positions.yaml` に変える（ほかは変えない）。

### 3. `.github/workflows/deploy.yml`

(1) `      - name: Deploy to VPS (code + env + docker compose)` の直後に 1 行 `        id: deploy_vps` を足す。

(2) `            docker compose up -d --no-build --no-deps node-exporter promtail` を `            docker compose up -d --no-build --no-deps node-exporter` に変える。その直前の行 `            echo "Step 3d: Ensuring monitoring collectors are up..."` の直後（変えた行の前）に、注釈 1 行を足す。

```
            # promtail は「Apply promtail」の段で反映する（ADR-1097 便1a。控えの引っ越しの前に作り直さないため）
```

(3) 戻しの段の `                  docker compose up -d --no-build --remove-orphans`（1 か所だけ。`grep -n "docker compose up -d --no-build --remove-orphans$"` で 1 件）を、次の 4 行に置き換える（字下げは元と同じ 18 文字）。

```
                  # promtail は起こさない（ADR-1097 便1a。作り直すと控えの読み直しが起きる。design §1-3 の 2.）
                  _rb_svcs=$(docker compose config --services 2>/dev/null | grep -vx promtail | tr '\n' ' ')
                  [ -n "${_rb_svcs// /}" ] || echo "::warning::rollback: compose の係の一覧を読めず、promtail を含む全部の係を起こします"
                  docker compose up -d --no-build --remove-orphans ${_rb_svcs}
```

(4) 「Finalize (health check + cleanup)」の段の**後**、「Fail if nginx recreate failed」の段の注釈（`      # ADR-1052 段2 #9 の 1b:` で始まる行）の**前**に、次の段を足す。

```
      # ADR-1097 便1a: promtail は専用の段で反映する（design §1-3）。読んだ位置の控えを名前付きの置き場へ移し、
      # 設定・像・compose の定義が変わったときだけ作り直す。失敗してもアプリの反映は止めない（continue-on-error）。
      # 失敗は job の最後の「Notify promtail apply failed」が ::warning:: と Discord で知らせる。
      - name: Apply promtail (positions volume + config)
        id: promtail_apply
        if: ${{ always() && steps.deploy_vps.outcome == 'success' }}
        continue-on-error: true
        uses: appleboy/ssh-action@v1
        with:
          host: ${{ secrets.VPS_HOST }}
          username: ${{ secrets.VPS_USER }}
          key: ${{ secrets.SSH_PRIVATE_KEY }}
          command_timeout: 10m
          script: |
            set -e
            cd /home/ubuntu/salesanchor
            timeout 8m bash monitoring/scripts/promtail_apply.sh

```

(5) ファイルの一番最後の段「Deployment Failure Notification」の後に、空行 1 行と次の段を足す（`exit 1` は書かない）。

```
      # ADR-1097 便1a: promtail の反映の失敗は実行全体を失敗にしない。ここで知らせるだけ（design §1-3 の 4.）
      - name: Notify promtail apply failed
        if: ${{ always() && steps.promtail_apply.outcome == 'failure' }}
        env:
          ROLLBACK_DISCORD_WEBHOOK: ${{ secrets.DISCORD_WEBHOOK_OWNER_PING }}
        run: |
          echo "::warning::記録を集める仕組み（promtail）の反映に失敗しました。アプリは動いています（ADR-1097 便1a）"
          if [ -n "${ROLLBACK_DISCORD_WEBHOOK:-}" ]; then
            curl -s -o /dev/null -X POST "${ROLLBACK_DISCORD_WEBHOOK}" \
              -H "Content-Type: application/json" \
              -d '{"content":"⚠️ 記録を集める仕組みの反映に失敗。アプリは動いています（ADR-1097 便1a）","username":"Deploy Bot"}' \
              || true
          fi
```

### 4. `.github/workflows/monitoring-check.yml`

(1) 「監視関連ファイル変更検出」の `grep -qE "^(monitoring/|` の式の中の `\.github/workflows/monitoring-check\.yml|` の直後に `\.github/workflows/deploy\.yml|` を足す。
(2) `          python3 monitoring/recovery-check/tests/test_recovery_check.py -v` の直後に `          python3 monitoring/scripts/tests/test_promtail_apply.py -v` を足す（字下げは同じ）。

### 5. `monitoring/scripts/promtail_apply.sh`（新規）

design §1-3 の 5. の 1.〜10.（第 7 版の形）を、そのとおりに 1 本の bash 台本にする。設計と違うことはしない。設計に無いことで迷ったら `NEEDS_DECISION:`。決まりごと:

- 先頭は `#!/usr/bin/env bash` と `set -euo pipefail`。prod1 の `/home/ubuntu/salesanchor` で動く前提（段が `cd` してから呼ぶ）。`set -x` は書かない。
- 記録に出すのは数・状態・番号・sha256 の一致/不一致だけ。控えや記録の行の中身、Loki の答えの本文は出さない。
- 試験のために、次を環境変数で替えられるようにする（既定は本番の値）:
  - `PROMTAIL_APPLY_WAIT_SECONDS`（9. の待ち。既定 60）
  - `PROMTAIL_APPLY_RETRY_SECONDS`（作り直した回の聞き直しの間。既定 30）
  - `PROMTAIL_APPLY_LOKI_URL`（既定 `http://127.0.0.1:13100`）
  - `PROMTAIL_APPLY_GOOD_FILE`（既定 `/home/ubuntu/salesanchor/.deploy_promtail_good.yml`）
  - `docker`・`curl`・`sleep` は PATH から呼ぶ（試験は PATH の先頭に偽物を置く）。
- 像の名前は `docker-compose.exporters.yml` の `promtail:` の塊の `image:` の値を `awk` で読む（`docker compose config` の書式に頼らない）。
- 指紋: `docker compose config --hash promtail 2>/dev/null | awk '{print $2}'`。空なら「指紋を読めない」として作り直しに数えず、記録に出す（この 1 点は design に無く、Opus の決定。作り直しは控えの読み直しを起こすので、分からないときは作り直さない側に倒す）。
- 控えの数え方は `grep -cE '^[[:space:]]*(\?[[:space:]]+)?/var/'`（根拠の節の実物。1 行以上で合格）。行の数の比べは `wc -l`。
- 6. の引っ越しの写しは `docker run --rm -i -v salesanchor-promtail-positions:/var/lib/promtail --entrypoint sh <像> -c 'cat > /var/lib/promtail/positions.yaml'` に一時ファイルを標準入力で渡し、続けて同じ形で `wc -l < /var/lib/promtail/positions.yaml` を読んで比べる。
- 7. と 9. の「入れ物の中の設定の sha256」は、動いている入れ物に `docker exec "${CID}" cat /etc/promtail/config.yml` で読んでから手元で `sha256sum` を取る（直し1。1つのファイルの取り付けでは、手元のファイルが置き換わると `docker cp` は手元の新しい中身を返し、入れ物の中は古い中身のまま。実装役が Docker 29.10.2 で実測。動いていない入れ物は 7. で作り直しに決まるので読まない。読めなければ作り直しの理由に数える）。
- 9. の行の数: `curl -s --max-time 30 -G "${PROMTAIL_APPLY_LOKI_URL}/loki/api/v1/query" --data-urlencode 'query=sum(count_over_time({job=~".+"}[<秒>s]))'` を `python3 -c` で読み、`"result":[]` は 0 行。答えが読めない・curl が失敗は「問い合わせの失敗」。
- 10. の伏せ字の段の数えは design §1-3 の 5. の 10. (ア) の `awk` の決まり（`^[ \t]*-[ \t]*replace:`・`- job_name:` で係を切り替え・控えに無い係は 0 本）。
- 最後の行に結果を 1 行出す: `PROMTAIL_APPLY_RESULT=<ok|failed> recreated=<0|1> migrated=<0|1> restored=<0|1>`。

### 6. `monitoring/scripts/tests/test_promtail_apply.py`（新規）

- `unittest` で書く。偽の `docker`・`curl`・`sleep` を一時ディレクトリに作り PATH の先頭に置き、呼ばれた引数を 1 行ずつファイルに書き出させて、順番と引数を照合する。
- 場合は design §1-3 の 6. の箇条を**全部**（1 つ 1 つを別の試験の関数に）。加えて: 控えが `  ? /var/...` の形だけでも引っ越しに進むこと（根拠の節の実物の形）。
- `.github/workflows/deploy.yml` と `.github/workflows/monitoring-check.yml` を `yaml.safe_load` で読む試験（K19 の検証方法の CI の部分）:
  - `promtail_apply` の段が「Finalize (health check + cleanup)」の後・「Fail if nginx recreate failed」の前。`continue-on-error` が真、`with.command_timeout` がある、`with.script` に `timeout 8m bash monitoring/scripts/promtail_apply.sh` がある。`if` に `steps.deploy_vps.outcome == 'success'`。
  - 「Notify promtail apply failed」が job の最後の段で、`run` に `exit 1` を含まない。
  - `node-exporter promtail` の文字列がどこにも無い。戻しの段に `grep -vx promtail` がある。
  - `monitoring-check.yml` に `test_promtail_apply.py` の行と `\.github/workflows/deploy\.yml` がある。
- 本物の像 `grafana/promtail:3.6.11` の試験（design §1-3 の 6. の最後の段落: 正しい設定で (a) は 0・(b) は 124、4 つ目の係を壊した設定で (b) は 1）。加えて同じ本物の試験の組に: (c) `docker run --rm -i -v <試験用の一時の置き場>:/var/lib/promtail --entrypoint sh grafana/promtail:3.6.11 -c 'cat > /var/lib/promtail/positions.yaml'` で写せて、同じ形の `wc -l` で行の数が合う（像に `sh` があることの確かめ。試験の後に置き場を `docker volume rm` で消す）。(d) design §1-3 の 6. の「本物の compose で 1 回比べる」: リポジトリの根で `docker compose -f docker-compose.yml -f docker-compose.exporters.yml config --hash promtail`（promtail の定義は exporters の方にだけある。`.env` が無くて変数の警告が出ても、指紋の行が返れば合格） が `promtail <64字>` の形で 1 行返る。`docker` が使えないときは、環境変数 `CI` が `true` なら**失敗**、そうでなければ `skipTest`（理由を出す）。design §1-3 の 5. の 2. の「`docker compose start promtail` で直るか」は実装役の試験に入れない（design §1-3 の 5. の 2. は「実装の試験で確かめる」と書くが、ここは design と違う Opus の決定。2 つの入れ物が並ぶ場面を試験で作るには本物の compose の途中打ち切りが要り、偽物の docker では確かめにならないため）。Opus が便1a の本番反映の後、prod1 で `docker compose start promtail` を 1 回流して確かめ、結果を design §11 に書く。
- 試験の時間は全部で 5 分以内（待ちは環境変数で 0〜1 秒にする）。

## 確かめること（出力を全部、完了報告の本文に貼る。1 つの出力が 300 行を超えたら先頭 150 行と末尾 150 行）

1. `git diff --stat origin/main` に出るのが「触るファイル」の 6 本だけ。
2. `git diff origin/main -- docker-compose.exporters.yml monitoring/promtail/promtail.yml .github/workflows/deploy.yml .github/workflows/monitoring-check.yml` の全文。
3. `python3 monitoring/scripts/tests/test_promtail_apply.py -v` の全文（クラウドに docker が無ければ本物の像の試験は skip と出る。それ以外は全部 ok）。
4. `bash -n monitoring/scripts/promtail_apply.sh && echo SYNTAX_OK`。`shellcheck` があれば `shellcheck monitoring/scripts/promtail_apply.sh` の全文（無ければ「shellcheck なし」）。
5. `{ cat monitoring/scripts/promtail_apply.sh; git diff origin/main -- .github/workflows/deploy.yml | grep '^+'; } | grep -c "set -x\|upload-artifact"` の出力が 0（0 件のとき grep の終了コードは 1 になるが、合否は出力の値で決める。台本の全文と、deploy.yml の足した行だけを見る。deploy.yml には元から `set -x` を含む注釈が 1 行ある。再審査 R1）。
6. `python3 -c "import yaml; yaml.safe_load(open('.github/workflows/deploy.yml')); yaml.safe_load(open('.github/workflows/monitoring-check.yml')); yaml.safe_load(open('docker-compose.exporters.yml')); print('YAML_OK')"`。
7. `git diff origin/main -- monitoring/promtail/promtail.yml | grep -c replace` が 0（伏せ字を入れていない）。

1〜7 のどれかが合わない時は push しないで `NEEDS_DECISION:` と生の出力を返す。

## 想定される分岐

- `new-worktree.sh` の最後に Claude Code 起動のエラーが出る → 無視して `git worktree list` で場所の実在を確かめて続ける。
- 「やること」に書いた前のテキストが見つからない（main で書き換わっている）→ 変えずに `NEEDS_DECISION:` と `grep -n` の出力を返す。
- 設計の箇条の読み方が 2 通りに取れる → 実装せずに `NEEDS_DECISION:` と箇条の番号を返す。
- 試験が通らず、台本を直しても 3 回で通らない → push せずに `NEEDS_DECISION:` と最後の試験の出力を返す。
- 見張りに止められる → 言い換えずに止まり、止まった手順の番号・最後のコマンド・理由の原文を書いて `BLOCKED:` で終える。

## 提出

commit の文はファイルに Write で書き、`git commit -F` で渡す。commit は 1 つ。

```
feat(monitoring): move promtail positions to a named volume and apply it in its own deploy step (bin 1a)

Co-Authored-By: Claude Sonnet 5.6 <noreply@anthropic.com>
```

END OF CARD
