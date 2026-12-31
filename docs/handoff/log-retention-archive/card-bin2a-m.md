# 実装カード 便2a-M: Loki のメモリの上限を 256M から 512M に上げる

- 親: `docs/handoff/log-retention-archive/design.md`（正）の計画票「便2a-M」・K5・K23・§6・§8・§11「K5 の基準値（第 8.7 版）」
- 状態: PO 実装承認済み（2026-12-31「1」＝倉庫が使えるメモリを 512MB に増やす）。担当はクラウドの Sonnet（1 行の変更だけ）。PR・審査・マージ・prod2 への配置は Opus が行う。prod2 への配置は PO の同意票の後。
- 読んだ節: docs/handoff/design-partner-card-ops/guards/00-common.md・guards/03-file.md・guards/04-worktree.md・guards/10-executor.md。
- 最初に「受領確認: 記録の保管 便2a-M」と報告する。報告の冒頭に「本報告はカード 記録の保管 便2a-M の実行結果である」と書く。
- 本カードの許可・禁止は過去便の禁止条項をすべて上書きする。1便1目的。

## カード発行前チェック（design-partner.md §5.5）

| 項目 | 結果 |
|---|---|
| 1 記号をバッククォートで囲む | ○ |
| 2 PR は作らせない（Opus が作る） | ○ |
| 3 報告の宛先（完了報告の本文に生出力を全文） | ○ |
| 4 1便1目的 | ○ |
| 5 新しい枝（new-worktree.sh で main から作り、Opus の設計の commit を取り込む） | ○ |
| 6 書式は実例で示す（変える行の前後の全文） | ○ |
| 7 合格基準を出力まで縛る | ○ |
| 8 数だけで止めない | ○ |
| 9 出力量に上限 | ○ |
| 10 報告様式 3 点 | ○ |
| 11 期待値は実測から（前後テキストの一致で指定） | ○ |
| 12 止めるのは push の前だけ | ○ |
| 13 委任文の定型 4 点 | ○ |

## 根拠（Opus が origin/main で確かめた事実）

- `docker-compose.monitoring.yml:226` から `loki` の定義。`docker-compose.monitoring.yml:243-247` が次の 5 行で、上限は `memory: 256M`。
- 2026-12-31 に測った直近 3 日の Loki のメモリの最大は 272,977,920 バイトで、prod2 で 2 回メモリ不足で強制終了されていた（design.md §11）。
- `memory: 256M` は `docker-compose.monitoring.yml` の中で Loki 以外にも出てくる（grafana・uptime-kuma）。だから置き換えは前後の行で場所を決める。

## 触るファイル

- `docker-compose.monitoring.yml`（これだけ。1 行）

## やること

0. 場所を作る: `bash scripts/new-worktree.sh release/loki-memory-512 --claude` を流す。作った場所で `git fetch origin release/loki-memory-512` を流し、`git merge --no-edit origin/release/loki-memory-512` で Opus の設計の commit を取り込む。
1. Edit ツールで、次の 9 行（前のテキスト）を見つける。

```
    ports:
      - "3100:3100"
    restart: unless-stopped
    healthcheck:
      disable: true
    deploy:
      resources:
        limits:
          memory: 256M
```

2. その 9 行の最後の 1 行だけを、次の 1 行に変える（ほかは 1 文字も変えない。字下げは 10 文字の空白のまま）。

```
          memory: 512M
```

## 確かめること（出力を全部、完了報告の本文に貼る）

1. `git diff origin/release/loki-memory-512 -- docker-compose.monitoring.yml` の全文。消した行が `-          memory: 256M` の 1 行、足した行が `+          memory: 512M` の 1 行だけ。
2. `python3 -c "import yaml; d=yaml.safe_load(open('docker-compose.monitoring.yml')); s=d['services']; print(s['loki']['deploy']['resources']['limits'], s['grafana']['deploy']['resources']['limits']['memory'], s['uptime-kuma']['deploy']['resources']['limits']['memory'])"` が `{'memory': '512M', 'cpus': '0.5'} 256M 256M`。
3. `git diff --stat origin/release/loki-memory-512` に出るのが `docker-compose.monitoring.yml` の 1 本だけ（1 insertion・1 deletion）。

1〜3 のどれかが合わない時は push しないで `NEEDS_DECISION:` と生の出力を返す。

## 想定される分岐

- `new-worktree.sh` の最後に Claude Code 起動のエラーが出る → 無視して `git worktree list` で場所の実在を確かめて続ける。
- `git merge` でぶつかりが出る → 直さずに `git merge --abort` を流し、`NEEDS_DECISION:` と生の出力を返す。
- 前のテキストが見つからない（main で書き換わっている）→ 変えずに `NEEDS_DECISION:` と `grep -n "memory:" docker-compose.monitoring.yml` の出力を返す。
- 確かめ 2 で grafana か uptime-kuma の値が 256M でない → 自分の変更が場所を間違えている。push せずに `NEEDS_DECISION:`。
- 見張りに止められる → 言い換えずに止まり、止まった手順の番号・最後のコマンド・理由の原文を書いて `BLOCKED:` で終える。

## 提出

commit の文はファイルに Write で書き、`git commit -F` で渡す。

```
fix(monitoring): raise loki memory limit to 512M (ADR-1097 bin 2a-M)

Co-Authored-By: Claude Sonnet 5.6 <noreply@anthropic.com>
```

`git push origin release/loki-memory-512` を単独で流す。force push はしない。PR は作らない（Opus が作る）。
送った後に `git log origin/release/loki-memory-512 -3 --oneline` を流し、出力を貼る。
最後の行に `DONE` か `BLOCKED:` か `NEEDS_DECISION:` を書く。

## Opus が合流の後に行う置き直し（Sonnet は行わない。PO の同意票の後）

1. prod2 で `test -w /opt/salesanchor-monitoring/docker-compose.monitoring.yml` を確かめる。書けなければ止まって PO に聞く（sudo のパスワードは AI が打たない）。
2. 控えを取る: `cp docker-compose.monitoring.yml docker-compose.monitoring.yml.bak-20261231`。
3. 合流後の main の `docker-compose.monitoring.yml` を置き、prod2 と main の sha256 が同じことを確かめる。
4. `docker compose -f docker-compose.monitoring.yml config -q` が rc=0。
5. `docker compose -f docker-compose.monitoring.yml up -d --no-deps loki` を流す（Loki だけを作り直す）。
6. `docker inspect` で Loki の `HostConfig.Memory` が 536870912。`127.0.0.1:3100/ready` が ready。Grafana から Loki を読めて、新しい行が入ること。
7. だめなら §8 の戻し（控えを戻して同じ 5. を流す）。
8. K23 を 72 時間測る。

END OF CARD
