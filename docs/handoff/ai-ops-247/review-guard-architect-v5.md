<!-- バッククォート内のパスはリポジトリルートからのフルパスのみ。 -->
# 守衛の設計の審査（architect・第 5 回）

> 同じ会社の AI どうしの審査です（設計: Claude Opus／審査: クラウドの審査役 Claude）。PO の承認の代わりにはなりません。

- 審査した物: origin/release/ai-ops-guard-placement-design 90e16622d の `docs/handoff/ai-ops-247/guard-placement-design.md`（第 5 版・293 行・全文）。以下、行番号だけのものはこのファイル。
- 前回の指摘: origin/release/ai-ops-guard-review4 の `docs/handoff/ai-ops-247/review-guard-architect-v4.md`
- 照らした物: origin/main 5068789c6 の `backend/app/routers/ops.py`・`backend/app/routers/ops_case.py`・`migrations/20261016_100000_create_ops_incident_tables.sql`・`monitoring/scripts/check_alert_rules.py`・`monitoring/prometheus/alert_rules.yml`・`scripts/ops/first_aid.py`・`docs/adr/ADR-1012-ai-ops-247.md`・`docs/ai-agents/ops-incident-agent.md`・`docs/handoff/ai-ops-247/stage4-design.md`・`docs/handoff/ai-ops-247/stage4-requirements.md`・`docs/handoff/ai-ops-247/server-agent-design.md`。設計の根拠の版 8db7ed6a2 から 5068789c6 まで、この 11 ファイルに差は無い（`git diff --stat` が空）。
- 外の資料: 今回は新しく読んでいない。systemd の資料（www.freedesktop.org）は前回どおりこのクラウドの網の許可に無い（未確認のまま・§6）。
- 審査日: 2026-11-29

## 判定: REVISE

1. 前回の R1〜R2・L1〜L4 の 6 件は、§15 の表のとおり本文で全部直っていた（§1）。新しい決まり（`page` → `auto` → `ticket` の順・控えを `/var/lib/ops-relay/playbook/` へ・`ReadOnlyPaths=`・作業の場所・`--restricted`）は、要件 O1〜O4・R4・B3、§3-1・§3-2・§3-4、KG1・KG6・T-g1 と食い違わない（§2）。
2. ただし「どの札も、渡す前に戻った件も渡す」（`:80`）と「まだ渡していない件」に下限が無いことが合わさり、便 G1 を入れた時点で表にある過去の記録（指示書のある種類だけで 2026-10-16〜11-08 に 94 件）が全部「まだ渡していない件」になる。B3 の 1 日 20 回が初日に尽き、§5 の止める条件（`limit_day`）に初日で当たり、新しい `page` の件は過去の `page` の件の後ろに並ぶ（新しい R1）。
3. 平常時の B3 の数え（要件 `:158` の 1 日約 4 件）は、戻った件を渡しても変わらない（§3）。KG5・KG8・T-g1・T-g2 は○×で判定できる（§5）。

## 1. 前回の指摘ごとの○×

| 指摘 | 設計の直した所（§15 `:288-293`） | 結果 | 見た所 |
|---|---|---|---|
| R1 選ぶ順が札を見ない | §3-3 (b)・KG5 | ○ | (b) `:80`「`page` → `auto` → `ticket` の順に、同じ札の中では最初の通知の古い順に 1 件だけ選ぶ（朝 9:00 に前日の `ticket` がたまっていても、`page` の件を先に渡す）」。KG5 `:177`「前日の `ticket` の件と 9:00 以降の `page` の件が両方あるとき `page` が先に渡る」 |
| R2 控えの置き場が守衛の `StateDirectory` の下 | §3-4・§3-5・T-g1 | ○ | §3-5 `:104` 控えは中継の unit の `StateDirectory=ops-relay` の下・守衛の unit に `ReadOnlyPaths=/var/lib/ops-relay/playbook`・「1 つの置き場を 2 つの unit が持たない」。§3-4 `:96` 守衛の `StateDirectory=ops-guard` は実行の記録だけ。作業の場所 `:94` も `/var/lib/ops-relay/playbook/`。T-g1 `:208` に「中継が書け、守衛は読めて書けない」。§7 `:198` は置き場の文字を持たないので食い違いなし |
| L1 根拠の行 | §3-3「O4 の扱い」 | ○ | `:88` に `docs/ai-agents/ops-incident-agent.md:117`。実物 `:117`「この節に無い種類では AI を起こさない」と合う |
| L2 `--restricted` | §3-4 | ○ | `:94` に T-g4 の候補として「loads only managed settings and `--settings`」・v2.1.248 以降・Read と中継の MCP の道具が残るか・`--tools "Read"` と一緒に使えるか |
| L3 戻った件を渡すか | §3-3 (b)・KG5 | ○（ただし新しい R1） | `:80`「どの札も、鳴っている件だけでなく、渡す前に戻った件も渡す」。KG5 `:177`「渡す前に戻った `page` と `ticket` の件も渡る」 |
| L4 ふさがる時間の扱い | T-g2 | ○ | `:209`「受け取る件を 2 つにするか待ちを短くするかを決めずに PO に戻す」 |

## 2. 第 5 版の新しい決まりと要件・本文の照合（見る点 2）

| 新しい決まり | 照らした物 | 結果 |
|---|---|---|
| 渡す順 `page` → `auto` → `ticket`（`:80`） | O3「すぐ AI を起こす」・O4「すぐには起こさない」（`docs/handoff/ai-ops-247/stage4-requirements.md:168-169`）・R4「5 分以内に着手」（`:112`）・KG8（`:180`） | 合う。`ticket` が `page` の前に並ばなくなった。O2（`:167`）は `auto` の条件が前回のまま（`first_aid_result` が `not_recovered` か `escalated`）で合う。O1（`:166`「記録が先」）は渡す元が記録の表なので合う |
| どの札も、渡す前に戻った件も渡す（`:80`） | 記録は `status` が `firing`／`resolved` の 2 つ（`migrations/20261016_100000_create_ops_incident_tables.sql:13`・`:32`）、1 件は fingerprint と startsAt で 1 行（`:4`・`:31`）。受け口は戻った通知でも同じ行を書き換える（`backend/app/routers/ops.py:246-258`） | 平常時は合う（§3）。導入時に下限が無い（R1） |
| 控え `/var/lib/ops-relay/playbook/`・中継の `StateDirectory=ops-relay`（`:104`） | §3-1（１０）の `/var/lib/ops-relay/current`（`:58`）・§3-2 の中継の利用者 `ops-relay`（`:64`） | 合う。`:104` が「途中の件の番号と同じ置き場」と書き、（１０）と同じ場所 |
| 守衛の unit の `ReadOnlyPaths=/var/lib/ops-relay/playbook`（`:104`） | 担当の G8 `ProtectSystem=strict`・`ReadWritePaths=/home/ops-agent`・`InaccessiblePaths=/home/ubuntu /root`（`docs/handoff/ai-ops-247/server-agent-design.md:122`）・§3-4 (a)（`:97`）の `InaccessiblePaths=/home/ops-relay` | 食い違いなし。`/var/lib/ops-relay` の置き場の権限（`ops-agent` が中へ入れるか）は書いていない。T-g1（`:208`）の「守衛は読めて書けない」で○×が付くので R にしない（L1） |
| 守衛の作業の場所 = 控えの置き場（`:94`） | §3-4 (b)「Read は作業の場所（指示書の置き場）の外を読まない」（`:97`）・KG1（`:173`）・K4（`:190`） | 合う。KG1 の 3 つ（ボットの鍵・ログインの鍵・`/home/ops-relay`）はどれも作業の場所の外。作業の場所が読むだけの置き場になったので、`claude -p` がその場所に何も書かずに動くかは T-g4 で見ておくとよい（L2・未確認） |
| `--restricted` を T-g4 の候補に（`:94`） | T-g4（`:211`）・KG2（`:174`） | 合う。候補のまま決めていないので、T-g4 の結果で KG2 の起動の形が決まる |
| KG6（`:178`） | 守衛の unit の網の守りは前回から変わらない | 食い違いなし |

## 3. 戻った件も渡すと B3 の数えが変わるか（見る点 3）

- 要件 B3 の根拠は「記録はログイン失敗を除くと 1 日約 4 件（96 件 / 24 日）」（`docs/handoff/ai-ops-247/stage4-requirements.md:158`）。記録は状態を問わず 1 行（`migrations/20261016_100000_create_ops_incident_tables.sql:4`・`:31`）なので、この 96 件は戻った件も含めた数。戻った後に同じ警報がまた鳴ると startsAt が変わり別の行になるので、鳴り直しも 96 件の中に入っている。
- 第 5 版で渡すのは、この記録のうち指示書のある種類・Discord 発でない・`auto` は直らなかった件（`:80`）。どれも 96 件より少なくする条件で、増やす条件は無い。よって平常時は 1 日約 4 件以下のままで、B3 の 20 回（5 倍）の根拠は変わらない。前回（第 4 版）は鳴っている件に限るかが書いていなかった（前回の L3）ので、むしろ根拠の数え方（全部の記録）に寄った。
- ただし、この数えは「平常時に 1 日分ずつ入る」前提で、導入の時点ですでに表にある記録の扱いが無い（R1）。

## 4. 直さないと作れない・壊れる点

### R1 「まだ渡していない件」に下限が無く、導入の時に過去の記録が全部渡る

- 設計: (b)「まだ渡していない件のうち…」「どの札も、鳴っている件だけでなく、渡す前に戻った件も渡す」（`:80`）。`ticket` は「最初の通知が日本時間の今日 0:00 より前の件だけ」で下限が無い（`:80`）。「渡した時刻」「渡した回数」は便 G1 の migration で列を足す（`:90`・`:159`）ので、足した時点の過去の行は全部「まだ渡していない」。過去の行を除く決まりは本文のどこにも無い（「導入」「既存の行」「過去」で本文を探して、§3-4 `:94`・`:97`・T-g4 `:211`・§9 の見出し `:214` しか出ない）。
- 事実: 指示書のある 12 種だけで、2026-10-16〜2026-11-08 の本番の記録が 94 件ある（`docs/ai-agents/ops-incident-agent.md:118-120` の件数の和。25+20+9+8+6+5+5+4+4+4+3+1）。その後の記録は、この審査では本番を読まないので数えていない（未確認）。
- 壊れ方:
  - B3: 94 件から `auto`（`ContainerUnhealthy` 25 件のうち直った件）と Discord 発を除いても、1 日 20 回を数日続けて使い切る。§5 の止める条件「中継が `limit_day` を Discord に出した」（`:165`）に導入の初日で当たり、中継を止めることになる。
  - O3・R4: 同じ札の中は古い順（`:80`）なので、導入の後に鳴った新しい `page` の件は、過去の `page` の件（例 `ServiceDown` 8 件・`KumaMonitorDown` 9 件。札はどちらも `page`、`monitoring/prometheus/alert_rules.yml:63`・`:173`）が渡り終わるまで待つ。1 件で中継が最大約 30 分ふさがる（`:209`）ので、要件 R4 の「5 分以内に着手」（`docs/handoff/ai-ops-247/stage4-requirements.md:112`）と KG8（`:180`）を外れる。
  - 過去の件は、調べ係が読む窓の中身も今の状態から離れていて、まとめが K1〜K3 の採点（`:187-189`）の材料にならない。
- 直し方: `docs/handoff/ai-ops-247/guard-placement-design.md` の次の 3 か所。
  - §3-3「件を受け取る」(b)（`:80`）に「最初の通知が、守衛を始めた時刻（便 G1 の設定の値として保守 API が持つ。PO が決める）以降の件だけを渡す。それより前の件は渡さない」と下限を足す。下限の持ち方（設定の値・migration で足す列の既定の値など）は設計が選んでよいが、migration で過去の行に値を書く形にするなら、同じ表の migration の決まり「値の書き込みはしない（ADR-155）」（`migrations/20261016_100000_create_ops_incident_tables.sql:2`）との関係を書く。
  - KG5（`:177`）に「始めた時刻より前に最初の通知が来た件は、`page`・`auto`・`ticket` のどれも渡らない」の試験を足す。
  - §5 の便 G1（`:159`）の括弧に「始めた時刻より前の件を除く」を足す。

## 5. 受入条件が○×で判定できるか（見る点 4）

- KG5（`:177`）: ○×で判定できる。札の順（`page` が先）・戻った件・前回までの試験がそろった。R1 の直しで「始めた時刻より前の件は渡らない」を 1 つ足す。
- KG8（`:180`）: ○×で判定できる（5 分以内・10 件の中央値・`auto` は直す係の結果の時刻から・`ticket` は入れない・待った件の数を書く）。札の順が入ったので、`ticket` のために `page` が待つことは無くなった。R1 のままだと導入の直後の 10 件が過去の件の後ろに並び、中央値が外れる。
- T-g1（`:208`）: ○×で判定できる。つなぎ口に届くか・`IPAddressDeny=` が AF_UNIX に効かないか・Bun の `unix:`・中継が控えを書けるか・守衛が読めて書けないか、の 5 つはどれも○×。
- T-g2（`:209`）: 試しの項目なので測る項目が主。「3 回測る」「KG8 の 5 分に入るか」「（１０）の 10 分に入るか」「外れるときは決めずに PO に戻す」は○×で言える。
- KG1〜KG4・KG6・KG7・KG9・K1〜K6: 前回から変わらず判定できる。

## 6. 軽い指摘

- L1 §3-5（`:104`）に、`/var/lib/ops-relay` と `playbook/` の権限（`ops-agent` が中へ入って読めるか）と、同じ置き場の `/var/lib/ops-relay/current`（`:58`）を守衛から見せるかを 1 行書く。`StateDirectory=` が作る置き場の既定の権限は、審査役は systemd の資料を読めず確かめていない（未確認）。T-g1 で○×が付くので R にはしない。
- L2 T-g4（`:211`）に「作業の場所が読むだけの置き場（`ReadOnlyPaths=`）でも、`claude -p` が作業の場所に何も書かずに最後まで動く」を足す。動かないときにどこへ書こうとしたかを守衛の実行の記録（`:96`）で見る。審査役は試していない（未確認）。
- L3 全停止（`halted`）や上限で長く止まった後に外すと、たまった件が古い順に 1 件ずつ渡る。R1 の下限とは別に、止まっていた間の件をどう扱うか（そのまま全部渡す・PO が決める）を §3-3 に 1 行書くと、外した直後の `limit_day` を止める条件（`:165`）と取り違えない。

## 7. 外の資料

- 今回は読んでいない。systemd.exec（`StateDirectory=` の既定の権限・`ReadOnlyPaths=`）は www.freedesktop.org がこのクラウドの網の許可に無く、前回から未確認のまま（L1）。読むには、このクラウドの環境の網の設定で www.freedesktop.org を許す必要がある。

## 8. 戻し方

- この文書は審査の結果だけの追加なので、消す PR で戻る。
