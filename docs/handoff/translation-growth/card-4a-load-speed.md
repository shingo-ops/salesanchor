---
mode: handoff
---
# 実装カード PR4a の直し: 用語を選ぶ計算を速くする

親: `docs/specs/inbox/translation-glossary/design.md` §2-2・§4（G11）／決定: ADR-1101

- 状態: カード作成済み（2027-01-02 Opus）・PO 実装承認済み（2026-12-31 チャットで「1」。段1を作り、テストして本番に出すところまで）。
- 担当: クラウドの Sonnet（実装）。Opus は審査・GO・マージ判断。
- 本カードの許可・禁止は、過去のカードの禁止条項をすべて上書きする。
- 区分: A。
- 読んだ節（docs/handoff/design-partner-card-ops/guards/）: 00-common.md・04-worktree.md・05-pr.md。

## 1. 目的

`backend/tests/test_translation_terms_pg.py` の `test_load_is_fast_enough`（G11。上限0.2秒）が、GitHub の自動確認で時々落ちる。

- 落ちた実行 53260007045 の3回の値: 0.2278・0.2118・0.2094 秒
- 落ちた実行 53259762768 の3回の値: 1.5439・0.2202・0.2019 秒

どちらも3回とも上限を超えている。1回だけの外れ値ではない。

`backend/app/services/translation_terms.py` は、翻訳のたびに、全部のカードの語とマスタの名前を `normalize_term` でそろえ直す。試験の件数では8,000回呼ぶ。同じ名前を何度もそろえている。手元の測定では、そろえた結果を覚える形にすると、2回目からの計算の時間がおよそ半分になり、返す文字は同じだった。

上限の0.2秒は設計の基準なので変えない。

## 2. 変える所（2ファイルだけ）

| ファイル | 直し |
|---|---|
| `backend/app/services/translation_terms.py` | `functools.lru_cache` を読み込む。`normalize_term` のすぐ後に、名前専用の `_normalize_name = lru_cache(maxsize=16384)(normalize_term)` を置く。`_card_candidates` と `_master_candidates` の中の `normalize_term` の呼び出しを、全部 `_normalize_name` に替える |
| `backend/tests/test_translation_terms.py` | 下の2つの試験を足す |

`_normalize_name` の上に置く注釈は次の2行。

    # カードの語とマスタの名前だけに使う。同じ名前を翻訳のたびにそろえ直さない（設計 G11）。
    # お客様の文には使わない（文を記憶に残さないため）。

`normalize_term` そのもの、`_fold`、SQL、当て方、渡す文字の形は変えない。`build_terms_block` の中で文をそろえる所は `_fold` のままにする。`test_load_is_fast_enough` の上限・回数・件数も変えない。

足す試験（本物の DB は使わない）:

1. 同じカードとマスタで `build_terms_block` を2回呼ぶ。2回の返りが同じで、2回目に `_normalize_name.cache_info().misses` が増えない。
2. 違う文で `build_terms_block` を呼んでも、`_normalize_name.cache_info().currsize` が増えない（文は覚えない）。

どちらも最初に `_normalize_name.cache_clear()` を呼ぶ。名前は架空の物を使う。

## 3. 作業の決まり

- ファイルは Write / Edit の道具だけで書く。Bash の heredoc や Python の台本で書かない。
- フックや権限に止められたら、言い換えや別の道具で通さない。止まって報告する。
- 長い待ち（sleep）と、入力待ちになる命令は使わない。ファイルを消さない。
- PR は作らず、合流もしない。active-work.d のファイルは足さない。
- 推測で決めない。分からない時は `NEEDS_DECISION:` で終える。

## 4. 手順

手順1 作業場所を作り、枝を合わせる
    cd "$(git rev-parse --show-toplevel)" && git fetch origin
    cd "$(git rev-parse --show-toplevel)" && bash scripts/new-worktree.sh release/translation-term-load-speed --claude
    cd 作業場所 && git merge --no-edit origin/release/translation-term-load-speed
    期待する出力: 食い違いなし。食い違いが出たら解かずに止まって報告する。以後「作業場所」は作られた場所の絶対パスに読み替える。`new-worktree.sh` の末尾の `Input must be provided` のエラーは無害。

手順2 Python を準備する（1行ずつ別の呼び出しで流す。絶対パスを文字で書き、変数を使わない）
    cd 作業場所/backend && python3.12 -m venv 作業場所/backend/.venv
    cd 作業場所/backend && 作業場所/backend/.venv/bin/python -m pip install -q -r requirements.txt -r requirements-dev.txt
    期待する出力: 終了コード0。`backend/.venv` は git の対象外なので commit に入れない。

手順3 直す前の試験を流す
    cd 作業場所/backend && 作業場所/backend/.venv/bin/python -m pytest tests/test_translation_terms.py -q
    期待する出力: 失敗0件。数を控える。

手順4 §2 のとおりに直し、試験と書き方の点検を流す（1行ずつ別の呼び出し）
    cd 作業場所/backend && 作業場所/backend/.venv/bin/python -m pytest tests/test_translation_terms.py tests/test_translation_terms_pg.py tests/test_translation_compose.py -q -rs
    cd 作業場所/backend && 作業場所/backend/.venv/bin/python -m ruff check app/services/translation_terms.py tests/test_translation_terms.py
    cd 作業場所/backend && 作業場所/backend/.venv/bin/python -m ruff format --check app/services/translation_terms.py tests/test_translation_terms.py
    期待する出力: 失敗0件。本物の PostgreSQL が無くて飛ばされた試験は、数と理由を報告に書く（GitHub の自動確認で流れる）。

手順5 commit して、差分を点検する
    cd 作業場所 && git add backend/app/services/translation_terms.py backend/tests/test_translation_terms.py
    commit 文は Write でファイルに書き（1行目は `perf: 用語を選ぶ時に同じ名前を何度もそろえ直さない`。末尾に `Co-Authored-By: Claude Sonnet 5.6 <noreply@anthropic.com>`）、`git commit -F` で流す。
    cd 作業場所 && git status --short
    cd 作業場所 && git show --stat HEAD
    期待する出力: 変わったのは §2 の2ファイル。

手順6 push（PR は作らない）
    cd 作業場所 && git push -u origin HEAD
    cd 作業場所 && git ls-remote origin release/translation-term-load-speed
    期待する出力: 手順5 の commit と同じ番号。

## 5. 受入条件

| 基準 | 検証方法 |
|---|---|
| カード1,000枚で、語を選ぶ時間が0.2秒以下（G11。上限は変えない） | GitHub の自動確認の `test_load_is_fast_enough` |
| 同じ名前を2度そろえない | 足した試験 1 |
| お客様の文を覚えない | 足した試験 2 |
| 渡す文字が前と同じ | `tests/test_translation_terms.py` と `tests/test_translation_terms_pg.py` の既存の試験が、期待値を変えずに通る |

## 6. 報告

- 受領確認: 受け取ったら最初に「カード PR4a の直しを受領」と1行書く。
- 最後の答えは2000字以内。push した commit の番号、試験と点検の結果の数、決まりと違った点を書く。
- 停止したときは「停止した手順の番号／最後に実行したコマンド／止まった理由」と生出力を書いて終える。
- 最後の行に `DONE`、止まったら `BLOCKED: 理由`、判断が要るなら `NEEDS_DECISION: 内容` と書く。

END OF CARD
