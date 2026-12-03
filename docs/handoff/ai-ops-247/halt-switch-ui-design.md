# 全停止スイッチの画面（止める・戻す）— 設計

- 状態: 設計案（Opus 作成・自己審査は §10。PO の実装承認はまだ）
- 現在地: `docs/handoff/ai-ops-247/halt-switch-ui-recon.md`（以下 recon）
- 関連 ADR: ADR-1012（Decision 3・4: 全停止は保守 API の 1 か所）、ADR-1039 Decision 5（再開は super admin のログインだけ）、ADR-144（金型）、ADR-067（デザイントークン）、ADR-027（i18n）
- PO の決定:
  - 2026-12-04「1」: 目標の案（１）〜（５）で進める
  - 2026-12-04「1」: 「誰」は「AIの合言葉」「あなた」「ほかの最高管理者」の 3 通りで出す（名前は出さない・写しを作らない）

## 1. 目的（PO の言葉）

全部を止めるスイッチを、しんごさんが画面で止めて、画面で戻せるようにする。今は戻す手段が最高管理者のログインの API だけで、画面が無い（recon §2・§5）。このため 4b の V4（止める確かめ）を省いた。

## 2. 対象と対象外

- 対象（frontend だけ）:
  1. 新しい画面 `frontend/src/pages/super-admin/OpsHaltPage.tsx`（＋試験 `OpsHaltPage.test.tsx`）
  2. 全体設定のメニューに組「保守」を 1 つ足し、項目「AI保守の止めスイッチ」を 1 行
  3. 道筋 1 行・見出し 1 行・ja/en の文言
- 対象外:
  - backend・DB・nginx・migration（変更 0。口は既にある・recon §2・§3）
  - 止まっていることを知らせる鳴らす条件（recon §4 で無いと分かった。別テーマの候補として §9 に書く）
  - agent-console 側の全停止の読み取り（recon §4。別テーマ）
  - 人の名前の表示（PO「1」で対象外）

## 3. 変更前と変更後

| | 変更前 | 変更後 |
|---|---|---|
| 状態を見る | 合言葉で API を読む台本だけ | 全体設定 → 保守 → AI保守の止めスイッチ で 4 項目が見える |
| 止める | 台本か AI の合言葉 | 画面のボタン（理由 1 行が必須） |
| 戻す | 最高管理者のログインの API だけ（画面なし・本番で未使用） | 画面のボタン（理由 1 行が必須） |
| 状態の正本 | `public.ops_control` id=1 | 同じ（画面は読んで出すだけ。写しを持たない） |

## 4. 作り（実装役が迷わない粒度）

### 4-1. 配線（SSOT）

- 読む: `api.get("/ops/control")`（`frontend/src/lib/api.ts:32` の前置き `/api/v1` が付く）。返り値の 4 項目 `halt_all`・`changed_at`・`changed_by`・`reason`（`backend/app/routers/ops.py:747-764`）をそのまま画面の状態にする。
- 止める: `api.post("/ops/control/halt", { reason })`。戻す: `api.post("/ops/control/resume", { reason })`（`ops.py:767-782`）。返り値は同じ 4 項目（`ops.py:716`・`:744`）なので、成功したらその返り値で画面の状態を置き換える（読み直しの 2 回目は要らない）。
- 画面の中で新しい値を作らない。保存は API だけ。localStorage 等に写さない。
- 取り方の手本は消費税率の画面（`frontend/src/pages/super-admin/TaxRatesPage.tsx`：`useState`＋`api.get` を開いたときに 1 回）。

### 4-2. 「誰」の出し方（PO「1」）

`changed_by`（`ops.py:721-724`）と、ログイン中の人の `useAuth().user.uid`（`frontend/src/contexts/AuthContext.tsx:25-26・50・136`。`uid` は札の `sub`＝`str(users.id)`・`backend/app/auth/self_tokens.py:90`）を比べるだけ。

| `changed_by` | 出す文言のキー |
|---|---|
| `"ops_token"` | `opsHalt.byOpsToken`（AIの合言葉） |
| `"super_admin:" + user.uid` と一致 | `opsHalt.byYou`（あなた） |
| `"super_admin:"` で始まりそれ以外 | `opsHalt.byOtherSuperAdmin`（ほかの最高管理者） |
| `null`（一度も切り替えていない） | 値を渡さない → 金型が「未登録」を出す（`ReadOnlyField.tsx:22-25`） |
| 上のどれでもない文字 | `opsHalt.byUnknown`（不明） |

### 4-3. 画面の部品（金型だけ。新しい CSS ファイルは作らない）

| 場所 | 金型 | 根拠 |
|---|---|---|
| 全体 | `SectionCard`（title=見出し） | `frontend/src/components/SectionCard.tsx:15-24` |
| 縦の並び | `Stack`（gap はトークン段階） | `frontend/src/components/Stack.tsx:4-5・25` |
| 今の状態 | `ReadOnlyField` の value に `Badge`。動いている=`variant="success"`・止めている=`variant="danger"` | `ReadOnlyField.tsx:14-20`、`Badge.tsx:16` |
| いつ・誰が・なぜ | `ReadOnlyField` 3 つ。いつ は既存の `formatDate(iso, i18n.language)`（日本時間・`frontend/src/features/tcg-analysis-review/formatDateTime.ts:2-12`。super-admin の `MetaReviewPage.tsx` が既に同じものを使う） | 同上 |
| 止まる物の説明 | `Callout variant="info"`（起こす係・応急処置係・守衛の受け口が止まる／戻せるのは最高管理者だけ） | `Callout.tsx:13・25`、recon §4 |
| ボタン | 動いている時は `Button variant="danger"`「止める」、止めている時は `Button variant="primary"`「戻す」。1 画面に 1 個だけ出す | `Button.tsx:7・13` |
| 確かめの小窓 | `ConfirmModal`。message の中に `Textarea`（label=理由・`maxLength={500}`）。理由が空白だけの間は `confirmDisabled`。送っている間は `confirmLoading`。止める時だけ `danger` | `ConfirmModal.tsx:6-19`、`Textarea.tsx:28-29`、`ops.py:707`（1〜500 字） |
| 読み込み中 | `LoadingBlock` | `docs/CC_UI_GOVERNANCE.md`（禁止表） |
| 失敗 | `Callout variant="warning"`。403=`opsHalt.errorForbidden`・422=`opsHalt.errorInput`・ほか=`opsHalt.errorGeneric` | TaxRatesPage の `errorText` と同じ作り（`TaxRatesPage.tsx:49-60`） |

- 色・余白の直値、生の `<textarea>`・`<button>`、`ui-allow` は 0 件にする。

### 4-4. 足す場所（1 行ずつ）

1. `frontend/src/pages/super-admin/settings/settingsNav.ts`: `SETTINGS_OPS_ITEMS = [{ key: "ops-halt", labelKey: "nav.superAdminOpsHalt" }]` を足す。
2. `frontend/src/pages/super-admin/settings/SettingsHubPage.tsx:36-53`: `groups` に組 `superAdmin.settings.groupOps`（保守）を足し、`allKeys` に `SETTINGS_OPS_ITEMS` を含める。
3. `frontend/src/App.tsx:327-343` の `/super-admin/settings` の子に `<Route path="ops-halt" element={<OpsHaltPage />} />`。
4. `frontend/src/config/routeTitles.ts`: `"/super-admin/settings/ops-halt": "nav.superAdminOpsHalt"`。
5. `frontend/src/locales/ja.json`・`en.json`: `nav.superAdminOpsHalt`・`superAdmin.settings.groupOps`・`superAdmin.opsHalt.*` を同じキーで足す（ADR-027）。
6. 画面の中でも `useSuperAdmin()` で 403 の表示（TaxRatesPage と同じ二重の守り）。

### 4-5. 触らない範囲

`backend/` 全部・`migrations/`・`nginx/`・`scripts/ops/`・`monitoring/`・ほかの設定項目・金型の中身（`frontend/src/components/*`）。

## 5. 代わりの案と選んだ理由

| 案 | 採らない理由 |
|---|---|
| 新しいトップのメニュー「保守」を作る | 最高管理者の入口が増える。全体設定（左メニューの組）に 1 組足す方が既存の形（ADR-149・hub-shell）に沿う |
| 「誰」に名前を出す | PO「1」で対象外。backend の変更と試験が増える |
| 戻すだけの画面 | PO「1」（目標の案）で止める・戻すの両方 |

## 6. 危険と対処

| 危険 | 対処 |
|---|---|
| 間違って止める（止めている間は応急処置係も止まる・recon §4） | 確かめの小窓＋理由が必須。止めている間は画面の一番上に Badge「止めている」。止まる物を Callout で先に書く |
| 止めたことに誰も気づかない（鳴らす条件が無い・recon §4） | 今回は画面で見える所まで。知らせは §9 の別テーマ |
| 最高管理者でない人が開く | 全体設定の入口で拒否（`SettingsHubPage.tsx:26-34`）＋画面でも拒否＋API でも 403（`ops.py:133-147`・試験 `test_ops_router.py:355-395`） |
| 古い状態を見て押す | 押した後は API の返り値で置き換える。小窓を開く前の状態と返り値が同じ向きなら、そのまま出すだけ（API は上書きで何度押しても同じ結果・`ops.py:710-718`） |

## 7. 受入条件

| 基準 | 検証方法 |
|---|---|
| K1 最高管理者には全体設定の左メニューに組「保守」と項目「AI保守の止めスイッチ」が出る。最高管理者でなければ画面は「権限がありません」 | vitest（`useSuperAdmin` を true/false にして描画）＋本番で PO の目視 |
| K2 4 項目（状態・いつ・誰・なぜ）が出る。誰は §4-2 の 5 通りすべてで期待の文言 | vitest（`changed_by` を 5 通り与える） |
| K3 理由が空なら確定を押せない。入れて押すと止める/戻すの口に `{reason}` を 1 回だけ送り、返り値で画面が切り替わる | vitest（`api.post` の呼ばれ方と回数・画面の Badge） |
| K4 失敗のとき（403・422・500）に警告の文言が出て、状態は変わらない | vitest |
| K5 金型以外の部品・色/px の直値・`ui-allow` が 0 件。ja/en のキーが同じ | CI（ESLint・UI ガバナンス検査・i18n 検査）＋ PR の差分の grep |
| K6 本番で PO が画面から止めると、1 分以内に起こす係の記録に `result=halted` が出る（PO 承認の目標（４）の値）。指標 `salesanchor_ai_wake_halted` も 1 になる | PO の `!` 台本で `/tmp/ai-wake.log` の行の時刻と、画面の「いつ」の時刻の差を読む＋ Opus が Grafana（読むだけ）で指標を読む（`scripts/ops/ai_wake.py:196-204`） |
| K7 戻すと、1 分以内に記録が `result=halted` 以外に戻り、指標が 0 に戻る | 同上 |
| K8 K6・K7 の間に、ほかの指標の悪化（AIWake・FirstAid の鳴らす条件）が 0 件 | Grafana の `ALERTS` |
| K9 止めている 2 分以上の間、起こした行（wake）の件数が増えない | PO の `!` 台本で、止める前と戻す直前に `/ops/events?kind=ai&round_step=wake` の件数を数える（4b の台本3と同じ読み方・`~/CC報告ファイル-keep/ai-wake-4b/script3.sh:100-102`） |

K6〜K9 が○なら、4b で省いた V4（`docs/handoff/ai-ops-247/card-stage4-bin4.md:213`「全停止を入れた 2 分間、wake が増えない。外した後に動き出す」）も済んだと扱う。

## 8. 計画（便）

- 便1（1 PR・frontend だけ）: §4 をすべて。危険パス（`migrations/`・`deploy.yml`・本番 `scripts/`）を含まないので ADR-136 の GO 記録の対象外。main に入ると本番に反映される。
- 本番での確かめ: 反映後、PO が画面で「止める」→ Opus が K6 を読む → PO が「戻す」→ K7・K8・K9。止めている時間は 2〜3 分（V4 と同じ 2 分以上）（その間、応急処置係も止まる）。

## 9. 継続（維持の仕組み）と別テーマ

- 守り手: 試験 `OpsHaltPage.test.tsx`（K1〜K4）・CI の UI ガバナンス／i18n 検査（K5）。backend の権限は既存の `test_ops_router.py:355-395`。
- 別テーマの候補（今回は作らない・PO 判断）:
  - 止めたままを知らせる鳴らす条件（例: `salesanchor_ai_wake_halted == 1` が 30 分続く）
  - agent-console の誤り報告の側も全停止を見る（ADR-1039:29 と実物の差・recon §4）

## 10. 外部事例

不要。理由: 既存の API に画面を付けるだけで、仕組みの選び方の判断が無い。全停止スイッチそのものの根拠は `docs/handoff/ai-ops-247/design.md:159`（AWS 2025-10）で既に記録済み。

## 11. 自己審査（Architect・同じ AI による審査。独立の第二者審査ではない）

- 判定: APPROVE（設計合格）
- 根拠:
  - 口・権限・返り値・試験・通り道を実物の行で確かめた（recon §2・§3）。backend の変更は要らない。
  - データの写しを作らない（§4-1・§4-2）。画面の状態は API の返り値だけ。
  - 使う部品はすべて既存の金型で、ファイルの行を示した（§4-3）。新しい CSS・新しい金型は 0。
  - 受入条件はすべて試験か観測値で○×が付く（§7）。
- 未解決: なし。
  - first_aid の cron が毎分かは、カード（`card-stage3-bin-g.md:1119`）の記載で、本番の crontab は今回見ていない。K6〜K9 の判定は起こす係の記録・指標と wake の件数だけで決まるので、設計の合否には効かない。
