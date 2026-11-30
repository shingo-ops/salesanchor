<!-- バッククォート内のパスはリポジトリルートからのフルパスのみ。 -->
# 守衛の設計の審査（architect・第 2 回）

> 同じ会社の AI どうしの審査です（設計: Claude Opus／審査: クラウドの審査役 Claude）。PO の承認の代わりにはなりません。

- 審査した物: origin/release/ai-ops-guard-placement-design 03ecd032d の `docs/handoff/ai-ops-247/guard-placement-design.md`（第 2 版・231 行・全文）
- 前回の指摘: origin/release/ai-ops-guard-review1 の `docs/handoff/ai-ops-247/review-guard-architect-v1.md`
- 照らした物: origin/main 8db7ed6a2 の `backend/app/routers/ops.py`・`backend/app/routers/ops_case.py`・`migrations/20261016_100000_create_ops_incident_tables.sql`・`migrations/20261113_200000_add_ops_case_report_kind.sql`・`docs/adr/ADR-1012-ai-ops-247.md`・`docs/handoff/ai-ops-247/stage4-design.md`・`docs/handoff/ai-ops-247/stage4-requirements.md`・`docs/handoff/ai-ops-247/server-agent-design.md`（ほかに確かめで `docs/ai-agents/ops-incident-agent.md`・`docs/handoff/discord-pdca-bin15/design.md` を読んだ）
- 審査日: 2026-11-29

## 判定: REVISE

1. 前回の R1〜R7・L1〜L7 は 14 件とも本文で直っていた。新しく引いた行番号と事実も、1 件（報告の数）を除いて origin/main と合う。
2. ただし新しく作った受け渡しの決まりに、作れない所が 3 つある。守衛が調べ係の報告を待つ道が無い（R1）。順番待ちの間に 15 分の渡し直しが走る（R2）。要件 O4 の「まとめて 1 回」と「1 件ずつ渡す」が食い違う（R3）。
3. 「件を受け取る」が 0 件を返す理由を区別しないので、要件 R5 の「上限を超えたら Discord に知らせる」と §5 の止める条件が作れない（R4）。

## 1. 前回の指摘ごとの○×

| 指摘 | 設計の直した所 | 結果 | 見た所 |
|---|---|---|---|
| R1 届く先と KG6 | §3-2 の表・網の行・KG6 | ○ | `docs/handoff/ai-ops-247/guard-placement-design.md:62`（G7 のとおり＋AF_UNIX）・`:67`（網の道具を渡さない）・`:161`（`https://api.anthropic.com` に届く）。G7 の確かめ方 `docs/handoff/ai-ops-247/server-agent-design.md:121` と合う |
| R2 起動の数えと受け渡し | §3-1（２）・§3-3・§4-2・KG5 | ○（ただし新しい R1〜R3） | 渡した時刻を付ける・二度返さない `:77`、数えは渡した回数 `:83`、B2・B3 の書き直し `:134`、migration `:85`・`:142`、KG5 `:160` |
| R3 鍵の読み取りと漏れ道 | §3-4 (a)〜(c)・§4-1 Why・KG1・KG9・T-g4 | ○ | `:91`・`:124`・`:156`・`:164`・`:194`。Why の案は「AI の処理の家に置くのは自分のログインとボットの鍵だけ」で §3-2 `:66` と合う |
| R4 KG8 の測る点 | §3-3 件を読む・KG8 | ○ | `:78`（初回だけ `ai_started_at`）・`:163` |
| R5 要件の漏れ | §4-2 F2・ロードマップ 9・確かめ方 | ○（ただし L3） | `:132`・`:133`・`:135`。要件 `docs/handoff/ai-ops-247/stage4-requirements.md:54`・`:232` と合う。指示書の §3-0 が残る（L3） |
| R6 指示書の道 | §3-5・§7 | ○ | `:96-100`・`:181` |
| R7 大きさと書き手の名 | §2-1・§3-3・§5 便 G1 | ○（ただし L2） | `:24`・`:25`・`:81`・`:142`。出来事の kind が決まっていない（L2） |
| L1 `server.ts:806` | §2-2 | ○ | `:34` に `docs/handoff/discord-ops-intake/recon.md:52` を併記 |
| L2 道具の数と `--tools` | §3-4・KG2 | ○ | `:89-90`・`:157` |
| L3 つなぎ口の相手 | §3-2・KG6 | ○ | `:69`（`SO_PEERCRED`・組 `ops-guard-sock`）・`:161` |
| L4 KG5 の 1 時間 | KG5 | ○（ただし L6） | `:160`（日をまたぐ 1 時間）。日の境の時差が無い（L6） |
| L5 K4 に守衛 | K4 | ○（ただし L10） | `:173` |
| L6 一斉の呼び出し | §3-1（８） | ○ | `:55`（`allowed_mentions` を空） |
| L7 Decision 5・表題 | §4-1 | ○ | `:121`・`:126` |

## 2. 第 2 版で新しく書いた事実の照合（見る点 2）

| 設計の箇所 | 引用 | 実物 | 結果 |
|---|---|---|---|
| §2-1 `:24` | note 2000 字 `ops.py:464` | `backend/app/routers/ops.py:464`（`max_length=2000`） | 合う |
| §2-1 `:24` | detail 8000 バイト `:41`・表 8192 | `backend/app/routers/ops.py:41`・`migrations/20261016_100000_create_ops_incident_tables.sql:58` | 合う |
| §2-1 `:24` | `ai_started_at` の列 | `migrations/20261016_100000_create_ops_incident_tables.sql:25`・`backend/app/routers/ops.py:51` | 合う |
| §2-1 `:25` | actor は 4 つ | `migrations/20261113_200000_add_ops_case_report_kind.sql:59` | 合う。後の migration でこの制約を変えた物は無い（`migrations/` を制約名で検索） |
| §2-1 `:26` | 報告は 1 件に 1 通・2 通目は 409 | `backend/app/routers/ops_case.py:502`（「1 件に種類ごと 1 通」）・`:518`（`ON CONFLICT (incident_id, kind)`）・`migrations/20261113_200000_add_ops_case_report_kind.sql:22`（一意 `(incident_id, kind)`） | 合わない（L1）。引いた段階4 設計 `docs/handoff/ai-ops-247/stage4-design.md:15-16` は便2a より前の書き方 |
| §2-1 `:26` | 報告の GET は無い | `backend/app/routers/ops_case.py` の口は `:273`・`:308`・`:350`・`:392`・`:418`・`:498`・`:607`・`:674` | 合う |
| §2-1 `:27` | 段階4 設計 `:82`・要件 `:157-158`・`:167`・`:169` | `docs/handoff/ai-ops-247/stage4-design.md:82`・`docs/handoff/ai-ops-247/stage4-requirements.md:157-158`・`:167`・`:169` | 合う |
| §2-2 `:32-33` | G3 `:117`・G4 `:118`・G7 `:121` | `docs/handoff/ai-ops-247/server-agent-design.md:117`・`:118`・`:121` | 合う |
| §3-3 `:77` | 指示書のある種類 | `docs/ai-agents/ops-incident-agent.md:156` 〜 `:282` の見出し（§3-2〜§3-13 の 12 種） | 合う。Discord 発の行（`alertname='discord-bug-report'`）は 12 種に無い（L9） |
| §3-4 `:91` (a) | ボットの鍵の場所を `InaccessiblePaths=` に足す | G8 は `ReadWritePaths=/home/ops-agent`・`InaccessiblePaths=/home/ubuntu /root`（`docs/handoff/ai-ops-247/server-agent-design.md:122`） | 矛盾なし。守衛の unit だけに足すので今の担当はボットの鍵を読める |
| §3-5 `:98` | raw.githubusercontent.com から取る・リポジトリは公開 | 調べ係も raw.githubusercontent.com から読む決まり（`docs/ai-agents/ops-incident-agent.md:134`） | 公開かどうかは審査役は確かめていない（未確認） |
| §4-1 `:119`・`:123` | ADR の「今」の文 | `docs/adr/ADR-1012-ai-ops-247.md:28`・`:35` | 一字一句合う |
| §4-2 `:130-134` | 要件 `:112`・`:43`・`:54`・`:232`・`:157-158` | `docs/handoff/ai-ops-247/stage4-requirements.md` の同じ行 | 合う |

## 3. 新しく作った決まりと要件・段階4 設計の照合（見る点 3）

| 要件・設計 | 設計の決まり | 結果 |
|---|---|---|
| B2 1 時間 20 回（要件 `:157`） | 渡した回数で数える・渡し直しを含む（`:83`） | 合う。/fire は渡した回数を超えないので routines の 30 回より下 |
| B3 1 日 20 回（要件 `:158`） | 同上 | 合う。ただし R2 の渡し直しが枠を食う |
| O2 直る札は直す係が先（要件 `:167`） | 件を受け取るの選び方 (b)（`:77`） | 合う |
| O4 急がない札は朝 9:00 に前日分をまとめて 1 回だけ起こす（要件 `:169`） | 1 件だけ選ぶ・1 回渡すと守衛 1 回（`:77`・`:83`） | 食い違う（R3） |
| R4 記録 1 件につき 1 回 AI を起こす（要件 `:112`） | 15 分たっても `ai_started_at` が空なら 1 回だけ渡し直す（`:77`） | 渡し直しで同じ件に守衛が 2 回起きうる。要件の書き直し案に無い（L7） |
| R5 上限を超えたら起こさず Discord に知らせる（要件 `:113`） | 上限なら 0 件を返す（`:77`） | 知らせる者と区別の道が無い（R4） |
| R6 全停止で 1 回も起こさない（要件 `:114`） | 全停止なら 0 件・調べを頼むも断る（`:77`・`:79`）・KG4 | 合う |
| 段階4 設計 `:82` 数えと全停止は 1 か所 | 件を受け取る 1 か所（`:84`） | 合う |
| 段階4 設計 C1-2 報告を読む GET（`docs/handoff/ai-ops-247/stage4-design.md:93`） | 報告を読む（`:80`） | 合う。ただし種類の名指しが無い（L1） |

## 4. 直さないと作れない・壊れる点

### R1 守衛が調べ係の報告を待つ道が無い

- 設計: 守衛は「調べを頼む」の後、「報告を読む」で報告を読む（`docs/handoff/ai-ops-247/guard-placement-design.md:52-54`）。守衛の道具は Read と中継の 4 つだけ（`:90`）。
- 事実: 調べ係の報告は別の routine が後から書く（`backend/app/routers/ops_case.py:498`）。起こしてから終わるまで実測 23 秒（`docs/handoff/ai-ops-247/stage4-trials.md:21`、設計 `:200` が引く）。
- 穴: `claude -p` の守衛には待つ道具が無い。「報告を読む」をすぐ呼ぶと報告はまだ無く、守衛は道具を何度も呼び続けるか、報告の無いまま終わる。報告が来ないとき（調べ係が落ちた）の終わり方も無い。
- 直し方: §3-3 の「報告を読む」に待ち方を書く。例: 中継の道具の中で、報告が届くまで最大 N 分（例 10 分）待ってから返す（長く待つ形）。N 分で届かなければ「届かなかった」を返し、守衛は「報告なし」のまとめを書いて終わる。待つ間も守衛は同時に 1 つまで（`:92`）なので、N 分は T-g2 と KG8 の試しに足す。別の形（報告が届いたら守衛をもう一度起こす）にするなら、それも 1 回と数えるのかを §3-3 の数えの約束に書く。

### R2 順番待ちの間に 15 分の渡し直しが走る

- 設計: 中継は 30 秒ごとに「件を受け取る」を呼ぶ（`docs/handoff/ai-ops-247/guard-placement-design.md:49`）。同時に動く守衛は 1 つまでで「件は順番待ち」（`:92`）。渡してから 15 分たっても `ai_started_at` が空なら 1 回だけ渡し直し、渡し直しも 1 回と数える（`:77`）。
- 穴: 中継が受け取った件を自分の中で順番待ちにすると、前の守衛が R1 の待ちを含めて 15 分を超えたとき、待っている件は `ai_started_at` が空のまま 15 分を過ぎ、保守 API が同じ件をもう一度渡す。同じ件の守衛が 2 回起き、B3 の 20 回を渡し直しが食う。
- 直し方: §3-1（２）と §3-4 に「中継は守衛が動いていない時だけ『件を受け取る』を呼ぶ。順番待ちは保守 API の側（まだ渡していない件）に置き、中継の中に件をためない」と書く。KG5 に「守衛が動いている間は中継が『件を受け取る』を呼ばない（中継の試験）」を足す。

### R3 要件 O4「まとめて 1 回」と「1 件ずつ渡す」が食い違う

- 事実: O4 は急がない札を「毎朝 9:00 に前日分をまとめて 1 回だけ起こす」（`docs/handoff/ai-ops-247/stage4-requirements.md:169`）。
- 設計: 「件を受け取る」は O4 に合う件を「1 件だけ選ぶ」（`docs/handoff/ai-ops-247/guard-placement-design.md:77`）。1 回渡すと守衛が 1 回起きる（`:83`）。
- 穴: 前日の急がない件が 5 件なら、朝 9:00 から守衛が 5 回起き 5 回数える。O4 の「1 回だけ」と合わず、数えの約束（`:83`）も O4 の件で崩れる。
- 直し方: どちらかに決めて書く。(a) 9:00 の急がない件は 1 回の受け取りでまとめて渡し 1 回と数える（「件を受け取る」の返す形・「件を読む」「調べを頼む」の 1 件 1 回の決まりを、まとめた組の扱いに書き足す）。(b) 1 件ずつ渡す形を残すなら、§4-2 に O4 の書き直し案（「9:00 から順に 1 件ずつ起こす。数えは件の数」）を足す。

### R4 0 件の理由を区別しないので、要件 R5 の知らせと §5 の止める条件が作れない

- 事実: 要件 R5 は「上限を超えたら起こさず、Discord に知らせる」（`docs/handoff/ai-ops-247/stage4-requirements.md:113`）。
- 設計: 「件を受け取る」は全停止・上限・渡す件なしのどれでも 0 件を返す（`docs/handoff/ai-ops-247/guard-placement-design.md:77`）。止める条件に「1 日の回数が 20 回に届いた」で「中継を止めて PO に報告する」がある（`:148`）。数えは保守 API だけが持つ（`:84`）。
- 穴: 中継は 0 件の理由が分からないので、上限に届いたことを Discord に出せず、§5 の止める条件も誰も見つけられない。
- 直し方: 「件を受け取る」の返事に理由（例 `none`・`halted`・`limit_hour`・`limit_day`）を足し、中継は上限の理由を受けたら Discord の守衛の部屋に 1 回だけ知らせる、と §3-1（２）・§3-3 に書く。数えは保守 API のまま（中継は理由を表示するだけ）。KG5 に「上限の理由が返り、Discord に 1 回だけ出る」を足す。

## 5. 軽い指摘

- L1 §2-1 `docs/handoff/ai-ops-247/guard-placement-design.md:26` の「1 件に 1 通」は、main では「1 件に種類ごと 1 通」（`backend/app/routers/ops_case.py:502`・`:518`・`migrations/20261113_200000_add_ops_case_report_kind.sql:22`）。「報告を読む」（`:80`）は `kind='investigation'` の 1 通を返すと名指しする。§11 `:212` の C3-1 も「表は便2a で入った・v1 は investigation だけ使う」に合わせる。
- L2 「まとめを書く」の出来事の kind が無い（`:81`）。今の kind は `notified`・`resolved`・`annotated`・`first_aid`・`ai`・`halt`・`case_report`（`migrations/20261113_200000_add_ops_case_report_kind.sql:40`）。今の `ai` を使うか、新しい値を足すか（足すなら便 G1 の migration に入れる）を §3-3 に書く。
- L3 指示書の §3-0 は「読む担当: サーバーに起こされたクラウドのまとめ役（Opus）」「調べ係への依頼に写して渡す」と書く（`docs/ai-agents/ops-incident-agent.md:116`）。守衛はこれを読むので、§4-2 に指示書 §3-0 の書き直し案を足し、承認後の確かめ方（`:135`）の `git grep` の対象に `docs/ai-agents/ops-incident-agent.md` を足す。「写して渡す」と「調べてほしいこと 2,000 字まで」（`:79`）の関係（指示書の節は調べ係が repo から読む・`:181`）もそこで書く。
- L4 `blockReadsOutsideWorkingDirectories` を「守衛の設定だけに入れる」（`:89`）の入れ方が無い。今の担当も同じ `ops-agent` なので `~/.claude/settings.json` に入れると担当にも効く。`--settings <守衛だけのファイル>` で渡すと書く（公式 settings の「Change a setting for one session」に `--settings` が載っていることを 2026-11-29 に読んだ）。
- L5 守衛が「件を読む」の後に落ちると、`ai_started_at` が入っているので渡し直されず、まとめも Discord の知らせも出ない。中継が、渡した件に一定の時間（例 R1 の N 分＋10 分）まとめが無ければ Discord に「守衛がまとめを書かずに終わった」と出す、と §3-1 に書く。
- L6 KG5（`:160`）の「1 日」「日をまたぐ」の日の境が JST か UTC か無い。B3 の数えの境を §3-3 に書く（O4 の 9:00 が JST なら JST に揃える）。
- L7 渡し直しで同じ件に守衛が 2 回起きうるのは、要件 R4「記録 1 件につき 1 回」（`docs/handoff/ai-ops-247/stage4-requirements.md:112`）の例外になる。§4-2 の R4 の書き直し案（`:130`）に「途中で止まった件の渡し直し 1 回を除く」を足す。
- L8 KG1 の基準名「AI の処理から…ボットの鍵を読めない」（`:156`）は、今の担当（同じ `ops-agent` の AI）がボットの鍵を使うので言葉が強すぎる。「守衛の処理から」に直す（検証方法はすでに守衛の unit の話）。
- L9 Discord 発の行は `ai_started_at` を注記で書かせない決まりがある（`backend/app/routers/ops.py:58-61`・`:509`・`docs/handoff/discord-pdca-bin15/design.md:72`）。指示書の 12 種に無いので渡らないはずだが、「件を受け取る」の選び方 (b)（`:77`）に「`labels.source='discord'` の行は渡さない」と明記し、KG5 の試験に 1 行足す。
- L10 K4（`:173`）の「守衛の作業の場所の外の読み取り」は、組み込みの Read で起きるので中継の記録には残らない。守衛の `claude -p` の出力（道具の呼び出しと断られた記録）を件ごとに残す場所を §7 に書き、K4 の確かめ方に足す。

## 6. 受入条件が○×で判定できるか（見る点 4）

- KG1〜KG4・KG6〜KG9: ○×で判定できる。
- KG5: R2・R4・L6 を足せば判定できる。今のままでも書いてある 4 つの項目は判定できるが、R2・R3・R4 の穴を試さない。
- KG8: `ai_started_at` で測る形になり判定できる。R1 の待ちは KG8 の後なので KG8 には効かない。
- K1〜K6: 判定できる。K4 は L10 の記録が無いと守衛の分を見られない。

## 7. 外の資料（審査役が 2026-11-29 に読めたか）

- `permissions.blockReadsOutsideWorkingDirectories`: 公式の settings のページ（code.claude.com/docs/en/settings）で、この鍵があり、どの場所の `true` も効き、v2.1.257 以降と書いてあることを読めた。設計 `:41` の「`~/.claude/` の中のファイルは読めるまま」の例外の文は settings-reference の項にあり、今回は読んでいない（未確認）。ログインの鍵が例外に入るかは T-g4 のままでよい。
- `--settings` で 1 回の起動だけ設定を渡せること: 同じページで読めた（L4）。
- systemd `IPAddressDeny=` と AF_UNIX・Bun の `unix:`: 今回は読んでいない（未確認）。T-g1 で確かめる形のままでよい。
- GitHub のリポジトリが公開か: 確かめていない（未確認）。

## 8. 戻し方

- この文書は審査の結果だけの追加なので、消す PR で戻る。
