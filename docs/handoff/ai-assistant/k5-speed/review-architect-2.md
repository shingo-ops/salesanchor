# 審査 — K5 の内訳を測る試し（card 第2版・design・recon）architect 2 回目

判定: **APPROVE**

- 1 回目の R1〜R4・L1〜L10 は、14 件すべてカード第2版（と design・recon）で直っている（下の表）。
- 4a の 1〜6 が指す行は run_bin0.py の実物と全部合う。8b の 18 列目 `http_status`・19 列目 `error_code` は HEADER の位置どおりで、まとめ役の誤り（`:388-390`）も係の誤り（`:409-411`）も同じ 2 列に入る。新しい 2 列は最後に足すので 18・19 列目はずれない。
- 4b の 1〜5 は今の `Fake` で書ける。残る迷い所は試験 4b の 1 の確かめ方など軽いものだけ（L1〜L6）で、直さないと作れない・壊れる物は見つからなかった。

- 審査の形: 同じ会社の AI どうしの審査（設計・カードを書いた側と同じ会社の AI が読んだ）。
- 審査した物: `origin/release/ai-assistant-k5-probe` 82e6b8ba0 の `docs/handoff/ai-assistant/k5-speed/card.md`（第2版）・`design.md`・`recon.md`。1 回目の審査は同じ所の `review-architect-1.md`。
- 照らした物（同じ commit）: `docs/handoff/ai-assistant/bin0/run_bin0.py`・`test_run_bin0.py`・`README.md`・`out/r9-main.tsv`・`out/r9-main.err`、`docs/handoff/ai-assistant/card-bin0b-r9.md`・`card-bin0b-r8.md`・`card-bin0b.md`。
- 読むだけ。製品のコード・DB・本番・secrets には触っていない。AI 会社へのログインはしていない。docker pull は今回試していない（完成品 `/opt/hermes` の中は未確認のまま）。

## (1) 1 回目の指摘が直っているか

| 指摘 | 1 回目の中身（短く） | 第2版の場所 | 結果 |
|---|---|---|---|
| R1 | HEADER と書き出しの list の両方に足す・secretary の行 | `docs/handoff/ai-assistant/k5-speed/card.md:42`（HEADER `:52-58` と list `:1128-1135` の最後に同じ順）・`card.md:47`（`:512-518` に両方 `-`） | ○ |
| R2 | 値の一覧が無い・どれも無いときの止まり、小さい順 | `card.md:32`（none＜minimal＜low）・`card.md:36`。`design.md:27` も同じ言い方 | ○ |
| R3 | 誤りの見分けを tsv の列で・止め方 | `card.md:76-79`（組の終わりに 18・19 列目を数える）・`card.md:80`（終了コードは 1 件ごとの誤りでは 0） | ○（言葉の補いは L4） |
| R4 | login-code.txt の例外 | `card.md:5`・`card.md:11`・`card.md:71` | ○ |
| L1 | role_seconds を 1 通りに | `card.md:45` | ○ |
| L2 | 指定は `:404` だけ | `card.md:49`（`:384`・`:628`・`:888` には渡さない） | ○ |
| L3 | `:.2f` と `-`、`role_seconds_max` | `card.md:48`・`card.md:50` | ○ |
| L4 | docstring の件数 | `card.md:57` | ○ |
| L5 | k9_reasoning の意味・`-` の扱い | `recon.md:22`・`design.md:17` | ○ |
| L6 | 下書きを列で・48 件×2 組の条件 | `design.md:16`・`design.md:19`・`card.md:86` | ○ |
| L7 | 生の出力名 | `card.md:63`（`k5-speed/out/raw/k5-5-texts.txt`） | ○ |
| L8 | logout の `-p`・10a の読み替え | `card.md:95` | ○ |
| L9 | 置き場を枝の頭からの道で | `card.md:75`（`../docs/handoff/ai-assistant/k5-speed/out/…`。`cd backend` の後なので `../` で合う） | ○ |
| L10 | 9e の扱い | `card.md:81` | ○ |

## (2) 直しで新しく壊れた所が無いか

### 4a の 1〜6 と run_bin0.py の実物

| 4a | カードが指す所 | 実物（`docs/handoff/ai-assistant/bin0/run_bin0.py`） | 結果 |
|---|---|---|---|
| 1 | `HEADER`（`:52-58`）・書き出しの list（`:1128-1135`） | `:52-58` が HEADER（29 列）。`:1128-1135` が tsv 1 行の list で、最後は `*[r[f] for f in K9_FIELDS]`（`:1134`）。どちらも最後に足せば 30・31 列目になる | ○ |
| 2 | `run_hermes_case`（`:369`）・`:384`・`:404`・`:416`・`:381`・`:422` | `:369` が定義、`:384` がまとめ役の `chat()`、`:404` が係の `chat()`（引数に `schema_system()`）、`:416` が形の検査、`:381` が時計の始め、`:422` が止め | ○ |
| 3 | `run_secretary_case` の行（`:512-518`） | `:505` が定義、`:512-518` が row の dict | ○ |
| 4 | `seconds`（`:1130`）の `:.2f` | `:1130` が `f"{r['seconds']:.2f}"` | ○ |
| 5 | `chat()`（`:134`）・body（`:139`）・`:628`・`:888` | `:134` が定義、`:139` が body（model・provider・stream・messages だけ）。`:628` は K8 の invoice、`:888` は probe の `chat()` | ○ |
| 6 | 標準エラーの最後のまとめ | `:1145-1162` | ○ |

- tsv を列番号で読む所がほかに無いか: `split("\t")` は `:261`・`:271`（設定の確かめ）・`:723`・`:760`（K7）だけで、`--set main` の tsv は読まない。列を最後に 2 つ足しても、台本の中で読み違える所は無い。
- 9 回目の tsv の形: `docs/handoff/ai-assistant/bin0/out/r9-main.tsv` は見出しを含め 70 行、69 行すべて 29 列（`awk -F'\t' 'NR>1{print NF}' r9-main.tsv | sort | uniq -c` → `69 29`）。

### 8b・8c の列番号とまとめ役の誤り

- 見出しの 18 列目は `http_status`、19 列目は `error_code`（`head -1 r9-main.tsv | awk -F'\t' '{print $18,$19}'` → `http_status error_code`。HEADER `:55` の 3・4 個目）。5 列目 `coordinator_role`・11 列目 `seconds`・24 列目 `k9_reasoning` も見出しと合う。
- まとめ役の誤り: `:388-390` で `row["http_status"]`（状態が無ければ `-`）と `row["error_code"]` に入る。係の誤りは `:409-411` で同じ 2 つの鍵に入る。書き出しは `:1132` の 1 か所なので、どちらの誤りも 18・19 列目に入る。
- 429 のとき: `chat()` は 200 以外で `ChatResult(resp.status_code, code, …)` を返す（`:147-155`）ので、18 列目は `429`、19 列目は返事の `error.code` の文字か `http_429`。8b の 1 つ目の決まりで拾える。時間切れ・つながらないは 18 列目 `-`・19 列目 `timeout`／`unreachable`（`:143-146`）、200 で `finish_reason` が error のときは 18 列目 `200`・19 列目 `finish_error`（`:162-163`）で、どれも 8b の 2 つ目の決まりで拾える。
- 9 回目の命令との合い方: `r9-main.err` の 1 行目は `rules_count=0` で、カード 8a も `--rules` を付けない。`--rounds` の既定は 3（`:1017`）で 23 件×3＝69 件（`r9-main.tsv` の 3 列目: event 24・invoice 24・rule 9・unknown 12）。

### 新しく見つけた食い違い（どれも作れる・壊れない）

- `design.md:40`（§5）は「上限の返事が出たら、その組を止めて残りを流さない」のまま。カード `card.md:76` は「途中では止めない」に替わった → L3。
- `card.md:80`「終了コードが 0 でない（台本が起きる前の誤り）」: 終了コード 2 を返すのは束の前の検査（`:1057-1112`）だけで、1 件ごとの誤りでは最後に 0（`:1163`）は実物どおり。ただし束の途中で捕まえていない例外が出たとき（台本は 1 件ずつの例外を捕まえていない: `:1118-1136`）も 0 以外で抜け、tsv は途中まで残る。その例外が実際に起きうるかは未確認 → L4。

## (3) 4b の 1〜5 が Fake で書けるか

- 4b の 1・2: `Fake` は POST の本文を `bodies`、道を `paths` に同じ順で残す（`docs/handoff/ai-assistant/bin0/test_run_bin0.py:94-95`）。部屋は道の `/p/<部屋>/` で分かる（`:91`）。書ける。○
- 4b の 3: `run_case`（`:129-134`）の戻りの dict の `coord_seconds`・`role_seconds` で書ける。下書きは `fake.replies` に `{"role":"invoice"}`（試験 1 `:138`）、下書き以外は `{"role":"none"}`（試験 2 `:145`）の形がすでにある。○
- 4b の 4: 試験 9（`:215-225`）と同じく `run_bin0.main([...])` を `--base-url fake.url` で流し、`capsys` の標準出力の各行の列の数を `len(run_bin0.HEADER)` と比べられる。○
- 4b の 5: 今の `def test_` は 24（`:137`〜`:489`、`test_1`〜`test_24`）。○
- 2 の「指定がある」を渡す口が `run_case` に無い（`:129-134`）。`run_case` に引数を足すか、`main([...])` から流すか、カードに無い → L2（どちらでも書ける）。
- Fake は POST をいつも 200 で返す（`:98`）ので、8b の 429 の見分けは試験に無い。カードもそれを求めていないので問題にしない。

## (4) 実装役が迷う所

- 4b の 1 の確かめ方（L1）: 手順 3 の 1 で口が `model_options` の中（`recon.md:31`）なら、「本文に `reasoning_effort` が無い」を最上位の鍵だけで見ると、作りが間違っていても通る。design の守り手（`design.md:56`）は「body に `model_options` が無い」と書いている。
- 引数の通し方（L2）: 4a の 5 は「値を渡すのは `:404` だけ」と書くが、`main` → `run_hermes_case`（呼び出しは `:1121-1122`）→ `:404` と通すことは字に無い。読めば分かる程度。
- 8a の命令（L5）: README 6 番（`docs/handoff/ai-assistant/bin0/README.md:32`）はすでに `--target hermes --set main --container bin0-run --model openai-codex/gpt-5.6-terra --keys-file $S/keys.json` を含む。カード 8a はそれに同じ引数を「付け」と書くので、二重に付けるのか、`--keys-file` と出力先を替えるだけなのか迷う（argparse は後の値が勝つので、二重でも壊れない）。

## 直すこと（R）

なし。

## 軽い指摘（L）

- **L1** `docs/handoff/ai-assistant/k5-speed/card.md:52`（4b の 1）: 「指定が無いと、どの部屋の本文も鍵が `model`・`provider`・`stream`・`messages` の 4 つだけ（`run_bin0.py:139` と同じ）」と書く。4b の 2 も「手順 3 の 1 で確かめた鍵の道（例: `model_options` の中）に値がある」と、入れ子の場所で見ることを書く。
- **L2** `card.md:49`（4a の 5）と `card.md:53`（4b の 2）: 「`run_hermes_case` に既定値 `None` の引数を足し、`main` の `:1121-1122` から渡す」「試験は `run_case`（`test_run_bin0.py:129-134`）に同じ引数を足して使う」と 1 通りに書く。
- **L3** `docs/handoff/ai-assistant/k5-speed/design.md:40`（§5）: 「上限の返事が出たら、その組は最後まで流してから数え、次の組を流さない（カード 8b）」に合わせる。
- **L4** `card.md:80`（8d）: 「0 以外で抜け、tsv に件の行が 1 行でも出ていたら流し直さず `BLOCKED: 組 A/B が途中で落ちた（何件目）` で止まる（使える回数を倍使わないため）。流し直すのは件の行が 0 のときだけ」と書く。あわせて 8b の注: 1 件の中で 1 回目が 429・2 回目が別の誤りだと 18 列目は後の値になる（`run_bin0.py:409-411` は上書き、成功しても戻さない）ので、429 が見えず `NEEDS_DECISION` 側で止まることがある。どちらでも止まるので害は無い、と 1 行書くと迷わない。
- **L5** `card.md:75`（8a）: README 6 番の命令がすでに含む引数を書き直さず、「README 6 番の命令の `--keys-file` を `/tmp/bin0-secrets/keys.json` に、出力先を `../docs/handoff/ai-assistant/k5-speed/out/k5-a-main.tsv`・`.err` に替える」と書く（または命令を 1 行全部書く）。
- **L6** `card.md:57`（4c）: 書き直した後の件数（今の 24 件＋4b の 1〜4 の 4 件＝28 件。4b の 5 は今の件が通ることなので数に入れない、と読める）を書くと、README・docstring・`def test_` の数を同じに揃えやすい。

## 確かめられなかったこと

- 完成品 `/opt/hermes` の中（`card.md:28-30` の行番号、`reasoning_effort` の値の一覧、openai-codex の送り口）: 今回は docker pull を試していないので未確認。カード手順 3 で実装役が確かめ、無ければログインの前に止まる形（`card.md:34-37`）になっている。
- 束の途中で捕まえていない例外が実際に出うるか（L4）: 未確認。
