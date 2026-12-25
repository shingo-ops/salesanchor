C の報告

- 受領確認: カード C を受領
- 状態: **BLOCKED:** 容器の組み立て・CI・試験場のファイルをまとめて直す命令が、安全確認に止められた。
- **この枝は PR にできる状態ではない。** 指示文は移したが Dockerfile が古い場所を COPY するので、容器を組み立てられない。
- コードの先頭の SHA: `16cb38c8db113f14d2654eb0217ff6d46099d717`（起点 `origin/main` = `8d76caa19da4484673dcb88025e4754335e3be99`）。この報告はその次の commit。

## 1. 止まった所

- 止めたもの: Claude Code 組み込みの安全確認（built-in safety check）。人の拒否ではない。
- 表示された理由（原文）: `This command passes a shell -c script that runs rm, and Claude Code could not check the script for dangerous removals.`
- 止められた命令: python の書き換え1本で、次を一度に直し、続けて確かめる物。命令は**実行されていない**（このあとの `git status` で対象のファイルに変化が無いことを確かめた）。
  - `secretary-codex/Dockerfile`・`secretary-codex/Dockerfile.dockerignore`
  - `.github/workflows/build-images.yml`・`.github/workflows/secretary-containers-test.yml`
  - `tests/sandbox/secretary-codex.sh`（新しい確かめの追加を含む）
  - 移した置き場を読んでいる文書の、場所の名前
- 推測: 命令の本文の中に、試験場の台本に書く `sh -c` の行と後始末の行が文字として入っていたため。消す操作をするつもりの命令ではなかった。
- カードの決まりに従い、言い換えや別の道具（Edit など）で同じ直しをしていない。

## 2. 残りの作業

| ファイル | すること |
|---|---|
| `secretary-codex/Dockerfile` | COPY 元を `backend/app/services/translation_prompts/` の5つに替え、`secretary-codex/accounts.mjs` を足す（置き先は `/app` のまま。`compose-cases.json` は入れない）。コメントの「10」は 11、翻訳の指示文の置き場の説明も直す |
| `secretary-codex/Dockerfile.dockerignore` | 同じ6行に合わせる（許す一覧は 11） |
| `.github/workflows/build-images.yml` | `secretary_codex` の変化の検知に `backend/app/services/translation_prompts/**` を足す。コメントの 10 は 11 |
| `.github/workflows/secretary-containers-test.yml` | paths に同じ置き場を足す |
| `tests/sandbox/secretary-codex.sh` | build の入力の一覧と数（10→11）、`/app` の数（10→11）。新しい口の確かめ（下） |
| `docs/handoff/inbox-translation-chatgpt/` の文書 | `secretary-codex/translate-*` と書いてある所の場所の名前（card-bin1.md・trial-1-results.md ほか。`git grep` で確かめる） |

試験場に足すつもりだった確かめ（未作成）:
- A13: 同じ Docker の網で、`backend` の別名を持つ容器からの `GET /accounts` は 200、ほかの名前の容器は 403、容器の中からは 403。
- A14: `backend` の容器から `POST /accounts/login/start`。出すのは状態の番号と「https で始まる」「コードがある」の真偽だけ（アドレスとコードは出さない）。その後に取り消す。
- メモリ: ログイン待ちの app-server と `codex exec` を同時に動かして `docker stats` の最大を測る。

## 3. git diff --stat（`git diff --stat -M origin/main HEAD` の生出力。報告の commit の前）

```
 .../translation_prompts/compose-cases.json         | 128 +++++
 .../translation_prompts}/translate-in-en.txt       |   0
 .../translation_prompts}/translate-in-ja.txt       |   0
 .../translation_prompts}/translate-out-en.txt      |   0
 .../translation_prompts}/translate-out-ja.txt      |   0
 .../translation_prompts}/translate-schema.json     |   0
 secretary-codex/accounts.mjs                       | 361 ++++++++++++
 secretary-codex/server.mjs                         | 141 ++++-
 secretary-codex/server.test.mjs                    | 614 ++++++++++++++++++++-
 9 files changed, 1214 insertions(+), 30 deletions(-)
```

## 4. 移した指示文と答えの形のハッシュ（A17 の前半）

`shasum -a 256`。移す前（`secretary-codex/`）と移した後（`backend/app/services/translation_prompts/`）は `diff` で一致。

```
c2bedd7ba1b43e024667bd4b6bdc0f868d8af5b35d4a47ffefed1fb82172dc77  translate-in-en.txt
bc75feadf92dd8b5ec7bec24e987907f950514db9476cfe9f406aa1789a79d1b  translate-in-ja.txt
7bcdcd0a2b6b7eeb1319838557a8aae2a537917cde358feec42efbd959e66134  translate-out-en.txt
46b07e7212f4c023a0478ccb3e2b6736b29626934049d2556ac61dbe2863f8c9  translate-out-ja.txt
c1ae01ea511c7adfba9b48e560b817948c82c472757f67bba622bed01d0bf409  translate-schema.json
```

## 5. 試験

| 流した物 | 結果 |
|---|---|
| 実装前の `node --test secretary-codex/server.test.mjs`（今ある32件・直す前の main） | 32 合格・0 不合格・0 飛ばし |
| 試験を足した直後・実装前 | 0 合格・50 不合格（server が起動しない） |
| `node --test secretary-codex/server.test.mjs`（`16cb38c8d`） | 50 合格・0 不合格・0 飛ばし |
| `node --test secretary-agent/compose.test.mjs secretary-agent/server.test.mjs` | 22 合格・0 不合格・0 飛ばし |
| `tests/sandbox/secretary-codex.sh` | **未実行**（台本を直せていない。今のままでは落ちる） |
| 指示文を読む裏側（backend）の試験 | `git grep` で該当のファイルは見つからなかったので流していない |

途中で出た不合格（どれも試験の側の不備で、直した後は合格）: (40)・(44)・(48)。途中で止めた server の一時フォルダが残り、後の「残っていない」の確かめが数えていた。

push の前の提出前の入口: 流した検査 18 件・落ちた検査 0 件（`frontend/node_modules` が無いので書き方の検査は飛ばした、と表示された）。

### 受入条件と試験の対応

| 基準 | 試験の番号 | 結果 |
|---|---|---|
| A11 | (32)・(33) | 合格 |
| A11b | (1)〜(31)・(18w)・(34) | node の分は合格。試験場の分は未実行 |
| A12 | (37)・(38)・(40)・(42)・(43) | 合格 |
| A13 | (45) | node の分は合格。試験場の分は未作成 |
| A14 | — | **未実行** |
| A17 の前半 | 上のハッシュ | 一致 |
| 差し込みの共通の表を JS が読む | (49)（12件） | 合格 |
| `tenant_id` の無い頼みは今と同じ・答えの欄の一覧 | (1)〜(31)・(34) | 合格 |
| `tenant_id` の不正値は 400 で置き場に触らない | (35) | 合格 |
| 2件目のログインは 409・訳している間に入れ替えない | (39)・(42) | 合格 |
| 番号・アカウント・トークン・コード・アドレスを出さない | (36)・(44)・(46) | 合格 |
| メモリが 512MB に収まる | — | **未実行** |

今ある試験で変えたのは置き場に関する所だけ（`startServer` の環境変数 `TRANSLATE_ASSET_DIR`、`promptFile` と `translate-schema.json` の場所）。`assert` は変えていない。

## 6. 設計と違えた所・決めた所（審査で見てほしい）

| 所 | 中身 |
|---|---|
| 環境変数を足した | `TRANSLATE_ASSET_DIR`（設計の指定）、`ACCOUNT_MAX_WAIT_MS`（既定 90秒）、`LOGIN_START_TIMEOUT_MS`（既定 20秒）、`LOGIN_TTL_MS`（既定 15分）、`ACCOUNTS_CLIENT_HOST`（既定 `backend`）。最後の物は試験のためで、値を変えると口を受ける相手が変わる。compose では設定していない |
| 開始の返事の欄（D が使う） | `{status:"pending", verification_url, user_code, expires_in_seconds}`。待つ上限は 20秒 |
| そのほかの答え | 開始の失敗は 502 `login_failed`、2件目は 409 `login_in_progress`、状態は `{status}`（completed の時だけ `newly_completed`）、取り消しは `{status:"none"}`、解除は `{removed: true/false}`、口の拒否は 403 `forbidden` |
| 記録の行 | 入れ替えと解除でも1行出す（`kind:"account"`、`direction:"login"/"logout"`） |
| `account` を足さない場合 | 会社の置き場が「ある・ない」を調べられない失敗（ENOENT 以外）は `account` を付けない（backend では unknown） |
| 解除が `busy` の時 | 進行中のログインは止めない（順番が来てから止める） |
| 共通の表の場所 | `backend/app/services/translation_prompts/compose-cases.json`。Python 側の試験は便 B |

## 7. 未確認

- 本物の app-server を使ったログイン開始（A14）。形は版 0.162.1 の `generate-json-schema` の出力と、未ログインの `initialize`・`account/read` の実行で確かめた。`account/login/start` は呼んでいない。
- 容器の組み立て、試験場、メモリ。
- 本物の PostgreSQL と backend は触っていない。
- `./scripts/dev/executor-preflight.sh` は終了コード 1（GitHub API に届かない・`gh` の active account が `shingo-cc` でない）。クラウドの都合とみなして続けた。
- 本物の鍵・ログインは使っていない。本番・本番DB・通知（作業の対象としての物）・PR 作成・マージには触っていない。

報告おわり
