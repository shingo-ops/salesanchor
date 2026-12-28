# Phase 3 設計 — 在庫の解析に使う AI の名前を、担当表の1か所にする

**対象ADR**: ADR-1058
**recon**: docs/handoff/line-extraction-ai-ssot/recon.md
**日付**: 2026-12-29
**担当**: Planner

状態: PO 承認済み（2026-12-29「1,」。作って本番への反映と確認まで進める案）。自己審査済み（最後の節）。実装と試験は同じ PR に入れた。本番反映と K6・K7 はこれから。

## 1. 目的と範囲

- 目的: 解析が使う AI の名前を担当表（`public.ai_job_assignments`）だけに置く。プログラムの中の写しを無くす。
- 使う AI は変えない（gemini-3.1-flash-lite のまま）。
- 対象: 解析の本体、旧エンジン、比べ試験の道具、使わない既定値、再発を止める試験。
- 対象外: 画面、DB の表と行、解析の指示書、AI の選択肢の追加、翻訳と秘書、失敗の使用記録（段1b-1）。

## 2. 変更前と変更後

| | 変更前 | 変更後 |
|---|---|---|
| 解析の AI の名前 | 担当表とプログラムの2か所 | 担当表の1か所 |
| 担当表の行だけを変えた時 | 解析は変わらない | 次の解析から変わる |
| 画面と解析の結果 | — | 変わらない |

## 3. 読み方

backend/app/services/ai_assignment.py に2つ足す。SQL は今の `_SELECT_ASSIGNMENT_SQL` を使い、増やさない。

- `get_ai_assignment_sync(session, job_key) -> AiAssignment`: 行が無ければ `AiAssignmentMissing`。
- `read_line_extraction_model(session) -> str`: 上を `line_extraction` で呼ぶ。provider が `gemini` でなければ `AiProviderNotSupported`（新しい例外）。名前だけを返す。

決まり:

- 読むのは1つの仕事の初めに1回。値は引数で下へ渡し、途中で読み直さない。
- 既定値に逃げない。行が無ければ、その仕事は AI を呼ばずに止まる。pending のまま残り、行が戻れば今の回収が流し直す（recon §5）。
- 外部を呼ぶ間に DB の取引を開いたままにしない（今の作りのまま）。

## 4. 配線

| ファイル | 直し |
|---|---|
| backend/app/services/line_analysis_v102_svc.py | `run_v102_extraction` が指示書を読む所で1回読む。`_call_gemini` と `_record_usage` に `model` を必須で渡す |
| backend/app/services/gemini_raw_copy_v8.py | `call_gemini_raw_copy_v8` に必須の `model`。DB は読まない |
| backend/app/tasks/tcg_extraction.py | 旧エンジンの道だけ、`extract_message` の前で1回読んで渡す |
| backend/app/services/gemini_extraction_svc.py | `_GEMINI_MODEL` を消す。`extract_message`・`call_gemini_extraction`・`call_gemini_raw_copy` に必須の `model` |
| backend/app/services/tcg_work_comparison_svc.py | `call_work_model` に必須の `model` |
| backend/app/tools/prompt_ab.py | `run_ab` の初めに1回読み、呼び出しと使用記録に渡す |
| backend/app/services/llm_budget.py | `DEFAULT_MODEL` を消す。`calculate_cost`・`record_cost` の `model` を必須に。料金表の前後に印のコメント |
| backend/app/services/ai_assignment.py | 上の2つ。冒頭と `SWITCHABLE_JOB_KEYS` の説明を今の事実に直す |

backend/app/services/tenant.py には、再発防止の試験で除く印のコメントだけを足す。migration は無い。DB の行も変えない。

## 5. 既存設計と変える点

1. **「変える」の止めは残す。** 既存設計は `SWITCHABLE_JOB_KEYS` と 409 を消すとしていた。消すと、担当の行が無い会社の翻訳を月額の ChatGPT に変えられる。これは PO の決定（2026-12-25）に反する。解析は選択肢が1つなので、ボタンを出しても意味が無い。
2. **再発を止める試験で除く所は2つ。** 既存設計は料金表だけとしていた。訳文の列の既定値（backend/app/services/tenant.py:2051）も除く。過去の行を書いた AI の記録用の列で、使う AI を決めない。
3. **一覧の照合の試験は足さない。** もうある（recon §8）。

## 比べて選ばなかった案

| 案 | 選ばない理由 |
|---|---|
| 今のまま、2つの値が同じかだけを試験で見る | 置き場所が2つのまま残る |
| 呼び出しの直前に毎回読む | 途中で担当が変わると、試行の記録・呼び出し・使用記録がずれる |
| 行が無ければ今の名前に戻す | プログラムに写しが残る。異常にも気づけない |

## 外部・過去事例の参照と我々への応用

- 外部事例: 該当なし。理由: 社内の承認済み設計（ADR-1058）の残りを行うだけで、新しい方式を選ばない。
- 過去事例: 秘書と翻訳は同じ関数で担当表から読み、本番で動いている（backend/app/routers/assistant.py:271、backend/app/services/message_translator.py:830）。同じ形を解析に当てる。

## 受け入れ基準

| 基準 | 検証方法 |
|---|---|
| K1 プログラムの中の AI の名前が 0 件（除くのは §5 の2か所だけ） | 新しい試験 backend/tests/test_no_hardcoded_ai_model.py。わざと1行足すと赤になることも試す |
| K2 1つの解析で、試行の記録・実際の呼び出し・使用記録の3つの名前が同じ | 本物の PostgreSQL の試験。担当を別の名前にし、3つともその名前になることを見る |
| K3 解析の途中で担当を変えても、その解析の3つは最初の名前のまま | 同じ試験で、呼び出し中に担当を変える |
| K4 担当の行が無い時と、provider が gemini でない時は、AI を 0 回しか呼ばず pending のまま残る | 本物の PostgreSQL の試験。行を戻すと次の1回で done になることも見る |
| K5 今ある試験が全て通る | CI の必須チェックが全て緑 |
| K6 本番: 反映後の最初の 20 件で、使用記録と試行の名前が全て gemini-3.1-flash-lite | 本番の読み取り。20 件たまるまで見る |
| K7 本番: 反映後 24 時間、試行の completed と使用記録 ok の件数が同じ。AI を呼ぶ前に止まった仕事が 0 件 | 本番の読み取り。recon §7 の表と並べる |

## 技術 How・KPI

- 進み具合の数: プログラムの中の名前 2 か所 → 0 か所。

## 弊害・トレードオフ

| 弊害 | 手当て |
|---|---|
| 担当の行が無いと解析が止まる | 行を消す画面も処理も無い。止まっても投稿は残り、行が戻れば流し直る |
| 解析のたびに DB を1回多く読む | 番号で引く1行だけ。指示書を読むのと同じ取引で読む |
| `model` の渡し忘れ | 必須の引数なので、渡さなければ試験で落ちる |
| 反映の途中で前の版と新しい版が並ぶ | 両方が同じ名前を使うので結果は同じ |

戻し方: 前の版に戻す。DB は変えないので、ほかに戻す物は無い。

## 計画票

| 順 | 中身 | 止まる条件 |
|---|---|---|
| 1（済 2026-12-29） | PO の承認 | 承認が無ければ始めない |
| 2 | 実装カードを作り、カードの検査を通す | 検査が赤 |
| 3 | 実装と試験（クラウドの Sonnet、1つの PR） | 設計に無い直しが要る |
| 4 | 審査と CI | 赤が1つでもある |
| 5 | 本番反映。翻訳か解析の記録に触るほかの反映と同じ日にしない | 同じ日にほかの反映がある |
| 6 | K6・K7 を数える | 名前が違う、または件数が合わない → 前の版に戻す |

## 継続

- 解析の AI を増やす時は ADR-1058 のとおり、先に正答率を測り、migration で選択肢を足す。
- 全社の翻訳を画面で変えられるようにするなら、月額の ChatGPT を選べない守りを先に設計する。

## 維持の仕組み

- 守り手: backend/tests/test_no_hardcoded_ai_model.py
- 守り手: backend/tests/test_line_analysis_v102_pg.py

## 自己審査（Architect・2026-12-29。同じ AI による審査で、第二者の審査ではない）

判定: **APPROVE**

- 名前の置き場所と読み手は全件を grep で数え、行番号を付けた（recon §2・§3）。
- 書き込みの道は増えない。読み取りだけなので、表の CHECK と UNIQUE に新しく当たる所は無い。
- `error_code` と画面の失敗コードは変えない（recon §5）。
- 旧エンジンと道具も対象に入れた。残すと写しが消えない。
- 既存設計と違う点は §5 の3つ。1 は PO に伝える。
- 未解決: 無し。
