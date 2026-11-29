<!-- バッククォート内のパスはリポジトリルートからのフルパスのみ。 -->
# 守衛の設計の審査（architect・第 4 回）

> 同じ会社の AI どうしの審査です（設計: Claude Opus／審査: クラウドの審査役 Claude）。PO の承認の代わりにはなりません。

- 審査した物: origin/release/ai-ops-guard-placement-design f19e03e90 の `docs/handoff/ai-ops-247/guard-placement-design.md`（第 4 版・283 行・全文）
- 前回の指摘: origin/release/ai-ops-guard-review3 の `docs/handoff/ai-ops-247/review-guard-architect-v3.md`
- 照らした物: origin/main 5068789c6 の `backend/app/routers/ops.py`・`backend/app/routers/ops_case.py`・`migrations/20261016_100000_create_ops_incident_tables.sql`・`migrations/20261113_200000_add_ops_case_report_kind.sql`・`monitoring/scripts/check_alert_rules.py`・`docs/adr/ADR-1012-ai-ops-247.md`・`docs/ai-agents/ops-incident-agent.md`・`docs/handoff/ai-ops-247/stage4-design.md`・`docs/handoff/ai-ops-247/stage4-requirements.md`・`docs/handoff/ai-ops-247/server-agent-design.md`。札の値を確かめるため `monitoring/prometheus/alert_rules.yml`、直す係の動きを確かめるため `scripts/ops/first_aid.py`・`scripts/ops/first_aid_actions.json` も読んだ。設計の根拠の版 8db7ed6a2 から 5068789c6 まで、照らす物 10 ファイルに差は無い（`git diff --stat` が空）。
- 外の資料: code.claude.com/docs/en/cli-reference を 2026-11-29 に読んだ。systemd の資料（www.freedesktop.org）はこのクラウドの網の許可に無く読めなかった（§6）。
- 審査日: 2026-11-29

## 判定: REVISE

1. 前回の R1〜R3・L1〜L7 の 10 件は、§14 の表のとおり本文で全部直っていた。第 4 版で新しく引いた行番号（札の値・`first_aid_result` の列と CHECK・報告の種類 3 つ・要件 `:158`・`:230`）は origin/main と合う。
2. ただし R1 の直しで「件を受け取る」が札を問わず「最初の通知の古い順」に 1 件を選ぶので、毎朝 9:00 に前日の `ticket` の件が、後から来た `page` の件より先に渡る。1 件で中継が最大約 30 分ふさがるので、`page` は O3「すぐ」・R4「5 分以内に着手」を外れる（新しい R1）。
3. L4 の直しで、守衛の unit の `StateDirectory=ops-guard`（持ち主 `ops-agent`）が作る `/var/lib/ops-guard` の下に、中継（`ops-relay`）が書く指示書の控え `/var/lib/ops-guard/playbook/` が入り、1 つの置き場を 2 つの利用者と 2 つの unit が持つ形になった。中継がそこへ書ける形がどの unit にも書いていない（新しい R2）。

## 1. 前回の指摘ごとの○×

| 指摘 | 設計の直した所（§14） | 結果 | 見た所 |
|---|---|---|---|
| R1 O4 の選び方と書き直し案・KG5 に O2・O4 が無い | §3-3 (b) を札ごとに・§4-2 O4・KG5 | ○（ただし新しい R1） | (b) `docs/handoff/ai-ops-247/guard-placement-design.md:80` の `ticket` の文「今日 0:00 より前の件だけを 9:00 以降」と §4-2 O4 の案 `:137` が同じ言い方。KG5 `:177` に `ticket`・`auto`・`page` の試験。O2 の「直らなかった」を何で知るかは `first_aid_result` と書いた（`:80`） |
| R2 Decision 4 の「1 回起き」 | §4-1 | ○ | `:126`「前半と後半の 2 段で、数えは 1 回」・Consequences `:131` も同じ。§3-3 `:86`・§4-2 R4 `:136` と食い違いなし |
| R3 §3-1（１０）の条件 | §3-1（１０）・KG5 | ○ | `:58` が前半と後半で条件を分けた。KG5 の中継の試験に前半の 2 通り（`:177`） |
| L1 報告の種類 | §2-1 | ○ | `:27`「今の種類は 3 つ」。`backend/app/routers/ops_case.py:193` と合う |
| L2 B3 の根拠 | §3-3「O4 の扱い」 | ○ | `:88`「ログイン失敗を除くと」・2 種を足す時に見直す。要件 `docs/handoff/ai-ops-247/stage4-requirements.md:158`・`:230` と合う |
| L3 一覧が合わさる | §3-4・T-g4 | ○（ただし新しい L2） | `:94`。cli-reference の `--settings` の行「most lists merge」と合う |
| L4 記録の置き場 | §3-4・§5 便 G3 | ×（新しい R2） | `:96` の `StateDirectory=ops-guard` が、§3-5 `:104` の控えの置き場 `/var/lib/ops-guard/playbook/`（持ち主 `ops-relay`）と重なる |
| L5 C1-2 | §3-3 報告を読む | ○ | `:83` |
| L6 重なった件 | KG8・T-g2 | ○（ただし新しい R1） | KG8 `:180`・T-g2 `:209`。待った件の数を書く形は入った。並ぶ順が札を見ないことは R1 |
| L7 上限の試験の順 | KG5 | ○ | `:177`「渡す件がある状態で行う」 |

## 2. 第 4 版で新しく書いた事実の照合（見る点 2）

| 設計の箇所 | 引用 | 実物 | 結果 |
|---|---|---|---|
| §3-3 `:80` | 札の値の正本 `check_alert_rules.py:19` の `page`・`auto`・`ticket` | `monitoring/scripts/check_alert_rules.py:19` `TIERS = {"page", "auto", "ticket"}`。保守 API の一覧の口も同じ正本を指す（`backend/app/routers/ops.py:301`）。札は `labels->>'tier'` に入る（`backend/app/routers/ops.py:312`） | 合う |
| §3-3 `:80` | `first_aid_result` の列 `:24`・CHECK `:35` | `migrations/20261016_100000_create_ops_incident_tables.sql:24`（`first_aid_result TEXT`）・`:35`（`CHECK (first_aid_result IN ('recovered', 'not_recovered', 'escalated'))`） | 合う |
| §2-1 `:27` | 報告の種類 3 つ `ops_case.py:193` | `backend/app/routers/ops_case.py:193` `Literal["investigation", "verification", "effect"] = "investigation"` | 合う |
| §3-3 `:88` | ログイン失敗の 2 種は指示書が無く渡らない（`ops-incident-agent.md:118`） | `docs/ai-agents/ops-incident-agent.md:118` は「今ある種類…（ログイン失敗の 2 種を除く。要件 C4）」。「この節に無い種類では AI を起こさない」は 1 行上の `:117`。§3 の見出しは `:156`〜`:282` の 12 種で、ログイン失敗の節は無い | 中身は合う。根拠の行は `:117` も要る（L1） |
| §3-3 `:88` | 要件 `:158` | `docs/handoff/ai-ops-247/stage4-requirements.md:158`「記録はログイン失敗を除くと 1 日約 4 件（96 件 / 24 日）」 | 合う |
| §3-3 `:88` | 要件 `:230` | `docs/handoff/ai-ops-247/stage4-requirements.md:230` ロードマップ 7「ログイン失敗の 2 種は 8 の後に書く（C4）」 | 合う |

## 3. 札ごとの選び方と要件・書き直し案（見る点 3）

| 要件 | 第 4 版の決まり | 結果 |
|---|---|---|
| O2（要件 `:167`「直らなかったときだけ AI を起こす」） | `auto` は `first_aid_result` が `not_recovered` か `escalated` の件だけ（`:80`） | 合う。直す係は処置の後に `recovered`／`not_recovered` を書き（`scripts/ops/first_aid.py:362`・`:366`）、上限と途中で落ちた処置は `escalated` を書く（`:330`・`:342-343`）。`auto` の札は今 `ContainerUnhealthy` 1 つで、見張りの式の 4 つのサービス（`monitoring/prometheus/alert_rules.yml:339`）と直す係の一覧の 4 つ（`scripts/ops/first_aid_actions.json`）が同じなので、一覧に無くて結果が空のまま残る件は今は出ない。直す係は鳴っている件だけを拾う（`backend/app/routers/ops.py:313-314`）ので、直す前に自然に戻った件は空のまま渡らない。O2 の理由（直る故障で枠を使わない）と合う |
| O3（要件 `:168`「すぐ AI を起こす」） | `page`: すぐ渡す。ただし選ぶ順は札を問わず最初の通知の古い順（`:80`） | 食い違う（R1） |
| O4（要件 `:169`）と §4-2 の案（`:137`） | `ticket` は今日 0:00 より前の件だけを 9:00 以降。今日の件は翌朝（`:80`） | §3-3 と §4-2 の案は同じ言い方で合う。KG5 の 2 つの試験（`:177`）で○×が付く |
| R4 確かめ方「5 分以内に着手」（要件 `:112`） | KG8（`:180`） | `page` が `ticket` の後ろに並ぶ間は外れる（R1） |

- `--setting-sources`: cli-reference の行は「Comma-separated list of setting sources to load (`user`, `project`, `local`)」。設計 `:94` が「読む元を絞れるかを T-g4 で確かめる」と書くのは公式と合う。空の指定が許されるかは公式に書いていない（未確認）。同じ資料の `--restricted` の行は「loads only managed settings and `--settings`」「Requires v2.1.248 or later」で、`~/.claude/settings.json` の一覧・hooks を守衛に効かせない別の道がある（L2）。
- `StateDirectory=`: 担当の設計の unit の決まり G8 は `ProtectSystem=strict`・`ReadWritePaths=/home/ops-agent`（`docs/handoff/ai-ops-247/server-agent-design.md:122`）で、`StateDirectory=` は書いていない。systemd の公式の `StateDirectory=` の節（持ち主の付け方・すでにある置き場の扱い）は網の許可に無く読めなかった（未確認）。R2 は公式の中身に頼らず、設計の文だけで言える重なりとして挙げる。

## 4. 直さないと作れない・壊れる点

### R1 選ぶ順が札を見ないので、朝 9:00 の `ticket` の後ろに `page` が並ぶ

- 設計: (b)「札…ごとの次の条件に合う件を、最初の通知の古い順に 1 件だけ選ぶ」（`docs/handoff/ai-ops-247/guard-placement-design.md:80`）。中継は手が空いた時だけ受け取り、1 件で最大約 30 分ふさがる（`:50`・`:209`）。
- 穴: 9:00 に渡せる `ticket` の件は全部前日以前なので、9:00 以降に来た `page` の件より必ず古い。`ticket` の件が n 件たまっていれば、`page` の件は最大約 30 分×n 待つ。指示書のある 12 種のうち `ticket` は 6 種（例 `HighMemoryUsage` `monitoring/prometheus/alert_rules.yml:25`。回数は `docs/ai-agents/ops-incident-agent.md:119` の 20 件など）、`page` は 5 種（例 `ServiceDown` `:63`）。O3「すぐ AI を起こす」（要件 `:168`）と R4 の「5 分以内に着手」（要件 `:112`）を外れる。KG8 は中央値なので、この外れを拾わないことがある（`:180`）。
- 直し方: `docs/handoff/ai-ops-247/guard-placement-design.md` §3-3 (b) を「渡せる件のうち、`page` → `auto` → `ticket` の順に、同じ札の中では最初の通知の古い順に 1 件」と書く。KG5（`:177`）に「`ticket` の前日の件と 9:00 以降の `page` の件が両方あるとき、`page` が先に渡る」を足す。§4-2 O4 の案（`:137`）に「`page` と `auto` の件があれば先に渡す」を足すかは設計の判断でよい（書かなくても §3-3 で決まる）。

### R2 指示書の控えの置き場が、守衛の `StateDirectory` の下に入る

- 設計: 守衛の unit に `StateDirectory=ops-guard`（`:96`・守衛の unit の利用者は `ops-agent` `:65`）、実行の記録は `/var/lib/ops-guard/runs/`（持ち主 `ops-agent`）。指示書の控えは `/var/lib/ops-guard/playbook/`（持ち主 `ops-relay`・守衛からは読むだけ）で中継が 1 日 1 回書く（`:104`）。
- 穴: `/var/lib/ops-guard` を守衛の unit が `ops-agent` の置き場として作るのに、その下に `ops-relay` の持つ置き場がある。中継の unit がそこへ書ける形（中継の unit の `ReadWritePaths=` などや、親の置き場の持ち主と権限）は設計のどこにも無い（§3-2 `:64`・§5 便 G2 `:160`）。systemd が `StateDirectory=` の置き場の持ち主をどう扱うかは審査役は読めていない（§3 未確認）が、どちらの扱いでも「中継が書けない」か「持ち主が設計の `ops-relay` と違う」になりうる。実装役が unit を書けない。
- 直し方: 置き場を利用者ごとに分ける。例: 控えは中継の unit の `StateDirectory=ops-relay` の下（`/var/lib/ops-relay/playbook/`）に置き、守衛の unit に `ReadOnlyPaths=/var/lib/ops-relay/playbook`（`InaccessiblePaths=/home/ops-relay` はそのまま）。守衛の `StateDirectory=ops-guard` は実行の記録だけに使う。§3-4 `:96`・§3-5 `:104`・§7 `:198` の置き場の書き方を揃え、守衛の作業の場所（`:94`「指示書の置き場」）も新しい場所に直す。T-g1（`:208`）に「中継が控えを書け、守衛が読めて書けない」を足す。

## 5. 軽い指摘

- L1 §3-3 `:88` の根拠 `docs/ai-agents/ops-incident-agent.md:118` に `:117`（「この節に無い種類では AI を起こさない」）を足す。`:118` だけでは「v1 の数え方から除いた」としか読めない。
- L2 §3-4 `:94` の「`--setting-sources` で絞れるか」の代わりに、`--restricted`（cli-reference「loads only managed settings and `--settings`」・v2.1.248 以降）も T-g4 の候補に書く。ただし同じ行が「removes WebFetch and built-in tools that run commands or code」「Confines built-in file tools to the working directories and some of Claude Code's own files」と書くので、Read と中継の MCP の道具が残るか・`--tools "Read"` と一緒に使えるかは T-g4 で確かめる（審査役は試していない・未確認）。
- L3 (b) の `auto` は「`first_aid_result` が出た件」を渡すが、`page` と同じく「鳴っている件だけか、戻った件も渡すか」が `page`・`ticket` を含めて書いていない（`:80`）。前日に鳴って夜のうちに戻った `ticket` の件を 9:00 に渡すかで、B3 の数えと KG5 の試験の作り方が変わる。1 行で決める。
- L4 T-g2（`:209`）は時間を測るだけで、「1 件で約 30 分ふさがる」が KG8 の 5 分と並んだときにどうするか（受け取る件を 2 つにするか、待ちを短くするか）を書いていない。測った後の判断を PO に戻すと 1 行書く。

## 6. 受入条件が○×で判定できるか（見る点 4）

- KG5: ○×で判定できる。`ticket` の 8:59／9:00・今日 10:00、`auto` の空・`recovered`／`not_recovered`・`escalated`、`page` すぐ、上限の試験の順、中継の前半 2 通りがそろった（`:177`）。R1 の直しで札の順の試験を 1 つ足す。
- KG8: ○×で判定できる（5 分以内・10 件の中央値・`auto` は直す係の結果の時刻から・`ticket` は入れない・待った件も入れて数を書く `:180`）。ただし R1 のままだと、中央値が○でも `page` の一部が 5 分を大きく超える。R1 を直すと結果がぶれない。
- T-g2: 試しの項目なので○×ではなく測る項目。「3 回測る」「KG8 の 5 分に入るか」「（１０）の 10 分に入るか」は○×で言える。ふさがる時間の扱いは L4。
- KG1〜KG4・KG6・KG7・KG9・K1〜K6: 前回から変わらず判定できる。T-g1 は R2 の直しで項目を 1 つ足す。

## 7. 外の資料（審査役が 2026-11-29 に読めたか）

- code.claude.com/docs/en/cli-reference: 読めた。`--settings`・`--setting-sources`・`--restricted`・`--bare`・`--disallowedTools` の行（§3・L2）。
- systemd.exec（`StateDirectory=`・`ReadOnlyPaths=`）: www.freedesktop.org がこのクラウドの網の許可に無く読めなかった（未確認）。読むには、このクラウドの環境の網の設定で www.freedesktop.org を許す必要がある。
- systemd の AF_UNIX・Bun の `unix:`: 今回も読んでいない（未確認）。T-g1 のままでよい。

## 8. 戻し方

- この文書は審査の結果だけの追加なので、消す PR で戻る。
