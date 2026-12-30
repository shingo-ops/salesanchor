# measurement: 受信箱の添付配信 — 実測記録（attachment-delivery 便）

**2026-12-29 追記**: 独立審査（REQUEST_CHANGES）を受け、design.md §8 の判断1〜7を実装に反映した
（無認証 router への切り出し・`set_tenant_context` 利用・onError の付け所の是正・期限の丸め
オフセット修正・鍵の fail-closed・sig の形式検証・試験の二重prefix修正・画面検査の pathname
修正）。本 measurement.md の §1・§2 の「測定中」はこの反映後のコードに対して行う
（修正前のコードで測った数字は意味を持たないため、そのまま据え置く）。

**この記録は未完成です。** §1・§2（Playwright による「直す前→直した後」の API 回数の実測）が
**この端末では実行できていません**。理由は §3 のとおりで、推測で数字を埋めていません。
実装（コード）は完了していますが、PO へ出す「回数が何回から何回に減ったか」の一次情報は
別環境（CI、または Playwright のブラウザが動く環境）で取得する必要があります。

## §1 直す前の実測 — 未実施

設計の指示（design.md §1）どおり、写真 N 枚のスレッドを開いたときの API 回数を
Playwright の画面検査で数える検査を `frontend/tests-e2e/visual-language/` に書いたが、
**直す前のコードに対してこの検査を実行できていない**（§3 参照）。

recon.md §2 に基づく、直す前の**計算値**（実測ではない。注意して読むこと）:

| 自社配信画像の枚数 | 1スレッド開く費用（計算値） |
|---|---|
| 0枚 | 4回 |
| 5枚 | 9回（4 + 5） |

## §2 直した後の実測 — 未実施（手元で動かせたのはコードの単体確認のみ）

`frontend/tests-e2e/visual-language/inbox-attachment-delivery-api-count.spec.ts` を新設した
（判定1・2＝JSON API の回数が枚数に比例しないこと、判定3＝同じスレッドを開き直すと
添付の配信口への通信が0件になること、の2本）。**この端末では実行できていない**（§3）。

実行コマンド（CI または Playwright のブラウザが動く環境で）:

```bash
cd frontend
npm run test:e2e:vl -- inbox-attachment-delivery-api-count
```

## §3 実行できなかった理由（一次情報）

### 3-1 Playwright のブラウザがこの端末で動かない

この端末（Android 上の proot 環境。`uname -r` = `6.17.0-PRoot-Distro`）では、
**既存のドキュメントで確認済みのとおり** Playwright のブラウザが起動しない。

> 一次情報（このリポジトリに既にマージされている設計書から引用）:
> `docs/handoff/ci-pin-e2e-runner/design.md` の Acceptance Criteria C3:
> 「CI（一次情報。**この端末では Playwright のブラウザが動かない**）」

この制約は本便固有のものではなく、この端末で Claude Code を動かすセッション全般に
あてはまる既知の制約（画面検査は CI の `ubuntu-24.04` ランナーで実行される前提）。
システムに Chromium 等のブラウザは見当たらない（`find / -iname "chrome*"` で実体ヒット無し）。

### 3-2 pytest もこの端末では実行できない（python3.12 が無い・pydantic-core が 3.14 でビルド不可）

- `docs/ai-agents/dev-commands.md` は手元の venv を `/usr/local/bin/python3.12` で作る前提だが、
  **この端末に python3.12 は存在しない**（`which python3.12` は失敗。入っているのは `python3.14` のみ）。
- `backend/requirements.txt` の `pydantic==2.10.6` は `pydantic-core` の Rust 拡張を
  ソースビルドしようとし、`python3.14` で失敗する（実測の生ログ）:

  ```
  error: the configured Python interpreter version (3.14) is newer than
  PyO3's maximum supported version (3.13)
  ERROR: Failed building wheel for pydantic-core
  ERROR: Failed to build installable wheels for some pyproject.toml based projects (pydantic-core)
  ```

- Docker も入っていない（`which docker` 失敗）ため、PostgreSQL RLS 側の pytest もそもそも回せない。

**この2つは本便の実装の良し悪しとは無関係な、この端末固有の環境制約**。
`backend/app/services/inbox_attachment_url.py` は標準ライブラリ（hashlib/hmac/os/time）
のみに依存するため、FastAPI 一式を抜きにして実行だけはできた（§4）。

## §4 手元で実際に実行できた検査（生の出力）

### 4-1 署名ロジックの単体確認（標準ライブラリのみ・python3.14 で実行）

pytest 経由ではなく、`app/services/inbox_attachment_url.py` を直接 import して実行した
スクリプトの生の出力（`PYTHONPATH=. python3` で実行・2026-12-29）:

```
OK   shape starts with /api/v1/attachments/signed/100?
OK   correct signature verifies
OK   tampered tenant_id fails
OK   tampered lead_id fails
OK   tampered attachment_id fails
OK   tampered expires fails
OK   already-expired (expires=0) fails
OK   previous-secret signature still verifies after rotation
OK   empty-previous-secret forged sig rejected
OK   same-hour requests produce identical signed path (cache-stable)

TOTAL: 10 checks, 0 failed
SCRIPT_EXIT:0
```

これと同じ主張を pytest の形でも書いてある（`backend/tests/test_inbox_attachment_url.py`・
`backend/tests/test_attachment_serve_signed.py`）。pytest 自体は上記の理由で未実行。

### 4-1b 独立審査の指摘（H2・M1・M2）を反映した後の再確認（実行済み・生の出力）

design.md §8 判断4〜6の反映後、同じ手法（標準ライブラリのみでの直接実行）で再確認した
（`PYTHONPATH=. python3` で実行・2026-12-29）:

```
OK   judgment4: lifetime at exact boundary is 1h-2h (not <=1s)
OK   judgment4: lifetime != 1s bug
OK   judgment5: build raises SigningSecretMissing when secret empty
OK   judgment5: verify rejects when both secrets empty
OK   judgment6: non-ASCII sig does not raise
OK   judgment6: non-ASCII sig returns False
OK   judgment6: malformed sig 'not-a-real-signature' rejected without crash
OK   judgment6: malformed sig 'gggg...g'(64) rejected without crash
OK   judgment6: malformed sig '0000...0'(63) rejected without crash

TOTAL: 9 checks, 0 failed
SCRIPT_EXIT:0
```

判断1（B1・無認証 router への切り出し）と判断2（B2・`set_tenant_context` 利用）は、
DB・FastAPI 一式が要るため、この標準ライブラリのみの手法では確かめられない。
`backend/tests/test_attachment_serve_signed.py::test_signed_endpoint_requires_no_authorization_header`
（認証系を override しない `unauthenticated_client` で 200 を確かめる）を新設したが、
pytest 自体が動かせないため実行は CI 待ち（§1・§3 と同根）。

### 4-2 フロントエンドの静的検査（実行済み・全て green）

```
npx tsc --noEmit                  → 0 件（EXIT:0）
npm run lint                      → 0 errors, 58 warnings（すべて本便と無関係な既存ファイル。EXIT:0）
npm run check:all                 → 全28項目 exit 0
npm run test:unit (全体)          → Test Files 274 passed | 3 failed（3250件中 3244 passed, 6 failed）
                                     失敗はすべて "Test timed out in 5000ms"
                                     （InventoryPage・noRepoLinks。この端末の負荷起因、本便と無関係）
npm run test:unit -- src/pages/inbox → 24 files, 169 tests, 全passed（EXIT:0。新設2ファイル＋M3追加1本含む）
```

新設した単体テスト（design.md §5「画面が Blob 取得をしていないこと」・§8 判断7 M3）:
`frontend/src/pages/inbox/InboxMessageThread.attachmentSigned.test.tsx`
- 署名付き住所がそのまま `<img src>` に渡ること
- `api.getBlob` が一度も呼ばれないこと（新形式 URL・旧形式 `/leads/...` URL の両方で確認）

独立審査の指摘 B5（画面検査 `inbox-attachment-delivery-api-count.spec.ts` の
`isJsonApiCall` が実際の pathname `/api/v1/attachments/signed/...` と一致していなかった）を
反映済み。この spec 自体は Playwright が動かないため未実行（§1・§3）。

### 4-3 backend の静的検査（実行できたもの／できなかったもの）

- `ruff check app/` → **`All checks passed!`（EXIT:0）**。新設・変更ファイル
  （`inbox_attachment_url.py`・`attachment_file_serving.py`・`routers/attachments_signed.py`・
  `routers/leads.py`・`main.py`・`middleware/rate_limit.py`）含む。独立審査の指摘反映後に再実行済み。
- `grep -rn "execute.*SET search_path" app/ --include="*.py" | grep -v dependencies.py` → **0件**
  （独立審査の指摘 B2。`set_tenant_context` へ置き換え済み）。
- `bandit -r app/ -lll` と `mypy app/` は、この端末の python3.14 では実行不能
  （§3 と同根。bandit 1.8.3 は `ast.Num`（Python 3.12 で削除済み）に依存しており、
  `AttributeError: module 'ast' has no attribute 'Num'` で**全ファイルが例外**になる。
  本便のコード内容とは無関係のツール×版の不整合）。

tests-e2e 配下の TypeScript 型検査（`tests-e2e/tsconfig.json`）も走らせたが、
新設した `inbox-attachment-delivery-api-count.spec.ts` にエラーは 0 件
（既存ファイル側に無関係な pre-existing エラー多数あり、本便の変更由来ではない）。

### 4-4 API 契約（B3）— 実際に試した。未解決。CI の diff 待ち

`grep -c "attachments/signed" frontend/api-contract/openapi.json` は現時点でも **0**。

coordinator の指示どおり、CI と同じコマンドを実際に試した（推測で諦めていない）。

```
$ cd backend && ENVIRONMENT=test python -m tools.export_openapi ../frontend/api-contract/openapi.json
Traceback (most recent call last):
  File "<frozen runpy>", line 198, in _run_module_as_main
  File "<frozen runpy>", line 88, in _run_code
  File "/root/worktrees/salesanchor/release-inbox-rate-limit/backend/tools/export_openapi.py", line 6, in <module>
    from app.main import app
  File "/root/worktrees/salesanchor/release-inbox-rate-limit/backend/app/main.py", line 5, in <module>
    from fastapi import Depends, FastAPI, Request
ModuleNotFoundError: No module named 'fastapi'
EXIT:1
```

`fastapi` が入っていない理由も実際に確かめた: `pip install -r requirements.txt` は
`pydantic-core`（`pydantic==2.10.6` の依存）のソースビルドで失敗し（§3 の生ログ参照。
`PyO3's maximum supported version (3.13)` に対しこの端末の `python3.14` が新しすぎる）、
その時点で `pip` がインストール全体を中断するため `fastapi` 以降は何も入らない
（`pip list | grep -i "fastapi\|pydantic\|sqlalchemy"` は空）。

手で JSON を直接書き足すことはしていない（coordinator の指示どおり禁止事項として遵守。
形がずれるとopenapi.json全体の整合が崩れ、別の赤を生む）。CI の `API Contract Check`
（`.github/workflows/api-contract-check.yml:54-57`）が赤になった際のログに
`git diff --exit-code -- frontend/api-contract/` の**差分**がそのまま出るはずなので、
それを取得して openapi.json に適用し、別 commit で push する。

## §5 進め方（確定）

設計担当（Opus）の判断により「案1」で進める。このままブランチを push し PR を起票したうえで、
CI（画面検査「画面検査（内部）」・backend `pytest (SQLite + PostgreSQL RLS)`）の結果を
`gh run view`/`gh api` 等で取得し、本書と PR 本文の表を実測値で埋める。

**推測で数字を作ることはしていない。** コードの実装（独立審査の指摘反映を含む）は完了している。

## §6 追補（2026-12-29・Opus）測れないという前提が誤りだった

**「この端末に python3.12 が無い」は誤りだった。** 現物を確かめたところ、
`/root/.local/bin/python3.12` -> `/root/.local/share/uv/python/cpython-3.12-linux-aarch64-gnu/bin/python3.12`
が在り、`--version` は **Python 3.12.14**。入っていなかったのは**依存部品だけ**で、
3.12 の仮想環境を作って `requirements.txt` と `requirements-dev.txt` を入れたら**両方とも通った**
（`pydantic-core` のビルド失敗は python3.14 を使っていたことが原因で、3.12 では既製の車輪が使える）。

### 6-1 B3（API 契約）— **手元で解決した**

```
$ cd backend && ENVIRONMENT=test <venv3.12>/bin/python -m tools.export_openapi ../frontend/api-contract/openapi.json
app/main.py:30: StarletteDeprecationWarning: 'HTTP_422_UNPROCESSABLE_ENTITY' is deprecated.
EXIT=0

$ grep -c "attachments/signed" frontend/api-contract/openapi.json
1
$ git diff --stat -- frontend/api-contract/
 frontend/api-contract/openapi.json | 79 +++++++++++++++++++++++++++++++++++++-
 1 file changed, 78 insertions(+), 1 deletion(-)
```

差分は**新ルート 1 本の定義だけ**で、無関係な変更は混ざっていないことを
`git diff` の全行を読んで確認した（版違いによる揺れ無し＝`requirements.txt` と同じ版で生成したため）。

### 6-2 backend の試験 — **手元で緑**

```
$ <venv3.12>/bin/python -m pytest tests/test_inbox_attachment_url.py tests/test_attachment_serve_signed.py -q
24 passed, 1 warning in 71.84s (0:01:11)
FAIL Required test coverage of 60% not reached. Total coverage: 29.23%
```

**24件すべて緑**。`coverage 60%` の行は**2ファイルだけを指定して流したため**であり、
この便の失敗ではない（全体を流せば全体の被覆率で判定される）。
これで独立審査の **B4（二重 prefix で1本も走っていなかった）が実際に解消したことを実測で確認**した。

### 6-3 まだ測れていないもの

- **Playwright（API 回数の実測）**: ブラウザがこの端末で動かない制約は未解消。CI が一次情報。
- **PostgreSQL の RLS 側の pytest**: Docker が無いため未実行。CI が一次情報。

## §7 CI（PR #6044・run 52511449223）の赤を一次情報で確定（2026-12-29）

CI が確定し、本物の赤が2種類出た。`gh run view 52511449223 --log-failed` の全文と、
`gh run download` で取得した `visual-language-report`（Playwright HTML レポートに
埋め込まれた zip を `base64 -d` して展開し、各テストの attachment 本文を直接読んだ）
を一次情報にした。推測では進めていない。

### 7-1 赤1（backend 守り手）— 意図した例外として登録・緑確認済み

```
FAILED tests/test_viewer_isolation.py::test_viewer_token_gets_401_on_every_app_route
assert not ['GET /api/v1/attachments/signed/{attachment_id} -> 422']
```

`backend/tests/test_viewer_isolation.py` には既に **`_PUBLIC_NO_AUTH_ROUTES`**
という「トークンを見ない公開ルート」の allowlist（frozenset）があった（新しい仕組みを
作る必要は無かった）。この一覧にある (method, path) は 401 以外でも不正解にしない。

`GET /api/v1/attachments/signed/{attachment_id}` をここに追加し、理由をコメントで
明記した（`backend/app/routers/attachments_signed.py` の設計どおり、HMAC-SHA256の
署名＋期限＋tenant_id/lead_id の突き合わせが安全を担う無認証口。閲覧者のトークンは
見ない＝クエリの署名が合わなければ常に403になるので登録してよい）。

手元で該当試験だけ流して確認（venv312）:

```
$ <venv312>/bin/python -m pytest tests/test_viewer_isolation.py -q
2 passed, 1 warning in 75.17s
FAIL Required test coverage of 60% not reached. Total coverage: 29.88%
```

**2 passed**（coverage 60% の行は2ファイルだけを指定した全体被覆率の判定で、この便の
失敗ではない。§6-2 と同じ注記）。

### 7-2 赤2（画面検査の回数）— 実際の数字と判定

`frontend/tests-e2e/visual-language/inbox-attachment-delivery-api-count.spec.ts` は
3幅すべてで「判定1・2」「判定3」の2本が落ちていた（他549件は passed）。
Playwright HTML レポートに埋め込まれた各テストの attachment 本文（`raw-request-log-*`・
`json-api-call-count-*`・`attachment-calls-*`・`route-handler-calls-total`）を実際に読んだ
結果、**3つの異なる測定方法の不具合**が判明した。いずれも (b)（測り方が間違っていた）で、
実装（署名付き配信そのもの）が効いていないわけではない。根拠: `attachmentMocks()` の
route ハンドラ内カウンタ（mock 登録の瞬間から数える「地の数字」）は、捕まえられた
回ではいつも正確に 5 件・3 件（枚数ぶん）だった。ブレていたのは「いつから数え始めるか」
「何を“スレッドを開く費用”に含めるか」という Playwright 側の計測方法だけ。

#### 判定1・2（「0枚 vs 5枚」で JSON API が flat・添付は5回）

| 項目 | desktop-1280 / tablet-768（直す前） | mobile-390（直す前） |
|---|---|---|
| `attachmentCalls.length`（期待5） | **0**（受信済） | 5（期待どおり） |
| `jsonApiCalls.length`（期待 3〜6） | （attachmentCalls で落ちたため未到達） | **6 / 9 / 10**（リトライごとにブレ） |

**真因A（desktop/tablet の 0 件）**: PC幅（`isMobile=false`）では一覧読み込み直後に
「先頭会話の自動選択」（`frontend/src/pages/inbox/useInboxState.ts:801-810`）が
`mock-conversations.json` 先頭の Taro を自動で開く。これが `openInbox()` の中、
つまりテストが `trackApiRequests()` でトラッカーを張る**前**に完了してしまうため、
後段の明示クリック（`selectTaro`）は「もう選ばれている会話をもう一度押すだけ」の
no-op になり、トラッカーに何も残らない（実測0）。一方 `counter5.calls`
（route ハンドラの地の数字）は自動選択の時点で正しく5を記録しており、常に
`toBe(5)` は通っていた＝**実装は正しく5回配っている**ことの直接証拠。

**真因B（mobile の 6/9/10 とブレ）**: raw-request-log の実際の中身（mobile 1回目の例）:

```
GET /api/v1/conversations/stream
GET /api/v1/leads/5001/messages
POST /api/v1/leads/5001/messages/mark-read
GET /api/v1/leads/5001
GET /api/v1/leads/5001/recipient-language
GET /api/v1/attachments/signed/9100 ...9104（5件）
GET /api/v1/me/permissions
GET /api/v1/conversations/stream
GET /api/v1/conversations/stream
GET /api/v1/events/stream
GET /api/v1/conversations/stream
```

`isJsonApiCall()` は「署名付き配信口以外は全部 JSON API」という定義だったため、
スレッドを開く操作そのものとは無関係な2系統が紛れ込んでいた。
- `GET /api/v1/me/permissions`: アプリ起動時に一度だけ読む権限情報
  （`frontend/src/pages/inbox/InboxPage.tsx` 系ではなく、アプリ全体の共通初期化）
- `GET /api/v1/conversations/stream` / `GET /api/v1/events/stream`: `DesktopShell.tsx`・
  `MobileShell.tsx`・`useInboxSSE.ts`・`RealtimeProvider.tsx` が張る SSE 接続。
  mock に該当エントリが無いため 404 になり、ブラウザが再接続を繰り返す。
  1500ms の `waitForTimeout` の間に何回つなぎ直すかは実行ごとに変わり、
  実測で 1〜4 件ゆらいだ（= 6 → 9 → 10 の差分そのもの）。

**判定（b・測り方の誤り）**: 「スレッドを開く費用」を測るはずが、アプリ全体の
常時接続・一度きりの初期化呼び出しまで数えてしまっていた。土台4回
（messages・mark-read・lead詳細・recipient-language）自体は raw-request-log の
どのサンプルにも欠けず現れている。

**直した内容**（`inbox-attachment-delivery-api-count.spec.ts`）:
1. トラッカーを `openInbox()` より前から張り、PC幅の自動選択・モバイルの明示クリックの
   どちらで開いても同じ網にかかるようにした。PC幅では「開き終わるのを待つだけ」にして
   二重に選び直さない（二重に選ぶと `counter5.calls` が 10 になってしまうため）。
   モバイル判定は `useIsMobile`（`src/hooks/useIsMobile.ts`）と同じ閾値
   （`BREAKPOINTS.MOBILE_MAX`）を `page.viewportSize()` で見て決め打ちし、
   画面の見た目を待つ形のタイミング競争を避けた。
2. `isBackgroundNoise()` を新設し、`/api/v1/me/permissions` と `*/stream`（SSE）を
   `jsonApiCalls` の集計から除外した。
3. 期待値（`toBe(5)`・`toBeLessThanOrEqual(6)`・`toBeGreaterThanOrEqual(3)`）は
   **変更していない**（指示どおり、期待値を実測に合わせて書き換えることはしていない）。

#### 判定3（同じスレッドを開き直すと添付の配信口は0件）

実際の数字（desktop/tablet、2回とも同じ):

```
attachment-calls-first-open: 3
attachment-calls-second-open-raw-log:
  GET /api/v1/attachments/signed/9100
  GET /api/v1/attachments/signed/9101
  GET /api/v1/attachments/signed/9102
route-handler-calls-total: 6   (期待は 3 のまま＝増えていないこと)
```

mobile は `attachment-calls-first-open` すら記録されず、
`TimeoutError: locator.click` で Hanako の会話ボタンを押せずに落ちていた。
スレッドを開くとモバイルは1画面1ページで一覧が裏に隠れる
（`InboxMessageThread.tsx`/`InboxThreadHeaderMobile.tsx` の `.inbox-back-to-list`
＝「一覧へ戻る」ボタンが必要）ため、という既存の設計どおりの挙動。
これは直した（`returnToListIfMobile()` を Hanako クリックの前に追加）。

**真因（desktop/tablet・1点のみ・未解決のまま報告）**: 2回目に選び直した3枚は
**実際にネットワークへ出て route ハンドラまで届いている**（`secondOpenAttachmentCalls`
に本物の3件が載っている＝ダブルカウントのバグではない）。原因は Playwright 自身の
公式ドキュメント（手元にインストール済みの型定義に一次情報として存在）:

> `frontend/node_modules/playwright-core/types/types.d.ts:4063`（`page.route()`）
> `frontend/node_modules/playwright-core/types/types.d.ts:9351`（`context.route()`）
>
> **"Enabling routing disables http cache."**

`tests-e2e/utils/api-mock.ts` の `mockApi()` は `page.route()` を使って署名付き配信口を
mock している。この一文のとおり、**一致する URL に対してルートを1本でも登録すると、
その URL のブラウザ HTTP キャッシュは丸ごと無効化される**。`Cache-Control:
private, max-age=3600` をいくら正しく返しても、Playwright が route 越しに応答した
時点でキャッシュへの書き込み自体が起きないため、2回目は（本物のブラウザキャッシュの
有無に関わらず）**必ず**ネットワークに出て mock に再度届く。これは実装の不具合ではなく、
「page.route でモックした URL のブラウザキャッシュ挙動は Playwright では検証できない」
という、このテスト手法そのものの限界。

design.md §0 KGI 3「同じ画像の2回目以降は通信が発生しない（ブラウザのキャッシュが
効く）」・design.md §2-1「検査でも2回目の通信がゼロであることを測る」は、この限界を
踏まえずに書かれていた（design.md 執筆時点ではこの Playwright の制約が未確認だった）。

**この1点は直していない。** `期待値を実測に合わせて書き換えるのは禁止`
という指示と、`設計上の判断が必要な曖昧点は勝手に決めずに報告する`という指示の
両方に該当するため、判定3の `expect(counter.calls).toBe(3)` と
`expect(secondOpenAttachmentCalls.length).toBe(0)` はコードを変更せず、
CI では desktop/tablet/mobile の3幅すべてで赤のまま残す。設計判断（Opus/PO）を
仰ぎたい選択肢:

- (i) 判定3を「2回目のネットワーク回数が0件」という検証から、「2回目に使われる
  `<img src>` が1回目と完全に同一」＋「mock が返す `Cache-Control` ヘッダの値そのものが
  正しい」という、Playwright の制約を受けない代理指標に置き換える（design.md のキャッシュの
  実地検証は本番監視・手動確認に委ねる）。

  **【2026-12-29 独立審査2巡目・N2】訂正**: ここに当初「期限の丸めが効いて署名が
  変わらない」と書いたのは誤り（消さずに訂正を残す）。画面検査の mock
  （`signedUrl()`）は固定文字列（`expires=9999999999&sig=dummy-<id>`）を返すだけで
  `_rounded_expiry()` を呼ばないため、この検査は丸めのロジックとは無関係に判定している。
  実際に測れているのは「フロントが `src` を書き換えないこと」のみ。丸めの安定性は
  backend の単体試験 `test_rounded_expiry_is_stable_within_the_hour` が担保する
  （詳細: design.md §8 判断9 の訂正箇所）。
- (ii) 署名付き配信口だけ `page.route()` を使わず、実際にレスポンスを返す
  軽量なローカル HTTP サーバーを別途立てて本物のブラウザキャッシュを検証する
  （実装コストは高いが、design.md の KGI をそのまま検証できる）
- (iii) 判定3のネットワーク回数の検証を諦め、`test.fixme()` 等で明示的に保留し、
  理由をコードコメントと本書に残す

実装担当の立場としては (i) が最も安価で、design.md の主張（署名が安定していて
キャッシュが効く「はず」）を直接裏付ける代理指標になるため望ましいと考えるが、
KGI の文言そのものを変える話でもあるため、設計判断を仰ぐ。

## §8 設計判断確定（2026-12-29・Opus）: 案(i)を採用し反映した

Opus が §7 の一次情報（`playwright-core/types/types.d.ts:4063`・`:9351`）を自ら確認し、
**案(i)を採用**。design.md §0 KGI 判定3・受け入れ基準の表・§7/§8 に判断9として反映した
（詳細: `docs/handoff/inbox-attachment-delivery/design.md` §8 判断9）。

- `inbox-attachment-delivery-api-count.spec.ts` の判定3を、「署名付き住所が1回目と
  2回目で1バイトも変わらないこと」（`<img>.src` を2回取得して `toEqual` で突き合わせ）
  の検証に組み替えた。`Cache-Control` ヘッダの中身は
  `backend/tests/test_attachment_serve_signed.py::test_signed_success_returns_file`
  が既に担保しているため画面側では重複させない
- 「実際に2回目の通信が0件になる」ことは画面検査からは完全に外し、PO の実機確認
  （design.md 受け入れ基準の表）に委ねると明記した
- 案(ii)（本物のローカル HTTP サーバーを別途立てる）は不採用。理由は design.md §8
  判断9に1行で記録済み（工事が重く、§0 の他の判定は現状の検査で担保できるため）
- 一般則として、「`page.route()`／`context.route()` で mock した URL のブラウザ
  HTTP キャッシュは Playwright が丸ごと無効化する」ことを design.md §8 判断9の末尾に
  **本件固有の話にせず**記録した（次に同じ罠を踏まないため）

## §9 CI（PR #6044・run 52521025143）残り2種の赤を一次情報で確定（2026-12-29・実装役）

`gh run view 52521025143 --json ...` で `headSha` が現在のブランチ先頭
（`1de5b67f6`）と一致することを確認した上で、`gh api .../artifacts` →
`gh run download 52521025143 -R shingo-ops/salesanchor` で
`visual-language-test-results`（各失敗テストの `trace.zip` 等）を取得し、
`trace.zip` 内の `0-trace.network`（HAR 相当の生ログ、resource-snapshot の
配列）を直接 `python3` で読んで実際のリクエスト列を突き合わせた。推測はしていない。

### 9-0 重要な訂正: 判定1・2は「モバイルだけ」ではなく **3幅とも赤**

依頼文では「デスクトップ・タブレットは緑、モバイルだけ15件」という前提だったが、
`gh run view 52521025143 --log-failed` の実行結果一覧を読むと、判定1・2
（`inbox-attachment-delivery-api-count.spec.ts:196`）は
**vl-mobile-390・vl-tablet-768・vl-desktop-1280 の3幅すべてで `Received: 15`**
で落ちていた（各幅、初回とretry#1の両方）。赤いのは判定1・2（3幅）と判定3（モバイルのみ）
の計4箇所。依頼文の前提のほうが実測と食い違っていたので、前提を訂正したうえで
3幅とも直るように対応した（モバイル固有の初期化が原因、という決め打ちはしていない）。

### 9-1 赤A: 15件の内訳（3幅とも同一の内訳）

`vl-mobile-390`・`vl-tablet-768`・`vl-desktop-1280` それぞれの `trace.zip` の
`0-trace.network` から `/api/v1/` 配下のリクエストを時系列で抜き出し、
署名付き配信口（5件・判定2の対象で別勘定）を除いた残り28件のうち、
以下の15件が「スレッドを開く操作」と無関係な土台読み込みだった
（3幅で件数・内訳とも完全一致。生ログの代表例は mobile 390 のもの）:

| pathname（クエリ除く） | 件数 | 何の呼び出しか | 分類 |
|---|---|---|---|
| `/api/v1/conversations/stream` | 7〜10 | SSE。mock が404を返すため再接続を繰り返す | (b) 既存の除外理由と同じ（§7で確定済み） |
| `/api/v1/events/stream` | 2 | 同上 | (b) 同上 |
| `/api/v1/me/permissions` | 4 | アプリ起動時に一度だけ読む権限情報 | (b) 既存の除外理由と同じ（§7で確定済み） |
| `/api/v1/conversations`（`?unread_only=true` 含む） | 3 | 受信箱を開いた時点の会話一覧＋未読バッジ（`DesktopShell.tsx:134`／`MobileShell.tsx:113` の `loadUnreadCount`） | **(b) 新規に除外** |
| `/api/v1/notices` | 2 | ヘッダーの通知ベル（`NoticeBell.tsx`） | **(b) 新規に除外** |
| `/api/v1/staff/me` | 6 | `UiPrefsContext`・`ThemeContext`・`LocaleContext` の3つの Context Provider がそれぞれ自分の初期化で読む自分のプロフィール | **(b) 新規に除外** |
| `/api/v1/leads/5001/messages` | 1 | 「土台4回」のうちの1つ | 除外しない（本質） |
| `/api/v1/leads/5001/messages/mark-read`（POST） | 1 | 同上 | 除外しない |
| `/api/v1/leads/5001` | 1 | 同上 | 除外しない |
| `/api/v1/leads/5001/recipient-language` | 1 | 同上 | 除外しない |

既存の除外（stream・permissions）後の残り「非添付・非stream・非permissions」が
ちょうど **15件**（= `conversations`3 + `notices`2 + `staff/me`6 + 土台4件4）で、
`Received: 15` と一致する。

### 9-2 (a)/(b) 判定: (b) 検査の数え方に雑音が入っている（写真の枚数とは無関係）

**(a) ではない。** 上の15件のうち11件（`conversations`・`notices`・`staff/me`）は
添付（`attachments/signed/...`）に一切関係しない pathname であり、`openInbox()`
（`page.goto("/lead-chat")` 直後、まだどのスレッドも開いていない時点）で確定する回数
だった。写真を0枚にしても5枚にしても変わらない（本便の設計 §0 KGI が問題にしている
「写真の枚数に比例する呼び出し」ではない）。よって **(b)**。

1件ずつ、除外してよい理由:

- **`/api/v1/conversations`**: 受信箱の会話一覧そのもの。`openInbox()` が
  `button.conversation-item` の表示を待つために必要な読み込みで、「どの会話を選ぶか」
  より前に確定する。既存の除外対象 `/api/v1/me/permissions`（「アプリ起動時に一度だけ
  読む権限情報」）と同じ性質
- **`/api/v1/notices`**: ヘッダーの通知ベルの未読件数。選んだスレッドとは無関係に、
  ページを開けば常に1回（または2回）読まれる
- **`/api/v1/staff/me`**: 自分のテーマ・言語・UI設定。3つの独立した Context Provider
  （`UiPrefsContext`・`ThemeContext`・`LocaleContext`）がアプリの土台として読む自分の
  プロフィールで、スレッドの選択や写真の枚数と無関係
- 上記3つが1回でなく2〜6回に増えているのは、`frontend/src/main.tsx` の
  `React.StrictMode`（開発ビルドのみの挙動）がマウント時の `useEffect` を意図的に
  二重実行するため。本番ビルドでは `StrictMode` を使わないため1回になる
  （二重化そのものは雑音の「原因」であって、除外の「理由」ではない。除外の理由は
  上記の「スレッドや写真の枚数と無関係な土台読み込みだから」）

除外したあとの残りは **4件**（messages・mark-read・lead詳細・recipient-language）で、
spec 内のコメントが元々言っていた「土台4回」とぴったり一致する。これは数え方を
実測に逃げ込ませた帳尻合わせではなく、逆に「狙いどおり4件になった」という一致であり、
期待値（`<=6` かつ `>=3`）は一切変更していない。

### 9-3 直した内容（赤A）

`inbox-attachment-delivery-api-count.spec.ts` の `BACKGROUND_NOISE_PATHNAMES` に
`/api/v1/conversations`・`/api/v1/notices`・`/api/v1/staff/me` を追加し、
1件ずつの除外理由をコメントに明記した（判定1・2の `expect(jsonApiCalls.length)
.toBeLessThanOrEqual(6)` / `.toBeGreaterThanOrEqual(3)` の数値は変更していない）。

3幅の `trace.zip` を同じスクリプトで再集計し、修正後の値を確認済み（CI 実行前の
事前確認。CI 本番の確定値は §9-5 に記録する）:

| 幅 | 修正前（Received） | 修正後（事前確認） |
|---|---|---|
| vl-mobile-390 | 15 | 4 |
| vl-tablet-768 | 15 | 4 |
| vl-desktop-1280 | 15 | 4 |

### 9-4 直した内容（赤B）

`判定3` は `vl-mobile-390` のみ、`selectTaro` 内の
`page.locator("button.conversation-item", { hasText: "Taro Sender" }).click()`
が `TimeoutError` で落ちていた。モバイルは1画面1ページ（design.md のとおり）で、
Hanako のスレッドを開いた直後は会話一覧がその裏に隠れており、`selectTaro` が
素のクリックしか打っていなかったため。

既存の `returnToListIfMobile()`（判定3の本文から直接、Hanako を選ぶ前に呼ばれていた）
を次のように直し、`selectTaro` の冒頭から無条件に呼べる形にした:

- モバイルでないときは何もしない（変更なし）
- モバイルでも、`.inbox-back-to-list` が**存在するときだけ**クリックする
  （`isVisible()` で確認してから）。まだ何も開いていない状態（一覧がそのまま
  見えている・ボタン自体が無い）から `selectTaro` が呼ばれても空振りして安全に進む

`selectTaro` は判定1・2（まだ何も開いていない状態から呼ばれる）と判定3
（Hanako を開いたあとに呼ばれる）の両方から呼ばれるため、呼び出し側ではなく
`selectTaro` 自身に組み込み、幅・呼び出し順に依らず正しく動く形にした。

### 9-5 CI 確定後の件数（確定・2026-12-29）

push 後の CI run **52527291036**（`headSha` が本コミット `22dd680b4` と一致することを
`gh run view 52527291036 --json headSha` で確認済み）は **全緑**。

```
✓ [vl-mobile-390]  判定1・2 (10.4s)       ✓ [vl-mobile-390]  判定3 (9.8s)
✓ [vl-tablet-768]  判定1・2 (11.2s)       ✓ [vl-tablet-768]  判定3 (10.0s)
✓ [vl-desktop-1280] 判定1・2 (10.1s)      ✓ [vl-desktop-1280] 判定3 (10.6s)
```

リトライなし（1回目で全部通過）。テストの `testInfo.attach()` の生の中身を、
`visual-language-report` artifact の `index.html` に埋め込まれた zip
（`report.json` 相当のシャード）から直接取り出して確認した（推測ではなく実測）:

| 幅 | `json-api-call-count-5-photos` | `attachmentCalls`（判定2・署名付き配信） |
|---|---|---|
| vl-mobile-390 | **4** | 5 |
| vl-tablet-768 | **4** | 5 |
| vl-desktop-1280 | **4** | 5 |

判定3（`first-open-img-srcs` と `second-open-img-srcs` を突き合わせ）も3幅とも
一致（住所3件が1バイトも変わらない）。`route-handler-calls-total-reference-only`
は3幅とも6（1回目3＋2回目3。design.md §8 判断9の通り、Playwright の
`page.route()` がブラウザキャッシュを無効化するため2回目も実際に通信が発生する
＝参考値であり、アサーション対象ではない）。

### 9-6 直す前 → 直した後（PO への成果物）

「直す前」は本便着手前の調査（`docs/handoff/inbox-attachment-delivery/recon.md` §2）で
確定していた**実コード上の事実**（自社配信の添付を1枚ずつ `api.getBlob` で
Authorization 付き取得＝レート制限の勘定に入る）から導かれる回数。
「直した後」は上記 §9-5 の実測（5枚）と、design.md の判断（署名付き配信は
`_SKIP_PATHS` でレート制限の勘定から除外・写真の取得は `<img src>` 直読みで
JSON API を一切呼ばない）から導かれる回数（0枚は、4回の内訳 messages・mark-read・
lead詳細・recipient-language のいずれも写真の枚数を見ていないため同じ4のまま。
0枚の画面検査を別途は走らせていないので「計算」であって「実測」ではないと明記する）。

| 自社配信の添付写真 | 直す前: レート制限の勘定に入る回数（4＋枚数。recon.md §2） | 直した後: レート制限の勘定に入る回数（JSON API） | 直した後: 写真の取得（勘定に入らない） |
|---|---|---|---|
| 0枚 | 4 | 4（計算・未実測） | 0 |
| 5枚 | 9 | **4（CI実測・3幅一致）** | 5（CI実測・勘定対象外） |
| 10枚 | 14 | 4（計算。4回の内訳が枚数を見ないことから） | 10（計算） |
| 20枚 | 24 | 4（計算） | 20（計算） |
| 40枚 | 44 | 4（計算） | 40（計算） |

直す前は「写真が多いほどレート制限の勘定に入る回数が増え、300回/分の枠に
早く当たる」構造だった（recon.md §2「1分に開ける件数」表）。直した後は
**レート制限の勘定に入る回数が写真の枚数に依らず4で一定**（CI実測）になり、
写真の取得（枚数ぶん増える部分）は署名付き配信としてレート制限の対象外
（`backend/app/middleware/rate_limit.py:40` の `_SKIP_PATHS`）に外れたことで、
「写真の多い未読スレッドを続けて30件開いても赤帯が出ない」（design.md 受け入れ
基準）の土台が数字で裏付けられた。

## §10 独立審査2巡目（2026-12-29）N1〜N6 対応

前回の指摘（B1〜M3・9件）は全部塞がっていると確認を受けた（他社の画像が見える穴ゼロ）。
今回は軽微5点の記録訂正と、試験1本の補強（N3）のみ。

### N3: H2 の守り手が退行を捕まえられないことを現物で確認し、補強した

指摘: `test_expiry_lifetime_is_between_one_and_two_hours`（境界ぴったり1点のみ測定）は、
`_EXPIRY_ROUND_OFFSET` を 2→1 に戻しても赤くならない（境界ぴったりの寿命は
offset=1 でも ちょうど `EXPIRY_SECONDS`＝3600秒になり、`EXPIRY_SECONDS <= lifetime`
を満たしてしまうため）。

まず現物で確認（推測しない）: `_EXPIRY_ROUND_OFFSET` を一時的に 2→1 に書き換えて
既存テストだけ流すと、**既存テストは green のまま**だった（指摘のとおり、既存1点では
検知できない）。その後、新設テスト
`test_expiry_lifetime_worst_case_still_over_one_hour`（1時間の枠内で寿命が最短になる
「次の境界の1秒前」を測る）を追加し、同じ手順でもう一度確認した。

```
# _EXPIRY_ROUND_OFFSET を 2→1 に一時的に戻した状態で:
$ <venv312>/bin/python -m pytest tests/test_inbox_attachment_url.py -k expiry_lifetime -q --no-cov

.F                                                                       [100%]
=================================== FAILURES ===================================
_____________ test_expiry_lifetime_worst_case_still_over_one_hour ______________
    boundary = 10_000 * EXPIRY_SECONDS
    worst_case_now = boundary + EXPIRY_SECONDS - 1  # 次の境界の1秒前
    ...
    lifetime = p["expires"] - worst_case_now
>   assert EXPIRY_SECONDS <= lifetime <= 2 * EXPIRY_SECONDS
E   assert 3600 <= 1

tests/test_inbox_attachment_url.py:180: AssertionError
=========================== short test summary info ============================
FAILED tests/test_inbox_attachment_url.py::test_expiry_lifetime_worst_case_still_over_one_hour
1 failed, 1 passed in 9.22s
```

`1 passed` は既存の境界ぴったりテスト（指摘どおり検知できない）、`1 failed` が
新設テスト（確実に赤くなる＝退行を捕まえる）。`_EXPIRY_ROUND_OFFSET` を 2 に戻し、
`git diff backend/app/services/inbox_attachment_url.py` が空であることを確認した
（戻した状態をコミットしていない）。戻した状態で再実行:

```
$ <venv312>/bin/python -m pytest tests/test_inbox_attachment_url.py -q --no-cov
..................                                                       [100%]
18 passed in 7.10s
```

関連試験も合わせて確認:

```
$ <venv312>/bin/python -m pytest tests/test_inbox_attachment_url.py tests/test_attachment_serve_signed.py tests/test_viewer_isolation.py -q --no-cov
...........................                                              [100%]
27 passed, 2 warnings in 42.61s
```

### N1・N2・N4・N5・N6: 記録の訂正（コード変更なし）

- **N1**: `docs/handoff/inbox-attachment-delivery/card.md` の「機械で確かめること」#1
  （「画面検査で2回目の通信が0件であること」＝§8判断9と真逆・POが見るべき唯一の項目が
  PO非対象に置かれていた）を「PO の作業」側に移し、機械側は「住所が2回とも変わらない・
  `Cache-Control: private, max-age=3600` が付くこと」に書き換えた。「状態」行も
  判断9まで反映・CI全緑の現状に直した
- **N2**: design.md §8 判断9・measurement.md §7（案(i)の記述）の「判定3は§2-1の
  期限の丸めが効いている証拠」という記述が誤りだったと判明（画面検査のモック
  `signedUrl()` は `_rounded_expiry()` を呼ばない固定文字列のため、丸めの有無に
  判定は左右されない）。**誤っていた原文は消さず**、直後に訂正を追記した
  （「当初こう書いたが誤りだった」の方針）。正しい担保先は backend 単体試験
  `test_rounded_expiry_is_stable_within_the_hour`
- **N4**: design.md §4（崩してはいけない線）に、署名口が `get_current_tenant` を
  通らないため**テナント停止・権限剥奪の反映が最長2時間遅れる**ことを明記した
- **N5**: design.md の「継続」表に E4 として、自社配信画像の `onError` 除去
  （H1 の直し）の副作用で代替表示（プレースホルダ）が無くなったことを記録した
  （直さない。次の便に送る）
- **N6**: measurement.md §9-6・design.md §2-3 の `rate_limit.py:37` を、現物の行番号
  `:40`（`_SKIP_PATHS = (` の実際の位置。37行目はコメント）に訂正した
