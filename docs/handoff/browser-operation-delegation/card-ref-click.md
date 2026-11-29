# 実装カード: ボタンの名前で通す（ADR-1085 便B）

設計: `docs/handoff/browser-operation-delegation/design-ref-click.md`（§5 が決まりの正本）。枝: `release/chrome-ref-click-allow`。

## 触るファイル（これ以外は触らない）

- `docs/handoff/browser-operation-delegation/hooks/tiers.json` — `ref_allow` を足す（§5 の初版そのまま: `hosts`・`max_age_sec`=120・`max_entries`=400・`button_names`・`allow_tab_role`=true・`link_paths`・`deny_words`）。`load_tiers()` の形の検査（`chrome_common.py:33`〜）に `ref_allow` の検査を足す。形が違えば例外（今と同じく止める側）。
- `docs/handoff/browser-operation-delegation/hooks/chrome_common.py` — `State` に `set_refs(sid, tab_id, url_text, entries, now)`・`refs(sid, tab_id)`・`clear_refs(sid, tab_id or None)` を足す。`mark_unknown()` の中でも同じタブ（None ならセッション全体）の refs を捨てる。
- `docs/handoff/browser-operation-delegation/hooks/chrome_op_record.py` — `read_page`（単独）の返事を §5「覚え方」で読み、タブが確かめ済みで住所のホストが `ref_allow.hosts` にあるときだけ `set_refs`。jsonl には `{"type":"ref_map","session","tabId","ref_count"}` だけ。何があっても exit 0 は今のまま。
- `docs/handoff/browser-operation-delegation/hooks/chrome_op_guard.py` — `_decide()` の区分2の判定の前に、§5 の1〜6を見る `ref_allow_check(st, sid, tab_id, ti, tiers, now)` を足す。全部満たせば `tier=1, reason="ref_allow"`、`rec["ref_name"]` か `rec["ref_href"]` を残す。満たさなければ今の流れのまま（同意へ）。通した後も `affecting` の処理（`mark_unknown`）は今のまま走ること。
- `docs/handoff/browser-operation-delegation/hooks/test_ref_click.py`（新規・標準の unittest・一時の HOME で動く）
- `docs/handoff/browser-operation-delegation/README-hooks.md` — 便B の説明を5行以内で足す。

## 試験（全部通ること）

- T-B1 お知らせ（button・一覧）を ref で押す → pass/ref_allow
- T-B2 タブ（role tab・名前「解析の詳細」）→ pass
- T-B3 link href="/crm/leads" → pass。href="/crm/leads/1" → 同意へ
- T-B4 読み直しで覚えが新しい物に置き換わる
- T-B5 名前「削除」「統合」「保存」「送信」「登録」と「下書きを保存」→ 全部 同意へ（block no_consent）
- T-B6 coordinate だけ／ref＋coordinate／ref＋modifiers → 同意へ
- T-B7 覚えた後に navigate（ページに効く操作）→ 同意へ
- T-B8 別の tabId・別のセッション → 同意へ
- T-B9 121 秒後 → 同意へ
- T-B10 住所が localhost:5173 以外の外のホスト（例 example.com）で同じ名前 → 同意へ
- T-B11 同じ ref が2回出る返事 → 同意へ
- T-B12 名前に `"` や改行を含む行・`find` の返事・`browser_batch` の返事 → 覚えない
- T-B13 tiers.json の `ref_allow` が壊れている → 止める（exit 2）
- T-B14 記録の jsonl に名前の一覧が出ない（ref_map は数だけ）
- 今ある試験・取り付けの T16・T20（`po-apply-chrome-guard.sh` の中）が通るまま

## 調べて審査記録に書くこと

- `frontend/src/components/Tabs.tsx` を使う画面を全部数え、タブの名前がお客さんの入れた文になる所があるか（あれば `allow_tab_role` を false にして書く）。
- 「閉じる」（`common.close` 他）の押した時の動きに、サーバーへ書く呼び出しがあるか全部見る（あれば一覧から外して書く）。

## 止まる条件

想定と違う形・試験の失敗の理由が分からない・触るファイルの外が要る → `BLOCKED:` で止まる。
