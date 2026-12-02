# 設計: Chrome の見張りの記録に「どのサイトで・どう押したか・何を押したか」を足す（ADR-1085 便L）

状態: 設計 第3版・PO 承認済み（2026-12-02「1」。§12）。（審査役 1回目 REVISE〔review-op-log-architect-1.md・release/chrome-op-log-review1〕の R1・R2・L1〜L6 と、2回目 REVISE〔review-op-log-architect-2.md・release/chrome-op-log-review2〕の R1・L1〜L3 を反映。2回目の審査役は「R1 を直せば再審査なしで実装カードへ進めてよい」と判定）。PO 2026-12-01「1」で成功条件の案を承認。ただし成功条件の「ボタンの名前」は、場所で押す操作では機械が知れないため、§2 の言い直しを PO に確かめる（§12 Q1）。実装未着手。

親: [design.md](design.md)（ADR-1085 の設計）／ 前の便: [design-ref-click.md](design-ref-click.md)（便B）／ 決定: [../../adr/ADR-1085-browser-operation-delegation.md](../../adr/ADR-1085-browser-operation-delegation.md)

## 1. 目的（PO の言葉）

PO 2026-12-01: 「開発のスピードを上げるために…都度止まる事が多いので許可を緩めるところは緩めて」「1,2,3の順番で進める」（1 = Chrome の画面操作で PO の「1」を減らす。最初に、どのサイトを操作したかの記録を足し、数えてから「1」なしの範囲を決める）。

利用者に見える変化: この便では無い（止め方は変えない）。2週間後に、「1」を求められた操作の表（サイト × 押し方 × 押した物）が出て、「1」なしにする範囲を数で決められる。

## 2. 成功条件

PO 2026-12-01「1」で承認した文: 「記録を足してからの2週間で、『1』で通した画面操作のうち、サイト・押し方・ボタンの名前のどれかが分からない操作が0件。2週間たった日に、その表を基に『1』なしにする範囲の案を出す」。

【事実】見張りの入力には、場所で押す操作の押し先の名前が無い（R-L4）。だから「ボタンの名前」は、名前（番号）で押した操作でだけ分かる。下の K2 の形に言い直し、PO に確かめる（§12 Q1）。

| # | 基準 | 検証方法 |
|---|---|---|
| K1a | 取り付けから14日、`decision` が `consent_pass` か、`reason` が `no_consent`・`tab_unverified` の行のうち、`site` と `click_by` の欄が無い行、または `log_detail_error=true` の行が 0 件（実装の不具合を見る） | `scripts/dev/chrome-op-log-count.py` の出力の「K1a 欠け」の数 |
| K1b | 同じ期間の `consent_pass` の行のうち `site=null` の行の数を、`tab_status=none`・`tab_id=null`（入力にタブの番号が無い）の内訳つきで出す。目標は 0 件。0 にならない分は表で「サイト不明」の段として出し、その段は「1」なしの範囲に入れない（§12 Q1） | 同じ出力の「K1b サイト不明」の数と内訳 |
| K2 | 同じ行のうち `click_by=ref` の行で、押した物（`ref_role` と、button なら `ref_name` か `ref_name_masked`・link なら `ref_href` か `ref_href_listed`・tab なら `ref_name_len`）も、名前が分からなかった理由（`ref_check`）も無い行 0 件 | 同じ出力の「K2 欠け」の数 |
| K3 | 判定（`decision`・`reason`）が便Lの前と同じ | 既存の試験 `scripts/dev/chrome-guard-tests.py` の全件 PASS（CI・取り付けの台本） |
| K4 | 新しい欄の試験 T-L1〜T-L11 が PASS | 同じ試験ファイル |
| K5 | 取り付けから7日ごとに、サイト × 操作の種類（`action`）× 押し方 × `ref_check`（× 自社アプリでは押した物）の表と、危ない操作の候補の一覧（§8 の4）を PO に出す。「1」なしの範囲は便M で決める（§12 の PO の答え） | 表のファイルと PO への返事 |

## 3. 現在地（recon・2026-12-01 Opus が実物で確かめた。行番号は origin/main cc594d044。取り付け済みの `~/.claude/scripts/chrome-op-guard/` の3ファイルは `cmp` でこれと同じ）

- R-L1【事実】記録の行は `rec = {"ts", "session", "tool", "action", "room", "text_len"}` で作られ（`docs/handoff/browser-operation-delegation/hooks/chrome_op_guard.py:220`）、`done()` で `tier`・`decision`・`reason` が足される（`:231`）。住所が入るのは区分3の止めと `navigate` だけ（`:263`〜`:264`・`:268`〜`:269`）。タブの番号は入らない。
- R-L2【事実】区分2の候補（押す・打つ等）は、どれもタブの状態を読むロックの中を通る（`:283`〜`:306`）。そこで `st.tab(sid, tab_id)` からタブの確かめ済みの住所が読める（`:286`〜`:287`）。→ 新しいロックを足さずにサイトが取れる。
- R-L3【事実】名前で押す判定 `ref_allow_check()`（`:117`〜`:186`）は、落ちたとき理由を返さず `(False, None)` だけ（`:122`〜`:177`）。押した物の役割と名前は、通ったときだけ記録に入る（`:295`）。
- R-L4【事実】`computer` の押す操作の入力は `coordinate`（場所）か `ref`（番号）。場所のときは押し先の名前を見張りは知れない（design-ref-click.md R-B1）。
- R-L5【事実】番号と名前の覚えは、自社アプリ（`ref_allow.hosts`）の `read_page`（interactive）の返事からだけ作る（`docs/handoff/browser-operation-delegation/hooks/chrome_op_record.py:117`〜`:121`）。だから他のサイトの名前は覚えに無い。
- R-L6【事実】`parse_url()` の `text` は「方式://ホスト/パス」で、`?` 以降と `#` 以降を含まない（`docs/handoff/browser-operation-delegation/hooks/chrome_common.py:157`〜`:167`）。
- R-L7【事実】記録は `append_log()` で `~/.claude/logs/chrome-ops.jsonl` に足し、失敗しても判定を変えない（`docs/handoff/browser-operation-delegation/hooks/chrome_common.py:279`〜`:287`）。
- R-L8【事実・記録の実物】11/17〜11/30 JST に「1」で通した操作 325 回。直前の `tab_context` の住所で割り当てると、自社アプリだけ 193・自社アプリと Google カレンダーのどちらか 52・developers.google.com 40・自社アプリと developers.google.com のどちらか 13・claude.ai 8・mail.google.com 7・127.0.0.1 7・discord.com 5。65 回はタブの番号が記録に無く決まらない（数えの台本と出力: `/tmp/CC報告ファイル/autonomy-widen/proposal-20261201.md` §7）。
- R-L8b【事実・審査役 1回目】65 回のうち、入力にタブの番号が無かった操作は、この便でもサイトが決まらない（`tab_id_of()` が None・`docs/handoff/browser-operation-delegation/hooks/chrome_op_guard.py:36`〜`:39`）。入力にタブの番号があったかは今の記録に無く、この便の `tab_id` 欄で初めて分かる。だから K1b を別に数える。
- R-L12【事実・審査役 1回目】覚えの `href` は `read_page` の行の `href="..."` の中身全体で、`mailto:`・`?` 以降を含む（`docs/handoff/browser-operation-delegation/hooks/chrome_op_record.py:24`・`:84`・`:92`）。今は一覧 `link_paths` に入る link だけ `ref_href` を記録する（`docs/handoff/browser-operation-delegation/hooks/chrome_op_guard.py:178`〜`:181`）。
- R-L9【事実・記録の実物】便B の取り付け（2026-11-30 04:52 JST）から 2026-12-01 まで、`reason=ref_allow` で通った押す操作 1 回。自社アプリで「1」で通した左押し 37 回。37 回が場所で押したのか、名前で押して一覧の外だったのかは記録から分からない（R-L1・R-L3）。
- R-L10【事実】週次点検の「画面操作」の節（`scripts/dev/consent-audit.py:2008`〜`:2064`）は `decision` のある行を数える。この便は行を増やさず欄だけ足すので、数え方は変わらない。
- R-L11【事実】試験は `scripts/dev/chrome-guard-tests.py`（1056 行）で、CI `.github/workflows/agent-hooks-test.yml:166`〜`:193` が流し、`FAIL` の行があれば落ちる。取り付けの台本 `docs/handoff/browser-operation-delegation/po-apply-chrome-guard.sh` は `--update` で違うファイルだけ入れ替え、T16 が落ちれば戻す（`:6`・`:111`〜`:131`）。
- 既存 ADR の検索: ADR-1085（Draft・この便の親）・ADR-1033（同意票。判定の部品を使うだけで変えない）。他に Chrome の記録を決めた ADR は無い（`git grep -il "chrome-ops" docs/adr` は ADR-1085 の1件）。

## 4. 変更前と変更後

| 項目 | 変更前 | 変更後 |
|---|---|---|
| 区分2の候補の記録の行（R-L2 のロックの中を通る行） | サイトもタブの番号も無い | `tab_id`・`tab_status`（`verified`／`unknown`／`none`）・`site`（確かめ済みのときのホスト。無ければ `null`）・`site_path`（ホストが `ref_allow.hosts` のときだけパス。`?`・`#` 以降は元から含まない R-L6）・`click_by`（`ref`／`coordinate`／`none`。押す操作以外〔打つ・`scroll` 等〕にも入るので、表では `action` と組で出す）を足す。`tab_status` は状態にそのタブの行が無ければ `none`。セッション全体が「不明」（`docs/handoff/browser-operation-delegation/hooks/chrome_op_guard.py:299`〜`:300`）でタブの行が無いときも `none` で、`reason=tab_unverified` と並ぶ |
| 番号で押した行 | 通ったときだけ `ref_role` 等 | 通らなくても、覚えにその番号があれば `ref_role` と押した物（button は `ref_name` か `ref_name_masked`、link は一覧に入る `ref_href` か `ref_href_listed: false`、tab は `ref_name_len` だけ）を残す。名前で通らなかった理由 `ref_check` を必ず残す |
| `ref_allow_check()` の戻り値 | `(False, None)` | `(False, "<理由の名>")`。通るかどうかは同じ（K3） |
| 数え | なし | `scripts/dev/chrome-op-log-count.py`（読むだけ）で K1・K2 と表を出す |

触らない範囲: 判定の順と結果（`decision`・`reason`・終了コード）、`docs/handoff/browser-operation-delegation/hooks/tiers.json`、同意の部品（`docs/handoff/conversation-consent/hooks/consent_check.py`）、記録係の覚え方（`docs/handoff/browser-operation-delegation/hooks/chrome_op_record.py`）、読む道具の通り道（状態に触らない決まり・design-ref-click.md R-B16）、週次点検。

## 5. 決め事

### 5-1. `ref_check` の理由の名（`ref_allow_check()` の条件の順と同じ）

| 名 | 意味（落ちた条件） |
|---|---|
| `agent` | 条件0: サブエージェント |
| `shape` | 条件1: `computer` の `left_click` でない・番号が無い・鍵が余計（`coordinate` 等）・タブの番号が無い |
| `tab` | 条件2: タブが確かめ済みでない・https でない・ホストが一覧に無い |
| `no_map` | 条件3: 覚えが無い（`:140`） |
| `url_changed` | 条件3(a) |
| `too_old` | 条件3(b)（60秒を過ぎた。覚えの時刻が未来の `age < 0`〔`:145`〕も含む） |
| `epoch` | 条件3(c)（覚えた後に覚えを捨てる操作があった） |
| `order` | 条件3(d)（読んだ後にタブの確かめ直しが無い） |
| `stale` | 条件3(e) |
| `not_in_map` | 条件4（`:158`）。覚えの行の役割・名前・住所が文字でないとき（`:160`〜`:161`）も含む |
| `deny_word` | 条件6（止める語を含む） |
| `not_listed` | 条件5（一覧に無い名前・住所・役割） |
| `error` | 判定の中で例外 |
| `ok` | 通った |

`local_exception` で先に通った行（手元の試しの画面）は `ref_check` を `skipped` とする（`ref_allow_check()` を呼ばないため。`:289`〜`:290`）。

### 5-2. 押した物を覚えから引く決まり

- 引くのは、`click_by=ref` で、`st.refs(sid, tab_id)` に覚えがあり、その中にその番号があるときだけ。覚えが古い（`too_old` 等）ときも引くが、そのときは `ref_check` の理由と一緒に残る（読み手は「古い覚えの名前」と分かる）。
- 名前を残すのは役割 `button` だけ・80 文字まで（覚えは 80 文字までしか作らない design-ref-click.md §5）。`cm.looks_like_card()` か `cm.has_secret()` に当たれば名前を残さず `ref_name_masked: true`。タブは今までどおり長さだけ（名前にお客さんの入れた文が出うる。design-ref-click.md §5）。
- link: `href` が `docs/handoff/browser-operation-delegation/hooks/tiers.json` の `ref_allow.link_paths` にちょうど入るときだけ `ref_href` を残す。入らなければ `ref_href` を残さず `ref_href_listed: false` だけ残す（R-L12。`mailto:` の宛先や `?` 以降の検索語を記録に出さない）。
- 一覧の外のボタンの名前を残すのは、便B の T-B14（`ref_map` の行に名前を出さない・`scripts/dev/chrome-guard-tests.py:838`〜`:840`）からの考えの変更。理由は、「1」なしにするボタンを選ぶのに名前が要るため。PO に §12 Q2 で確かめる。
- 覚えは自社アプリでしか作らない（R-L5）。だから他のサイトの番号押しは `ref_check` だけで、名前は残らない（K2 は理由で満たす）。

### 5-3. 欄を足す場所

- `click_by` の決め方: 入力に `ref` があれば `ref`、無くて `coordinate` か `start_coordinate` があれば `coordinate`、どちらも無ければ `none`。`ref` と `coordinate` の両方があるときは `ref`（このとき `ref_check=shape`）。
- 欄の処理は名前のある関数 `_log_detail(rec, st, sid, tab_id, ti, tiers)` に分け、試験で差し替えられるようにする（T-L9）。
- R-L2 のロックの中（`docs/handoff/browser-operation-delegation/hooks/chrome_op_guard.py:283` の `with cm.State() as st:` の直後・`:284` より前）で `_log_detail` を try で呼び、 `tab_id`・`tab_status`・`site`・`site_path`・`click_by` を `rec` に入れる。押した物（`ref_role`・`ref_name`／`ref_name_masked`・`ref_href`／`ref_href_listed`・`ref_name_len`）も `_log_detail` の中で入れる。新しいロックは取らない。
- `ref_check` は `_log_detail` の外で、`docs/handoff/browser-operation-delegation/hooks/chrome_op_guard.py:290`（`ref_allow_check()` の呼び出し）の後・`:291` の `if verified_local:` より前に入れる。値は `verified_local` なら `skipped`、`ref_ok` なら `ok`、それ以外は `ref_allow_check()` の2つ目の戻り値。`ref_check` の値は `verified_local`（`:284`〜`:287`）と `ref_allow_check()` の結果で決まり、`_log_detail` を呼ぶ時点ではまだ決まらないため。`_log_detail` が例外を出した行でも `ref_check` は入れる（判定の道で決まる値なので）。
- 通ったときの `rec.update(ref_info)`（`:295`）は今のまま残す。`_log_detail` が入れた押した物と同じ値を上書きし、`ref_deny_checked` を足すだけで、二重に入れる不具合ではない。
- 欄を作る処理で例外が出たら、`rec["log_detail_error"] = true` だけ残し、判定は続ける（記録のための処理で止めない。R-L7 と同じ考え）。
- ロックが取れずに止まる行（`lock_timeout`・`:306`〜`:307`）には欄は入らない（K1 の対象の `reason` に入れていない）。

## 6. 代わりの案と選んだ理由

| 案 | 選ばなかった理由 |
|---|---|
| 記録を足さず、今ある `tab_context` の行から割り当てる（R-L8 の数え方） | 2つ以上のサイトを開いているとき決まらない（325 回のうち 65 回） |
| 他のサイトでも番号と名前を覚える | Gmail の件名などお客さん・取引先の文が名前になる。手元の記録に残す理由が無い。自社アプリの外は「1」なしにする予定が無い（ADR-1085 の部屋 P） |
| 押す前に画面写しを残す | 見張りから Chrome の道具は呼べない（design-ref-click.md §6） |

## 7. リスクと対処

| # | リスク | 対処 | 残る部分 |
|---|---|---|---|
| 1 | 欄を足す処理の不具合で判定が変わる | 既存の試験の全件 PASS（K3）。欄の処理の例外は握って判定を続ける（§5-3） | — |
| 2 | ボタンの名前にお客さんの名前が出る（自社アプリ） | 記録は手元の Mac の `~/.claude/logs/`（git に入らない・権限 0700 の置き場 `docs/handoff/browser-operation-delegation/hooks/chrome_common.py:283`）。カード番号・鍵の形は残さない。タブの名前は長さだけ | ボタンの名前にお客さんの名前が出る画面があれば、その名前が手元の記録に残る |
| 3 | `site_path` は `unquote` を2回かけたパス（R-L6）なので、自社アプリにお客さんの名前をパスに入れる画面があれば、その文字が読める形で残る | 【事実・2026-12-01 Opus】`frontend/src` の道の定義（`path="..."`）で差し込みの部品は `:id`・`:carrier`・`:key` の3つだけで、名前・メールを入れる部品は無い（`grep -rhoE` で重ならない14本を数えた。`:id` を持つのは11本で、`/companies/:id` と `companies/:id` を別に数えた。審査役 2回目の数えと合う）。だからこの便では置き換えない | `path=` 以外の書き方の道の定義と、画面がパスに検索語を入れるかは未確認 |
| 4 | 記録の行が長くなる | 足すのは 1 行あたり8つまでの短い欄 | — |

戻し方: `docs/handoff/browser-operation-delegation/po-apply-chrome-guard.sh --update` を、この便の前の3ファイルの PR で流す（取り付けの台本は違うファイルだけ戻す R-L11）。記録の欄は残っても読み手は無視できる。

## 8. 計画

1. 便L0（この PR・文書だけ）: この設計書。審査役の審査 → PO が §12 Q1 に答える → 委任 GO → 合流。
2. 便L1（実装・クラウドの Sonnet）: `docs/handoff/browser-operation-delegation/hooks/chrome_op_guard.py` の §4・§5、`scripts/dev/chrome-op-log-count.py`、試験 T-L1〜T-L11。PO の実装承認と実装カードの後。
3. 取り付け: PO の `!` で `po-apply-chrome-guard.sh --update`（見張りの置き場は Opus が書けない。前の便と同じ）。直後に Opus が自社アプリで「1」をもらって1回押し、記録の1行に `site`・`click_by`・`ref_check` が入ることを確かめる（T-L10）。
4. 取り付けから7日ごとに `chrome-op-log-count.py --days 7` を流し、K1a・K1b・K2・K5 の表と、危ない操作の候補（`ref_check=deny_word` の行、`ref_allow.hosts` の外のサイトで `consent_pass` になった押す・打つ・`form_input` の行）を PO に出す（PO 2026-12-02「1」の毎週の振り返り）。数えの起点は、T-L10 の記録の行（取り付け後に `site` 欄が初めて入った行）の時刻。それより前の行は数えない。`log_detail_error=true` の行は K1a の欠けに数える。

試験（便L1 で書く）:

| # | 入力 | 期待 |
|---|---|---|
| T-L1 | 確かめ済み自社アプリのタブで、場所の左押し・同意なし | `reason=no_consent`・`site=app.salesanchor.jp`・`site_path` あり・`click_by=coordinate`・`ref_check=shape` |
| T-L2 | 同じで同意あり | `consent_pass` で同じ欄 |
| T-L3 | 覚えにある一覧の外のボタン（例「新規登録」）を番号で押す・同意なし | `no_consent`・`ref_role=button`・`ref_name=新規登録`・`ref_check=deny_word`（「登録」を含む） |
| T-L4 | 61 秒前の覚えの番号で押す | `ref_check=too_old`・名前あり |
| T-L5 | 覚えに無い番号 | `ref_check=not_in_map`・名前なし |
| T-L6 | 確かめ済みの developers.google.com のタブ | `site=developers.google.com`・`site_path` なし |
| T-L7 | 確かめ済みのタブで同意ありで1回押して通した後、`tabs_context_mcp` を通さずに次を押す | `reason=tab_unverified`・`tab_status=unknown`・`site=null` |
| T-L8 | 名前がカード番号の形のボタン | `ref_name_masked=true`・名前なし |
| T-L9 | `_log_detail` を試験で例外を出す物に差し替えて T-L1 の入力 | `log_detail_error=true`・`site` 等の欄は無い・`ref_check` は入る・判定は T-L1 と同じ |
| T-L10b | 入力に `tabId` が無い左押し・同意あり | `consent_pass`・`tab_id=null`・`tab_status=none`・`site=null`（K1b に数えられる） |
| T-L11 | `href="mailto:a@example.com"` と `href="/crm/leads?q=x"` の link を番号で押す | `ref_href` が無く `ref_href_listed=false`・記録の生の文に `a@example.com` も `q=x` も無い |
| T-L10 | 取り付け直後の本物の1回 | 記録の1行（Opus が読む） |

## 9. 維持の仕組み

守り手: `scripts/dev/chrome-guard-tests.py`（T-L1〜T-L11。CI の `.github/workflows/agent-hooks-test.yml` が PR のたびに流す）

| 何を | 誰が | いつ |
|---|---|---|
| 欄が入り続けること | 試験 T-L1〜T-L11（CI） | 見張りを変える PR のたび |
| 毎週の振り返り | Opus（`chrome-op-log-count.py --days 7`） | 取り付けから7日ごと。「1」なしの範囲を変える前にも流す |

## 10. 外部・過去事例の参照と我々への応用

該当事例なし。理由: 足す欄はこの見張りと Chrome 拡張の入力の形（R-L1〜R-L5）にだけ依存し、他社の事例が根拠にならない。数の根拠は R-L8・R-L9 の記録の実物。

## 11. 自己審査（2026-12-01・Opus・同一 AI。独立した第二者審査ではない）

| 観点 | 結果 |
|---|---|
| 既存の決まりとの食い違い | 読む道具は状態に触らない決まり（R-B16）を守る（欄は区分2の候補のロックの中だけ）。判定は変えない（K3） |
| 根拠 | 行番号は origin/main cc594d044 と取り付け済みの写しが同じことを `cmp` で確かめた |
| 受入条件の検証可能性 | K1〜K4 は数と試験で ○×。K5 は表の有無 |
| 未解決 | §12 Q1・Q2（PO）。審査役 2回目の R1 は第3版で反映済み |

判定（自己）: APPROVE（§12 Q1・Q2 の PO の答えを条件とする）。審査役 2回目は REVISE（R1 = `ref_check` を入れる場所）。第3版で R1 を直し、審査役の判定に従い再審査なしで実装カードへ進める。

## 12. 未解決事項

- Q1（PO）: 承認した成功条件を、§2 の K1a・K1b・K2 の形に言い直してよいか。中身は2つ。(a)「ボタンの名前」は、番号で押したときは名前か分からない理由、場所で押したときは「場所で押した」と分かることにする。(b) タブの番号が入力に無くサイトが決まらない操作は 0 件を目標に数え、0 にならない分は「サイト不明」として表に出し、「1」なしの範囲に入れない。
- Q2（PO）: 自社アプリで一覧の外のボタンの名前（お客さんの名前が出うる）を、手元の Mac の記録にだけ残してよいか。
- PO の答え（2026-12-02）: 選択肢「1. この形で進める」に「1」。Q1・Q2 とも承認（実装カードを書きクラウドの担当に作らせることを含む選択肢）。続けて PO の原文「画面操作の記録を起こして１週間毎に振り返りをするのはどう？基本的に全て承認して後から危険操作をしたかどうかをチェックする」。Opus が「戻せない操作（送信・削除・お金・外部サービスの設定・ページの文にだまされる操作）だけ『1』を残し、他は『1』なし・毎週振り返り」を推した選択肢に、PO「1」。
- この答えで変わること: (1) K5 を「14日目に1回」から「取り付けから7日ごとに振り返りの表」に変える（§2・§8）。(2)「1」なしにする範囲は、14日の数えを待たず、別の設計（便M・戻せない操作の一覧）で決める。便M は便L の記録が入ってから取り付ける（振り返りに記録が要るため）。
