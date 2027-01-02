# Opus 審査記録 — mobile-history-back（便1・案A）

**審査者**: Claude Opus 5（メインセッション）＋ 独立審査（opus・読み取り専用）6回
**日付**: 2027-01-02
**対象**: `release/mobile-history-back`

**審査の経緯（時系列）**:

| 回 | 審査者 | 結果 | 指摘 |
|---|---|---|---|
| 1回目 | メインセッション（実装直後） | 指摘2件を出して反映を確認 | hook の戻り値の memo 化／外部事例から分かった地雷4点の回避 |
| 2回目 | 独立審査（opus） | **REQUEST_CHANGES** | B1〜B3・F1〜F4 の7件（ADR 番号の衝突・PC の挙動・戻るの非対称ほか） |
| 3回目 | 独立審査（opus・再審査） | **REQUEST_CHANGES** | N4（行番号ずれの再発）・N1/N2（SSOT の守り手に抜け穴）ほか |
| 4回目 | 独立審査（opus・最終確認） | **REQUEST_CHANGES** | R1（recon.md の file:line が5件ずれ）・R2（守り手の限界の申告漏れ）・R3（宿題 N6 の根拠が事実と違う） |
| 5回目 | 独立審査（opus・最終確認） | **REQUEST_CHANGES** | S1（限界の申告を1件消してしまった。引用符の無いオブジェクトのキーが全部素通り） |
| 6回目 | 独立審査（opus・最終判定） | **REQUEST_CHANGES** | (d)退行＋(b)記録の不一致＝守り手の節を書き直したときに「意図して『やらない』と決めたこと」節（F1/F2/F3）と「守り手: 人手で守る」を巻き添えで削除していた |
| 7回目 | 独立審査（opus・最終判定） | **APPROVE** | 本番が壊れる欠陥・記録の食い違い・受け入れ基準の未担保・退行のいずれも無し |

各回の指摘は**すべて対応済み**。詳細は下の節に記す。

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

## 独立審査（2027-01-02・2回目）

### 審査の名義について（正直な申告）

規約（ADR-1029）は `subagent_type: reviewer`・model opus の審査役が `VERDICT:` 行を返すことを求めている。本件では次の事実のため、**規約どおりの審査役は起動できなかった**。

- `.claude/agents/reviewer.md` は存在するが、このセッションは開始地点が作業場所の外（`/root`）だったため、プロジェクト用エージェントが読み込まれておらず `reviewer` 型を起動できなかった（起動を試みて拒否されたことを確認）。
- ADR-1029 の関所フック自体もこの端末には未導入（設定ファイルに登録が無く、記録の置き場 `~/.claude/review-gate/` も存在しない）。

PO 決定（2027-01-02）「独立審査の結果で進める（記録は正直に注記）」に基づき、**model opus の独立審査（読み取り専用）で代替した**。代用品を「審査役の記録」として装うことはしていない。

### 結果: `VERDICT: REQUEST_CHANGES on db50c51eeca80cf330755d7caf9608f499b51121 PR #6134`

観点1〜8（範囲逸脱・審査D3・SSOT・デザインシステム・受け入れ基準の網羅・判定の弱化・足さない約束・依存の追加）はいずれも合致と判定された。止めた理由は記録と番号、および自力で見つけた不一致3件。**指摘はすべて本審査者（Opus メインセッション）が現物で再確認してから直した**（報告を鵜呑みにしていない）。

| # | 指摘 | 再確認の結果 | 対応 |
|---|---|---|---|
| B1 | ADR 番号 1103 が衝突（main に `docs/adr/ADR-1103-retire-supplier-aliases.md` が既にある） | **事実**。`docs/adr/README.md` に ADR-1103 の行が2つ並んでいたことまで確認 | **ADR-1105 に振り直した**（ファイル名・本文・索引の再生成・design.md・recon.md・`docs/specs/inbox/README.md`・`frontend/src/pages/inbox/inbox.types.ts` のコメント）。仕入元側の ADR-1103 には触れていないことを grep で確認 |
| B2 | `process-artifacts gate` が赤（PR 本文の「触るファイル」に `frontend/src/pages/inbox/inbox.types.ts` が無い） | **事実**。手元の本文には足していたが、GitHub 側の本文へ反映し忘れていた | PR 本文を更新 |
| B3 | 設計書の「守り手」に実在しないパス4か所（`.test.ts` と書いたが実体は `.test.tsx` 等） | **事実**。バッククォート内のパスを機械で実在確認して判明 | 4か所を実ファイル名に直し、A3 の検証方法の記述も実装に合わせた。併せて design.md 内の全パスの実在を機械で確認 |
| F1 | POP 同期が `enabled` で囲われておらず、PC でも挙動が変わる | **事実**。`frontend/src/hooks/useHistoryLayer.ts` の効果が `navigationType` しか見ていないことをコードで確認 | 効果の先頭に `if (!enabled) return;` を追加。**試験8**（PC 幅で POP しても `selectedLeadId` が変わらない）で固定 |
| F2 | POP で別の会話に移ったとき `selectLead` の副作用が走らない | **事実**（意図どおり） | 「意図して『やらない』と決めたこと」として design.md に明文化 |
| F3 | 「←」経路だけカルテの覆いが残る（OS の戻るとの非対称） | **事実**。`backToList` が先に `setSelectedLeadId(null)` するため POP 同期が早期 return し `closeKartePanel()` に到達しないこと、覆いの条件（`frontend/src/pages/inbox/InboxPage.tsx:256`）が `selectedLeadId` を見ていないことを両方確認 | `backToList` で `closeKartePanel()` を呼んで揃えた。**試験9**で固定 |
| F4 | コメントの行番号ずれ（`:242` → 実際は `:244`）／本記録の A3 の表現が強い | **事実** | コメントを直し、A3 の検証方法を実装に合わせて書き直した |

### 追加した守り手が「本物か」の確認

試験8・試験9 は、**直しを一時的に外すと落ちること**を実際に確かめた（`Tests 2 failed | 7 passed`）。確認後は控えから復元し、`md5sum -c` でファイルが元どおりであることを検証している（2027-01-01 の「審査中に壊したコードがコミットされかけた」事故を繰り返さないため）。

---

## 独立審査（2027-01-02・3回目＝再審査）

2回目の指摘7件を直した版（HEAD `d039b46f287ec57556ae2309ab7c4314ba4a4e15`）に対する再審査。結果は **REQUEST_CHANGES**。7件のうち B1・B3・F1・F2・F3 は解消と判定され、B2 は「内容は解消・関所は GO 記録待ちで依然 fail」と判定された。止まった理由は次の2点で、**いずれも本審査者が現物で再確認してから直した**。

| # | 指摘 | 再確認の結果 | 対応 |
|---|---|---|---|
| N4 | **2回目に直したはずの「コメントの行番号ずれ」を、同じ PR が新しく作り込んでいた**（`frontend/src/pages/inbox/useInboxState.ts:243` の `（:830 付近）`。実際の自動選択の `useEffect` は `:857`） | **事実**。`:830` は別物（未読フィルタの中）であることを行を開いて確認 | `（:857 付近の useEffect）` に修正 |
| N1/N2 | **SSOT の守り手3本に抜け穴**。呼び出しの形に頼った正規表現のため `next.set("lead_id", ...)`・`sp.get('lead_id')`・`const 別名 = "lead_id"`・`"inboxLayer"` の直書きを素通りさせる | **事実**。6つの書き方を正規表現に当てて**4つが素通りする**ことを実地で確認した | **値で見る方式に作り替え**（`["']lead_id["']` / `["']inboxLayer["']` を数え、許可は `inbox.types.ts` の1件だけ）。`inboxLayer` の守り手も新設して4本にした |
| N7 | 本記録の見出しが `APPROVE` のままで、本文の `REQUEST_CHANGES` と矛盾 | **事実** | 見出しを「審査の経緯（時系列）」の表に置き換えた |
| N3/N5/N6 | 幅の行き来・絞り込み・除外/削除の経路に未整備が残る | **事実だが、いずれも現状は操作として到達できない**ことを確認 | `docs/handoff/mobile-history-back/design.md` の「便1.5 への宿題」に記録 |

### 作り替えた守り手が本当に塞いだかの確認

素通りしていた4つの書き方を**1つずつ実際に入れて、毎回1本落ちること**を確認した。確認のたびに控えから復元し、`md5sum -c` でファイルが元どおりであることを検証している。

副作用として、値で見るため `frontend/src` の `.ts`/`.tsx` では**コメント内にもこの値を書けない**。そのため `frontend/src/hooks/useHistoryLayer.ts` の JSDoc から値の例示を外した。既知の限界（引用符の無いオブジェクトのキー）も design.md に明記した。

---

## 独立審査（2027-01-02・4回目＝最終確認）

3回目の指摘を直した版（HEAD `c6c5ca9b57b6504d5a4b078396580d23e6f0e454`）に対する確認。N4・N1/N2・N7 の解消と、本番コードに退行が無いことは確認された（`Test Files 28 passed / Tests 234 passed / 0 failed`）。止まった理由は次の3点で、**いずれも本審査者が現物で再確認してから直した**。コードの挙動は変えていない。

| # | 指摘 | 再確認の結果 | 対応 |
|---|---|---|---|
| R1 | **`docs/handoff/mobile-history-back/recon.md` の file:line が5件ずれている**。しかも HEAD でも merge-base でも外れており「当時は正しかった」が成立しない | **事実**。5件とも `sed -n` で開いて確認（例: `frontend/src/pages/inbox/useInboxState.ts:755` は実際には `setPageIdFilter(value)`） | 5件を正しい行に直した。さらに**書いたあとに引用21件を機械で全数照合**し、相対ファイル名だけだった3件もフルパスに直した |
| R2 | 守り手の「既知の限界」の申告が不完全。テンプレートリテラル・URL の手組み・`state.inboxLayer` のドットアクセスなどが素通りする | **事実**。7つの書き方を正規表現に当てて実測 | **守り手を3形態に強化**（引用符＋バッククォート／`lead_id=` の手組み／裸の `inboxLayer`）。採用前に `frontend/src` 全体で誤検出 0 件を確認。※このとき「既知の限界」から引用符の無いオブジェクトのキーを落としてしまい、5回目で S1 として差し戻された |
| R3 | 宿題 N6 の根拠が事実と違う（「入口はスマホ以外の分岐の中だけ」は一括操作について誤り） | **事実**。一括の除外・削除は `frontend/src/pages/inbox/InboxConversationListMobile.tsx:161`・`:165`＝スマホ側の部品にある | 根拠を2通りに分けて書き直した。結論（会話を開いている間は一覧ごと隠れて到達しない）は `frontend/src/pages/inbox/InboxPage.css:1052` で裏取り。N3 の欄も「到達するが無害」と正確に書き直した |

### 強化した守り手の実測

素通りしていた書き方を1つずつ入れて確認した結果:

| 入れた書き方 | 落ちた検査 |
|---|---|
| `` `lead_id` ``（テンプレートリテラル） | 1本 |
| `"/lead-chat?lead_id=" + String(1)`（URL の手組み） | 1本 |
| `{ inboxLayer: true }`（裸の識別子） | 1本 |
| `"lead" + "_id"`（文字列の結合） | **0本**＝既知の限界として明記 |

確認のたびに控えから復元し、`md5sum -c` でファイルが元どおりであることを検証している。

---

## 独立審査（2027-01-02・5回目）

4回目の指摘を直した版（HEAD `34e4f7cf403f2c37d5337a79155561567bf169b2`）に対する確認。R1（引用33件の全数照合で問題0）・R3（宿題の根拠）・退行なし（`Test Files 39 passed / Tests 346 passed / 0 failed`）は解消と判定された。止まった理由は1点のみ。

| # | 指摘 | 再確認の結果 | 対応 |
|---|---|---|---|
| S1 | **4回目に明記していた「引用符の無いオブジェクトのキー」という限界を、書き直しのときに消してしまった**。`setSearchParams({ lead_id: String(id) })` と `new URLSearchParams({ lead_id: x })` は守り手5本すべてを素通りする | **事実**。実地で当てて素通りを確認。さらに `setSearchParams({ key: value })` の形は**この repo で現に3か所で使われている**（`frontend/src/pages/design-preview/DesignPreviewPage.tsx:63`・`frontend/src/pages/super-admin/AnalysisRulesPage.tsx:109`・`frontend/src/pages/super-admin/ViewerAccountsPage.tsx:485`。`setSearchParams({…})` を使うファイル数は4）＝便1.5 での現実的な再発経路 | **申告を戻すのではなく、穴そのものを塞いだ**。`setSearchParams` / `URLSearchParams` の引数内の `lead_id` を落とす6本目を追加。採用前に `frontend/src` 全体で誤検出 0 件を確認し、実際に入れて落ちることも確認（`Tests 1 failed | 11 passed`）。`lead_id:` だけで見る案は API 型・モック・生成物の12ファイルを誤検出するため採らなかった |

あわせて、5回目が付随で指摘した記録のずれも直した: 守り手の本数（4本→実際は6本）、「引用符を使わない言及は通る」の但し書き（`lead_id=` を含む言及は落ちる）、生成物の逃げ道が4本目には効かないこと。

**いま repo に現存する書き方のうち、残る限界は文字列の結合（`"lead" + "_id"`）のみ**。6回目の審査が、ほかにも素通りする形（`setSearchParams((prev) => ({ lead_id: x }))` の関数形・変数経由・入れ子のオブジェクト・`createSearchParams`）を実証したが、**いずれもこの repo に現存しない**（`setSearchParams\s*\(\s*\(` と `createSearchParams` はともに 0 件）。`lead_id` は API のフィールド名として裸で正当に使われる（`frontend/src/pages/inbox/useInboxState.ts:864`）ため、この族を完全に塞ぐことはできないと判断した。design.md の記述は「**既知の**抜け穴は塞いだ」と限定してある。

---

## 独立審査（2027-01-02・7回目＝最終判定）

**結果: `VERDICT: APPROVE on 161cb6c93764be0ba6ba9bc8064612f7d1ee1658 PR #6134`**

6回目の指摘（巻き添え削除）の解消を、`## ` 節の員数で機械的に確認された: 消える前の版 = **13**、削除後 = **12**、現在 = **13** で見出し一覧が消える前と完全一致。新たに消えた節・行は **0**。

そのほか合格と判定された点:

| 観点 | 結果 |
|---|---|
| 守り手の検出能力 | `beforeAll` で1回走査に変えても落ちていない。実ファイル900件＋合成1件で6本すべての検出を実測。空配列で黙って無力化する穴も無い（空なら1/2/3/6本目が落ちる） |
| 記録の数値 | `schema.d.ts` の `lead_id` 131件・引用符つき0・`lead_id=` 0・素朴案の誤検出12ファイル、いずれも再現一致 |
| 引用 | 6文書＋ADR-1105 のバッククォート引用 **82件、問題0**（行番号つき31件は中身まで照合。実在しない11件は外部リポジトリのパスで、外部事例の比較表の列） |
| 退行 | `Test Files 39 passed / Tests 347 passed / 0 failed`。F1 ガード・F3・試験8/9 すべて健在 |
| 受け入れ基準 | A1/A7/A8/A10 は現 HEAD の実ブラウザで緑。A9 は grep 0件。A2 のみ実機＝本番反映後と正直に申告 |
| CI | `process-artifacts gate`（GO 記録待ち）以外に赤なし |

審査中に HEAD が動いた点について: `8725ae152` → `161cb6c93` の移動は**本審査者（メインセッション）が行った ADR 番号の振り直し（1104→1105）と main 取り込み**であり、独立審査役の変更ではない（作業ツリー差分は開始時・終了時とも0件）。main が先に `docs/adr/ADR-1104-roles-single-shared-table.md` をマージしたため番号が衝突し、待っている間に振り直す必要が生じたもの。frontend の実装ロジックの変更は0。

### 次便への申し送り（7回目が挙げたもの。差し戻し事由ではない）

1. 4・5本目の守り手は `[]` を期待するため、単独では空コーパスでも通る。`beforeAll` に `expect(sources.length).toBeGreaterThan(0)` を足すと自証になる（1/2/3/6本目が守っているので現状は安全）。
2. `frontend/src/hooks/useFocusTrap.test.tsx` の C11 は 900 ファイルの走査を `it` 1本の中で既定5秒のまま行っており、負荷の高い端末で時間切れする（本PRが自分の試験に施した `beforeAll` 化が同じ効き方をする）。別ファイル・別便。
3. `.inbox-back-to-list` は2要素（`frontend/src/pages/inbox/InboxMessageThread.tsx:488`・`frontend/src/pages/inbox/InboxThreadHeaderMobile.tsx:128`）にあり、画面検査はスマホ幅で片方しか描画されない前提に乗っている。今は緑だが将来 strict mode で紛らわしくなりうる。

---

## 残っているリスク（正直な申告）

1. ~~画面検査がこの端末で走っていない~~ → **解消**。CI の実ブラウザで合格を確認した（HEAD `d039b46f2` の run。`vl-mobile-390` で `frontend/tests-e2e/visual-language/inbox-history-back.spec.ts:40` と `frontend/tests-e2e/visual-language/inbox-history-back.spec.ts:76` が ✓、`vl-tablet-768`／`vl-desktop-1280` で `frontend/tests-e2e/visual-language/inbox-history-back.spec.ts:94` が ✓。全体 `559 passed / 104 skipped / 0 failed`）。
2. **実機での前後比較が未実施。** 本番反映後でなければ測れない。コード上の原因（`replace: true` で履歴を積んでいないこと）は確定しているので設計判断には影響しない。
3. **スクロール位置は復元しない。** 一覧に戻ったとき先頭に戻る可能性がある。地雷を避けるため意図的に見送った。PO が気になると言った場合は、iOS 実機検証つきの別便で扱う。
