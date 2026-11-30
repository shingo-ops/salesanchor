# design: 検索ワードの英数字の2語を、投稿でつないで書かれても当たりにする

状態: 設計案作成済み・自己審査済み・別セッションの審査（REVISE）を反映済み（§12）。PO の実装承認を受領（2026-11-30 チャットで「1」）。実装はカード card-impl.md でクラウドの Sonnet に委任。
現在地の根拠: docs/handoff/keyword-joined-latin-words/recon.md
対象ADR: docs/adr/ADR-154-tcg-parity02-gas-python-migration.md（:90 空白の差だけなら一致）

## 1. 目的

- PO の言葉: 作品名の英語2語を空白なしで続けて書かれても当たるように直す。ほかの品への影響も数えてから直し方を決める。
- 利用者に見える変化: 投稿が検索ワードの英数字の2語を空白なしで続けて書いても、商品が紐づく。要確認に回る品が減る。

## 2. 対象と対象外

- 対象: backend/app/services/extraction_judgement_svc.py:246-259 `_keyword_matches` の、strict_codes=True のときの動き。
- 対象外（1文字も変えない）:
  - strict_codes=False の照合（v6・試運転・tcg_shadow_review）。
  - 除外ワードの照合 `_excluded_keywords`、品番・マークの照合 `_code_candidate_basis`、`_value_hits`、`_strict_code_pattern`、`_needs_boundary`、`has_word_boundary`。
  - 商品マスタ・検索ワードのデータ。過去の解析結果。
  - 3語以上を全部つなぐ書き方（「A B C」→「ABC」）。1回に1か所だけつなぐので当たらないまま。

## 3. 変更前と変更後

変更前（:246-259）: 検索ワードを半角空白で分けた全ての語が当たるときだけ当たり。

変更後: 上で当たらなかった検索ワードについて、strict_codes=True のときだけ、次を試す。

```python
_JOINABLE_WORD_RE = re.compile(r"[a-z0-9.'‘’-]+")


@lru_cache(maxsize=_VALUE_CACHE_SIZE)
def _is_joinable_word(word: str) -> bool:
    return _JOINABLE_WORD_RE.fullmatch(fold_for_match(word)) is not None


def _joined_words_hit(words, nb, folded, strict_codes) -> bool:
    """隣り合う2語が両方とも英数字（と . ' ’ ‘ -）だけなら、つないだ1語として当たるかを試す。1回に1か所だけつなぐ。
    ´ ` を含む語はつながない（fold 後に正規表現に合わないため）。"""
    for i in range(len(words) - 1):
        if not (_is_joinable_word(words[i]) and _is_joinable_word(words[i + 1])):
            continue
        alt = words[:i] + [words[i] + words[i + 1]] + words[i + 2:]
        if all(not _normalize_value(w) or _value_hits(w, nb, folded, strict_codes) for w in alt):
            return True
    return False
```

`_keyword_matches` の中:

```python
if words and all(...今のまま...):
    matched.append(keyword)
elif strict_codes and folded is not None and len(words) >= 2 and _joined_words_hit(words, nb, folded, strict_codes):
    matched.append(keyword)
```

- つないだ語は今の `_value_hits` をそのまま通る。つないだ語が品番らしい形（例 英字8文字・数字1つ＋英字6文字）なら、前後の区切りの決まりもそのまま効く。
- 返す値は元の検索ワードのまま。呼び出し元（gemini_raw_copy_v102_product_first.py:290・:292・:295、extraction_judgement_svc.py:395）は変えない。

## 4. 影響の範囲

- strict_codes=True の呼び出し3か所（recon §2）だけが変わる。
- 試算（recon §4）: 全品 6,449件で変わる品 64件。すべて「紐づかない → 紐づく」。外れる・別の品に替わる・候補が増える品は0件。
- 記録の動き: つないで当たる商品は、今は区切りの決まりで落とした記録（`boundary_dropped`、gemini_raw_copy_v102_product_first.py:977 の `match_boundary_dropped`）に入っている。変更後は候補側に移り、その記録から消える。反映後の数え（§9）でこの記録の件数が減るのは想定どおり。
- 数字どうし（「20 24」→「2024」）・1文字どうし（「A B」→「AB」）もつながる。区切りの決まりは効くので誤りの道は無く、試算でも外れ・別の品・候補増は0件。

## 5. 選んだ理由と代わりの案

| 案 | 結果 | 採否 |
|---|---|---|
| A. 英数字だけの2語をつなぐ（本案） | 64件が紐づく・誤りの疑い0件 | 採用 |
| B. どの2語でもつなぐ | 65件。日本語2語をつないだ1件が誤りの疑い | 不採用 |
| C. 記念日版の商品に、空白なしの検索ワードを足す | 記念日版の48件だけ直る。6種入りの16件は直らない。同じ書き方の新しい商品で毎回足す手間が残る | 不採用（データで足りない分の保険には使える） |
| D. 語の境界の決まりをやめる | 688772d1e で防いだ品番の誤りが戻る | 不採用 |

## 6. 危ないことと対処

- 英語の2語をつないだ語が、別の英単語の一部に当たる: つないだ語にも前後の区切りの決まりが効く。試算で0件。
- 照合が遅くなる: 当たらなかった検索ワードだけ、語の数−1回の照合を足す。試算は2回分の全件照合が手元で40分ほどかかったが、1回の解析で照合するのは1投稿の品だけ。実装後に試験の時間で確かめる。

## 7. 受け入れの条件と確かめ方

|基準|検証方法|
|---|---|
|試算と同じ64件だけが変わる|実装したコードで手元の試算（sim.py の差し替えを外し、ブランチのコードで2回比べる）を流し、変わった品が sim2.out と同じ64件（記念日版 48・6種入り vol.1 16）で、ほかの変化が0件|
|strict_codes=False の照合は変わらない|試験: 検索ワード「7 series」が strict_codes=False・folded ありで文「7series」に当たらない（False でもつなぐ誤った実装なら当たる例）。あわせて既存の strict_codes=False の試験が全部通る|
|英数字の2語は当たる|試験: 合成の例で、検索ワード「ALPHA BRAVO X'24」が「ALPHABRAVO X’24」に当たる。「7 series vol.1」が「7series Vol.1」に当たる|
|日本語の語はつながない|試験: 検索ワード「サンプル 20」が strict_codes=True で文「サンプル2024」に当たらない（つなぐ範囲を広げた案 B なら当たる例）|
|数字だけの2語にも区切りの決まりが効く|試験: 検索ワード「20 24」が strict_codes=True で文「120245」に当たらない|
|つないだ語にも区切りの決まりが効く|試験: 合成の例で、検索ワード「ALPHA BRAVO X'24」が「ALPHABRAVOX24Z」のように前後がつながった文に当たらない|
|今までの試験が全部通る|CI の pytest が緑|
|本番で効いた|本番反映の後の新しい投稿で、記念日版・6種入りの品が紐づく（毎日の数えで、反映後7日の未紐づけの件数を数える）|

## 8. 外部・過去事例の参照と我々への応用

- 検索エンジンの単語の区切り直し（Elasticsearch の word_delimiter_graph の catenate_words、Lucene の ShingleFilter の区切りなし結合）: 空白の有無だけ違う英単語の並びを同じ語として扱う一般的な方法。本案は同じ考え方を「隣り合う2語だけ・英数字だけ」に絞って使う。数値の事例は使わない（社内の試算の数を根拠にする）。

## 9. 維持の仕組み

守り手: backend/tests/test_extraction_judgement_svc.py（CI の pytest で毎回流れる）

- 試験（§7）で動きを固定する。
- 毎日の数え（v102-f_dm の未紐づけ）で、反映後に件数が減ったかを見る。

## 10. 戻し方

- 変更は1つの関数と1つの分岐だけ。PR を戻す（revert）だけで今の動きに戻る。データの変更は無い。

## 11. 自己審査（Architect）

判定: APPROVE（設計合格。実装承認ではない）

- 既存の決まりとの整合: ADR-154:90 の「空白の差だけなら一致」と同じ方向。688772d1e の区切りの決まりはつないだ語にも効くので崩さない。○
- 根拠: 本番と同じ照合で537件全件一致を確かめた上で、全品6,449件を試算した。○
- 受け入れ条件: すべて試験か数で○×が付く。○
- 実装の範囲: 1ファイルの関数2つ・正規表現1つと分岐1つ、試験7本。○
- 未解決: 過去の解析結果をやり直すかは別の判断（今回の範囲外）。

## 12. 別セッションの審査（review-architect-1）

- 同じ会社の AI どうしの審査（クラウドの architect・Opus）。結果: origin/release/keyword-joined-review1 の docs/handoff/keyword-joined-latin-words/review-architect-1.md。
- 判定: REVISE。R1 は §7 の試験の例2つが、直す前のコードでも誤った実装でも通ってしまう点。
- 反映: R1 → §7 の2行を区別できる例に替えた。L1 → docstring。L2 → §4 と §7 に数字どうしの試験。L3 → `_is_joinable_word` に lru_cache。L4 → §4 の記録の動き。L5 → §2 の対象外。
- 審査役の実測: 設計どおりに差し替えて既存試験 242本が通過。合成の例10個で変更前後の当たり外れを確認。
