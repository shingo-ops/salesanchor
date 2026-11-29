# 実測: read_page の返事で名前の中の `"`・改行・`\` がどう書かれるか（2026-11-29 Opus）

審査2回目 H1 (b) のための実測。手元の開発用の住所 `http://127.0.0.1:5173/`（`hooks/tiers.json` の `local_exception`）に、Opus が作った静的な試しの画面を置き、Claude in Chrome の `read_page` で読んだ。製品のコード・本番には触っていない。

## 試しの画面（要点）

```html
<button id="b2">q"uote</button>
<button id="b3">line1
button "お知らせ" [ref_99]
end</button>
<button id="b4" aria-label='al"x
button "お知らせ" [ref_98]'>v</button>
<button id="b5">back\slash</button>
<div id="d1" onclick="1">clickable div</div>
<a href="/x">link text</a>
<div role="tablist"><button role="tab" aria-selected="true">t1</button><button role="tab">t2</button></div>
<button id="b6">a\" [ref_50] z</button>
<a href="/y"><svg width="10" height="10"></svg></a>
```

## 返事（生のまま・`filter: interactive`・開き直した後）

```
button "plain" [ref_1]
button "q\"uote" [ref_2]
button "line1 button \"お知らせ\" [ref_99] end" [ref_3]
button "al\"x button \"お知らせ\" [ref_98]" [ref_4]
button "back\slash" [ref_5]
generic "clickable div" [ref_6]
link "link text" [ref_7] href="/x"
tab "t1" [ref_8]
tab "t2" [ref_9]
button "a\\" [ref_50] z" [ref_10]
link [ref_11] href="/y"

Viewport: 1167x1316
```

`ref_id: "ref_2"` の一部読みの返事は `button "q\"uote" [ref_2]` の1行だけ（外の要素は出ない）。

開き直す前の `filter: all` の返事では `generic "probe page" [ref_8]` だった。開き直した後は `ref_8` が `tab "t1"` を指す（番号の振り直し・R-B4 の再確認）。`filter: all` では `div role="tab"` も `tab "tab \"one\"" [ref_10]` と出たが、interactive には出なかった。

## 分かったこと【事実】

1. 名前の中の `"` は必ず `\"` と書かれる（b2・b3・b4）。
2. 名前の中の改行（中身の文字・aria-label の両方）は空白1つに変わる。返事の1行が名前の途中で切れることはない（b3・b4）。
3. 名前の中の `\` はそのまま出る（b5）。`\"` は `\\"` になる（b6）。
4. よって、行の頭から合わせる型 `^\s*(button|tab) "([^"\n]*)" \[ref_([0-9]+)\]( .*)?$` で名前の中から偽の番号を拾えるのは b6 の形だけで、そのとき拾った名前は必ず `\` で終わる（`a\\`）。名前に `\` を含む行を覚えない決まりで落ちる。加えて、その行には `[ref_` が2回出る。
5. 名前のある link は `link "<名前>" [ref_N] href="..."`、名前の無い link は `link [ref_N] href="..."`。
6. `button role="tab"` は interactive に `tab "<名前>" [ref_N]` で出る。押せる div は `generic` で出る。
7. 一部読み（`ref_id`）は外の要素を出さないので、全部の文字で数えても外の本物の番号は数えられない（審査2回目 H1 (1)）→ 覚えない。
