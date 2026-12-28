---
mode: handoff
---
# 実装カード: カルテの絵柄の画面検査に、待つ1行を足す

あなたは実装担当です。報告は日本語です。受領確認として、最初に「カードを受領」と出してください。

親: [design.md](./design.md) ／ 状態: カード作成済み（2026-12-28 Opus） ／ 担当: クラウドの Sonnet
読んだ節（docs/handoff/design-partner-card-ops/guards/）: 03-file.md・04-worktree.md

## 1. 作る
1. `bash scripts/new-worktree.sh release/karte-icon-test-wait` で場所を作り、その中で `git switch -C release/karte-icon-test-wait origin/release/karte-icon-test-wait` を流す。clone したままの場所で commit しない。
2. `./scripts/dev/executor-preflight.sh` を流す。GitHub の API と gh の名義だけで落ちる時は、報告に書いて続ける。
3. `frontend/tests-e2e/visual-language/inbox-single-column.spec.ts` の1424行目の直後に、design.md §3 の「待つ」1行だけを足す。ほかのファイルと行は変えない。

## 2. 測る（リポジトリの外の写し /tmp/karte で行う。写しは git archive で書き出す）
- 画面検査は `--project=vl-mobile-390 --retries=0 --workers=4`、環境変数 CI=true、対象の試験だけを `-g` で選ぶ。
- ブラウザは cdn.playwright.dev が 403 のため入らない。環境に最初からある /opt/pw-browsers の chromium_headless_shell-1243 を、自分の置き場の中で 1217 の名前のリンクにし、PLAYWRIGHT_BROWSERS_PATH で指す。別の配布元は使わない。
- K2: 直した版を `--repeat-each=150` で2回、合わせて300回流す。
- K3: 写しの `frontend/src/pages/inbox/InboxMessageThread.tsx` の498行目の class 名 `karte-toggle-btn` を別名に変え、3回流す。3回とも「待つ」の行で落ちることを見る。
- 続けて、作業場所で `inbox-single-column` の試験全部を同じブラウザで1回流す。

## 3. 出す
- K2 が 300 回全部合格し、K3 が 3 回とも落ちた時だけ commit し、この枝だけに送る。PR・コメントは作らない。
- commit の文は `test(e2e): カルテの絵柄の検査に描き替えを待つ1行を足す`。末尾に `Co-Authored-By: Claude Sonnet 5.6 <noreply@anthropic.com>` を付ける。

## 4. 守ること
- K2 で1回でも落ちた時、行番号や中身が違う時、K3 で落ちない時は、直さずに停止し、`BLOCKED:` と事実を書いて報告する。
- 見張りに止められたら言い換えず、`BLOCKED:` と止めた文の全文を書いて停止する。
- 1回の命令が10分を超えそうなら、背景で流してファイルに出し、終わりを待つ。段が終わるたびに1行出す。
- DB の道具 psql の語を Bash の命令に書かない。本番にはつながない。再帰と強制を合わせた消し方の命令は使わない。
- 推測を書かず、測った値だけを書く。

## 5. 最後の返事
K2・K3・全部の試験の数（合格・不合格・飛ばし）と生の出力の要所、commit の番号、変えた行の diff を書く。最後の行を「報告おわり」にする。

END OF CARD
