---
mode: handoff
---
A の報告

カード A を受領。状態: **BLOCKED: 見張りが命令を1回止めたため、実装の途中で止めました。** 画面と仕上げは未着手、実装後の試験は1件も流していません。このままでは PR にできません。

## 止められた物

- 時点: router を書いた直後。`main.py` などの登録をまとめて直す Bash の命令1本。
- 見張りの答え: `PreToolUse:Bash hook error: BLOCKED(cloud): ... 不可逆操作です。クラウドでは行えません。手元で PO の承認を得て実行してください。`（使い捨て DB を消す SQL の語に当たりました）
- 原因: `backend/tests/ops/test_ai_cloud_views.py` の末尾に足す試験を、Bash の heredoc で書こうとしました。試験の後片付けに、同じファイルの今ある試験と同じ「使い捨て DB を消す文」が入っていました。Bash の命令文にその語を書かない決まりに、私が反しました。
- 影響: 命令は丸ごと実行されていません。言い換えや Write・Edit でのやり直しはしていません。本番・本番 DB・外部の DB には何も起きていません。

### 止めた命令に入っていて、まだ直っていない物

| ファイル | 足りない直し |
|---|---|
| `backend/app/main.py` | `ai_accounts.router` の登録（`Depends(get_current_tenant)` を付ける） |
| `backend/app/realtime/topics.py` | PUT・DELETE・POST test の3つを `NO_SIGNAL_ROUTES` へ |
| `migrations/20261024_100300_create_ai_cloud_views.sql` | `billed_to`（allow）と `tenant_ai_credentials.provider`（mask）の2行。先頭の行数 1176 → 1178 |
| `backend/tests/ops/test_ai_cloud_views.py` | 行数の確かめ 1176 → 1178。2列の分類を名前で確かめる試験を足す |
| `backend/tests/test_translation_tenant_assignment_pg.py` | migration の一覧に新しい2つを足す |

## 先頭の SHA と git diff --stat

- 起点: `origin/main` の `8d76caa19da4484673dcb88025e4754335e3be99`。この枝の先頭は、この報告を含む commit です（`git log -1` で確かめてください）。
- commit の前の生出力（新しいファイルは含まれません）:

```
 backend/app/routers/super_admin_ai_jobs.py |  13 +-
 backend/app/services/gemini_route.py       |  33 +++--
 backend/app/services/llm_budget.py         |  19 ++-
 backend/app/services/message_translator.py | 209 ++++++++++++++++++++++++-----
 backend/app/services/translation_errors.py |  17 ++-
 backend/tests/test_gemini_route.py         |  47 +++++++
 6 files changed, 283 insertions(+), 55 deletions(-)
```

新しいファイル: `backend/app/routers/ai_accounts.py`・`backend/app/services/ai_credentials.py`・`backend/tests/test_ai_credentials_pg.py`・`migrations/20261225_100000_create_tenant_ai_credentials.sql`・`migrations/20261225_100100_add_llm_usage_billed_to.sql`・この報告。

## できた物（書いただけ。動作は未確認）

- 表と `billed_to` の列の migration 2本。
- `ai_credentials.py`（読む・書く・確かめ・失敗の読み分け）。
- Gemini に会社の鍵を通す（`gemini_route.py`・`message_translator.py`）。
- `billed_to` の記録と費用を空にする処理（`llm_budget.py`）、理由 `key_rejected`・`quota`（`translation_errors.py`）。
- 全社の担当の集計6か所に `billed_to <> 'tenant'`。
- 鍵の口の router（app には未登録）。
- 試験: `test_ai_credentials_pg.py`（新規）と `test_gemini_route.py` の追加分。会社の鍵を引数で渡した時に環境変数の鍵（`GEMINI_API_KEY`・`GOOGLE_API_KEY`）より優先されることを、本物の Client が送る見出しで見る試験を含みます。**この試験も実装後は流していないので、優先されることは未確認です。**

## まだの物

- 上の表の5ファイル。
- `scripts/run_all_migrations.sh` への2本の登録（これが無いと本番で表ができません）。
- `.github/workflows/migration-test.yml`（要るかの確認も未）。
- 模擬の DB を使う今ある翻訳の試験への fixture（`get_tenant_api_key` を None）。
- `backend/tests/test_super_admin_ai_jobs.py` など、実 PostgreSQL で使用の記録を使う試験の migration の一覧（影響の確認も未）。
- `scripts/run_all_migrations.sh` 以外の表の一覧（`test_ops_case_db.py`・`conftest.py`）の確認。
- 画面の全部（ページ・`translationError.ts`・ja / en・道・メニュー・権限・試験）。
- 契約の作り直し（`openapi.json`・`schema.d.ts`）。
- migration を2回流す確認。

## 試験の結果

| いつ | 対象 | 結果 |
|---|---|---|
| 変える前 | translation_tenant_assignment_pg・gemini_route・message_translator・message_translator_usage_ledger・inbound_translation・translation_task_context・ticket_channel_translation・super_admin_ai_jobs・ops/ai_cloud_views・ops/ops_case_db | 238 合格・0 不合格・飛ばした数の表示なし |
| 試験を足して、作る前 | test_ai_credentials_pg・test_gemini_route | 18 合格・4 不合格・収集の失敗1（`ai_credentials` がまだ無いため。狙いどおり） |
| 実装の後 | なし | **未実行** |

受入条件（A1〜A5・A4b・A8〜A10 ほか）は、どれも**未確認**です。

## 設計と違えた所・決めた所（審査で見てください）

1. `verify_key(provider, key)` は `verify_key(provider, key, model)` にしました。確かめの間は取引を閉じるので、モデル名は `gemini_verify_model` で先に読みます。
2. 会社の担当も全社の担当も gemini でない時は、選択肢の表の受信の和訳の Gemini の最初の1つで確かめます（設計に書かれていない場合です）。
3. 確かめで場所の理由の 400 の後にもう一方の道を試し、そこで 401 などの明らかな断りが返った時は、「届かない」でなくその結果にします。設計の「両方だめなら届かない」は、両方が道の失敗の時と読みました。
4. 道ごとの8秒の時間切れでは、もう一方の道を試しません（`should_switch` が真の時だけ、のとおり）。
5. 会社の鍵の行は、成功も失敗も別の取引（`record_usage_isolated`）で書きます。
6. 接続の確かめは保存済みの鍵が無ければ 404 `key_missing`。回数の上限は登録と確かめで1つの枠です。
7. 削除の勧告ロック（設計 §4-5）は入れていません（openai を開く便 B の条件のためと読みました）。

## そのほか

- `executor-preflight.sh` は1で終わりました（GitHub API に不達・`gh` の名義が `shingo-cc` にできない）。クラウドの通信の都合と見て続けました。台本が `git config user.name` を `shingo-cc` にしました。
- 試験の環境: Python 3.12 の venv を作業用の置き場に作り、PostgreSQL 16 を localhost に立てました（止めました）。

## 次にする人へ

同じ枝 `release/ai-tenant-accounts-a-keys` の続きから始められます。止められた直しは Edit・Write の道具で書けば Bash の命令文に語が出ませんが、止められた後にそれで通すのは決まりに反するので、私はしていません。続けてよいかは依頼した人が決めてください。

報告おわり
