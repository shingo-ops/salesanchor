# ChatGPT の会社のデータの扱い（2026-11-30 調べ・PO「1」で調べを許可）
読み方: WebSearch（openai.com・help.openai.com に限定）の結果に出た OpenAI 公式ページの記述。ページ本体を直接開いての照合はしていない。

## 契約の種類（事実・repo）
- PO の ChatGPT は無料プラン（試しの間）: docs/adr/ADR-1087-secretary-live-voice.md:46
- 個人の契約を会社のサーバーで使ってよいかは PO が決める: docs/adr/ADR-1058-ai-job-assignments.md:38

## 個人の契約（Free / Plus / Pro）
- 学習: 既定では学習に使われることがある。設定「Improve the model for everyone」を切るか、Privacy Portal で止められる。Codex にも同じ設定が効く。Codex の「Include environments」は別の設定。良い/悪いの印を押すと、その会話は学習に使われることがある。
  https://help.openai.com/en/articles/5722486-how-your-data-is-used-to-improve-model-performance
  https://help.openai.com/en/articles/7730893
- 残る期間: 消した会話は 30 日以内に消される（法律・安全の理由の例外あり）。
  https://help.openai.com/en/articles/7039943-chatgpt-data-usage-faq
  https://help.openai.com/en/articles/6378407-deleting-your-chatgpt-account
- 裁判の保全命令: 2025-09-26 に終了し、30 日に戻った。2025-04〜09 の一部は法的保全で残る。
  https://openai.com/index/response-to-nyt-data-demands/
  https://openai.com/index/fighting-nyt-user-privacy-invasion/

## 会社の契約（Business）
- 学習: 既定で学習に使わない（Codex を含む）。
- 残る期間: 管理者が決められる。消した会話は 30 日以内に消される。
  https://help.openai.com/en/articles/8798634-managing-data-sharing-and-privacy-in-chatgpt-business
  https://openai.com/enterprise-privacy/

## 未確認
- Codex CLI（ログインで使う道）から送った頼みが、OpenAI 側に何日残るか。公式の記述を見つけていない。
- Business の値段。
- 個人の契約を会社の仕事に使うことが利用規約で許されるか。
