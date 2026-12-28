# 独立審査の記録（Opus・2026-12-28）

対象: `release/inbox-dialogs-to-modal`（起点 `6a11e6181`）。
審査した commit: `6d9bbff0c`（本体）→ 指摘を受けて `18462ea44` を追加 → 記録の訂正 `149b7aeb5`。
判定 **REQUEST_CHANGES（1件）** → 対応済み。

## こちらで機械で測った事実（報告を鵜呑みにせず再実行した）

- 受信箱配下の単体テスト: `Test Files 23 passed (25) / Tests 166 passed (166)`。
  落ちていない2ファイルは `frontend/src/pages/inbox/InboxHeaderMenu.stories.tsx` / `frontend/src/pages/inbox/InboxPage.stories.tsx` で、
  `Error: browserType.launch: Executable doesn't exist`＝この端末（ARM64）に Playwright の
  chromium が無いという環境の制約。差分はこの2ファイルに触れていない（CI 側で流れる）
- `npx tsc --noEmit` exit 0（0件）
- `git diff 6a11e6181..HEAD -- frontend/src/locales/` が **0行**＝文言は1文字も変わっていない
- **変異試験（こちらで実施）**: `dismissOnOverlay={false}` を `{true}` に変えると、
  暗幕の守り手が**2本とも赤**（`does not call onClose when the overlay is clicked` /
  `does not close the send guard confirmation when the overlay is clicked`）。
  戻すと11本とも緑＝この2本は本物の見張りで、飾りではない

## 指摘と対応

| # | 指摘 | 受理・不受理 | 直し |
|---|---|---|---|
| 1 | 背面固定の既存テストを「モックの中で `useBodyScrollLock(true)` を呼ぶ」形で通していた。これは**製品のコードではなくモック自身を測る**形で、`OutboundTranslationPreview` 側が背面固定を失ってもテストは緑のまま＝検証の意味が実質ゼロ | **受理（REQUEST_CHANGES）** | 検証を責務の移った先へ移設。新設 `frontend/src/pages/inbox/OutboundTranslationPreview.test.tsx` が**実物の部品**を描いて背面固定・Esc・暗幕・a11y を測る。`frontend/src/pages/inbox/InboxMessageThread.outboundConfirm.test.tsx` のモックは素のボタンに戻し、該当テストは削除して移設先をコメントで明記（`18462ea44`） |
| 2 | 「暗幕をクリックしても閉じない」テストを design.md が「`dismissOnOverlay={false}` の**実証**」と書いていたが、寄せ替え前の手書きの暗幕にも閉じる仕掛けは無く、旧コードでも緑になる＝「直ったことの実証」ではない | **受理** | design.md §5 を「**仕様の固定**（既定の true に戻したときに赤くするための守り手）」に書き直した（`149b7aeb5`）。あわせて「維持の仕組み」「受け入れ基準」の表も移設後の実態に合わせた |
| 3 | `frontend/src/tokens.css:336` の `--modal-profile-max-w` が CSS 整理で参照0件になった（孤児化） | **受理・ただし本便では直さない** | 設計はクラスの削除だけを指示しており、指示にないトークン削除はしない。design.md §5 に記録し、後始末は別便の判断とする（前便 PR #6005 では `--modal-profile-min-w` を同じ理由で削除しており、揃えるなら別便で） |

## 審査が「問題なし」と判定し、こちらも現物で再確認した点

- **動作は一字一句同じ**。送信ガードの3つのボタンの `onClick` は旧コードと同一
  （翻訳して送信＝`setShowSendGuardDialog(false); setShowOutboundPreview(true)`、
  そのまま送信＝`setShowSendGuardDialog(false); submitSend()`、キャンセル＝`setShowSendGuardDialog(false)`）。
  下訳プレビュー側も `handlePreview` / `handleConfirmSend` と
  `disabled={confirming || !editedText.trim()}` を含め変更なし＝箱の外側だけを入れ替えている
- **CSS は消しすぎも消し足りないも無い**。削除した8ブロックは design.md §2-3 の列挙と完全一致。
  残すべき7種（`.send-guard-body` ほか）は現存。削除したクラスを参照する箇所は TSX/CSS に0件
- **壊れた参照が残っていない**。旧 `aria-labelledby="send-guard-title"` の参照は0件で、
  役割は `frontend/src/components/Modal.tsx` の `useId()` 由来 `titleId` に引き継がれている
- **背面固定の二重管理は解消**。`frontend/src/pages/inbox/InboxMessageThread.tsx` の
  `useBodyScrollLock` はライトボックス専用になり、`outboundConfirmOpen` は開閉の通知用途として健在
- **スコープ外の改変なし**。`frontend/src/components/Modal.tsx` などの共通部品・他ページは無変更

## 審査側が measurable に答えられなかった点（正直な記録）

独立審査役は `npx tsc --noEmit` / `npm run test:unit` / `npm run check:all` の**実行を見送った**
（同じ作業場所で実装役が編集中で、競合・誤判定のリスクがあったため）。静的な突き合わせだけで判定している。
**その穴は上の「こちらで機械で測った事実」で埋めた**（設計担当が実装完了後に自分で全部流し、
さらに変異試験まで実施した）。

## 残る宿題

- `--modal-profile-max-w` の孤児化（上記 #3）
- 見た目（余白・角丸・影・幅40px 減）に機械の守り手は無い＝**PO の実機確認が要る**（design.md「受け入れ基準」）
