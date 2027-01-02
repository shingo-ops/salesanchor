---
mode: handoff
---
# 実装カード PR5c の直し: 在庫検索の試験を、組み分けに左右されない形にする

親: `docs/specs/inbox/translation-glossary/design.md` §8／決定: ADR-1101

- 状態: カード作成済み（2027-01-02 Opus）・PO 実装承認済み（2026-12-31 チャットで「1」。段1を作り、テストして本番に出すところまで）。
- 担当: クラウドの Sonnet（実装）。Opus は審査・GO・マージ判断。
- 本カードの許可・禁止は、過去のカードの禁止条項をすべて上書きする。
- 区分: A。
- 読んだ節（docs/handoff/design-partner-card-ops/guards/）: 00-common.md・04-worktree.md・05-pr.md。

## 1. 目的

自動確認で `tests/test_inventory_search_logic.py` の `test_empty_query_returns_zero` が `assert 403 == 200` で落ちた。製品の不具合ではなく、試験の差し替えの抜けである。

- `backend/app/routers/inventory_search.py:31-35` は `load_user_permissions` を名前で読み込む。
- 共通の土台（`backend/tests/conftest.py` の `bypass_permissions` と `client`）は `app.auth.dependencies` 側の名前だけを差し替える。
- `backend/tests/test_role_standards_api.py:12` は試験を集める時点で `app.main` を読む。同じ組に入ると、在庫検索の受け口は本物の関数を持ったままになり、403 になる。
- この枝で試験ファイルが2つ増え、組み分けが変わって2つが同じ組になった。

`backend/tests/test_inventory_aggregated.py` など、ほかの受け口の試験は受け口側の名前も差し替えている。在庫検索だけが抜けているので、同じ形にそろえる。

## 2. 変える所

`backend/tests/test_inventory_search_logic.py` の `TestEndpointSmoke` だけ。クラスの中に autouse の fixture を1つ足し、受け口側の名前も差し替える。

    @pytest.fixture(autouse=True)
    def _router_permissions(self):
        """受け口は load_user_permissions を名前で読み込むので、受け口側の名前も差し替える。"""
        with patch("app.routers.inventory_search.load_user_permissions", _mock_load_user_permissions):
            yield

`patch` は `unittest.mock` から、`_mock_load_user_permissions` は `tests.conftest` から読み込む。既にある読み込みは重ねない。試験の期待値と、ほかのファイルは変えない。

## 3. 作業の決まり

- ファイルは Write / Edit の道具だけで書く。Bash の heredoc や Python の台本で書かない。
- フックや権限に止められたら、言い換えや別の道具で通さない。止まって報告する。
- 長い待ち（sleep）と、入力待ちになる命令は使わない。ファイルを消さない。
- PR は作らず、合流もしない。active-work.d のファイルは足さない。
- 手順3で赤にならない時と、手順1で食い違いが出た時は、直さずに止まって報告する。
- 推測で決めない。分からない時は `NEEDS_DECISION:` で終える。

## 4. 手順

手順1 作業場所を作り、枝を合わせる
    cd "$(git rev-parse --show-toplevel)" && git fetch origin
    cd "$(git rev-parse --show-toplevel)" && bash scripts/new-worktree.sh release/translation-term-send-view --claude
    cd 作業場所 && git merge --no-edit origin/release/translation-term-send-view
    期待する出力: 食い違いなし。以後「作業場所」は作られた場所の絶対パスに読み替える。`new-worktree.sh` の末尾の `Input must be provided` のエラーは無害。

手順2 Python を準備する（1行ずつ別の呼び出しで流す。絶対パスを文字で書き、変数を使わない）
    cd 作業場所/backend && python3.12 -m venv 作業場所/backend/.venv
    cd 作業場所/backend && 作業場所/backend/.venv/bin/python -m pip install -q -r requirements.txt -r requirements-dev.txt
    期待する出力: 終了コード0。`backend/.venv` は git の対象外なので commit に入れない。

手順3 直す前に、同じ赤を出す
    cd 作業場所/backend && 作業場所/backend/.venv/bin/python -m pytest tests/test_role_standards_api.py tests/test_inventory_search_logic.py -q -p no:randomly
    期待する出力: `test_empty_query_returns_zero` が `assert 403 == 200` で落ちる。

手順4 §2 のとおりに直し、緑を見る（1行ずつ別の呼び出し）
    cd 作業場所/backend && 作業場所/backend/.venv/bin/python -m pytest tests/test_role_standards_api.py tests/test_inventory_search_logic.py -q -p no:randomly
    cd 作業場所/backend && 作業場所/backend/.venv/bin/python -m pytest tests/test_inventory_search_logic.py -q
    期待する出力: どちらも失敗0件。

手順5 commit する
    cd 作業場所 && git add backend/tests/test_inventory_search_logic.py
    cd 作業場所 && git diff --check --cached
    commit 文は Write でファイルに書き（1行目は `test: 在庫検索の試験を組み分けに左右されない形にする`。末尾に `Co-Authored-By: Claude Sonnet 5.6 <noreply@anthropic.com>`）、`git commit -F` で流す。
    cd 作業場所 && git status --short
    期待する出力: 未保存の変更なし。

手順6 push（PR は作らない）
    cd 作業場所 && git push -u origin HEAD
    cd 作業場所 && git ls-remote origin release/translation-term-send-view
    期待する出力: 手順5 の commit と同じ番号。

## 5. 受入条件

| 基準 | 検証方法 |
|---|---|
| 直す前は2ファイルを並べると落ちる | 手順3の出力が `assert 403 == 200` |
| 直した後は並べても単独でも通る | 手順4の2つの実行が失敗0件 |
| 変えたのは試験1ファイルだけ | `git show --stat HEAD` が `backend/tests/test_inventory_search_logic.py` の1件 |

## 6. 報告

- 受領確認: 受け取ったら最初に「カード PR5c の直しを受領」と1行書く。
- 最後の答えは2000字以内。push した commit の番号、手順3と手順4の結果の行、決まりと違った点を書く。
- 停止したときは「停止した手順の番号／最後に実行したコマンド／止まった理由」と生出力を書いて終える。
- 最後の行に `DONE`、止まったら `BLOCKED: 理由`、判断が要るなら `NEEDS_DECISION: 内容` と書く。

END OF CARD
