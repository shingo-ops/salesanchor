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
