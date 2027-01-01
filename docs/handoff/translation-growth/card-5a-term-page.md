---
mode: handoff
---
# 実装カード PR5a: 会社用の「翻訳の用語」の画面

親: `docs/specs/inbox/translation-glossary/design.md` §2-2・§4（G2・G3・G12）・§8／現状の記録: `docs/handoff/translation-growth/recon.md`／決定: ADR-1101

- 状態: カード作成済み（2027-01-01 Opus）・PO 実装承認済み（2026-12-31 チャットで「1」。段1を作り、テストして本番に出すところまで。用語カードは段1に含まれる）。
- 担当: クラウドの Sonnet（実装）。Opus は審査・GO・マージ判断。
- 本カードの許可・禁止は、過去のカードの禁止条項をすべて上書きする。
- 区分: A。
- 着手の前提: 用語カードの受け口（カード PR4b）の枝を取り込んであること（この枝には取り込み済み）。
- 分け方: 設計 §8 の5番目を3つに分ける。5a=会社用の画面（このカード）、5b=運営用の画面、5c=送信前の画面と月ごとの4つの数。5b と 5c の物はこのカードでは作らない。

## 0. カード発行前チェック（docs/ai-agents/design-partner.md §5.5 の照合結果）

| 番号 | 項目 | 結果 |
|---|---|---|
| 1 | 記号はバッククォートで囲む | ○ |
| 2 | PR は ready で作ると明記 | ○（§6。PR は Opus が作る） |
| 3 | 報告の宛先 | ○（§7） |
| 4 | 1つのPRに1つの目的 | ○（会社用の画面を1つ足す） |
| 5 | 起点の明示（枝と取り込み元） | ○（§5 手順1） |
| 6 | PR 欄の書式 | ○（§6） |
| 7 | 合格基準を出力まで縛る | ○（§5 手順4・手順5） |
| 8 | 件数の停止には名前を出す手順を対で置く | ○（§5 手順5） |
| 9 | 出力量に上限のないコマンドを使わない | ○ |
| 10 | 報告様式3点 | ○（§7） |
| 11 | 行番号を停止条件にしない | ○（行番号は目印。前後の文で探す） |
| 12 | 停止は不可逆・本番影響のものだけ | ○（§4） |
| 13 | 委任文の定型4点 | ○（§4） |

読んだ節（docs/handoff/design-partner-card-ops/guards/）: 00-common.md・04-worktree.md・05-pr.md・07-migration.md。

基準: origin/main 682199aba。

## 1. 目的

- 会社の人が、翻訳に使う用語を画面で見て、案を出し、認める権限のある人が認める・断る・直す・外す・全社共通に提案できるようにする。
- 状態や商品の名前は、マスタから選んでつなぐ。名前を用語の側に写さない。

## 2. 触るファイル（これ以外は触らない）

| ファイル | 何をするか |
|---|---|
| `backend/app/services/translation_term_cards.py` | マスタの候補を読む関数を足す。一覧の検索に、つないだマスタの名前も含める |
| `backend/app/schemas/translation_terms.py` | 候補の入れ物を足す |
| `backend/app/routers/translation_terms.py` | GET `/translation/terms/master-options` を足す |
| `backend/tests/test_translation_term_cards_pg.py` | 候補と検索の試験を足す |
| `backend/tests/test_translation_terms_router.py` | 候補の受け口の権限の試験を足す |
| `frontend/api-contract/openapi.json` | 書き出し直す |
| `frontend/src/pages/translation-terms/TranslationTermsPage.tsx`（新規） | 一覧の画面 |
| `frontend/src/pages/translation-terms/TermFormModal.tsx`（新規） | 案を出す・直す時の入力 |
| `frontend/src/pages/translation-terms/TermDetailModal.tsx`（新規） | 1枚の中身と、認める・断る・外す・直す・提案 |
| `frontend/src/pages/translation-terms/terms.ts`（新規） | 型と、画面をまたいで使う小さな関数 |
| `frontend/src/pages/translation-terms/TranslationTermsPage.test.tsx`（新規） | 画面の試験 |
| `frontend/src/App.tsx` | `status-master` の隣に `translation-terms` の道を足す |
| `frontend/src/pages/management-center/ManagementCenterPage.tsx` | `masters` の並びの最後に足す |
| `frontend/src/constants/menuPermissions.ts` | メニュー名 `translationTerms` の型・定義（`anyOf: ["messaging.view"]`）を足し、chat の行の `menus` に足す |
| `frontend/src/constants/menuPermissions.test.ts` | 一覧に `translationTerms` を足す |
| `frontend/tests-e2e/management-center-menu.spec.ts` | メニューの一覧に1行足す |
| `frontend/src/locales/ja.json`, `frontend/src/locales/en.json` | `nav.translationTerms` と、画面の区画 `translationTerms` を足す |

触らないもの: `migrations/`、`scripts/`、`.github/`、`frontend/src/components/`、翻訳の指示文、`docs/`、運営の受け口と画面、送信前の画面。
今ある試験や画面の一覧で、画面や受け口が1つ増えたために期待値がずれる物があれば、その期待値だけ直してよい。名前と理由を報告に書く。

## 3. 作るものの決まり（design.md が正。食い違えば design.md に従い、報告する）

### 3-1. マスタの候補の受け口

GET `/translation/terms/master-options`（`messaging.send`）。

- 受ける物: `type`（`condition` か `product`）、`q`（100字まで・任意）。
- 返す物: `{ "items": [{ "id", "name_ja", "name_en" }] }`。並びは名前、次に番号。最大50件。
- `condition`: `public.condition_definitions` の使用中だけ。`product`: `public.products` の使用中で、全社共通か自社の物だけ。今ある `_SELECT_USABLE_CONDITION`・`_SELECT_USABLE_PRODUCT` に当たる文と同じ条件にする。
- `q` は名前（日本語・英語）の部分一致。大文字小文字を区別しない。`%` と `_` を特別扱いしない（`strpos` を使う）。
- `product` で `q` が空の時は、空の一覧を返す。
- SQL はサービスに書く。`GET ""` と道がぶつからない順番で登録する（`/{card_id}` の道より前）。

一覧の検索（`GET /translation/terms` の `q`）に、つないだマスタの日本語名・英語名の部分一致を足す。数を数える文にも同じ条件を効かせる。持ち主と全社共通の絞り込みは変えない。

### 3-2. 一覧の画面

手本: `frontend/src/pages/status-master/StatusMasterPage.tsx`。住所は `/management-center/translation-terms`。

- `PageLayout`（`navKey="nav.translationTerms"`）。見出しの右に「用語の案を出す」ボタン（`messaging.send` の人だけに出す）。
- `ContentToolbar`: 状態の絞り込み（`SelectControl`。すべて・案・使用中・断った・外した。既定はすべて）と、検索（手本と同じ形）。
- `DataTable` の列: 日本語／英語／ほかの言い方／種類／状態／共有。行を押すと1枚の中身を開く。
  - 日本語と英語: つないだカードは `master_ja`・`master_en`。つないでいないカードは正式な語（`both` は両方の列に出す）。空なら「—」。
  - ほかの言い方: `alias` の語を「、」でつなぐ。
  - 種類: `name`=「名前」、`state`=「状態」。
  - 状態: `Badge`。candidate=案（info）・approved=使用中（success）・rejected=断った（neutral）・removed=外した（neutral）。`master_inactive` が true なら「つないだマスタが停止中」（warning）も出す。
  - 共有: `scope` が shared なら「全社共通」。自社なら share_status が requested=「提案中」・approved=「全社共通に採用」・rejected=「提案は見送り」・none=空。
- 1ページ50件。`limit` と `offset` で取り、`DataTable` のページ送りを使う。絞り込みや検索を変えたら1ページ目に戻る。
- 読み込み中・0件・失敗の表示は手本と同じ形。

### 3-3. 案を出す・直す（TermFormModal）

- 種類（`SelectControl`）。
- つなぐ相手。名前の時は「商品につなぐ（任意）」を `AsyncCombobox` で選ぶ。状態の時は「状態のマスタにつなぐ（任意）」を `SelectControl` で選ぶ。候補は §3-1 の受け口。選んだ後に外せる。種類を変えたら、選んだ相手を外す。
- つないだ時は、正式な語の欄を出さず、マスタの日本語名と英語名を文字で見せる。つながない時は「日本語の正式な語」「英語の正式な語」の2つの欄を出す。
- ほかの言い方: 言葉の種類（日本語・英語・両方）と語を1行ずつ足し、消せる。0行でもよい。ただし、つないだ時は受け口が語を1つ以上求めるので、1行も無ければ「ほかの言い方を1つ以上入れてください」と出して送らない。
- メモ（任意・200字まで）。
- つながない時、片方の正式な語だけでも案は出せる。両方そろわないと認められないことを、欄の下に短く書く。
- 日英が同じ綴りなら、画面では何もしない（サーバーが1つにまとめる）。語は全部で20個まで。
- 案を出す: POST `/translation/terms`。直す: POST `/translation/terms/{id}/replace`。直す時は、今の中身を最初から入れておく。つないだ相手が停止中なら、選び直すよう知らせる。
- 「この用語は、送る前の訳と受け取った文の訳に使われます」と短く書く。
- 送っている間はボタンを押せなくする。失敗の文は、今ある共通の仕組み（`apiErrorReason.ts` を通る `ApiError` の文）で出す。入力は消さない。

### 3-4. 1枚の中身（TermDetailModal）

中身を全部見せ、次の操作だけを出す。全社共通のカードは見るだけ。

| カードの状態 | `messaging.send` の人 | `translation.terms.manage` の人 |
|---|---|---|
| 案 | 語を足す・語を消す | 認める・断る |
| 使用中 | なし | 直す・外す。共有が none か rejected なら「全社共通に提案」、requested なら「提案を取り下げる」 |
| 断った・外した | なし | なし |

- 操作の道は `backend/app/routers/translation_terms.py` にある物をそのまま使う。認める時は、**画面に見せている中身の** `updated_at` を `expected_updated_at` で送る。
- 断る・外す・全社共通に提案は `ConfirmModal` で確かめる。外すは danger。
- 提案の確かめの文に「種類・商品か状態・語だけが渡ります。会社の名前・人・メモは渡りません」と書く。
- 操作の返事（カード1枚）で中身を新しくし、一覧も取り直す。
- 失敗が `term_changed`・`term_wrong_status`・`term_not_found` の時は、一覧を取り直し、文を出す。古い中身のまま認めるボタンを押せる状態にしない（中身を閉じる）。

### 3-5. 見た目と文

- 使う部品: `PageLayout`・`HeaderButton`・`ContentToolbar`・`DataTable`・`TextField`・`SelectControl`・`AsyncCombobox`・`Button`・`Modal`・`ConfirmModal`・`Badge`・`LoadingBlock`・`Spinner`。全部今ある物。新しい部品を作らない。生の `select`・`input`・`button`、色の直書き、`ui-allow` は無し。並べるための CSS が要る時は、今ある共通の形とトークンだけを使う。
- 文は全部 `t()`。`ja.json` と `en.json` に同じキー。メニュー名は「翻訳の用語」／「Translation terms」。
- 権限の見分けは、手本と同じ `hasPermission` を使う。画面で隠すのは見やすさのためで、止めるのはサーバー。

### 3-6. 試験

サーバー側:

1. 候補: 停止中の状態と商品が出ない。会社 A に会社 B だけの商品が出ない。`q` に `%` を入れても全部は出ない。商品は `q` が空なら0件。
2. 検索: つないだカードが、マスタの日本語名でも英語名でも見つかる。件数も同じ。他社のカードは出ない。
3. `messaging.view` だけの人は候補の受け口が 403。

画面側（`TranslationTermsPage.test.tsx`）:

4. つないだカードはマスタの名前、つながないカードは正式な語、`both` は両方の列に出る。
5. `messaging.view` だけの人に「用語の案を出す」と、語を足す・消すが出ない。
6. `messaging.send` だけの人に、認める・断る・直す・外す・提案が出ない。
7. 全社共通のカードには操作が1つも出ない。
8. 認めると、見せている中身の `updated_at` がそのまま送られる。
9. 提案中のカードには「取り下げる」だけが出て「提案」が出ない。
10. 商品につないで案を出すと、`product_id` と、ほかの言い方だけが送られ、`official` の語が送られない。
11. `term_changed` の時、文が出て、中身が閉じ、一覧を取り直す。
12. 絞り込みを変えると1ページ目に戻る。

## 4. 作業の決まり

- 止まるのは、取り消せない操作・本番に影響する操作が要る時、設計と違う作りが要る時だけ。数や行番号の食い違いは記録して続ける。
- フックや権限に止められたら、言い換えや別の道具で通さない。止まって報告する。
- 長い待ち（sleep）と、入力待ちになる命令は使わない。ファイルは Write / Edit で書く。
- リポジトリのファイルを、Bash の heredoc や Python の台本で作らない・書き換えない。1回目はこれで `master-register-rules-guard` に止められた（試験が架空の商品を使い捨ての DB に入れる文を含むため）。作業場所の `backend/` などへ Write / Edit で書くのが、この見張りの決めた正しい形。Write / Edit でも止められたら、印を書き足して通さず、止まって報告する。
- ファイルを消さない。掃除は不要。Python は下の手順で作る venv の物を使う。
- SQL は試験の中だけで流す。データベースを作らない・立ち上げない。PostgreSQL の試験は skipped でよい（GitHub の自動確認で確かめる）。
- PR は作らない。active-work.d のファイルは commit しない。
- 推測で決めない。分からない時は `NEEDS_DECISION:` で終える。

## 5. 手順

手順1 作業場所を作る
    cd "$(git rev-parse --show-toplevel)" && git fetch origin
    cd "$(git rev-parse --show-toplevel)" && bash scripts/new-worktree.sh release/translation-term-page --claude
    cd 作業場所 && git merge origin/release/translation-term-page
    期待する出力: 作られた作業場所の絶対パス。以後「作業場所」はこのパスに読み替える。末尾の `Input must be provided` のエラーは無害。

手順2 前の点検
    cd 作業場所 && ./scripts/dev/executor-preflight.sh
    期待する出力: 失敗が GitHub API と `gh` だけなら、記録して続ける。

手順3 §3-1 から §3-6 を作る。

手順4 返事の形を書き出し、試験を流す（1行ずつ別の呼び出しで、作業場所は絶対パスの文字で書く）
    cd 作業場所/backend && python3.12 -m venv 作業場所/backend/.venv
    cd 作業場所/backend && 作業場所/backend/.venv/bin/python -m pip install -q -r requirements.txt -r requirements-dev.txt
    cd 作業場所/backend && ENVIRONMENT=test 作業場所/backend/.venv/bin/python -m tools.export_openapi ../frontend/api-contract/openapi.json
    cd 作業場所/frontend && npm ci
    cd 作業場所/frontend && npm run generate:api-types
    cd 作業場所/frontend && npx tsc --noEmit -p tsconfig.json
    cd 作業場所/frontend && npx eslint src/pages/translation-terms src/pages/management-center src/constants
    cd 作業場所/frontend && npx vitest run src/pages/translation-terms src/constants src/pages/management-center src/pages/roles src/lib/apiErrorReason.test.ts
    cd 作業場所/backend && 作業場所/backend/.venv/bin/python -m pytest tests/test_translation_term_cards_pg.py tests/test_translation_terms_router.py tests/test_realtime_topics.py tests/test_api_error_reason_sync.py -q
    期待する出力: 失敗0件。skipped は数と理由を報告に書いて続ける。

手順5 commit して、差分を点検する
    cd 作業場所 && git add -A
    commit 文は Write でファイルに書き（1行目は `feat: 会社用の翻訳の用語の画面を作る`。末尾に `Co-Authored-By: Claude Sonnet 5.6 <noreply@anthropic.com>`）、`git commit -F` で流す。
    cd 作業場所 && git log -1 --stat
    cd 作業場所 && git show --numstat --format=%H HEAD
    期待する出力: §2 の表のファイルだけ。表に無いファイルがあれば、名前と理由を報告に書く。

手順6 push（PR は作らない）
    cd 作業場所 && git push -u origin HEAD
    cd 作業場所 && git ls-remote origin release/translation-term-page
    期待する出力: 手順5 の commit と同じ番号。

## 6. 受入条件

| 基準 | 検証方法 |
|---|---|
| つないだカードの名前が、マスタの今の名前で出る | 試験 4 |
| 候補と検索に、他社の商品とカードが出ない | 試験 1・2 |
| 権限ごとに、出る操作が §3-4 の表と同じ | 試験 3・5・6・7・9 |
| 見た後に変わったカードを認められない | 試験 8・11 |
| マスタの名前を用語の側に写さない | 試験 10 |
| 51件目以降も見られ、絞り込みで1ページ目に戻る | 試験 12 |
| 画面で、案を出す→認める→外すが通る | 本番に出た後、テナント001の画面で Opus が見る |

PR について（Opus が作る。実装役は作らない）:

- ready（Draft にしない）で作る。本文は `scripts/dev/validate-pr-body.sh` に標準入力で渡して合格を確かめる。
- 欄の良い例: `触るファイル: frontend/src/App.tsx, frontend/src/constants/menuPermissions.ts`（1行・カンマ区切り）。禁止形: 箇条書き／ファイル名の後ろの注記。
- 本番へ出すのは、用語カードの受け口（PR4b）と権限の行 `translation.terms.manage` が本番にあることを確かめた後。

## 7. 報告

- 受領確認: 受け取ったら最初に「カード PR5a を受領」と1行書く。
- 報告の冒頭に「本報告はカード PR5a（会社用の翻訳の用語の画面）の実行結果である」と書く。
- 最後の答えは2000字以内。大事な物から書く: push した commit の番号、試験の結果の数、§6 の各行をどの試験で確かめたか、直した既存の試験、決まりと違った点。
- 止まったときは「止まった手順の番号／最後に実行したコマンド／止まった理由」と生出力を書いて終える。
- 最後の行に `DONE`、止まったら `BLOCKED: 理由`、判断が要るなら `NEEDS_DECISION: 内容` と書く。

END OF CARD
