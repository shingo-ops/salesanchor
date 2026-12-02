# recon — Meta 連携 段1の送り事項の答えを仕様書へ入れる

> この文書は何か（専門用語なしの1行）:
> PO が答えた5つの問いを仕様書に入れる前に、答えの原文と出どころを確かめた記録。

親: [../../specs/meta-integration/README.md](../../specs/meta-integration/README.md)
基準: origin/main 61bde2b016d38198e2a399904edf98270ff07f06（2026-12-02）

## 1. 既存 ADR の検索
- 段1の KGI を入れた前の PR の記録: [../meta-integration-spec-bin1-kgi/recon.md](../meta-integration-spec-bin1-kgi/recon.md) §1（WhatsApp の送受信を決めた ADR は無い）。今回は答えの記録だけで、新しい判断は無い。
- リアクションの今の仕組み（Discord 用）:
  - `migrations/20260927_100000_create_meta_message_reactions.sql:52`（reactor_discord_user_id が NOT NULL）
  - `backend/app/routers/discord_reactions.py:6`（送る・取り消すは Discord API を呼ぶだけ）
  - `frontend/src/pages/inbox/MessageReactionBadges.tsx:2`（吹き出しの下端に出す）
  - `backend/app/services/meta_graph.py:52`（Instagram のリアクションは受け取る設定がある）
  これは問5の前提の事実で、作り方は次の便1-A の recon で細かく調べる。

## 2. PO の答えの出どころ
- 2026-11-30〜12-02 の会話。原文は ideal-state.md §4 にそのまま写した。
- 問2 は一度「2」と答えた後、PO が作業を止めて言い直した。言い直した方を答えとし、両方を書いた。

## 3. Meta 公式の確かめ（meta_devtools MCP の文書読み取り）
- Service messages（送れる種類・24時間の窓・同意）
- Reaction messages（30日・error 131009・送ったの知らせだけ）
- messages webhook reference（BSUID）
- Lead Ads（leads_retrieval・pages_manage_ads の審査・開発モードの制限）
