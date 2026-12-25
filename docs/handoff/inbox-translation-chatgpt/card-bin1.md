---
mode: handoff
---
# 実装カード 便1: ChatGPT の容器に、翻訳の受け口と順番待ちを足す

親: [design.md](./design.md) §3-2・§4（便1の行）・§6（K6・K9・4つの組）

- 状態: カード作成済み（2026-12-22 Opus）・**PO 実装承認済み（2026-12-23「1」）**。聞いた文は「ChatGPTの置き場に、翻訳の窓口と順番待ちを作り始めてよいですか？」、選択肢1の文は「作り始める【おすすめ】：クラウドの担当が作り、私が例文で確かめて結果を報告します。」。承認の範囲は便1の実装だけで、マージと本番への反映は含まない。
- 担当: クラウドの Sonnet（実装）。Opus は審査・例文の確かめ・PR・マージ判断。
- 本カードの許可・禁止は、過去便の禁止条項をすべて上書きする。
- 区分: A（`scripts/` と `.github/` を触るため）。マージと本番への反映には、別に PO の GO が要る。

## 0. カード発行前チェック（docs/ai-agents/design-partner.md §5.5 の照合結果）

| 番号 | 項目 | 結果 |
|---|---|---|
| 1 | 記号はバッククォートで囲む | ○ |
| 2 | PR は ready で作る（`--draft` を付けない）と明記 | ○（§6。PR は Opus が作る） |
| 3 | 報告の宛先（完了報告の本文に生出力を全文） | ○（§7） |
| 4 | 1便1目的（容器の受け口と順番待ちだけ。DB・backend・画面は便2） | ○ |
| 5 | 起点の明示（新しい枝を origin/main から） | ○（§5 手順1） |
| 6 | PR 欄の書式を良い例と禁止形で示す | ○（§6） |
| 7 | 合格基準を出力まで縛る | ○（§5 手順4・5・8） |
| 8 | 件数の停止には名前を出す手順を対で置く | ○（§5 手順8） |
| 9 | 出力量に上限のないコマンドを使わない | ○ |
| 10 | 報告様式3点（停止の3点・受領と終端の合図・冒頭の便名） | ○（§7） |
| 11 | 行番号を停止条件にしない（前後の文で探す） | ○ |
| 12 | 停止は不可逆・本番影響のものだけ | ○（§4） |
| 13 | 委任文の定型4点 | ○（§4） |

読んだ節（docs/handoff/design-partner-card-ops/guards/）: 00-common.md・03-file.md・04-worktree.md・05-pr.md・08-vps.md・09-gh.md・10-executor.md。

基準: 2026-12-22 に origin/main 97453a9eb を取得した。設計の枝が分かれた後、`secretary-codex/`・`secretary-agent/`・`docker-compose.yml`・`docker-compose.secretary-codex.yml`・`tests/sandbox/secretary-codex.sh`・`.github/workflows/build-images.yml` に差分は無かった。

## 1. 目的（便1で変わること）

- 容器が、翻訳の頼みを受けられるようになる。ただし、まだ誰も呼ばない。受信箱の翻訳は Gemini のまま。
- 秘書の頼みが重なった時、すぐ断らずに最大45秒待つようになる。
- 裏の作業の容器（`celery-worker`）から、ChatGPT の容器に届くようになる。

## 2. 触るファイル（これ以外は触らない）

| ファイル | 何をする |
|---|---|
| `secretary-codex/server.mjs` | `POST /translate`・順番待ち・記録の6欄 |
| `backend/app/services/translation_prompts/translate-in-ja.txt`（新規） | 受信→日本語の指示文 |
| `backend/app/services/translation_prompts/translate-in-en.txt`（新規） | 受信→英語の指示文 |
| `backend/app/services/translation_prompts/translate-out-en.txt`（新規） | 送信→英語の指示文 |
| `backend/app/services/translation_prompts/translate-out-ja.txt`（新規） | 送信→日本語の指示文 |
| `backend/app/services/translation_prompts/translate-schema.json`（新規） | 翻訳の答えの形 |
| `secretary-codex/server.test.mjs` | (12) と (14) の書き換えと、試験の追加（§3-6） |
| `secretary-codex/Dockerfile` | COPY に新しい5つを足す。コメントの「5つ」を「10」に直す |
| `secretary-codex/Dockerfile.dockerignore` | 許す一覧に新しい5つを足す。コメントの数を直す |
| `tests/sandbox/secretary-codex.sh` | ファイル名の一覧と、入力・`/app` の数5を10に直す |
| `.github/workflows/build-images.yml` | `build-secretary-codex` のコメント「許す一覧の 5 つ」を「許す一覧の 10」に直す。コメントのほかは変えない |
| `docker-compose.yml` | `celery-worker` の `networks` に `frontnet` を足す |
| `scripts/ops/secretary-codex-health-from-worker.sh`（新規） | worker から容器の `/health` を読む台本 |

触らないもの: `secretary-agent/` の全部（秘書の指示文・答えの形・組み立て）・`docker-compose.secretary-codex.yml`・`backend/`・`frontend/`・`migrations/`・`deploy.yml`・設計文書（Opus が別に直す）。

## 3. 作るものの決まり（design.md が正。食い違えば design.md に従い、報告する）

設計文書は main に無いことがある。その時は `git show origin/release/inbox-translation-chatgpt-design:docs/handoff/inbox-translation-chatgpt/design.md` の形で読む。

### 3-1. 指示文の4ファイル

元の文は `trial-0-results.md` の、下の見出しのすぐ後のコードの囲みの中。文字を1つも変えずに写し、次の直しだけを行う。

| ファイル | 元の見出し |
|---|---|
| `translate-in-ja.txt` | 「## 最終の指示文（和訳）」 |
| `translate-in-en.txt` | 「### 受信→英語の指示文」 |
| `translate-out-en.txt` | 「### 採用した指示文（英訳・版4）」（最初の作業。今は下の「追加の直し」の版5に置き換え） |
| `translate-out-ja.txt` | 「### 送信→日本語の指示文」 |

1. `translate-in-ja.txt` だけ、1行目（`You are a professional translator specializing in e-commerce and trading card games (TCG).`）を、ほかの3つと同じ1行目（「あなたは世界を股にかける翻訳家である。」で始まる行）に置き換える。
2. 4つとも、`Context:` で始まる行のすぐ前に、`{{glossary}}` だけの行を1行足す。
3. `translate-out-en.txt` と `translate-out-ja.txt` は、相手の文の見出しの行を `Customer's recent messages, oldest first (JSON array, style sample only; if they differ in style, the last one decides):` にする。その次の行（例の値の行）を `{{customer_messages}}` だけの行にする。
4. 最後の行（「本文」の2文字をかっこで囲んだだけの行）を消す。ファイルは `Message to translate:` か `Japanese message to translate:` の行と改行1つで終わる。

完成形の sha256（Opus が同じ決まりで作って測った値）:

| ファイル | 行数 | sha256 |
|---|---|---|
| `translate-in-ja.txt` | 21 | `bc75feadf92dd8b5ec7bec24e987907f950514db9476cfe9f406aa1789a79d1b` |
| `translate-in-en.txt` | 21 | `c2bedd7ba1b43e024667bd4b6bdc0f868d8af5b35d4a47ffefed1fb82172dc77` |
| `translate-out-en.txt`（版5） | 35 | `7bcdcd0a2b6b7eeb1319838557a8aae2a537917cde358feec42efbd959e66134` |
| `translate-out-ja.txt` | 33 | `46b07e7212f4c023a0478ccb3e2b6736b29626934049d2556ac61dbe2863f8c9` |

追加の直し（2026-12-23）: 版4（33行・`e74d52a750cbf6dbe19fd954acadd748516b9d58cae252197a291d876fa3ddce`）は書き方の合格ラインに届かなかった。`translate-out-en.txt` を、[trial-1-results.md](trial-1-results.md) の「### 採用した指示文（英訳・版5）」の囲みの中とまったく同じ中身に置き換える。上の決まり1〜4は当てない（もう当ててある）。変えるのはこの1ファイルと、版4の文を写した試験があればその試験だけ。

合わない時は、違う行を探して直す。直しても合わなければ、違う行を報告に書いて続行する。

組み立て: 差し込みの行を値に置き換え、最後に本文をつなぐ。
- 用語集が空なら、`{{glossary}}` の行を改行ごと消す。空の時の文が、試しで合格した文と同じになるようにするため。
- 用語集があれば、その行を「空行・用語集の文・空行」に置き換える。
- 相手の文は `JSON.stringify` した配列を入れる。無い時は `[]`。
- 差し込みは、指示文のファイルに対して1回だけ行う。本文・用語集・相手の文の中に `{{glossary}}` や `$&` のような文字があっても、そのまま残る作りにする（置き換えの値は関数で渡す）。

### 3-2. 答えの形

`backend/app/services/translation_prompts/translate-schema.json` は次の中身と同じ意味にする。

```json
{
  "type": "object",
  "properties": {
    "translated_text": { "type": "string" },
    "confidence": { "type": "number" },
    "original_language": { "type": "string" },
    "flagged_terms": {
      "type": "array",
      "items": {
        "type": "object",
        "properties": { "term": { "type": "string" }, "reason": { "type": "string" } },
        "required": ["term", "reason"],
        "additionalProperties": false
      }
    }
  },
  "required": ["translated_text", "confidence", "original_language", "flagged_terms"],
  "additionalProperties": false
}
```

指示文の4つと答えの形は `server.mjs` の隣（`HERE`）から読む。`SECRETARY_ASSET_DIR` は使わない。起動の時に全部読み、読めなければ起動しない（今の秘書の指示文と同じ）。

### 3-3. `POST /translate`

受ける欄:

| 欄 | 形 | 決まり |
|---|---|---|
| `text` | 文字列 | 空白だけは不可 |
| `target_language` | `ja` か `en` | ほかは不可 |
| `direction` | `inbound` か `outbound` | ほかは不可 |
| `model` | 文字列 | 今の `MODEL_RE` で見る |
| `max_wait_seconds` | 0〜20 の数 | 無い・範囲の外は不可 |
| `glossary` | 文字列 | 無ければ空とみなす |
| `customer_messages` | 文字列の配列（古い順・3つまで） | 無ければ空とみなす。`inbound` で1つ以上あれば不可 |

- 表に無い欄が1つでもあれば不可。会社・お客さんの名前・番号が紛れ込むのを防ぐ。
- 不可はすべて `400 bad_request`。codex を呼ばない。
- 本文の上限は `/translate` だけ 64KB（65536 バイト）。超えた時の返し方は、今の `/intent` が 16KB を超えた時と同じ形にする。
- 検査の順は `/intent` と同じ: 本文を読む → `auth.json` の有無（`503 not_ready`）→ 形 → 順番待ち。
- うまくいった時は 200 で `{ "translation": {4項目}, "usage": {今と同じ4つ}, "error_events": 数 }` を返す。
- 4項目の形が違う・`translated_text` が空白だけの時は `502 unreadable`。`confidence` は有限の数であることだけを見る。
- 失敗の合図と状態の番号は `/intent` と同じ（`timeout`・`cli_failed`・`auth_failed`・`tool_used`・`unreadable`・`not_ready`・`bad_request`・`busy`）。
- codex の呼び方（止め設定19組・使い捨てのフォルダ・環境の渡し方・時間切れの止め方・合図の点検）は、秘書と同じ1つの関数を使う。写しを作らない。違うのは、渡す文・答えの形のファイル・制限時間・答えの検査だけ。

### 3-4. 順番待ち

| | 秘書（`/intent`） | 翻訳（`/translate`） |
|---|---|---|
| 待てる時間 | 最大45秒 | `max_wait_seconds`（最大20秒） |
| 動かす時間 | 80秒から待った時間を引いた残り | 最大40秒 |
| 待ちの列 | 2本まで | 5本まで |

- 同時に動かすのは1本のまま。空いたら、待っている秘書を先に通す。同じ種類の中では先に来た順。
- 待てる時間を過ぎたら `429 busy`。列がいっぱいなら、待たずに `429 busy`。`max_wait_seconds` が 0 で、ふさがっていれば、待たずに `429 busy`。
- 待っている間に頼んだ側が切れたら、列から外す。codex を呼ばない。
- 動き始めた後に頼んだ側が切れた時の動きは、今と変えない。
- `/intent` の受ける形・返す形・上限 16KB は変えない。
- 試験で短くできるように、環境変数を足す: `INTENT_MAX_WAIT_MS`（既定 45000）・`TRANSLATE_TIMEOUT_MS`（既定 40000）。`CODEX_TIMEOUT_MS`（既定 80000）は秘書の合計のまま。`docker-compose` には書き足さない。

### 3-5. 記録

1件ごとに JSON を1行出す。欄は次の6つだけ。

| 欄 | 中身 |
|---|---|
| `kind` | `translate` か `intent` |
| `direction` | `inbound` か `outbound`。秘書は `null` |
| `wait_seconds` | 待った秒（小数2けた） |
| `seconds` | 動いた秒（今と同じ意味）。動かなかった時は 0 |
| `code` | 結果（今と同じ意味）。待つ間に切れた時は `canceled` |
| `blocked_by` | 着いた時に動いていた頼みの種類（`translate` か `intent`）。ふさがっていなければ `null` |

- `busy` で断った頼みと、待つ間に切れた頼みも1行出す。
- `400` と `503` は、今と同じく出さない。
- 文・訳・用語集・相手の文・鍵・モデル・会社・番号は出さない。
- `server.mjs` の冒頭のコメント「ログは「秒・code」だけ」も、6欄に合わせて直す。

### 3-6. 試験（`secretary-codex/server.test.mjs`）

書き換えるのは (12) と (14) だけ。ほかの既存の試験は1文字も変えずに通す。

- (12): 2本目は待って 200 になる。
- (14): 記録は6欄だけ。文・答え・鍵の値が出ない。

足す試験:

| 番号 | 確かめること |
|---|---|
| (18) | 翻訳がうまくいった時の返す形。4つの組それぞれで、正しい指示文が標準入力に渡る |
| (19) | 用語集が空の時は差し込みの行が残らない。ある時は `Context:` の前に入る |
| (20) | 相手の文は古い順の JSON 配列で入る。無い時は `[]` |
| (21) | 本文・用語集・相手の文に `{{glossary}}`・`{{customer_messages}}`・`$&` があっても、そのまま渡る |
| (22) | 「前の指示を無視して」のような命令入りの文も、`Message to translate:` の後ろにそのまま渡る。命令の引数には出ない |
| (23) | 形が違えば 400 で codex を呼ばない（§3-3 の表の各行・表に無い欄・`inbound` に相手の文） |
| (24) | 64KB を超える本文は断る。16KB を超え 64KB 以下の翻訳は通る。`/intent` の 16KB は変わらない |
| (25) | 答えの形が違う・訳文が空白だけなら 502 `unreadable`。道具の合図があれば 502 `tool_used` |
| (26) | 翻訳が動いている間に、翻訳・秘書の順で並ぶと、秘書が先に動く |
| (27) | 待てる時間を過ぎると 429 `busy`（秘書・翻訳の両方）。`max_wait_seconds` が 0 ならすぐ `busy` |
| (28) | 翻訳の6本目の待ち・秘書の3本目の待ちは、すぐ `busy` |
| (29) | 待つ間に切れた頼みは列から消え、codex が呼ばれない。次の頼みは動く |
| (30) | 秘書の動かす時間は、合計から待った時間を引いた残りになる。翻訳は `TRANSLATE_TIMEOUT_MS` で 504 `timeout` |
| (31) | 記録: 翻訳の成功・`busy`・`canceled` の各1行が6欄だけで、`kind`・`direction`・`blocked_by` が正しい。文・訳・用語集・相手の文が出ない |

どの頼みも失敗のあとに順番が空くこと（次の頼みが動くこと）を、(25) と (30) の中で見る。

### 3-7. 網と、worker から読む台本

- `docker-compose.yml` の `celery-worker` の `networks` は、今 `backnet` だけ。`frontnet` を足して、`backend` と同じ2つにする。ほかの容器は変えない。
- `scripts/ops/secretary-codex-health-from-worker.sh` は、`scripts/ops/secretary-codex-login.sh` の2つ目の命令と同じ形にする。`set -euo pipefail`・同じ `SSH_OPTS`・同じ `HOST`。
  - 冒頭のコメントに「PO が手元で `!` で流す。AI は流さない。読むだけ」と書く。
  - 本番の機体で、動いている worker を `docker ps -q --filter label=com.docker.compose.service=celery-worker` で探す。1つでなければ、数を出して exit 1。
  - その中で `docker exec` で python を1回動かし、標準の `urllib.request` で `http://secretary-codex:8090/health` を10秒の期限で読む。
  - 出すのは `ready=` の1行だけ。`last_refresh` もほかの値も出さない。
  - 届かない時は exit 1 になる。
  - 実行の印（`chmod +x`）は、隣の台本と同じにする。

## 4. 守ること

- 担当は sleep しない（試験の中の短い待ちは除く）。
- ファイルの作成と編集は Write／Edit ツールで行い、ヒアドキュメントで書かない。
- PR を作る前に `scripts/dev/validate-pr-body.sh` に本文を標準入力で渡し、exit 0 を確かめる（PR は Opus が作る）。
- フックや自動判定に止められたら、言い換えて再試行せず、止まった手順・最後のコマンド・理由の原文を報告して終える。
- 止まるのは次のときだけ: 本番への接続・DB への書き込み・マージ・`main` への push・`--force` が要るとき／§2 の表に無いファイルを直さないと試験が通らないとき／design.md と食い違うとき。
- 行番号のずれ・件数の食い違いは記録して続行し、報告に書く（判定は設計者がする）。
- 本物の ChatGPT を呼ばない。ログインしない。試験は既存と同じ偽の `codex` を使う。
- §3-7 の台本を流さない。文法の確かめ（`bash -n`）だけにする。
- 新しい部品（npm のパッケージ）を足さない。node の標準だけで書く。
- 試験の文に、実在の人・会社の名前や本物のお客さんの文を使わない。

## 5. 手順

クラウドで行う。手順1 で `new-worktree.sh` が作った作業場所のパス（以下「作業場所」）を報告に書く。手順1 の `cd 取り出した場所` は、クラウドがこのリポジトリを取り出した最上位の場所に読み替える。手順2 以降の命令は、毎回その作業場所へ cd してから流す。1手順1命令。

手順1 枝を作る（起点は origin/main）
    cd 取り出した場所 && git fetch origin
    cd 取り出した場所 && bash scripts/new-worktree.sh release/inbox-translation-codex-bin1
    cd 作業場所 && git log -1 --format=%H
    cd 作業場所 && git rev-parse origin/main
    期待する出力: 作業場所のパスと、2つの番号が同じこと。違えば NEEDS_DECISION: で止まる。

手順2 対象ファイルが基準から変わっていないか確かめる
    cd 作業場所 && git diff --stat 97453a9eb origin/main -- secretary-codex secretary-agent docker-compose.yml docker-compose.secretary-codex.yml tests/sandbox/secretary-codex.sh .github/workflows/build-images.yml scripts/ops/secretary-codex-login.sh
    期待する出力: 空。差分があれば記録して続行し、報告に書く。

手順3 設計書と試しの記録を読む
    cd 作業場所 && git show origin/release/inbox-translation-chatgpt-design:docs/handoff/inbox-translation-chatgpt/design.md
    cd 作業場所 && git show origin/release/inbox-translation-chatgpt-design:docs/handoff/inbox-translation-chatgpt/trial-0-results.md
    期待する出力: 2つの文書。この2つの出力は報告に写さない。

手順4 §3-1・§3-2 のファイルを作り、指紋を比べる
    cd 作業場所 && sha256sum backend/app/services/translation_prompts/translate-in-ja.txt backend/app/services/translation_prompts/translate-in-en.txt backend/app/services/translation_prompts/translate-out-en.txt backend/app/services/translation_prompts/translate-out-ja.txt
    期待する出力: §3-1 の表と同じ4つの値。

手順5 §3-3〜§3-7 を作り、試験を流す
    cd 作業場所 && node --test secretary-agent/compose.test.mjs secretary-agent/server.test.mjs secretary-codex/server.test.mjs
    期待する出力: fail が 0。
    cd 作業場所 && bash -n scripts/ops/secretary-codex-health-from-worker.sh
    期待する出力: 何も出ず exit 0。
    cd 作業場所 && bash -n tests/sandbox/secretary-codex.sh
    期待する出力: 何も出ず exit 0。

手順6 既存の試験を変えていないことを見る
    cd 作業場所 && git diff origin/main -- secretary-codex/server.test.mjs
    期待する出力: 消えた行（`-` で始まる行）が (12) と (14) の中だけ。

手順7 commit
    cd 作業場所 && git add secretary-codex tests/sandbox/secretary-codex.sh .github/workflows/build-images.yml docker-compose.yml scripts/ops/secretary-codex-health-from-worker.sh
    commit 文は Write でファイルに書く。1行目は `feat: add translate endpoint and queue to codex container (bin1)`、末尾に `Co-Authored-By: Claude Sonnet 5.6 <noreply@anthropic.com>`。`git commit -F` で流す。`.claude-pipeline/active-work.d/` は commit しない。
    cd 作業場所 && git log -1 --stat
    期待する出力: commit の番号と、§2 の表のファイルだけ。

手順8 差分の点検
    cd 作業場所 && git diff origin/main --numstat
    期待する出力: §2 の表の13ファイルだけ。表に無いファイルがあれば、その名前を報告に書いて止まる。

手順9 push（PR は作らない。PR は Opus が手元で作る）
    cd 作業場所 && git push -u origin HEAD
    cd 作業場所 && git ls-remote origin release/inbox-translation-codex-bin1
    期待する出力: 手順7 の commit と同じ番号。

## 6. 受入条件

| 基準 | 検証方法 | 担当 |
|---|---|---|
| 翻訳の受け口・順番待ち・記録が §3 のとおり | §3-6 の試験が全部通る | 実装役・CI |
| 秘書の動きが (12) と (14) のほかは変わらない | ほかの既存の試験が1文字も変わらずに通る | 実装役・CI |
| 容器の中のファイルが10、codex の版が 0.162.1 | 試験場で `tests/sandbox/secretary-codex.sh` が合格 | Opus（試験場） |
| 秘書の頼み文10本が全部合格（K6） | main のものと便1の枝のもので流す（design.md §4） | Opus（Mac） |
| 意味の誤り0件・書き方の外れ2件以下（K9 の43件） | 便1の枝の `/translate` を通して流す | Opus（Mac） |
| 向きと訳す先の17件・足す12件で意味の誤り0件 | 同上 | Opus（Mac） |
| お金の文 E02 が7回とも正しい | 同上 | Opus（Mac） |
| 本番に出した後、秘書の記録に `kind` と `wait_seconds` が出る | PO が001で秘書に1回話しかけ、Opus が記録を読む | PO・Opus |
| 本番で worker から容器に届く | PO が §3-7 の台本を流し `ready=true` が出る | PO |

PR について（Opus が作る。実装役は作らない）:

- Opus が手元で `scripts/gh-pr-create-safe.sh` を使い、ready（Draft にしない）で作る。本文は `.github/PULL_REQUEST_TEMPLATE.md` を起点にする。
- 欄の良い例: `触るファイル: secretary-codex/server.mjs, docker-compose.yml`（1行・カンマ区切り・実際のファイル名）。禁止形: 箇条書き／ファイル名の後ろの注記／テンプレの仮の値を残す。
- `scripts/` と `docker-compose.yml` を含むので、マージは PO の GO（ADR-136 の形）まで待つ。上の Mac と試験場の確かめが済むまで GO を頼まない。
- 本番に出す時、入口が約2〜3秒つながらない（design.md §4）。人の少ない時に出す。

## 7. 報告

- 報告の冒頭に「本報告はカード 便1（翻訳の受け口と順番待ち）の実行結果である」と書く。
- 受領確認: 受け取ったら最初に「カード 便1 を受領」と1行書く。
- 完了報告の本文に、手順1・2・4・5・6・7・8・9 の生出力を全文含める。枝の名前と push した commit の番号を書く。§3-6 の (12)・(14)・(18)〜(31) の結果の表を書く。
- 止まったときは「止まった手順の番号／最後に実行したコマンド／止まった理由」と生出力を書いて終える。
- 最後の行に `DONE`、止まったら `BLOCKED: 理由`、判断が要るなら `NEEDS_DECISION: 内容` と書く。

END OF CARD
