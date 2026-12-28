# 実装カード: 「設定済み／未設定」と欄の説明を、今の解析に合わせる

- 親: `docs/handoff/supplier-rule-usage/design.md`（正）
- 状態: PO 実装承認済み（2026-12-29）。担当はクラウドの Sonnet。PR・審査・マージ・本番は Opus が行う。
- 読む節: docs/handoff/design-partner-card-ops/guards/00-common.md・guards/03-file.md・guards/04-worktree.md・guards/10-executor.md。
- 最初に「受領確認: 設定の働きの一覧」と報告する。

## 触るファイル

- `backend/app/services/supplier_rule_usage.py`（新規）
- `backend/app/routers/super_admin_suppliers.py`
- `backend/app/schemas/central_masters.py`
- `backend/tests/test_supplier_rule_usage.py`（新規）
- `backend/tests/test_supplier_extraction_overview_pg.py`
- `backend/tests/test_super_admin_supplier_extraction_rules.py`
- `frontend/api-contract/openapi.json`（道具で作り直すだけ）
- `frontend/src/pages/super-admin/SupplierExtractionRulesPage.tsx`
- `frontend/src/pages/super-admin/SupplierExtractionRulesPage.test.tsx`（新規）
- `frontend/src/locales/ja.json`・`frontend/src/locales/en.json`

これ以外は触らない。解析のコード（`line_analysis_v102_svc.py`・`gemini_raw_copy_*.py`・`extraction_judgement_svc.py`・`tcg_extraction.py`）は読むだけ。

## やること

### 1. 一覧の正本 `supplier_rule_usage.py`

```python
"""仕入元の抽出ルールが、今の本番の解析（v102）でどう働くかの一覧。定義はここだけ。

画面の「設定済み／未設定」と欄の説明は、この一覧から作る。解析とのずれは tests/test_supplier_rule_usage.py が止める。
解析の版（LINE_ANALYSIS_ENGINE）を v102 から変えるときは、この一覧も直す。API からは版が見えない。
設計: docs/handoff/supplier-rule-usage/design.md
"""
from __future__ import annotations

from collections.abc import Collection, Mapping
from typing import Literal

from app.services.extraction_judgement_svc import order_from_pattern

# prompt = AI への指示に入る / check = AI には渡さず、価格と数量の点検にだけ使う / unused = 使わない
RuleUsage = Literal["prompt", "check", "unused"]

ORDER_PATTERN_FIELD = "extraction_order_pattern"

# public.suppliers の列
FIELD_USAGE: dict[str, RuleUsage] = {
    "extraction_layout_rules": "prompt",
    "extraction_hard_cases": "prompt",
    ORDER_PATTERN_FIELD: "check",
    "extraction_price_format": "unused",
    "extraction_qty_format": "unused",
    "extraction_default_unit": "unused",
    "extraction_notes": "unused",
    "extraction_state_format": "unused",
    "extraction_example_text": "unused",
    "extraction_ship_format": "unused",
}

# public.knowledge_rules.category（仕入元とのリンク）
LINK_CATEGORY_USAGE: dict[str, RuleUsage] = {
    "block_delimiter": "prompt",
    "status_keyword": "unused",
}

RULE_USAGE: dict[str, RuleUsage] = {**FIELD_USAGE, **LINK_CATEGORY_USAGE}
PROMPT_FIELDS = tuple(f for f, usage in FIELD_USAGE.items() if usage == "prompt")
PROMPT_LINK_CATEGORIES = tuple(c for c, usage in LINK_CATEGORY_USAGE.items() if usage == "prompt")


def has_effective_rules(fields: Mapping[str, object], active_link_categories: Collection[str]) -> bool:
    """今の解析で働く設定が1つでもあれば True。空文字は無しと数える（解析側の判定と同じ）。"""
    return (
        any(fields.get(f) for f in PROMPT_FIELDS)
        or any(c in active_link_categories for c in PROMPT_LINK_CATEGORIES)
        or order_from_pattern(fields.get(ORDER_PATTERN_FIELD)) is not None
    )
```

`check` の欄は並びだけ。試験でこれを確かめる（下の4）。

### 2. ルーター

- `_EXTRACTION_RULE_COLS` は `", ".join(FIELD_USAGE)`、`_EXTRACTION_RULE_UPDATABLE` は `frozenset(FIELD_USAGE)` にする。2重の一覧を無くす。
- `list_supplier_extraction_overview`: `has_extraction_rules` の式を消す。代わりに次を選ぶ。列名は `PROMPT_FIELDS`・`ORDER_PATTERN_FIELD` から組み立て、長い本文は運ばない。

```sql
(NULLIF(s.extraction_layout_rules, '') IS NOT NULL) AS extraction_layout_rules,  -- PROMPT_FIELDS の列ごとに1つ（組み立てた後の形）
(NULLIF(s.extraction_hard_cases, '') IS NOT NULL) AS extraction_hard_cases,
s.extraction_order_pattern,
COALESCE((
    SELECT array_agg(DISTINCT kr.category::text)
    FROM public.supplier_knowledge_links skl
    JOIN public.knowledge_rules kr ON kr.id = skl.knowledge_rule_id
    WHERE skl.supplier_id = s.id AND skl.is_active = TRUE AND kr.is_active = TRUE
), ARRAY[]::text[]) AS active_link_categories,
```

返す所は `has_extraction_rules=has_effective_rules(row, row["active_link_categories"])`。件数・並び順・絞り込みは変えない。docstring に「今の解析で働く設定があるか」と書く。
- 詳細の GET と PATCH の応答に `rule_usage=RULE_USAGE` を足す。

### 3. スキーマ

- `SupplierExtractionRulesResponse` に `rule_usage: dict[str, Literal["prompt", "check", "unused"]] = Field(default_factory=dict)  # 設定ごとの働き。正本は app/services/supplier_rule_usage.py`。`RuleUsage` をサービスから import できるなら（循環しないなら）それを使い、値を書き写さない。
- 405・406行目の「新しい仕組み専用（本番 v7 は読まない）」の注記を消す。

### 4. 試験

`test_supplier_rule_usage.py`（DB なし。値は架空）:

- 本物の指示文を組む: 10欄に欄ごとに違う目印の文字、リンク2種に違う目印を入れ、`without_legacy_supplier_fields`・`effective_new_system_rules`・`build_prompt_v8` を `_call_gemini`（`line_analysis_v102_svc.py`）と同じ渡し方で呼ぶ。指示文に目印があるのは、`RULE_USAGE` が `prompt` のものと**ちょうど同じ**であること。
- `check` の欄は `extraction_order_pattern` だけ。解析が `order_from_pattern` に渡す欄と同じ名前であること（`inspect.getsource(line_analysis_v102_svc)` に `order_from_pattern((ctx.supplier_context or {}).get("extraction_order_pattern"))` があるかで見る）。
- `FIELD_USAGE` の名前が `SupplierExtractionRulesUpdate.model_fields` と同じ集合であること。
- `has_effective_rules`: 全部空→False／使わない欄だけ→False／空文字→False／新しい欄→True／区切り記号→True／ステータス判定だけ→False／並びに両方→True／価格だけ→False／こわれた並び→False。

`test_supplier_extraction_overview_pg.py`: 試験の土台に `knowledge_rules` と `supplier_knowledge_links` が無く、新しい問い合わせは今ある試験でも落ちる。このファイルに autouse の fixture を1つ足し、`058_create_knowledge_rules.sql`・`20260924_050000_create_supplier_knowledge_links.sql` の順に本番の定義をそのまま流す（見本: `backend/tests/test_reextract_v6_with_v102_pg.py:47`）。`CREATE TABLE` を試験に書き写さない。

同じファイルに足す（今ある試験の中身は変えない）: 仕入元ごとに `has_extraction_rules` を確かめる。何も無い→False／使わない欄だけ→False／新しい欄が空文字→False／新しい欄あり→True／有効な区切り記号→True／リンクが無効→False／記号が無効→False／ステータス判定だけ→False／並びに両方→True。

`test_super_admin_supplier_extraction_rules.py` に足す: GET と PATCH の応答の `rule_usage` が `RULE_USAGE` と同じ。

### 5. API の形

`backend` で `ENVIRONMENT=test python -m tools.export_openapi ../frontend/api-contract/openapi.json`。差は `SupplierExtractionRulesResponse` と、この API の説明だけ。

### 6. 画面

- 手書きの `interface SupplierExtractionDetail` を消し、`type SupplierExtractionDetail = components["schemas"]["SupplierExtractionRulesResponse"];` にする。
- 説明を作る関数を1つ置く。画面に「どの欄が使われるか」の一覧を作らない。

```ts
const usageHelper = (ruleKey: string, baseHelper?: string): string | undefined => {
  const usage = detail?.rule_usage?.[ruleKey];
  const parts = [usage ? t(`supplierExtractionRules.usage.${usage}`) : "", baseHelper ?? ""].filter(Boolean);
  return parts.length > 0 ? parts.join(" ") : undefined;
};
```

- 5つの `Textarea` と、詳細設定の `TextField` 4つの `helperText` に使う（今ある説明は `baseHelper` に渡す）。
- Knowledge ルールの説明の行は `usageHelper(category, t(...))` にする。
- フォーマットビルダーの見出しの下に、Knowledge ルールの説明と同じ書き方（`var(--font-xs)`・`var(--text-secondary)`・`var(--space-2)`）で `usageHelper("extraction_order_pattern")` を1行出す。
- 詳細設定の「価格と数量の並び」の `Select` には説明を付けない（保存に使われない別件の欄）。
- 色・大きさの直値、新しい部品、新しい CSS は足さない。

### 7. 文言（ja / en 同じキー）

| キー | ja | en |
|---|---|---|
| `usage.prompt` | 今の解析で、AIへの指示として使われます。 | Used as instructions for the AI in the current analysis. |
| `usage.check` | AIには渡りません。読み取った価格と数量が原文と食い違っていないかの点検に使われます。価格と数量の両方を入れたときだけ働きます。 | Not sent to the AI. Used to check that the extracted price and quantity match the original text. Works only when both price and quantity are included. |
| `usage.unused` | 今の解析では使われません。 | Not used in the current analysis. |
| `layoutRules` | 書き方の当てはめ | Layout rules |
| `layoutRulesHelper` | 指示書の手順番号を指して、この仕入元での判断を書きます。 | Describe how each instruction step applies to this supplier. |
| `hardCases` | 間違えやすい形 | Hard cases |
| `hardCasesHelper` | 実際に誤りが出た形の原文例と出力例を書きます。 | Original text and expected output for cases that were actually misread. |

### 8. 画面の試験

同じフォルダの `ViewerTemplatesPage.test.tsx` などの書き方に合わせ、API を差し替えて詳細を開く。

- `rule_usage` の3つの値で、それぞれの説明が出る。
- 同じ欄の値を `prompt` から `unused` に変えると、説明が変わる。
- 一覧の `has_extraction_rules` の true / false で「設定済み」「未設定」が出る。

## 確かめること（出力を全部報告に貼る）

独立したものは同時に流してよい。

1. `ruff check` を変えた Python のファイル全部に流して緑。
2. `python -m pytest tests/test_supplier_rule_usage.py tests/test_super_admin_supplier_extraction_rules.py tests/test_supplier_extraction_overview_pg.py tests/test_line_analysis_v102_svc.py -q`。PostgreSQL の試験は手元では skip でよい（CI で動く）。
3. 一覧の `extraction_notes` を一時的に `prompt` にすると試験が赤、戻すと緑。`extraction_hard_cases` を `unused` にしても赤、戻すと緑。
4. `frontend` で `npm ci`・`npm run generate:api-types` の後、`npx tsc --noEmit`・`npm run check:all`・新しい画面の試験が緑。
5. `git grep -nE '新しい仕組み専用|本番の解析には使われません|new pipeline only|Not used by the current production' -- frontend/src` が0件。
6. `git diff --stat origin/main` が「触るファイル」と、`docs/handoff/supplier-rule-usage/`・`docs/specs/line-analysis-tuning/README.md`・台帳だけ。

## 想定される分岐

- `knowledge_rules`・`supplier_knowledge_links` の必須の列が足りず試験の行が入らない: `migrations/` の表の定義を見て足す。決められない時は止める。
- 指示文の試験で一覧と違う結果が出る: 一覧も解析も直さず `NEEDS_DECISION:` で止めて、違った名前を報告する。
- `openapi.json` に関係ない差が出る: 入れずに止めて報告する。
- サービスの import が循環する: スキーマ側は `Literal` を書き、値が `RuleUsage` と同じことを試験で確かめる。

## 提出

commit の文は `fix: 抽出ルール設定の設定済み表示と説明を今の解析に合わせる`。末尾に `Co-Authored-By: Claude Sonnet 5.6 <noreply@anthropic.com>`。枝 `release/supplier-rule-usage` を GitHub へ送って終わる。PR は作らない。
停止した時は、最後の行に `BLOCKED:` か `NEEDS_DECISION:` と理由を書いて報告する。終わった時は `DONE` と書く。

END OF CARD
