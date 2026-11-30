# 審査 — K5 の内訳を測る試し（recon・design・card 第1版）architect 1 回目

判定: **REVISE**

- recon §2 の表と §2 の箇条の数は、`r9-main.tsv` から全部そのまま再現できた。設計の向き（秒の 2 列＋係だけ考える量を下げる）も run_bin0.py の実物と合う。
- ただしカード 4a の列の足し方が書き出しの行（`run_bin0.py:1128-1135`）と secretary の行（`:512-518`）に触れておらず、書いたとおりに作ると tsv の列がずれるか `--target secretary` が落ちる。
- 止まる条件のうち、手順 3（値の一覧が無いとき）と 8d（回数の上限の見分け方と止め方）は実装役が判断できない。手順 7 は「守ること」と食い違う。

- 審査の形: 同じ会社の AI どうしの審査（設計・カードを書いた側と同じ会社の AI が読んだ）。
- 審査した物: `origin/release/ai-assistant-k5-probe` ba5d1b823 の `docs/handoff/ai-assistant/k5-speed/recon.md`・`design.md`・`card.md`・`raw/r9-ranked.txt`。
- 照らした物（同じ commit）: `docs/handoff/ai-assistant/bin0/run_bin0.py`・`test_run_bin0.py`・`README.md`・`out/r9-main.tsv`・`out/measure-b-r9.md`・`out/source-check-b.md`・`out/impl-report-b-r9.md`、`docs/handoff/ai-assistant/card-bin0b-r9.md`・`card-bin0b-r8.md`・`card-bin0b.md`。
- 読むだけ。製品のコード・DB・本番・secrets には触っていない。AI 会社へのログインはしていない。

## 見る点ごとの結果

### (1) recon §2 の表の再現 — ○

命令（`docs/handoff/ai-assistant/bin0/out/` で流した。組は 5 列目 `coordinator_role` が none か、24 列目 `k9_reasoning` が 0 か 1 以上か。秒は 11 列目）:

```
for g in none z pos; do awk -F'\t' -v g=$g 'NR>1{k=($5=="none")?"none":(($24+0)==0?"z":"pos"); if(k==g)print $11}' r9-main.tsv | sort -n | awk -v g=$g '{a[NR]=$1; if($1>5)o5++; if($1>8)o8++} END{m=(NR%2)?a[(NR+1)/2]:(a[NR/2]+a[NR/2+1])/2; printf "%s n=%d med=%s min=%s max=%s gt5=%d gt8=%d\n",g,NR,m,a[1],a[NR],o5,o8}'; done
```

結果:

```
none n=21 med=1.28 min=1.07 max=5.58 gt5=1 gt8=0
z n=37 med=4.50 min=3.59 max=6.22 gt5=3 gt8=0
pos n=11 med=5.48 min=4.82 max=9.53 gt5=10 gt8=1
```

`docs/handoff/ai-assistant/k5-speed/recon.md:18-20` の 3 行と全部一致。ほかの箇条も一致した:
- 5 列目の数: calendar 24・invoice 24・none 21。6 列目 `role_ok` の合計 69、8 列目 `retried` が 1 の件 0、18・19 列目が `-` 以外の件 0、24 列目が `-` の件 0。
- r3 の 3 回（`awk -F'\t' '$2=="r3"{print $1,$11,$12,$13,$24,$8}' r9-main.tsv`）: `1 5.58 727 9 0 0`／`2 1.48 727 9 0 0`／`3 1.13 727 9 0 0`。`recon.md:26` と一致。
- none の 21 件の `k9_reasoning` の合計 0（`recon.md:27`）。下書き 48 件の合計は 596。
- `recon.md:14` の行番号（`run_bin0.py:381`・`:384`・`:404`・`:422`）と `recon.md:32`（`:139` の body が model・provider・stream・messages だけ）は実物どおり。
- `raw/r9-ranked.txt` の 69 行は上の組分けと並びが合う（1 行目 e7・2 回目 9.53・reason=71 など、`recon.md:24` の値と一致）。

### (2) カード 4a と run_bin0.py の実物 — ×（R1）・秒の位置は L1

- `HEADER` は `docs/handoff/ai-assistant/bin0/run_bin0.py:52-58`。tsv の 1 行は HEADER と別に、`:1128-1135` の並べた list で書き出している。カード `card.md` 4a の 1（`docs/handoff/ai-assistant/k5-speed/card.md:36`）は HEADER だけを書き、`:1128-1135` に 2 つの値を足すことを書いていない → R1。
- `--target secretary` の行は `run_secretary_case` の `:512-518` で作り、そこに `coord_seconds`・`role_seconds` の鍵が無い。`:1128-1135` に `r["coord_seconds"]` を足すと、secretary の束（README 9 番 `docs/handoff/ai-assistant/bin0/README.md:35`、9 回目に `out/r9-secretary.tsv` を作った道）が KeyError で落ちる。試験（`test_run_bin0.py`）に secretary の件は無いので、試験では見つからない → R1。
- 指定なしのとき本文が今と変わらないか: body は `:139` の 1 か所で作り、`chat()` を呼ぶのは `:384`（まとめ役）・`:404`（係）・`:628`（K8 の invoice）・`:888`（probe）の 4 か所。`chat()` に既定値 None の引数を足し、None のときは body にキーを足さない形なら、今と 1 文字も変わらない。カード 4a の 3（`card.md:38`）はその形を指しているので ○。ただし「係の部屋（`ROLE_ROOMS`）への `chat()`」は字のとおりだと `:628`・`:888` も含む → L2。
- 秒の 2 列の位置:
  - `coord_seconds`: 「`:384` の前後」で一意に決まる（○）。
  - `role_seconds`: 「`:404`。やり直しを含む合計」は、(a) `:404` の呼び出し 1 回ごとの秒を足す、(b) `:402-421` の繰り返し全体（形の検査 `:416`・`schema_system()` のファイル読み `:131` を含む）の 2 通りに読める → L1。どちらでも作れて壊れないので L。
  - 小数 2 桁: `seconds` の書き方は `:1130` の `f"{r['seconds']:.2f}"`。`role_seconds` は `-` を取るので同じ書き方をそのまま使うと落ちる → L3。

### (3) 4b の試験が偽の Hermes で書けるか — ○

- `Fake` は POST の本文を `bodies`、道を `paths` に順に残す（`docs/handoff/ai-assistant/bin0/test_run_bin0.py:41-42`・`:94-95`）。4b の 1・2 は「`/p/coordinator/` の本文に無く、`/p/invoice/` の本文にだけある」を `paths` と `bodies` の組で書ける。
- 4b の 3 は `run_case`（`:129-134`）の戻りの dict で書ける。今の `run_case` は考える量の値を渡す口を持たないので、`run_hermes_case` に足す引数を `run_case` にも足すか、試験 9（`:215-223`）と同じく `run_bin0.main([...])` から流す形になる（どちらでも書ける）。
- 今の件数は `def test_` が 24（`grep -c '^def test_' test_run_bin0.py`）。4b の 4 と合う。冒頭の docstring（`:1`）にも「24 件」があり、カード 4c は README の件数だけを直す → L4。

docker の確かめ: この容器で `docker` は使え（Client 29.9.3、dockerd を起こした）、README の digest（`docs/handoff/ai-assistant/bin0/README.md:4`）で `docker pull` を 2 回流したが、2 回とも `429 Too Many Requests`（registry-1.docker.io の manifests）で取れなかった。**`/opt/hermes` の `api_server_request_options.py`・`api_server.py`・`agent/transports/codex.py` はこの審査では読めていない**。`reasoning_effort` が受け付ける値と送り口まで届くかは未確認のまま（`recon.md:41` と同じ）。`model_options` から `reasoning_effort` を拾うことは 9 回目の調べ（`docs/handoff/ai-assistant/bin0/out/source-check-b.md:17`・`:19`）に書かれている。

### (4) 手順 3 と 8d の止まる条件 — ×（R2・R3）

- 手順 3（`card.md:31`）の止まる条件は「1 の口が無い」「3 で届く行が無い」の 2 つだけ。設計 `design.md:32`（このファイルの `docs/handoff/ai-assistant/k5-speed/design.md` §3）は「値が無い・届かないなら止める」で、「値の一覧が無い」場合がカードに無い。手順 3 の 2 で「そのまま送る」（一覧が無い）と分かったとき、または一覧に none・minimal・low のどれも無いとき、「一番小さいもの」が決まらず実装役が先へ進めない → R2。「小さい」の並び（none＜minimal＜low）もカードに無い。
- 8d（`card.md:66`）:
  - 「`error_code` が回数の上限を示すもの・http 429 など」は、どの文字が上限を示すかが無い。`chat()` は 200 以外のとき、返事の `error.code` の文字か `http_<状態>` を入れる（`run_bin0.py:147-155`）。上限のときの `error.code` の文字は、どの記録にも無い（未確認）。「など」では実装役が○×を決められない。
  - 「その組の残りは流さず止まる」: 台本は 1 回の命令で 69 件を流し、誤りの行があっても止まらず、最後は 0 を返す（`run_bin0.py:1118-1136`・`:1163`）。8c の「終了コードが 0 でなければ」は誤りの行では動かない。途中で止める道（流れている命令をどう止めるか、あるいは組の終わりに tsv を見て判定するか）がカードに無い。
  - 組 B だけで値が AI 会社に断られる（上限ではない 4xx）場合の扱いも無い。
  → R3。

### (5) 設計 §2 の T1〜T4 を tsv の列だけで決められるか — ○（言葉の直しは L5・L6）

- T1〜T3 は列で決められる。「下書き」を 5 列目 `coordinator_role` が calendar・invoice の行と読むか、4 列目 `expected` が invoice・event の行と読むかで数が変わりうるが、T3 が K1 69/69 を求めるので、T3 が ○ のときは両者が同じ 48 件になり、試しの成立の○×は一つに決まる。
- T2 の「係の考える量（`k9_reasoning`）」は、実物ではその件で使った全部の会話（まとめ役も含む）の `reasoning_tokens` の合計（`run_bin0.py:435`・`:470-471`・`:497`）。まとめ役は組 A・B で変えないので比べは成り立つが、名前が違う → L5（recon §2 の表の見出し `recon.md:19-20` も同じ）。`k9_reasoning` が `-` の行の扱い（合計に入れるか）も T2 に無い → L5 に含める。
- T4 は 11 列目 `seconds` と 5 列目で決められる → L6 で列を書き足す。

### (6) 9 回目の手順を指す所 — 実在 ○・食い違い 1 つ（R4）

| card.md | 指す先 | 実物 | 結果 |
|---|---|---|---|
| 手順 2（`card.md:22`） | card-bin0b-r9.md 手順 2（`:20-22`）→ r8 手順 2（`card-bin0b-r8.md:20-22`）→ card-bin0b.md 手順 2（`:35-37`）→ card-bin0a.md 手順 2 | あり。版の止まる条件も同じ | ○ |
| 手順 5（`card.md:51`、9 回目の手順 4） | r9 手順 4（`card-bin0b-r9.md:66-68`）→ r8 手順 4（`card-bin0b-r8.md:64-66`） | あり。見込み 31 行・違えば止まる。生の出力の名前が `raw/r9-4-texts.txt` | ○（名前は L7） |
| 手順 6（`card.md:55`） | r9 手順 6（`:89-91`）→ r8 6a〜6d（`card-bin0b-r8.md:81-86`） | あり | ○ |
| 手順 7（`card.md:59`） | r9 手順 7（`:93-95`）→ r8 手順 7（`card-bin0b-r8.md:88-90`）→ card-bin0b.md 6a〜6f（`:72-79`） | あり。順（invoice → coordinator → calendar）と置き場 `bin0/out/login-code.txt` は合う | **食い違い（R4）** |
| 手順 10（`card.md:80`、9 回目の手順 12） | r9 手順 12（`:118-120`）→ r8 手順 12（`card-bin0b-r8.md:113-115`）→ card-bin0b.md 10a〜10d（`:111-116`） | あり。logout は 9 回目の実績（`bin0/out/impl-report-b-r9.md:21`）と合う | ○（L8） |

R4 の中身: `docs/handoff/ai-assistant/bin0/out/login-code.txt` は今の枝にすでにある（`git archive ba5d1b823` の中にある）。カードの「担当」（`card.md:5`）は触ってよい所を run_bin0.py・test_run_bin0.py・README.md と `k5-speed/` だけに限り、「守ること」（`card.md:11`）は `bin0/out/` の既存のファイルを書き換えないと書く。手順 7 は同じファイルに番号を書いて commit・push せよと言うので、3 つが同時に守れない。

## 直すこと（R）

- **R1** `docs/handoff/ai-assistant/k5-speed/card.md` 4a の 1・2（`card.md:36-37`）: 「`HEADER`（`run_bin0.py:52-58`）の最後と、tsv の 1 行を書き出す list（`:1128-1135`）の最後の両方に、同じ順で `coord_seconds`・`role_seconds` を足す」「`run_secretary_case` の行（`:512-518`）には両方 `-` を入れる」と書き足す。4b に「`--target secretary` の行でも列の数が HEADER と同じ」を 1 件足すか、少なくとも 4a に secretary の行を書く。
- **R2** `card.md` 手順 3 の止まる条件（`card.md:31`）に「手順 3 の 2 で受け付ける値の一覧が無い（そのまま送る）とき、または一覧に none・minimal・low のどれも無いときも `NEEDS_DECISION: reasoning_effort の値が決まらない` で止まる（ログインしない）」と、「小さい順は none＜minimal＜low」を足す。`design.md:32` の言い方と合わせる。
- **R3** `card.md` 8c・8d（`card.md:65-66`）を、tsv の列で決まる形にする。例: 「各組が終わったら（途中で止めない）、18 列目 `http_status` が 429 の行、または 19 列目 `error_code` が `-` 以外の行を数える。1 行でもあれば次の組は流さず止まる。429 なら `BLOCKED: 回数の上限（組 A/B・何件目）`、それ以外なら `NEEDS_DECISION: 組 A/B の誤り（error_code の種類と件数）`」。途中で止める形にするなら、台本に止める口（例: 誤りの行が出たら終了コード 3 で抜ける）を 4a に足し、4b に試験を足す。8c の「終了コードが 0 でない」は台本が起きる前の誤りだけで出ることも書く。
- **R4** `card.md` の「担当」（`card.md:5`）と「守ること」（`card.md:11`）に「ただし手順 7 の `docs/handoff/ai-assistant/bin0/out/login-code.txt` は書き換えてよい（その 1 ファイルだけ）」を足す。あるいは手順 7 の置き場を `k5-speed/out/login-code.txt` に替え、PO と Opus に見る場所が替わったことを伝える行を足す。

## 軽い指摘（L）

- **L1** `card.md` 4a の 2（`card.md:37`）: `role_seconds` は「`:404` の文の直前と直後の `time.monotonic()` の差を、やり直しの 2 回分足したもの（`schema_system()` の読みは含む・形の検査は含まない）」のように 1 通りに書く。
- **L2** `card.md` 4a の 3（`card.md:38`）: 指定を付けるのは `run_hermes_case` の `:404` だけ（K8 の `:628`・probe の `:888` には付けない）と書く。
- **L3** `card.md` 4a の 2: 「数のときは `:.2f`、`-` のときはそのまま」と書く。4a の 4 の `role_seconds_max` も、全部 `-` のときは `-` と書く。
- **L4** `card.md` 4c（`card.md:45`）: `test_run_bin0.py:1` の docstring の件数も直す、を足す。
- **L5** `recon.md:19-20`・`:22`・`:24-25` と `design.md:17`（T2）: `k9_reasoning` は「その件の全部の会話（まとめ役＋係）の `reasoning_tokens` の合計」（`run_bin0.py:470-471`・`:497`）と書き直す。T2 に「`-` の行が 1 件でもあれば T2 は判定しない」などの扱いを足す。
- **L6** `design.md:16-19`（T1・T4）: 「下書き」は 5 列目 `coordinator_role` が calendar・invoice の行、と列で書く。T1 の「48 件×2 組」は K1 69/69 のときの数と書く。
- **L7** `card.md` 手順 5（`card.md:51`）: 9 回目の手順 4 の生の出力名 `raw/r9-4-texts.txt` を、このカードでは `k5-speed/out/raw/k5-5-texts.txt` にする、と書く（`card.md:11` の `k5-` の決まりと合わせる）。
- **L8** `card.md` 手順 10（`card.md:80`）: logout は部屋ごとに `docker exec -u hermes bin0-run hermes -p <部屋> auth logout openai-codex` の形で書く（`-p` が無いと 3 部屋の区別が字の上で付かない）。9 回目の手順 12 の 10a（`card-bin0b.md:113`、触ったのが `bin0/` の中だけ）は今回 `k5-speed/` を足すので当てはまらない、とも書く。
- **L9** `card.md` 8a（`card.md:63`）: 出力の置き場を `docs/handoff/ai-assistant/k5-speed/out/k5-a-main.tsv` のように枝の頭からの道で書く（README 6 番は `cd backend` してから流すので、短い道だと置き場がずれる）。
- **L10** 9 回目の 9e（`card-bin0b-r9.md:104`、`k9_ok` が `-` の件の扱い）を今回も使うか書く。

## 確かめられなかったこと

- 完成品 `/opt/hermes` の中（`reasoning_effort` の値の一覧と openai-codex の送り口）: `docker pull` が 2 回とも 429 で、読めていない。手順 3 で実装役が確かめる前提のまま。
