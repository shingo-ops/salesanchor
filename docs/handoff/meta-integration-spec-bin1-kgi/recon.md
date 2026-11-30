# recon — Meta 連携の仕様書づくり（段1 KGI の保存）

> この文書は何か（専門用語なしの1行）:
> Meta 連携の仕様書を作る前に、今どこに何があるかを確かめた記録。

親: [../../specs/meta-integration/README.md](../../specs/meta-integration/README.md)
基準: origin/main 26b6fd07057a47c084c54e9e3e86a375cf1d0a04（2026-11-30）

## 1. 既存 ADR の検索
- 検索: `git grep -i -l whatsapp origin/main -- docs/adr` → ADR-024・ADR-049・ADR-064・ADR-068・ADR-095・ADR-098・ADR-108・ADR-140 が当たった。
- docs/adr/FEATURE-INDEX.md:79 の Meta の行は ADR-024・025・041・026・016・017・018・019・037 を指す。仕様書の欄は「-」（仕様書なし）。
- WhatsApp の送受信や広告フォームのリードを決めた ADR は見つからなかった。docs/handoff/whatsapp-intake/README.md:52 に、ADR-095:101 で多チャネルの取り込みは未設計、と書かれている。

## 2. 仕様書の今の状態
- docs/specs/README.md:80 は「Meta（FB/IG）連携 | （仕様書未作成・関連: ADR-024, 025, 041, 026） | 未」。
- docs/specs/meta-integration/ は無かった（`ls` で確認）。

## 3. PO の言葉の出どころ
- docs/handoff/whatsapp-intake/README.md:8 「メッセージの送受信がしたい」
- docs/handoff/whatsapp-intake/README.md:10 「そうじゅしんどちらも複数顧客で実現できるか？」
- 2026-11-21・2026-11-23 の決定: Opus の覚え書きにだけある。会話の原文と照らしていないので、ideal-state.md では「」を付けずに書いた。
- 2026-11-30 の会話: 段1 KGI の下書きに「1」、続けて「whatsappはリアクションも送れるを追加」。

## 4. 型にする見本
- docs/specs/inventory-management/dropship-procurement/ の README.md・ideal-state.md・kgi.md の3つの形。
- docs/STANDARD-WORKFLOW.md:30（§1.5 あるべき姿の正本の決まり）と :43（§1.6 親子リンクと1行の説明）。
