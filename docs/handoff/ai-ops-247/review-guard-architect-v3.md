<!-- バッククォート内のパスはリポジトリルートからのフルパスのみ。 -->
# 守衛の設計の審査（architect・第 3 回）

> 同じ会社の AI どうしの審査です（設計: Claude Opus／審査: クラウドの審査役 Claude）。PO の承認の代わりにはなりません。

- 審査した物: origin/release/ai-ops-guard-placement-design 220da9153 の `docs/handoff/ai-ops-247/guard-placement-design.md`（第 3 版・267 行・全文）
- 前回の指摘: origin/release/ai-ops-guard-review2 の `docs/handoff/ai-ops-247/review-guard-architect-v2.md`
- 照らした物: origin/main 5068789c6 の `backend/app/routers/ops.py`・`backend/app/routers/ops_case.py`・`migrations/20261016_100000_create_ops_incident_tables.sql`・`migrations/20261113_200000_add_ops_case_report_kind.sql`・`docs/adr/ADR-1012-ai-ops-247.md`・`docs/ai-agents/ops-incident-agent.md`・`docs/handoff/ai-ops-247/stage4-design.md`・`docs/handoff/ai-ops-247/stage4-requirements.md`・`docs/handoff/ai-ops-247/server-agent-design.md`。設計が根拠にした 8db7ed6a2 から 5068789c6 までに、これらのファイルの差は無い（`git diff --stat 8db7ed6a2 origin/main -- <上のファイル>` が空）。
- 外の資料: code.claude.com/docs/en/settings と code.claude.com/docs/en/cli-reference を 2026-11-29 に読んだ（§7）。
- 審査日: 2026-11-29

## 判定: REVISE

1. 前回の R1〜R4・L1〜L10 の 14 件は、本文で全部手が入っていた。第 3 版で新しく引いた行番号は origin/main と合う。ただし報告の種類（L1）と B3 の根拠の言い方（L2）の 2 か所は事実と合わない。
2. 前回 R3（O4）の直しで、「件を受け取る」の選び方と §4-2 の O4 の書き直し案が食い違ったまま残り、KG5 に O2・O4 の試験が無い（R1）。§4-1 の Decision 4 の書き直し案が「守衛が 1 回起き」と書き、前半と後半の 2 段と合わない。ADR が優先なので、このままだと実装が ADR と食い違う（R2）。
3. §3-1（１０）の「前半か後半の守衛が 10 分たってもまとめを書かずに終わった」は、前半がふつうにまとめを書かずに終わる（調べを頼んで終わる）ので、文のとおり作ると毎回の件を手放してしまう（R3）。

## 1. 前回の指摘ごとの○×

| 指摘 | 設計の直した所 | 結果 | 見た所 |
|---|---|---|---|
| R1 報告を待つ道 | §3-1（４）〜（８）・§3-3・§3-4 道具・KG2・T-g2 | ○ | 待つのは中継で最大 10 分（`docs/handoff/ai-ops-247/guard-placement-design.md:55`）。守衛を前半と後半に分けた（`:52-56`）。道具の分け方 `:95`・KG2 `:174`・T-g2 `:209`。10 分の根拠（23 秒の約 26 倍）は `docs/handoff/ai-ops-247/stage4-trials.md:21`（23 秒）と合う |
| R2 順番待ちと渡し直し | §3-1（２）・§3-4・KG5 | ○ | 手が空いた時だけ受け取る・中継に件をためない `:50`・同時 1 つ `:98`・KG5 の中継の試験 `:177` |
| R3 O4 | §3-3「O4 の扱い」・§4-2 O4 | ×（新しい R1） | 1 件ずつに決めた `:88` と書き直し案 `:137` は出た。ただし「件を受け取る」(b) の「朝 9:00 JST 以降に渡す」`:80` と書き直し案「前日分を 1 件ずつ」`:137` が食い違い、KG5 に O4 の試験が無い |
| R4 0 件の理由 | §3-1（３）・§3-3・§5・KG5 | ○ | 理由 4 つ `:51`・`:80`、止める条件 `:165`、KG5 `:177`。要件 R5（`docs/handoff/ai-ops-247/stage4-requirements.md:113`）と合う |
| L1 報告は種類ごと 1 通 | §2-1・§3-3・§11 | ○（ただし新しい L1） | `:27`・`:83`・`:229`。「今の種類は investigation」は事実と合わない（§2 の表） |
| L2 出来事の種類 | §2-1・§3-3・§7 | ○ | `:26`・`:84`・`:90`・`:199` |
| L3 指示書 §3-0 | §4-3・§4-4 | ○ | `:145-148`・`:152` |
| L4 設定の入れ方 | §3-4 | ○（ただし新しい L3） | `:94`。`--settings` の仕様は公式と合う（§7）。一覧（`permissions.allow` など）が今の担当の設定と合わさる点が無い |
| L5 守衛が途中で落ちた件 | §3-1（１０） | ×（新しい R3） | `:58` の条件が前半のふつうの終わり方に当たる |
| L6 日の境 | §3-3・§4-2 B3・KG5 | ○ | `:87`・`:141`・`:177` |
| L7 R4 の例外 | §4-2 R4 | ○ | `:136` |
| L8 KG1 の言葉 | KG1 | ○ | `:173`（「守衛の処理から」） |
| L9 Discord 発の行 | §3-3 (b)・KG5 | ○ | `:80`・`:177` |
| L10 守衛の実行の記録 | §3-4・K4・§5・§7 | ○（ただし L4） | `:96`・`:190`・`:165`・`:199`。置き場を書ける形が unit に無い（L4） |

## 2. 第 3 版で新しく書いた事実の照合（見る点 2）

| 設計の箇所 | 引用 | 実物 | 結果 |
|---|---|---|---|
| §2-1 `:26` | kind `ai` が既にある・注記の口 `ops.py:463`・表 `:40` | `backend/app/routers/ops.py:463`（`Literal["annotated", "first_aid", "ai"]`）・`migrations/20261113_200000_add_ops_case_report_kind.sql:40`（`'ai'` を含む 7 つ） | 合う |
| §2-1 `:27` | 報告は種類ごと 1 通 `ops_case.py:502`・`:518`・一意 `:22` | `backend/app/routers/ops_case.py:502`（「1 件に種類ごと 1 通」）・`:518`（`ON CONFLICT (incident_id, kind)`）・`migrations/20261113_200000_add_ops_case_report_kind.sql:22` | 合う |
| §2-1 `:27` | 今の種類は `investigation` | `backend/app/routers/ops_case.py:193`（`Literal["investigation", "verification", "effect"]`・既定 `investigation`） | 合わない（L1） |
| §3-3 `:80` | Discord 発の除外 `ops.py:58-61`・`:509` | `backend/app/routers/ops.py:58`（ADR-1039 の注）・`:59-61`（`_DISCORD_LOCKED_COLUMNS` に `ai_started_at`）・`:509`（`source == "discord"` で 422） | 合う |
| §4-3 `:146` | 指示書 §3-0 の今の文 | `docs/ai-agents/ops-incident-agent.md:116` の 1・2 文目 | 一字一句合う（3 文目「役割と流れの正本は…」は `:148` で変えないと書いてある） |
| §3-3 `:88` | B3 の根拠「記録は札を問わず全部で 1 日約 4 件」（要件 `:158`） | `docs/handoff/ai-ops-247/stage4-requirements.md:158` は「記録はログイン失敗を除くと 1 日約 4 件」。記録の 85% はログイン失敗（`docs/handoff/ai-ops-247/stage4-requirements.md:255`） | 合わない（L2） |
| §3-3 `:83` | 報告を読むは段階4 設計 C1-2 を使う | `docs/handoff/ai-ops-247/stage4-design.md:88`・`:93`（C1-2 は実行係が case-api から札で読む予備の窓） | 呼ぶ者と鍵が違う（L5） |
| §4-1 `:125`・§4-2 `:136-141` | ADR・要件の今の文 | `docs/adr/ADR-1012-ai-ops-247.md:28`・`:35`、`docs/handoff/ai-ops-247/stage4-requirements.md:43`・`:54`・`:112`・`:157-158`・`:169`・`:232` | 合う |

## 3. 新しい決まりと段階4 設計・要件の照合（見る点 3）

| 要件・設計 | 第 3 版の決まり | 結果 |
|---|---|---|
| B2 1 時間 20 回（要件 `:157`・routines の 30 回より下） | 渡した回数で数える・前半と後半で 1 回（`:86`）・1 時間は前 60 分（`:87`） | 合う。/fire は渡した回数を超えない |
| B3 1 日 20 回（要件 `:158`） | 日本時間 0:00 で切る（`:87`）・書き直し案（`:141`） | 合う。根拠の言い方は L2 |
| O2 直る札は直す係が先（要件 `:167`） | (b) の選び方（`:80`） | 合う。ただし KG5 に O2 の試験が無い（R1） |
| O4（要件 `:169`） | (b)「朝 9:00 JST 以降に渡す」（`:80`）・書き直し案「9:00 から前日分を 1 件ずつ」（`:137`） | 食い違う（R1） |
| R4 1 件 1 回（要件 `:112`） | 書き直し案（`:136`） | 合う |
| R5 上限で Discord（要件 `:113`） | 理由を返し中継が 1 回出す（`:51`） | 合う |
| R6 全停止で 0 回（要件 `:114`） | (a) `halted`・調べを頼むも断る（`:80`・`:82`）・KG4 | 合う |
| 段階4 設計 `:82` 数えは 1 か所 | 「件を受け取る」の 1 か所（`:89`） | 合う |
| 中継が報告を最大 10 分待つ | （７）（８）（`:55-56`） | 要件・段階4 設計と食い違いなし。（１０）との関係は R3 |
| 手が空いた時だけ受け取る | （２）（`:50`） | 食い違いなし。速さへの影響は L6 |
| `--settings` | §3-4（`:94`） | 公式と合う（§7）。一覧が合わさる点は L3 |
| stream-json の記録 | §3-4（`:96`） | `--output-format stream-json` と `--verbose` を付けている。公式の例（cli-reference の `--include-partial-messages`・`--input-format` の行）も `-p --output-format stream-json --verbose` の組で書く。置き場は L4 |
| ADR-1012 Decision 4 の書き直し案 | 「保守 API が渡す件ごとに守衛が 1 回起き」（`:126`） | §3-3 `:86`（守衛は多くて 2 回）と食い違う（R2） |

§4 の書き直し案で消えない食い違いは R1（O4）と R2（Decision 4）の 2 つ。

## 4. 直さないと作れない・壊れる点

### R1 O4 の選び方と書き直し案が食い違い、KG5 で O2・O4 を試さない

- 設計: 「件を受け取る」(b) は急がない札を「朝 9:00 JST 以降に渡す」（`docs/handoff/ai-ops-247/guard-placement-design.md:80`）。§4-2 の O4 の書き直し案は「毎朝 9:00（日本時間）から、前日分を 1 件ずつ起こす」（`:137`）。
- 穴: 当日の 10:00 に来た急がない件は、(b) のとおりなら 10:00 にすぐ渡り、書き直し案のとおりなら翌朝 9:00 まで待つ。実装役がどちらで作るか決まらない。KG5（`:177`）に O2・O4 の項が無く、どちらで作っても○×が付かない。
- 直し方: `docs/handoff/ai-ops-247/guard-placement-design.md` §3-3 の (b) を、書き直し案に合わせて「急がない札の件は、最初の通知が日本時間の今日 0:00 より前の件だけを、9:00 JST 以降に渡す（今日の分は翌朝）」と書く（逆に「9:00 以降はすぐ渡す」にするなら §4-2 `:137` をそれに合わせる）。KG5 に「急がない札: 前日 23:00 の件は 8:59 に渡らず 9:00 に渡る／今日 10:00 の件は今日は渡らない」「直る札: 直す係の結果が出る前は渡らない」を足す。O2 の「直らなかった」を保守 API が何で知るか（記録の列か出来事か）も (b) に 1 行書く。

### R2 ADR-1012 Decision 4 の書き直し案が「守衛が 1 回起き」で、2 段と食い違う

- 設計: §4-1 の案「保守 API が渡す件ごとに守衛が 1 回起き」（`docs/handoff/ai-ops-247/guard-placement-design.md:126`）。§3-3 の数えの約束は「1 回渡すと、守衛が多くて 2 回（前半と後半）」（`:86`）・§4-2 R4 も「1 回の中で守衛は前半と後半の 2 段」（`:136`）。
- 穴: AGENTS.md の決まりで ADR が優先する。ADR に「1 回起き」と入ると、前半と後半の 2 回の起動は ADR に反し、作った物を ADR に寄せ直すことになる。
- 直し方: `:126` の案を「保守 API が渡す件ごとに守衛が起きる（前半と後半の 2 段で、数えは 1 回）」に直す。Consequences の 1 行（`:131`）も同じ言い方にする。

### R3 §3-1（１０）の止まった件の条件が、前半のふつうの終わりに当たる

- 設計: 「前半か後半の守衛が 10 分たってもまとめを書かずに終わった…ときは…その件を手放す」（`docs/handoff/ai-ops-247/guard-placement-design.md:58`）。前半はふつう「調べを頼む」を呼んで、まとめを書かずに終わる（`:53`）。
- 穴: 文のとおり作ると、前半が調べを頼んで終わった件も「まとめを書かずに終わった」に当たり、（７）の待ち（`:55`）と後半（`:56`）が走らない。KG5 の中継の試験は後半だけを書く（`:177`）ので、この誤りを拾わない。
- 直し方: `:58` を「前半が 10 分以内に『調べを頼む』も『まとめを書く』も呼ばずに終わった、または後半が 10 分以内に『まとめを書く』を呼ばずに終わった」に直す。KG5 の中継の試験に「前半が調べを頼んで終わった件では知らせが出ず、（７）の待ちに入る」「前半がどちらも呼ばずに終わると知らせが 1 回出る」を足す。

## 5. 軽い指摘

- L1 §2-1 `docs/handoff/ai-ops-247/guard-placement-design.md:27` の「今の種類は調べの報告 `investigation`」は、main では `investigation`・`verification`・`effect` の 3 つ（`backend/app/routers/ops_case.py:193`）。「今の種類は 3 つ。守衛は `investigation` だけを読む」と書く。
- L2 §3-3 `:88` の「記録は札を問わず全部で 1 日約 4 件」は、要件では「ログイン失敗を除くと」（`docs/handoff/ai-ops-247/stage4-requirements.md:158`）。今ログイン失敗の 2 種は指示書が無く渡らない（`docs/ai-agents/ops-incident-agent.md:118`「この節に無い種類では AI を起こさない」）ので数えは合うが、ロードマップ 7・8 で 2 種の指示書を書いた後は前提が変わる（`docs/handoff/ai-ops-247/stage4-requirements.md:230`）。文を直し、「2 種を足す時に B3 を見直す」を 1 行足す。
- L3 §3-4 `:94` の `--settings` は公式と合う（1 回の起動だけ・ファイルの値より上・managed より下）。ただし公式は「most lists merge」と書く（cli-reference の `--settings` の行・settings の「Lists merge instead of overriding」）。同じ `ops-agent` の `~/.claude/settings.json` の `permissions.allow`・hooks・プラグインの設定も守衛に効く。T-g4 に「守衛の起動で今の担当の設定が何を足すか」を足すか、`--setting-sources` で読む元を絞る（cli-reference の `--setting-sources` の行。空の指定が許されるかは審査役は確かめていない・未確認）。
- L4 §3-4 `:96` の実行の記録の置き場 `/var/lib/ops-guard/runs/` は、守衛の unit に G8 の `ProtectSystem=strict`・`ReadWritePaths=/home/ops-agent`（`docs/handoff/ai-ops-247/server-agent-design.md:122`）を付けると書けない。守衛の unit の `ReadWritePaths=` か `StateDirectory=` に足すと §3-4 に書き、30 日で消す役（timer など）を便 G3 に入れる。
- L5 §3-3 `:83` の「段階4 設計 C1-2 を使う」は、C1-2 が実行係が case-api から札で読む予備の窓（`docs/handoff/ai-ops-247/stage4-design.md:88`・`:93`）なので、守衛の鍵で通す口とは呼ぶ者と鍵が違う。「C1-2 と同じ中身を返す、守衛の鍵の新しい口」と書く。
- L6 手が空いた時だけ受け取る形では、1 件で中継が前半 10 分＋待ち 10 分＋後半 10 分の最大約 30 分ふさがる（`:55`・`:58`）。その間に来た件は KG8 の 5 分（`:180`）を超える。T-g2 に「重なった件の着手までの時間」を足し、KG8 の中央値の 10 件に重なった件が入るときの扱いを書く。
- L7 「件を受け取る」の (b) の後に (c) の上限を見る順（`:80`）だと、渡す件が無いときは上限でも `none` が返る。KG5 の 21 回目の試験は渡す件がある状態で行う、と KG5 に書く。

## 6. 受入条件が○×で判定できるか（見る点 4）

- KG1〜KG4・KG6・KG7・KG9: ○×で判定できる。
- KG5: 書いてある項目は判定できる。ただし O2・O4（R1）と前半の終わり方（R3）を試さないので、足すまで作り違いを拾えない。
- KG8: 判定できる。重なった件の扱い（L6）を書くと結果がぶれない。
- K1〜K6: 判定できる。K4 は守衛の実行の記録（`:96`）で見られる。置き場が書ける形（L4）が前提。

## 7. 外の資料（審査役が 2026-11-29 に読めたか）

- `--settings`: 読めた。code.claude.com/docs/en/cli-reference の `--settings` の行は「Path to a settings JSON file or an inline JSON string」「override the same keys in your settings.json files for this session, but most lists merge」。code.claude.com/docs/en/settings の「Settings precedence」は managed・command line・project local・shared project・user の順で、command line は「for that session only」。設計 `:94` の「1 回の起動にだけ効き、同じ鍵は設定のファイルの値より優先する」と合う。
- `permissions.blockReadsOutsideWorkingDirectories`: settings の「Exceptions to managed settings precedence」の表に「`true` from any scope」「Requires Claude Code v2.1.257 or later」とあるのを読めた。`--settings` で渡した `true` も効く。`~/.claude/` の中の例外の文（設計 `:42`）は settings-reference の項で、今回は読んでいない（未確認）。
- `--setting-sources`・`--strict-mcp-config`・`--tools`: cli-reference の行を読めた。`--strict-mcp-config` はプラグインの MCP も読まない。`--tools` は MCP に効かない（設計 `:41` と合う）。
- stream-json と `--verbose`: 「stream-json には `--verbose` が必須」と書いた文は今回読んだ範囲に無かった（未確認）。公式の例はどれも 2 つを一緒に付けており、設計も付けている。
- systemd の AF_UNIX・Bun の `unix:`・リポジトリが公開か: 今回は読んでいない（未確認）。T-g1 のままでよい。

## 8. 戻し方

- この文書は審査の結果だけの追加なので、消す PR で戻る。
