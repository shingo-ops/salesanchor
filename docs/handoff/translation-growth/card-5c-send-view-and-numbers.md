---
mode: handoff
---
# 実装カード PR5c: 送信前の画面の「用語に登録」と数の印、月ごとの4つの数

親: `docs/specs/inbox/translation-glossary/design.md` §2-2・§2-6・§4（G4・G14）・§8／現状の記録: `docs/handoff/translation-growth/recon.md`／決定: ADR-1101

- 状態: カード作成済み（2027-01-01 Opus）・PO 実装承認済み（2026-12-31 チャットで「1」。段1を作り、テストして本番に出すところまで。用語カードは段1に含まれる）。
- 担当: クラウドの Sonnet（実装）。Opus は審査・GO・マージ判断。
- 本カードの許可・禁止は、過去のカードの禁止条項をすべて上書きする。
- 区分: A。
- 着手の前提: カード PR4b・PR5a・PR5b の枝を取り込んであること（この枝には取り込み済み）。
- 分け方: 設計 §8 の5番目を3つに分けた3つ目。

## 0. カード発行前チェック（docs/ai-agents/design-partner.md §5.5 の照合結果）

| 番号 | 項目 | 結果 |
|---|---|---|
| 1 | 記号はバッククォートで囲む | ○ |
| 2 | PR は ready で作ると明記 | ○（§6。PR は Opus が作る） |
| 3 | 報告の宛先 | ○（§7） |
| 4 | 1つのPRに1つの目的 | ○（送る訳の手直しを用語に残し、効き目を数で見せる） |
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

基準: この枝の先頭（最新の main に、PR4b・PR5a・PR5b の枝を取り込んだ物）。

## 1. 目的

- 送る前に人が訳を直した時、その言い方を用語の案として残せるようにする。
- 元の文と訳で数が食い違う時、送る前に気づけるようにする。送信は止めない。
- 用語を足した効き目を、月ごとの4つの数で見られるようにする。

## 2. 触るファイル（これ以外は触らない）

| ファイル | 何をするか |
|---|---|
| `backend/app/services/translation_outbound_stats.py`（新規） | 下書きの記録を読み、月ごとの数を出す |
| `backend/app/schemas/translation_terms.py` | 返す物の入れ物を足す |
| `backend/app/routers/translation.py` | GET `/translation/outbound-stats` を足す |
| `backend/tests/test_translation_outbound_stats.py`（新規） | 計算の試験と、受け口の権限の試験 |
| `backend/tests/test_translation_outbound_stats_pg.py`（新規） | 本物の PostgreSQL で読む試験 |
| `frontend/api-contract/openapi.json` | 書き出し直す |
| `frontend/src/pages/inbox/OutboundTranslationPreview.tsx` | 数の印と「この言い方を用語に登録」を足す |
| `frontend/src/pages/inbox/OutboundTranslationPreview.test.tsx` | 試験を足す |
| `frontend/src/pages/translation-terms/TermFormModal.tsx` | 入力の上に参考の文を出せる引数を1つ足す |
| `frontend/src/pages/translation-terms/TermCardsView.tsx` | 一覧の下に中身を置ける引数を1つ足す |
| `frontend/src/pages/translation-terms/TranslationTermsPage.tsx` | 月ごとの数を一覧の下に置く |
| `frontend/src/pages/translation-terms/OutboundStatsTable.tsx`（新規） | 月ごとの4つの数の表 |
| `frontend/src/pages/translation-terms/OutboundStatsTable.test.tsx`（新規） | 表の試験 |
| `frontend/src/locales/ja.json`, `frontend/src/locales/en.json` | 文を足す |

触らないもの: `migrations/`、`scripts/`、`.github/`、`frontend/src/components/`、翻訳の指示文、`backend/app/routers/leads.py`、`backend/app/services/message_translator.py`、`backend/app/services/translation_number_check.py`、このカード以外の `docs/`、スマホ用の画面の枠、運営用の2つの画面の動き。
今ある試験や画面の一覧で、画面や受け口が増えたために期待値がずれる物があれば、その期待値だけ直してよい。共有DBの後片付けの見張り `backend/tests/test_shared_db_cleanup_lock_guard.py` が新しい試験の登録を求めたら、1行足してよい。どちらも名前と理由を報告に書く。

## 3. 作るものの決まり（design.md が正。食い違えば design.md に従い、報告する）

### 3-1. 数の印（送信前の画面）

- `preview.number_mismatch` の `missing` か `extra` に1つでもあれば、今ある `Callout`（`variant="warning"`）を、あやしい語の一覧の隣に出す。両方空なら何も出さない。
- 題は「数が合っていないかもしれません」。中身は、ある方だけを1行ずつ出す。「元の文にあって、訳に無い数: …」「訳にあって、元の文に無い数: …」。最後に「直した後の文は数え直しません。送る前に見比べてください」と書く。
- 送信のボタンは止めない。押せる条件は今のまま変えない。

### 3-2. この言い方を用語に登録（送信前の画面）

- `editedText` の前後の空白を取った文が空でなく、`preview.draft_text` の前後の空白を取った文と違う時だけ、`Button`（`variant="secondary"`・`size="sm"`）を入力欄の下に出す。送信中は押せない。
- 押すと `TermFormModal` を会社の相手先で、新しい案（`card={null}`）として開く。種類・語は空のまま。AI も画面も語を推測して入れない。人が入れる。
- **2枚を重ねない。** 入力を開いている間は、送信前の `Modal` の `open` を false にする。`OutboundTranslationPreview` そのものは外さない。理由: `Modal` は Esc を `document` で受けるので、重ねると1回の Esc で両方閉じ、直した文が消える。
- 並びは、送信前の `Modal` の後に `TermFormModal` を置く（開いた時の焦点が入力の側に来るようにするため）。
- 入力を閉じた時と保存した時は、送信前の画面に戻る。直した文・訳・印は、開く前のまま残る。訳を作り直す受け口を、もう1度呼ばない。
- 保存できたら、送信前の画面に `Callout`（`variant="info"`）で「用語の案を出しました」と出す。中身は「認められると、次の訳から使われます」。ボタンはまた押せるままにする（1回に直す言い方は1つとは限らない）。
- 保存できない時の文は、`TermFormModal` が自分で出す。送信前の画面では何もしない。

### 3-3. 入力の上の参考の文（TermFormModal）

- 引数 `reference?: { original: string; edited: string }` を足す。ある時だけ、説明の文の下に「元の文」と「直した訳」を文字で出す。無い時は今と1つも変わらない。
- 送信前の画面は、下書きの文と、直した文を渡す。参考の文は送らない。保存もしない。

### 3-4. 月ごとの4つの数の受け口

GET `/translation/outbound-stats`。権限は `messaging.view`。引数なし。

| 返す項目 | 中身 |
|---|---|
| `min_count` | 20（割合を出す下限） |
| `months` | 新しい月が先。1件も無い月は入れない |
| `months[].month` | `2027-01` の形（日本時間の月） |
| `months[].sent` | 送った訳の数 |
| `months[].edited_rate` | 手直し率（0から1）。`sent` が20未満なら null |
| `months[].changed_ratio` | 直した量（0から1）。`sent` が20未満、または手直し0件なら null |
| `months[].confirm_seconds` | 確認の時間の真ん中の値（秒・整数）。`sent` が20未満なら null |

- 正本は会社の `outbound_translation_drafts` だけ。集計用の表は作らない。表の名前は今ある受け口と同じく `tenant_table_ref` で決め、`tenant_id` でも絞る。読むだけで、何も書かない。
- 数える行は `meta_message_id` が入っている行だけ（送った物）。月は `confirmed_at` を日本時間にして決める。範囲は、今の月を入れて新しい方から6か月。今の時刻は引数で受け取れる形にし、試験で固定する。
- SQL は行を取るだけにする。取る列は 月・`is_edited`・確定までの秒・直した行だけの `draft_text` と `final_text`。元の文（`original_text`）は読まない。
- 数の計算は、DB に触らない関数1つに分ける。
  - 手直し率 = `is_edited` が真の数 ÷ `sent`。空は真に数えない。
  - 直した量 = 直した行ごとの「1 − 似ている度合い」の平均。似ている度合いは標準の `difflib.SequenceMatcher(None, 訳, 直した訳, autojunk=False).ratio()`。今ある `backend/app/routers/duplicates.py` と同じ道具。新しい部品を入れない。
  - 確認の時間 = `created_at` から `confirmed_at` までの秒の真ん中の値（`statistics.median`）を整数に丸める。
- 計算は `asyncio.to_thread` の中で行う（長い文の比べが、ほかの人の操作を待たせないようにするため）。
- 文・お客様の名前・下書きの番号は返さない。記録（ログ）にも出さない。
- 下書きの記録には訳す先の言語の列が無い。英訳だけに絞れないので、画面の名前は「送った訳」にする。

### 3-5. 月ごとの数の表（会社用の用語の画面だけ）

- `TermCardsView` に、一覧の下へ置く中身の引数（`ReactNode`・無ければ何も出さない）を1つ足す。会社用の画面だけが `OutboundStatsTable` を渡す。運営用の画面には出さない。
- 題は「送る訳の手直し（月ごと）」。`DataTable` で、列は 月／送った訳／手直し率／直した量／確認の時間。
- 割合は整数の％。時間は60秒未満なら「45秒」、それ以上は「3分20秒」。null は、今ある `EMPTY_NAME`（「—」）。
- 表の下に短く書く: 「20件に満たない月は、件数だけを出します。」「直した量は、手直しした訳で変わった文字の割合です。」20 は返ってきた `min_count` を使う。
- 読み込み中は `LoadingBlock`、0件は「送った訳はまだありません」、失敗の時は表の場所にだけ文を出す。用語の一覧は、数が読めなくても使える。

### 3-6. 見た目と文

- 使う部品は今ある物だけ: `Callout`・`Button`・`Modal`・`DataTable`・`LoadingBlock`。新しい部品を `components/` に作らない。生の `select`・`input`・`button` を足さない（今ある「戻る」は触らない）。色の直書きと `ui-allow` は無し。
- 文は全部 `t()`。`ja.json` と `en.json` に同じキー。送信前の画面の文は `translation.outbound`、用語の画面の文は `translationTerms` の中に足す。
- 失敗の文を足す時は、次にすることまで書く（`npm run check:error-text-next-action` が見る）。

### 3-7. 試験

サーバー側（計算と権限。`test_translation_outbound_stats.py`）:

1. 19件の月は、件数だけで、割合と時間が3つとも null。20件の月は全部出る。
2. 20件のうち5件が手直しなら、手直し率は 0.25。`is_edited` が空の行は手直しに数えない。
3. 直した量は、手直しした行だけの平均。手直し0件の月は null。
4. 確認の時間は真ん中の値。極端に長い1件で変わらない。
5. `messaging.view` が無い人は 403。

サーバー側（本物の PostgreSQL。`test_translation_outbound_stats_pg.py`。土台は `backend/tests/test_message_display_pg.py` と同じ形）:

6. 送信の番号が無い下書きは数えない。
7. 日本時間の月の変わり目: 協定世界時で前の月の15時ちょうどに確定した行は、次の月に入る。その1秒前は前の月に入る。
8. 7か月前の行は出ない。6か月の端の月は出る。
9. 別の会社の行は数えない。

画面側:

10. 数が食い違う時に印が出て、送信のボタンは押せる。食い違いが無い時は印が無い。
11. 訳を直すまで「この言い方を用語に登録」は出ない。直すと出る。元に戻すと消える。末尾に空白を足しただけでは出ない。
12. 入力を開いて閉じると、直した文が残っている。訳を作る受け口は1回しか呼ばれていない。
13. 入力を開いて Esc を1回押すと、入力だけが閉じ、送信前の画面は残る（`onClose` が呼ばれない）。
14. 保存すると `/translation/terms` へ送られ、送信前の画面に「用語の案を出しました」が出る。送信（`onConfirmedSend`）は呼ばれない。
15. 入力を開いた時、正式な語の欄は空で、元の文と直した訳が参考に出る。
16. 表: 割合・時間・「—」・0件・失敗の5つの見え方。
17. 会社用の画面に表が出る。運営用の「全社共通の用語」の画面は `/translation/outbound-stats` を呼ばない。
18. 今ある `TranslationTermsPage.test.tsx` の試験は、送り先の見本（mock）を足すほかは変えずに通る。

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
    cd "$(git rev-parse --show-toplevel)" && bash scripts/new-worktree.sh release/translation-term-send-view --claude
    cd 作業場所 && git merge origin/release/translation-term-send-view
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
    cd 作業場所/frontend && npx eslint src/pages/translation-terms src/pages/inbox
    cd 作業場所/frontend && npx vitest run --config vitest.unit.config.ts --coverage.enabled=false
    cd 作業場所/frontend && npm run check:all
    cd 作業場所/backend && 作業場所/backend/.venv/bin/python -m pytest tests/test_translation_outbound_stats.py tests/test_translation_outbound_stats_pg.py tests/test_translation_terms_router.py tests/test_shared_db_cleanup_lock_guard.py -q
    期待する出力: 失敗0件。`npm run check:all` は終了コード0（1つ失敗すると残りが止められるので、直して最初から流す）。skipped は数と理由を報告に書いて続ける。このカードと関係のない失敗は、直さず名前と文を報告する。

手順5 commit して、差分を点検する
    cd 作業場所 && git add -A
    commit 文は Write でファイルに書き（1行目は `feat: 直した言い方を用語に登録し、手直しの数を月ごとに見せる`。末尾に `Co-Authored-By: Claude Sonnet 5.6 <noreply@anthropic.com>`）、`git commit -F` で流す。
    cd 作業場所 && git log -1 --stat
    cd 作業場所 && git show --numstat --format=%H HEAD
    期待する出力: §2 の表のファイルだけ。表に無いファイルがあれば、名前と理由を報告に書く。

手順6 push（PR は作らない）
    cd 作業場所 && git push -u origin HEAD
    cd 作業場所 && git ls-remote origin release/translation-term-send-view
    期待する出力: 手順5 の commit と同じ番号。

## 6. 受入条件

| 基準 | 検証方法 |
|---|---|
| 数の食い違いに気づけて、送信は止まらない | 試験 10 |
| 人が直した時だけ登録を出し、語は人が入れる | 試験 11・15 |
| 登録しても、直した文が消えず、勝手に送られない | 試験 12・13・14 |
| 4つの数が設計 §2-6 の計算どおり | 試験 1〜4 |
| 送った訳だけを、日本時間の月で数える | 試験 6〜8 |
| 別の会社の数が混ざらない | 試験 9 |
| 見る権限の無い人には出ない | 試験 5 |
| 会社用の画面にだけ数が出る | 試験 16・17・18 |
| 本番の画面で印・登録・数が見える | 本番に出た後、Opus が見る |

PR について（Opus が作る。実装役は作らない）:

- ready（Draft にしない）で作る。本文は `scripts/dev/validate-pr-body.sh` に標準入力で渡して合格を確かめる。
- 欄の良い例: `触るファイル: frontend/src/locales/ja.json, frontend/src/locales/en.json`（1行・カンマ区切り）。禁止形: 箇条書き／ファイル名の後ろの注記。
- 本番へ出すのは、運営用の画面（PR5b）が本番にあることを確かめた後。

## 7. 報告

- 受領確認: 受け取ったら最初に「カード PR5c を受領」と1行書く。
- 報告の冒頭に「本報告はカード PR5c（用語に登録と月ごとの数）の実行結果である」と書く。
- 最後の答えは2000字以内。大事な物から書く: push した commit の番号、試験の結果の数、`npm run check:all` の終了コード、§6 の各行をどの試験で確かめたか、直した既存の試験、決まりと違った点。
- 停止したときは「停止した手順の番号／最後に実行したコマンド／停止の理由」と生出力を書いて終える。
- 最後の行に `DONE`、止まったら `BLOCKED: 理由`、判断が要るなら `NEEDS_DECISION: 内容` と書く。

END OF CARD
