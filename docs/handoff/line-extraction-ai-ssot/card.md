---
mode: handoff
---
# 実装カード: 在庫の解析に使う AI の名前を、担当表の1か所にする

親: [design.md](./design.md)

- 状態: カード作成済み（2026-12-29 Opus）。
- PO の承認: 2026-12-29「1,」（この設計で作り、本番への反映と確認まで進める案）。
- 担当: クラウドの Sonnet（実装と試験）。Opus は審査・PR・マージ判断。

## 0. カード発行前チェック（docs/ai-agents/design-partner.md §5.5）

- 1便1目的・起点・停止の条件・報告の様式・合格の線を書いた。migration は無い。
- PR は Opus が ready で作る。実装役は PR を作らない。

読んだ節（docs/handoff/design-partner-card-ops/guards/）: 04-worktree.md・10-executor.md・11-lint.md（2026-12-29）。

## 1. 目的（変わること）

解析が使う AI の名前を `public.ai_job_assignments` から読む。プログラムの中の写しを消す。本番で使う AI は同じまま。

## 2. 触るファイル（これ以外は触らない）

| ファイル | 何をする |
|---|---|
| `backend/app/services/ai_assignment.py` | 設計 §3 の2つの関数と例外1つ。冒頭と `SWITCHABLE_JOB_KEYS` の説明を直す。`SWITCHABLE_JOB_KEYS` の中身は変えない |
| `backend/app/services/line_analysis_v102_svc.py` | 設計 §4 |
| `backend/app/services/gemini_raw_copy_v8.py` | 設計 §4 |
| `backend/app/services/gemini_extraction_svc.py` | 設計 §4。説明文の `_GEMINI_MODEL` も直す |
| `backend/app/tasks/tcg_extraction.py` | 設計 §4。旧エンジンの道だけ |
| `backend/app/services/tcg_work_comparison_svc.py` | 設計 §4 |
| `backend/app/tools/prompt_ab.py` | 設計 §4 |
| `backend/app/services/llm_budget.py` | 設計 §4。料金の値は変えない |
| `backend/app/services/tenant.py` | `message_translations` の `engine` の既定値の行に、除く理由の印のコメントだけ。SQL の中身は変えない |
| `scripts/accuracy/llm_compare/` | 引数が増えて動かなくなる所だけ |
| `backend/tests/test_no_hardcoded_ai_model.py`（新規） | 設計の K1 |
| 今ある試験 | 引数と担当の行を足す。確かめを弱めない |

触らないもの: 画面、`migrations/`、担当の行と選択肢、指示書、翻訳と秘書、`.github/`。

## 3. 作るものの決まり

- SQL は今の `_SELECT_ASSIGNMENT_SQL` を使う。新しい SQL を書かない。
- `read_line_extraction_model` は provider が `gemini` でない時に `AiProviderNotSupported` を上げる。文に provider の名前を入れる。
- 読むのは1つの仕事で1回。v102 は `run_v102_extraction` が `load_prompt_from_db` と同じ取引で読む。
- `model` は全て既定値の無いキーワード引数にする。`None` を許さない。既定の名前に戻る道を作らない。
- `before_send` に渡す `model`、実際の呼び出し、使用記録の3つに同じ値を渡す。
- Gemini を待つ間に取引を開いたままにしない。今の commit と `release_before_compute` の位置を保つ。
- `prompt_ab.py` は `run_ab` の初めに1回読む。計画だけを出す時（dry run）の動きは変えない。
- `AiAssignmentMissing` と `AiProviderNotSupported` は握りつぶさない。今の例外の道にそのまま流す。新しい失敗コードを足さない。
- K1 の試験の型は design.md と recon.md のもの。大文字と小文字、引用符の違いを見落とさない。除くのは、料金表の始まりと終わりの印の間と、`tenant.py` の印の付いた1行だけ。印が無くなるか増えたら不合格にする。

## 4. 守ること

- 続行してよい: 行番号のずれ、試験の置き場所、名前の付け方など、設計の意味が変わらないこと。違えた所は報告に書く。
- 止まって聞く: 設計と実物が食い違い、動きの意味が変わる時。§2 に無い製品のコードを触る必要が出た時は `NEEDS_DECISION:` で止まる。
- 本番・本番の DB・通知・PR 作成・マージに触らない。本物の鍵を使わず、Gemini を呼ばない。
- 今ある試験を消さない・弱めない。
- 見張りに止められたら、言い換えや別の道具で通さず `BLOCKED:` で止まる。

## 5. 手順

1. 起点は `origin/main`。`bash scripts/new-worktree.sh release/line-extraction-ai-ssot-impl` で場所を作る。
2. `origin/release/line-extraction-ai-ssot` をこの枝に取り込む（設計と実装を1つの PR に入れるため）。
3. `./scripts/dev/executor-preflight.sh` を流す。クラウドの通信の都合だけで1になる時は、報告に書いて続ける。
4. K1〜K4 の試験を先に書き、不合格になることを確かめてから直す。
5. 試験を流す。recon.md の「影響を受ける試験」の全部と、担当・使用記録・翻訳・秘書・運営の画面の今ある試験。DB の試験は使い捨ての PostgreSQL 16 で流す。失敗したら名前を全部出す。今の本線でも落ちる物は、本線で流した結果を並べる。
6. K1 の試験が効くことを見る。製品のコードに AI の名前を1行足すと不合格になり、戻すと合格することを、写しの中で確かめる。
7. commit して、この枝だけに `git push -u origin HEAD` で送る。強制の送信はしない。`git log --oneline -5` を報告に出す。

## 6. 受入条件

| 基準 | 検証方法 | 担当 |
|---|---|---|
| 設計の K1〜K4 | 設計の表のとおり。1つずつ試験の名前と結果を報告に書く | Sonnet |
| `_GEMINI_MODEL` と `DEFAULT_MODEL` が製品のコードに 0 件 | `git grep` の結果 | Sonnet |
| 今ある試験が全部合格 | 試験の結果。飛ばした数と理由も書く | Sonnet |
| 差分が §2 の範囲だけ | `git diff --stat` を読む | Opus |

## 7. 報告

- 受領確認: 最初に「カードを受領」と出す。
- 先頭の SHA、`git diff --stat` の生出力、試験ごとの合格・不合格・飛ばした数、設計と違えた所、未確認のことを全文で書く。
- 状態は `DONE` か `BLOCKED:` か `NEEDS_DECISION:` のどれか1つ。
- 最後の行は「報告おわり」。

END OF CARD
