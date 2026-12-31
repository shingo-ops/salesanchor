# 実装カード: 仕入元個別ルールの CSV 取り込みを「全部入るか、何も入らないか」にする

- 親: `docs/handoff/alias-csv-all-or-nothing/design.md`（正）。現在地は同じ場所の `recon.md`。
- 状態: PO 実装承認済み（2027-01-01）。担当はクラウドの Sonnet。PR・審査・マージ・本番は Opus が行う。
- 読む節: docs/handoff/design-partner-card-ops/guards/00-common.md・guards/03-file.md・guards/04-worktree.md・guards/10-executor.md。
- 最初に「受領確認: 別名の CSV 取り込み」と報告する。
- リポジトリは公開。試験の値は全部架空にする。

## 触るファイル（これ以外は触らない）

- `backend/app/services/supplier_alias_rules.py`（新規）
- `backend/app/routers/super_admin_aliases.py`（`create_alias` と `import_csv` と import 文だけ）
- `backend/tests/test_supplier_alias_import_pg.py`（新規）・`backend/tests/test_supplier_alias_rules.py`（新規）
- `docs/handoff/alias-csv-all-or-nothing/result.md`（新規）

## 順番（必ず守る。commit は2つに分ける）

1. commit 1: `test_supplier_alias_import_pg.py` だけ。アプリのコードは変えない。新しいモジュールを import しない（直す前のコードで流すため）。すぐ push する。
2. commit 2: 直しと `test_supplier_alias_rules.py`。push する。
3. commit 3: `result.md`。push する。

commit をまとめ直さない（squash・amend をしない）。

## やること: サーバー

1. `supplier_alias_rules.py`
   - `ALIAS_LANGUAGES = ("ja", "en", "ko", "zh")`・`ALIAS_SOURCES = ("manual", "discord_inbound", "csv_import", "llm_suggested")`・`DEFAULT_SOURCE = "manual"`・`CSV_IMPORT_SOURCE = "csv_import"`・`ALIAS_TEXT_MAX_LENGTH = 500`・`_INT4_MAX = 2147483647`。「表の決まり（migrations/057）と同じことは試験で見張る」と1行書く。
   - `parse_import_row(raw: dict) -> dict`: 1行を、今と同じキー（supplier_id・alias_text・language・product_id・confidence・source）の dict にして返す。だめなら `ValueError(理由)`。DB には触らない。
     - 仕入元か語が空: 今と同じ文「必須列が空」。
     - 言語: 今と同じ整え方（空なら ja、前後の空白を取り先頭2文字）の後、`ALIAS_LANGUAGES` に無ければだめ。
     - 登録元: 前後の空白を取る。空なら `CSV_IMPORT_SOURCE`。`ALIAS_SOURCES` に無ければだめ。
     - supplier_id・product_id: 1〜`_INT4_MAX` の外はだめ。
     - confidence: 0以上1以下でなければだめ（NaN もここで落ちる）。
     - 語が `ALIAS_TEXT_MAX_LENGTH` を超えたらだめ。
     - 理由の文の形は「language 不正: xx」（今ある「pattern_type 不正: 」と同じ形）。語の長さは中身を出さず文字数だけ書く。
2. `import_csv`
   - 必須列の確かめまでは変えない。
   - 各行を `parse_import_row` に渡し、行番号と一緒に持つ。`ValueError`・`TypeError` は行番号と理由を誤りに足す。
   - 点検を通った行の supplier_id を集め、1回の `SELECT id FROM public.suppliers WHERE id = ANY(:ids)` で確かめる。無い行は「supplier_id が存在しません: 番号」を誤りに足す。通った行が0件なら問い合わせない。
   - 誤りは行番号の順に並べる。1件でもあれば、今と同じ形の 400（message・errors の先頭50件・valid_count）。valid_count は、誤りの無い行の数。
   - 下見の返事の形は変えない。下見も仕入元の確かめの後に返す。
   - 書き込みは全体を1つの `try` に入れる。INSERT 文と、`RETURNING` による inserted / skipped の数え方は変えない。`commit` も `try` の中。`except Exception` で `rollback`、`log_hidden_error("super_admin_aliases.import_csv", exc)`、`HTTPException(500, detail="ALIAS_IMPORT_COMMIT_ERROR") from exc`。手本は `super_admin_units.py` の `import_units_commit`。
   - 返事は `dry_run`・`inserted`・`skipped` だけ。`fk_errors` は外す。
   - 使わなくなった説明（FK 違反の注記）を直す。
3. `create_alias`: `source` が None の時だけ `DEFAULT_SOURCE` を入れる。ほかは変えない。
4. `central_masters.py` の型は変えない。

## 試験

`test_supplier_alias_import_pg.py`（`@needs_ci_pg`。`tests.test_knowledge_rules_list_pg` の `_prepare_world`・`_prepare_aliases`・`_call`・`ALIASES` と `pg` を import して使い、書き写さない）。名前の頭は設計書の番号（`test_k1_…`）。

- K1: 登録元が「manual・空・llm_suggested」の3行。200、`inserted` は3、DB も3行、2行目の登録元は `csv_import`。
- K2: 3行のうち3行目だけ無い仕入元。下見と書き込みの両方で 400、`errors` は1件で `L4:` から始まる。DB は0行。
- K3: 良い行の後ろに、悪い行を1つ置く。言語 `fr`、登録元 `other`、確からしさ `1.5`・`-0.1`・`nan`、501文字、supplier_id と product_id が `2147483648`。どれも 400 で `L3:` から始まり、DB は0行。1件ずつ別の試験の項目にする（parametrize）。
- K4: 管理用の接続で、試験用の DB に「語が決まった値の時に例外を出す」BEFORE INSERT の trigger を置く。良い行の後ろにその語の行。500 と `ALIAS_IMPORT_COMMIT_ERROR`、DB は0行。
- K5: 1件を先に入れ、同じ語の行と新しい語の行と、ファイルの中で重なる行。`inserted` は1、`skipped` は2、DB は2行。
- K6: 登録元と確からしさの違う行を入れて書き出し、表を空にして取り込む。supplier_id・alias_text・language・confidence・source が同じ。
- K7: `source` を省く、`source: null` の2つ。201、`manual`。

`test_supplier_alias_rules.py`（DB なし）

- K8: `migrations/057_create_supplier_aliases.sql` を読み、language と source の CHECK の値、source の既定値、alias_text の文字数を取り出し、定義と同じことを見る。取り出せなければ赤。
- `parse_import_row` の良い行・空の登録元・K3 の悪い値。

試験に日本語を直に書くと commit の前の検査で止まることがある。英字の値を使う。検査の例外は足さない。

## 確かめ（`backend/`。A と B は同時に流す）

- 先に `uv venv --python 3.12 /tmp/aliasenv` で場所を作り、`backend/` で `uv pip install --python /tmp/aliasenv/bin/python -r requirements.txt -r requirements-dev.txt`。
- A: `python -m pytest tests/test_supplier_alias_rules.py tests/test_supplier_alias_import_pg.py tests/test_super_admin_aliases.py tests/test_error_detail_guard.py tests/test_api_error_reason_sync.py -q`。
- B: 触ったファイルの `ruff check`。
- 本物の DB の試験は skip でよい（GitHub の自動確認が流す）。PostgreSQL を自分で立てない。`GITHUB_ACTIONS` などの印を手で付けて skip を外さない。
- `git diff --stat origin/main...HEAD` に、上のファイルと設計の文書・台帳のほかが無い。

## 終わったら

`result.md` に、commit 1・2 の番号、流した命令の終わりの行、skip の数を書く。PR は作らない。commit の文の末尾は `Co-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>`。

## 停止する時

カードと実物が違う、確かめの赤が1回直しても残る、見張りに止められた。このどれかの時は停止し、生の出力を付けて、返事の最後の行に `BLOCKED:` か `NEEDS_DECISION:` と理由を書く。できた時は `DONE`。

END OF CARD
