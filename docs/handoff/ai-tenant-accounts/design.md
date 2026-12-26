# Phase 3 設計 — 会社ごとの AI アカウントの登録

**対象ADR**: ADR-1096
**recon**: docs/handoff/ai-tenant-accounts/recon.md
**日付**: 2026-12-25
**担当**: Planner

状態: 設計審査済み（第4版。3回目の審査 APPROVE（review-3.md）の軽い指摘7件を反映）。求めの原文は recon §1。

## 1. 目的と範囲

- 目的: 翻訳と秘書に使う AI のアカウントを、会社ごとに自分の物で登録できるようにする。
- できるようにすること:
  1. 会社1と4が、別々の ChatGPT（月額）にログインを登録できる。
  2. どの会社も、自分の Gemini の鍵を登録できる。
  3. どの会社も、自分の OpenAI API の鍵を登録できる。会社1・4以外が ChatGPT を使う道は OpenAI API だけ。
- 対象外: LINE 解析（全社の仕事）、読み上げ（Google Cloud の別の鍵）、Claude の秘書、鍵の取得の代行、料金の請求、担当 AI の切り替えを会社の管理者に開くこと（今のままスーパー管理者だけ）。

## 2. 規則（1つだけ）

**会社の登録があればそれだけを使う。無ければ全社共通を使う。登録した物が失敗しても、共通に黙って替えない。**

| 使う AI（provider） | 会社の登録 | 登録が無い時 |
|---|---|---|
| gemini | 会社の鍵 | 全社共通の鍵（今と同じ） |
| openai（新しい） | 会社の鍵 | 使えない（共通の鍵は作らない） |
| codex（月額 ChatGPT） | 会社のログイン | 全社共通のログイン（今と同じ） |

- 暗号が解けない時も「登録はあるが使えない」と扱い、失敗にする。共通へ逃げない。
- 会社の文脈（RLS）が張られていないと、登録があっても0件に見える。読む関数は文脈が合っているかを同じ SQL で確かめ、合っていなければ例外にする。0件と取り違えて共通を使う事故を防ぐ。

## 3. DB（正本の置き場）

| 持つ物 | 正本 |
|---|---|
| API の鍵（gemini・openai） | 新しい表 `public.tenant_ai_credentials` だけ |
| 月額 ChatGPT のログイン | 容器のボリュームだけ（DB に写さない・今の決まり） |
| どの会社が何を使うか | 今の `ai_job_tenant_assignments`（変えない） |
| 月額 ChatGPT を使ってよい会社 | 今の `tenant_features` の行 `codex_subscription` |
| 選べる AI とモデル | 今の `ai_job_choices` |

### 3-1. `public.tenant_ai_credentials`

| 列 | 型 | 決まり |
|---|---|---|
| tenant_id | INTEGER NOT NULL | `tenants(id)` ON DELETE CASCADE |
| provider | TEXT NOT NULL | 名前つき CHECK `tenant_ai_credentials_provider_check`: `gemini`・`openai` |
| api_key_encrypted | TEXT NOT NULL | 空文字は CHECK で断る。今の Fernet（`backend/app/services/encryption.py`）で暗号化した値だけ |
| verified_at | TIMESTAMPTZ NOT NULL | 最後に確かめが通った時刻 |
| updated_by | INTEGER NULL | `users(id)` ON DELETE SET NULL |
| created_at / updated_at | TIMESTAMPTZ NOT NULL DEFAULT now() | |

- 主キー (tenant_id, provider)。1社1つの AI に鍵は1つ。
- RLS は ENABLE と FORCE。方針は `migrations/20261113_100000_create_secretary_rules.sql` と同じ形（会社が一致、または運営の文脈）。
- `salesanchor_app` に SELECT・INSERT・UPDATE・DELETE（役がある時だけ動く塊）。
- 末尾4字のヒントは列に持たず、読む時に暗号を解いて作る（同じ値を2か所に置かない）。
- AI 用の読み取りの窓は列名 `_encrypted` を自動で外す。鍵は出ない。クラウド用の見える表には足さない。

### 3-2. 使用の記録 `llm_usage_events`

- 列 `billed_to TEXT NOT NULL DEFAULT 'platform'` を足す。CHECK は `platform`・`tenant`・`unknown`。その1回を誰のアカウントで動かしたか。
- `unknown` は、会社の番号を付けて ChatGPT の容器に頼み、答えの `account` を受け取れなかった時だけ（時間切れ・不達・順番を取る前の `busy`）。どれだったかは同じ行の error_code で分かる。推測で platform や tenant と書かない。会社の番号を付けずに頼んだ時は、共通しか使われないので platform。
- 鍵の登録が無くて呼ばなかった openai の行は tenant（共通の鍵が無く、platform になりえない）。
- sdk の CHECK と Python の一覧に `openai-rest` を足すのは便 B（`migrations/20261117_100100_add_llm_usage_tts_characters.sql` と同じ作り直し方。すでにあれば何もしない）。
- `billed_to` が tenant・unknown の行は cost_usd を空にする。トークン数は残す。会社が払う金額を、わが社の費用の集計に混ぜないため。
- 会社の鍵で動く時は、わが社の予算（`tenant_llm_budgets`）を見ない・足さない。予算はわが社が払う費用の歯止めだから。月額 ChatGPT と同じ扱い。

### 3-3. 選択肢と印

- `ai_job_choices` の provider の CHECK に `openai` を足し、翻訳3つに openai / gpt-5.6-terra を足す（計3件）。
- 料金表に無いモデルを足す例外は ADR-1096 に書く。会社の鍵でしか動かず、わが社の費用にならないため。料金表には足さない（同じ名前の codex の行に費用が付いてしまう）。
- `tenant_features` に `codex_subscription` を会社1・4だけ true で入れる（ある会社だけ・ON CONFLICT DO NOTHING）。

### 比べて選ばなかった案

| 案 | 選ばない理由 |
|---|---|
| `ai_job_tenant_assignments` に鍵の列を足す | 同じ鍵が仕事3つ分に散る |
| `tenant_carrier_credentials` に混ぜる | 列が配送会社の形（client_id 等）で、値の決まりも別 |
| サーバーの .env に会社ごとの鍵 | 会社が自分で登録できない。会社の数だけ設定が増える |
| ChatGPT のログインも DB に入れる | CLI が自分で書き換えるので、DB と容器の2つがずれて片方が無効になる |
| 会社ごとに ChatGPT の容器を分ける | 会社が増えるたびに配備の設定が要る。メモリも倍になる |

## 4. 配線（backend）

### 4-1. 鍵を読む・書く所は1つ

backend/app/services/ai_credentials.py（新設）だけが表に触る。

- `credential_tenants(db) -> dict[int, frozenset[str]]`: スーパー管理の画面用。会社ごとに、登録がある AI の名前だけを返す（鍵も末尾4字も読まない）。運営の文脈（`app.is_operator`）が張られていなければ RuntimeError。
- `get_tenant_api_key(db, tenant_id, provider) -> str | None`: 無ければ None。会社の文脈が違えば RuntimeError。暗号が解けなければ `AiCredentialUnusable`。
- `list_status(db, tenant_id)`: 登録の有無・末尾4字・確かめた時刻・更新日時。値は返さない。
- `save_key`・`delete_key`・`verify_key(provider, key)`。
- 鍵は前後の空白と改行を除いてから、空白を含まない印字可の ASCII（0x21〜0x7E）20〜512字だけを通す。保存する時と読む時の両方で同じ確かめをする。合わない値を HTTP の見出しに入れると、道具（h11）の例外の文に鍵がそのまま出るため。
- 確かめは全部で20秒まで（画面の待ち25秒より短くする）。1つの道は8秒まで。超えたら「届かない」。
- Gemini で確かめるモデルは1つだけ: その会社の `translation_inbound` の今のモデル（`get_ai_assignment`）。会社の担当が gemini でない時は、全社の担当の Gemini のモデル。全部のモデルを確かめると、使っていないモデルのせいで正しい鍵を断るため。
- 外を呼ぶ所の例外は、種類だけを見て決まった理由に置き換える（`from None`）。例外の文をログ・応答・記録に渡さない。
- 確かめ方: OpenAI は `GET https://api.openai.com/v1/models/{model}`、Gemini は今の Client の `models.get`。どちらも文を作らないので費用も使用の記録も出ない。モデル名は `ai_job_choices` と全社の担当から読む（書き写さない）。
- 結果は4つ:

| 結果 | 起きたこと | 口の答え |
|---|---|---|
| 使える | 200 | 保存する |
| 断られた | 401、Gemini の 403、Gemini の 400 で API_KEY_INVALID | 422 `key_rejected` |
| モデルを使えない | 404、OpenAI の 403 | 422 `model_unavailable`「この鍵では翻訳に使うモデルを使えません。鍵の権限を確かめてください」 |
| 届かない | 時間切れ・5xx・429・そのほか | 503 `verify_unreachable` |

- Gemini の確かめは、`should_switch` が真になる失敗（場所の理由の 400 など）の時だけ、同じ会社の鍵でもう一方の道を1回試す。両方だめなら「届かない」。

### 4-2. Gemini に会社の鍵を通す

- `build_client(route, api_key=None)`: 渡されたらそれを使い、無ければ今の環境変数。環境変数を読む所は増やさない。
- `agenerate_content_routed(..., api_key=None)`: 初めの道と切り替え先の道の**両方**に同じ鍵を渡す。
- `_call_gemini(prompt, model, api_key=None)`: 鍵があれば `_ensure_api_key()` を飛ばす。
- `translate_inbound`・`generate_outbound_draft` は、会社の鍵を1回だけ読み、予算・費用・記録を §3-2 のとおり分ける。取り直しも同じ鍵。
- 会社の鍵が断られた時（Gemini の 400 API_KEY_INVALID・401・403）は新しい理由 `key_rejected`。暗号が解けない・形が違う時も `key_rejected`（直し方が同じ「登録し直し」のため）。429 は新しい理由 `quota`。共通の鍵の時は今のまま。
- 会社の鍵の Gemini が失敗した時は、`record_usage_isolated` で失敗の行を1つ書く（billed_to=tenant）。管理画面の「最後の失敗」はこの行を読む。共通の鍵の失敗は今と同じで書かない。
- 会社の鍵の「そのほかの失敗」の error_code: 時間切れは `timeout`、つながらない・5xx・そのほかの 4xx は `http_error`、空の答え・読めない答えは `unreadable`。画面への合図は今と同じ `failed`。
- 会社の鍵の時は、道の切り替えのログも翻訳の失敗のログも、例外の種類と状態の番号だけにする（応答の文は書かない）。共通の鍵の時は今のまま。

### 4-3. OpenAI API

- backend/app/services/openai_translate.py（新設）。HTTP の道具は今ある httpx。新しいライブラリは足さない。
- `POST https://api.openai.com/v1/responses`。必ず `store: false` を送る（既定は保存あり）。答えの形は `text.format` の json_schema・strict。道具は渡さない。リダイレクトは追わない。
- 時間は今の月額 ChatGPT の訳す時間と同じ40秒。`max_output_tokens` は 16,000（考える分を含む。足りずに途切れた答えは失敗にする）。
- 順番は今の `_codex_translate` と同じ: 読む物を全部読む → commit → 呼ぶ → 別の取引で記録 → 会社の文脈を張り直す → 保存。待つ間に DB の取引を握らない。
- 日本語・英語だけ、64KB まで、相手の文3通まで、裏の和訳の送り直し（混み合い・時間切れ・届かない）も月額と同じ。共通の部分は `_codex_translate` から取り出して両方で使い、写さない。
- 失敗の対応:

| 起きたこと | 理由 | 使用の記録 |
|---|---|---|
| 鍵の登録が無い | not_ready | not_ready |
| 暗号が解けない・形が違う | key_rejected | auth_failed |
| 401・403 | key_rejected | auth_failed |
| 429（残高不足 insufficient_quota） | quota | rate_limited |
| 429（それ以外） | busy | rate_limited |
| 時間切れ | timeout | timeout |
| つながらない・5xx | not_ready | http_error |
| 断り・途切れ・読めない答え | failed | unreadable |
| そのほかの 4xx | failed | http_error |

- `backend/app/services/translation_errors.py` に理由を2つ足す。`key_rejected`（503 `translation_key_rejected`「登録した AI の鍵が使えません。管理者に鍵の登録し直しを頼んでください」）と `quota`（503 `translation_quota`「登録した AI の利用枠の上限に達しました。少し待つか、管理者に残高と上限の確認を頼んでください」）。どちらも送り直さない。画面の対応表と ja / en も同じ便で足す。理由は2つとも便 A で足す。
- 使用の記録の値への対応も `backend/app/services/translation_errors.py` に置く: `key_rejected` → `auth_failed`、`quota` → `rate_limited`。表の値は増やさない。OpenAI の「それ以外の 429」などの対応は便 B で足す。
- 鍵・本文・相手の文・応答の本文はログにも例外の文にも出さない。

### 4-4. 指示文の正本を1つに保つ

- 今の `secretary-codex/` の翻訳の指示文4つと答えの形1つを `backend/app/services/translation_prompts/` へ移す（中身は1文字も変えない）。
- `secretary-codex/Dockerfile` はそこから COPY する。置き先の名前は `/app` のまま。`secretary-codex/Dockerfile.dockerignore`・`.github/workflows/build-images.yml` の変化の検知・`.github/workflows/secretary-containers-test.yml` の paths・`tests/sandbox/secretary-codex.sh` も合わせる。
- 差し込みの処理は JS と Python の2つになる。同じ入力と期待の出力の表（JSON 1つ）を両方の試験が読み、1文字でも違えば落とす。

### 4-5. 担当の切り替え（スーパー管理者）

- **全社の行の集計から会社の鍵の行を外す**（`billed_to <> 'tenant'`。便 A）。外さないと、1社の鍵が断られただけで、全社の担当に「ログイン切れ」が付く。`unknown` は容器の不達を見落とさないために残す。会社ごとの集計は変えない。
- **運営の文脈を張る**: `require_super_admin` は会社も運営も文脈を張らない。`tenant_features` と `tenant_ai_credentials` は FORCE RLS なので、そのままだと全社が「印なし・鍵なし」に見える。一覧と切り替えの口は、読む前に `set_operator_context` を張る。切り替えは確定の前に `reset_operator_context`、確定の後の読み直しでもう一度張り、返す前に外す。失敗の時は rollback の後に外す（前例 `backend/app/routers/super_admin_llm_budget.py`）。
- 全社の担当に openai は選べない（共通の鍵が無い）。全社の切り替えの口は 422 `choice_mismatch` で断り、選択肢の一覧にも出さない。
- `AiTenantTranslationChangeIn.provider` に `openai` を足す。
- 一覧は動いている会社を全部出す。行が無い会社は「全社の担当を使用中」として出す。会社ごとに、選べる AI と、選べない理由（鍵が未登録・月額の対象外）を返す。
- 切り替えの条件:

| 切り替え先 | 条件 | 満たさない時 |
|---|---|---|
| gemini | なし | — |
| codex | `codex_subscription` が true | 409 `codex_not_allowed` |
| openai | 会社の openai の鍵がある | 409 `key_missing` |

- 行が無い会社は、その場で3行を作る。記録の「前」は全社の担当。ただし、選んだ物が今の全社の担当と3つとも同じなら、行も記録も作らない（作ると全社の担当の変更に付いていかなくなる）。
- 切り替えと鍵の削除は、同じ会社の勧告ロック（`pg_advisory_xact_lock`）を最初に取る。行が無い会社でも順番がそろう。
- openai を使用中の会社は、openai の鍵を消せない（409 `key_in_use`）。上書きの登録はできる。gemini の鍵はいつでも消せる（共通に戻る）。画面で「消すと共通の Gemini に戻る」と先に出す。

### 4-6. 秘書

- 秘書の頼みにも会社の番号を付ける。担当が codex の時だけ。会社のログインがあればそれ、無ければ共通。使用の記録の `billed_to` は §3-2 と同じ決まり。
- 便 D で、会社の番号を送る変更と同時に `AgentEnvelope`（`backend/app/schemas/assistant.py`）へ `account` を足す。今の形は知らない欄を断るため。
- 番号を付けた頼みの成功の答えに `account` が無い時は、翻訳も秘書も失敗にする（`not_ready`・billed_to=unknown）。容器だけ古い版に戻った時に、共通で動いた答えを使わないため。
- 画面へ返す形・指示文・権限は変えない。

## 5. ChatGPT の容器（secretary-codex）

### 5-1. 置き場

- 共通: /home/node/.codex/auth.json（今のまま。動かさない・写さない）。
- 会社: /home/node/.codex/tenants/<会社の番号>/auth.json。会社の番号は 1〜2147483647 の整数だけ（文字列は断る）。
- `/translate`・`/intent` は `tenant_id` を任意で受ける。会社の置き場があればそれを CODEX_HOME にし、無ければ共通。**`tenant_id` があった頼みの時だけ**、答えに `account: "tenant" | "shared"` を足す（今の backend の秘書は知らない欄を断るので、番号の無い答えは1文字も変えない）。backend はこれで `billed_to` を書く。順番を取った後の失敗の答えにも足す。欄が無い答えは unknown。
- **登録済みの目印は、置き場のフォルダ `tenants/<番号>/` そのもの**。フォルダがあるのに auth.json が無い・読めない時は 503 `not_ready` にし、共通に替えない。フォルダの有無は `fs.statSync` で見て、「無い」（ENOENT）の時だけ未登録とする。権限などほかの失敗は 503。`existsSync` は権限の失敗も false にするので使わない。
- **どの置き場を使うかは、順番を取った後に決める**。並ぶ前に決めると、待つ間の解除や入れ替えで古い置き場を使う。`tenant_id` が無い頼みは、今の先頭の確かめ（共通のログインの有無）だけにし、見直しは足さない。
- `tenant_id` が無い頼みは今と同じ。古い backend と新しい容器の組で壊れない。
- 同時に1本は変えない。記録の欄の `account` も `tenant_id` があった頼みの時だけ足す。会社の番号は出さない。
- 時間切れの時は、codex の `close` を待ってから応答を返し、順番を返す。強制終了から3秒たっても来ない時は、待つのをやめて応答と順番を返す。応答を先に返すと、直後の頼みが `busy` になりうる。3秒は、秘書の80秒と足しても backend の待ち85秒に収まる長さ。
- 翻訳の指示文の置き場も、秘書の指示文と同じ形の環境変数で替えられるようにする（容器の外の試験で読むため）。既定は今と同じ自分の隣。

### 5-2. ログインの登録

固定の版 0.162.1 の `codex app-server` の `account/login/start`（`chatgptDeviceCode`）を使う（recon §4 で実物を確認）。

| 口 | すること |
|---|---|
| `POST /accounts/login/start` {tenant_id} | 一時の置き場 `tenants/.pending-<番号>-<乱数>/` を作り、app-server を起こし、アドレスと短いコードを返す。全体で同時に1件（ほかが動いていれば 409）。期限15分 |
| `GET /accounts/login/status?tenant_id=` | none / pending / completed / failed / expired。completed は1回だけ `newly_completed: true` |
| `POST /accounts/login/cancel` {tenant_id} | 止めて一時の置き場を消す |
| `POST /accounts/logout` {tenant_id} | 順番を取ってから、置き場を `tenants/.removed-<番号>-<乱数>/` へ rename し、その後で消す。進行中のログインも止める。共通は消せない |
| `GET /accounts` | 会社の番号ごとの ready・last_refresh・account_mark と、共通の account_mark |
| `GET /health` | **今の2項目のまま変えない**。同じ網のほかの容器からも読めるので、会社ごとの状態を出さない |

- 成功したら app-server を終わらせ、終わったことを確かめてから順番を取り、入れ替える。初めての会社は、auth.json だけを入れた一時のフォルダを `tenants/<番号>/` へ rename する（目印と中身が同時にできる）。2回目からは auth.json だけを rename で上書きする。途中で落ちても前のログインが残る。
- **順番**: 今の `running` と待ちの列に、管理用の `account` を足す。`release()` は account → intent → translate の順に通す。account の列は2件まで、待つのは90秒まで（秘書の1回の上限80秒より長くする）。超えたら解除は 429 `busy`、ログインは failed で、どちらも前の状態のまま。
- `acquire` は頼んだ側の接続が無くても待てるようにする（ログインの完了は応答を返した後に起きるため）。解除は頼んだ側が切れても、順番が来たら最後まで行う。
- codex は動く間に auth.json を書き換える。順番を取らずに消すと、動いている codex が書き戻しうる。順番の中だけで消すことで防ぐ。
- 失敗・期限切れ・取り消し・起動の時に一時の置き場（名前が `.pending-`・`.removed-` で始まる物だけ）を消す。app-server は孫の処理ごと止める。
- account_mark は auth.json のアカウント番号の SHA-256 の先頭8字。番号・メール・トークンは返さない。読めなければ空。
- 新しい口（/accounts と /accounts/…）は backend からだけ受ける。相手の住所が Docker の名前引き `backend` の答えに含まれる時だけ通し、違えば 403。同じ網のほかの容器に、アカウントを差し替えさせないため。
- 一度に受ける本文は 1KB まで。

### 5-3. backend の口

backend/app/routers/ai_accounts.py（新設）。会社の番号は必ずログイン中の会社から取り、画面から受け取らない。

| 口 | 権限 |
|---|---|
| GET `/integrations/ai` | `erp.view`（今の連携画面と同じ） |
| PUT / DELETE `/integrations/ai/keys/{provider}` | `require_tenant_admin` |
| POST `/integrations/ai/keys/{provider}/test` | `require_tenant_admin` |
| POST `/integrations/ai/chatgpt/login`・`/cancel`、GET `/login`、DELETE `/integrations/ai/chatgpt` | `require_tenant_admin` と `codex_subscription` |

- PUT は先に鍵を確かめる。断られた鍵（422 `key_rejected`）も、モデルを使えない鍵（422 `model_unavailable`）も、確かめに届かない時（503 `verify_unreachable`）も保存しない。前の鍵は残る。
- 確かめの間は DB の取引を閉じておく。
- ログインの完了は、次に状態を読んだ時に監査ログへ書く。画面を閉じて読まれなかった完了も、次に連携の画面を開いた時に補う。順番待ちの間は pending。容器の作り直しで途中のログインが消えた時は「もう一度始めてください」と出す（開始の監査ログは残る）。
- 監査ログ: 登録・上書き・削除・ログイン開始・完了・解除。会社・人・AI の名前だけ。鍵・コード・アドレスは書かない。
- 応答には `Cache-Control: no-store`。鍵の欄は §4-1 の形だけ（前後の空白は除く）。検証エラーの応答とログに入力値を返さない。
- 解除の口が容器を待つ時間は100秒。画面の `api.delete` は25秒で切れるので、この口だけ長い待ち（110秒）を渡せるようにする。画面は待つ間の表示を出す。応答が途中で切れた時は状態を読み直して表示する。
- 回数の上限: 鍵の登録・確かめ・ログイン開始は、会社ごとに1分10回まで。数えるのは今ある `backend/app/middleware/rate_limit.py` の `_check_rate_limit`（新しい数え方は作らない）。超えたら 429。

## 6. 画面

### 6-1. 連携の画面（新しいページ `integrations/ai`・「AI アカウント」）

- 前例の PayPal のページと同じ金型（PageLayout・Card・Badge・Button・入力欄・Modal）だけで作る。管理センターの API 連携に並べ、権限表にも足す。
- 上に「今の翻訳に使う AI」を1行（読むだけ）。
- カード3枚: Gemini の鍵／OpenAI API の鍵／ChatGPT（月額）。月額のカードは `codex_subscription` の会社だけに出す。
- 鍵のカード: 状態（自社の鍵を使用中・末尾4字／共通の鍵を使用中／未登録）、登録、接続を確かめる、消す（確認の Modal）。鍵の欄は password 型・自動入力なし・保存後に空にする。
- 月額のカード: 状態（自社のアカウント／共通のアカウント／未ログイン）、「ログインを登録」→ アドレスと短いコードと残り時間を表示 → 3秒おきに状態を確かめる → 完了か失敗を出す。画面を閉じたら確かめを止める。
- 会社のアカウントの印が共通と同じ時は「共通と同じアカウントです」と注意を出す（止めない）。
- 画面側の時間切れの文は、開始・状態の確かめ・取り消し・解除で分ける（D の審査の指摘。2026-12-26 追記）。
- 開始の返事が届かなかった時と 409 の時は、自社の手続きの状態を1回読む。`pending` ならエラーの文を出さず「取り消す」を出す。`pending` でない・読めない時は決まったエラーの文を出す。アドレスと短いコードは読み直しでは返らないので、続ける時は取り消して始め直す。
- 権限が無い人には読むだけの表示にする。文は全部 ja / en の鍵で出す。

### 6-2. スーパー管理の「会社ごとの翻訳」

- 会社の行に、使う鍵・アカウントの種類（自社／共通／未登録）を足す。選べない AI は理由つきで選べなくする。
- ログインの状態と更新日時は、会社の登録があれば会社の値（容器の `GET /accounts`）、無ければ共通の値（`/health`）を出す。会社の登録が壊れている時に、共通の値で「使える」と出さない（2026-12-26 追記）。
- 会社1と4が同じ印の時は、両方の行に注意を出す。ほかの会社のアカウントのことは、会社の画面には出さない。

## 外部・過去事例の参照と我々への応用

- 配送会社の鍵（ADR-125・ADR-128。`backend/app/services/carrier_credentials.py`）: 会社ごとの暗号化・値を返さない・管理者だけが書く・監査ログ。同じ型を使う。
- 受信箱の翻訳（docs/handoff/inbox-translation-chatgpt/design.md）: 会社の行→全社の行の順、失敗を黙って替えない、commit してから外を待つ。同じ型を使う。
- OpenAI の公式資料（Context7・2026-12-25 に確認）: Responses API の `store` は省くと保存される。`max_output_tokens` は考える分を含む。429 は回数制限と残高不足の両方。§4-3 に入れた。
- 数値の成功事例は見つけていない。設計の合否は下の受け入れ基準だけで決める。

## 受け入れ基準

| 基準 | 検証方法 |
|---|---|
| A1 会社1の鍵と会社4の鍵を別々に登録でき、会社1の文脈から会社4の行が0件 | 本物の PostgreSQL の試験（RLS を効かせた役で読む） |
| A2 会社に Gemini の鍵がある時、2つの道のどちらでも会社の鍵だけが Client に渡る | `backend/tests/test_gemini_route.py` に追加。共通の鍵が1回でも渡れば不合格 |
| A3 会社の鍵が断られた・暗号が解けない・形が違う・文脈が違う時、共通の鍵を使う回数が0 | 4つの場合の試験 |
| A4 会社の鍵で動いた行は billed_to=tenant・cost_usd が空・予算の数字が変わらない。容器の答えが無い時は unknown | 本物の PostgreSQL の試験 |
| A4b 会社の Gemini の鍵の失敗（断られた・429・暗号が解けない）が、決まった理由と使用の記録の1行になる | 場合ごとの試験 |
| A5 登録が無い会社の Gemini は、鍵・予算・費用・記録が今と同じ | 今ある翻訳の試験が、確かめの文を変えずに全部合格（下の「試験の準備」だけ足してよい） |
| A6 OpenAI への頼みに必ず store=false が入り、鍵は Authorization の見出しにだけある | 送った中身を調べる試験 |
| A7 §4-3 の失敗の表が全行そのとおり | 行ごとの試験と、画面の対応表の突き合わせ |
| A8 断られた鍵・モデルを使えない鍵・届かない時は保存されず、前の鍵が残る。場所の理由の 400 は、もう一方の道で確かめる。20秒で終わる | 口の試験 |
| A9 鍵の値が応答・ログ・監査ログ・検証エラーに出る回数が0 | 目印の鍵を入れて全部の出力を調べる試験。前後や途中に空白・改行・日本語を含む鍵と、道具が例外を出す場合も入れる |
| A10 一般の利用者は登録・削除・ログイン開始ができず 403 | 口の試験 |
| A11 会社1の頼みは会社1の置き場、会社4は会社4、登録なしは共通で codex が起きる。フォルダがあって auth.json が無い・読めない時は 503 で、共通で起きる回数が0 | `node --test`（偽の codex が受け取った CODEX_HOME を記録） |
| A11b `tenant_id` の無い `/intent`・`/translate` の答えの欄、`/health` の答え、記録の欄が今と同じ | 今ある `node --test` と `tests/sandbox/secretary-codex.sh` が合格。変えてよいのは指示文の置き場に関する所だけ（環境変数・ファイルの場所・一覧と数）。確かめの中身は変えない |
| A12 ログインの失敗・期限切れ・取り消し・途中の停止で、前の auth.json が1バイトも変わらない。実行中に解除や入れ替えを頼むと終わるまで待ち、待っていた次の頼みは新しい状態で動く。実行中の codex が書き戻しても、解除の後に置き場が残らない | `node --test` |
| A13 backend 以外からの /accounts と /accounts/… は 403 | `node --test` と `tests/sandbox/secretary-codex.sh` |
| A14 版の固定した本物の codex で、ログイン開始がアドレスとコードを返す | 容器の試験場（ログインはしない） |
| A15 会社1・4以外は codex に切り替えもログイン開始もできない。鍵なしで openai に切り替えられない。逆に、印がある会社・鍵がある会社は切り替えられ、一覧の表示も正しい。終わった後の接続に運営の文脈が残らない | **RLS が効く役**で口を呼ぶ本物の PostgreSQL の試験 |
| A16 openai を使用中の会社の鍵の削除と、同時の切り替えがぶつかっても「openai なのに鍵が無い」会社が0 | 2つの接続を使う本物の PostgreSQL の試験 |
| A17 指示文の移動の前後で中身のハッシュが同じ。JS と Python の組み立てが全例で一致 | ハッシュの照合と共通の表の試験 |
| A18 画面の文が全部 ja / en の鍵で、金型以外の部品・色の直書きが0 | 今ある CI の検査と画面の試験 |
| A18b 会社の登録がある時、管理画面のログインの状態と更新日時が会社の値になる。登録が無い時は共通の値のまま | `backend/tests/test_super_admin_ai_jobs.py` |
| A18c 開始の返事が届かない時と 409 の時、自社の手続きが `pending` なら「取り消す」が出てエラーの文が0件。それ以外は決まった文が出る。時間切れの文が操作ごとに違う | `frontend/src/pages/integrations/AiAccountsChatgpt.test.tsx`。今ある「開始の失敗」の試験は、状態の答えを `none`（自社の手続きが無い時）にする。確かめの文は変えない |
| A19 本番で、登録が無いまま今の翻訳と秘書が動き続ける | 配備後に使用の記録と容器の記録を読む |
| A20 本番で、会社1と4の印が別々になる | 本人のログイン後に管理画面（読み先は GET /accounts）で確かめる（本人の操作待ち） |

試験の準備（A5）: 模擬の DB（AsyncMock）を使う翻訳の試験は、鍵の読み取りが1回増えると、用意した返事の順番がずれたり型の失敗になったりする。その試験には「会社の鍵は未登録」を返す共通の準備（`get_tenant_api_key` を None にする fixture）を足す。確かめの文（assert）は変えない。鍵の読み取りそのものは、模擬でなく本物の PostgreSQL で試す。流す migration の一覧を自分で持つ本物の PostgreSQL の試験（`backend/tests/test_translation_tenant_assignment_pg.py` など）には、新しい migration を一覧に足し、受け口を直接呼ぶ所には会社の文脈を張る準備を足す。

## 技術 How・KPI

- KPI: 会社の登録があるのに共通で動いた回数 0。別の会社の登録で動いた回数 0。
- unknown の件数も error_code ごとに数える。timeout が多い時は時間切れの、busy が多い時は混み合いの原因を先に直す（unknown を上の0件の証拠に使わない）。
- 数え方: 使用の記録の billed_to と会社の番号、容器の記録の account。

## 弊害・トレードオフ

| 弊害 | 対処 |
|---|---|
| 会社の鍵が切れると翻訳が止まる | 黙って替えない決まり。画面に「鍵の登録し直し」の文を出し、管理画面に最後の失敗を出す |
| OpenAI API の訳の質は測っていない（鍵がまだ無い）。月額で測った指示文とモデルの名前は同じだが、頼み方が違う | 最初に使う会社が決まった時に例文で測ってから切り替える。切り替えはスーパー管理者だけなので、勝手に始まらない |
| 暗号の鍵 `METADATA_FERNET_KEY` を失うと全部登録し直し | 配送会社の鍵と同じ弱点。新しい秘密は増やさない |
| 月額の同時1本は会社が2つでも変わらない | 今の混み合いの記録で数え、増えたら別に考える |
| 個人契約の ChatGPT とのデータの取り扱いの契約は確認できていない | PO 決定（2026-12-24「2」）のまま。会社1・4だけ |
| 会社の利用を Google / OpenAI のアカウント側の設定（学習の可否など）に任せることになる | 画面に「データの扱いは、登録したアカウントの設定に従います」と出す |

## 計画票

| 順 | 内容 | 担当 | 戻し方 |
|---|---|---|---|
| 0 | この設計書と ADR | Opus | 文書だけ |
| A | 表・使用の記録の列・ai_credentials.py・Gemini に鍵を通す・鍵の口（gemini だけ）・連携の画面（Gemini のカード1枚） | Sonnet | コードを戻す。表と列は残してよい（既定は platform） |
| C | 容器: tenant_id・ログインの口・指示文の移動 | Sonnet | D が出ていれば先に D を戻す。そのあと前の画像に戻す。会社の置き場は残っても読まれない |
| B | OpenAI API・選択肢・`codex_subscription` の行・openai の鍵の口とカード・切り替えの条件・スーパー管理の画面 | Sonnet | 会社を gemini に戻してからコードを戻す |
| D | backend から会社の番号を送る・`AgentEnvelope` に `account` を足す・`AgentCallError` に `account` を持たせる・月額のログインの口と画面 | Sonnet | コードを戻すと全社共通のログインに戻る |

- **表・列・選択肢の移行は、それを使うコードより先に別の PR で本番に出す**（A と B）。本番への反映は、コードの切り替え（`.github/workflows/deploy.yml` の Step 3b・3c）の後に移行を流す（同「Run database migrations」）。1つの PR にすると、その間は新しいコードが無い表を読み、A19（登録が無いまま今の翻訳と秘書が動き続ける）を満たせない。A の表は #5989 で先に出した。
- openai の鍵の口を A に入れない理由: 確かめに使うモデル名は選択肢の表から読み、その行は B で足す。使えない鍵の欄を先に見せないためでもある。表の CHECK は A で両方を許す。
- A と C は触るファイルが重ならないので並行。B は A と C の後、D は B の後（どちらもスーパー管理の画面と翻訳の処理に触るため）。
- 古い容器は、会社の番号の付いた翻訳を断り、秘書の番号は無視して共通で動かすので、容器（C）が本番に出たことを確かめてから D を出す。
- D の `codex_subscription` は B の切り替えの条件が読む。印の migration は B に入れる（B だけ出ても会社1・4の切り替えが壊れない）。
- 会社の鍵の登録と ChatGPT のログインは本人が画面で行う。AI は鍵もコードも入れない。

## 継続

- 配備の後: 使用の記録で billed_to と会社の食い違い0を見る。
- 本人の登録の後: A20 を確かめる。
- 個人情報の説明の下書きは、会社ごとの登録に合わせて直してから PO に出す（別の作業）。

## 維持の仕組み

- 守り手: backend/tests/test_gemini_route.py
- 守り手: secretary-codex/server.test.mjs
- 守り手: .github/workflows/secretary-containers-test.yml
- 鍵の期限切れは人が登録し直す（人手で守る。理由: 鍵の発行は会社のアカウントの中の操作で、代わりにできない）。
