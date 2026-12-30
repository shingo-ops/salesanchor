# recon — chatgpt-model-select

**仕事名**: chatgpt-model-select（ログインした ChatGPT で使える AI を取得し、画面から選ぶ）
**日付**: 2026-12-30
**対象ADR**: ADR-1096（会社ごとの AI アカウント）、ADR-1058（AI の担当の正本）
**担当**: architect
**基準**: origin/main 2884036db

---

## file:line 引用表

| 引用先 `path:line` | 確認内容 |
|-------------------|---------|
| `secretary-codex/accounts.mjs:69` | ログインの部品。app-server を起動して JSON-RPC で話す形が既にある |
| `secretary-codex/accounts.mjs:170` | `install` は auth.json だけを入れ替える。前のログインの models_cache.json は会社の置き場に残る |
| `secretary-codex/server.mjs:96` | 同時1本の順番待ち。種類は account / intent / translate |
| `secretary-codex/server.mjs:306` | 実行時は `-m <model>` を渡すだけ。使えるかは事前に確かめていない |
| `secretary-codex/server.mjs:391` | 会社の置き場を選んで動かし、答えに account を足す |
| `secretary-codex/server.mjs:410` | ログインの口。backend からだけ受ける |
| `backend/app/services/codex_agent.py:83` | 容器へ頼む共通の関数 |
| `backend/app/services/message_translator.py:640` | 翻訳を容器の `/translate` へ頼む所 |
| `backend/app/services/ai_assignment.py:241` | `_PROVIDER_CHOICE_SQL` は provider の最新の1行。翻訳はモデルを指定できない |
| `backend/app/services/ai_assignment.py:351` | 運営の画面は選択肢の表の全部を出す。行を足すと全社の選択肢にも出る |
| `backend/app/services/ai_assignment.py:481` | 秘書の切り替え。provider と model を受ける |
| `backend/app/services/ai_assignment.py:518` | 翻訳の切り替え。provider だけを受け、3つをまとめて変える |
| `backend/app/routers/ai_accounts.py:278` | codex を選べない理由は印とログインの状態だけで決まる |
| `backend/app/routers/ai_accounts.py:306` | 翻訳の選択肢は provider ごとに1つ |
| `backend/app/routers/ai_accounts.py:362` | 切り替えの口。一覧と照らしてから変える。試しの呼び出しは無い |
| `backend/app/routers/super_admin_ai_jobs.py:478` | 運営の画面からも会社の翻訳を変えられる |
| `migrations/20261103_120000_create_ai_job_assignments.sql:183` | アプリの役は選択肢の表に行を足せる |
| `docs/adr/ADR-1058-ai-job-assignments.md:18` | 「選択肢は migration でだけ足す。画面と API に選択肢を足す道は作らない」 |
| `docs/adr/ADR-1058-ai-job-assignments.md:32` | 上の理由は、解析の正答率と、料金表に無いモデルの費用 |
| `docs/adr/ADR-1096-tenant-ai-accounts.md:50` | 「選択肢を足すのは今までどおり migration だけ」 |
| `frontend/src/pages/integrations/AiUsesSection.tsx:196` | 保存後の緑の帯（幅いっぱい） |
| `frontend/src/pages/integrations/AiAccountsPage.tsx:236` | 鍵の欄の緑の帯（ボタンの下） |
| `frontend/src/pages/integrations/AiAccountsPage.tsx:458` | ChatGPT の欄の緑の帯（ボタンの下） |
| `frontend/src/components.css:40` | `.form-actions` はボタンを右に並べる flex |
| `frontend/src/components.css:421` | `.success-message`。11 の画面で使うので、これ自体は変えない |

## 容器の CLI（本番と同じ版 rust-v0.162.1 の公開ソースを読んだ）

- `account/read`: 契約の種類（planType）とメールを返す。planType はログインの札に書かれた値なので、契約を変えた直後は古いことがある。
- `model/list`: 使える AI の id・表示名・説明・hidden を返す。includeHidden が false なら hidden は出ない。
- 一覧は置き場の models_cache.json に 300 秒控えられる。控えには取得時刻・CLI の版・アカウントの印が入る。
- 取得に失敗すると、CLI に同梱の一覧が返る。失敗したという印は答えに付かない。そのまま出すと、使えない AI を「使える」と見せる。

## 本番の観測（2026-12-30）

- 会社1の翻訳を ChatGPT に切り替えた後、和訳の1件目が 3.24 秒で失敗した（容器の記録は cli_failed）。
- 控えの一覧: 共通のログインには gpt-5.6-terra がある（hidden）。会社1のログインには無い。
- 失敗の原因が「このログインでは gpt-5.6-terra を使えない」ことだという点は推測。容器は失敗の理由を記録しない。

---

## 不明点リスト

| # | 不明点 | 解消方法 | 状態 |
|---|-------|---------|------|
| 1 | 命令が本番と同じ版にあるか | 同じ版の公開ソースで確認 | ✅ 解消済み |
| 2 | 取得の失敗を見分けられるか | 控えのファイルと照らす（design.md §2） | ✅ 解消済み |
| 3 | DB に行を足せる権限があるか | `migrations/20261103_120000_create_ai_job_assignments.sql:183` | ✅ 解消済み |
| 4 | 本番の容器で命令が実際に返すか・何秒か | 反映後に K1・K7 で測る。返らない時は今と同じ選択肢で動く | 設計で吸収 |

**未解決ゼロ確認**: 設計の前提を左右する不明点は無い。4 は受け入れ基準で測る。
