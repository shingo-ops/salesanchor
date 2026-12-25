C の報告

- 受領確認: カード C を受領
- 状態: **DONE**（残りの直しは全部入れた。ただし A14・メモリ・容器の中の確かめは**流していない**。§7）
- 枝: `release/ai-tenant-accounts-c-container2`（前の担当の `release/ai-tenant-accounts-c-container` を merge して続けた）
- コードの先頭の SHA: `f1c5b00d3ebe3c96e62fbd89546f34edcd9bd823`。この報告はその次の commit。

## 1. 今回やったこと

前の担当は、複数のファイルをまとめて書き換える命令が安全確認に止められて終わった。その命令は使わず、設計者の指示どおり Edit で1か所ずつ直した。今回、安全確認と見張りに止められた命令は無い。

| ファイル | 直し |
|---|---|
| `secretary-codex/Dockerfile`・`Dockerfile.dockerignore` | COPY 元を `backend/app/services/translation_prompts/` に替え、`accounts.mjs` を足した（11ファイル。`compose-cases.json` は入れない） |
| `.github/workflows/build-images.yml` | 変化の検知に新しい置き場を足した。コメントの 10 を 11 に |
| `.github/workflows/secretary-containers-test.yml` | paths に新しい置き場と試験場の台本を足し、試験場を流すジョブ `codex-container` を足した（§6） |
| `tests/sandbox/secretary-codex.sh` | 数と一覧を 11 に。A13・A14・メモリの確かめを足した。容器を専用の網に入れた。`cleanup` に名前を決め打ちした2行（試験用の `backend` の容器と網の片付け）を足した |
| `docs/handoff/inbox-translation-chatgpt/card-bin1.md`・`trial-1-results.md` | 指示文の置き場の名前だけ直した |

今ある確かめ（V1〜V5 ほか）は消していないし、弱めていない。

## 2. git diff --stat（`git diff --stat -M origin/main...HEAD` の生出力。報告の commit の前）

```
 .github/workflows/build-images.yml                 |   3 +-
 .github/workflows/secretary-containers-test.yml    |  17 +
 .../translation_prompts/compose-cases.json         | 128 +++++
 .../translation_prompts}/translate-in-en.txt       |   0
 .../translation_prompts}/translate-in-ja.txt       |   0
 .../translation_prompts}/translate-out-en.txt      |   0
 .../translation_prompts}/translate-out-ja.txt      |   0
 .../translation_prompts}/translate-schema.json     |   0
 docs/handoff/ai-tenant-accounts/report-c.md        | 117 ++++
 .../handoff/inbox-translation-chatgpt/card-bin1.md |  14 +-
 .../inbox-translation-chatgpt/trial-1-results.md   |   2 +-
 secretary-codex/Dockerfile                         |   4 +-
 secretary-codex/Dockerfile.dockerignore            |  13 +-
 secretary-codex/accounts.mjs                       | 361 ++++++++++++
 secretary-codex/server.mjs                         | 141 ++++-
 secretary-codex/server.test.mjs                    | 614 ++++++++++++++++++++-
 tests/sandbox/secretary-codex.sh                   |  89 ++-
 17 files changed, 1449 insertions(+), 54 deletions(-)
```

## 3. 移した指示文と答えの形のハッシュ（A17 の前半）

`git show origin/main:secretary-codex/<名前> | sha256sum`（移す前）と、移した後のファイルが5つとも一致。

```
c2bedd7ba1b43e024667bd4b6bdc0f868d8af5b35d4a47ffefed1fb82172dc77  translate-in-en.txt
bc75feadf92dd8b5ec7bec24e987907f950514db9476cfe9f406aa1789a79d1b  translate-in-ja.txt
7bcdcd0a2b6b7eeb1319838557a8aae2a537917cde358feec42efbd959e66134  translate-out-en.txt
46b07e7212f4c023a0478ccb3e2b6736b29626934049d2556ac61dbe2863f8c9  translate-out-ja.txt
c1ae01ea511c7adfba9b48e560b817948c82c472757f67bba622bed01d0bf409  translate-schema.json
```

## 4. 流した物

| 流した物 | 結果 |
|---|---|
| `node --test secretary-codex/server.test.mjs` | 50 合格・0 不合格・0 飛ばし |
| `node --test secretary-agent/compose.test.mjs secretary-agent/server.test.mjs` | 22 合格・0 不合格・0 飛ばし |
| `bash tests/sandbox/secretary-codex.sh`（この作業機で Docker 29.10.2 を起動して） | **不合格（終了 1）**。0〜2段は通過（node 72 合格、build の入力 11 ファイル）。3段目の `docker build` が、容器の中から `deb.debian.org` の名前を引けずに失敗。**3段目より後は1つも流れていない** |
| `bash -n tests/sandbox/secretary-codex.sh`、workflow 2つの YAML の読み込み | 通過 |
| 試験場に足した頼みの道具（`req.js`）を、手元の server と偽の codex に当てた | ログイン開始・状態・取り消しは、台本が合格とする行と同じ形。取り消しの後、`tenants/` に残った物は 0。容器・網・403 の確かめではない |
| `./scripts/dev/executor-preflight.sh` | 終了 1（GitHub API に届かない・`gh` の active account が `shingo-cc` でない）。クラウドの都合とみなして続けた。今回は直しの後、報告の前に流した（作業の開始前ではない） |
| 指示文を読む裏側（backend）の試験 | 前の担当が `git grep` で該当なしと確認。今回は流していない |

## 5. 受入条件

| 基準 | 試験の番号・場所 | 結果 |
|---|---|---|
| A11 | node (32)・(33) | 合格 |
| A11b | node (1)〜(31)・(18w)・(34) と試験場 | node は合格。**試験場の V1〜V5 は未実行** |
| A12 | node (37)・(38)・(40)・(42)・(43) | 合格 |
| A13 | node (45) と試験場「A13」 | node は合格。**試験場は未実行** |
| A14 | 試験場「A14」 | **未実行**（確かめは作った。CI で確かめる） |
| A17 の前半 | §3 | 一致 |
| 差し込みの共通の表を JS が読む | node (49)（12件） | 合格 |
| `tenant_id` の無い頼みは今と同じ・答えの欄の一覧 | node (1)〜(31)・(34) | 合格 |
| `tenant_id` の不正値は 400 で置き場に触らない | node (35) | 合格 |
| 2件目のログインは 409・訳している間に入れ替えない | node (39)・(42) | 合格 |
| 番号・アカウント・トークン・コード・アドレスを出さない | node (36)・(44)・(46) | 合格 |
| メモリが 512MB に収まる | 試験場「メモリ」 | **未実行**（数はまだ無い） |
| 差分が §2 の範囲だけ | §2 | Opus が判断（§6 のジョブの追加を見てほしい） |

## 6. 設計・カードと違えた所、決めた所

前の担当が決めた所（設計者が読んで認めた）:

| 所 | 中身 |
|---|---|
| 環境変数 | `TRANSLATE_ASSET_DIR`（設計の指定）、`ACCOUNT_MAX_WAIT_MS`（90秒）、`LOGIN_START_TIMEOUT_MS`（20秒）、`LOGIN_TTL_MS`（15分）、`ACCOUNTS_CLIENT_HOST`（`backend`）。compose では設定していない |
| 開始の返事の欄（D が使う） | `{status:"pending", verification_url, user_code, expires_in_seconds}` |
| そのほかの答え | 開始の失敗 502 `login_failed`、2件目 409 `login_in_progress`、状態 `{status}`（completed の時だけ `newly_completed`）、取り消し `{status:"none"}`、解除 `{removed}`、拒否 403 `forbidden` |
| 記録の行 | 入れ替えと解除でも1行（`kind:"account"`、`direction:"login"/"logout"`） |
| `account` を足さない場合 | 会社の置き場の有無を調べられない失敗（ENOENT 以外） |
| 解除が `busy` の時 | 進行中のログインは止めない |
| 共通の表の場所 | `backend/app/services/translation_prompts/compose-cases.json`。Python 側の試験は便 B |

今回決めた所（**審査で見てほしい**）:

| 所 | 中身 |
|---|---|
| PR の確かめにジョブを足した | 試験場の workflow（`sandbox-test.yml`）は手動起動だけなので、指示の「GitHub の自動の確かめで流れる形」に合わせて `secretary-containers-test.yml` に `codex-container` を足した。カード §2 の表にあるのは paths の追加だけ。必須チェックにはしていない |
| そのジョブが外へ出る | A14 は本物の codex がログインの窓口へ短いコードを頼む（ログインはしない・値は出さない・最後に取り消す）。対象のファイルを触る PR のたびに1回起きる |
| メモリの合否 | `docker stats` の最大が 512 未満。`codex exec` の後もログインが待ちのままであること（重なっていた証拠）も求める。`memory.peak` は読めた時に参考で出す。偽の `auth.json` の exec がすぐ終わると測る回数が少なくなる。秒と回数は台本が出す |

## 7. 未確認

- 容器の組み立て（Dockerfile の変更を含む）、試験場の3段目以降、A13 の容器どうしの確かめ、A14、メモリの数。**どれも合格と言えない。**
- 上の物は PR を作ると `secretary containers node test` と `secretary codex container sandbox` で流れる。PR の無い今は、どこでも流れていない。手動なら `sandbox-test.yml` を `test=secretary-codex` で起動できる（今回は起動していない）。
- A14 の app-server の実物の返事の形は、ログイン開始を呼んでいないので未確認。
- 本物の PostgreSQL と backend は触っていない。本物の鍵・ログインは使っていない。本番・本番DB・通知（作業の対象としての物）・PR 作成・マージには触っていない。

報告おわり
