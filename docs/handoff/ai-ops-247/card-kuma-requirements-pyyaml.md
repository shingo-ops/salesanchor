# 実装カード: Kuma 登録台本の部品一覧に PyYAML を足す

- 承認: PO 2026-12-01「１」（選択肢「部品の一覧に、足りなかった1行を足す小さな修正を出す」）
- 正の設計: `docs/handoff/ai-ops-247/card-stage1-bin2.md` §4-3・§8-2
- 枝: `release/kuma-requirements-pyyaml`
- 触る: `monitoring/scripts/requirements-kuma.txt`・このカード末尾の「結果」欄
- 触らない: `monitoring/scripts/register_kuma_monitors.py`・`monitoring/uptime-kuma-monitors.yml`・CI・ほかのすべて。サーバーには繋がない
- 危険便: いいえ（`migrations/`・`deploy.yml`・本番 `scripts/` を含まない）
- 担当: 実装と PR 作成はクラウドの Sonnet／審査とマージは Opus

## 読んだ節（docs/handoff/design-partner-card-ops/guards/）

| 節 | 照合した点 | 結果 |
|---|---|---|
| guards/00-common.md | 作業場所に cd してから動く・sleep しない | ○ |
| guards/03-file.md | 編集は Write/Edit | ○ |
| guards/04-worktree.md | new-worktree.sh の出力をパイプに通さない | ○ |
| guards/05-pr.md | PR は gh-pr-create-safe.sh・触るファイルは1行 | ○ |

## 受領確認

報告の冒頭へ「本報告はカード Kuma 登録台本の部品一覧の直しの実行結果である」と書くこと。

## 理由（観測した事実）

- 2026-12-01 JST、prod2 で §8-2 の手順で台本を流した。
- 結果は `ModuleNotFoundError: No module named 'yaml'` で止まった。
- 生出力は Opus 手元の /tmp/CC報告ファイル/line-import-kuma/ にある。
- `monitoring/scripts/register_kuma_monitors.py:15` は `import yaml`。同ファイル:10 の説明に「依存: uptime-kuma-api（requirements-kuma.txt）と PyYAML」とある。
- `monitoring/scripts/requirements-kuma.txt` は `uptime-kuma-api==1.2.1` の1行だけ。uptime-kuma-api は PyYAML を連れてこない（上の失敗が実測）。
- 使い捨ての箱に `PyYAML==6.0.2` を足すと、python:3.12-slim で入り、台本は最後まで動いた（同フォルダ step3〜step5）。

## 直すこと

`monitoring/scripts/requirements-kuma.txt` を次の2行にする（順番もこのとおり。末尾は改行1つ）:

```
uptime-kuma-api==1.2.1
PyYAML==6.0.2
```

## 採らないもの（理由）

- 版を固定しない `PyYAML` だけの行: 採らない。既存の行が `==` で固定しているのに合わせる。6.0.2 は本番の箱で動いた実績がある。
- 台本の中で yaml を使わず読む書き換え: 採らない。1行で済む直しに比べて変更が大きい。

## 確かめ（実装役が行う）

- `cat monitoring/scripts/requirements-kuma.txt` が上の2行と一致。
- `git diff --stat origin/main...HEAD` に出る製品側のファイルが `monitoring/scripts/requirements-kuma.txt` だけ（ほかはこのカードと台帳だけ）。
- 手元の python があれば `python3 -m venv /tmp/kv && /tmp/kv/bin/pip install -q -r monitoring/scripts/requirements-kuma.txt && /tmp/kv/bin/python -c "import yaml, uptime_kuma_api; print('ok')"` が `ok`。外へ出られず入らなければ「未実施（理由）」と書く。

## 場所と PR

手順1 作業場所に入る（新しい部屋を作り、カードの枝を取り込む）

    cd /Users/tanizawashingo/salesanchor && git fetch origin
    cd /Users/tanizawashingo/salesanchor && bash scripts/new-worktree.sh release/kuma-requirements-pyyaml-impl --claude
    cd /Users/tanizawashingo/worktrees/salesanchor/release-kuma-requirements-pyyaml-impl && git merge --no-edit origin/release/kuma-requirements-pyyaml

- new-worktree.sh の出力はパイプに通さない。最後の「Input must be provided」は無関係。
- 部屋の場所が違えば、出力に出た場所へ cd する。merge がぶつかれば BLOCKED: で止まる。
- 直しは Write/Edit で行う。commit 文は Write でファイルに書き `git commit -F` で流す。
- commit の後に `git log -1 --oneline`、push の後に `git log origin/release/kuma-requirements-pyyaml-impl -1 --oneline` を出す。
- PR の前に `gh auth status` で `shingo-cc` 名義を確かめる。
- PR は `scripts/gh-pr-create-safe.sh` で作る。ready（Draft にしない）・base は main。
- 本文はテンプレートに沿う。`### 標準ワークフロー確認` にこのカードと card-stage1-bin2.md を書く。
- `触るファイル:` は1行・カンマ区切り・バッククォートなし。
- 作成前に `scripts/dev/validate-pr-body.sh` に本文を渡し exit 0 を確かめる。
- sleep しない。Bash に psql の語を書かない。git は1命令ずつ流す。

## 報告

- 1行目は DONE／BLOCKED: 理由／NEEDS_DECISION: 内容 のどれか。
- 完了時: 受領文・確かめの出力・PR の URL。
- 停止したとき: 停止した手順・最後のコマンド・止まった理由の原文。
- 見張りに止められたら言い換えて再試行しない。上の3点を書いて終える。
- 1つの発言は600文字以内。長ければ番号付きの発言に分ける。

## 結果

- 2026-12-01 クラウドの実装役が実施。
- `cat monitoring/scripts/requirements-kuma.txt` は `uptime-kuma-api==1.2.1` と `PyYAML==6.0.2` の2行で、カードと一致。
- `git diff --stat origin/main...HEAD` の製品側のファイルは `monitoring/scripts/requirements-kuma.txt` だけ（ほかはこのカード）。
- python3.12 の venv に requirements-kuma.txt を入れ、`import yaml, uptime_kuma_api` の結果は `ok`（uptime_kuma_api 内の SyntaxWarning のみ出力）。

END OF CARD
