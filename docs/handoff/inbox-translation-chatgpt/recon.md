# 受信箱の翻訳を ChatGPT に頼む — 今の状態の確認（草案 2026-12-22）

基準: origin/main 207e640a6。本番は読み取りだけ（変更0）。設計は [design.md](design.md)、例文は [sample-messages.md](sample-messages.md)。

## PO の言葉（2026-12-22）
- 「英訳も和訳も月額のchatgptに依頼する形にする」
- 「テナント00１とテナント004だけにまず実装して小さく試す」（同じ返事で、スタッフも使える・よその会社が加わる前にもう一度聞く、の案を選択）
- 「公式サイトを確認することは禁止する」→ 公式サイトに書かれた利用条件は PO 指示により未確認

## 既存の決まり（docs/adr と docs/specs を翻訳・担当・会話で検索）
| 文書 | 守ること |
|---|---|
| `docs/adr/ADR-1058-ai-job-assignments.md` | AI の担当の正本は DB の担当の表。読む所は1か所 |
| `docs/adr/ADR-110-sa-translation-subsystem.md` | 自動送信しない・人が確かめて送る・原文は変えない・用語集を守る |
| `docs/adr/ADR-141-inbound-translation-entry.md` | 受信の翻訳は標準の入口から |
| `docs/adr/ADR-072-tenant-schema-prefix-enforcement.md` | commit の直後に会社の文脈を張り直す |
| `docs/adr/ADR-027-ui-internationalization.md`・`docs/adr/ADR-067-design-token-enforcement.md`・`docs/adr/ADR-144-ui-component-governance.md` | 文字は翻訳キー・見た目はトークン・部品は金型 |
| `docs/specs/inbox/translation-glossary/kgi.md` | 翻訳と用語集の承認済みの合格条件9項目。今回は変えない |
| `docs/handoff/secretary-chatgpt/design.md:195`・`docs/handoff/secretary-chatgpt/design.md:202` | 翻訳を担当の表から読む段は未実施。記録の道に触る便はほかの便と同じ日に出さない |

## 事実
| # | 事実 | 根拠 |
|---|---|---|
| F1 | 翻訳の AI は担当の表を読まず、環境変数か固定値で決まる | `backend/app/services/message_translator.py:50`・`backend/app/services/message_translator.py:51` |
| F2 | 担当の表は仕事ごとに全社で1行。会社ごとの担当は持てない | `migrations/20261103_120000_create_ai_job_assignments.sql`（表 ai_job_assignments。主キーは job_key） |
| F3 | 担当を読む所は1か所。行が無ければ止まる | `backend/app/services/ai_assignment.py:33` |
| F4 | 予算の行が無い会社の翻訳は、AI を呼ばずに止まる。本番で行があるのはテナント4と6だけ | `backend/app/services/message_translator.py:463`・`backend/app/services/message_translator.py:617`、本番の読み取り |
| F5 | AI を待つ前に取引を閉じていない | `backend/app/services/message_translator.py:468`・`backend/app/services/message_translator.py:508`、`backend/app/services/message_translator.py:624`・`backend/app/services/message_translator.py:647` |
| F6 | 和訳は自信が低い時か長い時に、別のモデルなら取り直す。今は両方同じモデルなので取り直しは起きない | `backend/app/services/message_translator.py:481` |
| F7 | ChatGPT の容器の頼み口は秘書用の1つだけ。同時に1本で、重なると 429 を返す | `secretary-codex/server.mjs:224`・`secretary-codex/server.mjs:249` |
| F8 | 容器の本文の上限は16KB、時間切れは80秒 | `secretary-codex/server.mjs:18`・`secretary-codex/server.mjs:15` |
| F9 | 裏の和訳は失敗しても自動で送り直さない（設定はあるが呼び出しが無い） | `backend/app/tasks/translation.py`（translate_inbound_message） |
| F10 | 画面で切り替えられる仕事は秘書だけ。ほかは 409 | `backend/app/routers/super_admin_ai_jobs.py:260` |
| F11 | 秘書は、取引を閉じる→容器を待つ→別の取引で記録、の順。翻訳の手本になる | `backend/app/routers/assistant.py:314`・`backend/app/routers/assistant.py:176` |
| F12 | 翻訳の使用記録はテナント4が1件・テナント6が2件。すべて受信の和訳で gemini-3.5-flash-lite | 本番の読み取り（2026-12-22 06:05 JST） |
| F13 | 1分に届いた受信の最大は、テナント4が3通・テナント1が2通 | 本番の読み取り |
| F14 | ふだんの配備では、流し終えた migration は記録を見て飛ばす。人が PO の GO の後に全件を流し直す時だけ、消した行が `ON CONFLICT DO NOTHING` の登録文で戻る恐れがある（第2版までの「配備のたびに全部流れる」は誤り） | `scripts/run_all_migrations.sh:49`・`scripts/run_all_migrations.sh:50` |
| F15 | PO の Mac の Codex は ChatGPT でログイン済み。版は 0.178.0 で、容器の 0.162.1 と違う | `codex --version`・`codex login status`、`secretary-codex/Dockerfile` |
| F16 | 英訳の処理は相手の番号（lead_id）をすでに受け取るが、記録にしか使っていない。画面も受け口も渡している | `backend/app/services/message_translator.py:598`・`backend/app/routers/translation.py:56`・`frontend/src/lib/messages.ts:317`・`frontend/src/pages/inbox/InboxMessageThread.tsx:697` |
| F17 | 相手の文は会話の表 meta_messages から、相手の番号・受信だけ・消した文を除く形で読んでいる前例がある。手の記録を除く形の前例もある | `backend/app/services/lang_judge.py:55`・`backend/app/routers/leads.py:2508` |
| F18 | 今の Gemini 用の英訳の指示文は「仕事らしい口調を保つ」と決めている。PO は 2026-12-22 にこれを NG とし、相手に合わせる形を選んだ | `backend/app/services/message_translator.py:313` |
| F19 | 裏の作業の `celery-worker` は `backnet` だけ、ChatGPT の容器は `frontnet` だけにつながる。今のままでは届かない。backend は両方 | `docker-compose.yml:336`・`docker-compose.yml:200`・`docker-compose.secretary-codex.yml` |
| F20 | 画面の待ち時間は普通の頼みで25秒。秘書だけ100秒。nginx は120秒 | `frontend/src/lib/api.ts:41`・`frontend/src/lib/api.ts:296`・`frontend/src/features/secretary/secretaryApi.ts:10` |
| F21 | 訳す先は4つの組がある。受信はかなの有無と判定で日本語・英語の片方か両方、送信は送信先の言語の設定で英語か日本語 | `backend/app/services/message_translator.py`（ensure_inbound_translations）・`frontend/src/pages/inbox/InboxMessageThread.tsx:702` |
| F22 | 英訳の下書きの処理は、最後の commit のあとに会社の文脈を張り直していない | `backend/app/services/message_translator.py`（generate_outbound_draft） |
| F23 | public の表で行の守りが無いものは、理由つきの一覧に無いと点検で落ちる | `backend/app/ops/tenant_rls_allowlist.py`・`.github/workflows/migration-test.yml` |
| F24 | 会社を完全に消す時は `public.tenants` の行を消す。変えた記録の表は UPDATE・DELETE を見張りが止める | `backend/app/routers/super_admin_tenants.py:178`・`migrations/20261103_120000_create_ai_job_assignments.sql` |
| F25 | 会話の表は受信と送信を direction で分けて書いている | `backend/app/discord_gateway/dm_writer.py`・`backend/app/discord_gateway/ticket_channel_writer.py` |
| F26 | 秘書の ChatGPT の実測は5〜8秒（切り替え前の試し）。本番の秒数は記録の表に無い | `docs/handoff/secretary-chatgpt/recon.md:68`・`docs/handoff/secretary-chatgpt/recon.md:69` |
| F27 | 配備は worker を最大60秒待ってから止め、毎回作り直す。網の変更は次の配備で入る | `.github/workflows/deploy.yml:561`・`.github/workflows/deploy.yml:567` |
| F28 | public に作る新しい表には、アプリの役 `salesanchor_app` へ読む・足す・変える・消すの4つの権限が自動で付く | `migrations/20260605_030000_create_salesanchor_app_role.sql:21` |
| F29 | 和訳ボタンは、番号と本文のある全部の文（送れなかった文を除く）に出る。受信も送信も同じ。訳す先は画面の言語。受け口は向きを見ず、受信用の処理を通す | `frontend/src/pages/inbox/InboxMessageThread.tsx:346`・`frontend/src/pages/inbox/InboxMessageThread.tsx:601`・`backend/app/routers/leads.py`（translate） |
| F30 | 使用の記録に訳す先の列は無い。和訳の `source_ref` は文の番号だけ。翻訳の行のこの列を読むコードは見つからない。失敗の理由は決まった9つだけ許される（auth_failed・timeout・rate_limited・http_error・unreadable・tool_used・not_ready・busy・other） | `backend/app/services/message_translator.py:472`・`migrations/20261103_120000_create_ai_job_assignments.sql:133` |
| F31 | 裏の和訳は、かなと英単語の両方がある文と、かなが無く英語以外と判定した文で、続けて2回訳す。訳すのは同じ仕事の中。worker は2席・列は1つで、終わってから済みにする設定。配備の停止は60秒待ち | `backend/app/services/message_translator.py:525`・`docker-compose.yml:237`・`backend/app/celery_app.py:64`・`backend/app/celery_app.py:66`・`.github/workflows/deploy.yml:561` |
| F32 | 「翻訳に失敗しました」「英訳の生成に失敗しました」は、次にすることが無い文の一覧に載っている | `frontend/scripts/error-text-next-action-baseline.json:113`・`frontend/scripts/error-text-next-action-baseline.json:205` |
| F33 | public に表や列を足すと、AI 相談係の分類表・その指紋・名前の一覧の試験・点検の写しも直す必要がある。選択肢の数を見る試験もある | `migrations/20261024_100300_create_ai_cloud_views.sql:22`・`scripts/migration-guard/reference-allowlist.tsv:7`・`backend/tests/ops/test_ai_cloud_views.py:691`・`.github/workflows/migration-guard.yml:228`・`.github/workflows/migration-test.yml:1060`（前提の表の定義）・`backend/tests/ops/test_ai_job_assignments_db.py:191` |
| F34 | 配備は、新しいコードの入れ替えと worker の作り直しを先に行い、DB の手順はその後に流す | `.github/workflows/deploy.yml:284`・`.github/workflows/deploy.yml:567`・`.github/workflows/deploy.yml:1168` |
| F35 | 点検用の DB は変えた手順だけを2回流す。`ai_job_assignment_history` と役 `salesanchor_app` は無い。選択肢の試験は、最初の手順で17件・秘書の選択肢まで流して20件。手順は流す一覧への登録も要る | `.github/workflows/migration-test.yml:1475`・`.github/workflows/migration-test.yml:1060`・`backend/tests/ops/test_ai_job_assignments_db.py:36`・`backend/tests/ops/test_ai_job_assignments_db.py:430`・`scripts/run_all_migrations.sh:1513`・`.github/workflows/migration-guard.yml:123` |
| F36 | 容器の記録は「秒・結果」だけ。記録の保存先は30日残す設定 | `secretary-codex/server.mjs`（log）・`monitoring/loki/loki-config.yaml:29` |
| F37 | 英訳の下書きは5,000字を超えると処理の前に 422 で断る。予算の行なしと上限切れは同じ例外だが、中に状態を持つので分けられる。今の画面の文はどちらも「今月の翻訳上限に達しました」 | `backend/app/routers/translation.py:57`・`backend/app/services/message_translator.py:464`・`frontend/src/locales/ja.json:1418`・`frontend/src/pages/inbox/InboxMessageThread.tsx:364` |
| F38 | 秘書の頼み文10本の旧い置き場は実物が無い。作り直した | `docs/handoff/secretary-chatgpt/design.md`（§8 K1）・[secretary-check-cases.md](secretary-check-cases.md) |
| F39 | 失敗の理由コードの対応表を新しく作ったら、コードを出すサーバーのファイルを e2e.yml の一覧に足し、突き合わせ試験を置く決まり。今の一覧は discord_oauth.py だけ | `docs/adr/ADR-1071-plain-language-error-messages.md:44`・`.github/workflows/e2e.yml:61`・`frontend/src/features/discord-connect/discordConnectError.test.ts` |
| F40 | 容器は、ログイン切れの決まった語だけを auth_failed にし、ほかの失敗は cli_failed にまとめる。月額の上限切れは見分けられない | `secretary-codex/server.mjs:41`・`secretary-codex/server.mjs:192`・`secretary-codex/server.mjs:193` |
| F41 | `docker-compose.yml` を変えた配備は nginx を作り直し、約2〜3秒 502 になる。古い backend は先に frontnet から外れ、40秒の猶予で止まる | `.github/workflows/deploy.yml:56`・`.github/workflows/deploy.yml:587`・`scripts/blue-green-cutover.sh:168`・`scripts/blue-green-cutover.sh:178` |
| F42 | 共有の DB の後片付けの文を書いた試験の関数は、分類と理由つきの一覧に無いと落ちる | `backend/tests/test_shared_db_cleanup_lock_guard.py:91` |
| F43 | 翻訳の見張りは、知らせを送ると予算の行を作るか書き換える。作られる行の上限は0・止める設定は有効 | `backend/app/services/translation_monitor.py:130`・`migrations/062_create_inventory_movements_and_budget.sql:153`・`migrations/062_create_inventory_movements_and_budget.sql:156` |
| F44 | 英訳の下書きの受け口は、訳す先の言語を2〜10文字なら何でも受ける | `backend/app/routers/translation.py:59` |
| F45 | 裏の和訳は、かなだけの文は英語へ、かなと英単語が混じる文は日本語と英語の両方へ、かなの無い文は日本語へ訳す。かなの無い文は判定が英語以外なら英語へも訳す | `backend/app/services/message_translator.py:525` |
| F46 | 新しい migration には値の操作を書かない決まり。一方、担当の表の最初の行は、この決まりのあとの migration で入れている | `docs/adr/ADR-1007-migration-structure-only-run-once.md:31`・`migrations/20261103_120000_create_ai_job_assignments.sql:108` |
| F47 | 秘書は、担当・会社の決まり・Meet の可否を全部読んでから commit し、そのあとで容器を呼ぶ | `backend/app/routers/assistant.py:280`・`backend/app/routers/assistant.py:314` |
| F48 | 変えた記録の一覧は仕事名・前後の AI・変えた人・時刻だけで、会社の欄は無い | `backend/app/services/ai_assignment.py:86`・`frontend/src/pages/super-admin/components/AiJobsSection.tsx:222` |
| F49 | 容器の試験(12)は同時2本目に 429 を、(14)は記録の欄が code と seconds だけであることを求める。順番待ちと記録の欄を足すと、この2つは落ちる | `secretary-codex/server.test.mjs:344`・`secretary-codex/server.test.mjs:384` |
| F50 | 本番の容器は外への口が無く、ログインは PO が流す台本で入れる。Mac のログインとは別に持つ | `docker-compose.secretary-codex.yml`・`scripts/ops/secretary-codex-login.sh`・`docs/handoff/secretary-chatgpt/design.md:119` |
| F51 | Docker が要る試験は Mac でなく試験場（sandbox-test）で行う決まり。試験場は秘密の鍵と本番への接続が禁止で、記録は公開。秘書の容器の台本は、組み立ての入力と `/app` がそれぞれ5ファイルであることを見る | `docs/ops/runner-commands.md:356`・`docs/ops/runner-commands.md:363`・`tests/sandbox/secretary-codex.sh:39`・`tests/sandbox/secretary-codex.sh:49` |
| F52 | 秘書の容器の組み立てや入れ替えに失敗しても、警告だけで配備は成功になる。その時は古い容器が動き続けることがある | `.github/workflows/deploy.yml:1066`・`.github/workflows/build-images.yml:429` |
| F53 | 管理画面で容器のログインを見るのは秘書の行だけ。ほかの行は空を返す | `backend/app/routers/super_admin_ai_jobs.py:171` |
| F54 | `server.mjs` は Docker なしの Mac で起きる。`/app` と同じ5ファイルを1つのフォルダに並べ、`/health` が ready を返し、口は 127.0.0.1 だけだった（2026-12-22 実測。AI は呼んでいない）。元の作りは 0.0.0.0 で待つ | `secretary-codex/server.mjs:13`・`secretary-codex/server.mjs:266` |

## 未確認（どこで確かめるか）
| 項目 | 確かめる時 |
|---|---|
| 本番の容器の中での訳（容器なしの Mac では1通・3通とも確かめ済み。便1の受け口も Mac で確かめる） | 便3（001の試し10件） |
| 配備で切れた裏の和訳が、何分後に再び届くか（設定の明記なし） | 便2b の試験 |
| 本番の容器の今の稼働とログイン | 便1の前（管理画面の秘書の行） |
| 本番の `TRANSLATION_MODEL_*` の値（F12 の3件は固定値と同じモデル） | 便2b の前 |
| お客さんの文を ChatGPT に渡すことが個人情報の説明に入っているか・ChatGPT 側で文が学習に使われない設定か | 便3（入れる操作）の前に PO が確かめる |
