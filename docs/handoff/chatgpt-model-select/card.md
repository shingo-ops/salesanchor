---
mode: handoff
---
# 実装カード: ログインした ChatGPT で使える AI を取得し、画面から選ぶ

親: [design.md](./design.md)

- 状態: カード作成済み（2026-12-31 Opus）。
- PO の承認: 2026-12-31「1」（この設計で作り、本番に出して動きを確かめるまで進める）。
- 担当: クラウドの Sonnet（実装と試験）。Opus は審査・PR・マージ判断。

## 0. カード発行前チェック（docs/ai-agents/design-partner.md §5.5）

- 1便1目的・起点・停止の条件・報告の様式・合格の線を書いた。migration は1本。
- PR は Opus が作る。実装役は PR を作らない。

読んだ節（docs/handoff/design-partner-card-ops/guards/）: 04-worktree.md・07-migration.md・10-executor.md・11-lint.md（2026-12-31）。

## 1. 目的（変わること）

会社1と4の管理者が、ログインした ChatGPT の契約の種類と使える AI を画面で見て、翻訳とチャット秘書に使う AI を選べる。変える前に1回試し、失敗したら何も変えない。

## 2. 触るファイル（これ以外は触らない）

| ファイル | 何をする |
|---|---|
| `secretary-codex/accounts.mjs`・`secretary-codex/server.mjs`・`secretary-codex/server.test.mjs` | 設計 §2 |
| `migrations/`（新規1本と、手動で流す戻し1本） | 設計 §3 の列と CHECK。採番は直近を実測してから |
| `scripts/run_all_migrations.sh` | 末尾に登録（戻しは登録しない） |
| `backend/app/services/ai_assignment.py` | 設計 §3・§4 |
| `backend/app/services/ai_credentials.py` | 確かめ用モデルの読み取りに影響が無いことを見る。要る時だけ直す |
| `backend/app/services/codex_agent.py` | 一覧と試しを呼ぶのに要る所だけ |
| `backend/app/routers/ai_accounts.py`・`backend/app/routers/super_admin_ai_jobs.py` | 設計 §4 |
| `frontend/src/pages/integrations/AiAccountsPage.tsx`・`frontend/src/pages/integrations/AiUsesSection.tsx` と隣の試験 | 設計 §5 |
| `frontend/src/components.css` | `.form-actions > .success-message` の1組だけ |
| `ja.json`・`en.json`（今の `aiAccounts` がある所） | 同じキーを両方に |
| 今ある API の呼び出しと型の置き場所 | 足す口の分だけ |
| `backend/tests/` の関係する試験 | 足す。確かめを弱めない |

触らないもの: `.github/`、受信箱の画面、解析、秘書の声、翻訳の指示書、`.success-message` 自体、担当の行。

## 3. 作るものの決まり

- 足した選択肢の行は消さない。今ある行の `added_by_tenant_id` は NULL のままにする。
- `added_by_tenant_id` が NULL の行だけを見る所: 運営の選択肢の一覧、全社の担当の切り替え、provider の既定、会社の画面の「一覧が取れない時」の選択肢。
- 今の担当を読む JOIN（`backend/app/services/ai_assignment.py` の担当の読み取り）は絞らない。絞ると、画面から選んだ会社の担当が消えて見える。
- 行を足すのは codex だけ。同時に2社が同じ AI を選んでも失敗しない形（重複は何もしない→id を読み直す）にする。
- 選べるかどうかを決める関数は1か所。表示の口と切り替えの口が同じ関数を使う。
- 切り替えの口は、ブラウザが送った AI の名前を信じず、容器の一覧で確かめ直す。
- 容器を待つ間は取引も錠も持たない。試しの後に錠を取り、その時点で登録と印がまだ有効かを確かめ直してから書く。
- commit の直後は会社の文脈を付け直す決まり（ADR-072 の `reset_tenant_context`）に従う。運営の口は今の文脈の付け外しの順を保つ。
- メール・札・app-server の生の出力・試しの訳文を、答えにも記録にも出さない。
- 試しの前に、選んだ AI が今の担当と同じなら何もせず今と同じ答えを返す。
- 画面の文は全部 `t()`。色・余白は今あるトークンだけ。部品は今ある金型だけ。
- 一覧の取得中・取得できない時・理由つきで選べない時の3つの見え方を作る。画面側で5分覚え、ログインの登録・解除の後は取り直す。
- 画面の通信の時間切れは、切り替えの口が 100 秒、一覧の口が 40 秒（設計 §5）。既定の 25 秒は変えず、`frontend/src/lib/api.ts` の `get` と `put` に、今の `delete` と同じ形の任意の待ち時間を足す。渡した値が使われることを試験で見る。

## 4. 守ること

- 続行してよい: 行番号のずれ、試験の置き場所、名前の付け方など、設計の意味が変わらないこと。違えた所は報告に書く。
- 止まって聞く: 設計と実物が食い違い、動きの意味が変わる時。§2 に無い製品のコードを触る必要が出た時は `NEEDS_DECISION:` で止まる。
- 本番・本番の DB・通知・PR 作成・マージに触らない。本物のログインを使わず、ChatGPT を呼ばない。app-server は偽物で試す。
- 今ある試験を消さない・弱めない。
- 見張りに止められたら、言い換えや別の道具で通さず `BLOCKED:` で止まる。
- DB の対話道具の名前を含むファイルは Read・Grep・Edit で扱い、Bash にその語を書かない。

## 5. 手順

1. 起点は `origin/main`。`bash scripts/new-worktree.sh release/chatgpt-model-select-impl` で場所を作る。
2. `origin/release/chatgpt-model-select` をこの枝に取り込む（設計と実装を1つの PR に入れるため）。
3. `./scripts/dev/executor-preflight.sh` を流す。クラウドの通信の都合だけで1になる時は、報告に書いて続ける。
4. 設計の K3〜K6・K8 の試験を先に書き、不合格になることを確かめてから作る。
5. 試験を流す。容器の試験の全部、AI の担当・会社の鍵・使い所・運営の画面・翻訳・秘書の今ある試験、閲覧用の見せ物の試験、画面の試験の全部、型の確認、lint。DB の試験は使い捨ての PostgreSQL 16 で流す。失敗したら名前を全部出す。今の本線でも落ちる物は、本線で流した結果を並べる。
6. migration を2回続けて流して、2回目も成功することを見る。
7. 区切りごとに commit し、この枝だけに `git push -u origin HEAD` で送る。強制の送信はしない。`git log --oneline -5` を報告に出す。

## 6. 受入条件

| 基準 | 検証方法 | 担当 |
|---|---|---|
| 設計の K3〜K6・K8 | 設計の表のとおり。1つずつ試験の名前と結果を報告に書く | Sonnet |
| 試しが失敗した時に切り替わらない（会社の口・運営の口の両方） | 本物の PostgreSQL の試験 | Sonnet |
| 緑の帯が3か所ともボタンの並びの中にある | 画面の試験 | Sonnet |
| 今ある試験が全部合格 | 試験の結果。飛ばした数と理由も書く | Sonnet |
| 差分が §2 の範囲だけ | `git diff --stat` を読む | Opus |

## 7. 報告

- 受領確認: 最初に「カードを受領」と出す。
- 先頭の SHA、`git diff --stat` の生出力、試験ごとの合格・不合格・飛ばした数、設計と違えた所、未確認のことを全文で書く。
- 状態は `DONE` か `BLOCKED:` か `NEEDS_DECISION:` のどれか1つ。
- 最後の行は「報告おわり」。

## 8. 審査の指摘の直し（2026-12-31 Opus。1回目の審査の後の続き）

この節だけを行う。§1〜§7 の作業は終わっている。触るのは次の表のファイルだけ。

| ファイル | 直すこと |
|---|---|
| `frontend/src/pages/super-admin/components/AiJobsSection.tsx` | (a) 会社ごとの切り替え `saveSwitch` の `api.put` に待ち時間 100 秒を渡す。(b) `switchErrorText` で `busy` と `model_test_failed` に理由の文を出す。全社の切り替え `save` は変えない |
| `frontend/src/locales/ja.json`・`frontend/src/locales/en.json` | (b) の文。今ある `aiAccounts.useErrorBusy` と `aiAccounts.useErrorModelTestFailed` がそのまま合えば使い回し、新しい鍵を足さない。運営は別の AI を選ぶ欄を持たないので、「別の AI を選んでください」が合わない時だけ、運営用の文を1つ足す |
| `frontend/src/pages/integrations/AiAccountsPage.tsx`・`frontend/src/lib/query/apiQuery.ts` | 一覧の答えが `available: false` の時は覚えない（開き直すと取り直す）。`available: true` の時は今までどおり 5 分。ほかの画面の `useApiQuery` の動きは変えない |
| `frontend/src/pages/super-admin/components/AiJobsSection.test.tsx`・`frontend/src/pages/integrations/AiAccountsModels.test.tsx` | 下の合格の線の試験 |

合格の線:

1. 運営の会社ごとの切り替えで、100 秒が通信に渡る。
2. `busy` と `model_test_failed` で、それぞれ理由の分かる文が出る。知らない合図では今までの文が出る。
3. `available: false` の後に画面を開き直すと取り直し、`available: true` の後は 5 分以内なら取り直さない。
4. 直す前に 1〜3 の試験が不合格になり、直した後に合格する。
5. 画面の試験の全部・型の確認・lint・check:all が合格する。

守ることは §4、報告は §7 と同じ。

END OF CARD
