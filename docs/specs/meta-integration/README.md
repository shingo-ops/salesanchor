# Meta 連携（Facebook・Instagram・WhatsApp・広告） 仕様書（表紙）

> この文書は何か（専門用語なしの1行）:
> Facebook・Instagram・WhatsApp・Meta の広告をアプリにつなぐときの、目指す形と順番と合格の見方をまとめた表紙。

- あるべき姿（PO の言葉のみ・正本）: [ideal-state.md](./ideal-state.md)
- KGI（合格の見方）: [kgi.md](./kgi.md)
- ステータス: 段1（WhatsApp の送受信＋広告フォームのリード）の KGI を PO 承認（2026-11-30）。WhatsApp は、顧客・管理者・担当者が参加する専用グループを中心にする方針を PO が合意（2026-12-16）。Groups API の必須条件と現行実装を照合した recon を開始した。実装開始は、Meta 側の利用資格・招待テンプレート・実機Webhookを確認してからとする。グループの業務ルールのうち、参加前の表示・即参加・退会・担当変更時の手動管理・最初の担当者への自動の招待・新規リード画面のボタン・オーナーが複数いる時の選び方・受信箱に出す時点・未参加の人への送り直しを PO が決定（2026-12-22、design §9）。自動の招待は1グループ1回・1通ごとのツールのアイコンと担当者名・参加後の返事はグループへ・担当者を不在にしないことを PO が決定（2026-12-23、design §9-2）。担当者を必ず入れる範囲・「参加者を招待中」を消す時・退会後の返事・グループを持つ登録の削除と統合・G3 の合否の見方を PO が決定（2026-12-24、design §9-3）。PO への残りの確認は、グループを終わらせられる人と、担当者であるスタッフの登録を消す時の扱い（design §3 の P13）。

## 子文書（この仕様書にぶら下がる文書）
- この仕様書を作ったときの記録: [recon](../../handoff/meta-integration-spec-bin1-kgi/recon.md)・[design](../../handoff/meta-integration-spec-bin1-kgi/design.md)
- WhatsApp グループの recon・design: [recon](../../handoff/meta-integration-whatsapp-groups/recon.md)・[design](../../handoff/meta-integration-whatsapp-groups/design.md)
- 過去の調べ（WhatsApp・2026-10）: [../../handoff/whatsapp-intake/README.md](../../handoff/whatsapp-intake/README.md)

## 関連 ADR
- ADR-024・ADR-025・ADR-041・ADR-026（Meta 連携の整備・運用・権限）
- ADR-1044（LP は Meta 申請用）
- ADR-1055（Meta 審査用のログインのスイッチ What 11）
- ADR-095（多チャネル取り込みは未設計 の記載）・ADR-098（電話番号の正規化）

## 境界（他テーマとの取り決め）
- 会話の表示と送信の画面は受信箱（[../inbox/README.md](../inbox/README.md)）が正本。本テーマは「Meta から届く・Meta へ出す」の道だけを決める。
- リード・会社・商談のつながりは取引フロー（[../transaction-flow/README.md](../transaction-flow/README.md)）が正本。広告フォームから作るリードもその決まりに従う。
- LINE・Discord の連携は対象外。

## 維持の仕組み
- 守り手: 人手で守る。本テーマのファイル変更は PR＋PO 承認のみで、ideal-state.md は PO の言葉だけで書き、Planner・Generator は書き換えない。仕様書の中身を機械で照らす関所はまだ無いため。
- 対象: 段の順番・KGI の数字が、PO の承認なしに変わること。
