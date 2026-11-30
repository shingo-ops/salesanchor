CARD-KEYWORD-JOINED-IMPL-1
読んだ節: docs/handoff/design-partner-card-ops/guards/00-common.md・03-file.md・04-worktree.md、docs/handoff/keyword-joined-latin-words/design.md §2・§3・§7・§12、scripts/agent-hooks/cloud/rules.md
照合の結果: 全コマンドを cd で始めた。1手順1コマンド。プレースホルダ無し。新しい作業場所は new-worktree.sh で作る。commit の後に git log で実在を確かめる。

発行: POの委任に基づくClaude Opus発行。PO の実装承認 2026-11-30（チャットで「1」）。
実行役: クラウドの Sonnet。製品のコードは下の2ファイルだけ変える。

受領確認
  最初の応答で「受領。」と1行返してから開始する。

停止時の報告
  止まったら、画面に出たエラー出力を全文書き、最後の1行を BLOCKED: で始める。

触る物（これ以外は1文字も変えない）
  backend/app/services/extraction_judgement_svc.py の _keyword_matches の直前に関数2つと正規表現1つを足し、_keyword_matches の中に分岐を1つ足す。
  backend/tests/test_extraction_judgement_svc.py の class TestMatchProductStrictCodes の test_acute_accent_separator_hits の直後に試験7本を足す。
  触らない物: _value_hits・_strict_code_hits・_strict_code_pattern・_needs_boundary・has_word_boundary・_excluded_keywords・_code_candidate_basis・match_product・gemini_raw_copy_v102_product_first.py・ほかの全ファイル。

手順0
  cd /home/user/salesanchor && git fetch origin main release/keyword-joined-latin-words
  cd /home/user/salesanchor && bash scripts/new-worktree.sh release/keyword-joined-impl

手順1
  cd /root/worktrees/salesanchor/release-keyword-joined-impl && git log --oneline -1
  cd /root/worktrees/salesanchor/release-keyword-joined-impl && grep -n "^def _keyword_matches\|^_VALUE_CACHE_SIZE\|^from functools import lru_cache" backend/app/services/extraction_judgement_svc.py
期待する出力
  3行とも見つかる。見つからなければ BLOCKED: で止める。

足すコード1（_keyword_matches の def の直前に、空行2つを挟んで足す）

_JOINABLE_WORD_RE = re.compile(r"[a-z0-9.'‘’-]+")


@lru_cache(maxsize=_VALUE_CACHE_SIZE)
def _is_joinable_word(word: str) -> bool:
    """fold 後に英数字と . ' ‘ ’ - だけでできた語か。´ や ` を含む語はつながない。"""
    return _JOINABLE_WORD_RE.fullmatch(fold_for_match(word)) is not None


def _joined_words_hit(words: list[str], nb: str, folded: str, strict_codes: bool) -> bool:
    """隣り合う2語が両方ともつなげる語なら、つないだ1語として全部の語が当たるかを試す。1回に1か所だけつなぐ。

    つないだ語も _value_hits を通るので、前後の区切りの決まりはそのまま効く。
    設計: docs/handoff/keyword-joined-latin-words/design.md §3
    """
    for i in range(len(words) - 1):
        if not (_is_joinable_word(words[i]) and _is_joinable_word(words[i + 1])):
            continue
        alt = words[:i] + [words[i] + words[i + 1]] + words[i + 2 :]
        if all(not _normalize_value(w) or _value_hits(w, nb, folded, strict_codes) for w in alt):
            return True
    return False

足すコード2（_keyword_matches の for の中。今の if の2行はそのまま残し、その直後に elif の2行を足す）

        if words and all(not _normalize_value(word) or _value_hits(word, nb, folded, strict_codes) for word in words):
            matched.append(keyword)
        elif strict_codes and folded is not None and len(words) >= 2 and _joined_words_hit(words, nb, folded, strict_codes):
            matched.append(keyword)

足す試験（test_acute_accent_separator_hits の直後。字下げはクラスの中の4つ）

    def test_joined_latin_words_hit(self):
        product = _product(id_=1, search_keywords=("ALPHA BRAVO X'24",))
        assert self._hits("ALPHABRAVO X’24", [product], strict_codes=True) == (1,)

    def test_joined_digit_and_word_hit(self):
        product = _product(id_=1, search_keywords=("7 series vol.1",))
        assert self._hits("7series Vol.1", [product], strict_codes=True) == (1,)

    def test_joined_words_keep_boundary(self):
        product = _product(id_=1, search_keywords=("ALPHA BRAVO X'24",))
        assert self._hits("ALPHABRAVOX24Z", [product], strict_codes=True) == ()
        assert self._hits("ALPHABRAVO X’24-003", [product], strict_codes=True) == ()

    def test_joined_words_do_not_hit_inside_longer_word(self):
        product = _product(id_=1, search_keywords=("ALPHA BRAVO",))
        assert self._hits("ZALPHABRAVO", [product], strict_codes=True) == ()

    def test_kana_words_are_not_joined(self):
        product = _product(id_=1, search_keywords=("サンプル 20",))
        assert self._hits("サンプル2024", [product], strict_codes=True) == ()

    def test_joined_digit_only_words_keep_boundary(self):
        product = _product(id_=1, search_keywords=("20 24",))
        assert self._hits("120245", [product], strict_codes=True) == ()

    def test_words_are_not_joined_without_strict_codes(self):
        product = _product(id_=1, search_keywords=("7 series",))
        assert self._hits("7series", [product]) == ()

手順2
  cd /root/worktrees/salesanchor/release-keyword-joined-impl && echo 試験だけを先に足し、コードを足す前に流す
  cd /root/worktrees/salesanchor/release-keyword-joined-impl/backend && python -m pytest tests/test_extraction_judgement_svc.py -k "TestMatchProductStrictCodes and (joined_latin or joined_digit or joined_words or kana_words_are_not or not_joined_without)" -q -p no:cacheprovider
期待する出力
  test_joined_latin_words_hit と test_joined_digit_and_word_hit の2本だけ落ち、残り5本は通る。違えば BLOCKED: で止める。

手順3
  cd /root/worktrees/salesanchor/release-keyword-joined-impl && echo 足すコード1と2を足してから流す
  cd /root/worktrees/salesanchor/release-keyword-joined-impl/backend && python -m pytest tests/test_extraction_judgement_svc.py tests/test_gemini_raw_copy_v102_product_first.py -q -p no:cacheprovider
  cd /root/worktrees/salesanchor/release-keyword-joined-impl/backend && ruff check app/services/extraction_judgement_svc.py tests/test_extraction_judgement_svc.py
  cd /root/worktrees/salesanchor/release-keyword-joined-impl/backend && ruff format --check app/services/extraction_judgement_svc.py tests/test_extraction_judgement_svc.py
  cd /root/worktrees/salesanchor/release-keyword-joined-impl && git diff --stat
期待する出力
  pytest は落ちる試験0本。網羅率の下限の表示だけは範囲を絞ったためで落ちに数えない。
  ruff の結果は全文を書く。format --check で違いが出たら、足した行だけを ruff format の形に直してよい。足していない行に違いが出ても直さない。
  git diff --stat は上の2ファイルだけ。

手順4
  cd /root/worktrees/salesanchor/release-keyword-joined-impl && git add backend/app/services/extraction_judgement_svc.py backend/tests/test_extraction_judgement_svc.py
  cd /root/worktrees/salesanchor/release-keyword-joined-impl && git commit -F /tmp/keyword-joined-msg.txt
  cd /root/worktrees/salesanchor/release-keyword-joined-impl && git log --oneline -2
  cd /root/worktrees/salesanchor/release-keyword-joined-impl && git push -u origin release/keyword-joined-impl
期待する出力
  commit 文は Write で /tmp/keyword-joined-msg.txt に英語1行「feat: match search keywords whose two Latin words are written joined (v102 strict)」と空行と「Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>」を書く。PR は作らない。

禁止
  上の2ファイル以外の変更。PR の作成。merge・rebase・reset・force・pull・rm -rf・sleep。試験の期待値を書き換えて通すこと。

最後の返事
  1行で「DONE: 」に続けて commit の sha と手順3の pytest の passed 数を書く。止まったときは「BLOCKED: 」に続けて理由を書く。

END OF CARD
