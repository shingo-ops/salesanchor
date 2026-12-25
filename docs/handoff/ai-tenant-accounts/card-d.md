---
mode: handoff
---
# 実装カード D: 会社ごとの ChatGPT（月額）のログイン

親: [design.md](./design.md) §4-6・§5-1・§5-2・§5-3・§6

- 状態: カード作成済み（2026-12-25 Opus）。
- PO の承認: 2026-12-25「DBを設計して進めてくれ」「PRマージ、デプロイまで完走させてくれ」。範囲は審査に合格した設計の D。
- 担当: クラウドの Sonnet（実装）。Opus は審査・PR・マージ判断。
- 本カードの許可・禁止は、過去便の禁止条項をすべて上書きする。
- 区分: B（`migrations/` を触らない）。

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

## 1. 目的（D で変わること）

- 会社1と会社4の管理者が、それぞれ別の ChatGPT アカウントを画面から登録・解除できる。
- 登録した会社の翻訳と秘書は、その会社のアカウントだけで動く。登録が無い会社は今の共通のアカウントのまま。
- どちらで動いたかが使用の記録に残る。

## 2. 触るファイル（これ以外は触らない）

| ファイル | 何をする |
|---|---|
| `backend/app/services/codex_agent.py` | 容器のログインの口を呼ぶ所。失敗に `account` を持たせる |
| `backend/app/services/message_translator.py` | 翻訳の頼みに会社の番号を付け、`account` から `billed_to` を決める |
| `backend/app/routers/assistant.py`・`backend/app/schemas/assistant.py` | 秘書の頼みに会社の番号（担当が codex の時だけ）。`AgentEnvelope` に `account` |
| backend/app/routers/ai_accounts.py | 設計 §5-3 の chatgpt の口4つ |
| `backend/app/routers/super_admin_ai_jobs.py` | 会社ごとの容器の状態を GET /accounts から読む。会社どうしが同じ印の時の注意 |
| `backend/app/realtime/topics.py` | 書き込みの口の登録 |
| `frontend/src/lib/api.ts` | `api.delete` に待ち時間を渡せるようにする（渡さなければ今と同じ） |
| 連携の画面（A で作ったページ）と試験 | 月額のカード（設計 §6-1） |
| `frontend/src/pages/super-admin/components/AiJobsSection.tsx` と試験 | 設計 §6-2 の印の注意と、アカウントの種類 |
| `ja.json`・`en.json` | 両方に同じキー |
| `frontend/api-contract/openapi.json`・`frontend/src/api/generated/schema.d.ts` | 道具で作り直す。手で書かない |
| 関係する今ある試験 | 送る中身と答えの形が変わる所 |
| `frontend/scripts/loading-clear-baseline.json` | `AiJobsSection.tsx` の件数が減った時だけ、検査の出す数に合わせて減らす。増やさない |

触らないもの: `secretary-codex/`・`.github/workflows/`・`migrations/`・`backend/app/ops/`・LINE解析・読み上げ。

## 3. 作るものの決まり

設計が正。取り違えやすい所だけ書く。

- 会社の番号は、必ずログイン中の会社から取る。画面から受け取らない。
- `billed_to` は、`account` が tenant なら tenant、shared なら platform、番号を付けて頼んで `account` が無ければ unknown。推測で埋めない。cost_usd は tenant と unknown で空。
- 番号を付けた頼みの成功の答えに `account` が無い時は、翻訳も秘書も失敗にする（`not_ready`・unknown）。その答えを使わない。
- 秘書が codex 以外で動く時は、番号を付けない。今の送る中身を1文字も変えない。
- 秘書の画面へ返す形・指示文・権限は変えない。`account` を画面へ返さない。
- ログインのアドレスと短いコードは、頼んだ管理者への応答だけに出す。ログ・監査ログ・DB に書かない。応答は `Cache-Control: no-store`。
- 画面はアドレスを、`https://` で始まり、相手が `openai.com` か `chatgpt.com`（その下の名前を含む）の時だけ開ける形にする。違えば失敗として出す。
- 容器を呼ぶ間は DB の取引を閉じる。後で会社の文脈を張り直してから監査ログを書く。
- 完了の監査ログは、容器の `newly_completed` が真の時に1回だけ書く。状態を読む口と、連携の画面を開く口の両方で補う。
- 解除は容器を100秒待つ。画面は110秒待つ。途中で切れたら状態を読み直して表示する。
- 会社の画面には、ほかの会社のアカウントのことを出さない。印の値も出さない（「共通と同じ」かどうかだけ返す）。
- `codex_subscription` が無い会社では、月額のカードを出さず、口も 403 にする。
- 月額のカードの状態の確かめは3秒おき。画面を閉じたら止める。

## 4. 守ること（続行してよい時・止まって聞く時）

- 続行してよい: 行番号のずれ、試験の置き場所、名前の付け方など、設計の意味が変わらないこと。違えた所は報告に書く。
- 止まって聞く: 設計と実物が食い違い、動きの意味が変わる時。§2 に無い製品コードを触る必要が出た時は、名前と理由を書いて `NEEDS_DECISION:` で止まる。
- 本番・本番DB・通知・PR 作成・マージに触らない。本物の鍵・ログインを使わない。試験の鍵は作り物にする。
- 今ある試験を消さない・弱めない。
- 見張りに止められたら、言い換えや別の道具で通さず `BLOCKED:` で止まる。

## 5. 手順

1. 起点は `origin/main`。B が main に入っていることを確かめる（backend/app/services/openai_translate.py がある）。無ければ `BLOCKED:`。 `bash scripts/new-worktree.sh release/ai-tenant-accounts-d-login` で場所を作る。
2. `./scripts/dev/executor-preflight.sh` を流す。クラウドの通信の都合だけで1になる時は、報告に書いて続ける。
3. 試験を先に書き、不合格になることを確かめてから作る。
4. 試験を流す。失敗したら、失敗した試験の名前を全部出す。
   - 裏側: `cd backend && python -m pytest` に、触った試験のファイル名を渡す。DB の試験は使い捨ての PostgreSQL 16 で流す。
   - 画面: `cd frontend` のあと、触った試験、型の確かめ、`npm run lint` を流す。
   - 契約: `cd backend && ENVIRONMENT=test python -m tools.export_openapi ../frontend/api-contract/openapi.json`、続けて `cd frontend && npm run generate:api-types`。
5. commit して、この枝だけに push する。force push はしない。PR は Opus が ready で作る（`--draft` を付けない）。

## 6. 受入条件

| 基準 | 検証方法 | 担当 |
|---|---|---|
| 設計の A4（unknown）・A9・A10・A15（ログイン開始）・A18 | 設計の表の検証方法のとおり。1つずつ試験の名前と結果を報告に書く | Sonnet |
| 翻訳と秘書の頼みに、ログイン中の会社の番号だけが入る | 送った中身を調べる試験（会社1と会社4） | Sonnet |
| `account` が tenant・shared・無しの3つで、`billed_to` と費用の欄が決まりどおり | 本物の PostgreSQL の試験 | Sonnet |
| 番号を付けた頼みの成功の答えに `account` が無ければ、翻訳も秘書も失敗になる | 試験 | Sonnet |
| ログインの開始・完了・取り消し・失敗・期限切れ・ほかが動いている（409）・順番待ち（429）・容器に届かない時が画面に出る | 口と画面の試験 | Sonnet |
| 完了の監査ログが1回だけ書かれ、コードとアドレスがどこにも残らない | 目印を入れて調べる試験 | Sonnet |
| `api.delete` に待ち時間を渡さない時は今と同じ | 今ある試験と追加の試験 | Sonnet |
| 今ある翻訳・秘書の試験が全部合格 | 試験の結果 | Sonnet |
| C が本番に出ている | 配備の記録と容器の版を読む | Opus |
| 差分が §2 の範囲だけ | `git diff --stat` を読む | Opus |

## 7. 報告

- 受領確認: 最初に「カード D を受領」と出す。
- 1行目は「D の報告」。先頭の SHA、`git diff --stat` の生出力、試験ごとの合格・不合格・飛ばした数、設計と違えた所、未確認のことを全文で書く。
- 状態は `DONE` か `BLOCKED:` か `NEEDS_DECISION:` のどれか1つ。
- 最後の行は「報告おわり」。

END OF CARD
