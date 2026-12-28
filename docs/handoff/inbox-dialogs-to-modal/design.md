# design: 受信箱の手書きダイアログ2つを共通の Modal 部品へ寄せる

起点 origin/main SHA: 6a11e6181
recon: docs/handoff/inbox-dialogs-to-modal/recon.md
前便: docs/handoff/drop-inbox-profile-modal/design.md（§5 G5 として残した宿題）

## §0 KGI / この便で達成すること

受信箱に残る手書きのダイアログ2つ（送信ガード確認・送信下訳プレビュー）を、共通の Modal 部品に寄せる。
ADR-122 が挙げた手書きモーダルが2件減り、両方に Esc・フォーカスの閉じ込めと復帰・a11y 属性・
背面スクロール固定が**部品側から**付く。

判定（機械で測れる）:
1. 2つとも `frontend/src/components/Modal.tsx` 経由で描かれる（手書きの暗幕 `position: fixed` が2つ消える）
2. 開く・閉じる・3つの選択肢の動作が今と同じ（既存の単体テストが緑のまま）
3. 文言は1つも変わらない（辞書のキーをそのまま使う）

## §1 区分と根拠

区分: B-1。触るのは `frontend/src/pages/inbox/` の製品コードとその単体テスト、および `docs/`。
危険パス（migrations・deploy.yml・.github/workflows・本番の scripts）に当たらず、
ファイル名に auth/session/permission/payment を含まない。**画面・API・表・金型を新設しない**
（既にある `frontend/src/components/Modal.tsx` を使うだけ）。
ADR-1015 により B 区分は KGI・設計の PO 承認なしで PR まで進める（本件は加えて PO 合意済み・2026-12-28）。

ADR-122（実ページ標準部品化）が本便の根拠＝「手書きモーダルを標準 Modal へ順次置き換える（各PR個別）」。
ADR-144（UI 共通部品の遵守ガバナンス）にも沿う（金型を先に確認し、新設せず流用）。
ADR-027（i18n）により文言は辞書経由のままとし、キーは追加も変更もしない。

### B-1 に必要な「期待値」と「実際の挙動」

#### 期待値

全面を覆うダイアログは金型が持つ振る舞い（Esc・フォーカスの閉じ込めと復帰・`role="dialog"`・
背面固定）を**部品側から**受け取る。使う側は中身だけを書く。

#### 実際の挙動（recon §1・§2 で実測）

- 送信ガード（`frontend/src/pages/inbox/InboxMessageThread.tsx:720-759`）は手書きの暗幕・箱・題名で、
  **Esc では閉じない**。フォーカスの閉じ込めも復帰も無い。
- 送信下訳プレビュー（`frontend/src/pages/inbox/OutboundTranslationPreview.tsx:83-188`）も同じく手書き。
  自前のヘッダーと×は持つが、Esc・フォーカスの扱いは無い。
- 背面固定だけは前便 PR #6003 が呼び出し側（`frontend/src/pages/inbox/InboxMessageThread.tsx:231`）で手当てしている。

## §2 直し

### 2-1 送信ガード確認 → Modal（size="sm"）

`frontend/src/pages/inbox/InboxMessageThread.tsx:720-759` の手書きを次の形にする。

- `<Modal open={showSendGuardDialog} onClose={() => setShowSendGuardDialog(false)}
  title={t("translation.sendGuard.dialogTitle")} size="sm" dismissOnOverlay={false}>`
- 本文は今のまま `<p className="send-guard-body">`、ボタン行も今のまま
  `<div className="send-guard-actions">` に3つ（文言キー・押したときの動作は一切変えない）
- **`dismissOnOverlay={false}`** にする。送信直前の確認であり、暗幕の誤タップで消えると
  「送るつもりが送られない／どちらを選んだか分からない」事故になるため（Modal の既定は true）
- footer は使わない（前例の `frontend/src/components/FedExRateModal.tsx` ・
  `frontend/src/components/MergeCompanyModal.tsx` ・`frontend/src/components/ConfirmModal.tsx` と同じく、
  ボタンは本文の中に置く）

### 2-2 送信下訳プレビュー → Modal（size="md"）

`frontend/src/pages/inbox/OutboundTranslationPreview.tsx:83-188` の暗幕・箱・自前ヘッダー（`:86-96`）を
Modal に置き換える。

- `<Modal open onClose={onClose} title={t("translation.outbound.title")} size="md" dismissOnOverlay={false}>`
  （この部品は呼び出し側が `{showOutboundPreview && (` で出し分けているので `open` は常に true）
- 中身（原文・読み込み中・エラー・下訳・編集欄・ボタン行）は**そのまま** children に移す
- **`dismissOnOverlay={false}`**。編集できる入力欄（`TextareaControl`）があり、暗幕の誤タップで
  書きかけが消えるため
- 自前の×ボタン（`:88-95`）は Modal のものに置き換わるので削除する

### 2-3 CSS の整理（手書きの覆い・箱・題名だけ消す）

`frontend/src/pages/inbox/InboxPage.css` から、Modal が肩代わりする分だけ消す。

- 消す: `.send-guard-overlay`（:1769-1777）・`.send-guard-dialog`（:1778-1788）・
  `.send-guard-title`（:1789-1794）・`.outbound-translation-overlay`（:1604-1615）・
  `.outbound-translation-modal`（:1616-1622）・`.outbound-translation-header`（:1623-1625）・
  `.outbound-translation-title`（:1626-1628）・`.outbound-translation-close`（:1629-1636・`:hover` も含む）
- 残す: 中身の見た目（`.send-guard-body` / `.send-guard-actions` / `.send-guard-btn*` /
  `.outbound-translation-section` / `.outbound-translation-label` / `.outbound-translation-original` /
  `.outbound-translation-actions` ほか）

### 2-4 背面スクロール固定の二重管理をやめる

Modal は自前で `useBodyScrollLock(open)` を持つ（`frontend/src/components/Modal.tsx:88`）。
寄せ替え後、呼び出し側の `frontend/src/pages/inbox/InboxMessageThread.tsx:231` は
**画像の拡大表示のぶんだけ**にする＝`useBodyScrollLock(lightboxUrl !== null);`。
（正本は参照カウントなので二重でも害は無いが、同じことを2か所で決めない。
`docs/handoff/data-ssot-no-hardcode` の「正本1つ」と同じ考え方。画像の拡大表示を金型に寄せる便＝D-2 で、
この1行も消える）

## §3 やらないこと

- **ConfirmModal への寄せ替え**。選択肢が3つあるので2つしか出せない ConfirmModal には入らない（recon §3）。
  ConfirmModal を3つ対応に改造する案は、5か所以上で使われている共通部品を触るため採らない。
- **ボタンそのものの寄せ替え**（生の `<button className="send-guard-btn">` → 共通 Button 部品）。
  本便は「箱まわり（暗幕・箱・題名・閉じる）」を金型に寄せる便であり、ボタンの寄せ替えは
  別系統の移行（`frontend/src/components/` に ButtonMigration 系の試験が並ぶ流れ）に乗せる（§5 I1）。
  ボタンを同時に変えると、狭い画面での縦積みが崩れて見た目の差が大きくなる。
- **画像の拡大表示**（ライトボックス）。新しい金型を作る別便（§5 D-2）。
- 文言・辞書の変更（キーも値も触らない）。
- 実機での目視確認は PO にお願いする（この便は**見た目が変わる**ため。§「受け入れ基準」）。

## §4 見た目がどう変わるか（実測した値の差）

寄せ替えで変わるのは次の点。**ここだけは実機で見てもらう必要がある**。

### 送信ガード確認

| 項目 | いま | 寄せ替え後 |
|---|---|---|
| 最大幅 | `--modal-max-w-sm`（420px） | 同じ（420px）＝**変わらない** |
| 角丸 | `--radius-md` | `--radius-lg` |
| 影 | `--shadow-md` | `--shadow-modal` |
| 題名 | `--font-md` / 太さ700・区切り線なし | `--font-lg` / `--font-weight-semi`・**下に区切り線が付く** |
| ×ボタン | **無い** | **付く**（閉じ方が1つ増える） |
| 余白 | 箱全体に `--space-6` | ヘッダー `--space-5 --space-6 --space-4` ＋ 本文 `--space-5 --space-6` |
| ボタンの並び | 縦積み（`--space-2`） | **縦積みのまま**（`.send-guard-actions` を残すため） |
| Esc | 効かない | **効く**（閉じる） |
| 暗幕クリック | 閉じない | 閉じない（`dismissOnOverlay={false}` で明示） |

### 送信下訳プレビュー

| 項目 | いま | 寄せ替え後 |
|---|---|---|
| 最大幅 | `--modal-profile-max-w`（640px） | `--modal-max-w-md`（600px）＝**40px 狭くなる** |
| 高さの上限 | `max-height: 85vh` | `calc(100vh - var(--space-8))` |
| 題名 | `--font-sm` / 太さ600 | `--font-lg` / `--font-weight-semi`（**大きくなる**）＋区切り線 |
| ×ボタン | 自前 | Modal のもの（位置は同じ右上） |
| 中身（原文・下訳・編集欄・ボタン） | — | **変わらない** |
| Esc | 効かない | **効く** |

## §5 検査

- `frontend/src/pages/inbox/InboxMessageThread.outboundConfirm.test.tsx` の既存テストが緑のままであること
  （開く・閉じる・背面が止まる。**ここが「動作が変わっていない」ことの中心的な守り手**）。
  ただし閉じ方が変わる箇所（下訳プレビューの×）は、テストの掴み方を直す必要があるかもしれない。
  **直す場合は「何をどう直したか」を記録に残す**（テストを通すために意味を弱めない）
- 足す守り手: 送信ガードが Modal 経由であること＝`role="dialog"` と `aria-modal="true"` を持ち、
  **Esc で閉じる**こと（今は閉じないので、寄せ替えの実証になる）
- 足す守り手: 暗幕をクリックしても閉じないこと（`dismissOnOverlay={false}` の**仕様の固定**。送信事故の防止）。
  これは「直ったことの実証」ではない＝寄せ替え前の手書きの暗幕にも閉じる仕掛けは無かったので、
  旧コードでも緑になる。将来 `dismissOnOverlay` を既定（true）に戻したときに赤くするための守り手
- 受信箱配下の単体テストを全部流す
- `npx tsc --noEmit` 0件（事前に `npm run generate:api-types`）
- `npm run check:all` 全項目 exit 0
- 画面検査（Playwright）は CI にまかせる

### §5 実装時の記録（想定との食い違い・テストの掴み方の直し）

- `frontend/src/pages/inbox/InboxMessageThread.outboundConfirm.test.tsx` の既存テスト
  「locks document.body scroll while the translation preview is open and restores it on close」が
  実装後に赤くなった。原因: このテストは `OutboundTranslationPreview` を丸ごと `vi.mock` で
  単純なボタンに差し替えている（翻訳処理そのものはこのテストの対象外のため）。寄せ替え前は
  `frontend/src/pages/inbox/InboxMessageThread.tsx:231`（旧 `useBodyScrollLock(outboundConfirmOpen || lightboxUrl !== null)`）が
  背面固定の面倒を見ていたのでモックでも通っていたが、寄せ替え後は背面固定の責務が
  `OutboundTranslationPreview` 内側の `Modal`（`useBodyScrollLock(open)`）に移ったため、
  丸ごと差し替えたモックには背面固定が無く、テストが「開いても止まらない」と検知した。
  最初の直しとして「モックの中でも `useBodyScrollLock(true)` を呼ぶ」案を試したが、これは
  **モック自身を測ることになり検証の意味が実質ゼロ**になる（`OutboundTranslationPreview` 側が
  背面固定を失ってもモックが肩代わりするため、このテストは常に緑のまま壊れたことに気付けない）。
  採らなかった。
  **正しい後始末**: 検証を「責務が移った先」へ移設した。新設した
  `frontend/src/pages/inbox/OutboundTranslationPreview.test.tsx` が実物の `OutboundTranslationPreview`
  を描いて、role=dialog・aria-modal・背面固定（開くと hidden・unmount で復帰）・Esc で onClose・
  暗幕クリックで onClose されないことを測る（`../../lib/messages` の
  `requestOutboundPreview` / `confirmOutboundDraft` だけ差し替え、翻訳処理自体は対象外のまま）。
  `frontend/src/pages/inbox/InboxMessageThread.outboundConfirm.test.tsx` 側は `OutboundTranslationPreview` を素のボタンに
  戻すモックに戻し、該当テストは削除してコメントで移設先を明記した。
  寄せ替え前（Modal を使わない旧 `frontend/src/pages/inbox/OutboundTranslationPreview.tsx`）に対して新設テストを実行し、
  「背面固定」と「Esc で onClose」の2本が実際に赤くなることを確認済み（role=dialog と
  暗幕クリックの2本は旧実装でもたまたま同じ結果になるため赤くならないが、今の契約の
  固定として残した）。
- CSS の整理（§2-3）に伴い、`frontend/src/tokens.css:336` の `--modal-profile-max-w` トークンが
  リポジトリ全体で参照0件になった（`grep -rn "modal-profile-max-w" frontend/`で確認）。
  design.md §2-3 はクラスの削除だけを指示しトークンの削除は挙げていないため、このトークン自体は
  削除せず残した（指示にない削除をしない）。孤児化の後始末が要るなら別便の判断。

## 外部・過去事例の参照と我々への応用

- 社内の先例: `docs/adr/ADR-122-realpage-modal-standardization.md`。手書きモーダル31件（当時）を
  標準部品へ順次寄せる方針と、置換テンプレの確立。応用として、本便も「各PR個別」の原則どおり
  受信箱の2件だけに絞る。
- 社内の先例: `frontend/src/components/FedExRateModal.tsx:172-177` と
  `frontend/src/components/MergeCompanyModal.tsx:152`。画面固有のモーダルを Modal の上に乗せる形の実例。
  応用として、footer を使わずボタンを本文に置く書き方をそのまま踏襲する。
- 社内の先例: `docs/handoff/modal-drawer-scroll-lock/design.md`（PR #5970）。
  金型が背面固定を持つようにした便。応用として、本便では呼び出し側の二重管理をやめる（§2-4）。
- 外部の作法: 確認ダイアログは「誤操作で消えない」ことが推奨される（WAI-ARIA Authoring Practices の
  dialog パターンでも、破棄すると情報を失う場合は軽い操作で閉じないことが望ましいとされる）。
  応用として、2つとも `dismissOnOverlay={false}` にした。

## 維持の仕組み

守り手: `frontend/src/pages/inbox/InboxMessageThread.outboundConfirm.test.tsx`（開閉の通知・送信ガードの
背面固定・ライトボックスの背面固定・本便で足した Esc と暗幕の2本）と、新設の
`frontend/src/pages/inbox/OutboundTranslationPreview.test.tsx`（下訳プレビュー側の箱まわり4本）。
どれも `npm run test:unit` と pre-commit で毎回流れる。

- 手書きの暗幕に戻ると、`role="dialog"` と Esc の守り手が赤になる。
- Modal 側の振る舞い（フォーカスの閉じ込め・背面固定）は `frontend/src/components/Modal.test.tsx` が守る。
- 見た目（余白・角丸・影）に機械の守り手は無い。前便から続く宿題（§5 G1 の画面検査）と同じ。

## §5 継続（この便の後）

| # | 内容 |
|---|---|
| D-2 | 画像の拡大表示（ライトボックス）の金型を新設し、受信箱の拡大表示を置き換える（PO 合意済みの方針）。合わせて §2-4 の1行も消える |
| I1 | 生の `<button>`（`.send-guard-btn` ほか）を共通 Button 部品へ寄せる。別系統のボタン移行に合流させる |
| H1 | 画面検査（内部）が15分の枠に収まらない（実測16.5分・失敗0件で打ち切り）。枠を広げるか分割するか（PO 判断待ち） |
| G1 | 暗幕 CSS に機械の守り手が無い（画面検査で「なぞっても背面が動かない」を測る） |
| G6 | 金型を通さない暗幕7か所（予定表・上部バー・在庫・配送）への展開 |

## 受け入れ基準

PO の作業は2つまで・声でできること。**見た目が変わるため、今回は実機確認が要る。**

| 基準 | 検証方法 |
|---|---|
| 受信箱で日本語のまま送信を押すと確認が出て、「翻訳して送信／そのまま送信／キャンセル」の3つが今までどおり選べる | PO がスマホで実機確認（声で合否）＋ `frontend/src/pages/inbox/InboxMessageThread.outboundConfirm.test.tsx` の既存テスト |
| 「英訳プレビュー」が今までどおり開き、下訳を直して送れる | PO が実機確認（声で合否）＋ 既存テスト |
| 確認やプレビューを開いている間、背面が動かない（前便の成果が保たれている） | 単体テスト3本（送信ガードとライトボックスは `frontend/src/pages/inbox/InboxMessageThread.outboundConfirm.test.tsx`、下訳プレビューは新設の `frontend/src/pages/inbox/OutboundTranslationPreview.test.tsx`） |
| 確認やプレビューが Esc で閉じる（新しく付く振る舞い） | 本便で足した単体テスト2本（送信ガード・下訳プレビューそれぞれ） |
| 暗幕（外側の暗い部分）をタップしても閉じない（送信事故の防止） | 本便で足した単体テスト2本（同上。※仕様の固定であり「直ったことの実証」ではない。§5 参照） |
| 文言が1つも変わっていない | 辞書のキーを追加・変更していないこと（`git diff` で locales に差分0） |
| 既存の受信箱が壊れていない | 受信箱配下の単体テスト全部と CI の必須チェック |

PO への頼み方: 上の実機確認2件（確認ダイアログ・英訳プレビュー）をその場で見てもらい、合否を声で伝えてもらう。
