# アプリ内のチャット秘書（仕様書の表紙）

この文書は、アプリの中のチャットで AI に請求書や予定の作成を頼める機能の表紙です。

## 概要
- テナント001・004の画面に吹き出しの印を出す（PC はサイドメニューの左下、スマホは右下。PO 決定 2026-12-25）。押すとチャットの窓が開き、AI が秘書と営業事務をする。
- AI は下書きを作るだけ。利用者が「作る」を押したときに、今のアプリの機能で作る（PO 決定 2026-11-01）。
- あるべき姿: [ideal-state.md](ideal-state.md)（PO の言葉のみ）
- KGI: [kgi.md](kgi.md)

## なぜ既存の仕様書で足りないか
- 索引（docs/specs/README.md）に、利用者向けの AI チャットの仕様書が無いため。相談係 AI（ADR-1052）は保守用で、利用者向けではない。

## 境界
- 対象: 秘書の印とチャットの窓、AI の置き場（自社の本番サーバー内の専用の容器。今の秘書は prod1・Hermes のまとめ役＋係は見張りのサーバー prod2〈PO 決定 2026-11-30「1」〉）、名前を探す道、下書きの形、「作る」で今の機能を呼ぶ流れ、会社ごとの出し分け、使用量の記録、Hermes のまとめ役＋係への作り替え（PO 決定 2026-11-30「2」＝このテーマの延長として扱う）。作り替えても「AI は下書きだけ・作るのはアプリ」の線は変えない（ADR-1056・PO 決定 2026-11-01）。
- 対象外: 請求書・予定そのものの作りの変更（quote-invoice・予定の仕様のまま）。AI 会社との契約の約束の調査は 2026-11-01 に PO が禁じたが、2026-11-30 に PO が許可した（`docs/handoff/ai-assistant/requirements.md` Q12）。

## 関連
- ADR-1052（相談係 AI。保守用。本テーマとは別の道）、ADR-1024、ADR-1042、ADR-1004（使用量台帳）、ADR-1016（変わった合図）、ADR-027、ADR-144、ADR-067
- 本テーマの ADR: [ADR-1056](../../adr/ADR-1056-secretary-chat.md)

## ぶら下がる文書（子）
- [../../handoff/secretary-chat/recon.md](../../handoff/secretary-chat/recon.md)（現状の調べ）
- [../../handoff/secretary-chat/recon2.md](../../handoff/secretary-chat/recon2.md)（現状の調べ 第2回）
- [../../handoff/secretary-chat/design.md](../../handoff/secretary-chat/design.md)（設計 第3版）
- [../../handoff/secretary-chat/card-a.md](../../handoff/secretary-chat/card-a.md)・[card-b1.md](../../handoff/secretary-chat/card-b1.md)・[card-b2.md](../../handoff/secretary-chat/card-b2.md)（実装カード）
- [../../handoff/secretary-chat/external-cases.md](../../handoff/secretary-chat/external-cases.md)（外部事例 5W2H・ベクトル DB。要件定義と設計の外部事例欄に使う・2026-11-07）
- 秘書の「決まり帳」（育てる仕組み・2026-11-12 目標は PO 承認済み・設計審査済み・実装未着手）: [kgi.md](../../handoff/secretary-rulebook/kgi.md)・[recon.md](../../handoff/secretary-rulebook/recon.md)・[design.md](../../handoff/secretary-rulebook/design.md)・[research.md](../../handoff/secretary-rulebook/research.md)
- 秘書の「予定のカルテ」（予定の頼みで空いている必須の欄だけを順に聞く・2026-11-14 目標と設計は PO 承認済み・設計審査済み・実装は card.md から・ADR-1078）: [kgi.md](../../handoff/secretary-event-karte/kgi.md)・[recon.md](../../handoff/secretary-event-karte/recon.md)・[design.md](../../handoff/secretary-event-karte/design.md)。決まり帳の便3 と同じファイルを触るため、こちらを先に出す
- 秘書の声（返事を一人ずつ選んだ声で読み上げる・2026-11-17 目標は PO 承認済み・設計案・実装未着手・ADR-1080）: [kgi.md](../../handoff/secretary-voice/kgi.md)・[recon.md](../../handoff/secretary-voice/recon.md)・[design.md](../../handoff/secretary-voice/design.md)・[research.md](../../handoff/secretary-voice/research.md)
- 秘書の声の会話（話した言葉がその場で文字になるマイクと、Gemini Live の声の会話・2026-11-23 目標は PO 承認済み・設計審査中・実装未着手・ADR-1087）: [kgi.md](../../handoff/secretary-live/kgi.md)・[recon.md](../../handoff/secretary-live/recon.md)・[design.md](../../handoff/secretary-live/design.md)・[research.md](../../handoff/secretary-live/research.md)
- 秘書を Hermes Agent の「まとめ役＋係」へ作り替える案（設計案第2.11版・最初の試し〈便0〉は K1〜K9 合格の線で済み・便0 の後の PO 判断は 2026-11-30 に受領・このテーマの延長〈PO 2026-11-30「2」〉・本番の作り〈便1〉は設計前）: [requirements.md](../../handoff/ai-assistant/requirements.md)・[recon.md](../../handoff/ai-assistant/recon.md)・[design.md](../../handoff/ai-assistant/design.md)・[research.md](../../handoff/ai-assistant/research.md)
- 秘書の印を PC のサイドメニューの左下へ移す（2026-12-25 PO 承認済み）: [recon.md](../../handoff/secretary-sidebar-entry/recon.md)・[design.md](../../handoff/secretary-sidebar-entry/design.md)・[card.md](../../handoff/secretary-sidebar-entry/card.md)・[review-opus.md](../../handoff/secretary-sidebar-entry/review-opus.md)

## ステータス
- あるべき姿: PO 発言を転記（2026-11-01）
- KGI: PO 承認済み（2026-11-01「1」）
- 設計: 第3版（第2版への審査役の REVISE に全部答えた。再審査中）（2026-11-01・同じ AI の審査）
