---
mode: handoff
---
# 実装カード PR3: 用語カードの表を2つ作る

親: `docs/specs/inbox/translation-glossary/design.md` §2-2・§4（G6・G7・G18・G19・G20）・§8／現状の記録: `docs/handoff/translation-growth/recon.md`／決定: ADR-1101

- 状態: カード作成済み（2027-01-01 Opus）・PO 実装承認済み（2026-12-31 チャットで「1」。段1を作り、テストして本番に出すところまで。用語カードは段1に含まれる）。
- 担当: クラウドの Sonnet（実装）。Opus は審査・GO・マージ判断。
- 本カードの許可・禁止は、過去のカードの禁止条項をすべて上書きする。
- 区分: A（`migrations/` と `scripts/` を触るため。ADR-1015）。
- 着手の前提: 受信の印の列だけのPR（カード PR2 の先のPR）の枝を取り込んであること（この枝には取り込み済み）。

## 0. カード発行前チェック（docs/ai-agents/design-partner.md §5.5 の照合結果）

| 番号 | 項目 | 結果 |
|---|---|---|
| 1 | 記号はバッククォートで囲む | ○ |
| 2 | PR は ready で作ると明記 | ○（§6。PR は Opus が作る） |
| 3 | 報告の宛先 | ○（§7） |
| 4 | 1つのPRに1つの目的 | ○（表を作るだけ。読み書きするコードは次のPR） |
| 5 | 起点の明示（枝と取り込み元） | ○（§5 手順1） |
| 6 | PR 欄の書式 | ○（§6） |
| 7 | 合格基準を出力まで縛る | ○（§5 手順5） |
| 8 | 件数の停止には名前を出す手順を対で置く | ○（§5 手順5） |
| 9 | 出力量に上限のないコマンドを使わない | ○ |
| 10 | 報告様式3点 | ○（§7） |
| 11 | 行番号を停止条件にしない | ○（行番号は目印。前後の文で探す） |
| 12 | 停止は不可逆・本番影響のものだけ | ○（§4） |
| 13 | 委任文の定型4点 | ○（§4） |

読んだ節（docs/handoff/design-partner-card-ops/guards/）: 00-common.md・04-worktree.md・05-pr.md・07-migration.md。

基準: origin/main 29cb87f03。

## 1. 目的

- 会社ごとの言葉（正式な語と別名）を、認めた物だけ翻訳に使うための置き場を作る。
- このPRでは表だけを作る。画面も翻訳の動きも、今と変わらない。
- 他社の言葉が見えないこと、認めていない言葉が効かないことを、DBが守る。

## 2. 触るファイル（これ以外は触らない）

| ファイル | 何をする |
|---|---|
| migrations/20270101_200000_create_translation_term_tables.sql（新規） | 表2つ・決まり・行の見え方・許可 |
| `scripts/run_all_migrations.sh` | `run_sql` の並びの最後に1行足す |
| `.github/workflows/migration-guard.yml` | `PUBLIC_TABLES` に2つの表の名前を足す |
| `migrations/20261024_100300_create_ai_cloud_views.sql` | 分類に9列分を足す・:3 のコメントの数を 1206 から 1215 に |
| `scripts/migration-guard/reference-allowlist.tsv` | 上のファイルの sha256 と decision_ref を直す |
| `docs/handoff/cloud-case-ai/stage1-column-class.tsv` | 同じ分類を9行足す |
| `backend/tests/ops/test_ai_cloud_views.py` | 直書きの行数 1206 を 1215 に・分類の試験を1つ足す |
| backend/tests/test_translation_term_tables_pg.py（新規） | 表の試験 |
| `backend/tests/test_shared_db_cleanup_lock_guard.py` | 新しい試験を登録（この試験が求めた時だけ） |

触らないもの: アプリのコード（`backend/app/` 全部）・画面・今の `translation_glossary` と、それを使うコード・`scripts/check_public_tenant_rls.py` とその試験・`backend/app/ops/tenant_rls_allowlist.py`・`deploy.yml`・ADR と仕様書・本番のデータ・`public.permissions` の行（別に行う）。

## 3. 作るものの決まり（design.md が正。食い違えば design.md に従い、報告する）

### 3-1. 移行の形

- 手本: `migrations/20261113_100000_create_secretary_rules.sql`。冒頭の注釈、`BEGIN`〜`COMMIT`、`CREATE TABLE IF NOT EXISTS`、`CREATE INDEX IF NOT EXISTS`、全部の列の COMMENT、`ENABLE` と `FORCE` の RLS、方針の作り直し、`salesanchor_app` がある時だけの許可、をそろえる。
- 何度流しても同じ結果になる。データは1行も入れない（ADR-155・ADR-1007）。列や表を消す文を書かない。戻し用のファイルは作らない。
- 決まり（CHECK）の名前は `ck_表の名前_列の名前`。名前は63字以内。
- 登録は `run_sql` の並びの最後（`20270101_100000_add_message_translations_flagged_terms.sql` の次）。「実行済みの記録の集計」より上。注釈は `# translation-growth PR3: …` の1行。

### 3-2. `public.translation_term_cards`

| 列 | 型と決まり |
|---|---|
| id | BIGSERIAL 主キー |
| tenant_id | INTEGER・空を許す・`public.tenants(id)` へ ON DELETE CASCADE。空＝全社共通 |
| owner_key | INTEGER・`COALESCE(tenant_id, 0)` の自動計算列（STORED） |
| kind | TEXT・空不可・`name` / `state` |
| status | TEXT・空不可・既定 `candidate`・`candidate` / `approved` / `rejected` / `removed` |
| condition_definition_id | INTEGER・空を許す・`public.condition_definitions(id)` へ |
| product_id | INTEGER・空を許す・`public.products(id)` へ |
| note | TEXT・空を許す・200字まで |
| share_status | TEXT・空不可・既定 `none`・`none` / `requested` / `approved` / `rejected` |
| created_by, decided_by | INTEGER・空を許す・`public.users(id)` へ ON DELETE SET NULL |
| created_at, updated_at | TIMESTAMPTZ・空不可・既定 `now()` |
| decided_at | TIMESTAMPTZ・空を許す |

表の決まり:
- `condition_definition_id` と `product_id` は両方は入らない。前者があれば kind は `state`、後者があれば `name`。
- `status` が `candidate` の時だけ `decided_at` が空。それ以外は必ず入る。
- 全社共通の行の `share_status` は `none` だけ。`none` 以外は `status` が `approved` の行だけ。
- `(id, owner_key, status)` に一意の決まり。

会社の行に CASCADE を付ける理由: 会社を消す受け口は、会社の部屋を先に消してから `public.tenants` の行を消す。ここで断ると途中で止まる。前例も CASCADE が多い（最新の `tenant_ai_credentials` も同じ）。
人の列に SET NULL を付ける理由: 会社を消すと利用者も消える。人が消えても言葉は残す。

### 3-3. `public.translation_term_words`

| 列 | 型と決まり |
|---|---|
| id | BIGSERIAL 主キー |
| card_id | BIGINT・空不可 |
| card_status | TEXT・空不可 |
| tenant_id | INTEGER・空を許す・`public.tenants(id)` へ ON DELETE CASCADE |
| owner_key | INTEGER・空不可・**普通の列**。CHECK で `COALESCE(tenant_id, 0)` と同じ値に限る |
| lang | TEXT・空不可・`ja` / `en` / `both` |
| role | TEXT・空不可・`official` / `alias` |
| word | TEXT・空不可・100字まで・空白だけは不可（全角の空白も） |
| word_norm | TEXT・空不可・2文字以上・`word_norm ~ '[[:alpha:]]'`（数字と記号だけは不可） |
| created_at | TIMESTAMPTZ・空不可・既定 `now()` |

表の決まり:
- `(card_id, owner_key, card_status)` → カードの `(id, owner_key, status)` へ外部キー。`ON UPDATE CASCADE ON DELETE CASCADE`。
- `card_status` が `approved` の語は `(owner_key, word_norm)` で1つだけ（部分的な一意の索引）。
- `(card_id, word_norm)` は1つだけ。
- 1枚に、`official` で `ja` か `both` の語は1つだけ。`official` で `en` か `both` の語も1つだけ（部分的な一意の索引を2つ）。
- 効いているかどうかの列は作らない。

`created_at` は design.md の表に無い補い。ほかに列を足さない。

### 3-4. 行の見え方（2つの表とも `ENABLE` と `FORCE`）

- 会社の番号は `NULLIF(current_setting('app.tenant_id', true), '')::INTEGER`、運営かどうかは手本と同じ書き方で読む。
- 方針は操作ごとに分ける（SELECT / INSERT / UPDATE。語の表だけ DELETE も）。

| 操作 | 会社 | 運営 |
|---|---|---|
| 読む（カード） | 自社の行と、全社共通の行 | 全社共通の行と、`share_status` が `none` 以外の行 |
| 読む（語） | 自社の行と、全社共通の行 | 全社共通の行と、運営に見えるカードに付く語 |
| 足す | 自社の行だけ | 全社共通の行だけ |
| 直す（カード） | 自社の行だけ（前も後も） | 全社共通の行と、`share_status` が `none` 以外の行（前も後も） |
| 直す・消す（語） | 自社の行だけ | 全社共通の行だけ |

- 会社の番号も運営の印も無い時は、2つの表とも1行も見えない。全社共通の行も、会社の番号がある時だけ会社に見せる。
- 許可（`salesanchor_app`）: カードは読む・足す・直す。語は読む・足す・直す・消す。連番は USAGE と SELECT。カードを消す許可と方針は作らない。

### 3-5. 分類（`ai_cloud`）

`migrations/20261024_100300_create_ai_cloud_views.sql` の `translation_glossary` の行の次に足す。形は `secretary_rules` の3行にそろえる。

| 表 | 列 | 分類 | 理由 |
|---|---|---|---|
| translation_term_cards | kind・status・share_status | allow | `値の決まり` の後に、その列の CHECK の名前 `で値が限られる` |
| translation_term_cards | note | mask | 空 |
| translation_term_words | card_status・lang・role | allow | 同上 |
| translation_term_words | word・word_norm | mask | 空 |

- `card_status` にも値を限る CHECK を付け、その名前を書く。
- `stage1-column-class.tsv` にも同じ9行を足す。区切りは前後の行と同じタブ。型の書き方は `secretary_rules` の行にそろえる（無ければ `text`）。
- `reference-allowlist.tsv`: 直した後の `sha256sum` の値を2列目に入れる。4列目の末尾に ` / translation-growth card-3（分類9行追加: translation_term_cards・translation_term_words）` を足す。ほかの行と列は変えない。

### 3-6. 試験

新しい表の試験の手本: `backend/tests/test_secretary_rules_tables_pg.py`（`needs_ci_pg`・`pg`・`_app_conn`・`_setup`・`_ctx` の形）。
- 表の定義を試験に写さない。本物の移行を流す。`condition_definitions` が土台に無ければ、それを作る本物の移行 `migrations/20260921_090000_create_condition_definitions.sql` を先に流す。その移行が別の表を要る時も、本物の移行を使う。
- 見え方の試験は、必ず `salesanchor_app` でつないで確かめる。

確かめること:
1. 移行を2回流しても通り、列・決まり・索引・方針の数が変わらない。
2. 会社A・会社B・全社共通で、読む・足す・直す・消すの見え方が §3-4 の表どおり。他社の行は0件で、他社の行を足すと断られる（G6）。
3. 番号も運営の印も無い時は、2つの表とも0件。
4. 案のカードの語を `approved` と偽って足すと断られる。会社のカードに全社共通の語を付けることも断られる。`owner_key` を偽っても断られる（G7）。
5. カードの状態を変えると、語の `card_status` が同じ値に変わる。`salesanchor_app` で直しても変わる。
6. 認めた語で同じ `word_norm` が2枚に付くと断られる。案と断った物なら重なってよい。会社と全社共通なら重なってよい（G18①②の表の分）。
7. 1枚の中の同じ `word_norm`、日本語の正式な語2つ、英語の正式な語2つ、`both` と `ja` の正式な語、が断られる。
8. 提案中のカードを外す。`share_status` を同じ文で `none` に戻せば通り、戻さなければ断られる（G18④）。
9. 直す。古い方を外してから新しい1枚を認めると通る。順番が逆だと、同じ語で断られる（G18⑤）。
10. 運営が、提案された行を `approved` にも `rejected` にもでき、その後も運営に見える（G18⑥）。
11. 運営に、提案していない会社のカードと語が0件。提案したカードの語は見える（G19 の行の分）。
12. 決まりの1つずつ（kind・status・share_status・lang・role の値、つなぐ先が両方、つなぐ先と kind の食い違い、note 201字、word 101字・空白だけ・全角の空白だけ、word_norm 1文字・数字だけ・記号だけ、decided_at の有無、全社共通の提案）が断られる。日本語の2文字の word_norm は通る。
13. 会社を消すと、その会社のカードと語だけが消える。利用者を消すと、`created_by` と `decided_by` だけが空になる。
14. 2つの表が RLS の点検の対象に入る。1つずつ RLS を外すと点検が失敗し、戻すと通る（G20）。`test_check_public_tenant_rls.py` と同じ読み込み方で `scripts/check_public_tenant_rls.py` を使う。そのファイル自体は直さない。

`backend/tests/ops/test_ai_cloud_views.py`: `test_t10_secretary_rules_columns_are_classified_on_bootstrapped_db` と同じ形で、9列に分類の行があり、漏れが0件の試験を足す。土台に無い表は、本物の移行で作る。

G18③（認めたカードに語を足すと断る）と、複数形をそろえる処理は次のPRで作る。このPRの試験では、そろえた後の `word_norm` を直接入れる。

## 4. 作業の決まり

- 止まるのは、取り消せない操作・本番に影響する操作が要る時、設計と違う作りが要る時だけ。数や行番号の食い違いは記録して続ける。
- フックや権限に止められたら、言い換えや別の道具で通さない。止まって報告する。
- 長い待ち（sleep）と、入力待ちになる命令は使わない。ファイルは Write / Edit で書く。
- 消す命令は使わない。掃除は不要。Python は python3.12 を使う。
- SQL は試験の中だけで流す。データベースを作らない・立ち上げない。PostgreSQL の試験は skipped でよい（GitHub の自動確認で確かめる）。
- PR は作らない。active-work.d のファイルは commit しない。
- 推測で決めない。分からない時は `NEEDS_DECISION:` で終える。

## 5. 手順

手順1 作業場所を作る
    cd "$(git rev-parse --show-toplevel)" && git fetch origin
    cd "$(git rev-parse --show-toplevel)" && bash scripts/new-worktree.sh release/translation-term-card-tables --claude
    cd 作業場所 && git merge origin/release/translation-term-card-tables
    期待する出力: 作られた作業場所の絶対パス。以後「作業場所」はこのパスに読み替える。末尾の `Input must be provided` のエラーは無害。

手順2 前の点検
    cd 作業場所 && ./scripts/dev/executor-preflight.sh
    期待する出力: 失敗が GitHub API と `gh` だけなら、記録して続ける。

手順3 §3-1 から §3-6 を作る。

手順4 試験を流す
    cd 作業場所/backend && python3.12 -m pytest tests/test_translation_term_tables_pg.py tests/test_shared_db_cleanup_lock_guard.py tests/ops/test_ai_cloud_views.py -q
    cd 作業場所 && python3.12 scripts/check_test_schema_dup.py
    期待する出力: 失敗0件。skipped は数と理由を報告に書いて続ける。2つ目は exit 0。

手順5 commit して、差分を点検する
    cd 作業場所 && git add -A
    commit 文は Write でファイルに書き（1行目は `feat: 翻訳の用語カードの表を2つ作る`。末尾に `Co-Authored-By: Claude Sonnet 5.6 <noreply@anthropic.com>`）、`git commit -F` で流す。
    cd 作業場所 && git log -1 --stat
    cd 作業場所 && git show --numstat --format=%H HEAD
    期待する出力: §2 の表のファイルだけ。表に無いファイルがあれば、名前と理由を報告に書く。
    cd 作業場所 && python3.12 scripts/check-migration-value-writes.py diff origin/main HEAD --check 7
    cd 作業場所 && python3.12 scripts/check-migration-value-writes.py diff origin/main HEAD --check 8
    cd 作業場所 && python3.12 scripts/check-migration-value-writes.py repo
    期待する出力: 3つとも exit 0。sha256 の食い違いなら §3-5 のその項目をやり直す。

手順6 push（PR は作らない）
    cd 作業場所 && git push -u origin HEAD
    cd 作業場所 && git ls-remote origin release/translation-term-card-tables
    期待する出力: 手順5 の commit と同じ番号。

## 6. 受入条件

| 基準 | 検証方法 |
|---|---|
| 他社の語がDBから見えない（G6 の表の分） | 本物の PostgreSQL の試験 2・3 |
| 認めていない語を効いていると偽れない（G7 の表の分） | 本物の PostgreSQL の試験 4・5 |
| 同じ語を2枚で認められない。外す・直す・運営が認める動きが通る（G18 の①②④⑤⑥の表の分） | 本物の PostgreSQL の試験 6〜10 |
| 運営に、提案していない会社の行が見えない（G19 の行の分） | 本物の PostgreSQL の試験 11 |
| 2つの表が RLS の点検に入る（G20） | 本物の PostgreSQL の試験 14 |
| 何度流しても同じ。今ある表は変わらない | 試験 1＋GitHub の移行の確認＋本番の読み取り |

PR について（Opus が作る。実装役は作らない）:

- ready（Draft にしない）で作る。本文は `scripts/dev/validate-pr-body.sh` に標準入力で渡して合格を確かめる。
- 欄の良い例: `触るファイル: scripts/run_all_migrations.sh, .github/workflows/migration-guard.yml`（1行・カンマ区切り）。禁止形: 箇条書き／ファイル名の後ろの注記。
- `migrations/` を含むので、マージは GO の記録まで待つ（ADR-136・ADR-1003）。

## 7. 報告

- 受領確認: 受け取ったら最初に「カード PR3 を受領」と1行書く。
- 報告の冒頭に「本報告はカード PR3（用語カードの表）の実行結果である」と書く。
- 最後の答えは2000字以内。大事な物から書く: push した commit の番号、試験の結果の数、§6 の各行をどの試験で確かめたか、直した既存の試験、決まりと違った点。
- 止まったときは「止まった手順の番号／最後に実行したコマンド／止まった理由」と生出力を書いて終える。
- 最後の行に `DONE`、止まったら `BLOCKED: 理由`、判断が要るなら `NEEDS_DECISION: 内容` と書く。

END OF CARD
