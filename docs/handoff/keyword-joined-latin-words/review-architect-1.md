# review-architect-1: 検索ワードの英数字の2語をつないで当てる設計の審査

審査の種類: 同じ会社の AI どうしの審査（設計の審査役 architect。設計を書いた AI とは別のセッション。人間の審査ではない）。
審査した物: origin/release/keyword-joined-latin-words bad094c5f の docs/handoff/keyword-joined-latin-words/design.md・recon.md。
照らしたコード: origin/main 26b6fd070（作業場所の HEAD）。行番号はこの版。
本番の数（6,449件・64件）は手元の社外秘データの試算でクラウドでは再現できないため、数は疑わず、設計がその数と同じ動きになるかだけをコードで確かめた。

## 判定: REVISE

1. §3 のコードは strict_codes=True かつ folded があるときだけ動き、False の道（:371・:395 の False・:398）は1文字も変わらない。既存試験 242本は変更後の照合に差し替えても全部通った。
2. つないだ語は `_value_hits`→`_strict_code_hits` を通り、前後の区切り・ハイフン＋数字の決まりも効く。呼び出し元 :290・:292・:295・:395 にも食い違いは無い。
3. ただし §7 の「日本語の語はつながない」「strict_codes=False は変わらない」の試験の例が、今のコードでも、つなぐ範囲を広げた案 B や False でもつなぐ誤った実装でも通ってしまい、守りたい動きを守れない（R1）。ここを直せば実装カードを書ける。

## 確かめたこと（見る点 1〜6）

### (1) strict_codes=True のときだけ動くか

- 追加の分岐は `elif strict_codes and folded is not None and len(words) >= 2`（design.md §3）。
- False の呼び出し: /root/worktrees/salesanchor/release-keyword-joined-review1/backend/app/services/extraction_judgement_svc.py:371（`_keyword_matches(product, nb, folded)`、strict_codes は既定の False）、:395（match_product が False で呼ばれたとき）、:398（`_is_candidate(product, nb, None, cond_terms)`。folded が None）。どれもこの条件に入らない。
- 既存の分岐 `if words and all(...)`（:257）は元のまま残り、当たったときは今と同じく先に matched に入る。新しい分岐は今は当たらない検索ワードだけで動くので、今当たっている検索ワードの結果は変わらない。
- 実物で確かめた: 手元の Python 3.12 で、design §3 のとおりの `_keyword_matches` に差し替えて（extraction_judgement_svc と gemini_raw_copy_v102_product_first の両方の名前を差し替え）、backend/tests/test_extraction_judgement_svc.py と backend/tests/test_gemini_raw_copy_v102_product_first.py を流した。差し替え前も後も 242 passed（範囲を2ファイルに絞ったので網羅率の下限の表示は出るが、試験の落ちは無い）。

### (2) つないだ語が区切りの決まりを通るか・fold_for_match の実物

- `fold_for_match` の実物の出力（:22-28）: `’`→`’`、`‘`→`‘`（NFKC で変わらない）、`＇`→`'`、`．`→`.`、`－`→`-`、`´`(U+00B4)→`' ́'`（半角空白＋U+0301）、`` ` ``→`` ` ``。
- よって `_JOINABLE_WORD_RE = [a-z0-9.'‘’-]+` は、fold 後の ’ ‘ ' . - を正しく受ける。全角の英数字・記号も NFKC で半角になるので受ける。`´` と `` ` `` を含む語はつながない（L1）。
- 正規表現に入る文字はすべて `_is_code_char`（:171-173）を満たす（英数字か `_CODE_SEPARATOR_CHARS` :155-157）。よって、つないだ語は次のどちらかを必ず通る:
  - 英字を含み英数字3文字以上 → `_strict_code_pattern`（:177-202）。前後 `(?<![a-z0-9])`・`(?![a-z0-9])` と `_CODE_NOT_BEFORE_HYPHEN_DIGIT_RE`（:161）が効く。
  - 2文字以下か数字だけ → `_needs_boundary`（:57-59）→ `has_word_boundary`（:67-78。数字だけなら金額の守りも効く）。
  - 区切りの決まりを通らずに部分一致だけで当たる道は無い。
- 合成の例で、変更前と変更後の `_keyword_matches(strict_codes=True)` を比べた結果:

| 検索ワード | 照合する文 | 変更前 | 変更後 |
|---|---|---|---|
| `ALPHA BRAVO X'24` | `ALPHABRAVO X’24` | 外れ | 当たり |
| `7 series vol.1` | `7series Vol.1` | 外れ | 当たり |
| `ALPHA BRAVO X'24` | `ALPHABRAVOX24Z` | 外れ | 外れ |
| `ALPHA BRAVO X'24` | `ALPHABRAVO X’24-003` | 外れ | 外れ（ハイフン＋数字の守り） |
| `ALPHA BRAVO` | `ZALPHABRAVO` | 外れ | 外れ |
| `ALPHA BRAVO` | `alpha bravo` | 当たり | 当たり（今の分岐で当たる） |
| `20 24` | `2024` | 外れ | 当たり（L2） |
| `20 24` | `120245` | 外れ | 外れ |
| `A B` | `AB` | 外れ | 当たり（L2） |
| `X´24 ALPHA` | `X´24ALPHA` | 外れ | 外れ（L1） |

### (3) 呼び出し元との食い違い

- :290 `name_hit = bool(_keyword_matches(name_entry, ...))`: 真偽だけを使う。食い違い無し。name_entries は apply_name_only_works（backend/app/services/gemini_raw_copy_v102_product_first.py:207-225）で品番と同じ検索ワードを外した後の物で、つなぐ処理は外された後の検索ワードにだけ効く。
- :292・:295 `code_keyword = any(normalize_for_match(k) in index.code_values for k in keywords)`: `normalize_for_match` は空白を消すので、元の検索ワードを返しても、つないだ語を返しても同じ値になる。食い違い無し。
- 以下、:290・:292・:295・:326・:339 は /root/worktrees/salesanchor/release-keyword-joined-review1/backend/app/services/gemini_raw_copy_v102_product_first.py、:395・:396-399 は同じ場所の backend/app/services/extraction_judgement_svc.py の行。
- :395（match_product_g2 の :326 から strict_codes=True で呼ばれる）: `matched_keywords` に元の検索ワードが入り、:339 の `basis = f"SK:{keywords[0]}"` に元の検索ワードが出る。_g2_hits（:290-292）と同じ関数・同じ引数なので、候補と base の matched_keywords がずれることは無い。
- 記録の変化（食い違いではないが書き残す。L4）: つないで当たる商品は、今は :396-399 で `boundary_dropped` に入っている（folded=None の照合では語ごとの部分一致で当たるため）。変更後は候補側に移り、`match_boundary_dropped`（gemini_raw_copy_v102_product_first.py:977）から消える。

### (4) §7 の試験の例

- 「英数字の2語は当たる」の2例と「つないだ語にも区切りの決まり」の例は、上の表のとおり、変更前に落ち（または外れのまま）変更後に期待どおりになる形。そのまま使える。
- 「日本語の語はつながない」の例（検索ワード `サンプル ブック 20`、文 `サンプルブック`）は、文に `20` が無いので、つなぐかどうかに関係なく外れる。変更前・本案・案 B（どの2語でもつなぐ）のどれでも外れになり、日本語をつながない決まりを確かめられない（R1）。
- 「strict_codes=False は変わらない」の例（日本語2語を含む検索ワード）は、False の照合が語ごとの部分一致なので、日本語2語は今もつないだ文に当たる。False でつなぐ処理が誤って動いても結果が同じで、確かめられない（R1）。
- 確かめた区別できる例（どちらも手元で関数を呼んで確認）:
  - 検索ワード `サンプル 20`、文 `サンプル2024`、strict_codes=True: 変更前 外れ・本案 外れ・案 B 当たり（`サンプル20` が部分一致で当たり、`20` の区切りの決まりを素通りする）。recon §4 の雑誌付録の1件と同じ仕組み。
  - 検索ワード `7 series`、文 `7series`、strict_codes=False・folded あり: 変更前 外れ・本案 外れ。False でもつなぐ実装なら当たり（`7series` が部分一致で当たる）。

### (5) 除外ワード・品番の照合への影響

- design §3 は `_keyword_matches` の中の分岐と新しい関数だけで、`_excluded_keywords`（:338-366）・`_exclude_hit`・`_code_candidate_basis`（:233-243）・`_value_hits`（:216-230）・`_strict_code_pattern`（:177-202）は変えない。新しい関数は `_value_hits` を呼ぶだけで、lru_cache（:51・:176）の中身を書き換えない。
- 除外ワードは今のままなので、つないで当たった商品も除外ワードに当たれば今と同じく外れる（:409-412、gemini_raw_copy_v102_product_first.py:300）。影響無し。

### (6) 実装カードを書ける粒度か

- 変えるファイル・関数・分岐・試験の場所が決まっていて、コードもほぼそのまま書ける。R1 を直せば書ける。

## 直すこと

- R1: docs/handoff/keyword-joined-latin-words/design.md §7 の表の2行を、区別できる例に替える。
  - 「日本語の語はつながない」の行: 例を「検索ワード `サンプル 20` が strict_codes=True で文 `サンプル2024` に当たらない（つなぐ範囲を広げると当たる例）」に替える。
  - 「strict_codes=False の照合は変わらない」の行: 例を「検索ワード `7 series` が strict_codes=False・folded ありで文 `7series` に当たらない（False でもつなぐと当たる例）」に替える。「日本語2語を含む検索ワード」の書き方は消す。あわせて既存の False の試験が全部通ることは残す。

## 軽い指摘

- L1: `´`(U+00B4) は fold で「空白＋U+0301」になり、`` ` `` は正規表現に無いので、これらを含む語はつながない。外れが残るだけで誤りにはならない。design §3 の docstring に「´ ` を含む語はつながない」と1行足すとよい。
- L2: 数字どうし（`20 24`→`2024`）・1文字どうし（`A B`→`AB`）もつながる。区切りの決まりは効くので誤りの道は無いが、意味が変わる形。試算（recon §4）で外れ・別の品・候補増が0件なので止めはしない。試験に1本（数字だけの2語は前後が数字のとき当たらない、例 `20 24` と `120245`）を足すとよい。
- L3: `_joined_words_hit` は、当たらなかった2語以上の検索ワードごとに `fold_for_match` を語の数×2回呼ぶ（キャッシュ無し。fold_for_match :22 は lru_cache なし）。検索ワードは商品マスタの値なので、語がつなげるかの判定を `@lru_cache` 付きの小さな関数に分けると、`_normalize_value`（:51）と同じ扱いになる。
- L4: (3) の `boundary_dropped` から候補側へ移る記録の変化を、design §4 に1行書いておくと、反映後の数え（§9）で件数の動きを読み違えない。
- L5: 1回に1か所だけつなぐので、3語を全部つなぐ書き方（`A B C`→`ABC`）は当たらない。design の docstring に書いてあるとおりで、範囲外として §2 にも1行あるとよい。
