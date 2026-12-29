# カード 便2 追補1（CI で落ちた試験1件の直し）

- 親カード: docs/handoff/inventory-collapse-same-item/card-bin2.md
- 設計: docs/handoff/inventory-collapse-same-item/design.md §13-2 (1)（検索語の SQL は search_keywords_sql() 1か所で定義）
- PO 承認: 2026-12-28・2026-12-30（選択「1」）。この追補は承認済みの (1) に試験を合わせるだけで、範囲は広げない。

## 1. 起きたこと（事実）

PR 6059 の CI「pytest-run-internal」で 1 件だけ失敗した（11332 passed / 1 failed）。

    FAILED tests/test_tcg_distribution.py::test_fetch_output_rows_has_search_keywords_as_13th_column
    assert "string_agg(psk.keyword, ' | ' ORDER BY psk.position, psk.id)" in <distribution_rows_parts のソース>

原因: 便2 で検索語の SQL を `backend/app/services/tcg_distribution_svc.py:281` の `search_keywords_sql()` へ移した。
`distribution_rows_parts` は `tcg_distribution_svc.py:347` で `{search_keywords_sql()}` を呼ぶ形になり、文字列そのものはもう含まない。
試験 `backend/tests/test_tcg_distribution.py:356-357` が古い置き場所の文字列を探している。

## 2. 触るファイル（これ以外は触らない）

- backend/tests/test_tcg_distribution.py（356〜357 行目だけ）

## 3. 変更前後

変更前（356〜357 行目）:

    src = inspect.getsource(svc.distribution_rows_parts)
    assert "string_agg(psk.keyword, ' | ' ORDER BY psk.position, psk.id)" in src

変更後:

    src = inspect.getsource(svc.distribution_rows_parts)
    assert "search_keywords_sql()" in src
    assert "string_agg(psk.keyword, ' | ' ORDER BY psk.position, psk.id)" in svc.search_keywords_sql()

ほかの行（352〜355 の DIST_HEADERS、358 の _GAS_COLUMNS）は変えない。

## 4. 手順

手順1 場所
    git fetch origin のあと `bash scripts/new-worktree.sh release/inventory-collapse-bin2 --claude --no-launch`。
    中で `git log -1 --oneline` が origin/release/inventory-collapse-bin2 の先頭と同じことを確かめる。違えば停止。

手順2 編集
    §3 のとおり Edit の道具で直す。

手順3 試験
    Python 3.12 の venv を作り、依存は venv の pip を直接呼んで入れる（`python -m pip` の形と、出力をパイプに通す形は見張り py312-guard に止められた・1回目の実行で実測）。1行ずつ流す:
    uv venv --python 3.12 /var/tmp/venv-fix1
    uv pip install --python /var/tmp/venv-fix1/bin/python pip
    /var/tmp/venv-fix1/bin/pip install -q -r backend/requirements.txt -r backend/requirements-dev.txt
    cd backend && /var/tmp/venv-fix1/bin/python -m pytest tests/test_tcg_distribution.py -q
    依存の導入がまた見張りに止められたら、止めた文の原文を書いて BLOCKED で停止する。
    期待: failed 0。あわせて grep -rn "string_agg(psk.keyword" backend/tests を流し、ほかの試験が同じ古い形を探していないか確かめる。
    ほかにあれば直さずに名前を報告して停止（NEEDS_DECISION）。

手順4 commit
    git add backend/tests/test_tcg_distribution.py だけ。1行目 `test: follow the search keyword SQL to its shared helper`、末尾 Co-Authored-By は自分のモデル名。
    git diff origin/release/inventory-collapse-bin2...HEAD --numstat の出力が 1 ファイルだけであることを確かめる。

手順5 push
    git push -u origin release/inventory-collapse-bin2 を単独で。force push はしない。
    git log origin/release/inventory-collapse-bin2 -3 --oneline を貼る。

## 5. 報告

冒頭に「本報告はカード 便2 追補1 の実行結果である」。手順3 の passed/failed の数と grep の出力、commit 番号を書く。
最後の行は DONE / BLOCKED: 理由 / NEEDS_DECISION: 内容 のどれか。

END OF CARD
