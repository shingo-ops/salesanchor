# Phase 3 設計 — AI の使い所の一覧と、会社ごとの選択

**対象ADR**: ADR-1096
**recon**: docs/handoff/ai-tenant-choice/recon.md
**日付**: 2026-12-28
**担当**: Planner

状態: 設計案作成済み・自己審査 APPROVE（§最後）。案の選択は PO（2026-12-28「1,」）。本文は PO 未読。

## 1. 目的と範囲

- 目的: 会社の人が「どこで、どの AI が動いているか」を1つの画面で見られ、会社の管理者が翻訳と秘書の AI をその場で選べる。
- 対象: 会社の「AI アカウント」の画面、秘書の担当の会社ごとの読み書き、運営の画面の会社の表の1列。
- 対象外: 在庫の解析の切り替え、秘書の声の切り替え、選択肢の追加、鍵とログインの登録の作り（ADR-1096 のまま）、3社目以降に秘書を開くこと。

## 2. 見える変化

| | 変更前 | 変更後 |
|---|---|---|
| 一番上のカード | 「今の翻訳に使う AI」の1行だけ | 使い所の表。使い所・今の AI・使うアカウント・「変更」 |
| 翻訳の AI | 運営だけが変えられる | 会社の管理者も変えられる |
| 秘書の AI | 全社で1つ | 会社ごとに選べる。選ばない会社は全社の設定のまま |
| 在庫の解析 | 出ていない | 出さない（追補。運営だけが使うため） |
| 秘書の声 | 出ていない | Google の読み上げと表示。変えられない |

秘書の入口の印が無い会社には、秘書と秘書の声の行を出さない。

## 3. DB（保存先は増やさない）

- `public.ai_job_tenant_assignments` の job_key の CHECK に `secretary_intent` を足す migration を1つ作る。
  - 制約の名前は同じ。定義に `secretary_intent` が無い時だけ作り直す（`migrations/20261226_100000_add_openai_api_choices.sql` と同じ形）。
  - 選択肢・担当の行は足さない・変えない。流しても、どの会社の動きも変わらない。
- 表・列・置き場は増やさない。
- 1つの PR でよい理由: 新しいコードが移行より先に動く数分の間も、読むのは今ある表と列だけ。秘書の AI を選ぶ操作だけが失敗し、書きかけは残らない。

## 4. 配線（backend）

### 4-1. 担当の読み書き（`backend/app/services/ai_assignment.py` だけ）

- 会社の行を読む SQL のうち、`_LIST_TENANT_ASSIGNMENTS_SQL`（JOIN の条件に足す。行の無い会社を落とさない）と `_LOCK_TENANT_ASSIGNMENTS_SQL` を、渡した仕事だけに絞る。`_TENANT_USES_PROVIDER_SQL` は絞らない（鍵を消せるかは全部の仕事で見る）。
- `change_tenant_translation` の鍵の確かめは、`ai_credentials` の新しい関数 `is_registered(db, tenant_id, provider)` に替える。運営の文脈か、その会社の文脈の時だけ答え、ほかは RuntimeError。鍵の列は読まない。
- 新しい関数 `change_tenant_secretary(db, tenant_id, provider, model, user_id)`:
  1. `lock_tenant_ai` を取る。動いている会社かを見る。
  2. 印 `secretary_chat` が無ければ `AiSwitchNotAllowed("secretary_not_enabled")`。provider が codex で印 `codex_subscription` が無ければ `AiSwitchNotAllowed("codex_not_allowed")`。
  3. 選択肢の表に job_key・provider・model が合う行が無ければ `AiChoiceMismatch`。
  4. 会社の行が無く、選んだ物が全社の担当と同じなら何も書かず False。会社の行と同じでも False。
  5. 会社の行を足すか変え、`ai_job_assignment_history` に会社の番号つきで1行書く。確定は呼び手。
- 秘書の口（`backend/app/routers/assistant.py:271`）は `get_ai_assignment(db, "secretary_intent", tenant_id)` に替える。ほかは変えない。

### 4-2. 会社の口（`backend/app/routers/ai_accounts.py`）

`GET /integrations/ai` の答えに `uses`（使い所の配列。既定は null）を足す。値を入れるのは GET だけ。

| 欄 | 中身 |
|---|---|
| `use_key` | `translation`・`secretary`・`secretary_voice` |
| `provider`・`model` | 今の担当。声は `google`・null |
| `uses_default` | 会社の行が無く、全社の設定で動いている時 true |
| `account` | `own`・`own_unready`・`shared`・`none`・`unknown`。gemini と openai は鍵の状態、codex はログインの状態、claude・声は `shared` |
| `changeable` | 翻訳と秘書だけ true |
| `choices` | `provider`・`model`・`reason`（選べる時は null） |

- 翻訳の今の担当は、今と同じく受信の翻訳の行で代表する（3つは必ずまとめて変わる）。モデル名をコードに書かない。
- 翻訳の `choices` は AI ごとに1つ。モデルは `change_tenant_translation` が実際に選ぶ物と同じ（gemini は全社の担当、ほかは最新の選択肢）。選ぶ規則は1つの関数にして、一覧と切り替えの両方が使う。全社の担当が gemini でない仕事が1つでもあれば gemini は出さない。
- 秘書の `choices` は選択肢の表の全部。
- 今の担当が `choices` に無い時は、先頭に足す（`reason` は null。選んでも何も変わらない）。
- 選べない理由:

| `reason` | いつ |
|---|---|
| `codex_not_allowed` | codex で、月額の印が無い会社 |
| `key_missing` | openai で、会社の鍵が無い |
| `not_ready` | codex でログインの状態が own・shared のどちらでもない。claude で容器の `/health` が ready でない |

- 容器を待つ間は取引を開いたままにしない（commit してから待ち、`reset_tenant_context` で張り直す。ADR-072）。Claude の確かめは秘書の入口がある会社だけ、2秒まで。今スーパー管理の口にある `/health` の読み方（`backend/app/routers/super_admin_ai_jobs.py:205`）を `backend/app/services/codex_agent.py` へ移し、両方がそれを使う。

`PUT /integrations/ai/uses/{use_key}`（新規）: 本文 `{provider, model}`、会社の管理者だけ。成功は 204。

| 場合 | 返事 |
|---|---|
| `use_key` が translation・secretary 以外 | 404 `not_found` |
| 秘書の入口が無い会社の secretary | 409 `secretary_not_enabled` |
| 選んだ物が一覧に無い | 422 `choice_mismatch` |
| 一覧にあるが選べない | 409 とその `reason` |
| 今と同じ物 | 204。何も書かない |

- 一覧は GET と同じ関数で作り直して確かめる。そのあと 4-1 の関数が、錠を取ってから DB の条件をもう一度確かめる。
- 変えた時だけ監査ログに1行書く（表の名前 `ai_job_tenant_assignments`、前後の provider と model、使い所）。同じ取引で確定する。
- 会社の番号はログイン中の会社だけから取る。本文やアドレスから受け取らない。
- `backend/app/realtime/topics.py` に、同じ画面のほかの口と同じ形で登録する。

### 4-3. 運営の口（`backend/app/routers/super_admin_ai_jobs.py`）

- 会社の行に `secretary`（provider・model・uses_global。入口の印が無い会社は null）を足す。見るだけ。会社が自分で選んだことを運営が見落とさないため。

## 5. 画面

- `frontend/src/pages/integrations/AiAccountsPage.tsx` の一番上のカードを、`DataTable` の表に替える。変更は `Modal` の中の `Select` と `Button`（`frontend/src/pages/super-admin/components/AiJobsSection.tsx` と同じ金型）。新しい部品・色や寸法の直書きは作らない。
- 列: 使い所（名前と短い説明）・今の AI（「ChatGPT・gpt-5.6-terra」の形）・使うアカウント・「変更」。変えられない行は、ボタンの代わりに理由の文。
- 「変更」は会社の管理者にだけ出す。選べない AI は理由つきで選べなくする。違う物を選ぶと「〇〇から△△に変えます」の文を出し、押すと保存する。失敗した時は次にすることを出す（ADR-1071）。
- `uses` が無い答え（配備の途中の古いサーバー）では、今の1行を出す。
- 文は全部 `t()`、`frontend/src/locales/ja.json` と `frontend/src/locales/en.json` に同じキー。「担当」という語は会社の画面に出さない。
- 運営の表に「チャット秘書」の列を1つ足す。

## 比べて選ばなかった案

| 案 | 選ばない理由 |
|---|---|
| 在庫の解析も会社ごとに選ぶ | 解析は全社で1回。替えると全社の在庫の読み取りの正確さが変わる。PO が案1を選んだ |
| 会社の設定の新しい表を作る | 正本が2つになる。今の表で足りる |
| 運営だけが選べるまま、表示だけ足す | PO の求め（選択できるようにしたい）を満たさない |
| 「全社の設定に戻す」ボタン | アプリの DB の役に行を消す権限が無い。同じ AI を選べば今の動きは同じになるので、求めが出てから考える |

## 外部・過去事例の参照と我々への応用

- 運営の画面の切り替え（`docs/handoff/inbox-translation-chatgpt/design.md`、本番反映済み）: 選べない理由を出す・錠を取ってから確かめ直す・記録を同じ取引で書く。同じ型を使う。
- 社外の事例は調べていない。理由: 今ある切り替えの型を別の権限に開くだけで、社外の数値を成功の証明に使わない。合否は下の受け入れ基準だけで決める。

## 受け入れ基準

| 基準 | 検証方法 |
|---|---|
| B1 会社1で秘書を claude に変えると、会社1の秘書だけが claude で動き、会社4は全社の設定のまま | 本物の PostgreSQL の試験と、秘書の口の試験 |
| B2 会社の管理者が翻訳を変えると3つの仕事が一度に変わり、履歴が3行・監査ログが1行 | 本物の PostgreSQL の試験（会社の文脈・RLS を効かせた役） |
| B3 会社の管理者でない人の PUT は 403。画面に「変更」が出ない | 口の試験と画面の試験 |
| B4 §4-2 の返事の表の5つの場合が全部そのとおりで、断った時は DB が1行も変わらない | 口の試験と本物の PostgreSQL の試験 |
| B5 秘書の行だけがある会社で、運営の「会社ごとの翻訳」の表示と切り替えの結果が、行が無い会社と同じ | 本物の PostgreSQL の試験 |
| B6 秘書の行がある会社で openai の鍵の削除の可否が今と同じ | 本物の PostgreSQL の試験 |
| B7 登録も選択もしていない会社の翻訳・秘書の動きが今と同じ | 今ある試験が全部合格 |
| B8 秘書の印が無い会社の一覧は翻訳の1行だけで、Claude の容器を呼ばない | 口の試験 |
| B9 容器を待つ間に DB の取引が開いていない | commit の後に呼ぶことを見る試験 |
| B10 一覧の翻訳のモデルと、選んだ後に実際に入るモデルが同じ | 本物の PostgreSQL の試験（同じ AI の選択肢が2つある状態で） |
| B11 migration を2回流して結果が同じ。知らない job_key は今までどおり断る | 使い捨ての PostgreSQL の試験 |
| B12 `uses` の無い答えでも画面が壊れない。日本語と英語のキーが同じ | 画面の試験と i18n の検査 |
| B13 本番: 会社1の「AI アカウント」に3行が出て（追補の前は4行。PO が 2026-12-28 に目視）、値が DB と一致する | 本番の DB の読み取りと、PO の目視 |
| B14 本番: 反映の後、1時間の記録に今回のコードの例外が0件 | 容器の記録 |

## 追補（2026-12-28）: 解析の行を消し、表の余白を直す

PO の言葉（本番の画面を見て）: 「在庫の解析…これはシステム管理者と私だけが使用するものなので個々で表示しなくていいから削除。テーブルは金型を使って開発したか？左詰めで表示していて見栄えが悪い」

### 見える変化

| | 変更前（本番 12/28） | 変更後 |
|---|---|---|
| 行（秘書がある会社） | 翻訳・チャット秘書・秘書の声・在庫の解析の4行 | 翻訳・チャット秘書・秘書の声の3行 |
| 行（秘書が無い会社） | 翻訳・在庫の解析の2行 | 翻訳の1行 |
| 表の左右の余白 | 0px。文字が枠の端に付く | 16px（`DataTable` の本来の値） |
| 「変更」の列 | 左寄せ。右が大きく空く | 右寄せ |
| 枠 | 古い `.card` クラス | 金型 `SectionCard`。枠と枠の間は金型 `Stack`（gap 4） |

在庫の解析の担当は、運営の「AI の担当」の画面で今までどおり見る。解析の動き・担当の設定・DB は変えない。

### 原因

- 表は金型 `DataTable`。枠が古い `.card` で、`frontend/src/components.css` の `.card th` と `.card td` が左右の余白を 0 に上書きしていた。
- `.card` の中に `DataTable` を置く画面は、ここだけ（画面のファイル 374 個を台本で照合）。

### 直し方

1. `backend/app/routers/ai_accounts.py`: `_uses()` の解析の行、`UseKey` の `line_extraction`、`_EXTRACTION_JOB_KEY` を消す。会社の画面に運営だけの情報を返さない。
2. `frontend/src/pages/integrations/AiUsesSection.tsx`: 表の枠を `SectionCard`、`uses` が無い時の枠を `Card` にする。`USE_TEXT` に無い使い所は描く前に除く（配備の途中の古いサーバーが解析の行を返しても落ちない）。「変更」の列に `align: "right"`。
3. `frontend/src/pages/integrations/AiAccountsPage.tsx`: 鍵とログインの枠も `SectionCard` にし、並びを `Stack` で包む。3種類の枠の余白をそろえるため。
4. `frontend/src/components.css`: `.card th` と `.card td` を `.card :where(table:not(.comp-table__table)) th`（td も同じ）にする。`:where` は強さを変えないので、ほかの表の見た目は同じ。次に誰かが `.card` の中に `DataTable` を置いても崩れない。
5. 使わなくなった文言3つ（`useExtraction`・`useExtractionHint`・`useExtractionFixed`）を ja と en の両方から消す。

選ばなかった案: 画面だけ直して裏側は解析を返し続ける（使わない情報が会社の画面に届き続ける）。この画面専用の CSS を足す（金型の外の書き方が増える）。

### 追補の受け入れ基準

| 基準 | 検証方法 |
|---|---|
| T1 秘書がある会社は3行、無い会社は1行。答えのどこにも `line_extraction` が無い | `backend/tests/test_ai_uses_pg.py` |
| T2 古いサーバーの答えに解析の行があっても、画面は落ちず、その行を出さない | `frontend/src/pages/integrations/AiAccountsPage.test.tsx` |
| T3 768px と 1280px で、見出しとセルの左右の余白が 16px、「変更」の列が右寄せ | ブラウザで計算後の値を読む試験 `frontend/tests-e2e/visual-language/ai-accounts-table.spec.ts` |
| T4 390px でカード表示になり、横にはみ出さない | 同上 |
| T5 `.card` の中に置いた `DataTable` も左右 16px、普通の表は今と同じ左右 0px | 同上。画面に両方の表を差し込んで計算後の値を読む |
| T6 この画面に `className="card"` が 0 件。日本語と英語のキーが同じ | 検索と i18n の検査 |
| T7 今ある試験が全部合格 | 自動確認 |
| T8 本番: 会社1の画面が3行で、余白がそろっている | PO の目視 |

戻し方: この変更のコードを戻す。DB は触らないので戻す物が無い。

追補の自己審査（同じ AI による）: APPROVE。DB の書き込みの道は変わらない。`uses` を読むのはこの2つの画面ファイルだけ。古い画面と新しいサーバーの組み合わせでは、行が1つ減るだけで落ちない。

## 技術 How・KPI

- KPI: 会社の選択と違う AI で動いた回数 0。使用の記録の provider と、その時刻の担当の行を比べて数える。
- KPI: 一覧の値と担当表の食い違い 0。

## 弊害・トレードオフ

| 弊害 | 対処 |
|---|---|
| 会社が選んだ AI が後で使えなくなる | 黙って替えない。一覧の「使うアカウント」に状態を出す |
| 会社の行ができると、全社の設定を変えても付いてこない | 一覧に「全社の設定」かどうかを出す。運営の表でも見える |
| 会社が秘書を claude にすると、全社共通の契約の利用が増える | 秘書の入口があるのは会社1と4だけ。3社目に開く前に PO に聞く |
| 会社の管理者が、訳の質を測っていない AI を選べる | openai は会社の鍵が要る。codex は会社1と4だけで、月額の訳は PO が30件を確かめた |

## 計画票

| 順 | 内容 | 担当 | 戻し方 |
|---|---|---|---|
| 0 | この設計書と ADR の追記 | Opus | 文書だけ |
| 1 | migration・backend・画面・試験を1つの PR で | Sonnet（クラウド） | コードを戻す。秘書は全社の設定に戻る。広げた CHECK は残してよい |
| 2 | 審査・GO 記録・マージ・本番の確かめ（B13・B14） | Opus | — |

戻す時の注意: 秘書の会社の行が残ったまま古いコードに戻すと、運営の「会社ごとの翻訳」の表に秘書の AI が混ざって見える。翻訳と秘書の動きには影響しない。

## 継続

- 反映の後、使用の記録で KPI を1回数える。
- 新しい AI の使い所を作る時は、一覧に1行足す。漏れは B8 の試験（行の数と名前）では見つからないので、設計の審査で見る。

## 維持の仕組み

- 守り手: backend/tests/test_translation_tenant_assignment_pg.py
- 守り手: backend/tests/test_assistant_router.py
- 守り手: frontend/src/pages/integrations/AiAccountsPage.test.tsx

## 自己審査（Architect・2026-12-28。同じ AI による審査）

- 判定: APPROVE。
- 表の決まりを全部の書き込みの道に照らした: 主キー（会社・仕事）は錠と行の読み取りで守る。外部キー（選択肢・仕事）は、選択肢を仕事で絞って選ぶので満たす。CHECK は §3 で広げる。DELETE は使わない。
- 文脈: 会社の文脈で読む表は、担当・選択肢・記録（RLS なし）、`tenants`（読み取り自由）、`tenant_features`・鍵の表（自社の行だけ）。運営の文脈でも `change_tenant_translation` は今までどおり動く。
- 直した点: 鍵の削除の確かめ（`_TENANT_USES_PROVIDER_SQL`）も絞る案は、将来 openai を使う仕事が増えた時に使用中の鍵を消せてしまうのでやめた。
- 残り: Claude の容器の本番の ready は未確認。ready でなければ「選べない」と出るだけで、今の動きは変わらない。
