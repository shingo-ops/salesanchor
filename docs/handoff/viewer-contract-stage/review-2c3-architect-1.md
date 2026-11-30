# 審査 便2-2c3 振込先の登録の欄（設計の審査役・1回目）

- 同じ会社の AI どうしの審査（設計の審査役 architect）。読むだけで、製品のコード・DB・本番には触っていない。
- 審査した物: origin/release/viewer-contract-bin2-2c2c-card `edae5bdee` の docs/handoff/viewer-contract-stage/design.md §3-4f（:449〜:509）と docs/handoff/viewer-contract-stage/card-2-2c3.md。
- 照らした物: origin/main `1e235c7d0`。

## 判定: REVISE

1. 見張り（trg_payment_method_version_guard）は D6・D7 の UPDATE をそのまま通す。P1〜P10 の数・理由コードの数と形・金型の props も origin/main と合う。
2. ただし D8 は「取引を戻したあと」に行を読み直すが、会社の文脈（app.tenant_id）は取引の中で SET したもので、戻すと消える。本番の接続（RLS が当たる役）では読み直しが行を見つけられず、古い id への DELETE が 409 ではなく 404（か誤り）になる。
3. CI の実 PostgreSQL の試験は表の持ち主の役で動くので RLS が当たらず、このずれを見つけられない。カードの D8 と K3 を直せば作れる。

## R（直さないと壊れる）

### R1 D8 の0行判定を、取引を戻したあとも会社の文脈がある状態で読む

- 事実:
  - 会社の文脈は `SET search_path`・`SET app.tenant_id` を get_current_tenant の中で流して作る（origin/main backend/app/auth/dependencies.py:278・:281）。SET LOCAL ではないが、PostgreSQL の SET は取引の中で流したあと取引を戻すと元に戻る（PostgreSQL 16 の文書 SET の節）。さらに AsyncSession は取引の終わりで接続をプールに返すので、次の文は別の接続になりうる（同 dependencies.py:368〜:386 の reset_tenant_context の説明）。
  - 振込先の3表の RLS は `tenant_id = current_setting('app.tenant_id', true)::INTEGER`（origin/main backend/app/services/tenant.py:2669〜:2680）。表は ENABLE だけで FORCE は無い（同 :2416〜:2418。FORCE は :2430 の message_translations だけ）。アプリの役 salesanchor_app は NOBYPASSRLS（migrations/20260605_030000_create_salesanchor_app_role.sql:7）。
  - D7（card-2-2c3.md:19）は UPDATE の前に今の版かを確かめないので、古い id への DELETE は必ず D8（card-2-2c3.md:20）を通る。D6 も同時に直したときは D8 を通る。
  - 前例: rollback の直後に reset_tenant_context を呼んでから読み直す（origin/main backend/app/routers/tenant_commission_settings.py:109〜:110）。
  - CI の実 PostgreSQL の試験は RLS_ADMIN_DATABASE_URL（jarvis。.github/workflows/test.yml:238・:242）で、表を作った役。表を作った役には FORCE の無い RLS は当たらない。jarvis が超ユーザーかは未確認。test_invoice_totals_pg.py も同じ道（backend/tests/test_invoice_totals_pg.py:38・:315・:326）。
- 壊れ方: 本番で古い id の DELETE（二度押し・別の人が直したあと）は、読み直しが0行になり 404 not_found:payment_method を返す。接続の app.tenant_id が空の文字なら `''::INTEGER` の誤りで 500 になりうる（どちらになるかは未確認）。設計 §3-4f（design.md:461）の「古い版なら 409」と食い違い、画面は「誰かが直した」を「見つからない」と伝える。CI は通るので気付けない。
- 直し方:
  - card-2-2c3.md:20（D8）を次に替える: 「取引を戻した直後に `await reset_tenant_context(db, tenant_id)` を呼び、そのあと同じ表で `SELECT id FROM 一覧 WHERE id = :id` を読む（前例 backend/app/routers/tenant_commission_settings.py:109〜:110）」。D9（card-2-2c3.md:21）の rollback のあとにも同じく reset_tenant_context を呼ぶ、と1文足す。
  - card-2-2c3.md:119（K3）に足す: 「試験は router の関数を呼ぶ前に set_tenant_context(db, 948) を流す。古い id への DELETE が 409 になったあと、同じ session で `SELECT current_setting('app.tenant_id', true)` が '948' であることを確かめる（試験の役には RLS が当たらないため、文脈が戻っていることを値で確かめる）」。
  - design.md:461 の末尾に「読み直しは取引を戻したあと会社の文脈を設定し直してから行う」と1文足す。

## L（軽い指摘。直さなくても作れる）

- L1 K3 の別の会社の試験（card-2-2c3.md:119）: 一覧の id は会社ごとのスキーマの SERIAL（tenant.py:1265）なので、949 に行を入れると 948 の id と同じ番号の行が 949 にでき、404 にならない。「949 には一覧の行を入れない」か「949 の最大の id より大きい 948 の id を使う」と書く。
- L2 カード §3 手順1（card-2-2c3.md:132）の「ブランチが origin にあれば git merge」は、クラウドの決まり（scripts/agent-hooks/cloud/rules.md の作業場所の項。merge を使わず git switch -C <枝名> origin/<枝名>）と食い違う。クラウドに渡すカードなので switch -C の形に替える。
- L3 D9（card-2-2c3.md:21）の SQLSTATE の読み方は前例がある: backend/app/routers/super_admin_tax_rates.py:58〜:60（sqlstate か pgcode）と backend/app/services/tcg_distribution_svc.py:748〜:750（さらに `orig.__cause__` の sqlstate）。前例を指すと K5 の報告の迷いが減る。
- L4 D15（card-2-2c3.md:32）と design.md:479 の「useApiCache で一覧の鍵を無効にする」: useApiCache には fetch・read・update・write しかなく無効にする道が無い（frontend/src/lib/query/apiQuery.ts:119〜:131）。無効にするのは useInvalidateApi（同 :105）。どちらを使うかを書く（cache.fetch で取り直すか useInvalidateApi か）。
- L5 Callout は title が必須（frontend/src/components/Callout.tsx:19）。Wise の注意書きの見出しの文言キーを D18 の paymentMethods に1つ足すと書く。
- L6 ConfirmModal は default export（frontend/src/components/ConfirmModal.tsx:21）。ほかの金型は名前付きの export。import の形の取り違えは tsc が止めるので軽い。

## 見る点ごとの結果

### (1) D6・D7 の SQL と見張り

- 見張りの本文: origin/main backend/app/services/tenant.py:1351〜:1404。
- UPDATE で断られる列は id・tenant_id・region・method_type・display_name・created_at だけ（:1371〜:1378）。updated_at と updated_by_user_id は見ていない。設計の本文も「sort_order・is_active・updated_by_user_id・updated_at は直せる」と書く（origin/main docs/handoff/invoice-create-portfolio/design.md §3-8・:182）。D6・D7 で updated_at・updated_by_user_id を変えるのは通る。
- superseded_by_id と同時に updated_at・updated_by_user_id を入れる D6: 断るのは superseded_by_id と deleted_at を1つの UPDATE で両方入れるときだけ（:1385〜:1388・:1390〜:1392）。D6 は superseded_by_id だけを入れるので通る。指す先の確かめ（:1393〜:1401）は、D6 が先に新しい行を INSERT（SERIAL で id が大きい・同じ region と method_type・今の版）しているので通る。
- D7 は deleted_at だけを入れ、WHERE で superseded_by_id IS NULL を確かめるので、:1385〜:1388 を通る。
- 新しい版の詳細の INSERT は trg_payment_detail_immutable（:1331〜:1349）が親の今の版を確かめる。D6 は親（新しい行）を先に INSERT するので通る。
- 既存の試験も同じ形の UPDATE を通している（backend/tests/test_invoice_totals_pg.py:211〜:217）。

### (2) D8 と D9

- D8: R1 のとおり。読み直しの条件（id だけで読み、無ければ 404・あれば 409）そのものは正しい。
- D9: 見張りの RAISE EXCEPTION は SQLSTATE を指定していないので既定の P0001（tenant.py:1341〜:1346・:1362〜:1401。設計 §3-8 にも「SQLSTATE は既定の P0001」）。P0001 のあとは取引が使えないので rollback が要る点はカードどおり。rollback のあとは何も読まずに 409 を返すので、文脈が消えても答えは変わらない（R1 では揃えるために reset を足すよう書いた）。

### (3) D13 の数と理由コードの形

| 物 | origin/main の数 | 足したあと |
|---|---|---|
| API_ERROR_REASON_KEYS（frontend/src/lib/apiErrorReason.ts:11〜:43） | 31 行 | 32 |
| NOT_FOUND_TARGET_KEYS（同 :61〜:129） | 67 行 | 68 |
| apiErrorReason.test.ts の `toBe(31)`（:76）・`toBe(67)`（:89） | 各1 | 32・68 |
| test_api_error_reason_sync.py の一覧（:41〜:73。"payment_method" は :66）と `== 67`（:85・:86） | 31 個・2 | 32 個・68 |

- 形: 表の行の読み取りは `^\s+([a-z0-9_]+): "apiError\.[A-Za-z0-9]+",?$`（test_api_error_reason_sync.py:18）と `^\s+([a-z0-9_]+): "apiError\.notFoundTarget\.\1",?$`（:20）。`payment_method_stale: "apiError.paymentMethodStale",` と `payment_method: "apiError.notFoundTarget.payment_method",` はどちらも合う。
- サーバー側の突き合わせ（:76〜:79・:88〜:93）は backend/app の .py に `"payment_method_stale"` と `"not_found:payment_method"` があることを求める。新しい router に両方が入るので通る。origin/main の backend/app と frontend/src には今どちらも0件（git grep で数えた）。
- 画面側の試験（apiErrorReason.test.ts:47〜:57・:93〜:105）は ja.json と en.json に apiError.paymentMethodStale と apiError.notFoundTarget.payment_method の文があることを求める。D13 が足すと書いている。

### (4) §0-3 の P1〜P10（origin/main `1e235c7d0` で数えた）

| # | 期待 | 数えた結果 |
|---|---|---|
| P1 topics.py | 1 | 1 |
| P2 main.py | 1 | 1 |
| P3 TenantProfilePage.tsx | 1 | 1 |
| P4 apiErrorReason.test.ts `toBe(31)` | 1 | 1 |
| P5 apiErrorReason.test.ts `toBe(67)` | 1 | 1 |
| P6 test_api_error_reason_sync.py `== 67` | 2 | 2 |
| P7 ja.json `"paymentMethods": {` | 0 | 0 |
| P8 backend/app/routers/ `invoice-payment-methods` | 0 | 0（当たるファイル0） |
| P9 tenant.py `trg_payment_method_version_guard` | 2 | 2 |
| P10 backend/tests と migrations の 948・949（git grep -E -w） | 0 と 0 | 0 と 0（当たるファイル0） |

全部一致。

### (5) 実 PostgreSQL の試験の準備

- bootstrap_tenant_schema（backend/tests/rls_bootstrap.py:370〜:427）は、スキーマを消してから create_tenant_schema（tenant.py）で作り直す（:417〜:418）。3表（tenant.py:1264〜:1326）と見張りの関数3つ・見張り6つ（:1331〜:1434）は tenant.py の同じ文で作られる。
- 既存の試験 backend/tests/test_invoice_totals_pg.py が同じ準備のあとに3表へ INSERT し、superseded_by_id の UPDATE を流している（:62〜:90・:211〜:217）。準備で表と見張りができることは既存の試験で確かめられている。

### (6) 画面の金型と props

| 金型 | ある場所 | カードの使い方との照合 |
|---|---|---|
| SectionCard | frontend/src/components/SectionCard.tsx:15〜:24 | title・actions・children。合う |
| Tabs | Tabs.tsx:37〜:47 | items・activeKey・onChange。合う |
| Modal | Modal.tsx:25〜:34 | open・onClose・title・footer・children。合う |
| ConfirmModal | ConfirmModal.tsx:6〜:21（default export） | open・title・message・danger・onConfirm・onCancel・confirmLoading。合う（L6） |
| Select | Select.tsx:117〜:124 | options・label・error と select の属性（disabled を含む）。合う |
| TextField | TextField.tsx:23〜:32 | label・error と input の属性（type="number" を含む）。合う |
| Textarea | Textarea.tsx:20〜:29 | label・error と textarea の属性。合う |
| Toggle | Toggle.tsx:12〜:16 | checked・onCheckedChange・disabled・id。label は無いので外側の label で名前を付ける D15 と合う |
| Callout | Callout.tsx:13〜:22 | variant に 'info' がある。title が必須（L5） |
| Button | Button.tsx:7・:25〜:38 | variant は primary・secondary・ghost・danger・outline・tab。D16 の「既存の値から選ぶ」と合う |

- 通信: api.get・post・put・delete がある（frontend/src/lib/api.ts:292〜:303）。delete は 204 で undefined を返す（:179・:262）。useApiQuery はある（apiQuery.ts:52）。useApiCache の使い方は L4。

### (7) 粒度

- 新しく作る9・直す8（card-2-2c3.md §1）。口4本と画面3ファイルを1便で作るが、型・決まり・口・試験の形はどれも前例（issuer_profiles.py・issuer_rules.py・IssuerProfileSection.tsx・test_invoice_totals_pg.py）があり、表・見張りは変えない。R1 を直せば1枚のカードで作れる大きさと判断する。

## 直した記録（Opus・2026-11-30）

- R1: card-2-2c3.md の D8・D9 に「取引を戻した直後に reset_tenant_context を呼ぶ」を足した。K3 に set_tenant_context(db, 948) と current_setting の値の確かめを足した。design.md §3-4f の0行の項に「読み直しは会社の文脈を設定し直してから」を足した。reset_tenant_context と set_tenant_context は origin/main backend/app/auth/dependencies.py:368・:306 にある。
- L1: K3 に「949 には一覧の行を入れない」を足した。
- L2: 手順1を git switch -C の形に替えた。
- L3: D9 に前例2つを足した。
- L4: D15 と design.md を useInvalidateApi（apiQuery.ts:105）に替えた。
- L5・L6: D15 に Callout の title の文言キーと ConfirmModal の default export を書いた。
- 直しは審査の指示どおりの文の追加だけ。2回目の審査は、この PR のマージ前の審査役（reviewer・opus）で行う。
