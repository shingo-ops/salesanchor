# 現在地: 仕入元個別ルール（別名）の CSV 取り込みの不具合

調べた元: origin/main `c4e02474a`（2027-01-01）と、本番の DB の読み取り（同日。数だけ書く）。

## 1. 起きる形

場所は `backend/app/routers/super_admin_aliases.py`。

| 番号 | 事実 | 根拠 |
|---|---|---|
| ① | 登録元（source）が空の行は NULL を明示して INSERT する | `:265`。表は `NOT NULL DEFAULT 'manual'`（`migrations/057_create_supplier_aliases.sql:37`）。NULL を明示すると既定値は使われない |
| ② | 1行が DB に断られると `db.rollback()` し、続きの行へ進む | `:316-319`。取引は1つなので、先に入った行も消える |
| ③ | 消えた行も `inserted` に数えたまま返す | `:291` で数え始め、②で戻さない |
| ④ | 言語・確からしさ・登録元・文字数・整数の範囲・仕入元の有無を、書く前に見ない。下見（dry_run）も「入る」と答える | `:249-269`・`:279-280` |
| ⑤ | 文字数や整数の範囲を超えると、捕まえない例外になる | `except` は `IntegrityError` だけ（`:316`） |
| ⑥ | 作成の API で登録元を省くと、NULL を明示して 409 になる | `:127`。型は省略を許す（`backend/app/schemas/central_masters.py:101`） |

①〜③が合わさると「先の行が消え、件数には残る」。2027-01-01 に、直す前のコードを本物の PostgreSQL で動かし、返事は1件・表は0行になることを確かめた（`docs/handoff/alias-csv-all-or-nothing/result.md`）。

## 2. 影響の範囲

- 本番の登録は0件（2027-01-01）。失われた行は無い。
- 画面に CSV の取り込みを呼ぶ所は無い。API だけ。画面の作成は登録元を必ず送る（`frontend/src/pages/super-admin/KnowledgeAliasesTab.tsx`）。
- 返事の `fk_errors` を読む所は、この口のほかに無い。

## 3. 同じ形の間違い

`backend/app` の、ループの中で rollback して続ける所を全部見た。`backend/app/services/tcg_review_csv_svc.py`・`backend/app/tasks/refresh_meta_tokens.py`・`backend/app/tasks/verify_meta_subscriptions.py`・`backend/app/tasks/tcg_extraction_recovery.py`・`backend/app/tasks/google_calendar_sync.py`・`backend/app/tools/prompt_ab.py` は1件ごとに確定してから数えるので、起きない。`backend/app/services/google_webhook.py` の rollback はループの外にあり、件数を数えない。

正規化ルール側の取り込み（`backend/app/routers/super_admin_knowledge.py:264-`）は、失敗すると全部取り消しになり、件数の食い違いは起きない。言語の点検は無い。

## 4. ほかの CSV 取り込みの決まり

- 単位（`backend/app/routers/super_admin_units.py:425-466`）・仕入元・状態・区分などは、点検の誤りが1件でもあれば何も書かない。書き込みは1つの取引で、失敗したら全部取り消し、記録を残して理由コードの 500 を返す。
- 仕様書 `docs/specs/inventory-management/spec.md:116`（AC2.6）は「不正な CSV では DB は変化なし」。

## 5. 調べた決まり

`docs/adr`・`docs/adr/FEATURE-INDEX.md` を supplier_aliases・CSV・import で検索した。別名の CSV を直接決めた ADR は無い。関係するのは ADR-085（別名の表は消さない）と ADR-1071（失敗は理由コードで返す）。過去の設計は `docs/handoff/master-csv-import-export/`・`docs/handoff/knowledge-rules-five-fixes/`。
