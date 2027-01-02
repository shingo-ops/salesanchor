---
mode: handoff
---
# 実装カード PR5b: 運営用の「全社共通の用語」と「会社からの提案」の画面

親: `docs/specs/inbox/translation-glossary/design.md` §2-2・§4（G12・G15・G18・G19）・§8／現状の記録: `docs/handoff/translation-growth/recon.md`／決定: ADR-1101

- 状態: カード作成済み（2027-01-01 Opus）・PO 実装承認済み（2026-12-31 チャットで「1」。段1を作り、テストして本番に出すところまで。用語カードは段1に含まれる）。
- 担当: クラウドの Sonnet（実装）。Opus は審査・GO・マージ判断。
- 本カードの許可・禁止は、過去のカードの禁止条項をすべて上書きする。
- 区分: A。
- 着手の前提: 受け口（カード PR4b と、その失敗の文の直し）と会社用の画面（カード PR5a）の枝を取り込んであること（この枝には取り込み済み）。
- 分け方: 設計 §8 の5番目を3つに分けた2つ目。5c（送信前の画面と月ごとの4つの数）の物はこのカードでは作らない。

## 0. カード発行前チェック（docs/ai-agents/design-partner.md §5.5 の照合結果）

| 番号 | 項目 | 結果 |
|---|---|---|
| 1 | 記号はバッククォートで囲む | ○ |
| 2 | PR は ready で作ると明記 | ○（§6。PR は Opus が作る） |
| 3 | 報告の宛先 | ○（§7） |
| 4 | 1つのPRに1つの目的 | ○（運営用の画面を足す） |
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

基準: この枝の先頭（最新の main に、PR4b と PR5a の枝を取り込んだ物）。

## 1. 目的

- 運営の人が、全社共通の用語を画面で見て、作り、認める・断る・直す・外すことができるようにする。
- 運営の人が、会社から出た提案を見て、全社共通に認めるか見送れるようにする。
- 画面の部品は会社用と同じ物を使う。同じ物を2つ作らない。

## 2. 触るファイル（これ以外は触らない）

| ファイル | 何をするか |
|---|---|
| `backend/app/routers/super_admin_translation_terms.py` | GET `/super-admin/translation-terms/master-options` を足す |
| `backend/tests/test_translation_term_cards_pg.py` | 運営の候補の試験を足す |
| `backend/tests/test_translation_terms_router.py` | 運営の候補の権限の試験を足す |
| `frontend/api-contract/openapi.json` | 書き出し直す |
| `frontend/src/pages/translation-terms/terms.ts` | 相手先（会社／運営）の型と2つの値、提案の型を足す |
| `frontend/src/pages/translation-terms/TermCardsView.tsx`（新規） | 会社用の一覧の画面の中身を、そのまま移した共用の部品 |
| `frontend/src/pages/translation-terms/TranslationTermsPage.tsx` | 共用の部品を会社の相手先で呼ぶだけにする |
| `frontend/src/pages/translation-terms/TermFormModal.tsx` | 道を相手先から受け取る |
| `frontend/src/pages/translation-terms/TermDetailModal.tsx` | 道と、操作を出す条件を相手先から受け取る |
| `frontend/src/pages/super-admin/settings/SharedTermsPage.tsx`（新規） | 共用の部品を運営の相手先で呼ぶ画面 |
| `frontend/src/pages/super-admin/settings/TermProposalsPage.tsx`（新規） | 会社からの提案の画面 |
| `frontend/src/pages/super-admin/settings/SharedTermsPage.test.tsx`（新規） | 全社共通の用語の画面の試験 |
| `frontend/src/pages/super-admin/settings/TermProposalsPage.test.tsx`（新規） | 提案の画面の試験 |
| `frontend/src/pages/super-admin/settings/settingsNav.ts` | 翻訳の組 `SETTINGS_TRANSLATION_ITEMS`（2件）を足す |
| `frontend/src/pages/super-admin/settings/SettingsHubPage.tsx` | 小さなメニューに翻訳の組を足す |
| `frontend/src/pages/super-admin/settings/SettingsHubPage.test.tsx` | 組と項目の期待値を足す |
| `frontend/src/App.tsx` | `/super-admin/settings` の中に道を2つ足す |
| `frontend/src/config/routeTitles.ts` | 2つの住所の題を足す |
| `frontend/src/locales/ja.json`, `frontend/src/locales/en.json` | 文を足す |

触らないもの: `migrations/`、`scripts/`、`.github/`、`frontend/src/components/`、`backend/app/services/`、`backend/app/schemas/`、翻訳の指示文、このカード以外の `docs/`、会社用の受け口、送信前の画面、スマホ用の画面の枠。
今ある試験や画面の一覧で、画面や受け口が増えたために期待値がずれる物があれば、その期待値だけ直してよい。名前と理由を報告に書く。

## 3. 作るものの決まり（design.md が正。食い違えば design.md に従い、報告する）

### 3-1. 運営の候補の受け口

GET `/super-admin/translation-terms/master-options`。

- 受ける物・返す物は、会社用の GET `/translation/terms/master-options`（`backend/app/routers/translation_terms.py`）と同じ。入れ物も同じ物を使う。
- 同じファイルの今ある読み取りの受け口と同じく、`require_super_admin` に限り、`operator_context` の中で読む。
- 中身は、今ある `list_master_options` を持ち主 `_OWNER`（全社共通）で呼ぶだけ。会社だけの商品は出ない。SQL を新しく書かない。
- 番号付きの道（`/{card_id}`）と、`/proposals` の道のどちらともぶつからない順番で登録する。

### 3-2. 相手先（terms.ts）

会社用と運営用の違いを、1つの型にまとめる。名前は `TermsTarget`。中身は次の4つだけ。

| 項目 | 会社 | 運営 |
|---|---|---|
| 受け口の道 | `/translation/terms` | `/super-admin/translation-terms` |
| 取り直す時の cache の頭 | 今ある `TERMS_CACHE_HEAD` | `["super-admin", "translation-terms"]` |
| 操作してよいカードの `scope` | `company` | `shared` |
| 提案と共有を見せるか | 見せる | 見せない |

- cache の頭は、`useApiQuery` が道から作る鍵の形に合わせる。今ある `TERMS_CACHE_HEAD` の作り方を見て、運営でも一覧が取り直されることを試験で確かめる。上の表の字が合わなければ、合う字にして報告する。
- 道を固定で書いた所（`TERMS_PATH` を直に使う所）を、画面の部品に残さない。相手先は引数で渡す。

### 3-3. 全社共通の用語の画面

- 住所は `/super-admin/settings/translation-terms`。メニュー名は「全社共通の用語」／「Shared terms」。
- 一覧・中身・入力は §3-2 の相手先を渡した共用の部品。見た目と動きは会社用と同じ。違いは次だけ。
  - 「共有」の列を出さない。「全社共通に提案」「提案を取り下げる」を出さない。
  - 操作は全部出す（運営の人だけが開ける画面なので、`hasPermission` を見ない）。案には語を足す・消す・認める・断る。使用中には直す・外す。断った・外したには何も出さない。
  - 入力の説明の文は「この用語は、すべての会社の訳に使われます」。
  - 外す時の確かめの文に「すべての会社の訳で使われなくなります」と書く。
- 共用の部品 `TermCardsView` は、`PageLayout` を含めて今の一覧の画面を移した物にする。題（`navKey`）と、操作してよいかの2つの真偽は引数で受け取る。会社用の画面の動きと文は1つも変えない。

### 3-4. 会社からの提案の画面

- 住所は `/super-admin/settings/translation-term-proposals`。メニュー名は「会社からの用語の提案」／「Term proposals」。
- GET `/super-admin/translation-terms/proposals` を1ページ50件で取り、`DataTable` に出す。列は 日本語／英語／ほかの言い方／種類／更新日時。日本語と英語の決め方は会社用の一覧と同じ（つないだ物はマスタの名前、つながない物は正式な語、空なら「—」）。今ある関数を、カードと提案の両方で使える形にして使い回す。
- 行を押すと中身を `Modal` で見せ、「全社共通に認める」と「見送る」を出す。両方とも `ConfirmModal` で確かめる。
  - 認める時は POST `/super-admin/translation-terms/proposals/{card_id}/approve`。**画面に見せている中身の** `updated_at` を `expected_updated_at` で送る。確かめの文に「新しい全社共通の用語が1つでき、すべての会社の訳に使われます」と書く。
  - 見送る時は POST `/super-admin/translation-terms/proposals/{card_id}/reject`。
- どちらも、済んだら中身を閉じ、提案の一覧と全社共通の用語の一覧を取り直す。
- 失敗が `term_changed`・`term_wrong_status`・`term_not_found` の時は、文を出し、中身を閉じ、一覧を取り直す。ほかの失敗（同じ語がすでにある時など）は、中身を開いたまま文を出す。
- 受け口は会社の名前・人・メモを返さない。画面でも「どの会社からの提案かは表示しません」と短く書く。
- 読み込み中・0件・失敗の表示は、会社用の一覧と同じ形。

### 3-5. 設定のメニューと道

- `settingsNav.ts` に `SETTINGS_TRANSLATION_ITEMS` を足す（`translation-terms` と `translation-term-proposals`）。今ある2つの組は変えない。
- `SettingsHubPage.tsx` の組の並びの最後に足し、選ばれている項目を決める一覧にも足す。組の名前は `superAdmin.settings.groupTranslation`＝「翻訳」／「Translation」。
- `App.tsx` は `sa-products` の道の隣に2つ足す。運営以外を断るのは、外側の `SettingsHubPage` が行う。
- `routeTitles.ts` は今ある `fx-rate` の行と同じ形で2行足す。

### 3-6. 見た目と文

- 使う部品は会社用と同じ物だけ。新しい部品（`components/` の物）を作らない。生の `select`・`input`・`button`、色の直書き、`ui-allow` は無し。
- 文は全部 `t()`。`ja.json` と `en.json` に同じキー。今ある `translationTerms` の文で足りる所は使い回し、運営だけの文は同じ区画の中に足す。
- 失敗の文を足す時は、次にすることまで書く（`npm run check:error-text-next-action` が見る）。

### 3-7. 試験

サーバー側:

1. 運営の候補: 会社だけの商品が出ない。全社共通の商品は出る。停止中の状態と商品が出ない（`test_master_options` の隣に足す）。
2. 会社の人は、運営の候補の受け口が 403（`test_g12_company_user_cannot_use_operator_endpoints` に足す）。

画面側:

3. 会社用の今の試験（`TranslationTermsPage.test.tsx`）が、1行も変えずに全部通る。
4. 全社共通の用語の画面: 案のカードに認める・断る・語を足す・消すが出る。使用中のカードに直す・外すが出る。
5. 全社共通の用語の画面: 「共有」の列・「全社共通に提案」・「提案を取り下げる」が出ない。
6. 全社共通の用語の画面: 一覧・候補・作る・認める の送り先が、全部 `/super-admin/translation-terms` で始まる。
7. 全社共通の用語の画面: 認めた後に一覧を取り直す。
8. 提案の画面: 認めると、見せている中身の `updated_at` がそのまま送られる。
9. 提案の画面: `term_changed` の時、文が出て、中身が閉じ、一覧を取り直す。
10. 提案の画面: 見送ると見送りの道へ送られ、一覧を取り直す。
11. 設定のメニュー: 翻訳の組に2項目あり、それぞれの住所で、その項目が選ばれた形になる。金額3件・マスタ11件は変わらない。

## 4. 作業の決まり

- 止まるのは、取り消せない操作・本番に影響する操作が要る時、設計と違う作りが要る時だけ。数や行番号の食い違いは記録して続ける。
- フックや権限に止められたら、言い換えや別の道具で通さない。止まって報告する。
- 長い待ち（sleep）と、入力待ちになる命令は使わない。
- リポジトリのファイルは Write / Edit の道具だけで書く。Bash の heredoc や Python の台本で作らない・書き換えない。Write / Edit でも止められたら、印を書き足して通さず、止まって報告する。
- ファイルを消さない。掃除は不要。Python は下の手順で作る venv の物を使う。
- SQL は試験の中だけで流す。データベースを作らない・立ち上げない。PostgreSQL の試験は skipped でよい（GitHub の自動確認で確かめる）。
- PR は作らない。active-work.d のファイルは commit しない。
- 推測で決めない。分からない時は `NEEDS_DECISION:` で終える。

## 5. 手順

手順1 作業場所を作る
    cd "$(git rev-parse --show-toplevel)" && git fetch origin
    cd "$(git rev-parse --show-toplevel)" && bash scripts/new-worktree.sh release/translation-term-shared-page --claude
    cd 作業場所 && git merge origin/release/translation-term-shared-page
    期待する出力: 作られた作業場所の絶対パス。以後「作業場所」はこのパスに読み替える。末尾の `Input must be provided` のエラーは無害。

手順2 前の点検と Python の準備（必ず1行ずつ、別の Bash の呼び出しで流す。2行目と3行目を1つの呼び出しにつなぐと、venv がまだ無いので py312-guard が止める。「作業場所」は絶対パスの文字で書き、相対の .venv は使わない）
    cd 作業場所 && ./scripts/dev/executor-preflight.sh
    cd 作業場所/backend && python3.12 -m venv 作業場所/backend/.venv
    cd 作業場所/backend && 作業場所/backend/.venv/bin/python -m pip install -q -r requirements.txt -r requirements-dev.txt
    期待する出力: 失敗が GitHub API と `gh` だけなら、記録して続ける。

手順3 §3-1 から §3-7 を作る。

手順4 返事の形を書き出し、試験を流す（1行ずつ別の呼び出しで、作業場所は絶対パスの文字で書く）
    cd 作業場所/backend && ENVIRONMENT=test 作業場所/backend/.venv/bin/python -m tools.export_openapi ../frontend/api-contract/openapi.json
    cd 作業場所/frontend && npm ci
    cd 作業場所/frontend && npm run generate:api-types
    cd 作業場所/frontend && npx tsc --noEmit -p tsconfig.json
    cd 作業場所/frontend && npx eslint src/pages/translation-terms src/pages/super-admin/settings src/config
    cd 作業場所/frontend && npx vitest run --config vitest.unit.config.ts --coverage.enabled=false
    cd 作業場所/frontend && npm run check:all
    cd 作業場所/backend && 作業場所/backend/.venv/bin/python -m pytest tests/test_translation_term_cards_pg.py tests/test_translation_terms_router.py tests/test_api_error_reason_sync.py -q
    期待する出力: 失敗0件。`npm run check:all` は終了コード0（1つ失敗すると残りが止められるので、直して最初から流す）。skipped は数と理由を報告に書いて続ける。このカードと関係のない失敗は、直さず名前と文を報告する。

手順5 commit して、差分を点検する
    cd 作業場所 && git add -A
    commit 文は Write でファイルに書き（1行目は `feat: 全社共通の用語と会社からの提案の画面を作る`。末尾に `Co-Authored-By: Claude Sonnet 5.6 <noreply@anthropic.com>`）、`git commit -F` で流す。
    cd 作業場所 && git log -1 --stat
    cd 作業場所 && git show --numstat --format=%H HEAD
    期待する出力: §2 の表のファイルだけ。表に無いファイルがあれば、名前と理由を報告に書く。

手順6 push（PR は作らない）
    cd 作業場所 && git push -u origin HEAD
    cd 作業場所 && git ls-remote origin release/translation-term-shared-page
    期待する出力: 手順5 の commit と同じ番号。

## 6. 受入条件

| 基準 | 検証方法 |
|---|---|
| 運営の候補に、会社だけの商品が出ない | 試験 1 |
| 会社の人は、運営の候補を読めない | 試験 2 |
| 会社用の画面の動きが変わらない | 試験 3 |
| 運営の画面に出る操作が §3-3 と同じ | 試験 4・5 |
| 運営の画面が、会社用の受け口を呼ばない | 試験 6・7 |
| 見た後に変わった提案を認められない | 試験 8・9 |
| 提案を見送れる | 試験 10 |
| 設定のメニューから2つの画面へ行ける | 試験 11 |
| 本番の画面で2つの画面が開く | 本番に出た後、Opus が見る |

PR について（Opus が作る。実装役は作らない）:

- ready（Draft にしない）で作る。本文は `scripts/dev/validate-pr-body.sh` に標準入力で渡して合格を確かめる。
- 欄の良い例: `触るファイル: frontend/src/App.tsx, frontend/src/config/routeTitles.ts`（1行・カンマ区切り）。禁止形: 箇条書き／ファイル名の後ろの注記。
- 本番へ出すのは、会社用の画面（PR5a）が本番にあることを確かめた後。

## 7. 報告

- 受領確認: 受け取ったら最初に「カード PR5b を受領」と1行書く。
- 報告の冒頭に「本報告はカード PR5b（運営用の用語の画面）の実行結果である」と書く。
- 最後の答えは2000字以内。大事な物から書く: push した commit の番号、試験の結果の数、`npm run check:all` の終了コード、§6 の各行をどの試験で確かめたか、直した既存の試験、決まりと違った点。
- 停止したときは「停止した手順の番号／最後に実行したコマンド／停止の理由」と生出力を書いて終える。
- 最後の行に `DONE`、止まったら `BLOCKED: 理由`、判断が要るなら `NEEDS_DECISION: 内容` と書く。

END OF CARD
