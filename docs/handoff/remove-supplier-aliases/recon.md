# 現在地: 使われていない「仕入元個別ルール」

調べた日: 2027-01-01。根拠は origin/main の写しと、本番 DB の読み取り専用の鍵。

## 1. 分かったこと

| 事実 | 根拠 |
|---|---|
| 登録欄は管理画面にある | `frontend/src/pages/super-admin/KnowledgeAliasesTab.tsx`（表示は `frontend/src/pages/super-admin/AnalysisRulesPage.tsx:178`） |
| 登録の API がある | 変更前（0a16e5b04）の backend/app/routers/super_admin_aliases.py。便1で削除した（`backend/app/main.py:119`・`backend/app/main.py:620`） |
| 本番の登録は0件 | `public.supplier_aliases` の件数を数えた。過去に登録があったかは未確認 |
| 今の LINE の解析は、この表を読まない | `backend/app` の参照は、上の API のほかに次の2つだけ |
| 読む所1: 古い在庫検索 | `backend/app/services/inventory_search.py` の `m_alias`。呼ぶ画面は0（部品 `frontend/src/components/InventorySearchBar.tsx` は、どの画面にも置かれていない） |
| 読む所2: 発注書の PDF とメール | `backend/app/services/po_renderer.py`。発注書の画面は0。API だけが残る |
| 表を外から参照する外部キーは0。依存する見せ物は `ai_ro`・`ai_cloud` だけ | 本番の `pg_catalog` |
| 権限 `central.aliases.edit` を確かめる処理は0 | `migrations/065_seed_central_admin_permissions.sql:16` の登録だけ |

## 2. 使われなくなった順

1. 2026-10-02: Discord の在庫の解析を消した（`d010d6700`）。
2. 2026-10-11: 発注書の画面を消した（`7a2f39c20`）。
3. 2026-11-19・20: 請求書と見積の古い検索欄を外した（`7ba5f9e9d`・`4a2adda0d`）。

どの設計書にも、呼び名の登録欄が使われなくなることは書かれていない。

## 3. 今の役割の置き場

| したいこと | 今の置き場 |
|---|---|
| 仕入元ごとの読み方を決める | LINE解析の「仕入元別ルール」（画面の題は「仕入元別 抽出ルール設定」） |
| 商品の別の呼び名を登録する | 商品マスタの「検索キーワード」（表 `product_search_keywords`） |

## 4. 関係する決定記録

- ADR-085「非破壊方針」は、この表・API・画面を消さないと決めている。理由は「プロンプト未登録の仕入先は、従来の rule_v1 と別名で動く必要があるため」。rule_v1 は 2026-10-02 に消えたので、理由が無くなった。
- ADR-136・ADR-1003: 表を消す変更は PO 本人の「GO #番号」が要る。
- ADR-027: 画面の文言は `t()` を通し、日英を同じキーにする。
- ADR-144: 画面の部品は金型を使う。

## 5. 再発を見つける方法の試し

画面の入口（`frontend/index.html`・`frontend/viewer/index.html`）から import をたどり、届くファイルに書かれた API の道を集めた。API の一覧（`frontend/api-contract/openapi.json`）と比べ、過去の変更の前後で「新しく呼ばれなくなった API」を数えた。

| 変更 | 新しく呼ばれなくなった API |
|---|---|
| 発注書の画面を消した | 4本。発注書の一覧とメール送信を含む |
| 見積の古い検索欄を外した | 1本。古い在庫検索 |

- 発注書と検索の2つの使い道が無くなった時点を、どちらも見つけられた。
- 今の一覧では、API の道619本のうち207本が「呼ぶ所が見つからない」になる。この中には、道を組み立てて呼ぶログインなどの誤検出と、画面でない相手（外部の通知・スマホアプリ）が混ざる。

## 6. 未確認

- 見せ物 `ai_cloud` の分類表に、消えた表の行が残った時の動き。便2で試験する。
