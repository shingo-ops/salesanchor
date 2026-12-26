# 独立審査の記録（Opus・2026-12-26）

対象: `release/inbox-dialog-scroll-lock`（起点 `cdda730c6`）。判定 **REQUEST_CHANGES** → 下記のとおり対応。

審査側が機械で測った事実（こちらでも再現済み）:

- `npx vitest run --config vitest.unit.config.ts src/pages/inbox/` → 22 files / 159 tests 緑
- `npx tsc --noEmit` 0件 / `npx eslint`（変更4ファイル）0件
- 変異試験: 2つのフック呼び出しを外すと**新しい4本だけ**が赤（`expected '' to be 'hidden'`）、既存は緑

| # | 指摘 | 受理・不受理 | 直し |
|---|---|---|---|
| 1 | 連絡先カルテは製品コードから開けない（`setShowProfileModal(true)` が製品側に0件。入口は `efbac8aa9` で削除済み）。PO に実機確認を頼むと、実際に開くのはカルテパネルなので**偽の合格**になる | **受理** | recon §9 に実測を記録。受け入れ基準から連絡先カルテの実機確認を外し、代わりに「カルテが無い間はロックしない」を機械の守り手に。死んだ画面の扱い（消す／入口を戻す／そのまま）は §5 G7 として PO 判断に出す |
| 2 | ロックの条件が描画の条件と一致していない（`leadDetail` が抜けている）。入口が戻ると、何も出ていないのに body が hidden になる（スマホには Escape が無い） | **受理** | `useBodyScrollLock(showKartePanel \|\| (showProfileModal && leadDetail !== null))` に変更。`leadDetail` の宣言より後ろへ呼び出しを移した（どちらも無条件呼び出しなのでフックの順序は壊れない）。守り手も1本追加 |
| 3 | recon の「受信箱の単体テストは14ファイル」は誤り＝21ファイル（`.test.ts` 7件の数え落とし） | **受理** | recon §6 と design §4 を21ファイル（`.tsx` 14・`.ts` 7）に訂正。数え方のコマンドも併記 |
| 4 | ライトボックスのテストだけ、開く前の確認が1行足りない（他2本と形が揃っていない） | **受理** | `expect(document.body.style.overflow).toBe("")` を足して3本の形を揃えた |

審査が「指摘しない根拠」として挙げ、こちらも現物で確認した点:

- `touch-action` を暗幕に書かない判断（§2-4）は DOM の形と一致（4つとも暗幕がダイアログの親）
- `overscroll-behavior` の置き場所3つは過不足なし（`.send-guard-dialog` と ライトボックスはスクロールしない。
  `.inbox-right-panel` / `.inbox-messages` / `.inbox-conversation-list` は既に `contain` 済み）
- 参照カウントの整合に穴なし（別 effect・同一モジュールカウンタ。開いたままアンマウントしても cleanup で解放）
- `.right-panel-tab-content` への追加はカルテパネル側に退行を起こさない
  （連鎖先の `.inbox-right-panel` はそもそもスクロールせず、かつ既に `contain`）
- 取りこぼした全画面ダイアログは無い（他は Modal / ConfirmModal / Sheet 経由＝前便で固定済み）
- ADR-122 / ADR-144 / ADR-067 と矛盾しない

## 2-1 の守り手について（記録）

連絡先カルテが**実際に開く**経路の守り手は、入口が戻るまで置けない。
本便が置いたのは次の2つで、これが現時点で置ける最大である。

- カルテパネルの開閉でロックが効く（本便が触った呼び出しそのものを通す）
- 連絡先カルテの旗が立っていても `leadDetail` が無ければロックしない（条件が描画と揃っていることの守り手）

## 審査のあとに自分で見つけた1件（記録）

`npx tsc --noEmit` を流したところ、本便で足したライトボックスのテストの `messagesData` が
`MessagesResponse` の必須項目（`lead` / `messaging_window`）を欠いていて**型検査だけが赤**だった
（`InboxMessageThread.outboundConfirm.test.tsx:138` TS2739）。単体テストは実行時に通ってしまうため
気づけない種類の誤り（`npm run check:all` に型検査は含まれない）。両項目を足して0件にした。

※ `npx tsc --noEmit` の前に `npm run generate:api-types` が要る
（`src/api/generated/schema` が無いと、無関係な super-admin 配下で5件の赤が出る）。
