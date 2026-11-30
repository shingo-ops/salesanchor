# 実装カード: 秘書の速さ（K5）の内訳を測る（組 A・組 B 各 69 件）第2版

- 設計: [design.md](design.md)（docs/handoff/ai-assistant/k5-speed/design.md）。事実: [recon.md](recon.md)。審査: [review-architect-1.md](review-architect-1.md) の R1〜R4・L1〜L10 を第2版で直した。
- 前の手順の正本: [../card-bin0b-r9.md](../card-bin0b-r9.md) と、そこから指す [../card-bin0b-r8.md](../card-bin0b-r8.md)・[../card-bin0b.md](../card-bin0b.md)。下で「9回目の手順 N」と書いたら、その手順の形をそのまま使う。
- 担当: クラウドの Sonnet。触ってよいのは `docs/handoff/ai-assistant/bin0/run_bin0.py`・`docs/handoff/ai-assistant/bin0/test_run_bin0.py`・`docs/handoff/ai-assistant/bin0/README.md` と `docs/handoff/ai-assistant/k5-speed/` の中だけ。**例外は手順 7 の `docs/handoff/ai-assistant/bin0/out/login-code.txt` の 1 ファイル（書き換えてよい）**。製品コード・DB・本番・CI は触らない。
- 枝: `release/ai-assistant-k5-probe`。作業場所は `bash scripts/new-worktree.sh` で作った場所（clone のまま commit しない）。

## 守ること（全手順）

- 9回目のカードの「守ること」をそのまま守る。鍵の値・ログインの札の中身・頼みの文・答えの中身を、画面・報告・commit に出さない。
- 生の出力は `docs/handoff/ai-assistant/k5-speed/out/raw/` に 1 手順 1 ファイル・200 行まで。名前は `k5-` で始める。`bin0/out/` の中の既存のファイルは、`login-code.txt` の 1 ファイルのほかは書き換えない。
- 完成品は README に書いた digest のもの（Hermes Agent v0.23.4）だけを使う。
- 下の道は、ことわりが無ければ枝の頭（リポジトリの最上位）からの道。

## やること（この順）

### 1. 作業場所

`git switch` で枝 `release/ai-assistant-k5-probe` の最新に合わせる。HEAD が `origin/release/ai-assistant-k5-probe` と同じ番号であることを確かめる。

### 2. Docker と完成品

9回目の手順 2 と同じ。`hermes --version` が `Hermes Agent v0.23.4` でなければ止まる。`docker pull` が 429（取りすぎ）で失敗したら、5 分あけて 3 回まで流し直す。3 回とも駄目なら `BLOCKED: docker pull 429` で止まる。

### 3. 先にソースを読む（ログインの前・読むだけ）

完成品の `/opt/hermes` を、9回目までと同じ形（`docker create` → `docker cp`）で読み、次の 3 つを `ファイル:行` つきで `docs/handoff/ai-assistant/k5-speed/out/raw/k5-3-source.txt` に書く。
1. 頼みの本文のどのキーに `reasoning_effort` を入れると拾われるか（`gateway/platforms/api_server.py:283-307`・`:1843-1862`、`api_server_request_options.py:11-60`）。
2. `reasoning_effort` が受け付ける値の一覧（受け付けない値をどう扱うか: 捨てる・誤りで返す・そのまま送る）。
3. openai-codex の送り口（`agent/transports/codex.py` など）で、その値が AI 会社への頼みのどのキーになるか。

組 B の値の決め方: 2 の一覧のうち、小さい順 `none` ＜ `minimal` ＜ `low` で最初にあるもの。報告に書く。

止まるとき（どれもログインしない）:
- 1 の口が無い → `NEEDS_DECISION: reasoning_effort の口が無い`。
- 2 で一覧が無い（値を調べずにそのまま送る）、または一覧に `none`・`minimal`・`low` のどれも無い → `NEEDS_DECISION: reasoning_effort の値が決まらない`。
- 3 で届く行が見つからない → `NEEDS_DECISION: reasoning_effort が送り口に届かない`。

### 4. 道具を直す

- (4a) `docs/handoff/ai-assistant/bin0/run_bin0.py`:
  1. 列を 2 つ足す。`HEADER`（`:52-58`）の最後と、tsv の 1 行を書き出す list（`:1128-1135`）の最後の両方に、同じ順で `coord_seconds`・`role_seconds` を足す。並びの途中には入れない。今の列の意味は変えない。
  2. `run_hermes_case`（`:369`）で:
     - `coord_seconds` = `:384` の `chat()` の文の直前と直後の `time.monotonic()` の差。
     - `role_seconds` = `:404` の `chat()` の文の直前と直後の `time.monotonic()` の差を、やり直しを含めて呼んだ回数ぶん足したもの（`schema_system()` の読みは引数の中なので含む。`:416` の形の検査は含まない）。係を呼ばない件は `-`。
     - `seconds`（`:381`・`:422`）は今の形のまま。
  3. `run_secretary_case` の行（`:512-518`）には `coord_seconds`・`role_seconds` を両方 `-` で入れる（`--target secretary` が落ちないため）。
  4. 書き出しは、数のときは `seconds`（`:1130`）と同じ `:.2f`、`-` のときはそのまま。
  5. 引数 `--role-reasoning-effort <値>` を足す。`chat()`（`:134`）に既定値 `None` の引数を足し、`None` のときは body（`:139`）にキーを足さない（今と 1 文字も変わらない本文）。値の通し方は 1 通り: `run_hermes_case`（`:369`）に既定値 `None` の引数を足し、`main` の呼び出し（`:1121-1122`）から渡し、`run_hermes_case` の中では `:404` の呼び出しにだけ渡す。まとめ役の `:384`・K8 の `:628`・probe の `:888` には渡さない。キーの形は手順 3 の 1 で確かめた形。
  6. 標準エラーの最後のまとめに、`coord_seconds_max`・`role_seconds_max`（全部 `-` なら `-`）・`role_reasoning_effort=<値|->` を足す。
- (4b) `docs/handoff/ai-assistant/bin0/test_run_bin0.py` に試験を足す（偽の Hermes で。`Fake` の `paths` と `bodies` の組で見る）:
  1. 指定が無いと、どの部屋の本文も鍵が `model`・`provider`・`stream`・`messages` の 4 つだけ（`run_bin0.py:139` と同じ）。
  2. 指定があると、手順 3 の 1 で確かめた鍵の道（例: `model_options` の中）に値があることを入れ子の場所で見る。係の部屋（`/p/invoice/`・`/p/calendar/`）の本文にだけ付き、`/p/coordinator/` の本文は 1 の 4 つの鍵だけ。試験は `run_case`（`test_run_bin0.py:129-134`）に同じ既定値 `None` の引数を足して使う。
  3. 下書きの件は `coord_seconds`・`role_seconds` の両方が数、下書き以外は `role_seconds` が `-`。
  4. `main([...])` から流した tsv の各行の列の数が `HEADER` の列の数と同じ。
  5. 今の 24 件は変えずに全部通る。
- (4c) 件数の書き直し: `docs/handoff/ai-assistant/bin0/README.md` の「置いたもの」の `test_run_bin0.py` の件数と、`test_run_bin0.py:1` の docstring の件数。直した後は 28 件（今の 24 件＋4b の 1〜4 の 4 件。4b の 5 は今の件が通ることなので数に入れない）で、README・docstring・`def test_` の数をそろえる。README の 6 番の命令の後に `--role-reasoning-effort` の 1 行を足す。
- (4d) 試験を流す: `cd backend && PYTHONPATH=. uv run --no-project --with httpx==0.28.1 --with pydantic==2.10.6 --with jsonschema==4.23.0 --with pyyaml==6.0.2 --with pytest==8.3.4 pytest ../docs/handoff/ai-assistant/bin0/test_run_bin0.py -q > ../docs/handoff/ai-assistant/k5-speed/out/raw/k5-4-pytest.txt 2>&1`（9回目の 3e＝8回目の 3g と同じ命令）。全部 passed でなければ直して流し直す（3 回まで。越えたら止まる）。`backend/uv.lock` ができたら commit に入れない。
- (4e) commit・push（題 `docs(ai-assistant): K5 の内訳を測る道具（秒の 2 列と考える量の指定）`）。

### 5. 頼みの文のファイル

9回目の手順 4 と同じ（見込み 31 行・違えば止まる）。生の出力の名前は `docs/handoff/ai-assistant/k5-speed/out/raw/k5-5-texts.txt`。

### 6. 本物の置き場を作って起こす

9回目の手順 6 と同じ。手順 5 の最初の対照（作り物の AI）はしない（9回目で済み。今回直すのは頼みの本文のキー 1 つと秒の記録だけで、試験 4b で確かめる）。

### 7. ログイン（PO が別の画面で打つ）

9回目の手順 7 と同じ（invoice → coordinator → calendar。番号は部屋ごとに `docs/handoff/ai-assistant/bin0/out/login-code.txt` の 1 ファイルだけを書き換えて commit・push）。

### 8. 束を流す（同じ容器で A → B の順・あいだに別の頼みを流さない）

- (8a) 組 A: README 6 番の命令（`cd backend` してから流す。`--target hermes --set main --container bin0-run --model openai-codex/gpt-5.6-terra` はすでに含む）の `--keys-file` だけを `/tmp/bin0-secrets/keys.json` に替え、標準出力を `../docs/handoff/ai-assistant/k5-speed/out/k5-a-main.tsv`、標準エラーを `../docs/handoff/ai-assistant/k5-speed/out/k5-a-main.err` に置く。
- (8b) 組 A が終わったら（途中では止めない）、tsv の 18 列目 `http_status` と 19 列目 `error_code` を数え、命令と結果を `k5-speed/out/raw/k5-8-errors-a.txt` に置く（注: 1 件の中で 1 回目が 429・やり直しが別の誤りだと 18 列目は後の値になる（`run_bin0.py:409-411` は上書き）。そのときは下の 2 つ目で止まる。どちらでも止まるので害は無い）:
  - 18 列目が `429` の行が 1 行でもある → 組 B は流さない。`BLOCKED: 回数の上限（組 A・何件目）`。
  - それ以外で 19 列目が `-` 以外の行が 1 行でもある → 組 B は流さない。`NEEDS_DECISION: 組 A の誤り（error_code の種類と件数）`。
- (8c) 組 B: 8a に `--role-reasoning-effort <手順 3 の値>` を足し、置き場を `k5-b-main.tsv`・`k5-b-main.err` にする。終わったら 8b と同じ数えを `k5-8-errors-b.txt` に置き、同じ決まりで止まる（「組 B」と書く）。
- (8d) 命令の終了コードが 0 でない（台本が起きる前の誤り。1 件ごとの誤りでは 0 のまま）とき: tsv に件の行が 1 行でも出ていたら流し直さず `BLOCKED: 組 A/B が途中で落ちた（何件目）` で止まる（使える回数を倍使わないため）。流し直すのは件の行が 0 のときだけで、1 回だけ。2 回とも駄目なら止まる。
- (8e) `k9_ok` が `-` の件の扱いは 9回目の 9e と同じ（束は最後まで流す。K9 は今回は測らないので、件数だけ表に書く）。
- K4・K8・後始末の詰め直し（`--set compact`）・K6・K7 は今回は測らない。

### 9. 結果の表

`docs/handoff/ai-assistant/k5-speed/out/measure-k5.md` に次を書く（数は tsv から数える。命令は `k5-speed/out/raw/k5-9-count.txt`）。「下書き」は 5 列目 `coordinator_role` が `calendar`・`invoice` の行、「下書き以外」は `none` の行。
- 表 1（設計の T4）: 組ごと・種類ごとの件数・中央値・最長・5 秒超の件数・8 秒超の件数（11 列目 `seconds`）。
- 表 2（T1）: 組ごとに、`coord_seconds` と `role_seconds` の中央値・最長と、`-` 以外の件数。下書き以外の最長の 1 件と、下書きの最長の 1 件について、`coord_seconds`・`role_seconds`・`k9_reasoning` を並べる。
- 表 3（T2）: 組ごとの下書きの `k9_reasoning` の合計と、1 以上の件数と、`-` の件数。
- 表 4（T3）: 組ごとの K1・K2・K3（9回目と同じ数え方）。
- 合否の言葉は書かない（T1〜T3 の判定と T4 の使い方は Opus が決める）。

### 10. 後片付け

9回目の手順 12 の後片付けと同じ。ログアウトは部屋ごとに `docker exec -u hermes bin0-run hermes -p <部屋> auth logout openai-codex`（invoice・coordinator・calendar の 3 回）→ `bin0-run` 容器・`bin0-data` volume を消す → `/tmp/bin0-secrets/` の鍵のファイルを 1 つずつ `rm` して `rmdir` → `/tmp/bin0-fixed/config.yaml` と `/tmp/bin0-texts.txt` を `rm`。鍵の値とログインの札の値が `docs/handoff/ai-assistant/k5-speed/` と `docs/handoff/ai-assistant/bin0/` の中に 0 件であることを確かめる（9回目の 10a の「触ったのは `bin0/` だけ」は、今回 `k5-speed/` も触るので両方を見る）。`login-code.txt` は `使用済み（UTC の時刻）` の 1 行にしてから commit・push（題 `docs(ai-assistant): K5 の内訳の測り（組 A・組 B 各 69 件）`）。

## 止まるとき・終わるとき

- 9回目のカードと同じ。加えて手順 2・3・8b・8c の止まるとき。
- 報告は `docs/handoff/ai-assistant/k5-speed/out/impl-report-k5.md`。最後の返事の 1 行は `DONE: <sha>` か、報告と同じ `BLOCKED:`・`NEEDS_DECISION:` の行。

END OF CARD
