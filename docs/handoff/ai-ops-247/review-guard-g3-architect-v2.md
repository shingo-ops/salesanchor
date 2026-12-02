# 設計審査 守衛 便 G3 カード 第 2 版（architect・v2）

- 審査した物: `origin/release/ai-ops-guard-g3-card` 25666e99e の `docs/handoff/ai-ops-247/card-guard-g3.md`（全文 250 行）。以下、カードの行は `card-guard-g3.md:<行>` を `:<行>` と略す
- 前回の審査: 同じ枝の `docs/handoff/ai-ops-247/review-guard-g3-architect-v1.md`（REVISE・R1〜R4・L1〜L8）。第 1 版との差分は `git diff 47d7759ae 25666e99e` で読んだ
- 照らした物: `docs/handoff/ai-ops-247/guard-placement-design.md`（同じ枝の版）・`card-guard-g2.md`・`monitoring/prod2/ops-relay/`（ops_relay.py・test_ops_relay.py・ops-relay.service・install.sh）・`trial-install/01-prepare.sh`・`trial-install/04-check-and-start.sh`・`backend/app/routers/ops_guard.py`・PR 5897 の issue コメント（gh api で読んだ）
- `g2-install-and-verify.sh` は、リポジトリの全枝に無い（`git ls-files`・`git log --all -- '*g2-install-and-verify*'` とも 0 件）。PR 5897 の 2026-12-02T02:13:33Z のコメントに、prod2 の `/home/ubuntu/ops-relay-src-77ce2da/g2-install-and-verify.sh` として名前だけが出る。中身は読めなかった（未確認）
- 審査役: 同じ会社の AI どうしの審査（Claude・architect の役）。カードを書いた Opus とは別の会話だが、独立した人の審査ではない
- 日付: 2026-12-02

## 判定: REVISE

1. v1 の R1〜R4 と L1〜L8 は、全部カードに入り、実物の行番号とも合う（下の表）。第 1 版で ○ だった F・D・G3・V も崩れていない。
2. ただし R2 の直し（控えが無いときは終わらず待つ）は「控えの置き場」の道だけを閉じた。中継のつなぎ口に届かないとき・`done` が失敗したときの起こし役の動きはカードに無く、`Restart=on-failure`＋`StartLimitBurst=5` の下で v1 R2 と同じ「守衛が恒久に止まる」道が残る（R1）。
3. R1 は 1 段落の書き足しと試験 1 行で直る。ほかは軽い指摘（L1〜L7）だけ。

## 見る点ごとの判定

| # | 見る点 | 判定 | 要旨 |
|---|---|---|---|
| (1)-R1 | ほかの method は 404・HEAD は本文なし・G3-10・F17 | ○ | :146・:205・:34 が v1 R1 のとおり。実物 `monitoring/prod2/ops-relay/ops_relay.py:555`・`:492-501`・`:519-553`、`card-guard-g2.md:73`、`test_ops_relay.py:649-650` と合う。軽い指摘 L3 |
| (1)-R2 | 控えが無いとき終わらず 30 秒ごと・段の直前は done 126・:136 の理由・G3-6・StartLimit | △（控えの道は ○・中継に届かない道が ×） | :83・:86・:136・:201 は v1 R2 のとおり。控えの道は終わらないので StartLimit にかからない。中継に届かない道は書かれておらず、かかり得る → R1 |
| (1)-R3 | probe.conf の Restart=no・--probe は 0 で終わる・最大 300 秒・後片付け・journal の probe 行・g3-install-and-verify.sh | ○ | :209・:212・:62 が v1 R3 のとおり。軽い指摘 L4・L5 |
| (1)-R4 | G3-9 と維持の比べる相手・IPAddressDeny の広げ方 | ○ | :204・:246 が `trial-install/01-prepare.sh:124-139`（:131 が名前の `IPAddressDeny`・:137 が `InaccessiblePaths` 3 つ）と `04-check-and-start.sh:31-33` に合う。カードの数字の 11 個（:135）は `04-check-and-start.sh:33` の 11 個と同じ。軽い指摘 L6 |
| (2) | L1〜L8 の入れ方 | ○ | 下の表。L6 の 1 行は設計に入ったが、その下の行番号が 1 つずれた → L1 |
| (3) | 直しで新しい食い違い・穴 | × | R1（中継に届かないときの動き）。L1（設計の行番号のずれ） |
| (4) | 実装役が迷わず作れるか | × | R1 は実装役が自分で決めるしかなく、決め方しだいで守衛が恒久に止まる。L5（G2 の install.sh の置き場）も迷いどころ |

## (1) v1 の R の入り方

| v1 の R | カードの場所 | 判定 | 照らした実物 |
|---|---|---|---|
| R1 method | :146（R4 の行）・:205（G3-10）・:34（F17） | ○ | 今は 7 つの method が全部 `_dispatch` に回る（`ops_relay.py:555`）。HEAD も 404 の道で本文を書く（`:553`→`:492-501`）。G2 の約束「ほかの method は 404」（`card-guard-g2.md:73`）と試験 `PUT`・`DELETE` → 404（`test_ops_relay.py:649-650`）を保つ書き方になった |
| R2 控えが無いとき | :83・:86・:136・:201 | ○（控えの道） | `GET /job` を呼ばなければ `waker_at` が更新されず（`ops_relay.py:386-391`）、中継は `no_waker` で件を受け取らない（`:305-310`）。閉じる側に倒れる。中継が控えを作るのは指示書を取り込めたときだけ（`:264-268`）で、取り込みは起動の最初に 1 回（`:245`）。待つ形で足りる |
| R3 probe | :209・:212・:62 | ○ | `Restart=no` の drop-in・0 で終わる・1 秒ごと最大 300 秒・超えたら stop して ×・probe.conf を消して `daemon-reload`・`reset-failed`・`journalctl -u ops-guard --since … -o cat` から `probe ` の行・`g3-install-and-verify.sh` を §2-1 の表へ。全部入っている |
| R4 比べ方 | :204・:246 | ○ | 比べる相手・同じ値の 9 つ・名前→数字の広げ方・`InaccessiblePaths` の包含。v1 R4 の文のとおり |

## (2) v1 の L の入り方

| v1 の L | カードの場所 | 判定 | メモ |
|---|---|---|---|
| L1 CI の paths に ops-relay | :65 | ○ | |
| L2 cgroup.procs の残り | :97・:100（`leftover=`） | ○ | 道は `/proc/self/cgroup` から引く・自分以外を SIGKILL・数だけ journal。`cgroup.procs` は処理（TGID）の一覧で、起こし役の中の糸は自分の 1 つに数えられるので、糸を使っても誤って自分を殺さない |
| L3 memory.current の最大 | :99・:100（`mem_max_mb=`） | ○ | V3⑤（:209）は `memory.peak` のまま。probe は unit が起きた直後の 1 回なので、v1 L3 のとおりこれで足りる |
| L4 `-` の理由 | :136 | ○ | |
| L5 required・minLength・flush | :74・:75 | ○ | `detail` は辞書なので `minLength` は文字の引数だけ、と書けている。保守 API の `detail` 必須は `backend/app/routers/ops_guard.py:154` と合う |
| L6 設計に 1 行 | `guard-placement-design.md:95`（同じ枝） | ○（中身）／ずれあり | 中身は D3・D4・D6 と合う。ただし挿入で :96 以降が 1 行ずれた → L1 |
| L7 KG1 の対 | :209 ① | ○ | |
| L8 R2 の Discord | :144 | ○ | 「出さない」と決め、理由も書いた |

## (3) 第 1 版で ○ だった物が崩れていないか

- F1〜F18: 中継・試し・保守 API のファイルは、この枝で変わっていない（`git diff --stat origin/main...origin/release/ai-ops-guard-g3-card` は docs 4 つだけ）。F17 は直して実物と合う。F10 の範囲だけ 1 行ずれている → L7。
- D1〜D7: 文は第 1 版から変わっていない。D5（540 秒）は R2 の直しで変わらない（段の間は今までどおり 20 秒ごとに `GET /job`・:95）。
- G3-1〜G3-11・V1〜V6: G3-6・G3-9・G3-10・V3・V6 だけが変わり、どれも v1 の直し方のとおり。ほかは同じ文。

## R（直さないと作れない・壊れる・守りが弱まる）

### R1 `card-guard-g3.md` §2-3（２）（３）（:85・:95・:98）と §2-5 :136・§5 G3-6（:201）: 中継のつなぎ口に届かないとき・`done` が失敗したときの起こし役の動きを決める

- 事実 1: 中継の unit は `RuntimeDirectory=ops-relay`（`monitoring/prod2/ops-relay/ops-relay.service:23`）で、つなぎ口 `/run/ops-relay/guard.sock`（`ops_relay.py:36`）は中継が止まっている間は無い。鍵が無ければ中継は起動しない（`ops-relay.service:5-6` の `ConditionPathExists`）。中継自身も `Restart=on-failure`・`StartLimitBurst=5`（`ops-relay.service:10-11`・`:18-19`）で、落ち続けると止まったままになる。
- 事実 2: PO の作業（５）は `enable --now ops-relay ops-guard` を同時に流す（:188）。守衛の unit は `After=ops-relay.service`（:129）だけで、中継は `Type=` を書かず simple なので、つなぎ口ができる前に起こし役が `GET /job` を呼び得る。
- 事実 3: カードの起こし役は `GET /job` の 200 と 204 の扱いだけを書き（:85）、つながらない（`FileNotFoundError`・`ConnectionRefusedError`・待ち切れ）・5xx・200 の本文が JSON でない ときと、`POST /job/<id>/done` が失敗・409 のとき（:98）の扱いが無い。段の間の 20 秒ごとの `GET /job`（:95）も同じ。
- 事実 4: 守衛の unit は `Restart=on-failure`・`RestartSec=30`・`StartLimitIntervalSec=600`・`StartLimitBurst=5`（:129・:132）。:136 は「起動の上限にはかからない」と書くが、根拠は控えの道だけ。
- 起きる場面: 実装役が「つながらなければ例外で終わる」と作ると、中継が 2 分半より長く止まっている間（鍵が無い・中継が起動の上限で止まった・中継を入れ直した）に起こし役が 6 回目で起こされなくなり、中継が戻っても守衛は手で起こし直すまで動かない。中継は `no_waker` を 1 回 Discord に出すだけ（`ops_relay.py:226-228`・`:309`）。これは v1 R2 と同じ形の穴で、カードには防ぐ文が無い。段の途中の 20 秒ごとの `GET /job` で例外が出ると、claude の子が止められずに残る作りにもなり得る。
- 直し方（文の足し方）:
  - :85 の後に 1 項を足す:「`GET /job` がつながらない・待ち切れ・2xx でも 204 でも 200 でもない・200 の本文が JSON の辞書でない、のどれかなら、標準エラーに例外の種類の名か状態コードだけを 1 行書き（同じ理由が続く間は 1 回だけ）、10 秒後に呼び直す。終わらない」。
  - :95 に足す:「段の間の `GET /job` が失敗しても段は止めない（止める秒は D5 のまま）。記録だけ」。
  - :98 に足す:「`done` がつながらない・2xx 以外（409 を含む）のときは、標準エラーに状態コードか例外の種類の名だけを書き、呼び直さずに次へ進む（中継は 600 秒で自分で段を切る `ops_relay.py:300-303` ので閉じる側に倒れる）。`mcp/<job_id>.json` は必ず消す」。
  - :136 の理由の最後を「控えが無いときも、中継に届かないときも、起こし役は終わらずに確かめ直すので、起動の上限（`StartLimitBurst`）にはかからない。起こし役が終わるのは自分の誤り（例外）のときだけ」に替える。
  - G3-6（:201）の後に 1 行足す（新しい基準 G3-12 でもよい）:「試験: 偽の中継のソケットが無い間、起こし役は終わらず、journal の同じ理由の行は 1 回だけ。ソケットを作ると受け取りが始まる。段の間に偽の中継を止めても、偽の claude は止める秒まで動き、終わった後 `done` の失敗を記録して次へ進み、`mcp/<job_id>.json` が消える」。

## L（軽い指摘。直すと良い）

- L1 設計の行番号のずれ: L6 の 1 行を `guard-placement-design.md:95` に入れたため、同じ枝の設計では §3-4 が :92-100・§3-5 が :102-106・§5 が :156-167・§6-1 が :171-183・§7 が :198-203・§8 が :206-213 になった。カード :5 は前の番号（§3-4 :92-99・§3-5 :101-105・§5 :155-166・§6-1 :170-182・§7 :197-202・§8 :205-212）のまま、:214 の「設計 §5 :166」も今は :167。直す。
- L2 `g3-install-and-verify.sh`（:62）の「便 G2 の `g2-install-and-verify.sh` と同じ形」は、手本がリポジトリに無い（上の断り）。実装役は手本を読めないので、「同じ形」を外し、中身（順に流す 3 つ・各段の終わりのコードを記録に書く・1 つ × でも残りを流すか止まるか・記録の置き場）をカードに書き切る。
- L3 R4 の新しい関数（:146）: 相手の uid が違うときは 403（`_dispatch` と同じ `ops_relay.py:522-524`）で、uid が合うときだけ 404、と書く。HEAD の返事の `Content-Length` を 0 にするのか、本文を書かないだけで長さは本来の値にするのかも決め、G3-10（:205）の「本文の長さ 0」を「読めた本文が 0 バイト」か「`Content-Length: 0`」のどちらかに揃える。
- L4 V3（:209）に 1 つ足す: probe の中で `os.statvfs("/var/lib").f_flag & os.ST_RDONLY` が 0 でないことを `probe ⑥` として書く。prod2 では中継が一度も動いておらず（F12・PR 5897 の V2 は条件で起動しなかった）控えの置き場が無いので、:83・:86 の判定が本物の守りの下で「読むだけ」と出るかを、置く前に見る手が今のカードには無い。`/var/lib` は `ProtectSystem=strict` で読むだけになる同じ mount の上にあり、`StateDirectory` の `/var/lib/ops-guard` とは別の場所なので確かめになる。
- L5 §2-7（:156・:158）: prod2 に写す置き場の中の並びを決める（例 `/home/ubuntu/ops-guard-src-<頭 7 字>/ops-guard/` と `/home/ubuntu/ops-guard-src-<頭 7 字>/ops-relay/`）。便 G2 の `install.sh` は自分のある所の `ops_relay.py` と `ops-relay.service` を写す（`monitoring/prod2/ops-relay/install.sh:16-22`）ので、並びが決まらないと `g3-install-and-verify.sh` が便 G2 の `install.sh` の道を決められない。
- L6 G3-9（:204）の試験は、`01-prepare.sh` を行番号でなく、heredoc の中の `MemoryHigh=` 〜 `NoNewPrivileges=` の行を鍵の名で拾って比べる、と書く（行番号で拾うと `01-prepare.sh` の書き足しで試験が黙って別の行を見る）。
- L7 F10（:27）の範囲 `ops_relay.py:263-268` は、:263 が `raise ValueError("raw status")` で、控えを作る行は :264-268（v1 の照合も :264-268）。直す。

## 照らしたが問題が無かったもの

- R2 の直しのあと、段の直前の 126（:86）は、中継の側で `done` → `_tick_first` の「まとめが無い」の知らせ → 手放し（`ops_relay.py:341-354`）になり、件は人に見える。その後は `no_waker` が出る。閉じる側。
- probe の drop-in を `/run/systemd/system/ops-guard.service.d/` に置く形は、`/etc/systemd/system/ops-guard.service` に重なり、再起動で消える置き場なので、片付け忘れが残りにくい。
- `IPAddressDeny` の 11 個（:135）に保守 API の 49.212.137.46 が入るのは、`ops-agent` の unit（`01-prepare.sh:131`）と同じで、守衛は保守 API に直接つながず中継を通す（`card-guard-g2.md:72-76`）ので正しい。中継の unit（`ops-relay.service:35`）がこれを塞がないのとも食い違わない。

## 次の手順

- Opus がカードを第 3 版に直し（R1。L は任意）、R1 の所だけをもう 1 回審査に出す。R1 が直れば APPROVE の見込み（ほかに止める点は見つからなかった）。
