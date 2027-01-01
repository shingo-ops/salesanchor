# Opus 審査記録 — mobile-history-back（便1・案A）

**審査者**: Claude Opus 5（メインセッション）
**日付**: 2027-01-02
**対象**: `release/mobile-history-back`
**結果**: **APPROVE**（下記の指摘2件は反映済みを確認）

---

## 審査した範囲

| 見たもの | どう見たか |
|---|---|
| `frontend/src/hooks/useHistoryLayer.ts` | 全文を読んだ |
| `frontend/src/pages/inbox/useInboxState.ts` | 差分を全部読んだ |
| `frontend/src/hooks/useHistoryLayer.test.tsx` | 全文（試験の土台の作り方を含む） |
| `frontend/src/pages/inbox/useInboxState.historyBack.test.tsx` | 全文 |
| `frontend/tests-e2e/visual-language/inbox-history-back.spec.ts` | 全文 |
| 既存試験8本の差分 | 差分を読んだ（`react-router-dom` のモックに `useNavigationType` / `useLocation` を足す4行のみ。判定は弱めていない） |

---

## 実行した検査（出力の件数行を引用）

| 検査 | コマンド | 結果 |
|---|---|---|
| 新規の単体試験 | `npx vitest run --config vitest.unit.config.ts src/hooks/useHistoryLayer.test.tsx src/pages/inbox/useInboxState.historyBack.test.tsx` | `Test Files  2 passed (2)` / `Tests  11 passed (11)`（A6 追加後は historyBack 単体で `Tests  7 passed (7)`） |
| 受信箱の回帰 | `npx vitest run --config vitest.unit.config.ts src/pages/inbox` | `Test Files  25 passed (25)` / `Tests  175 passed (175)`。`Errors 2 errors` は**試験の失敗ではなく worker の起動タイムアウト**（`[vitest-pool]: Failed to start forks worker`）。走らなかった `InboxMessageThread.savedTranslation.test.tsx` を単独で再実行し `Tests  35 passed (35)` を確認 |
| 型検査 | `npx tsc --noEmit` | exit 0（エラー0） |
| lint | `npm run lint` | `0 errors, 61 warnings`（警告は既存分。本PRが触るファイルだけに絞った `npx eslint <対象5本>` は**警告0**） |
| 画面検査 | Playwright | **この端末では実行不可**（環境の制約）。spec は書いたが**未実行**。CI の `vl-mobile-390` で初めて走る |

---

## 指摘と対応

### 指摘1（反映済み）: hook の戻り値が毎描画で新しいオブジェクトになっていた

`useHistoryLayer` が `return { open, close };` を返していたため、`useInboxState` の `selectLead`（依存配列に `historyLayer` を持つ）が毎描画で作り直され、

- 受信箱の一覧に `selectLead` を渡す子要素の memo 化が効かなくなる
- PC の先頭会話の自動選択の `useEffect` が毎描画で走る（無限ループにはならないが、「PC の挙動を変えない」という本便の約束に反する）

→ `return useMemo(() => ({ open, close }), [open, close]);` に修正済みであることを現物で確認。

### 指摘2（反映済み）: 外部の失敗事例から分かった4つの地雷を実装前に伝えた

1. `ScrollRestoration` を足さない（iOS のスワイプ戻しプレビューが白くなる。nuxt/nuxt#27282 が約2年8か月未解決）→ 足していないことを grep で確認（0 件）。
2. POP の処理で履歴を触らない（Chromium の History Manipulation Intervention）→ `onHistoryPop` は state を変えるだけで `navigate` も `setSearchParams` も呼んでいない。
3. URL 書き込みの回数を増やさない（Safari の 30秒100回制限）→ 開く1回＝履歴1つ。同じ `lead_id` では書かない実装を試験3で固定。
4. 戻るの試験はブラウザの戻る経路で行う（介入は `history.back()` には効かないため「←」では再現しない）→ `useHistoryLayer.test.tsx` は実物の `<MemoryRouter>` の上で別インスタンスの `navigate(-1)` から戻しており、モックではなく本物の履歴で検証している。**ここは良い作りだと評価する**。

### 審査者が自分で足したもの

- 受け入れ基準 **A8**（戻ると下部タブバーが出る）の検査が画面検査に無かったため追加（`.mobile-tabbar` の表示/非表示）。
- 受け入れ基準 **A6**（払って戻っても下書きが消えない）の単体試験が無かったため追加（試験7）。追加時に日本語リテラルで lint 警告が出たため英字に置換し、警告0を確認。

---

## 受け入れ基準の達成状況

| 基準 | 押さえ方 | 状態 |
|---|---|---|
| A1 ブラウザの戻るで一覧に戻る | 画面検査 | spec 作成済み・**CI で初走行** |
| A2 Android のシステム戻るで一覧に戻る | 実機 | **本番反映後に実施**（前後2枚を証拠にする） |
| A3 「←」で戻っても履歴が増えない | 単体試験4（useHistoryLayer） | ✅ 緑 |
| A4 直リンクの「←」は replace で閉じる | 単体試験6（useInboxState） | ✅ 緑 |
| A5 同じ会話を連続で開いても増えない | 単体試験3 | ✅ 緑 |
| A6 下書きが消えない | 単体試験7 | ✅ 緑 |
| A7 PC・タブレットが完全同一 | 単体試験2・5 ＋ 既存175本 | ✅ 緑 |
| A8 下部タブバーが戻る | 画面検査（審査で追加） | spec 作成済み・**CI で初走行** |
| A9 スクロール復元を足していない | grep 0 件 | ✅ 確認済み |
| A10 可視の「←」が残っている | 画面検査の `.inbox-back-to-list` 検証 | spec 作成済み |

---

## 残っているリスク（正直な申告）

1. **画面検査がこの端末で走っていない。** CI で初めて走るため、セレクタ（`.inbox-left-panel` / `.inbox-center` / `.mobile-tabbar`）の取り違えで赤になる可能性がある。赤が出たら「本当の失敗か、検査の前提の不成立か」を件数行で切り分ける。
2. **実機での前後比較が未実施。** 本番反映後でなければ測れない。コード上の原因（`replace: true` で履歴を積んでいないこと）は確定しているので設計判断には影響しない。
3. **スクロール位置は復元しない。** 一覧に戻ったとき先頭に戻る可能性がある。地雷を避けるため意図的に見送った。PO が気になると言った場合は、iOS 実機検証つきの別便で扱う。
