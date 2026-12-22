---
mode: handoff
---
# 実装カード 便2b: 会社ごとの担当で翻訳を分け、管理画面から切り替える

親: [design.md](./design.md) §3-3・§3-4・§4（便2b の行）・§6（K4・K5・K8）

- 状態: カード作成済み（2026-12-23 Opus）。
- PO の承認: 2026-12-23 の「離席するので、このセッションだけで最後まで完結させる」「PRマージ、デプロイまで完走させてくれ」。範囲は承認済みの設計 第8版の便2b。
- マージ: 便2a が本番に入り、6行と全社の担当の不変を読み取りで確かめるまでマージしない。
- 担当: クラウドの Sonnet（実装）。Opus は審査・PR・マージ判断。
- 本カードの許可・禁止は、過去便の禁止条項をすべて上書きする。
- 区分: A（`.github/` を触るため）。

## 0. カード発行前チェック（docs/ai-agents/design-partner.md §5.5 の照合結果）

| 番号 | 項目 | 結果 |
|---|---|---|
| 1 | 記号はバッククォートで囲む | ○ |
| 2 | PR は ready で作る（`--draft` を付けない）と明記 | ○（§5。PR は Opus が作る） |
| 3 | 報告の宛先（完了報告の本文に生出力を全文） | ○（§7） |
| 4 | 1便1目的（会社ごとの担当で翻訳を分ける。切り替えは同じ担当の表の操作） | ○ |
| 5 | 起点の明示 | ○（§5 手順1） |
| 6 | PR 欄の書式を良い例と禁止形で示す | 該当なし（実装役は PR を作らない） |
| 7 | 合格基準を出力まで縛る | ○（§6） |
| 8 | 件数の停止には名前を出す手順を対で置く | ○（§5 手順4） |
| 9 | 出力量に上限のないコマンドを使わない | ○ |
| 10 | 報告様式3点 | ○（§7） |
| 11 | 行番号を停止条件にしない（前後の文で探す） | ○ |
| 12 | 停止は不可逆・本番影響のものだけ | ○（§4） |
| 13 | 委任文の定型4点 | ○（§4） |

読んだ節（docs/handoff/design-partner-card-ops/guards/）: 02-db.md・03-file.md・04-worktree.md・05-pr.md・07-migration.md。

基準: origin/main 159380d66 と、便2a の枝の先頭 d3214672f28d9a004bd82bab8e20de4b8d2dd231（2026-12-23）。

## 1. 目的（便2b で変わること）

- 翻訳の前に会社ごとの担当の表を読む。Gemini の会社は今の動きのまま、ChatGPT の会社は秘書用の容器に頼む。
- スーパー管理者が、会社ごとに翻訳3つをまとめて切り替えられる。
- 翻訳に失敗した時、起きたことと次にすることを画面に出す。
- この便を出しても、テナント1と4の担当は Gemini のまま。切り替えは便3。

## 2. 触るファイル（これ以外は触らない）

| ファイル | 何をする |
|---|---|
| `backend/app/services/ai_assignment.py` | 会社の番号を受けて「会社の行、無ければ全社の行」を返す。会社ごとの一覧・切り替え・履歴の SQL もここだけに置く |
| `backend/app/services/codex_agent.py`（新規） | `agent_url` と容器を呼ぶ共通の部分。`assistant.py` から移す。同じ関数を2か所に置かない |
| `backend/app/services/translation_errors.py`（新規） | 画面へ返す合図（`translation_` で始まる値）と番号の対応の正本 |
| `backend/app/services/message_translator.py` | 担当を読んで分ける。固定値 `MODEL_RECEIVE`・`MODEL_SEND` と環境変数の読み取りを消す |
| `backend/app/routers/assistant.py` | 移した共通の部分を使う。秘書の動きは変えない |
| `backend/app/routers/translation.py`・`backend/app/routers/leads.py` | 失敗を合図で返す。日英以外は400 |
| `backend/app/tasks/translation.py` | 混み合い・時間切れ・準備前だけ、60秒おきに3回まで送り直す |
| `backend/app/routers/super_admin_ai_jobs.py` | 会社ごとの一覧と切り替え、履歴の会社の列 |
| `backend/app/realtime/topics.py` | 会社ごとの切り替えの受け口（`PUT /api/v1/super-admin/ai-jobs/tenants/{tenant_id}`）を、担当の切り替えの行の隣に `_PENDING` で1行足す |
| `backend/app/routers/webhook.py`・`backend/app/discord_gateway/`（呼び出しの2ファイル）・`backend/app/services/llm_errors.py` | 消した固定値を参照している時だけ直す。参照が無ければ触らない |
| `frontend/src/lib/messages.ts` | 英訳と和訳ボタンだけ `postWithTimeout` で100秒待つ |
| `frontend/src/pages/inbox/translationError.ts`（新規）と試験 | 合図と翻訳キーの対応表。英訳と和訳ボタンの両方が使う |
| `frontend/src/pages/inbox/InboxMessageThread.tsx`・`OutboundTranslationPreview.tsx` | 対応表の文を出す。`err.message` をそのまま出さない |
| `frontend/src/pages/super-admin/components/AiJobsSection.tsx` と試験 | 「会社ごとの翻訳」と履歴の「会社」列 |
| `ja.json`・`en.json` | 設計 §3-3 の文と、管理画面の文。両方に同じキー |
| `frontend/scripts/error-text-next-action-baseline.json`・`backend/tests/error_detail_baseline.json` | 直して減った分だけ下げる。増やさない |
| `frontend/api-contract/openapi.json`・`frontend/src/api/generated/schema.d.ts` | 道具で作り直す。手で書かない |
| `.github/workflows/e2e.yml` | 画面の試験が動く一覧に `translation.py`・`leads.py`・`translation_errors.py` を足す |
| `secretary-codex/server.mjs`・`secretary-codex/server.test.mjs` | §3-7 の直しだけ |
| 関係する `backend/tests/` と `frontend/` の試験 | §6 の試験。消した固定値を読む試験は担当の表を読む形に直す |

触らないもの: `secretary-codex/` の上の2つ以外のファイル・`migrations/`・`docker-compose.yml`・`backend/app/ops/`・LINE解析・用語集・`tenant_features`・予算の表・秘書の指示文と答えの形・確認してから送る流れ・会話の保存先。

`scripts/lead_regression/generate.py` は `infer_original_language` だけを使う。この関数は残し、台本は触らない。

## 3. 作るものの決まり

設計 §3-3・§3-4 が正。下は取り違えやすい所だけ。食い違えば設計に従い、報告に書く。

### 3-1. 担当を読む

- 担当の表を読む SQL は `ai_assignment.py` だけに置く。ほかの場所に会社の番号や AI の名前で分ける文を書かない。
- `get_ai_assignment(db, job_key, tenant_id=None)` の形にする。秘書は会社の番号を渡さない。
- 仕事は3つ。受信の和訳、受信の読み直し、送信の英訳。名前は便2a の表に入れた値をそのまま使う。

### 3-2. Gemini の会社

- 今の順番・予算の確かめ・読み直し・使用の記録・保存を変えない。モデルの名前だけ担当の表から取る。

### 3-3. ChatGPT の会社

- 順番: 担当・用語集・（英訳だけ）相手の文を読む → `commit` → 容器を待つ → 使用の記録（別の取引で1行）→ 会社の文脈を張り直す → 保存 → `commit` → 張り直す。
- 容器を待つ間に取引を開いたままにしない。
- 相手の文は同じ `lead_id` の受信から新しい順に3通。手動の記録・消した文・本文の無い文は除く。合計2,000字を超えたら古い文から外し、古い順に並べて渡す。
- 容器に渡す待ちの上限と、こちらの待ち: 画面からは 20秒と70秒。裏の和訳は 5秒と55秒。
- ドルの予算は見ない。使用の記録は成功も失敗も1行ずつ、費用は空、`sdk` は `codex-cli`。
- `source_ref` は和訳だけ「文の番号:訳す先」にする。
- 読めない答えは失敗にする。生の文を訳として返さない。
- 失敗しても Gemini を呼ばない。送信しない。訳の欄に何も入れない。

### 3-4. 失敗の合図

| 番号 | 合図 | 翻訳キー |
|---|---|---|
| 503 | `translation_busy` | `inbox.translationBusy` |
| 504 | `translation_timeout`（画面の100秒切れも同じ文） | `inbox.translationTimeout` |
| 503 | `translation_not_ready` | `inbox.translationNotReady` |
| 413 | `translation_too_long` | `inbox.translationTooLong` |
| 502 | `translation_failed`（表に無いものと不達も同じ文） | `inbox.translationError` |
| 429 | `translation_budget_exceeded` | `inbox.translationBudgetExceeded` |

- 文は設計 §3-3 の表の文を一字も変えずに使う。英語は同じ意味で書く。
- 合図は `detail.code` に入れる。Gemini の会社の失敗も同じ表で返す。
- `translation.outbound.previewError` は `ja.json`・`en.json`・一覧から消す。

### 3-5. 裏の和訳

- 送り直すのは混み合い・時間切れ・準備前だけ。ログイン切れは送り直さない。
- 待つ間は worker の席を空ける（Celery の `retry` を使い、`sleep` で待たない）。
- 訳は1つ済むごとに保存する。送り直しでは済んだ訳を飛ばす。
- 片方だけ済んだ時も、画面に更新を知らせる。

### 3-6. 管理画面

- 部品は既存の `Badge`・`Button`・`Card`・`DataTable`・`Modal`・`Select`・`LoadingBlock` だけを使う。色と寸法の直書きをしない。文はすべて `t()` を通す。
- 会社ごとの行は、担当の表に行のある会社だけ出す。画面から会社を増やせない。
- 切り替えは1社の翻訳3つを1つの取引で変える。履歴も同じ取引で書く。1つでも失敗したら全部戻す。
- Gemini に戻す時は、全社の行と同じ選択肢に戻す。
- 全社の翻訳の行は、今のまま切り替えられない。
- 受け口は全部 `require_super_admin` を通す。
- 容器のログイン表示は ChatGPT の会社だけに出す。容器を見に行くのは一覧1回につき1度。
- 履歴の会社の列は、全社の行は「全社」、会社が消えた行は番号を出す。

### 3-7. 長い訳の文字壊れ

- PR 5954 の審査で出た軽い指摘の直し。アプリが翻訳の受け口を呼び始める前に直す。設計 第8版には無い追加で、このカードで決める。
- `runCodex` は、標準出力のかたまりをそのまま文字列に足している。日本語の1文字が2つのかたまりに分かれると、その文字が壊れる。
- かたまりをまたいでも1文字を正しく読む形に直す。大きさの上限は、今と同じくバイトで数える。
- 試験: 1文字の途中で分かれた出力でも、答えが元の文と同じになる。直す前の形では不合格になることを確かめる。

## 4. 守ること（続行してよい時・止まって聞く時）

- 続行してよい: 行番号のずれ、試験の置き場所、名前の付け方など、設計の意味が変わらないこと。違えた所は報告に書く。
- 止まって聞く: 設計と実物が食い違い、動きの意味が変わる時。§2 に無いファイルを触る必要が出た時は、名前と理由を書いて `NEEDS_DECISION:` で止まる。
- 本番・本番DB・通知・PR 作成・マージに触らない。認証情報の値を読まない・出さない。
- お客さんの文や仕入元の名前を試験や文書に入れない。試験の文は作り物にする。
- 見張りに止められたら、言い換えや別の道具で通さず `BLOCKED:` で止まる。

## 5. 手順

1. 起点は便2a の枝の完成した先頭。`bash scripts/new-worktree.sh release/inbox-translation-bin2b-switch` で場所を作り、GitHub にある同じ名前の枝を取り込む。
2. `./scripts/dev/executor-preflight.sh` を流す。クラウドの通信の都合だけで1になる時は、報告に書いて続ける。
3. 試験を先に書き、不合格になることを確かめてから、裏側・画面の順に作る。
4. 試験を流す。失敗したら、失敗した試験の名前を全部出す。
   - 裏側: `cd backend && python -m pytest` に、触った試験のファイル名を渡す。DB の試験は使い捨ての PostgreSQL 16 で流す。
   - 画面: `cd frontend` のあと、触った試験、型の確かめ、`npm run lint` を流す。
   - 契約: `cd backend && ENVIRONMENT=test python -m tools.export_openapi ../frontend/api-contract/openapi.json`、続けて `cd frontend && npm run generate:api-types`。
5. commit して、この枝だけに push する。force push はしない。PR は Opus が ready で作る（`--draft` を付けない）。

## 6. 受入条件

| 基準 | 検証方法 | 担当 |
|---|---|---|
| K4: 会社の行があればその AI、無ければ全社の AI を使う | 行あり・行なしの両方の試験が合格 | Sonnet |
| K5: 容器の失敗6種（時間切れ・混み合い・ログイン切れ・不達・読めない答え・道具の使用）で、送信0・Gemini の呼び出し0 | 英訳と和訳ボタンの両方で、番号・合図・記録の理由・保存0件まで見る試験が合格 | Sonnet |
| K5: 残りの失敗（長すぎ・Gemini の失敗・上限切れ・予算の行なし・担当の行なし・画面からの不達）でも表どおりの文が出る | 裏側と画面の試験が合格 | Sonnet |
| 受信と送信で、容器に渡す向きと訳す先が正しい | 渡した中身を比べる試験が合格。英訳だけに相手の文が入る | Sonnet |
| 相手の文の選び方が決まりどおり | 4通以上・2,000字超・手動の記録・消した文・別の会社の文を混ぜた試験が合格 | Sonnet |
| 30秒かかる答えでも訳が出る | 待ちの設定値の試験と、時計を差し替えた試験が合格 | Sonnet |
| 容器を待つ間、取引が開いていない | 呼ぶ時点で取引が閉じていることを見る試験が合格 | Sonnet |
| 裏の和訳の送り直しが決まりどおり | 3種だけ送り直す・ログイン切れは送り直さない・済んだ訳を飛ばす試験が合格 | Sonnet |
| K8: 1回の操作で翻訳3つが切り替わり、Gemini に戻せる | 3行と履歴3行が一緒に変わる試験と、途中の失敗で全部戻る試験が合格 | Sonnet |
| スーパー管理者でない人は見ることも切り替えることもできない | 403 の試験が合格 | Sonnet |
| ログイン表示3通り・履歴3通り | 設計 §3-4 の6つの試験が合格 | Sonnet |
| サーバーの合図と画面の表の過不足が0で、日英の文がある | 突き合わせの試験が合格 | Sonnet |
| `MODEL_RECEIVE`・`MODEL_SEND`・`TRANSLATION_MODEL_` が `backend/app` で0件 | Grep の道具の結果を報告に書く | Sonnet |
| 秘書の動きが変わらない | 秘書の既存の試験が全部合格 | Sonnet |
| 長い訳の文字が壊れない | 1文字の途中で分けた出力の試験が合格。容器の既存の試験も全部合格（`node --test secretary-codex/server.test.mjs`） | Sonnet |
| 差分が §2 の範囲だけ | `git diff --stat` を読む | Opus |

## 7. 報告

- 受領確認: 最初に「カード 便2b を受領」と出す。
- 1行目は「便2b の報告」。先頭の SHA、`git diff --stat` の生出力、試験ごとの合格・不合格・飛ばした数、設計と違えた所、未確認のことを全文で書く。
- 状態は `DONE` か `BLOCKED:` か `NEEDS_DECISION:` のどれか1つ。
- 最後の行は「報告おわり」。

END OF CARD
