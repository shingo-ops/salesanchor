# design: 到達不能になっている「プロフィールモーダル」を消す

起点 origin/main SHA: 03a424478
recon: docs/handoff/drop-inbox-profile-modal/recon.md
前便: docs/handoff/inbox-dialog-scroll-lock/design.md（§5 G7 で PO 判断として出し、2026-12-27 に
「真ん中のカード版は必要ない」と合意を得たもの）

## §0 KGI / この便で達成すること

受信箱から「開く入口が無いのに残っている画面」を無くす。
達成の判定は次の2つ（どちらも機械で測れる）。

1. 受信箱の見た目と操作が今日と変わらない（単体テスト22ファイルと画面検査が緑のまま）
2. frontend/src/pages/inbox/InboxProfileModal.tsx（この便で削除・275行）と、それ専用の状態3つ・CSS 規則4つが
   リポジトリから消える

## §1 区分と根拠

区分: B-1。触るのは `frontend/src/pages/inbox/` の製品コードとその単体テスト、および `docs/` のみ。
危険パス（migrations・deploy.yml・.github/workflows・本番の scripts）に当たらず、
ファイル名に auth/session/permission/payment を含まない。画面・API・表・金型を新設しない。
ADR-1015 により、B 区分は KGI・設計の PO 承認なしで PR まで進める（本件は加えて PO の合意済み）。

ADR-144（UI 共通部品の遵守ガバナンス）は「UI 部品を作るときは金型を先に確認する」ことを求めている。
本便は部品を新設せず**消すだけ**なので、金型の確認は不要（右の欄＝カルテパネルは既存のまま触らない）。
消すことで、金型を通さない手書きのダイアログが1つ減る＝ガバナンスの向きとも一致する。

ADR-122（実ページ標準部品化）は「手書きのモーダル31件を標準 Modal 部品へ順次置き換える（各PR個別）」と
決めている。本件はその31件の1つだが、**開く入口が無い**ため、置き換えても誰も開けない画面が増えるだけになる。
よって本便は「寄せる」ではなく「消す」を選ぶ。ADR-122 の対象は1件減る。

### B-1 に必要な「期待値」と「実際の挙動」

#### 期待値

到達不能な画面は、コードにも残さない。残すと、①読む人が「使われている画面」と誤認する
②検査・型検査・lint が毎回それを運ぶ ③前便のように「PO に実機確認を頼んだら、実際に開くのは別物だった」
という事故のもとになる。

#### 実際の挙動（recon §1・§4 で実測）

- 「開く」命令（`setShowProfileModal(true)`）は製品コードに**0件**。入口は `efbac8aa9`（2026-10-14）で削除済み
- それでも frontend/src/pages/inbox/InboxProfileModal.tsx（この便で削除） は275行のまま残り、
  状態3つ（`showProfileModal` / `profileModalTab` / `profileModalRef`）・
  Esc と初期フォーカスの処理（`frontend/src/pages/inbox/useInboxState.ts:963-979`）・
  CSS 規則4つ（`frontend/src/pages/inbox/InboxPage.css:1582-1600`）・
  テストの作りもの2か所が、それを支えるためだけに生きている

## §2 直し

消す順番（上から順に、参照している側→される側）。

### 2-1 描画側

`frontend/src/pages/inbox/InboxPage.tsx` から、取り込み（`:36`）・受け取り（`:48-49`）・
描画のかたまり（`:391-407`。外側の `)}` を含む）・冒頭の一覧コメントの1行（`:12`）を消す。

### 2-2 状態側

`frontend/src/pages/inbox/useInboxState.ts` から、型（`:113-117`）・状態（`:291-293`）・
Esc と初期フォーカスの `useEffect`（`:963-979`）・返り値（`:1290-1294`）を消す。
背面固定の条件は**カルテパネルだけに戻す**＝`useBodyScrollLock(showKartePanel);`
（前便で足した `|| (showProfileModal && leadDetail !== null)` と、その説明コメントも落とす）。

### 2-3 部品そのもの

frontend/src/pages/inbox/InboxProfileModal.tsx（この便で削除） をファイルごと消す。

### 2-4 CSS

`frontend/src/pages/inbox/InboxPage.css` の `.inbox-profile-modal` まわり4規則（`:1582-1601`。`@media` の閉じ括弧を含む）と、
モーダル専用だった `.right-panel-divider`（`:1367`）を消す。
同 `:1627` の `.inbox-profile-modal` という記述は**別規則（送信下訳プレビューの暗幕）の中のコメント**なので、
規則は残し、消えたクラス名に触れないよう文面だけ直す。

### 2-5 テスト

- `frontend/src/pages/inbox/InboxPage.newLead.test.tsx`: 作りものの値（`:45`）と差し替え（`:54`）を消す
- `frontend/src/pages/inbox/useInboxState.bodyScrollLock.test.tsx`: 前便で足した2本目
  （「カルテが無い間はロックしない」）を消す。**1本目（カルテパネルの開閉でロックが効く）は残す**
  ＝背面固定そのものの守り手はこの便でも減らさない

### 2-6 専用だった辞書キーとトークン（独立審査の指摘で追加）

- `frontend/src/locales/ja.json:1180-1181` と `frontend/src/locales/en.json:1180-1181` の
  `leads.competitorDone` / `leads.competitorNotDone` を消す（両方から2件ずつ＝キー数は一致したまま）。
- `frontend/src/tokens.css:331` の `--modal-profile-min-w` を消す（参照0になるため）。
  `--modal-profile-max-w` は送信下訳プレビューが使うので残す。
- **復活させるときは、この2キーとトークンも一緒に戻す**こと（画面だけ戻すと文言が出ない）。

## §3 やらないこと

- 右から出る情報の欄（`showKartePanel`。右上のアイコン「顧客情報」で開くもの）には触らない。
  本便で消すのは「同じ中身を画面中央にカードで重ねて出す版」だけ。
- 入口（開くボタン）を戻すこと。PO 合意は「必要ない」であり、復活は別の判断。
- 辞書のうち**共通の39キー**（recon §5）。右の欄が使い続ける。
  モーダル専用だった2キー（`leads.competitorDone` / `leads.competitorNotDone`）は §2-6 で消す。
- 使われていないトークンの棚卸し全般（`--col-width-url` は元から未使用のまま残す）。
  本便で参照0になる `--modal-profile-min-w` だけは §2-6 で消す。
- ADR-122 が挙げた他の手書きモーダル（残り30件）の寄せ替え。
- 実機での目視確認。見える機能が1つも変わらないため不要（§「受け入れ基準」）。

## §4 検査

- 受信箱配下の単体テストを全部流す（起点で22ファイル。本便で2本減って159テストになる見込み）
- `npx tsc --noEmit` を0件にする（事前に `npm run generate:api-types`）。
  消し残し・消しすぎは**型検査が最初に見つける**（返り値・型の対応が崩れるため）
- `npm run check:all`（lint・CSS の関所ほか）
- 画面検査（Playwright）は CI にまかせる。受信箱の3幅検査が緑のままであることを確認する
- **「消しすぎていないか」の確認**: 右の欄（カルテパネル）を開く単体テスト
  （`frontend/src/pages/inbox/InboxKartePanel.actionBar.test.tsx` ほか）が緑のままであること

## 外部・過去事例の参照と我々への応用

- 社内の先例: `docs/handoff/inbox-dialog-scroll-lock/design.md`（前便）。
  到達不能だと気づかずに受け入れ基準へ書いてしまい、独立審査が「PO に偽の合格を取らせる」と止めた。
  応用として、本便では「見える機能が変わらない」ことを受け入れ基準の中心に置き、PO の作業を0にする。
- 社内の先例: `docs/adr/ADR-122-realpage-modal-standardization.md`。
  手書きモーダルを標準部品へ寄せる方針。応用として、寄せる価値が無い（開けない）ものは
  寄せずに消すという判断を、この ADR の対象件数を1件減らす形で実行する。
- 外部の作法: 使われていないコードを残すと、読む人がそれを仕様だと誤認する（Dead Code の定石）。
  応用として、履歴に残る（`git revert` で戻せる）ことを前提に、迷わず消す。

## 維持の仕組み

守り手: `frontend/src/pages/inbox/useInboxState.bodyScrollLock.test.tsx`（カルテパネルの開閉で背面が
止まる1本。この便でも残す）と `npx tsc --noEmit`（消し残し＝返り値や型だけ残る形を機械的に捕まえる）、
`node frontend/scripts/check-unused-tokens.js`（参照0のトークンが増えていないこと）。

- 消したあと、同じ画面が「気づかれずに復活する」ことは無い。
  復活させるには入口のボタンを足す必要があり、そのときは部品ごと作り直すことになる。
- 背面固定の守り手は減らさない（§2-5。カルテパネルの1本は残す）。
- 型検査が、消し残し（返り値だけ残る等）を機械的に捕まえる。

## §5 継続（この便の後）

| # | 内容 |
|---|---|
| H1 | 画面検査（内部）が15分の枠に収まらなくなっている（実測16.5分・失敗0件で打ち切り）。枠を広げるか、幅ごとに分けて並列にする便（PO 判断待ち） |
| H2 | 参照0になる CSS トークン `--modal-profile-min-w` ほか、使われていないトークンの棚卸し |
| G5 | ADR-122 の続き（受信箱に残る手書きダイアログ3つを標準部品へ寄せる） |
| G6 | 金型を通さない暗幕7か所（予定表・上部バー・在庫・配送）への背面固定の展開 |
| G1 | 暗幕 CSS に機械の守り手が無い（画面検査で「なぞっても背面が動かない」を測る） |

## 受け入れ基準

**PO の作業は0件**（見える機能が1つも変わらないため、実機確認は不要）。

| 基準 | 検証方法 |
|---|---|
| 受信箱の見た目・操作が今日と同じ | 受信箱配下の単体テスト22ファイルと、CI の画面検査（受信箱 3幅）が緑 |
| 右上の「顧客情報」（右から出る欄）は今までどおり開き、開いている間は背面が動かない | `frontend/src/pages/inbox/useInboxState.bodyScrollLock.test.tsx` の1本目（この便でも残す） |
| 到達不能な画面がコードから消える | `grep -rn "InboxProfileModal\|showProfileModal\|profileModalTab\|profileModalRef" frontend/src` の結果が0件（`inbox-profile-modal` という字面は、この便の記録の置き場所 docs/handoff/drop-inbox-profile-modal/ を指すコメントに1件だけ残る。画面のクラス名としては0件） |
| 消し残し・消しすぎが無い | `npx tsc --noEmit` が0件・`npm run check:all` が全項目 exit 0・未使用トークン監査（`node frontend/scripts/check-unused-tokens.js`）が本便の前と同じ1件（元からの `--col-width-url` のみ） |
| 本番で壊れていない | マージ後の配備が success（健康診断に失敗すると自動で前の版へ戻る作り） |
