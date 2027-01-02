---
mode: handoff
---
# カード4 — 報酬ページ（報酬・報酬設定・詳細）を作り、古い画面を外す

- 枝: `release/compensation-screen`（カード3の枝の上に作る。カード3と権限の行が本番に入った後で PR にする）
- 設計: `docs/handoff/compensation-page/design.md`（先に §2・§4-3・§4-6・§7 を読む）
- 目的: 管理センターの「報酬」に一つにまとめ、左のメニューの「報酬管理」を外す
- 状態: PO 実装承認済み（2027-01-01「PRマージ、デプロイまで完走させてくれ。」）
- 担当: クラウドの Sonnet（実装）。PR 作成・審査・マージは Opus

読む節: docs/handoff/design-partner-card-ops/guards/00-common.md・04-worktree.md・10-executor.md、docs/CC_UI_GOVERNANCE.md、frontend/CLAUDE.md
照合結果: 命令は cd で始める・push は -u を付ける・画面の文字は t() だけ。どれもこのカードに入れた。

## 1. 直してよいファイル（これ以外は触らない）

frontend/src:
1. 新規: `pages/compensation/` の下（ページ2つ・タブ2つ・型の読み替え・試験）
2. `App.tsx`（道だけ）・`pages/management-center/ManagementCenterPage.tsx`・`components/DesktopShell.tsx`（報酬管理の項目と、管理センターの入口の出し方だけ）
3. `constants/menuPermissions.ts` と試験・`constants/icons.tsx`（使わなくなった印だけ）・`config/routeTitles.ts`
4. `locales/ja.json`・`locales/en.json`
5. 削除: `pages/commissions/`・`pages/commission-settings/`・`components/CommissionPanel.tsx`・`components/CommissionPanel.stories.tsx`
6. 試験: `lib/query/batch3dPages.test.tsx`・`components/SharedButtonMigration.test.tsx`・`components/DesktopShell.test.tsx`・`components/MobileShell.test.tsx`（消した画面の行と、管理センターの入口の期待だけ）
7. `pages/orders/OrdersTable.tsx`（古い道を書いた説明の行だけ）

frontend/tests-e2e:
8. 削除: `order-commission.spec.ts`。新規: `compensation.spec.ts`

frontend/scripts:
9. `loading-clear-baseline.json`（消す `CommissionPanel.tsx` などの行を外すだけ。数を増やさない）

手順0 の取り込みで直す5つのファイルは、この一覧とは別に触ってよい（両方を残す直しだけ）。

金型（`components/` の共通部品と CSS）は変えない。新しい CSS ファイルは作らない。

## 2. 道とメニュー

- `/management-center/compensation` が2つのタブ、`?tab=settings` で報酬設定。`/management-center/compensation/:userId?month=YYYY-MM` が詳細。
- `/commissions` と `/management-center/commission` は報酬へ、`/commission-settings` は `?tab=settings` へ、`Navigate replace` で移す。
- 管理センターのメニューの「報酬設定」を「報酬」（`nav.compensation`）に替える。全員に出す（`reports` と同じ扱い）。
- 今の選ばれた印は道の末尾で決めている。詳細を開いても「報酬」が選ばれたままになるよう、道の区切りごとの一致に直す。ほかの項目の選ばれ方は変えない。
- 左のメニューの「管理センター」は全員に出す。今は権限が1つも無い人に出ず、自分の報酬を見られなくなるため。
- 今の `showManagementCenter` が真の人の行き先は今のまま `/management-center`。偽の人の行き先は `/management-center/compensation`。
- スマホの画面（`MobileShell.tsx`）には今も管理センターの入口が無い。今回は足さない。
- 左のメニューの「報酬管理」を外す。`menuPermissions.ts` から `commissions`・`commissionSettings` を外す。
- 役割の画面に新しい行「報酬」（区切りは team、許可は `compensation.manage`、メニューは `compensation`）を足す。`orders` の行からは報酬の2つを外す。
- 許可が無い人には自分の分だけが見えることを、行の注記に1文で書く（`roles.noteCompensation`）。

## 3. 報酬のタブ

- 使う金型は `PageLayout`・`Tabs`・`DataTable`・`SectionCard`・`SelectControl`・`TextFieldControl`・`Toggle`・`Button`・`Badge`・`ConfirmModal` だけ。fieldset と legend は使わない。
- 読み込みは `useApiQuery`、型は `src/api/generated/schema.d.ts` から取る。金額の計算を画面でしない。
- 月は「前の月」「次の月」のボタンと「2027年1月」の文字。初めは日本時間の今月。今月より先へは進めない。月は道の `?month=` に残す。
- 表の列は4つ: スタッフ名・ロール・報酬額・支払い状況。1人1行。行を押すと詳細を同じ月で開く。キーボードでも開ける（`DataTable` の今の作りに従う）。
- 支払い状況は `Badge`: 支払い済み（success）・未払い（warning）・なし（neutral）。支払い済みは支払日も出す。
- `compensation.manage` を持つ人には `GET /settings` の `saved` を読み、偽なら表の上に1文を出す。「報酬設定を保存した時から後に発送した注文を数えます。まだ保存されていません。」設定のタブへ移るボタンも出す。
- 持たない人は `/settings` が 403 になるので読まない。この1文も出さない。
- 返事の `calculated_at` は、その返事を計算した時刻（いつも入る）。設定の始まりではない。画面には出さない。
- ロールが空の人は「—」を出す。
- 足りない費用の名前は6つ: `purchase_shipping`・`payment_fee`・`shipping_fee`・`purchase_cost`（仕入れ値）・`exchange_rate`（為替）・`tax_rate`（消費税の率）。
- 前の3つは今ある `financial.missing.*` を使う。残り3つは同じ場所に ja と en で足す。知らない名前が来たら、名前を出さず「ほかの費用」と出す。
- 表の下に、件数がある時だけ2つの `SectionCard` を出す。「費用の入力待ち」（注文番号・会社名・足りない費用の名前）と「営業の担当者が未定」（注文番号・会社名・役・人を選ぶ欄）。
- 人を選ぶと、担当の直しの受け口を呼び、月の一覧を読み直す。候補は月の一覧の人の行（在籍中の全員）から作り、名簿を別に読まない。
- 権限の無い人には自分の1行と自分の入力待ちだけが出る（サーバーが返した物をそのまま出す）。

## 4. 詳細のページ

- 見出しは人の名前（`titleText`）。戻るボタンは同じ月の一覧へ。
- 合計の額・支払い状況・支払日・操作した人を `SectionCard` に出す。
- 設定を変えられる人には「支払い済みにする」「未払いに戻す」を出す。どちらも `ConfirmModal` で確かめる。
- 支払い済みにできない理由がある時は、ボタンを押せなくして理由の文を横に出す。理由は4つ（月が終わっていない・費用の入力待ち・営業が未定・0円）。
- 明細の表: 注文番号・会社名・役・発送日・何に対して・対象の額・％・固定金額・報酬額・担当者。
- 担当者の欄は、詳細を開いている人の名前。候補は月の一覧の人の行。
- その人の「費用の入力待ち」の注文（`pending_orders`）も、件数がある時だけ下に出す。
- 対象の額が空なら「—」を出す。％は値を100倍して出す（0.10 は 10%）。小数の端は文字列の桁の移動で出し、浮動小数の計算をしない。
- 直せる行だけ、担当者の欄で人を替えられる。替えた後は一覧と詳細を読み直す。
- 支払い済みの月は、担当者の欄を読むだけにする。
- 「何に対して」は 売上／粗利。役の名前は 営業（新規獲得）・営業（今の担当）・受注・仕入れ・発送・トラブル。

## 5. 報酬設定のタブ

`compensation.manage` を持つ人だけ。無い人にはタブを出さず、`?tab=settings` でも報酬を出す。

- 表は6行。列は ロール・固定金額・何に対してのインセンティブか（プルダウン）・インセンティブ（％）。
- ％は画面だけ。保存は値（10 と打つと 0.10）。0から100まで、小数は4桁まで。固定金額は0以上の整数。違う時は欄の下に理由を出し、保存を押せなくする。
- 保存の前に `ConfirmModal`。「今から後に発送した注文に、この設定を使います。前に発送した注文の報酬は変わりません。」
- まだ保存されていない時は、表の上に「保存すると、その時から後に発送した注文の報酬を数え始めます。」と出す。
- 還付の `SectionCard`: 「会社が消費税の還付を受ける」（オーナーだけが替えられる。ほかの人には押せない形で見せ、理由を出す）と「還付を報酬の計算に入れる」。後の方は設定の保存と一緒に送る。
- 還付の額は「見込み」と書く。
- 仕入先の `SectionCard`: 仕入先名・「税抜きで仕入れる」・「還付が一部だけ」の2つの `Toggle`。1つ替えるごとに2つの値を一緒に送って保存し、失敗したら元へ戻して理由を出す。
- 変更の履歴の `SectionCard`: 使い始めた時刻・保存した人・6つの役の中身。

## 6. 共通の決まり

- 画面の文字は全部 `t()`。ja と en は同じ鍵。新しい鍵は `compensation.*`。
- 消した画面だけが使っていた `commissions.*`・`commission.*`・`nav.commissions`・`nav.commissionSettings` は、使う所が0件と確かめてから消す。
- 文は短い普通の言葉で書く。id・列の名前・コードの語を画面に出さない。失敗の文は今ある `apiErrorReason` の道を使う。
- 読み込み中・0件・失敗の3つの見え方を、全部の表で作る。読めなかった時に0円や0件に見せない。
- 色・寸法は CSS の変数だけ。数の直書きをしない。
- スマホの幅では `DataTable` の `mobileCards` を使い、横にはみ出さない。
- 変更の後は `useInvalidateApi` で月の一覧・詳細・設定を読み直す。

## 7. 試験

- (a) 左のメニューに報酬管理が無く、管理センターに「報酬」が出る。詳細を開いても「報酬」が選ばれている。
- (a2) 権限が1つも無い人にも「管理センター」が出て、押すと自分の報酬が開く。権限のある人の行き先は今のまま。
- (b) 古い3つの道が、新しい所へ移る。
- (c) 2つのタブ。fieldset が0個。権限の無い人には設定のタブが無く、`?tab=settings` でも出ない。
- (d) 1人1行で4つの列。行を押すと同じ月の詳細へ移る。月の前後。今月より先へ進めない。
- (e) 支払い済みにする・戻す。確かめてから1回だけ送る。できない理由4つの文。
- (f) 担当者の直しで送る中身。支払い済みの月は替えられない。
- (g) 設定の6行。10% と打つと 0.10 を送る。12.5% は 0.125。範囲の外は保存できない。
- (h) 2つの還付の切り替え。オーナーでない人は会社の切り替えを押せない。
- (i) 読み込みの失敗で、0円でなく失敗の文が出る。
- (j) `compensation.spec.ts`: 一覧から詳細、設定の保存までを、作り物の返事で1本通す。

## 8. 禁止

- 設計と違う作りが要る時は、直さずに停止して `NEEDS_DECISION:` で終える。行番号の違いは記録して続ける。
- 見張りに止められたら、言い換えや別の道具で通さない。停止して `BLOCKED:` で終える。
- サーバー側は変えない（古い受け口の片付けは別の作業）。金型・見張り・除外の一覧を変えない。`ui-allow` を足さない。
- PR を作らない。本番に接続しない。台帳（active-work.d）を commit しない。
- ファイルの作成と変更は Read・Edit・Write だけで行う。1つの発言は600文字以内。

## 9. 手順

手順0 粗利の画面側を取り込む（画面を作る前に、これだけで1つの commit にする）
    cd "$(git rev-parse --show-toplevel)" && git merge --no-edit origin/release/compensation-gross
    期待する出力: 下の5つのファイルだけがぶつかる。ほかがぶつかったら停止して `BLOCKED:`

- `backend/tests/test_api_error_reason_sync.py`・`frontend/src/lib/apiErrorReason.ts`・`frontend/src/lib/apiErrorReason.test.ts`・`frontend/src/locales/ja.json`・`frontend/src/locales/en.json`
- 直し方は「両方を残す」だけ。同じ場所に足された行を、粗利の4つ（`order_` で始まる）、報酬の8つ（`compensation_` で始まる）の順に並べる。
- `apiErrorReason.test.ts` の件数は 99 にする（87 + 4 + 8）。95 や 91 のまま残さない。
- 直したら次の2つを流し、どちらも exit 0 を確かめてから commit する。この commit の40桁の番号を報告に書く。
    cd frontend && npx vitest run src/lib/apiErrorReason.test.ts
    cd backend && uv run --no-project --with-requirements requirements.txt --with-requirements requirements-dev.txt pytest tests/test_api_error_reason_sync.py -q

手順1 §2 から §6 を作る。道とメニュー・報酬・詳細・設定・片付けの順に、区切りごとに commit する。

手順2 試験と点検
    cd frontend && npx tsc --noEmit
    cd frontend && npm run lint
    cd frontend && npm run test:unit
    cd frontend && node scripts/check-nav-title-sync.js
    cd frontend && npm run build
    期待する出力: 5つとも exit 0

手順3 §1 のファイルだけを commit する。文は Write でファイルに書き、1行目は `feat:` で始める。末尾は `Co-Authored-By: Claude Sonnet 5.6 <noreply@anthropic.com>`。

手順4 push
    cd "$(git rev-parse --show-toplevel)" && git push -u origin release/compensation-screen
    期待する出力: 枝の名前は `release/compensation-screen` のまま

## 10. 報告

受領確認: 最初に「カード4 を受領」と1行書く。最後に、変えたファイル・試験の数・直した今ある期待・カードと違った所を書き、最後の行を `DONE`・`BLOCKED:`・`NEEDS_DECISION:` のどれかにする。

END OF CARD
