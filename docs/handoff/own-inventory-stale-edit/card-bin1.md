# カード 便1 — 開いている間に在庫数が変わったら保存を止める

- 枝: `release/own-inventory-stale-edit`
- 設計: `docs/handoff/own-inventory-stale-edit/design.md`
- 目的: 在庫数を直す間に入った発送の減りが、保存で消えないようにする
- 状態: PO 実装承認済み（2026-12-24 チャット「1」「PRマージ、デプロイまで完走させてくれ」）
- 担当: クラウドの Sonnet（実装）。Opus は審査・PR 作成・マージ判断

読んだ節（docs/handoff/design-partner-card-ops/guards/）: 00-common.md・04-worktree.md・10-executor.md。
照合結果: 命令は cd で始める・1手順の命令は1つずつ流す・作業場所は公式の道具で作る・push は -u を付ける。どれもこのカードと依頼文に入れた。
「作業場所」は、依頼文の手順で作った場所のフルパスに置き換える。

## 1. 直してよいファイル（これ以外は触らない）

1. `backend/app/schemas/own_inventory.py`
2. `backend/app/routers/own_inventory.py`
3. `backend/tests/test_own_inventory_pg.py`
4. `backend/tests/test_api_error_reason_sync.py`
5. `frontend/src/lib/apiErrorReason.ts`
6. `frontend/src/locales/ja.json`
7. `frontend/src/locales/en.json`
8. `frontend/src/pages/inventory/OwnInventoryPage.tsx`
9. `frontend/src/pages/inventory/OwnInventoryPage.test.tsx`
10. `frontend/api-contract/openapi.json`（道具で作り直す。手で書かない）
11. `frontend/src/api/generated/schema.d.ts`（道具で作り直す。手で書かない。git の管理外なので commit には入らない）
12. `frontend/src/lib/apiErrorReason.test.ts`（理由コードの件数 42 を 43 にする1か所だけ）

## 2. 変更

### 2-1. サーバー

- `OwnInventoryUpdate` の `physical_qty` の次に `expected_physical_qty: int | None = Field(default=None, ge=0, le=INT_MAX, description="開いた時の在庫数（在庫数を直すときは必須）")` を足す。
- 今ある model_validator の null の確認の後に、`"physical_qty" in self.model_fields_set and self.expected_physical_qty is None` なら ValueError（文は「在庫数を直すときは expected_physical_qty が必要です」）を足す。
- ファイルの先頭の変更履歴に1行足す。
- `update_own_inventory` の `no_fields_to_update` の判定の後、引当済みとの比較の前に足す: `update_data` に `physical_qty` があり、`old_row["physical_qty"] != data.expected_physical_qty` なら 409、detail は `own_inventory_qty_changed`。上に「行を押さえた後に比べるので、比べてから書くまでに発送は入らない」という注記を1行書く。
- `_UPDATABLE` は変えない。

### 2-2. 画面

- `handleEditSubmit` の PATCH の中身に、在庫数を変えた時だけ `expected_physical_qty: Number(baseForm.physical_qty)` を足す。変えた項目が無い時に何も送らない動きは変えない。
- catch の中で、今の `setEditError` の後に `load()` を呼ぶ。引き出しは閉じない。

### 2-3. 理由コードと文

- `apiErrorReason.ts` の `own_inventory_reserved` の次の行に `own_inventory_qty_changed: "apiError.ownInventoryQtyChanged",` を足す。
- `test_api_error_reason_sync.py` の一覧の同じ位置に `"own_inventory_qty_changed",` を足す。
- `frontend/src/lib/apiErrorReason.test.ts` の件数の期待 `toBe(42)` を `toBe(43)` にする（コードを1つ足すため）。ほかは変えない。
- ja.json と en.json の `apiError.ownInventoryReserved` の次に、design.md §4 の文をそのまま足す。

## 3. 試験（今ある試験は消さない・弱めない）

今ある試験のうち在庫数を PATCH するものに、その時点の在庫数を `expected_physical_qty` として足す。`{"physical_qty": None}` の行はそのままで 422。期待する結果は変えない。「引当と編集を同時に流す」試験は、引当が在庫数を変えないので、今と同じ結果になる。

`test_own_inventory_pg.py` に足す。

- (a) 在庫10で作る→引当3→発送3→ `physical_qty 12・expected 10` で 409 `own_inventory_qty_changed`。在庫7・引当0のまま、own_inventory の update の監査は増えない。続けて `physical_qty 12・expected 7` で 200、在庫12。監査の new_data に `expected_physical_qty` が無い。
- (b) (a) と同じ発送の後、`unit_price` だけの PATCH が 200、在庫7のまま。
- (c) `physical_qty` だけ、`expected_physical_qty` が null、の2つが 422 で、在庫は変わらない。`expected_physical_qty` だけは 400。
- (d) 在庫5・引当2で、発送2と `physical_qty 8・expected 5` を asyncio.gather で同時に流す。結果は「204・409・在庫(3,0)」か「204・200・在庫(6,0)」のどちらか。
- (e) 在庫5・引当4の行に `physical_qty 3・expected 6` を送ると、引当の文ではなく 409 `own_inventory_qty_changed`。

`OwnInventoryPage.test.tsx`

- 在庫数と売り状態を変える今の試験の期待を `{ physical_qty: 12, status: "inactive", expected_physical_qty: 10 }` にする。
- (f) PATCH が 409 の時（`api.patch` に `ApiError` を投げさせる）、文が出る・引き出しと入力した 12 が残る・一覧の GET の回数が増える。もう一度押しても `expected_physical_qty: 10` を送る。
- 単価だけの試験の期待 `{ unit_price: null }` は変えない。

(a)(c)(d)(e)(f) は、直す前のコードで落ち、直した後に通ることを、両方流して記録する。(d) は直す前に落ちない順番があり得るので、その時は事実をそのまま書く。

## 4. 停止条件と禁止

- このカードに無い変更が要る・行の中身がカードと合わない時は、直さずに `NEEDS_DECISION:` で終える。
- 行番号のずれは記録して続ける。
- PR を作らない。マージしない。本番に接続しない。台帳（active-work.d）を commit しない。
- Bash に psql の語を書かない。commit 文は Write でファイルに書いて `git commit -F` で流す。git は1命令ずつ流す。
- 1つの発言は600文字以内にし、長い報告は番号付きに分ける。

## 5. 手順

手順1 §2 と §3 を作る。

手順2 型を作り直す
    cd 作業場所/backend && ENVIRONMENT=test python -m tools.export_openapi ../frontend/api-contract/openapi.json
    cd 作業場所/frontend && npm ci && npm run generate:api-types
    期待する出力: 差分は expected_physical_qty の分だけ。

手順3 使い捨ての PostgreSQL（localhost）で流す
    cd 作業場所/backend && python -m pytest tests/test_own_inventory.py tests/test_own_inventory_pg.py tests/test_api_error_reason_sync.py -q --no-cov
    期待する出力: exit 0、全部 passed、skipped 0（一部だけ流すので、全体のカバレッジの線は測らない。CI が全体で測る）。PostgreSQL を立てられない時は飛ばさず報告に書く。

手順4 画面側の検査
    cd 作業場所/frontend && npx tsc --noEmit
    cd 作業場所/frontend && npm run check:all
    cd 作業場所/frontend && npx vitest run src/pages/inventory src/lib
    期待する出力: どれも exit 0。

手順5 commit と push
    git add で §1 のファイルだけを足し、`git commit -F` で commit する（1行目 `fix: stop stale stock edits from erasing shipped quantity`、末尾 `Co-Authored-By: Claude Sonnet 5.6 <noreply@anthropic.com>`）。
    cd 作業場所 && git diff origin/main --numstat
    cd 作業場所 && git push -u origin release/own-inventory-stale-edit
    cd 作業場所 && git ls-remote origin release/own-inventory-stale-edit
    期待する出力: §1 のファイルと設計の docs だけ。push した番号が手元の commit と同じ。

## 6. 報告

- 受領確認: 最初に「カード 便1 を受領」と1行書く。
- 完了報告に手順2〜5 の結果の行と、直す前・直した後の試験の結果、(a)〜(f) と試験の名前の対応を書く。
- 止まった時は、手順の番号・最後のコマンド・止まった理由の原文を書く。
- 最後の行は `DONE`、`BLOCKED: 理由`、`NEEDS_DECISION: 内容` のどれか。

END OF CARD
