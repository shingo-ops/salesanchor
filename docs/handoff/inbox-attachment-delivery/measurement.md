# measurement: 受信箱の添付配信 — 実測記録（attachment-delivery 便）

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

### 4-2 フロントエンドの静的検査（実行済み・全て green）

```
npx tsc --noEmit                  → 0 件（EXIT:0）
npm run lint                      → 0 errors, 58 warnings（すべて本便と無関係な既存ファイル。EXIT:0）
npm run check:all                 → 全28項目 exit 0
npm run test:unit (全体)          → Test Files 274 passed | 3 failed（3250件中 3244 passed, 6 failed）
                                     失敗はすべて "Test timed out in 5000ms"
                                     （InventoryPage・noRepoLinks。この端末の負荷起因、本便と無関係）
npm run test:unit -- src/pages/inbox → 24 files, 168 tests, 全passed（EXIT:0。新設2ファイル含む）
```

新設した単体テスト（design.md §5「画面が Blob 取得をしていないこと」）:
`frontend/src/pages/inbox/InboxMessageThread.attachmentSigned.test.tsx`
- 署名付き住所がそのまま `<img src>` に渡ること
- `api.getBlob` が一度も呼ばれないこと

### 4-3 backend の静的検査（実行できたもの／できなかったもの）

- `ruff check app/` → **`All checks passed!`（EXIT:0）**。新設・変更ファイル
  （`inbox_attachment_url.py`・`routers/leads.py`・`middleware/rate_limit.py`）含む。
- `bandit -r app/ -lll` と `mypy app/` は、この端末の python3.14 では実行不能
  （§3 と同根。bandit 1.8.3 は `ast.Num`（Python 3.12 で削除済み）に依存しており、
  `AttributeError: module 'ast' has no attribute 'Num'` で**全ファイルが例外**になる。
  本便のコード内容とは無関係のツール×版の不整合）。

tests-e2e 配下の TypeScript 型検査（`tests-e2e/tsconfig.json`）も走らせたが、
新設した `inbox-attachment-delivery-api-count.spec.ts` にエラーは 0 件
（既存ファイル側に無関係な pre-existing エラー多数あり、本便の変更由来ではない）。

## §5 お願い（PO 判断ではなく、進め方の確認）

以下のいずれかで実測値を得る必要がある。設計担当（Opus）の判断を仰ぐ。

1. このままブランチを push し、CI（画面検査（内部）・backend pytest）の結果を
   `gh run view` 等で取得して本書に転記する
2. ブラウザ・python3.12 が使える別環境（別の実行エージェント・worktree）に
   この続きを委譲する

**推測で数字を作ることはしていない。** コードの実装自体は完了している
（PR 起票前の最終確認として、この記録を先に Opus へ渡す）。
