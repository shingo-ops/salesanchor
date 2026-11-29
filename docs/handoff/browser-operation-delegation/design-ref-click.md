# 設計: 見張りがボタンの名前を読み、安全な一覧のボタンだけ「1」なしで通す（ADR-1085 便B）

状態: 設計 第3版・審査3回目 APPROVE（Opus・2026-11-29・`docs/handoff/browser-operation-delegation/review-ref-click-architect-r3.md`）。PO 2026-11-29「1」で成功条件1〜6を承認済み。第1版・第2版は審査役が REVISE（`docs/handoff/browser-operation-delegation/review-ref-click-architect.md`・`docs/handoff/browser-operation-delegation/review-ref-click-architect-r2.md`）。第3版で全件に当てた（§11）。安全な一覧はこの文書 §5 が初版で、PO に見せてから取り付ける。

## 1. 目的（PO の言葉）

自社アプリ（app.salesanchor.jp）で、画面を見て回るためのボタン（閉じる・次のページ・お知らせ等）を押すたびに PO の「1」が要る。これを減らす。消す・まとめる・保存・送る・登録は今までどおり止める。

利用者に見える変化: 自社アプリの見て回る操作で「1」を頼まれなくなる。危ないボタンは今までどおり頼まれる。

## 2. 成功条件（PO 2026-11-29「1」で承認済み）

| # | 基準 | 検証方法 |
|---|---|---|
| K1 | 一覧の名前のボタンは「1」なしで押せる | 試験 T-B1〜T-B4（`scripts/dev/chrome-guard-tests.py`。CI と取り付けの台本で流れる）。本番の app.salesanchor.jp で、未読のお知らせが0件のときに「お知らせ」を ref で押し、記録に `decision=pass reason=ref_allow` が出る（T20B） |
| K2 | 削除・統合・保存・送信・登録は必ず止まる | 試験 T-B5・T-B15・T-B16（5語それぞれ・名前に含むだけ・空白や全角の混じり・タブの名前）。本番で「削除」の ref を押そうとして `no_consent` で止まる |
| K3 | 場所（座標）だけで押す操作は止まる | 試験 T-B6。本番で座標の左押しが `no_consent` |
| K4 | 画面が変わる前の古い覚えでは押せない | 試験 T-B7〜T-B9・T-B17〜T-B21（ページに効く操作の後・別タブ・60秒の後・読む道具の後・確かめ直しで住所が変わった後・並んだ呼び出し）。本番で、開き直した後に古い ref が使えないこと（R-B10 で実測済み） |
| K5 | 2週間で一覧の外のボタンが「1」なしで通った回数 0 | 2026-12-13 に 「~/.claude/logs/chrome-ops.jsonl」 の `reason=ref_allow` の行を数える。`ref_role=button` は `ref_name` を一覧と照らす。`ref_role=link` は `ref_href` を一覧と照らす。`ref_role=tab` は名前を残さないため、同じ時刻の `ref_deny_checked=true` があることだけを確かめる（予約） |
| K6 | 2週間で見る操作・画面を移る操作で「1」を求めた回数 0 | 同日、`decision=block` のうち道具が読む道具・`navigate`（back/forward 以外）・`computer` の読む action の行を数える |

## 3. 現在地（recon・2026-11-29 Opus が実物で確かめた）

- R-B1【事実】見張りの入力に押す先の名前は無い。`computer` の押す操作は `coordinate` か `ref`（例 `ref_19`）だけ（道具の定義: 「ref … Can be used as alternative to coordinate for click actions」）。判定は道具名と action だけ（`docs/handoff/browser-operation-delegation/hooks/chrome_op_guard.py:40`〜`:65`）。
- R-B2【事実】`read_page`（`filter: interactive`）の返事は1行ずつ `<役割> "<名前>" [ref_N]` か `link [ref_N] href="<住所>"` の形（2026-11-29 本番のリード画面で実測。例 `button "新規登録" [ref_19]`・`button "削除" [ref_21]`・`button "統合" [ref_24]`・`button "お知らせ" [ref_64] type="button"`・`link [ref_15] href="/crm/leads"`）。interactive では link に名前が出ない。
- R-B3【事実】同じページの中では ref の番号は変わらない（読み直し2回・`find`・全体読みの後も `ref_19` は「新規登録」のまま。全体読みは新しい要素に `ref_66` 以降を足すだけ）。
- R-B4【事実】ページを開き直した後に読むと、番号は ref_1 から振り直され、別の要素を指す（読み込み途中のリード画面で `ref_1`=絞り込みの選択欄、顧客情報の画面で `ref_1`=検索の入力欄、読み込み後のリード画面で `ref_1`=ダッシュボードへのリンク）。
- R-B5【事実】読み込みの途中に読むと、まだ出ていない要素がある（ナビのリンクが無い返事を実測）。
- R-B6【事実】PostToolUse の記録係は `mcp__claude-in-chrome__.*` の全部の道具で呼ばれる（`docs/handoff/browser-operation-delegation/po_chrome_settings.py:19`・`:67`）が、中で読むのは `tabs_context_mcp` の返事だけ（`docs/handoff/browser-operation-delegation/hooks/chrome_op_record.py:18`・`:53`）。返事の取り出し `response_chunks()`（`:21`〜`:35`）は MCP の text の塊を読める（`tab_context_parsed: true` が 2026-11-29 13:18:24Z の記録にある）。【未確認】`read_page` の返事も同じ形で届くか → 取り付け直後の T20B で確かめ、届かなければ戻す。
- R-B7【事実】タブの部品は金型 `frontend/src/components/Tabs.tsx:83` で `role="tab"`。ほかに `frontend/src/pages/integrations/FedexEtdSetupGuide.tsx:107` も `role="tab"`（審査 M3）。見張りは返事の役割しか見えないため、金型か否かは見分けられない。
- R-B8【事実】文言の正本は `frontend/src/locales/ja.json`。「キャンセル」は注文の状態名にも使われる（`orders.status_cancelled` 等）→ 一覧に入れない。「再読み込み」は商品CSVのやり直し（`productCsv.retry`）にも使われる → 入れない。「表示を更新」は `pmgWorkflow.refresh` の動きを確かめていない → 入れない。「お知らせ」は未読があると名前が `お知らせ（未読 N 件）`（`notices.bellLabelUnread`・`frontend/src/components/NoticeBell.tsx:189`）になり、完全一致に当たらない（止まる側）。
- R-B9【事実】2026-11-24 からの記録で、同意で通した押す・打つ操作 259 回のうち app.salesanchor.jp は 148 回（`/tmp/CC報告ファイル/chrome-ops-count.txt`）。
- R-B10【事実】2026-11-29 本番のリード画面で、`find` で `ref_64 button "お知らせ"` を得た後、同じ住所へ `navigate`（開き直し）し、読み直さずに `computer scroll_to ref_64` を出すと、拡張は `No element found with reference: "ref_64". The element may have been removed from the page.` を返した。→ 開き直した後は、読み直すまで古い番号は拡張の側で使えない。番号が別の要素に付き直すのは、開き直しの後に AI が読む道具（`read_page`・`find`）を呼んだときだけ。
- R-B11【事実】`find` の返事も `ref_64 button "お知らせ"` の形の行を含む（同日実測）。`find` は番号を新しく振りうるため、§5 で覚えを捨てる側に入れる。
- R-B12【事実】見張りは区分2の中だけで `agent_id` を止める（`docs/handoff/browser-operation-delegation/hooks/chrome_op_guard.py:218`〜`:220`）。区分1に下げると、この止めを通らない（審査 H3）。
- R-B13【事実】ADR-1085（Draft）の決定1 部屋 P は「読む以外の操作は1操作ずつ同意票＋PO の『1』の後だけ」で、例外は手元の開発用の住所だけ（`docs/adr/ADR-1085-browser-operation-delegation.md:17`）。便B は本番の押す操作を区分1にするため、ADR の文を足す（§8 手順1）。
- R-B14【事実】手元の開発用の住所 `http://127.0.0.1:5173/` に試しの画面を置いて `read_page` を実測した（`docs/handoff/browser-operation-delegation/probe-read-page-format.md`）。名前の中の `"` は必ず `\"` と書かれる。名前の中の改行は空白1つに変わり、返事の1行が名前の途中で切れることはない。名前の中の `\` はそのまま出る（`\"` は `\\"`）。→ 行の頭から合わせる型で、名前の中から偽の番号を拾えるのは名前に `\` を含む形だけで、そのとき拾った名前は必ず `\` で終わり、行に `[ref_` が2回出る。§5「覚え方」はこの2つの印で落とす。
- R-B15【事実】一部読み（`ref_id` つき）は外の要素を出さない（同じ実測）。全部の文字で数えても外の本物の番号を数えられない → 覚えない。名前のある link は `link "<名前>" [ref_N] href="..."`、名前の無い link は `link [ref_N] href="..."`。`button role="tab"` は interactive に `tab "<名前>" [ref_N]` で出る。
- R-B16【事実】今の見張りは区分1の読む道具で状態ファイルに触らず、状態の不調で読む道具を止めない（`docs/handoff/browser-operation-delegation/hooks/chrome_op_guard.py:194`・`docs/handoff/browser-operation-delegation/design.md:88`）。タブの確かめと印の時刻は `time.time()`（`docs/handoff/browser-operation-delegation/hooks/chrome_common.py:362`・`:366`・`:371`）。

## 4. 変更前と変更後

| 項目 | 変更前 | 変更後 |
|---|---|---|
| `read_page` の返事 | 記録しない | 記録係が §5「覚え方」の条件を全部満たすときだけ、ref と役割・名前・住所の表を覚える（置き場は今の 「~/.claude/logs/chrome-tab-state.json」 の上の段 `refs`。新しいファイルは作らない） |
| 読む道具（`find`・`get_page_text`・`read_page` 等）と、ページに効く操作 | タブの住所の覚えだけ扱う | 同じに加えて、そのタブ（`tabId` が無ければセッションの全タブ）の ref の覚えを捨てる。`read_page` は返事を見てから覚え直す |
| `computer` の `left_click` で `ref` だけを渡す | 区分2（同意＋「1」） | §5 の条件0〜6を全部満たせば区分1（`reason=ref_allow`）。1つでも欠ければ今までどおり区分2 |

区分の正本は今までどおり `docs/handoff/browser-operation-delegation/hooks/tiers.json` 1か所。安全な一覧もそこに置く（文書は書き写さず指す）。

## 5. 判定の決まり

`ref_allow` で通すのは、次の全部を満たすときだけ。どれかを確かめられない（状態ファイルの形が違う等）ときは「満たさない」として今までの同意の道へ進む（例外で止めない）。

0. 呼び出しに `agent_id` が無い（サブエージェントは使えない。ADR-1085「evaluator は区分1だけ」との食い違いを作らない）。
1. 道具が `computer`、action が `left_click`、入力の鍵が `{action, ref, tabId, action_summary}` の中だけ（`coordinate`・`modifiers`・`text`・`repeat` 等が1つでもあれば満たさない）。`ref` は `^ref_[0-9]+$`。`tabId` は1以上の整数（`tab_id_of()` が None なら満たさない）。`browser_batch` の中は対象外（今までどおり batch ごと止める）。
2. そのタブが「確かめ済み」で、住所のホストが `ref_allow.hosts`（初版は `app.salesanchor.jp` の1つだけ）、方式が `https`。
3. そのタブの ref の覚えがあり、(a) 覚えたときの住所が今の確かめ済みの住所と同じ、(b) 覚えてから `ref_allow.max_age_sec`（60秒）以内、(c) 覚えの番号（epoch）が今のタブの番号と同じ（覚えた後に、そのタブかセッション全体で、覚えを捨てる操作が1つも無い）、(d) タブの確かめの時刻が覚えの時刻より後（順は `read_page` → `tabs_context_mcp` → 押す。読んだ後に道具を通らず画面が移っていれば、確かめ直しの住所が覚えの住所と食い違って (a) で落ちる）、(e) 捨て損ねの印（下）の時刻が覚えの時刻より前か、印が無い。
4. その ref の番号が、覚えた返事の**全部の文字**の中にちょうど1回だけ出る（拾った行に限らず数える。2回以上なら覚えない）。
5. 役割と名前が次のどれか。
   - 役割 `button` で、名前が `ref_allow.button_names` と完全に一致。
   - 役割 `tab` で、名前が空でなく、`ref_allow.allow_tab_role` が true。
   - 役割 `link` で、`href` が `ref_allow.link_paths` と完全に一致（自社アプリの左の列と顧客管理のタブの住所）。
6. 名前（link は href も）に `ref_allow.deny_words` の語が1つも含まれない。比べる前に、名前を NFKC にして、空白と幅0の文字（U+200B〜U+200D・U+2060・U+FEFF）を除く。1〜5より先に見る（K2）。

### 覚えを捨てる操作

- ページに効く操作（`docs/handoff/browser-operation-delegation/hooks/tiers.json` の `page_affecting`）: 今の `mark_unknown()` の中で、同じタブ（無ければセッション全体）の refs を捨て、epoch を1つ進める。`ref_allow` で通した押す操作もこれに入る（押した後は読み直すまで次は通らない）。
- セッションをまたぐ捨て方（合流前審査 M1・2026-11-30）: tabId はブラウザ全体で共通の番号なので、`bump(sid, tabId)` は自分の鍵だけでなく、どのセッションの `"<別のsid>:<tabId>"` の鍵も epoch を1つ進め、refs を捨てる。tabId の無い捨て方は、自分のセッションの全部に加えて全体の番号 `"*:*"` を1つ進める。epoch は `[そのタブの番号, セッション全体の番号, 全体の番号]` の3つの list で比べる。別のセッションが同じタブを開き直し・読み直した後は、こちらの覚えでは押せない（同意の道へ倒れる）。
- `ref_allow.keep_tools` 以外の全部の道具: 見張り（PreToolUse）が、そのタブ（`tabId` が無ければセッション全体）の refs を捨て、epoch を1つ進める。`keep_tools` の初版は `tabs_context_mcp`・`computer:screenshot`・`computer:zoom`・`computer:wait` の4つだけ（番号を振らない・ページを変えない道具）。`find`・`get_page_text`・`read_page` は捨てる側（R-B11）。
- 読む道具は今までどおり止めない（R-B16・便1の決まりを壊さない）。状態のロックが取れない・書けないで捨て損ねたときは、道具を通し、ロックの要らない印 「~/.claude/logs/chrome-refs-stale」（中身は時刻 `now.timestamp()` の1行）を書く。条件3(e) でそれより前の覚えは使わない。印も書けなければ、それでも道具は通す（覚えは60秒で切れる。ページに効く操作は今までどおり `state_write_failed` で止まる）。理由の名は記録の行の `refs_clear` 鍵（`ok`／`marked`／`failed`）だけに残し、`decision` は変えない。
- `read_page` は、見張りが捨てた直後の epoch を `refs_pending["<sid>:<tabId>"]` に残す。記録係はその値が今の epoch と同じときだけ覚える（並んだ呼び出しで、読む途中に押した場合の古い覚えを防ぐ。審査 M1）。書くのは `bump` と同じロックの中。同じ鍵に期限内の値が既にあれば、`{"epoch": null, "ts": …}`（無効の印）にする（同じタブへの読みが2つ並べば、どちらも覚えない・審査3回目 M2）。

### 安全な一覧の初版（PO に見せてから取り付ける）

- ボタンの名前（完全一致）: 「前のページ」「次のページ」「お知らせ」「ユーザーメニューを開く」「一覧に戻る」の5語。初版の「閉じる」は、実装の調べで同じ名前のボタンがサーバーへ書く画面（パスキー案内）が見つかったため外した（`docs/handoff/browser-operation-delegation/impl-ref-click-audit.md` §1）
- タブ: 役割 tab（名前に止める語が無いもの）。実装役が `frontend/src/components/Tabs.tsx` の使い手と `frontend/src/pages/integrations/FedexEtdSetupGuide.tsx` を全部数え、タブの名前にお客さんの入れた文が出る画面があれば `allow_tab_role` を false にして審査記録に書く。
- リンクの住所（完全一致）: `/` `/schedule` `/lead-chat` `/inventory` `/quotes` `/crm` `/orders` `/sales` `/commissions` `/management-center` `/super-admin/analysis-rules` `/buyback-prices` `/super-admin/users` `/super-admin/settings` `/crm/leads` `/crm/companies` `/crm/archive`（R-B2 の実測の17個）
- 止める語（含むだけで止める）: 削除・統合・マージ・保存・送信・送る・登録・確定・承認・適用・支払・購入・決済・解除・退会・ログアウト・実行・更新・招待・追加・作成・発行・変更・公開・取り消・キャンセル・リセット・同期・案件化・返信

一覧を増やすのは tiers.json を変える PR だけ（審査役の確認つき）。`hosts` に足すときは ADR-1085 の例外2の文も同じ PR で直す。

### 覚え方（記録係）

- 対象は、単独の `read_page` で、入力の鍵が `{tabId, filter}` だけ（`max_chars` は可）、`filter == "interactive"` のものだけ。`ref_id`・`depth` 等の他の鍵があれば覚えない（R-B15）。`find`・全体読み・`browser_batch` の返事は使わない。
- 返事の text の塊を全部つないだ文で、`ref_[0-9]+` の出る回数を、`ref_` を含めた文字列のまま番号ごとに数える（`int()` にしない。`\d` は全角の数字にも当たるため使わない）。
- 行に分け、行全体が `^\s*(button|tab) "([^"\n]*)" \[(ref_[0-9]+)\]( .*)?$` か `^\s*link( "[^"\n]*")? \[(ref_[0-9]+)\] href="([^"\n]*)"( .*)?$` のものだけ拾う。他の行は読まない（link は名前があってもなくても href だけを使う。R-B15）。
- 返事の text の塊は `"\n".join(...)` でつなぐ。行は `split("\n")` だけで分ける（`splitlines()` は使わない）。
- 次のどれかなら、その返事では1件も覚えない: 返事の全部の文字に CR・U+000B・U+000C・U+001C〜U+001E・U+0085・U+2028・U+2029 のどれかがある（LF 以外の改行の書かれ方は未実測のため・審査3回目 M1）。同じタブの `refs_pending` が無効の印（`epoch` が list でない）。拾った行が `ref_allow.max_entries`（400）を超える（切らない）。そのタブが確かめ済みでない。ホストが `ref_allow.hosts` に無い。`refs_pending` の epoch が今と違う。
- 次の行は覚えない: 番号が全部の文字で2回以上出る。名前か href に `\` を含む。行の中に `[ref_` が2回以上出る。名前が80文字を超える（R-B14）。
- 覚える中身は ref・役割・名前・href と、時刻（`now.timestamp()`）・そのときの住所・epoch。覚えるとき、`max_age_sec` を過ぎた他の覚えと `refs_pending` を全部消す。
- 記録の jsonl には `{"type":"ref_map","session","tabId","ref_count"}` だけを書く（名前は書かない。`decision` の鍵は付けない。週次点検 G4 が `decision` のある行を数えるため・`scripts/dev/consent-audit.py:2050`）。
- 押して通したときだけ、記録の行に `ref_role` と、button なら `ref_name`、link なら `ref_href`、tab なら `ref_name_len` と `ref_deny_checked: true` を残す（タブの名前はデータ由来でありうるため書かない。K5 の数えのため）。

## 6. 代わりの案と選んだ理由

| 案 | 選ばなかった理由 |
|---|---|
| `action_summary` の文で見分ける | AI が書く文で、機械の根拠にならない（design.md §4-1） |
| `find` の返事を使う | 言葉のモデルが作る文で、名前と番号の対応を保証しない |
| 座標から要素を探す | 見張りから画面を読めない |
| 押す前に見張りが自分で `read_page` を呼ぶ | 見張りから Chrome の道具は呼べない |

## 7. リスクと対処

| # | リスク | 対処 | 残る部分 |
|---|---|---|---|
| 1 | 同じ要素の名前が、覚えた後に画面の中だけで変わる | 60 秒で覚えを捨てる。押した後と読む道具の後も捨てる。一覧は見るだけの名前に絞る | 60 秒の中で画面が自分で書き換わる場合（PO に伝える） |
| 2 | お客さんが入れた文がボタンやタブの名前になる | 一覧は完全一致・短い固定の語だけ。タブは止める語で落とす。返事の作り込み（名前の中の偽の行）は番号を全部の文字で数えて落とす | タブの名前の出どころの全部は実装役が数える。お客さんの文があれば tab を外す |
| 3 | 道具を通らない画面の切り替え（PO が同じ Chrome で手で押す・読み込み直し・時間で移る） | AI が開き直した後は拡張が古い番号を使えない（R-B10）。読んだ後に確かめ直す順を機械で求める（条件3(d)）ので、読む前後に住所が変わっていれば (a) で止まる | 確かめ直しの後・押す前の60秒の中で、住所の同じ別の画面へ手で移った場合（住所は `?` 以降と `#` を比べないので、問い合わせだけ違う画面も同じ住所とみなす・合流前審査 L3）。PO が手で読み込み直した後の拡張の返事は未実測（取り付け後の T20B で測る） |
| 3b | 別の Claude のセッションが同じ Chrome の同じタブを開き直し・読み直す（番号が別のボタンに付き直す・合流前審査 M1） | `bump` をセッションをまたいで効かせ、全体の番号も epoch に入れる（§5「覚えを捨てる操作」）。試験 T-B31・T-B32 | 別のセッションが道具を通さずにタブを動かす場合は 3 と同じ |
| 4 | `read_page` の返事が記録係に届かない | 届かなければ覚えが空で、今までどおり区分2（安全側）。T20B で分かる | 便の効果が出ない（戻す） |
| 5 | 状態ファイルが大きくなる | 1タブの覚えは最新の1回分だけ・最大 400 件。期限切れは覚えるたびに消す | — |
| 6 | 見て回る操作でも、画面が計時や既読をサーバーへ送る（例 `frontend/src/pages/super-admin/components/useReviewTiming.ts:64`） | 業務のデータは書かない画面だけを一覧にした（審査の表） | 計時・既読の書き込みは起きうる |

戻し方: 今の `docs/handoff/browser-operation-delegation/po-rollback-chrome-guard.sh` で便1の形へ戻る（一覧を空にするだけでも止まる）。

## 8. 計画

1. ADR-1085 の決定1 部屋 P に例外2を足す（同じ PR。PO 2026-11-29「1」が根拠。ADR は Draft のまま）。
2. 実装（クラウドの Sonnet・`docs/handoff/browser-operation-delegation/card-ref-click.md`）。
3. 審査役（opus）の確認 → 委任 GO → 合流。
4. 取り付けの前に、手元の試しの画面（`docs/handoff/browser-operation-delegation/probe-read-page-format.md`）で R-B14 を測り直し、書き方が変わっていないことを確かめる（変わっていれば取り付けない）。PO が安全な一覧を見る → PO の `!` で `docs/handoff/browser-operation-delegation/po-apply-chrome-guard.sh`（Opus が流すと止められるため。前回と同じ）。
5. 取り付け直後に T20B（未読のお知らせが0件のときに「お知らせ」を押す・「削除」が止まる・座標が止まる・返事が記録係に届くか）。
6. 2026-12-13 9:00 に K5・K6 を数える予約。

## 9. 維持の仕組み

守り手: `scripts/dev/chrome-guard-tests.py`（T-B1〜T-B33。CI の `.github/workflows/agent-hooks-test.yml` が PR のたびに流す）

| 何を | 誰が | いつ |
|---|---|---|
| 一覧の追加 | Opus が PR・審査役が確認 | 必要なとき |
| 試験 T-B | CI（`.github/workflows/agent-hooks-test.yml` が `scripts/dev/chrome-guard-tests.py` を流す）と取り付けの台本 | PR のたびと取り付けのたび |
| K5・K6 の数え | 予約した Opus | 2026-12-13・その後は週次点検に足すかを PO が決める |

## 10. 外部・過去事例の参照と我々への応用

該当事例なし。理由: 見張りの中身（ref と名前の対応）はこの拡張の返事の形に依存し、他社の事例が根拠にならない。根拠は R-B2〜R-B4・R-B10 の実測。

## 11. 審査記録

| 回 | 審査 | 判定 | 当て方 |
|---|---|---|---|
| 1 | 審査役（クラウド・2026-11-29・`docs/handoff/browser-operation-delegation/review-ref-click-architect.md`） | REVISE（High 4・Medium 5・Low 4） | H1: §5-4 と覚え方で番号を全部の文字で数える・`\` と400超と全体読みを落とす。H2: 読む道具でも覚えを捨てる・R-B10 の実測・max_age を60秒へ・§7-3。H3: 条件0（agent_id）・§8 手順1で ADR に例外2。H4: 試験を `scripts/dev/chrome-guard-tests.py` へ。M1: epoch と `refs_pending`。M2: T20B は未読0件のとき。M3: タブは名前を残さず長さと止める語の確かめだけ・FedexEtdSetupGuide も数える。M4: カードに置き場・鍵の部分集合・入れる場所・壊れた時・時刻の単位を書いた。M5: T-B15〜T-B21。L1〜L4: 覚え方と §7-6 に書いた |
| 2 | 審査役（クラウド・2026-11-29・`docs/handoff/browser-operation-delegation/review-ref-click-architect-r2.md`） | REVISE（High 1・Medium 3・Low 4） | H1: 手元の試しの画面で書き方を実測し R-B14・R-B15 を事実にした。覚えるのは鍵が `{tabId, filter}`（と `max_chars`）で interactive の読みだけ。行に `[ref_` が2回出る行も落とす。M1: 読む道具は止めない（捨て損ねは印 `chrome-refs-stale` と条件3(e)）。M2: 条件3(d) 読む→確かめ直し→押すの順。時刻は `now.timestamp()` にそろえる。M3: epoch は list。L1: T-B24。L2: `[0-9]`・文字のまま数える。L3: `refs_pending` も期限で消す。L4: hosts を足すときは ADR も直す |
| 3 | 審査役（クラウド・2026-11-29・`docs/handoff/browser-operation-delegation/review-ref-click-architect-r3.md`） | APPROVE（High 0・Medium 2・Low 6） | M1: LF 以外の改行の文字があれば覚えない・`split("\n")` だけ・T-B29・測り直しに U+2028 と CR を足す。M2: 同じタブへの読みが並べば無効の印・T-B30。L1〜L6 はカードに書き足し、実装で当てる |
