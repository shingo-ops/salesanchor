# 実装カード 便0.5: Prometheus に Loki の収集を足す

- 親: `docs/handoff/log-retention-archive/design.md`（正）の計画票「便0.5」・K5・K15
- 状態: PO 実装承認済み（2026-12-28「1」）。担当はクラウドの Sonnet。PR・審査・マージ・prod2 への配置は Opus が行う。
- 読んだ節: docs/handoff/design-partner-card-ops/guards/00-common.md・guards/03-file.md・guards/04-worktree.md・guards/10-executor.md。
- 最初に「受領確認: 記録の保管 便0.5」と報告する。報告の冒頭に「本報告はカード 記録の保管 便0.5 の実行結果である」と書く。
- 本カードの許可・禁止は過去便の禁止条項をすべて上書きする。1便1目的。

## カード発行前チェック（design-partner.md §5.5）

| 項目 | 結果 |
|---|---|
| 1 記号をバッククォートで囲む | ○ |
| 2 PR は作らせない（Opus が作る） | ○ |
| 3 報告の宛先（完了報告の本文に生出力を全文） | ○ |
| 4 1便1目的 | ○ |
| 5 新しい枝（new-worktree.sh で main から作る） | ○ |
| 6 書式は実例で示す（足す行の全文） | ○ |
| 7 合格基準を出力まで縛る | ○ |
| 8 数だけで止めない | ○ |
| 9 出力量に上限 | ○ |
| 10 報告様式 3 点 | ○ |
| 11 期待値は実測から（前後テキストの一致で指定） | ○ |
| 12 止めるのは push の前だけ | ○ |
| 13 委任文の定型 4 点 | ○ |

## 根拠（Opus が origin/main で確かめた事実）

- `docker-compose.monitoring.yml` の `prometheus` と `loki` は同じ compose の既定のネットワークにいる（どちらにも `networks:` の指定が無い）。`loki` の口は 3100。
- Prometheus は `--web.enable-lifecycle` 付き（`docker-compose.monitoring.yml:9`）。設定はディレクトリのマウント（同 12 行目）なので、置き直しは `/-/reload` で足り、入れ物の入れ直しは要らない。
- 収集の書き方は既存の `recovery-check` と同じ形にそろえる。

## 触るファイル

- `monitoring/prometheus/prometheus.yml`（これだけ）

## やること

1. Edit ツールで、次の 3 行（前のテキスト）を見つける。

```
  - job_name: "recovery-check"
    static_configs:
      - targets: ["recovery-check:8000"]
```

2. その 3 行の直後に、空行 1 行と次の 5 行を足す（ほかは 1 文字も変えない）。

```
  # Loki 自身のメモリと起動時刻（ADR-1097 記録の保管 便0.5。design.md K5・K15）
  - job_name: "loki"
    static_configs:
      - targets: ["loki:3100"]
    scrape_interval: 60s
```

## 確かめること（出力を全部、完了報告の本文に貼る）

1. `git diff origin/main -- monitoring/prometheus/prometheus.yml` の全文。足した行が 6 行（空行 1・上の 5 行）、消した行が 0。
2. `python3 -c "import yaml; d=yaml.safe_load(open('monitoring/prometheus/prometheus.yml')); j=[x for x in d['scrape_configs'] if x['job_name']=='loki']; print(len(j), j)"` が `1 [{'job_name': 'loki', 'static_configs': [{'targets': ['loki:3100']}], 'scrape_interval': '60s'}]`。
3. `git diff --stat origin/main` に出るのが `monitoring/prometheus/prometheus.yml` の 1 本だけ。

1〜3 のどれかが合わない時は push しないで `NEEDS_DECISION:` と生の出力を返す。

## 想定される分岐

- `new-worktree.sh` の最後に Claude Code 起動のエラーが出る → 無視して `git worktree list` で場所の実在を確かめて続ける。
- 前のテキストが見つからない（main で書き換わっている）→ 足さずに `NEEDS_DECISION:` と `grep -n "recovery-check" monitoring/prometheus/prometheus.yml` の出力を返す。
- 見張りに止められる → 言い換えずに止まり、止まった手順の番号・最後のコマンド・理由の原文を書いて `BLOCKED:` で終える。

## 提出

commit の文はファイルに Write で書き、`git commit -F` で渡す。

```
feat(monitoring): scrape loki metrics for memory baseline (bin 0.5)

Co-Authored-By: Claude Sonnet 5.6 <noreply@anthropic.com>
```

`git push -u origin release/log-archive-loki-scrape` を単独で流す。force push はしない。PR は作らない。
送った後に `git log origin/release/log-archive-loki-scrape -2 --oneline` を流し、出力を貼る。
最後の行に `DONE` か `BLOCKED:` か `NEEDS_DECISION:` を書く。

END OF CARD
