# 実装カード: 秘書の速さ（K5）の内訳を測る（組 A・組 B 各 69 件）

- 設計: [design.md](design.md)（docs/handoff/ai-assistant/k5-speed/design.md）。事実: [recon.md](recon.md)。
- 前の手順の正本: [../card-bin0b-r9.md](../card-bin0b-r9.md) と、そこから指す [../card-bin0b-r8.md](../card-bin0b-r8.md)・[../card-bin0b.md](../card-bin0b.md)。下で「9回目の手順 N」と書いたら、その手順の形をそのまま使う。
- 担当: クラウドの Sonnet。触ってよいのは `docs/handoff/ai-assistant/bin0/run_bin0.py`・`docs/handoff/ai-assistant/bin0/test_run_bin0.py`・`docs/handoff/ai-assistant/bin0/README.md` と `docs/handoff/ai-assistant/k5-speed/` の中だけ。製品コード・DB・本番・CI は触らない。
- 枝: `release/ai-assistant-k5-probe`。作業場所は `bash scripts/new-worktree.sh` で作った場所（clone のまま commit しない）。

## 守ること（全手順）

- 9回目のカードの「守ること」をそのまま守る。鍵の値・ログインの札の中身・頼みの文・答えの中身を、画面・報告・commit に出さない。
- 生の出力は `docs/handoff/ai-assistant/k5-speed/out/raw/` に 1 手順 1 ファイル・200 行まで。名前は `k5-` で始める。`bin0/out/` の中の既存のファイルは書き換えない。
- 完成品は README に書いた digest のもの（Hermes Agent v0.23.4）だけを使う。

## やること（この順）

### 1. 作業場所

`git switch` で枝 `release/ai-assistant-k5-probe` の最新に合わせる。HEAD が `origin/release/ai-assistant-k5-probe` と同じ番号であることを確かめる。

### 2. Docker と完成品

9回目の手順 2 と同じ。`hermes --version` が `Hermes Agent v0.23.4` でなければ止まる。

### 3. 先にソースを読む（ログインの前・読むだけ）

完成品の `/opt/hermes` を、9回目までと同じ形（`docker create` → `docker cp`）で読み、次の 3 つを `ファイル:行` つきで `out/raw/k5-3-source.txt` に書く。
1. 頼みの本文のどのキーに `reasoning_effort` を入れると拾われるか（`gateway/platforms/api_server.py:283-307`・`:1843-1862`、`api_server_request_options.py:11-60`）。
2. `reasoning_effort` が受け付ける値の一覧（受け付けない値をどう扱うか: 捨てる・誤りで返す・そのまま送る）。
3. openai-codex の送り口（`agent/transports/codex.py` など）で、その値が AI 会社への頼みのどのキーになるか。

止まるとき: 1 の口が無い、または 3 で届く行が見つからないときは、`NEEDS_DECISION: reasoning_effort が送り口に届かない` で止まる（ログインしない）。受け付ける値のうち一番小さいもの（例: none・minimal・low のうち一覧にあるもの）を、組 B の値として報告に書く。

### 4. 道具を直す

- (4a) `run_bin0.py`:
  1. `HEADER` の最後に `coord_seconds`・`role_seconds` を足す（並びの途中には入れない。今の列の意味は変えない）。
  2. `run_hermes_case`（`:369`）で、まとめ役の 1 回（`:384`）の前後の秒を `coord_seconds` に、係の呼び出し（`:404`。やり直しを含む合計）の秒を `role_seconds` に入れる。係を呼ばない件は `role_seconds` を `-`。`seconds`（`:381`・`:422`）は今の形のまま。小数 2 桁で出す（今の `seconds` と同じ書き方）。
  3. 引数 `--role-reasoning-effort <値>` を足す。指定があるときだけ、係の部屋（`ROLE_ROOMS`）への `chat()` の本文に、手順 3 の 1 で確かめたキーの形で `reasoning_effort` を入れる。まとめ役には付けない。指定が無いときは、今と同じ本文を送る（キーを足さない）。
  4. 標準エラーの最後のまとめに、`coord_seconds_max`・`role_seconds_max`・`role_reasoning_effort=<値|->` を足す。
- (4b) `test_run_bin0.py` に試験を足す（偽の Hermes で）:
  1. 指定が無いと、どの部屋の本文にも `reasoning_effort` が無い。
  2. 指定があると、係の部屋の本文にだけ付き、まとめ役の本文には付かない。
  3. 下書きの件は `coord_seconds`・`role_seconds` の両方が数、下書き以外は `role_seconds` が `-`。
  4. 今の 24 件は変えずに全部通る。
- (4c) README の「置いたもの」の `test_run_bin0.py` の件数と、6 番の命令の後に `--role-reasoning-effort` の 1 行を足す。
- (4d) 試験を流す: `cd backend && PYTHONPATH=. uv run --no-project --with httpx==0.28.1 --with pydantic==2.10.6 --with jsonschema==4.23.0 --with pyyaml==6.0.2 --with pytest==8.3.4 pytest ../docs/handoff/ai-assistant/bin0/test_run_bin0.py -q > ../docs/handoff/ai-assistant/k5-speed/out/raw/k5-4-pytest.txt 2>&1`（9回目の 3e＝8回目の 3g と同じ命令）。全部 passed でなければ直して流し直す（3 回まで。越えたら止まる）。`backend/uv.lock` ができたら commit に入れない。
- (4e) commit・push（題 `docs(ai-assistant): K5 の内訳を測る道具（秒の 2 列と考える量の指定）`）。

### 5. 頼みの文のファイル

9回目の手順 4 と同じ（K7 の数えには使わないが、後片付けの確かめに使う）。

### 6. 本物の置き場を作って起こす

9回目の手順 6 と同じ。手順 5 の最初の対照（作り物の AI）はしない（9回目で済み。今回直すのは頼みの本文のキー 1 つと秒の記録だけで、試験 4b で確かめる）。

### 7. ログイン（PO が別の画面で打つ）

9回目の手順 7 と同じ（invoice → coordinator → calendar。番号は部屋ごとに `login-code.txt` 1 ファイルだけ commit・push。置き場は `docs/handoff/ai-assistant/bin0/out/login-code.txt`）。

### 8. 束を流す（同じ容器で A → B の順・あいだに別の頼みを流さない）

- (8a) 組 A: `--target hermes --set main --container bin0-run --model openai-codex/gpt-5.6-terra --keys-file /tmp/bin0-secrets/keys.json` → `k5-speed/out/k5-a-main.tsv`・`.err`。
- (8b) 組 B: 8a に `--role-reasoning-effort <手順 3 の値>` を足す → `k5-speed/out/k5-b-main.tsv`・`.err`。
- (8c) 終了コードが 0 でなければ、その組を 1 回だけ流し直す。2 回とも駄目なら、そこで止まる。
- (8d) 使える回数の上限の返事（`error_code` が回数の上限を示すもの・http 429 など）が 1 件でも出たら、その組の残りは流さず止まる。`BLOCKED: 回数の上限（組 A/B・何件目）`。
- K4・K8・後始末の詰め直し（`--set compact`）・K6・K7 は今回は測らない。

### 9. 結果の表

`k5-speed/out/measure-k5.md` に次を書く（数は tsv から数える。命令は `out/raw/k5-9-count.txt`）。
- 表 1（設計の T4）: 組ごと・種類ごと（下書き以外・下書き）の件数・中央値・最長・5 秒超の件数・8 秒超の件数。
- 表 2（T1）: 組ごとに、`coord_seconds` と `role_seconds` の中央値・最長と、`-` 以外の件数。下書き以外の最長の 1 件と、下書きの最長の 1 件について、`coord_seconds`・`role_seconds`・`k9_reasoning` を並べる。
- 表 3（T2）: 組ごとの下書き 48 件の `k9_reasoning` の合計と、1 以上の件数。
- 表 4（T3）: 組ごとの K1・K2・K3（9回目と同じ数え方）。
- 合否の言葉は書かない（T1〜T3 の判定と T4 の使い方は Opus が決める）。

### 10. 後片付け

9回目の手順 12 の後片付けと同じ（3 部屋で `hermes auth logout openai-codex` → `bin0-run` 容器・`bin0-data` volume を消す → `/tmp/bin0-secrets/` の鍵のファイルを 1 つずつ `rm` して `rmdir` → `/tmp/bin0-fixed/config.yaml` と `/tmp/bin0-texts.txt` を `rm`）。鍵の値とログインの札の値が `k5-speed/` と `bin0/` の中に 0 件であることを確かめてから commit・push（題 `docs(ai-assistant): K5 の内訳の測り（組 A・組 B 各 69 件）`）。

## 止まるとき・終わるとき

- 9回目のカードと同じ。加えて手順 3 と 8d の止まるとき。
- 報告は `k5-speed/out/impl-report-k5.md`。最後の返事の 1 行は `DONE: <sha>` か、報告と同じ `BLOCKED:`・`NEEDS_DECISION:` の行。

END OF CARD
