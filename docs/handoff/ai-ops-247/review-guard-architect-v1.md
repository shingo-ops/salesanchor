<!-- バッククォート内のパスはリポジトリルートからのフルパスのみ。 -->
# 守衛の設計の審査（architect・第 1 回）

> 同じ会社の AI どうしの審査です（設計: Claude Opus／審査: クラウドの審査役 Claude）。PO の承認の代わりにはなりません。

- 審査した物: origin/release/ai-ops-guard-placement-design 1d5acd13c の `docs/handoff/ai-ops-247/guard-placement-design.md`（186 行・全文）
- 照らした物: origin/main 8db7ed6a2 の `backend/app/routers/ops.py`・`backend/app/routers/ops_case.py`・`docs/adr/ADR-1012-ai-ops-247.md`・`docs/handoff/ai-ops-247/stage4-design.md`・`docs/handoff/ai-ops-247/stage4-requirements.md`・`docs/handoff/ai-ops-247/server-agent-design.md`・`docs/handoff/ai-ops-247/card-stage1-bin2.md`（ほかに引用の確かめで `docs/handoff/ai-ops-247/stage4-trials.md`・`docs/handoff/discord-ops-intake/recon.md`・`docs/adr/ADR-1052-cloud-case-ai.md`・`migrations/` を読んだ）
- 審査日: 2026-11-29

## 判定: REVISE

1. 引いた行番号と事実は、読んだ範囲で全部合っていた（§1）。決まりの置き場（数え・全停止は保守 API 1 か所）の方向も段階4 設計と合う。
2. ただし受入条件のうち KG6 と KG8 は、書いたとおりでは○にできない（守衛は外の 443 に出ないと動かない・「件を読んだ」注記を書く道具が無い）。守衛の起動の数え方と、指示書を守衛へ届ける道も決まっておらず、このままでは作れない。
3. 「AI の処理から鍵を読めない」という ADR の書き直し案は、設計の本文（§3-2「AI の処理から読める鍵は今の 2 つのまま」）と食い違う。守衛の Read とまとめの書き込みを通る漏れ道を塞ぐ条件が要る。

## 1. 行番号と事実の照合（見る点 1）

| 設計の箇所 | 引用 | 実物 | 結果 |
|---|---|---|---|
| §2-1 | ADR-1012:25 経路の正本は Alertmanager 1 本 | `docs/adr/ADR-1012-ai-ops-247.md:25` | 合う |
| §2-1 | card-stage1-bin2:109-122 KumaMonitorDown | `docs/handoff/ai-ops-247/card-stage1-bin2.md:109-122`（`uptime_kuma` 組と KumaMonitorDown） | 合う |
| §2-1 | ADR-1012:26・受け口 ops.py:230 | `docs/adr/ADR-1012-ai-ops-247.md:26`・`backend/app/routers/ops.py:230`（`POST /ops/alertmanager`） | 合う |
| §2-1 | GET /ops/incidents ops.py:292-328 | `backend/app/routers/ops.py:292-328` | 合う |
| §2-1 | GET /ops/control :738-756 | `backend/app/routers/ops.py:738-756` | 合う |
| §2-1 | require_ops_reader :115-130 | `backend/app/routers/ops.py:115-130`（`OPS_API_TOKEN` か super admin） | 合う |
| §2-1 | 注記 :478・人の報告 :573・閉じる :628・全停止 :758 が同じ鍵 | `backend/app/routers/ops.py:478-482`・`:573-576`・`:628-632`・`:758-761`（どれも `Depends(require_ops_reader)`） | 合う。なお再開 `:767-770` は super admin だけ |
| §2-1 | 報告を読む GET が無い | `backend/app/routers/ops_case.py` の口は `:273`・`:308`・`:350`・`:392`・`:418`・`:498`・`:607`・`:674` で、報告の GET は無い | 合う |
| §2-1 | 段階4 設計 §1 E2・E3 | `docs/handoff/ai-ops-247/stage4-design.md:15-16` | 合う |
| §2-1 | 段階4 設計 :82 | `docs/handoff/ai-ops-247/stage4-design.md:82`（サーバーだけが AI を起こす・数えと全停止が 1 か所） | 合う |
| §2-1 | 要件 :157-158・:167・:169 | `docs/handoff/ai-ops-247/stage4-requirements.md:157-158`（B2・B3 とも 20 回）・`:167`（O2）・`:169`（O4） | 合う |
| §2-2 | 担当の設計 §12-8 | `docs/handoff/ai-ops-247/server-agent-design.md:160-163`（03:21:11 JST 起動・`claude --channels`） | 合う |
| §2-2 | G3 :117・G4 :118・G7 :121 | `docs/handoff/ai-ops-247/server-agent-design.md:117`・`:118`・`:121` | 合う |
| §2-2 | `server.ts:806` | 設計にフルパスが無い。出どころは `docs/handoff/discord-ops-intake/recon.md:52` | 中身は合う（L1） |
| §4-1 | ADR-1012:28・:35 の「今」の文 | `docs/adr/ADR-1012-ai-ops-247.md:28`・`:35` | 一字一句合う |
| §4-2 | 要件 :112（R4）・:43（役割の表） | `docs/handoff/ai-ops-247/stage4-requirements.md:112`・`:43` | 合う |
| §8 U-s | 担当の設計 :35 | `docs/handoff/ai-ops-247/server-agent-design.md:35`（ordinary, individual usage の未明言） | 合う |
| §9 | ADR-1012:34-38 | `docs/adr/ADR-1012-ai-ops-247.md:34-38` | 合う |
| §9 | stage4-trials:21 23 秒 | `docs/handoff/ai-ops-247/stage4-trials.md:21` | 合う |
| §9 | 担当の設計 :101 | `docs/handoff/ai-ops-247/server-agent-design.md:101` | 合う |
| §7 | ADR-1052 :96 90 日 | `docs/adr/ADR-1052-cloud-case-ai.md:96`（CASE_AGENT_TOKEN は 90 日で更新） | 合う |
| §3-3 | まとめは「今の注記の口と同じ形」で 8,192 バイトまで | `backend/app/routers/ops.py:41`（入口は 8000 バイトで止める）・`:464`（note は 2000 字まで） | 合わない（R7） |

## 2. 直さないと作れない・壊れる点

### R1 守衛の届く先「AF_UNIX のつなぎ口 1 つだけ」と KG6 が、守衛の動く条件と食い違う

- 事実: G7 は「外の 443 番は塞がない」で、確かめ方に `https://api.anthropic.com` に繋がること（○）を含む（`docs/handoff/ai-ops-247/server-agent-design.md:121`）。`claude -p` は Anthropic の API に届かないと動かない。
- 設計: §3-2 の表（`docs/handoff/ai-ops-247/guard-placement-design.md:58`）は守衛の届く先を「AF_UNIX のつなぎ口 1 つだけ」とし、KG6（`:136`）は「AF_UNIX のつなぎ口にだけ届く」を○の条件にしている。このままでは KG6 は必ず×になる。
- 直し方: `:58` の届く先を「G7 のとおり（内側の網・prod1・監視は塞ぐ。外の 443 と名前を引く番地 1 つは開く）＋中継の AF_UNIX のつなぎ口」に直す。KG6 の検証方法を「19100 番と `http://49.212.160.98:3000` に届かない・守りを外すと届く。`https://api.anthropic.com` には届く。AF_UNIX では中継のつなぎ口に届く」に直す。外の 443 が開いていても守衛に網の道具が無いこと（`--tools`／`--disallowedTools` で外す。L2）を守りの根拠として書く。

### R2 守衛の起動の数え方と「渡す件」の受け渡しが決まっていない

- 事実: 段階4 設計は数え（R5・B2・B3）と全停止（R6）を 1 か所に置く（`docs/handoff/ai-ops-247/stage4-design.md:82`）。B3 の数える物は「AI を起こす回数」（`docs/handoff/ai-ops-247/stage4-requirements.md:158`）。
- 設計: §3-3（`docs/handoff/ai-ops-247/guard-placement-design.md:77`）は「調べを頼む口だけが数える」と書き、同じ行で「守衛の起動の回数も『守衛に渡す件』の口が渡した件の数で決まり、同じ数えの中に入る」と書く。中継は 30 秒ごとに GET を読む（`:45`）。
- 穴: (a) GET が件を「渡した」とする時点（読んだら印を付けるのか・中継が受け取りを返すのか）が無い。印が無いと 30 秒ごとに同じ件が返り、守衛が何度も起きる。中継が受け取った直後に落ちると件が消えるか二重になる。(b) 渡した件のうち調べを頼まなかった件（全停止で断られた・守衛が要らないと判断した）は「調べを頼む」の数えに入らず、守衛の Opus の起動が 1 日 20 回を超えうる。(c) 1 件で Opus（守衛）と Sonnet（調べ係）の 2 回 AI が起きる。B3 の「AI を起こす回数」が件の数か起動の数かが決まっていない。
- 直し方: §3-3 に受け渡しの約束を書く。例: 「GET は未渡しの件を 1 件だけ返し、同じ処理の中で渡した時刻を記録に付ける（ここで B2・B3 を数え、全停止・O2・O4 もここで判断）。渡した件は二度返さない。調べを頼むは渡した件 1 件に 1 回まで」。B3 は「件の数（1 件＝守衛 1 回＋調べ 1 回）」と読むことを §4-2 に足す。渡した時刻を表に持つなら migration（GO #番号）になるので §5 の便 G1 に書く。KG5 に「GET が 21 件目を渡さない」「同じ件を 2 回渡さない」を足す。

### R3 「AI の処理から鍵を読めない」と本文が食い違い、守衛からの漏れ道がある

- 事実: 担当の利用者 `ops-agent` の家にはログインとボットの鍵の 2 つがある（`docs/handoff/ai-ops-247/server-agent-design.md:117`）。守衛も同じ `ops-agent` で動き、Read を持つ（`docs/handoff/ai-ops-247/guard-placement-design.md:58`・`:81`）。設計自身が「AI の処理から読める鍵は今の 2 つのまま増えない」と書く（`:62`）。Read が作業の場所の外を読めないことは、Discord からはまだ試していない（`docs/handoff/ai-ops-247/server-agent-design.md:163`）。
- 食い違い: ADR の Why の書き直し案（`docs/handoff/ai-ops-247/guard-placement-design.md:104`）は「AI の処理から鍵を読めない」と言い切る。
- 漏れ道: 守衛が Read でボットの鍵を読めた場合、「まとめを書く」で記録の注記に書き、中継がそれを Discord の守衛の部屋に出す（`:50-51`）。KG1（`:131`）は中継の鍵しか見ていない。
- 直し方: (a) 守衛の作業の場所を指示書だけを置く場所（R6）に決め、`--permission-mode dontAsk` に加えて Read の拒否の規則で `ops-agent` のログイン・ボットの鍵の場所を名指しで断る（規則の書き方は導入時に公式資料で照らす。T-g4 に足す）。(b) KG1 に「守衛にボットの鍵の場所とログインの場所を Read させて断られる」を足す。(c) ADR の書き直し案を「AI の処理から本番の鍵（保守・DB・/fire）を読めない。AI の処理の家に置くのは自分のログインとボットの鍵だけ」のように本文と同じ事実に直す。

### R4 KG8 の測る点「守衛の『件を読んだ』注記」を書く道が無い

- 設計: KG8（`docs/handoff/ai-ops-247/guard-placement-design.md:138`）は「最初の通知」から守衛の「件を読んだ」注記まで。守衛の道具 4 つ（`:69-72`）のうち注記を書くのは「まとめを書く」だけで、読んだ時に注記は書かれない。
- 事実: 要件 G3 は「最初の通知」と「AI 着手」の時刻差で測る（`docs/handoff/ai-ops-247/stage4-requirements.md:22`）。注記で書ける列に `ai_started_at` がある（`backend/app/routers/ops.py:51`）。
- 直し方: 「件を読む」の口（保守 API）が初回に `ai_started_at` を入れる（または事象を 1 行足す）と §3-3 に書き、KG8 をその列で測る形に直す。

### R5 要件の書き直し案に漏れがある

- 事実: 要件には「クラウドの Opus を起こす」が §4-2 の 2 か所のほかに残る。F2（`docs/handoff/ai-ops-247/stage4-requirements.md:54`「クラウドの Opus を起こす｜サーバー」）・ロードマップの便5（`:232`「サーバーがクラウドの Opus を起こす部品」）。
- 直し方: §4-2 に F2 と `:232` の書き直し案を足す。書き直した後の要件に「クラウドの Opus がまとめ役」の文が残らないことを、承認後の PR の確かめ方として書く。

### R6 指示書を守衛へ届ける道が決まっていない

- 設計: 守衛は指示書 12 種から種類を選ぶ（`docs/handoff/ai-ops-247/guard-placement-design.md:47`）。指示書の正本は `docs/ai-agents/ops-incident-agent.md` 1 か所で、守衛と調べ係が読む（`:155`）。
- 事実: 守衛の道具は中継の 4 つと Read だけで（`:81`）、`ops-agent` には GitHub の鍵を置かない（`docs/handoff/ai-ops-247/server-agent-design.md:117`）。prod2 のどこに指示書があり、誰がいつ新しくするかが設計に無い。
- 直し方: 置き場（例: 守衛の作業の場所の中の読み取りだけの写し）と、更新する者（中継か管理者の台本）、版の確かめ方（例: main の commit を注記に残す）を §3-4 と §7 に書く。写しを置く場合「書き写さない」（`:155`）との関係も書く。

### R7 まとめの大きさと記録の書き手の名が、今の表・口と合わない

- 設計: 「まとめを書く」は「今の注記の口と同じ形」で 8,192 バイトまで（`docs/handoff/ai-ops-247/guard-placement-design.md:72`）。
- 事実: 今の注記の口は note を 2000 字まで（`backend/app/routers/ops.py:464`）、detail 全体を 8000 バイトで止める（`:41`。表の制約が 8192）。書き手の名 `actor` は表の制約で `alertmanager`・`ops_token`・`super_admin`・`case_agent` だけ（`migrations/20261113_200000_add_ops_case_report_kind.sql:59`）。
- 直し方: まとめの上限を「note 2000 字・detail 8000 バイト（今の口と同じ）」にするか、別の入れ物にするかを決めて書く。守衛の書き込みを人や相談係と区別するなら actor の制約を広げる migration が要るので、§5 の便 G1 の「表を変えるなら」を「actor の値を足す migration（GO #番号）が要る」と言い切る。

## 3. 軽い指摘

- L1 §2-2（`docs/handoff/ai-ops-247/guard-placement-design.md:31`）の `server.ts:806` はフルパスでない。根拠として `docs/handoff/discord-ops-intake/recon.md:52` を併記する。
- L2 KG2 の「道具は 4 つだけ」は、起動の形（`:81`）で Read も渡すので 5 つ。公式の CLI の表では `--allowedTools` は「聞かずに通す」一覧で、組み込みの道具を外すのは `--tools`、MCP の道具を断るのは `--disallowedTools`（cli-reference の `--allowedTools`・`--tools`・`--disallowedTools` の行。2026-11-29 に読んだ）。起動の形に `--tools "Read"` を足すと、一覧に無い組み込みの道具が会話から消え、KG2 が強くなる。
- L3 つなぎ口のファイルの持ち主・権限と、中継が相手の利用者を確かめるか（相手の利用者番号を読む等）が無い。今の担当も同じ `ops-agent` なので利用者では区別できない（担当は Bash を持たないので今は繋げない・`docs/handoff/ai-ops-247/server-agent-design.md:118`）。prod2 のほかの利用者から繋げないことを KG に足すとよい。
- L4 KG5 の「1 時間 21 件目」は、B2 と B3 がどちらも 20（`docs/handoff/ai-ops-247/stage4-requirements.md:157-158`）なので 1 日の上限と区別できない。時間の上限だけを確かめるなら、日をまたぐ 1 時間で試すと書く。
- L5 K4（`docs/handoff/ai-ops-247/guard-placement-design.md:147`）の確かめ方は調べ係の実行記録だけで、守衛の行いが入っていない。止める条件（`:123`）は守衛も含むので、守衛の道具の呼び出しの記録（中継の記録）も見る。
- L6 中継が Discord に出すまとめは AI が書いた文なので、一斉の呼び出しが効かない形で出す（webhook の mention を切る）と §3-1（８）に書く。
- L7 ADR-1012 の Decision 5（`docs/adr/ADR-1012-ai-ops-247.md:29`）と表題（`:1`）は「B」「Claude Code routines」を前提に書いてある。Decision 4 を書き直すと「B」が何かが本文から消えるので、§4-1 に一言（B＝守衛＋調べ係の組、など）足す。

## 4. 見る点ごとのまとめ

- (1) 行番号: §1 の表のとおり。合わないのは R7 の大きさの 1 件、フルパスの抜けが L1 の 1 件。
- (2) 数えの置き場: 全停止と「調べを頼む」の数えは保守 API 1 か所で、中継と守衛に数えは無い（`docs/handoff/ai-ops-247/guard-placement-design.md:76-77`・`:157`）。段階4 設計 `:82` と方向は合う。ただし守衛の起動を数える受け渡しの約束が無い（R2）。
- (3) 守り: 中継の鍵は別の利用者と `InaccessiblePaths=/home/ops-relay` で守る形で、守衛の鍵は 4 つの口だけ（全停止・閉じる・人の報告を通さない）。穴は網の書き方（R1）・同じ利用者の鍵の読み取り（R3）・つなぎ口の相手の確かめ（L3）。
- (4) ○×の判定: KG1〜KG5・KG7 と K1〜K6 は○×で判定できる。KG6 は R1、KG8 は R4 を直すまで判定できない。
- (5) 書き直し案: R3（Why の文）・R5（要件の漏れ）・L7（Decision 5）。
- (6) 外の資料（審査役が 2026-11-29 に読めたか）:
  - systemd `IPAddressDeny=` が AF_INET・AF_INET6 だけを対象にすること: **未確認**（www.freedesktop.org がこのクラウドの網の許可に無く読めなかった）。
  - channels: 確認できた。code.claude.com の channels-reference「Test during the research preview」に、開発用の印は確認の画面の後に許可一覧を外すこと、`-p` や Agent SDK では印が無視されること。同じページの「Package as a plugin」に、Team と Enterprise では管理者が `allowedChannelPlugins` で許可一覧を差し替えられること。
  - `claude -p` の印: 確認できた。cli-reference に `--permission-mode` が `dontAsk` を受けること、`--strict-mcp-config` が `--mcp-config` で渡した物だけを読むこと。
  - Bun の `Bun.serve` の `unix:`: **未確認**（bun.com がこのクラウドの網の許可に無く読めなかった）。T-g1 の試しで確かめる形のままでよい。

## 5. 戻し方

- この文書は審査の結果だけの追加なので、消す PR で戻る。
