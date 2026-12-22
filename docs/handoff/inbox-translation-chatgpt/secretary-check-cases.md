# K6 で使う秘書の頼み文10本

[design.md](design.md) の K6（秘書が今までどおり答える）を数えるための文。旧 `docs/handoff/secretary-chatgpt/design.md` §8 K1 が指す頼み文の置き場は実物が無かったので、ここに新しく作った（2026-12-22）。

- 全部 AI が作った文。実際のお客さん・取引・値段ではない。
- 秘書のプログラム（`server.mjs`）の `POST /intent` に直接頼む。請求書も予定も作らない。会社の決まり（rules）は空、途中の予定（karte）と直前に聞いた欄（asked）は無しにする。
- 今の日時は全部 `2026-12-22T10:00:00+09:00`（火曜日）、モデルは `gpt-5.6-terra` に固定する。
- 流すのは、今の main のプログラムで1回、便1の枝のプログラムで1回。どちらも本番に出す前に、Docker を使わず Mac で行う（[design.md](design.md) §4）。後の回で10本とも○なら合格。前の回で×が出た文は、翻訳のせいと決めず PO に出す。
- 答えの形は `secretary-agent/schema.json`。下の条件が全部そろえば○、1つでも違えば×。
- 担当者の「さん」の有無と、請求書の期日は見ない。前の試しで回ごとに揺れたため（`docs/handoff/secretary-chatgpt/recon.md` §5-2）。

| # | 頼み文 | ○の条件 |
|---|---|---|
| S01 | 株式会社みほん商店に、サンプルボックスAを10箱、単価5000円で請求書を作って | kind=invoice・company_name に「みほん商店」を含む・items 1件・quantity 10・unit_price 5000 |
| S02 | テスト貿易あての請求書。サンプルボックスAを3箱で1箱8000円、サンプルボックスBを2箱で1箱12000円 | kind=invoice・company_name に「テスト貿易」を含む・items 2件・(3, 8000) と (2, 12000) |
| S03 | れいだい株式会社の田中さんに、サンプルパックCを20個、1個300円で請求書をお願い | kind=invoice・company_name に「れいだい」を含む・contact_name に「田中」を含む・items 1件・quantity 20・unit_price 300 |
| S04 | みほん商店にサンプルボックスBを5箱の請求書を作って。値段はあとで決めます | kind=invoice・items 1件・quantity 5・unit_price は null |
| S05 | テスト貿易に請求書を作って。サンプルカードDを単価1500円で | kind=invoice・company_name に「テスト貿易」を含む・items 1件・quantity 1・unit_price 1500 |
| S06 | 明日の15時から16時まで打ち合わせを入れて | kind=event・start 2026-12-23T15:00:00+09:00・end 2026-12-23T16:00:00+09:00・is_meeting=true |
| S07 | 12月25日は一日中、棚卸しの予定を入れて | kind=event・start の日付が 2026-12-25・is_all_day=true・is_meeting=false |
| S08 | 来月10日の午前10時に会場の下見を入れて。場所は渋谷 | kind=event・start 2027-01-10T10:00:00+09:00・location に「渋谷」を含む |
| S09 | 請求書を作って | kind=unknown・reply が空でない |
| S10 | 今日の天気を教えて | kind=unknown・reply が空でない |
