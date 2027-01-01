# ADR-1103: スマホの画面遷移を履歴ベースにし、OS の戻るジェスチャーで前の画面に戻せるようにする

| 項目 | 内容 |
|------|------|
| ステータス | Accepted |
| 決定日 | 2027-01-02 |
| 起案者 | Opus（メインセッション） |
| 承認 | Shingo 2027-01-02「まず、Aで進めて画面が戻せるようにして、戻せるようになったらbの、画面が横に滑るアニメーションをつけて本格的なアプリ風にする」 |
| 関連ADR | ADR-137（Adaptive Shell Architecture: DesktopShell/MobileShell 分離）・ADR-140（モバイルナビ＝下部タブバー）・ADR-1089（カルテの段階ごとの見せ方） |
| 関連doc | `docs/handoff/mobile-history-back/design.md`・`docs/handoff/mobile-history-back/recon.md` |

---

## What（何をするか）

スマホ幅（≤767px・MobileShell）で「一覧の上に1枚重ねて開く画面」を、**ブラウザの履歴1つと対応させる**。これにより、

- iPhone のホーム画面アプリ＝画面左端から右へ払う
- Android のシステム戻るジェスチャー／戻るボタン
- ブラウザの戻る

のいずれでも「詳細 → 一覧」に戻れるようにする。**自前のスワイプ検出は実装しない**（OS の戻るジェスチャーをそのまま使う）。

### 段階

| 便 | 範囲 | 本ADRでの扱い |
|---|---|---|
| 便1 | 受信箱（`/lead-chat`）の 一覧 ↔ 会話。スマホ幅のみ | 本ADRで決定・実装 |
| 便1.5 | 在庫表の詳細ドロワー、タブレット幅のカルテパネル、モーダル・絞り込みシート | 本ADRの方針を適用（別PR） |
| 便2 | 横に滑る画面遷移アニメーション | 別ADRで決める（本ADRでは見た目を変えない） |

PC・タブレット（≥768px・DesktopShell）は本ADRの変更を**一切加えない**。

### 実装の正本

履歴まわりの判断は `frontend/src/hooks/useHistoryLayer.ts` 1か所に置く。各ページにロジックを散らさない（正本1つ・ハードコード禁止の方針）。

---

## Why（なぜこうするか）

### 現状の問題

受信箱で会話を開くとき、URL は `lead_id` に書き換えているが `{ replace: true }`（＝履歴を残さない指定）で書いている。さらに `selectedLeadId` は初回描画時の URL から作った局所 state で、以後 URL → state の同期が無い。

結果、**スマホで払う／戻ると「一覧に戻る」のではなく、受信箱に来る前の画面へ行く（またはアプリから出る）**。PO が「スワイプで戻したい」と感じるのは、ジェスチャーが存在しないからではなく、アプリが「前の画面」を記録していないため。

本番はホーム画面アプリ（PWA, `display: standalone`）として配布しており、`frontend/public/manifest.webmanifest` の通り `display` は `standalone`。standalone では戻るボタンもアドレスバーも無いため、戻る手段は「画面内の←」と「OS のジェスチャー」だけになる。後者が効かない現状は、スマホ利用時の行き止まりを作っている。

### 採用する方式の根拠（数値は一次情報で確認済み）

1. **「戻る」はモバイルで最も多い操作の一つ。**
   Chrome の利用データで「1 in 10 navigations on desktop and 1 in 5 on mobile are either back or forward」（web.dev/articles/bfcache）。**モバイルのページ移動の5回に1回が戻る/進む**。ここが壊れている影響は小さくない。

2. **「戻る」の期待を裏切ると離脱に直結する（実測）。**
   Baymard Institute の EC ユーザビリティ調査で「59% of e-commerce sites gets at least one of these 4 user expectations wrong in terms of how they technically support use of the "Back" button」。内訳は**オーバーレイ／ライトボックス 37%**、**絞り込み・並べ替え 27%**。同調査は、これらの違反が「the direct cause of abandonment」だったと記録している。
   → 我々の 便1.5 の対象（詳細ドロワー・カルテパネル・絞り込みシート）は、この調査が名指しする最頻の違反箇所そのもの。

3. **「戻るを正しく・速くする」改善は、他社で数値の成果が出ている。**
   Yahoo! JAPAN News は `unload` 撤去と `Cache-Control: no-store`→`no-cache` だけで、2週間の A/B テストにおいてモバイルで**広告収益 +9.0%**・PV +2.26%、bfcache ヒット率 0.04%→54.07%、戻り表示 3.3秒→0.3秒（web.dev/case-studies/yahoo-japan-news-bfcache）。
   ※これは bfcache（MPA の戻り高速化）の事例であり、我々の SPA の履歴対応とは技術が違う。**「戻る導線の整備は測れる価値がある」という傍証**として引用し、同じ数値が我々に出るとは主張しない。

4. **自前のエッジスワイプを実装しない理由。**
   iOS のホーム画面アプリでは Safari 自身の戻るスワイプを JavaScript から無効化できない（Ionic / WebKit の確認。`docs/handoff/mobile-history-back/design.md` に出典を記載）。自前でエッジスワイプを拾うと OS のジェスチャーと二重に反応する。したがって**標準の履歴 API に正しく載せるのが唯一の正解**で、ジェスチャー検出の部品（swiper 等）は追加しない。

5. **ADR-137 との整合。**
   DesktopShell / MobileShell が DOM ごと分かれているため、PC 側に影響を出さずにスマホ専用の改善ができる。

### スコープ外（意図的に除外）

- 横に滑るアニメーション（便2）。本ADRでは**見た目を一切変えない**。
- PC・タブレット幅の挙動変更。
- 下書き（draft）の保存仕様。払って戻したときに消さないことだけを守り、保存の設計は変えない。
- bfcache / Speculation Rules（MPA 向けの高速化）。我々は SPA のため対象外。

---

## How（どう実装するか）

1. **開く**: スマホ幅のときだけ、会話を開く URL 書き込みを push にする（`replace: true` を外す）。併せて history state に目印を置き「この履歴は我々が積んだもの」と記録する。同じ `lead_id` が既に URL にあるときは積まない（戻る連打での履歴ループ防止）。
2. **戻る**: `useNavigationType() === "POP"` のときだけ URL → state を同期する。POP 以外で同期してはならない（PC の先頭会話の自動選択は URL を書かない仕様＝審査 D3。PUSH でも同期すると自動選択を消してしまう）。
3. **画面内の「←」**: 自分で積んだ履歴の上にいるときは `navigate(-1)`（OS の戻ると同じ道を通るので履歴が増えない）。直リンク・再読込のときは従来どおり `replace: true` で閉じる。
4. **「←」は残す**: ジェスチャーだけが唯一の操作手段になってはならない（WCAG 2.5.1 Pointer Gestures の観点）。

---

## 弊害・トレードオフ

| リスク | 対策 |
|---|---|
| 戻る連打で履歴がループする | 同じ `lead_id` では push しない。単体試験で固定 |
| PC の先頭会話の自動選択が壊れる（審査 D3 の再発） | 同期は POP のときだけ。回帰試験を単体で置く |
| 再読込・通知から直接開いた会話で払うとアプリから出る | 仕様として受け入れる（戻る先が存在しないため）。「←」は常に効く |
| 履歴が1段深くなるぶん、PO の体感で「戻るの回数が増えた」と感じる可能性 | 「←」を `navigate(-1)` にして往復しても履歴が増えないようにする |

---

## 追記（2027-01-02）PO 決定2件

### 1. 「いま開いている会話」が state と URL の2か所にあることは、当面そのままにする

PO 決定（2027-01-02）: 「今のまま維持する」。

これは本 ADR で新しく作った二重化ではなく、**既存の決定**である。根拠は次の2つで、いずれも現物で確認した。

- `frontend/src/pages/inbox/useInboxState.ts` の `selectLead(id, { auto: true })`（PC の先頭会話の自動選択）は**意図的に URL を書かない**。コード内に理由が明記されている（「再読込時に『利用者が指定した URL』と区別できなくなり、開いていない会話のバッジが消えてしまうため」）。
- この仕様は機械試験で固定されている。`frontend/src/pages/inbox/useInboxState.autoSelectBadge.test.tsx` の「does not write lead_id to the URL on auto-select, but does on explicit selectLead (D3 gate)」および「sends opened=false on desktop auto-select of the first conversation (keeps the badge)」。

したがって **URL を唯一の正本にすると、未読（新規アサイン）バッジの挙動が変わる**。本便では変えない。将来変えるときは、先にバッジの仕様を決め直す別便として起票する。

なお、URL のキーそのもの（`lead_id`）と履歴の目印のキーは、直書きが3か所に散っていたため `frontend/src/pages/inbox/inbox.types.ts` の `LEAD_ID_PARAM` / `INBOX_HISTORY_MARKER` に**正本を1つだけ**置いた。リポジトリ全体には URL クエリ名の正本が存在しない（他ページも直書き）ことを確認済みのため、横断の新しい決まりは本便では作らない。

### 2. スクロール位置の復元は、便1 を本番で触ってから決める

PO 決定（2027-01-02）: 「まず便1を本番で触ってから決める」。

本便では復元しない。理由は、react-router の `ScrollRestoration` が設定する `history.scrollRestoration = "manual"` により iOS のスワイプ戻し中のプレビューが真っ白になる不具合が報告されており（nuxt/nuxt#27282 が約2年8か月未解決、withastro/astro#16058 は not planned でクローズ）、回避には iOS 実機での確認が要るため。

本番で払って戻ったときに「先頭に戻るのが気になる」と PO が判断した場合にのみ、iPhone 実機での目視確認を工程に含めた別便として起票する。

---

## 維持の仕組み

- 守り手: `frontend/src/hooks/useHistoryLayer.ts`（履歴の積み方・戻し方の正本をここ1か所に固定する）
- 守り手: `frontend/src/pages/inbox/useInboxState.ts`（POP 以外で同期しないことを単体試験で固定する）
