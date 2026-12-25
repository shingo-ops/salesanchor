---
mode: handoff
---
# 実装カード C: ChatGPT の容器で会社ごとにログインを分ける

親: [design.md](./design.md) §2・§4-4・§5-1・§5-2

- 状態: カード作成済み（2026-12-25 Opus）。
- PO の承認: 2026-12-25「DBを設計して進めてくれ」「PRマージ、デプロイまで完走させてくれ」。範囲は審査に合格した設計の C。
- 担当: クラウドの Sonnet（実装）。Opus は審査・PR・マージ判断。
- 本カードの許可・禁止は、過去便の禁止条項をすべて上書きする。
- 区分: A（`.github/` を触るため）。

## 0. カード発行前チェック（docs/ai-agents/design-partner.md §5.5 の照合結果）

| 番号 | 項目 | 結果 |
|---|---|---|
| 1 | 記号はバッククォートで囲む | ○ |
| 2 | PR は ready で作る（`--draft` を付けない）と明記 | ○（§5。PR は Opus が作る） |
| 3 | 報告の宛先（完了報告の本文に生出力を全文） | ○（§7） |
| 4 | 1便1目的 | ○ |
| 5 | 起点の明示 | ○（§5 手順1） |
| 6 | PR 欄の書式を良い例と禁止形で示す | 該当なし（実装役は PR を作らない） |
| 7 | 合格基準を出力まで縛る | ○（§6） |
| 8 | 件数の停止には名前を出す手順を対で置く | ○（§5 手順4） |
| 9 | 出力量に上限のないコマンドを使わない | ○ |
| 10 | 報告様式3点 | ○（§7） |
| 11 | 行番号を停止条件にしない（前後の文で探す） | ○ |
| 12 | 停止は不可逆・本番影響のものだけ | ○（§4） |
| 13 | 委任文の定型4点 | ○（§4） |

読んだ節（docs/handoff/design-partner-card-ops/guards/）: 02-db.md・03-file.md・04-worktree.md・05-pr.md・07-migration.md（2026-12-25）。

## 1. 目的（C で変わること）

- 容器が会社の番号を受けた時、その会社のログインで動く。無ければ共通のログインで動く。
- 会社のログインを登録・取り消し・解除する口ができる。
- 翻訳の指示文の置き場が1つになる（B の OpenAI API も同じ文を読むため）。
- この便だけでは誰も会社の番号を送らない。今の翻訳と秘書は変わらない。

## 2. 触るファイル（これ以外は触らない）

| ファイル | 何をする |
|---|---|
| `secretary-codex/server.mjs`・`secretary-codex/server.test.mjs` | 設計 §5-1・§5-2 |
| secretary-codex/ に新しい .mjs（ログインの口）を足してよい | 足したら `Dockerfile`・`Dockerfile.dockerignore` にも足す |
| backend/app/services/translation_prompts/（新規の置き場） | 今の翻訳の指示文4つと答えの形1つを `git mv` で移す。中身は1文字も変えない |
| 同じ置き場の差し込みの共通の表（JSON 1つ） | JS と Python の両方の試験が読む |
| `secretary-codex/Dockerfile`・`secretary-codex/Dockerfile.dockerignore` | 新しい置き場から COPY する。容器の中の置き先は `/app` のまま |
| `.github/workflows/build-images.yml` | 変化の検知に新しい置き場を足すだけ |
| `.github/workflows/secretary-containers-test.yml` | paths に新しい置き場を足す |
| `tests/sandbox/secretary-codex.sh` | 入力ファイルの一覧を合わせ、新しい口の確かめを足す |
| 移した置き場を読んでいる文書・台本 | 場所の名前だけ直す |

触らないもの: `docker-compose.yml`・`deploy.yml`・backend の Python のコード・画面・`migrations/`・秘書の指示文の中身・`secretary-agent/`。

## 3. 作るものの決まり

設計が正。取り違えやすい所だけ書く。

- **`tenant_id` の無い頼みは、答えの欄・記録の欄・状態の番号を1つも変えない**。`account` を足すのは `tenant_id` があった時だけ。今の backend の秘書は、知らない欄があると全部失敗にする（`backend/app/schemas/assistant.py` の `AgentEnvelope`）。
- `/health` は変えない。会社ごとの状態は新しい `GET /accounts`（backend からだけ）で返す。
- `tenant_id` の無い頼みは、今の先頭のログインの確かめだけにする。順番を取った後に置き場を決めて確かめるのは、`tenant_id` がある頼みだけ。
- 時間切れの時は、codex の `close` を待ってから応答を返し、順番を返す。強制終了から3秒たっても来ない時は、待つのをやめて応答と順番を返す（設計 §5-1）。
- 翻訳の指示文の置き場を替える環境変数を、秘書の指示文と同じ形で足す。

- 共通の `auth.json` は動かさない・写さない・消す口を作らない。
- 会社のフォルダが無い（ENOENT）時だけ共通を使う。フォルダがあって `auth.json` が無い・読めない・切れている時は失敗を返し、共通に替えない。`existsSync` で判定しない。
- どの置き場を使うかは順番を取った後に決める。解除と入れ替えは `account` の列で順番を取る（設計 §5-2 の数と順）。
- `tenant_id` のある頼みで共通のログインが無い時は、混み合いなら `not_ready` でなく `busy` が先に返りうる。これは設計どおり。
- 入れ替えは同じボリュームの中の rename で行う。訳や秘書が動いている間は順番を待つ。
- codex は動く間に `auth.json` を自分で書き換える。会社の置き場を CODEX_HOME にして、書き換えがその会社の中に残るようにする。
- 一時の置き場・会社の置き場は 0700、`auth.json` は 0600。
- 会社の番号を受けても、記録の欄に番号は出さない。`account` だけ足す。
- app-server は固定の版の実物の形（recon §4）に合わせる。返事の形が違えば失敗にし、画面へ生の文を返さない。
- `backend` の名前引きの失敗は拒否（403）にする。名前引きは IPv4 と IPv4 射影の IPv6 の両方で比べる。

## 4. 守ること（続行してよい時・止まって聞く時）

- 続行してよい: 行番号のずれ、試験の置き場所、名前の付け方など、設計の意味が変わらないこと。違えた所は報告に書く。
- 止まって聞く: 設計と実物が食い違い、動きの意味が変わる時。§2 に無い製品コードを触る必要が出た時は、名前と理由を書いて `NEEDS_DECISION:` で止まる。
- 本番・本番DB・通知・PR 作成・マージに触らない。本物の鍵・ログインを使わない。試験の鍵は作り物にする。
- 今ある試験を消さない・弱めない。
- 見張りに止められたら、言い換えや別の道具で通さず `BLOCKED:` で止まる。

## 5. 手順

1. 起点は `origin/main`。`bash scripts/new-worktree.sh release/ai-tenant-accounts-c-container` で場所を作る。設計は `origin/release/ai-tenant-accounts` の設計書を読む。
2. `./scripts/dev/executor-preflight.sh` を流す。クラウドの通信の都合だけで1になる時は、報告に書いて続ける。
3. 試験を先に書き、不合格になることを確かめてから作る。
4. 試験を流す。失敗したら、失敗した試験の名前を全部出す。
   - `node --test secretary-codex/server.test.mjs`
   - `tests/sandbox/secretary-codex.sh` は Docker がある時に流す。無ければ「未実行。CI で確かめる」と書く。
   - 指示文を読む今ある裏側の試験があれば、そのファイルも流す。
5. commit して、この枝だけに push する。force push はしない。PR は Opus が ready で作る（`--draft` を付けない）。

## 6. 受入条件

| 基準 | 検証方法 | 担当 |
|---|---|---|
| 設計の A11〜A14（A11b を含む） | 設計の表の検証方法のとおり。1つずつ試験の名前と結果を報告に書く | Sonnet |
| A17 の前半: 移した指示文と答えの形のハッシュが前と同じ | 移す前と後の `shasum -a 256` を報告に書く | Sonnet |
| 差し込みの共通の表を JS の試験が読む | 日英の両方向・相手の文あり／なし・用語あり／なしを含む | Sonnet |
| `tenant_id` の無い頼みは今と同じ | 今ある試験が全部合格。変えてよいのは置き場に関する所だけ: `server.test.mjs` の `startServer` に渡す環境変数、`promptFile` と `translate-schema.json` の場所、`secretary-codex.sh` のファイルの一覧と数。確かめの中身（番号・答えの欄・記録の欄・`/health` の文字列）は変えない。加えて、答えの欄の一覧が今と同じことを確かめる試験を足す | Sonnet |
| メモリが容器の上限 512MB に収まる | ログイン待ちの app-server と `codex exec` を同時に動かした時の最大を、試験場で測って報告に書く。未ログインで exec がすぐ終わり重ならない時は、それぞれの最大の足し算とそのことを書く。Docker が無ければ「未実行」と書く | Sonnet |
| `tenant_id` に文字列・0・負・小数・大きすぎる数・`..` を入れると 400 で、置き場に触らない | `node --test` | Sonnet |
| 2件目のログイン開始は 409。訳している間に入れ替えない | `node --test` | Sonnet |
| ログと `/health` に会社の番号・アカウント番号・メール・トークン・コード・アドレスが出ない。`GET /accounts` に出るのは会社の番号・ready・last_refresh・account_mark だけ | 目印の値を入れて全部の出力を調べる試験 | Sonnet |
| 差分が §2 の範囲だけ | `git diff --stat` を読む | Opus |

## 7. 報告

- 受領確認: 最初に「カード C を受領」と出す。
- 1行目は「C の報告」。先頭の SHA、`git diff --stat` の生出力、試験ごとの合格・不合格・飛ばした数、設計と違えた所、未確認のことを全文で書く。
- 状態は `DONE` か `BLOCKED:` か `NEEDS_DECISION:` のどれか1つ。
- 最後の行は「報告おわり」。

END OF CARD
