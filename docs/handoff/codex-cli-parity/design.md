<!-- バッククォート内のパスはリポジトリルートからのフルパスのみ（ゲートが実在確認する）。
     このPRに含まれないファイル・リポジトリ外のパスはバッククォートを付けない。 -->
# Phase 3 設計 — Codex CLI をターミナルで Claude Code と同じように使える状態にする

**対象ADR**: 新規 ADR は起こさない（理由: 持ち主札の決まり「他の会話の作業場所には入れない」は変えず、引き継ぎの手順と案内を足すだけのため）。手元の Codex の仕事の範囲の正本は docs/ai-agents/codex-operations.md（ADR-082 は CI の Generator を Codex に切り替える決まりで、手元の CLI は対象外のため根拠に使わない）
**recon**: docs/handoff/codex-cli-parity/recon.md
**日付**: 2026-12-22
**担当**: Planner（Claude Opus）
**状態**: 設計案 第4版・設計審査済み（12/22 第3回の審査で APPROVE。付いた12件の手当ては §4-6 で実装カードの必須事項とした。第4版は §4-7 の1点だけを変えた）。PO は 12/22「最後まで完走」で実装・マージ・反映を委任済み

---

## 1. 目的と、PO から見て変わること

- 目的: ターミナルで `cxsa` を打てば、Codex が作業場所の中で書き換え・コマンド・PR 作成まで止まらずに進む。
- 変わること:
  - 新しいタブで前の作業を開き直しても止まらない（前のタブの札を、確認のうえで今のタブへ移す）。
  - 別の会話が使っている最中の作業場所は、Codex を起動する前に理由を出して止まる。
  - 作業の途中で別の作業場所が要るとき、Codex は書き込まずに「新しいタブで `cxsa 作業名`」と案内して止まる。
  - 作業名なしの `cxsa` は、開く作業場所を見せて確かめてから開く。
  - 設定一式の控えがリポジトリに残り、変更の記録と試験が残る。

## 2. 対象と対象外

- 対象: Codex の設定一式（recon §2-1 の8ファイル）をリポジトリの tools/codex-cli/ に入れ、そこから Mac へ入れ直す仕組み／札の引き継ぎ／止まったときの案内文／`cxsa` の確認。
- Codex に任せてよい仕事の範囲（docs/ai-agents/codex-operations.md の許可・禁止の一覧）は変えない。本設計は「許された仕事の途中で道具が止まらない」ようにするだけ。
- 対象外（触らない）:
  - Claude Code 側の見張り（~/.claude/scripts/ 配下の worktree-access-guard.sh・agent-start-hook.sh・worktree-only-guard.sh 等）。
  - 本番・DB・CI 設定・secrets・`scripts/new-worktree.sh`・`.codex/config.toml`。
  - adapter.py の拒否の条件そのもの（「他の持ち主の作業場所には書けない」「起動場所の外の Sales Anchor には書けない」は残す）。
  - WORKTREE_ACCESS_OVERRIDE 等の強制通過の仕組みを使うこと・足すこと。

## 3. 変更前と変更後

| # | 変更前 | 変更後 |
|---|------|------|
| 1 | 8ファイルは Mac の中だけ | tools/codex-cli/ に控え。tools/codex-cli/install.sh が Mac の ~/.codex へ入れ直す（入れる前に ~/.codex/backups/<日時>/ へ退避） |
| 2 | 新しいタブで開くと札の持ち主違いで止まる（recon §2-3） | `cxsa` が起動前に tools/codex-cli/claim_handover.py を呼ぶ。札の持ち主が今のタブでなく、最後の動きが30分より前なら「前の持ち主・最後の動き」を見せて [y/N] で聞き、y なら札を今のタブへ移す |
| 3 | 使用中かどうかを見ない | 最後の動きが30分以内なら起動せず止める（理由と時刻を表示） |
| 4 | 作業名なしの `cxsa` は前回の場所を黙って開く | 開く場所のブランチ名と最終更新時刻を見せて [Y/n] で確かめる。`cxsa --list` で最近の作業場所を一覧 |
| 5 | 止まった文は英語で次の手が分からない（recon §2-4） | 2種類の拒否文を日本語の案内に変える（下記 §4-3） |
| 6 | 古い札が残る（25件の多く） | claim_handover.py --prune が、フォルダが無い作業場所の札だけを外す（install.sh が呼ぶ。cxsa は呼ばない＝§4-4） |
| 7 | 実装役への指示に「別の作業場所が要るとき」の決まりが無い | salesanchor-sol.md に「別の作業場所が要るときは書き込まず、PO に `cxsa <作業名>` を案内して止まる」を足す |

## 4. 作り方（Generator が迷わない粒度）

### 4-0. 段0：今の中身をそのまま写す（Opus が実施・中身は1文字も変えない）

クラウドは Mac の ~/.codex を読めない。そのため Opus が先に、下表の8ファイルを変えずに tools/codex-cli/ へ写して commit する（コミット文「chore: Codex 設定一式の今の中身をそのまま写す」）。段1以降の差分は、この commit との差で確かめる。

### 4-1. 置き場所と入れ先の対応表（install.sh はこの表だけを使う）

| リポジトリの写し（tools/codex-cli/ 配下） | Mac の入れ先 | 写すときの変換 |
|------|------|------|
| adapter.py | ~/.codex/salesanchor/adapter.py | なし（実行権 755） |
| permit_bridge.py | ~/.codex/salesanchor/permit_bridge.py と ~/salesanchor/.codex/hooks/permit_bridge.py の2か所 | なし（今の2つは同じ中身） |
| pre_tool_use_guard.py | ~/salesanchor/.codex/hooks/pre_tool_use_guard.py | なし |
| hooks.global.json | ~/.codex/hooks.json | `__HOME__` → $HOME |
| hooks.repo.json | ~/salesanchor/.codex/hooks.json | `__HOME__` → $HOME |
| cxsa.zsh | ~/.codex/shell/cxsa.zsh | なし |
| cxastrago.zsh | ~/.codex/shell/cxastrago.zsh | なし |
| salesanchor-sol.md | ~/.codex/prompts/salesanchor-sol.md | なし |
| claim_handover.py（新規） | ~/.codex/salesanchor/claim_handover.py | なし（実行権 755） |

- hooks の2ファイルは、段1で `/Users/tanizawashingo` を `__HOME__` に置き換える（他の文字は変えない）。
- ~/salesanchor は本店の写しで、.codex/hooks.json と .codex/hooks/ は git 管理外（recon §2-1）。install.sh は本店のこの3ファイル以外に触らない。
- tests/（新規・pytest）と README.md（入れ方・戻し方・試し方）を足す。

### 4-2. claim_handover.py

- 呼び方: `python3 claim_handover.py --worktree <絶対パス> --owner <TERM_SESSION_ID>`／`--prune`。
- 作業場所の求め方: `context = adapter.repo_context(Path(--worktree).resolve())` を使う（adapter.py 142–164行）。None なら判定1。続けて `adapter.validate_context_for_mutation(context)`（304–311行）を呼び、`adapter.Denied` が出たら判定1。札の場所は `context.claims_file`、札の worktree_path に書く値は `str(context.root)`（adapter.py 343・370行と同じ形。違うと 362行で拒否される）。
- 札の場所: claims.json は 本店の .claude-pipeline/claims.json（リポジトリ外の実行時ファイル）。鍵は adapter.py `claim_worktree`（332–375行）と同じ `.claims.json.codex.lock`（fcntl.flock 排他）。札はブランチ名が鍵（`claims[<branch>] = {session, worktree_path, claimed_at}`）。書き込みは adapter.py の `atomic_write_json`（314行）を使う（同じフォルダに置き、自分のフォルダを `sys.path` に足して `import adapter`。adapter.py は 789行で `__name__` を見ているので import では動かない）。
- --owner が空（TERM_SESSION_ID の無い端末）→ 終了コード 2「このターミナルではタブを見分けられないため引き継げません」。理由: adapter は TERM_SESSION_ID が無いと `codex:<会話id>` を持ち主にする（adapter.py 102–107行）ため、起動前に持ち主を決められない。
- 最後の動き（どれも読むだけ）＝次の最大値:
  - (a) 札の claimed_at。
  - (b) 作業場所の index の更新時刻（`git -C <wt> rev-parse --git-path index` の場所）。
  - (c) ~/.codex/sessions/ 配下を日付フォルダで絞らずに全部たどり、更新時刻が今から24時間以内の rollout-*.jsonl だけについて、1行目 `session_meta.payload.cwd` が作業場所と同じものの更新時刻（12/21 の記録で cwd が入っていることを確かめた。置き場は会話を始めた日のフォルダなので、日付で絞ると何日も続く会話を見落とす）。
  - (e) 作業場所で変更中・新規のファイル（`git -C <wt> ls-files -m -o --exclude-standard -z`）の更新時刻の最大値（apply_patch の書き換えは index を更新しないため (b) だけでは足りない）。
  - (d) ~/.claude/projects/<作業場所の絶対パスの / と . を - にした名前>/ 配下の *.jsonl の更新時刻（Claude Code がその場所で動けば更新される）。フォルダが無ければ飛ばす。
- 判定（上から最初に当てはまったもの）:
  1. repo_context が None、または validate_context_for_mutation が Denied（本店・main/develop/master・登録外・.worktree-id 不一致など）→ 終了コード 2「この場所は開けません」＋ Denied の文。
  2. 札が無い、または持ち主が今のタブ → 終了コード 0（何もしない。札付けは今まで通り adapter が行う）。
  3. 最後の動きが今から30分以内 → 終了コード 3「別の会話が <月/日 時:分> に使っています。そのタブで続けるか、30分たってから開き直してください」。
  4. 30分より前 → 鍵を放してから /dev/tty に「前の持ち主: <先頭8字>／最後の動き: <月/日 時:分>。このタブに引き継ぎますか [y/N]」を出し、/dev/tty から1行読む。待つ間は鍵を持たない（他の会話を止めないため）。y／Y 以外・/dev/tty が開けない・60秒答えが無い → 終了コード 4（札は変えない）。
  5. y → もう一度鍵を取り、claims.json を読み直す。次の3つがすべて聞く前と同じときだけ書き換える: 札の持ち主・札の claimed_at・最後の動きが30分より前。1つでも違えば書き換えず、終了コード 3「答えを待つ間に別の会話が動きました。開き直してください」。同じなら札を {session: 今のタブ, worktree_path: str(context.root), claimed_at: 今(UTC ISO), handover_from: 前の持ち主} にする。鍵を持ったまま読み直し、持ち主が今のタブであることを確かめる（違えば終了コード 3）。~/.codex/salesanchor/guard-events.jsonl に `{"ts":…,"code":"CW06","event":"handover","branch":…,"from":<先頭8字>,"to":<先頭8字>}` を1行足す。終了コード 0。
- 2つのタブが同時に y と答えた場合: 5 の読み直しで、後から鍵を取った方は「札の持ち主・claimed_at が聞く前と違う」になり、書き換えない。同じ作業場所に2つの持ち主ができる道は無い。
- Claude 側は札を鍵なしで書く（recon §2-3）。ただし他人の札は上書きしない（agent-start-hook.sh 70–94行）。移した札を Claude 側が奪うことは無い。
- --prune: 鍵を取り、worktree_path のフォルダが無い札だけを外す（main/develop の札は触らない）。外した件数とブランチ名を表示し、guard-events.jsonl に CW07 を1行。フォルダがある札は1件も触らない。

### 4-3. adapter.py の差分（拒否の条件は変えず、文だけ）

- 「is owned by another session」の文を次に変える: 「この作業場所（<branch>）は別のタブの会話が持っています。続けるには、新しいタブで `cxsa --worktree <path>` を打って引き継いでください。」
- 「Patch targets Sales Anchor from another cwd」（adapter.py 723行・起動場所が Sales Anchor の外）の文を次に変える: 「この会話は <cwd> で始まっているため、<対象の作業場所> は書き換えられません。新しいタブで `cxsa <作業名>`（作成済みなら `cxsa --worktree <path>`）を打ってください。」
- 「Patch path escapes the active worktree」（511行）と「Patch path resolves outside the active worktree」（513行）（起動場所が別の Sales Anchor 作業場所）の文を次に変える: 「この会話は <context.root> の作業場所で動いているため、<raw_path> は書き換えられません。別の作業場所なら新しいタブで `cxsa <作業名>`（作成済みなら `cxsa --worktree <path>`）を打ってください。」
- 変えるのは上の4か所の文だけ。条件式・呼び出し順・他の Denied の文は1文字も変えない。

### 4-4. cxsa.zsh の差分

- 既存の作業場所を開く道（作業名なし・--worktree・作成済みの作業名）では、cxastrago を呼ぶ前に claim_handover.py を呼ぶ。終了コード 0 以外なら Codex を起動しない。
- 作業名なし: 開く前に「前回の作業: <branch>（最終更新 <月/日 時:分>）。開きますか [Y/n]」。n なら止まり `cxsa --list` を案内。
- `--list`: ~/worktrees/salesanchor 配下で .worktree-id がある作業場所を最終更新の新しい順に10件表示（ブランチ名・時刻・札の持ち主が今のタブか）。
- 新しい作業名の道（new-worktree.sh で作る）は今まで通り。

### 4-5. install.sh

- 入れ先は §4-1 の表だけ。表に無い場所には書かない。
- `--check`: 表の各行について、変換後の中身と入れ先を比べる。違う行の名前と差分の行数だけを出し、何も書かない。あわせて、入れ先に `__HOME__` の文字が残っていれば違いとして数える。違いが0件なら終了コード 0、1件以上なら 1。
- 引数なし:
  0. 流す前の確かめ: `git fetch origin main` の後、`git diff --quiet origin/main -- tools/codex-cli/` が成功しなければ（＝手元の写しが本番の元と違えば）何も入れずに止まる。審査前の中身を入れないため。
  1. （第4版で変更・§4-7）install.sh は試験を流さない。試験はクラウドで、入れる commit と同じ中身に対して流し、通った記録を PR に残す。手順0の「origin/main と同じ」の確かめで、試験に通った中身だけが入る。
  2. 表の入れ先の今のファイルを ~/.codex/backups/codex-cli-<YYYYMMDD-HHMMSS>/ に、入れ先の絶対パスを保ったまま、権限と時刻を保って写す（Python の shutil.copy2）。入れ先が無いもの（claim_handover.py）は absent.txt に書く。流した元の commit（`git rev-parse origin/main`）を source-commit.txt に書く。
  3. 表のとおり入れる。変換は Python の文字列置き換え（`str.replace("__HOME__", str(Path.home()))`）で行い、sed は使わない。各ファイルは入れ先と同じフォルダに一時ファイルを作って書き、権限（表で 755 と決めた物は 755。それ以外は、入れ先が既にあればその今の権限、無ければリポジトリ側の権限。§4-7 の2）を付けてから os.replace で置き換える。
  4. `claim_handover.py --prune` と `--check` を流し、差分0件を表示する。
- `--restore <フォルダ名>`: その退避の中身を元の場所へ権限と時刻を保って戻し（shutil.copy2）、absent.txt にあるものは消す。戻した件数を表示する。
- 退避フォルダは消さない。
- ~/.zshrc は触らない（今の読み込み行 147–148行がそのまま使える）。
- 流す人: マージの後に Opus が1回流す（PO 12/22「最後まで完走」の委任。退避があるので --restore で戻せる）。流す場所は本設計の作業場所で、手順0の確かめが通ったときだけ入る。
- zsh の2ファイル（cxsa.zsh 5–7行・cxastrago.zsh の /Users/tanizawashingo 直書き）は `__HOME__` にしない。理由: 入れ先は PO の Mac 1台だけで、今の行がそのまま動いている。変える行を増やさないため。

### 4-6. 第3版の審査（12/22・APPROVE）で付いた12件の手当て（実装カードの必須事項）

審査の記録: クラウドのセッション cse_01HHUUpRt4V6bP7CLkTchymD（指摘12件＝直したほうがよい3・小さい9、判定 APPROVE）。Opus が Mac で確かめた事実は【事実】と書く。

1. claim_handover.py に試験用の入口を設ける: `--tty-path <path>`（既定 /dev/tty）と `--answer-timeout <秒>`（既定60）。K1・K5 の試験はこれで y／N／端末なしを再現する。
2. `--owner` の値と、フック実行時に adapter が見る TERM_SESSION_ID が同じかは【未確認】。K1 の実機確認で、引き継ぎ後に Codex が1回書き換えたあと claims.json の札の session が `--owner` と同じかを Opus が読む。違えば止めて報告する（推測で直さない）。【事実】今の Mac のターミナルの TERM_SESSION_ID は UUID の形（8-4-4-4-12）。
3. §4-3 の 511・513行の文は、`target_salesanchor_context(target)` が None（書き先が Sales Anchor の外）のときは「この会話の作業場所の外（<raw_path>）は書き換えられません。」だけにし、`cxsa` を案内しない。K4 に外の場所の試験を1件足す。条件式は変えない。
4. 作業名の道: `~/worktrees/salesanchor/release-<作業名>/.worktree-id` があれば new-worktree.sh を呼ばず、既存の作業場所を開く道（claim_handover を呼ぶ）へ進む。無ければ今まで通り new-worktree.sh。
5. cxsa.zsh の last-worktree の書き込みは、claim_handover が終了コード 0 を返した後にだけ行う（今は 96–101行で先に書いている）。
6. install.sh 手順0 は2条件にする: `git status --porcelain -- tools/codex-cli/` が空、かつ `git diff --quiet origin/main -- tools/codex-cli/` が成功。
7. （第4版で取り消し・§4-7）install.sh は pytest を呼ばないため、この項は不要になった。
8. 試験を1件足す: cxastrago.zsh を zsh で読み込んだ後の cxastrago の定義が、76行以降の管理ブロック側（`-C` 付き）であることを `functions cxastrago` の出力で確かめる。cxastrago.zsh の中身は変えない。
9. §4-2 判定2 を分ける: 札の持ち主が今のタブで worktree_path が `str(context.root)` と同じ → 終了コード 0。持ち主が今のタブで worktree_path が違う → 終了コード 2「札に書かれた場所が違います: <札の場所>」。試験を1件足す。
10. §3 の表3 と K3 の「30分以内なら止める」は、「札の持ち主が別のタブで、最後の動きが30分以内なら止める」の意味で読む（§4-2 の判定順が正）。
11. 表示の「先頭8字」は、値に「:」があれば「:」の後ろの先頭8字、無ければ先頭8字。723行の文の <作業名> は、対象の作業場所のブランチが release/ で始まれば release/ を外した値。それ以外のブランチなら `cxsa --worktree <path>` だけを案内する。
12. 試験の作り: 一時フォルダに git init、origin の URL を https://github.com/shingo-ops/salesanchor.git に設定、`git worktree add` で release/ の作業場所を作り、.worktree-id を置く。HOME も一時フォルダにする。ネットと本物の HOME・本物の claims.json には触らない。

### 4-7. 第4版の変更（12/22）：install.sh から試験を外す

- 【事実】12/22、Opus が Mac で `python3 -m pytest -q tools/codex-cli/tests` を流すと、見張り mac-test-guard に止められた（決まり: docs/handoff/mac-test-guard/design.md §3 の表で `python3 -m pytest` は止める形。PO 決定 2026-11-02「Mac で試験を回さない」）。
- 第3版の install.sh 手順1は、Mac で同じ命令を流す作りだった。台本の中で流すと見張りの目を通らないが、止められた命令を別の形で流すことになるため、採らない。
- 変更: install.sh は試験を流さない（§4-5 手順1）。代わりに、試験はクラウドの担当が、PR の先頭の commit と同じ中身で流す。通った件数と commit を PR 本文に書く。手順0（origin/main と同じ中身でなければ止まる）があるので、Mac に入るのは試験に通った中身だけになる。
- 受け入れ基準の K1・K3〜K6 の「pytest」は、クラウドで流した結果で判定する。
- 2（12/22 マージ前審査の指摘で足す）: 第3版の「元の権限」は、入れ先の今の権限の意味とする。【事実】Mac の ~/.codex/salesanchor/permit_bridge.py は今 600（持ち主だけ読める）で、リポジトリでは 644。リポジトリ側の権限で入れると、他の利用者も読める形に広がるため。試験: 入れ先に 600 のファイルがある一時 HOME へ入れ、600 のままであることを確かめる。
- 審査: この変更は §4-5 手順1の関所を「Mac で流す」から「クラウドで流し記録を PR に残す」へ置き換えるだけで、守る中身（試験に通らない中身を入れない）は変えない。

## 5. 外部・過去事例の参照と我々への応用

- 該当なし：Mac 1台・PO 1人のための手元の起動手順の直しで、比べられる外部の数値事例が無い。直接の根拠は recon §2 の自社の記録（止まった会話 7件＋11件）を使う。
- 過去事例: release/codex-development-parity（9/25）は成果物なしで止まった（recon §1）。今回は控えをリポジトリに入れ、試験で確かめてから入れる形にして、同じ止まり方を避ける。

## 6. 受け入れ基準

| 基準 | 検証方法 |
|------|---------|
| K1 札の持ち主が別のタブ・最後の動きが30分より前の作業場所を、新しいタブの `cxsa --worktree` で y と答えて開くと、Codex の書き換えと git commit が止まらない | pytest（tools/codex-cli/tests の引き継ぎ試験。引き継ぎの後に、前の持ち主の値で adapter.claim_worktree を呼ぶと Denied、新しい持ち主の値では通ることも確かめる）＋ PO が実機で1回 |
| K2 `cxsa <新しい作業名>` で開き、ファイル1つの書き換え→commit→push→`gh pr create --draft` が止まらない | PO が実機で1回（試し用の作業名で作り、PR は閉じる） |
| K3 最後の動きが30分以内の作業場所は、Codex を起動する前に止まり、時刻を表示する | pytest |
| K4 作業場所Aで起動した Codex が作業場所Bを書き換えようとすると止まり、文に `cxsa` が入っている（A が Sales Anchor の外の場合＝723行、A が別の Sales Anchor 作業場所の場合＝511行の両方） | pytest（adapter の拒否文の試験・2通り） |
| K5 N と答える・端末が無いときは札が1文字も変わらない | pytest（前後の claims.json のバイト一致） |
| K6 --prune はフォルダの無い札だけを外し、フォルダのある札は変えない | pytest |
| K7 install.sh を流した後、`install.sh --check` の差分が0件で、退避フォルダと source-commit.txt ができている | Opus が流した出力（ファイルに保存して PR にコメント） |
| K8 入れた翌日から7日の Codex 会話のうち、持ち主違い・起動場所違いで止まった会話（新しい日本語の文が出た会話）が9件以下（変更前は7日で18件、その半分）。あわせて古い英語の文が0件（入れ直しが効いている確かめ）。Claude 側の見張り（worktree-access-guard.sh）が Codex の Bash で出した拒否も同じく数える | 7日後に Opus が ~/.codex/sessions の該当日の記録で数える。数える Claude 側の文は、数える日に worktree-access-guard.sh の拒否文を読んで決め、使った文を報告に書く |

- 試験の流し場所: CI には乗せない（CI 設定は対象外）。代わりに、実装したクラウドの Sonnet が流して結果を PR に書く。Mac では流さない（§4-7・PO 決定 2026-11-02）。

## 7. 技術 How・KPI

- KPI: Codex の「作業場所に入れず止まった会話」— 変更前 12/15〜12/21 で 18件（7件＋11件・重なりあり）→ 7日間で、古い英語の文（案内なし）の止まり 0件、かつ止まった会話の合計 9件以下（K8 と同じ数）。
- 技術選択: 使用中かどうかは「最後の動きの時刻」で決める（理由: recon §2-5 のとおり、Codex は共通の常駐役で動き、プロセスから作業場所を見分けられない）。
- 引き継ぎは PO がターミナルで y を打ったときだけ（理由: Claude 側の見張りの「しんごさんに確認してください」と同じく、人が確かめてから移す）。

## 8. 弊害・トレードオフ

- 30分の線引きで、考え中の会話（30分以上何もしない）の札を移せてしまう → 対策: y の前に前の持ち主と最後の動きを必ず表示。移した記録を guard-events.jsonl に残す。前のタブで続けようとすると、そちらが止まって案内が出るので、同時に書き込むことは起きない。
- Claude 側は札を鍵なしで書く（recon §2-3）ため、同じ瞬間に Claude が札を付けると片方が負ける → 対策: 引き継ぎ後に読み直して確かめ、違えば止める。起きる頻度は低い（同じ作業場所を同時に開く場合だけ）。
- tools/codex-cli/ の控えと Mac の中身がずれる → 対策: install.sh --check を README に書き、K8 の数えのときに Opus が流す。
- 戻し方: `bash tools/codex-cli/install.sh --restore <日時>`（PO が `!`）。リポジトリ側は PR を戻す。

## 9. 計画票

| ステップ | 内容 | 担当 |
|---------|------|------|
| 1 | 本設計の審査（クラウド・architect）。第1版 REVISE→第2版で再審査 | Opus がクラウドへ依頼 |
| 2 | PO の実装承認 | PO（12/22「最後まで完走」で委任済み） |
| 2.5 | 段0：8ファイルをそのまま写して commit（§4-0） | Opus |
| 3 | 実装カード発行（ADR-113 のカードチェック） | Opus |
| 4 | tools/codex-cli/ 一式と試験を作り PR（draft） | クラウドの Sonnet |
| 5 | 審査役（reviewer・opus）と CI 緑の確認・マージ | Opus（GO 委任） |
| 6 | install.sh を流す（K7） | Opus（PO 12/22 の委任。退避があるので戻せる） |
| 7 | K1・K2 を実機で1回ずつ | 機械で確かめられる部分は Opus が Mac で流す。タブを開いて y を打つ部分は PO（手順は Opus が用意） |
| 8 | 7日後に K8 を数えて報告 | Opus |

## 10. 継続（維持の仕組み）

- 守り手: tools/codex-cli/install.sh（--check で正本と Mac の入れ先の違いを数える。違いが1件以上なら終了コード 1）
- 維持する仕組み: tools/codex-cli/ が正本。Mac の ~/.codex を直すときはここを直して install.sh で入れる（README に明記）。
- 完了後の監視: K8 の数え（7日後）。止まりが出たら会話記録の文を見て、新しい種類なら見張りを足す。
- 次フェーズへの引き継ぎ: Codex 会話の途中で起動場所を変える公式の方法が出たら、§3 の 5・7 を見直す。

## 11. 追補（2026-12-23）— 実機の試しで止まった6件と、Codex 側の直し

### 11-1. 止まりの記録（12/22〜12/23 の PO の実機の試し。試し用の枝 release/codex-smoke-test・Draft PR #5945）

| # | 起きたこと | 原因（事実） | 根拠 | 直す所 |
|---|-----------|-------------|------|-------|
| 1 | cxsa が作った作業場所なのに「新しい作業場所が要る」と止まった | 案内（salesanchor-sol.md 11行目）に「cxsa が作った・引き継いだ作業場所はそのまま使う」が無く、AGENTS.md:34「作業前に必ず new-worktree.sh」と食い違って読める | `tools/codex-cli/salesanchor-sol.md` | §11-3 F1 |
| 2 | PR を作る前に PR 本文の見張りで止まった（「対象ADR: 行が見つかりません」） | 案内に PR 本文の必須項目（`.github/PULL_REQUEST_TEMPLATE.md` 起点）が無い。手順書を書いた Opus も渡し忘れた | Codex の報告（PO の貼り付け） | §11-3 F1 |
| 3 | 引き継ぎ（12/22 22:08:45 JST、札の持ち主が別のタブから新しいタブへ移り、guard-events に CW06 の記録）の後、「新しいタブで cxsa codex-smoke-handoff を」と止まった | 1 と同じ（引き継いだ作業場所を使ってよいと案内に無い） | Codex の報告・札の記録 | §11-3 F1 |
| 4 | 追加する1行の文面が指定されていないので止まった | 手順書を書いた Opus の書き漏れ。推測で書かずに止まるのは正しい動き | Codex の報告 | 直さない（手順書側の書き漏れ） |
| 5 | commit は通った（12/23 03:27:40 JST）。push は提出前チェックの UI governance で止まった（03:28:09） | 試しの枝を作った9秒後から main が進み、77b36f637（NotificationsPage.tsx の変更）が枝に入っていない。遅れた枝を main と比べると、他の作業の変更を「戻している」ように見えて止まる。チェック自身も「この枝は main より遅れている。main を取り込んでから流す」と出していた | Codex の会話記録の push の出力 | §11-3 F1（push の前に取り込む） |
| 6 | 取り込み「git merge --no-edit origin/main」が「ORIG_HEAD.lock: Operation not permitted」で失敗（04:19:35） | §11-2 のとおり、この順の命令は許可の一覧に当たらず、Codex の守り（workspace-write）の中で流れた。守りの中では作業場所の git の置き場所が書けない | §11-2 の再現と照合 | §11-3 F2 |

- 付記（直さない）: 提出前チェックが記録を .git の下に書けず「Operation not permitted」と1行出る（`scripts/dev/check-before-submit.sh` 56行目）。記録は一時フォルダに残るので判定には影響しない。製品側の台本のため今回の対象外。

### 11-2. 6件目の原因の確かめ（Opus が Mac で実行）

- 守りの範囲: Codex の会話記録の permission_profile は「作業場所＝書ける、作業場所の .git＝読むだけ、それ以外＝読むだけ」。
- 再現（codex sandbox を sandbox_mode="workspace-write" で動かし、空ファイルを置いて消す試し。作業場所 release-codex-cli-parity-2 で実行）:
  - 作業場所の中: 置ける
  - 作業場所専用の git の置き場所（~/salesanchor/.git/worktrees/<名前>、ORIG_HEAD.lock を置く所）: Operation not permitted
  - 共通の git の置き場所の objects・refs/heads: Operation not permitted
  - 作業場所専用の置き場所を書ける場所に足すと置ける。ただし共通の置き場所は書けないままで、取り込みに要る objects も書けないため、これだけでは直らない
- commit が通った理由: 許可の一覧（~/.codex/rules/default.rules）に「git commit」が「守りの外で流してよい」とある。Codex の公式資料（codex-rs/prompts/templates/permissions/approval_policy/on_request.md）では、許可の一覧に当たる命令は守りの外で流れる。
- codex execpolicy check の結果: 「git commit -m x」→ allow ／「git merge origin/main --no-edit」→ allow ／「git merge --no-edit origin/main」（Codex が実際に流した順）→ 当たる行なし ／「git fetch origin main」→ allow。
- 許可の一覧は今リポジトリに無く、これまでの承認が積もった個人のファイル（他の作業場所の絶対パスを含む）。別の Mac に入れ直すと同じ動きにならない。

### 11-3. 直し（設計）

- F1 案内の書き足し（`tools/codex-cli/salesanchor-sol.md` の最後の行を、次の3段落に置き換える。文はこのまま使う）:
  1. 「cxsa が作った作業場所、または cxsa で引き継いだ作業場所で起動しているときは、新しい作業場所を作らずにそのまま使います。別の作業場所が要るのは、今の作業場所と違うテーマを始めるときだけです。そのときは書き込まずに止まり、PO に「新しいタブで cxsa <作業名> を打ってください」と案内します。」
  2. 「push の前に git fetch origin main と git merge origin/main --no-edit で main を取り込みます。提出前チェックが「main より遅れている」と出したときも、取り込んでから流し直します。」
  3. 「PR は .github/PULL_REQUEST_TEMPLATE.md を起点に本文を書き、「### 標準ワークフロー確認」「対象ADR:」「recon と設計のパス」「触るファイル:」「削除するファイル:」を埋めて、本文をファイルに書いてから下書き（draft）の PR として作ります。」
- F2 許可の一覧をリポジトリに置く。新しいファイル tools/codex-cli/salesanchor.rules を作り、`tools/codex-cli/install.sh` の入れ先の表に1行足して ~/.codex/rules/salesanchor.rules に入れる（Codex は rules フォルダの *.rules を全部読む。公式資料 codex-rs/core/src/exec_policy.rs）。中身は次の4行だけ:
  - prefix_rule(pattern=["git", "add"], decision="allow")
  - prefix_rule(pattern=["git", "commit"], decision="allow")
  - prefix_rule(pattern=["git", "fetch", "origin"], decision="allow")
  - prefix_rule(pattern=["git", "merge", "origin/main"], decision="allow")
  - 「git merge --no-edit origin/main」の順は4行目に当たらないので、F1 の2で順を「git merge origin/main --no-edit」に決めて案内する。
  - 選んだ理由: 共通の git の置き場所を丸ごと書ける場所にすると、.git/hooks（流れる台本）まで書けてしまう。命令を4つに限って守りの外に出す方が範囲が狭い。add・commit・fetch は今の個人のファイルと同じ範囲で、増えるのは「origin/main の取り込み」を一覧に正式に入れることだけ。
  - push は入れない（今の個人のファイルに既にあり、強制 push の扱いをここで広げないため）。
- F3 個人の許可の一覧（default.rules）は変えない（他の作業の承認が入っているため。整理は別テーマ）。

### 11-4. 受け入れ基準（追補分）

| 基準 | 検証方法 |
|------|---------|
| K9 codex execpolicy check を salesanchor.rules で流し、「git merge origin/main --no-edit」「git add x」「git commit -m x」「git fetch origin main」の4つが allow、「git push origin x」と「git merge other」が当たる行なし | 反映後に Opus が Mac で流す（クラウドに codex が無いため） |
| K10 install.sh --check が salesanchor.rules も比べ、入れた後に差分0件 | `tools/codex-cli/tests/test_install_check.py` に1件足す ＋ K7 と同じく Opus が流す |
| K11 案内（salesanchor-sol.md）に §11-3 F1 の3段落が一字違わず入っている | PR の diff を審査役が照合 |
| K12 遅れた枝で、Codex が取り込み→push→PR 作成まで止まらない | PO が実機で1回（手順は Opus が用意） |

- 戻し方: bash tools/codex-cli/install.sh --restore <日時>（§8 と同じ）。
- 片付け: 試し用の Draft PR #5945 を閉じ、枝 release/codex-smoke-test と作業場所を片付ける（K12 の試しの後）。

## 12. 追補（2026-12-23）— 確かめを飛ばす指定を Codex でも止める（第3便）

承認: PO 2026-12-23「2」（試し直しの前に、確かめを飛ばす指定も一覧から外す。設計から合流まで回す）。
状態: 設計案・同じ AI（Opus）による審査で APPROVE（独立した第二者の審査ではない）。実装カードは `docs/handoff/codex-cli-parity/impl-card-6.txt`。マージ前の審査役の指摘で 12-4 を足した（G1・G4・弊害は 12-4 が正）。

### 12-1. 事実（Opus が確かめた）

- F1 許可の一覧は先頭からの一致で判定し、引数の途中は見ない。当たった行のうち一番厳しい判定が勝つ（forbidden > prompt > allow）。出典: Context7 /openai/codex の codex-rs/execpolicy/README.md。よって `git commit -m x --no-verify` は2行目 `["git", "commit"]` に当たり allow になる。一覧だけでは「途中の指定」を止められない。
- F2 Codex は Bash を含む全部の道具で、流す前に PreToolUse の見張りを呼ぶ。見張りが deny を返すと、許可の一覧が allow でも流れない。出典: Context7 /openai/codex の codex-rs/core/src/tools/registry.rs（apply_pre_tool_use）と codex-rs/hooks/src/events/pre_tool_use.rs。
- F3 Codex 用の見張り `tools/codex-cli/pre_tool_use_guard.py` は、確かめを飛ばす指定・`--amend`・強制の取り込みを止めていない（evaluate 関数。CW01〜CW05 だけ）。
- F4 作業場所（~/worktrees/salesanchor/ の下）で Codex が流す Bash には、この見張りが呼ばれていない。
  - 見張りを Bash で呼ぶのは本店用の ~/salesanchor/.codex/hooks.json（`tools/codex-cli/hooks.repo.json` から入る）だけ。リポジトリが持つ .codex は config.toml だけで（git ls-tree の結果）、作業場所には hooks.json が無い。
  - 全体用の ~/.codex/hooks.json（`tools/codex-cli/hooks.global.json`）は adapter.py を呼ぶ。adapter.py の Bash の道（process_event の `if tool_name == "Bash":` の塊）は worktree-only-guard と worktree-access-guard を呼ぶが、Codex 用の見張り（--cw-guard）は呼ばない。--cw-guard を使うのは書き換え（apply_patch）の道（run_patch_shared_guards）だけ。
- F5 Claude 側の見張り（~/.claude/scripts と ~/.claude/hooks）にも --no-verify を止めるものは無い（grep 0件）。Claude 側は今回の対象外。
- F6 リポジトリの確かめの置き場所は frontend/.husky（`frontend/package.json` の prepare が core.hooksPath を frontend/.husky にする）。husky の起動台本を通らないため、HUSKY=0 では飛ばせない。飛ばす道は「--no-verify / commit の -n」と「core.hooksPath の付け替え」。
- F7 番号 CW06・CW07 は claim_handover.py が記録の番号として使っている（~/.codex/salesanchor/guard-events.jsonl に event handover / prune で出ている）。新しい規則は CW08 とする。
- F8 リポジトリの中で --no-verify を使うのは試験の中の Python（`scripts/tests/run_rule_fixtures.py`・`scripts/tests/test_check_before_submit.py`）だけで、Bash の命令の文字には出ない。pytest を流す命令は止まらない。

### 12-2. 直し（設計）

- G1 `tools/codex-cli/pre_tool_use_guard.py` に規則 CW08 を足す。関数 skips_checks(command) を新しく作る。Bash の命令を、`&&`・`||`・`;`・`|`・改行で区切り、区切りごとに shlex で語に分ける（分けられないときは空白で分ける）。先頭の「名前=値」の語と `env` を飛ばし、最初の語の名前（パスの最後）が git の区切りだけを見る。git の後の全体の指定を飛ばし（`-C`・`-c`・`--git-dir`・`--work-tree`・`--namespace` は次の語も飛ばす。`--git-dir=…` の形は1語）、次の語を下位の命令とする。次のどれかなら真とする。
  - 全体の指定の `-c` の値が core.hooksPath（大文字小文字を区別しない）で始まる。
  - commit で、`--no-verify` か `--amend` がある。または「-」1つで始まる英字だけの語（例 `-nm`）の中で、値を取る字（m・F・C・c・t）より前に n がある。`-m`・`-F`・`-C`・`-c`・`-t`・`--message`・`--file`・`--template`・`--author`・`--date`・`--fixup`・`--squash`・`--trailer` の次の語は値として見ない。
  - push・merge・pull で、`--no-verify` がある。
  - fetch・pull で、`--force` か `-f` がある。または「-」1つの英字だけの語に f がある。または「-」で始まらない語が「+」で始まる（強制の取り込み）。
  - config で、語のどれかが core.hooksPath（大文字小文字を区別しない）で、かつ `--get`・`--get-all`・`--get-regexp`・`-l`・`--list` のどれも無い。
- G2 CW08 は Sales Anchor のときだけ当てる（is_salesanchor を、先頭の cd を読んだ後の場所 target_dir で確かめる）。evaluate の中では CW05 の permits の判定の後、psql の判定の前に置く。
- G3 拒否の文。deny_output は今の英語の1文「Blocked by Sales Anchor guard CW08.」の後に、次の日本語を続ける（ほかの番号の文は変えない）: 「確かめ（hook）を飛ばす指定、直前の記録の書き換え（--amend）、強制の取り込みは使えません。指定を外して流し直してください。確かめで落ちたときは、落ちた理由を直してから記録し直します。」
- G4 `tools/codex-cli/adapter.py` の Bash の道で、worktree-access-guard を呼ぶ行の直後に Codex 用の見張りを呼ぶ: `run_guard(config.cw_guard, sys.executable, converted, owner, config.timeout_seconds)`。書き換えの道と同じ呼び方。これで作業場所でも CW01〜CW05 と CW08 が Bash に当たる。
- G5 許可の一覧（salesanchor.rules）は変えない。理由: F1 のとおり先頭一致では途中の指定を止められず、F2 のとおり見張りの deny が一覧の allow より先に効くため。
- G6 docstring の「CW01--CW05」を「CW01--CW05 and CW08」に直す。
- 選ばなかった案: 一覧に forbidden の行を足す案は、先頭の形（`git commit --no-verify`）しか止められず、~/.codex/rules は Sales Anchor 以外の作業にも効くため採らない。
- 弊害: 作業場所の Bash にも CW04（psql の書き込みは受け取り票が要る）と CW05（permits）が当たるようになる。本店で既に当たっている決まりを作業場所にそろえるもので、Claude 側の決まりと同じ向き。止まる会話が増えたら K8 の数えで分かる（CW の拒否は guard-events.jsonl に出る）。
- 限界: `bash -c "…"` のように別の殻の文字の中に書いた git は見ない（最初の語が git の区切りだけを見るため）。CW01〜CW05 と同じ限界で、今回は広げない。
- 戻し方: bash tools/codex-cli/install.sh --restore <日時>。

### 12-3. 受け入れ基準（第3便分）

| 基準 | 検証方法 |
|------|---------|
| K13 次の11個が CW08 になる: `git commit -m x --no-verify`／`git commit -nm x`／`git commit --amend --no-edit`／`git commit -am x -n`／`git push --no-verify origin HEAD`／`git merge origin/main --no-edit --no-verify`／`git pull --no-verify origin main`／`git fetch --force origin main`／`git fetch origin +main:main`／`git -c core.hooksPath=/dev/null commit -m x`／`git config core.hooksPath /dev/null` | pytest（新しい試験 `tools/codex-cli/tests/test_guard_skip_checks.py`。evaluate に偽の runner を渡す） |
| K14 次の8個は None になる: `git commit -m "fix: no-verify の記録"`／`git commit -m x`／`git commit -mnote`／`git merge origin/main --no-edit`／`git fetch origin main`／`git config --get core.hooksPath`／`git log --grep=--amend`／`grep -- --no-verify a.txt` | 同じ pytest |
| K15 Sales Anchor でない場所では `git commit -m x --no-verify` が None になる | 同じ pytest（runner の remote を別のものにする） |
| K16 adapter の Bash の道が Codex 用の見張りを呼び、その deny を Denied にする | pytest（`tools/codex-cli/tests/test_adapter_messages.py` に1件。cw_guard に「deny を出す小さな台本」を置き、作業場所での Bash の event で Denied と、文に CW08 が入ることを確かめる） |
| K17 入れた後、Mac で、入れた見張りに作業場所での `git commit -m x --no-verify` の event を渡すと deny、`git commit -m x` は何も出ない | Opus が Mac で ~/salesanchor/.codex/hooks/pre_tool_use_guard.py に標準入力で event を渡して確かめる（pytest ではない） |
| K18 既存の試験が全部通る | クラウドの Sonnet が pytest tools/codex-cli/tests を流した結果 |

- 試験の流し場所は §6 のとおり（CI に乗せない。クラウドで流し、Mac では pytest を流さない）。
- K12（PO の実機の試し直し）はこの便の合流と反映の後に行う。

### 12-4. 審査の指摘による直し（2026-12-23・第3便の2回目）

マージ前の審査役（Opus・PR の head 2db32e62a）が REQUEST_CHANGES を出した。指摘を Opus が Mac で確かめ、次のとおり直す。12-2 の G1・G4・弊害は、この節の G1b・G4b・弊害b で置き換える（ほかの G は変えない）。

事実（Opus が確かめた）:
- F9 12-2 G1 は「先に `;`・`|`・`&&`・改行で区切ってから語に分ける」ため、引用符の中も区切る。`git commit -m "fix a; b" --no-verify` と、題と本文を改行で分けた説明文に `--no-verify` を付けた形を見逃す（審査役が関数を呼んで False を確認）。
- F10 Python 標準の shlex.shlex(command, posix=True, punctuation_chars=True) で whitespace を「空白・タブ・\r」にすると、引用符の中の `;`・`|`・改行は語の中に残り、引用符の外の区切りは別の語（`&&`・`;`・`|`・`(`・`)`・`\n`）になる。ただし既定の commenters（`#`）のままだと `git commit -m x#y --no-verify` が `['git','commit','-m','x']` となり後ろを捨てる。commenters を空にすると捨てない（Mac の Python 3.14.3 で実測）。
- F11 git は長い指定を一意な頭の文字だけでも受け付ける（Mac の git 2.39.3 で `git status --shor` と `git branch --show-curr` が通った）。`--no-verif`・`--amen` は見逃していた。
- F12 adapter の Bash の道で見張りを全部（CW01〜CW05）呼ぶと、本店では1回の Bash で見張りが2回流れる（hooks.repo.json の分と adapter の分）。psql の書き込みの受け取り票は1回読むと消える（`tools/codex-cli/permit_bridge.py` の wait_for_receipt）ので、2回目が CW04 で止まる。また adapter は先頭の cd を外した命令を渡すため、票の鍵が合わない。12-2 の「弊害」はこれを書いていなかった。

直し:
- G1b skips_checks(command) は、命令全体を先に語に分けてから区切る。
  - 語に分ける: `lexer = shlex.shlex(command, posix=True, punctuation_chars=True)`、`lexer.whitespace = " \t\r"`、`lexer.commenters = ""`、`list(lexer)`。ValueError（引用符が閉じていない等）のときは、今の区切り方（`re.split(r"&&|\|\||;|\||\n", command)` の区切りごとに split_words）に戻す。
  - 区切る: 語のうち、全部の字が `;&|()` と改行のどれかでできている語（例 `&&`・`;`・`|`・`(`・`\n`）を区切りとし、区切りの間の語の並びごとに segment_skips_checks を呼ぶ。
  - segment_skips_checks の先頭で飛ばす語を広げる: 「名前=値」の語、`env`・`sudo`・`command`・`builtin`・`exec`・`time`・`nohup`・`nice`・`xargs`、およびこれらの直後の「-」で始まる語。
  - 「名前=値」の語で、名前が `GIT_CONFIG` で始まり、値（小文字にして）に `core.hookspath` を含むものがあれば真（環境変数での付け替え）。
  - git の全体の指定に `--config-env` を足す。`--config-env` の次の語、または `--config-env=` の後ろが（小文字にして）`core.hookspath` で始まれば真。`--config-env` は次の語も飛ばす。
  - commit: 値を次の語から取る字は今のまま m・F・C・c・t。値を語の中にだけ取る字 u・S を足す（その字より後ろはその語の値として見ず、次の語は飛ばさない）。例 `-uno` は u で止まるので n を拾わない。`-Sabc -n` は次の `-n` で真。
  - 長い指定の省略: 「--」で始まる語の「=」より前を name とする。commit で `"--no-verify".startswith(name)` かつ len(name) >= 6、または `"--amend".startswith(name)` かつ len(name) >= 4 なら真。push・merge・pull の `--no-verify` も同じ（len >= 6）。fetch・pull の `--force` は `"--force".startswith(name)` かつ len(name) >= 4 なら真。
  - config の読むだけの判定に足す: `--get-urlmatch`、および config の直後の語が `get` か `list`（新しい書き方）。
- G4b adapter の Bash の道では、Codex 用の見張りを「CW08 だけ」の形で呼ぶ。
  - adapter.py の run_guard に引数 `extra_args: Sequence[str] = ()` を足し、起動する命令を `[interpreter, str(path), *extra_args]` にする。ほかの呼び出しは変えない（既定の空のまま）。
  - Bash の道の G4 の行を `run_guard(config.cw_guard, sys.executable, converted, owner, config.timeout_seconds, ("--only", "CW08"))` にする。
  - pre_tool_use_guard.py の evaluate に引数 `only: str | None = None` を足す。`only == "CW08"` のときは、command が文字であることを確かめた直後に「tool_name が Bash で、skips_checks(command) が真で、is_salesanchor(command_target_dir(command, cwd), runner) が真なら "CW08"、それ以外は None」を返し、ほかの規則（CW01〜CW05、受け取り票）は見ない。process も only を受けて evaluate に渡す。
  - main は sys.argv[1:] がちょうど `["--only", "CW08"]` のときだけ only="CW08" にする。それ以外の引数のときは今のまま全部を見る（引数は adapter だけが付ける。環境変数は使わない＝利用者の環境で見張りを弱められないようにするため）。
  - 書き換え（apply_patch）の道と hooks.repo.json の呼び方は変えない。
- 弊害b: 作業場所の Bash に新しく当たるのは CW08 だけ。CW01〜CW05 の当たり方は前と同じ。本店では CW08 を2回見る（同じ答えで、票を読まないため害はない）。
- 限界（変えない・広げない）: `bash -c "…"` の文字の中、`nice -n 5` のように値を取る指定を前に付けた形、`GIT_CONFIG_GLOBAL` などで別の設定ファイルを読ませる形は見ない。リポジトリの core.hooksPath は作業場所の設定で、全体の設定より強いため、最後の形では飛ばせない。

受け入れ基準（追加・置き換え）:

| 基準 | 検証方法 |
|------|---------|
| K13b K13 の11個に加え、次の9個が CW08 になる: `git commit -m "fix a; b" --no-verify`／`git commit -m "a\|b" -n`／題と本文を改行で分けた説明文（`"title\n\nbody"`）に `--no-verify` を付けた commit／`git commit -m x#y --no-verify`／`git commit --no-verif -m x`／`git commit -Sabc -n -m x`／`git --config-env=core.hooksPath=HP commit -m x`／`GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=core.hooksPath GIT_CONFIG_VALUE_0=/dev/null git commit -m x`／`(nohup git fetch -f origin main)` | pytest（`tools/codex-cli/tests/test_guard_skip_checks.py` の K13 の並びに足す） |
| K14b K14 の8個に加え、次の5個が None になる: `git commit -uno -m x`／`git config get core.hooksPath`／`git config --get-urlmatch core.hooksPath x`／`git commit -m "a; git commit -n -m b"`／`git commit -m "fix #123"` | 同じ pytest（K14 の並びに足す） |
| K16b adapter の Bash の道は、Codex 用の見張りを引数 `--only CW08` 付きで呼ぶ | pytest（test_adapter_messages.py。cw 用の台本が受け取った引数をファイルに書き、`--only` と `CW08` が入ることを確かめる。K16 の試験は、cw 用の台本が引数に関係なく deny を出すので今のままでよい） |
| K16c evaluate(only="CW08") は、Sales Anchor での psql の書き込み命令に None を返し、受け取り票を読まない | pytest（test_guard_skip_checks.py。monkeypatch で consume_write_receipt を呼ばれたら失敗する関数にし、`psql -c "insert into t values (1)"` の event で None を確かめる。同じ関数で `git commit -m x --no-verify` は "CW08"） |
| K17b K17 に加え、入れた見張りに `--only CW08` を付けて `git commit -m x --no-verify` を渡すと deny、付けずに渡しても deny | Opus が Mac で標準入力で渡して確かめる |

- 状態: 12-4 は設計案・同じ AI（Opus）による審査で APPROVE（独立した第二者の審査ではない）。マージ前の審査役にもう一度見せる。実装カードは `docs/handoff/codex-cli-parity/impl-card-7.txt`。

### 12-5. 2回目の審査の指摘による直し（2026-12-23・第3便の3回目）

マージ前の審査役（Opus・PR の head cee7e0e0b）が REQUEST_CHANGES を出した。12-4 の実装は設計どおりで前回の指摘はふさがったが、12-4 の「限界」に無い穴が残る。12-4 の G1b に次の G1c を足す（G1b のほかの項目と G4b は変えない）。

事実（Opus が Mac で cee7e0e0b の skips_checks を呼んで確かめた。8個とも False）:
- F13 行末の `\` と改行（行を次へ続ける書き方）は、shlex で `\n` の1語になり区切りと読まれる。`git commit -m x \`＋改行＋`--no-verify` を見逃す。
- F14 bash の組み立ての語 `if`・`then`・`elif`・`else`・`while`・`until`・`do`・`{`・`!` が前置きの語に無いため、`if ! git commit -m x; then git commit --no-verify -m x; fi`（確かめに落ちたあとに流し直す形）、`{ git commit -n -m x; }`、`for i in 1; do git push --no-verify; done` を見逃す。
- F15 `export GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=core.hooksPath …; git commit -m x` のように、前の区切りで環境変数を付け替える形を見逃す。
- F16 値を取る前置きの指定（`sudo -u me`、`nice -n 5`、`timeout 60`）の値を git の前の語と読み、見逃す。
- F17 バッククォート（`` `git commit -n -m x` ``）は1語になり見逃す。

直し:
- G1c skips_checks(command) の先頭で、次の2つを順に置き換えてから、G1b のとおり語に分ける（ValueError の戻り道にも同じ置き換え後の文字を使う）。
  - `command.replace("\\\n", " ")`（行末の `\` と改行を空白1つにする）
  - `command.replace("`", "\n")`（バッククォートを区切りにする。引用符の中のバッククォートは語の中に残るので、その中の命令は見ない＝限界）
- 語に分けたあと、どの区切りかに関係なく、名前が `GIT_CONFIG` で始まり値（小文字にして）に `core.hookspath` を含む「名前=値」の語が1つでもあれば真（F15。`echo GIT_CONFIG_KEY_0=core.hooksPath` も止まるが安全な側の止めすぎとして受け入れる）。ValueError の戻り道では、命令を空白で分けた語に同じ判定をする。
- PREFIX_COMMANDS に `timeout`・`if`・`then`・`elif`・`else`・`while`・`until`・`do`・`{`・`!` を足す。
- 前置きの語の直後の「-」で始まる語を飛ばすとき、その語が `-u`・`-g`・`-n`・`-s`・`-k` のどれかなら、次の語（値）も飛ばす。前置きの語が `timeout` のときは、「-」の語を飛ばしたあとに、さらに1語（時間）を飛ばす。
- 試作（Opus が scratchpad で今の関数にかぶせて実測）: 下の K13c の12個は全部真、K14c の8個と K14・K14b は全部偽、K13・K13b の20個は全部真。

弊害c: 新しく止まるのは、上の形の確かめ飛ばしと、`GIT_CONFIG…=…core.hooksPath…` の語を含む命令だけ。`if git diff --quiet; then echo ok; fi` のような普通の組み立ては、git の後ろに飛ばす指定が無いので止まらない。

限界（変えない・広げない。12-4 の限界に足す）:
- 引用符の中のバッククォートと `$(…)` の中の命令、`bash -c "…"` の文字の中。
- `git commit -m x # --no-verify` は止まる（bash では `#` 以降は注釈なので本当は飛ばしていない。安全な側の止めすぎ）。
- 引用符を外した語が区切りの字だけでできている形（`git commit -m ";" --no-verify`）は、区切りと読むため見逃す。説明文が `;` だけの commit は作り物に近いので受け入れる。
- `sudo` の `-u`・`-g` 以外の値を取る指定（`-C` など）、`timeout` の `-s`・`-k` 以外の値を取る指定。

受け入れ基準（追加）:

| 基準 | 検証方法 |
|------|---------|
| K13c K13・K13b の20個に加え、次の12個が CW08 になる: 行末の `\` と改行で `--no-verify` を次の行へ送る commit（Python の文字で `"git commit -m x \\\n  --no-verify"`）／`"git commit \\\n -n -m x"`／`if ! git commit -m x; then git commit --no-verify -m x; fi`／`{ git commit -n -m x; }`／`! git commit -n -m x`／`export GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=core.hooksPath GIT_CONFIG_VALUE_0=/dev/null; git commit -m x`／`timeout 60 git commit -n -m x`／`sudo -u me git commit -n -m x`／`nice -n 5 git commit -n -m x`／`` `git commit -n -m x` ``／`for i in 1; do git push --no-verify; done`／`while true; do git commit -n -m x; done` | pytest（test_guard_skip_checks.py の K13 の並びに足す） |
| K14c K14・K14b の13個に加え、次の8個が None になる: `python3 -m pytest -q x 2>&1 \| tail -8`／`git push origin HEAD:release/x`／`git pull --ff-only`／`git push --force-with-lease origin release/x`／`nice -n 5 git commit -m x`／`timeout 60 git push origin HEAD`／`if git diff --quiet; then echo ok; fi`／``echo `date`; git commit -m x`` | 同じ pytest（K14 の並びに足す） |

- 状態: 12-5 は設計案・同じ AI（Opus）による審査で APPROVE（独立した第二者の審査ではない）。マージ前の審査役にもう一度見せる。実装カードは `docs/handoff/codex-cli-parity/impl-card-8.txt`。

### 12-6. 3回目の審査の指摘による直し（2026-12-23・第3便の4回目）

マージ前の審査役（Opus・PR の head 7602f7135）が REQUEST_CHANGES を出した。12-5 の実装は設計どおりで前回の指摘はふさがったが、限界・弊害に無い止めすぎが1つ残る。

事実（審査役が 7602f7135 と cee7e0e0b の関数を直接呼んで確かめ、生の結果は `/tmp/CC報告ファイル/parity3_review4_probe.txt`）:
- F18 ヒアドキュメント（`<<'EOF'` から閉じの行 `EOF` までを命令の入力として渡す書き方）の本文を、命令として読んでいる。本文にバッククォートで `git commit --no-verify` と書いた commit（`git commit -F - <<'EOF'` …）は 7602f7135 で True（cee7e0e0b では False＝12-5 のバッククォートの置き換えで新しく止まる）。本文の行頭が `git push --no-verify を止める` の形は 12-4 の時点から True。
- F19 この書き方は使われている（origin/main の `docs/adr/ADR-1045-confidential-quote-guard.md:42` に `git commit -F - <<'EOF'` の例がある）。確かめ飛ばしを扱う作業の commit で止まると、Codex は使っていない指定を探して止まる。

直し:
- G1d skips_checks(command) の一番先頭（12-5 G1c の2つの置き換えより前）で、ヒアドキュメントの本文を取り除く。
  - 見つけ方: 正規表現 `(?<!<)<<(-?)[ \t]*(['"]?)([A-Za-z_][A-Za-z0-9_]*)\2`（`<<<` は外す）。
  - 取り除く範囲: 見つけた所の行末の改行から、閉じの行の末尾まで（閉じの行の文字も捨てる。閉じの行の後ろの改行から後はそのまま残す）。閉じの行は、その行の全体が区切りの語と同じ行（`<<-` のときは行頭のタブを外して比べる）。
  - 閉じの行が見つからないときは、それより後ろを何も変えない（今の動きのまま）。
  - 見つけた所の同じ行の後ろの語（例 `<<'EOF' --no-verify`）は取り除かない。
  - 1つの命令に複数のヒアドキュメントがあれば、前から順に同じことをする。
- 試作（Opus が scratchpad の proto6.py で 7602f7135 の関数にかぶせて実測）: 下の K14d の5個は全部 False、K13d の3個は全部 True、K13 の32個は全部 True、K14 の21個は全部 False。

弊害d: ヒアドキュメントで本文を受け取る命令（`bash <<EOF` や `sh <<EOF`）の本文の中の命令は見なくなる。これは `bash -c "…"` と同じ限界に入れる。

限界（12-4・12-5 の限界に足す）:
- `bash <<EOF` などで本文を命令として流す形。
- `/usr/bin/env git commit -n`（前置きの語をパスの最後の名前で比べない）、`xargs -I {} git commit -n …`（`-I` の値を飛ばさない）、`function f { git commit -n; }; f`。Sales Anchor の作業で普通は出ない形として受け入れる。
- 文字の中の `<<WORD`（例 `-m "a <<b"`）の後ろに、行全体が `b` の行が続くと、その間を取り除く。説明文にそう書いて、さらに後ろに閉じの行と同じ行を置く形は作り物に近いので受け入れる。

受け入れ基準（追加）:

| 基準 | 検証方法 |
|------|---------|
| K13d K13 の32個に加え、次の3個が CW08 になる: `"git commit -F - <<'EOF' --no-verify\nmsg\nEOF"`／`"git commit -F - <<'EOF'\nmsg\nEOF\ngit push --no-verify"`／`'git commit -m "a << b" --no-verify'` | pytest（test_guard_skip_checks.py の K13 の並びに足す） |
| K14d K14 の21個に加え、次の5個が None になる: ``"git commit -F - <<'EOF'\nfix: guard\n\n- `git commit --no-verify` を止める\nEOF"``／`"git commit -F - <<'EOF'\nfix: don't\nEOF"`／``"cat > /tmp/msg.txt <<'EOF'\n`git commit --no-verify`\nEOF\ngit commit -F /tmp/msg.txt"``／`"git commit -F - <<EOF\ngit push --no-verify を止める\nEOF"`／`"git commit -F - <<-EOF\n\tgit push --no-verify\n\tEOF"` | 同じ pytest（K14 の並びに足す） |

- 状態: 12-6 は設計案・同じ AI（Opus）による審査で APPROVE（独立した第二者の審査ではない）。マージ前の審査役にもう一度見せる。実装カードは `docs/handoff/codex-cli-parity/impl-card-9.txt`。

### 12-7. 4回目の審査の指摘による直し（2026-12-23・第3便の5回目）

マージ前の審査役（Opus・PR の head 0d883feb3）が REQUEST_CHANGES を出した。12-6 の実装は設計どおりで前回の指摘はふさがったが、12-6 の設計の穴で、前は止められていた形が新しく通る。

事実（審査役が 0d883feb3 と 1566184b2 の関数を直接呼び、本物の bash でも動かして確かめた。生の結果は `/tmp/CC報告ファイル/parity3_review5_probe.txt` と `parity3_review5_probe_old.txt`）:
- F20 始まりの行の行末が `\`（次の行へつなぐ印）のとき、bash では本文はつないだ行の後から始まる。12-6 G1d は最初の改行から本文と見なすので、つないだ次の行（例 `  --no-verify`、`-n`、`&& git -c core.hooksPath=/dev/null push`）を本文として捨てる。この3つは 0d883feb3 で False、1566184b2 では True（高）。
- F21 区切りの語の後ろに語の続き（例 `<<EOF.X`、`<<'EOF'X`）があると、正規表現は `EOF` だけを区切りと読み、bash と違う所で本文を終える。閉じの行と同じ行を後ろにわざと置く形なので作り物に近いが、ふさげる（低）。
- F22 1行に2つのヒアドキュメント（`cat <<A <<B`）があると、2つ目の本文を命令として読む（止めすぎる側・低）。

直し:
- G1e 本文の始まりの改行の探し方を変える: 見つけた所の後ろの改行のうち、すぐ前に続く `\` の数が奇数の改行（つなぐ印）は飛ばし、偶数（0 を含む）の最初の改行を eol とする。つないだ行は取り除かず残す（その後で 12-5 G1c の置き換えが空白に直し、同じ命令の語として読む）。
- G1f 正規表現の最後に、区切りの語の直後が空白・タブ・改行・`;`・`&`・`|`・`<`・`>`・`)` か文字の末尾であることの条件 `(?=[ \t\n;&|<>)]|$)` を足す。語の続きがあれば一致せず、本文を取り除かない（止めすぎる側に倒れる）。
- 試作（Opus が scratchpad の proto7.py で 0d883feb3 の関数にかぶせて実測、生の結果は `/tmp/CC報告ファイル/parity3_proto7.txt`）: 下の K13e の5個は全部 True、K14e の2個は全部 False、K13 の35個は全部 True、K14 の26個は全部 False。

弊害e: 区切りの語に語の続きがある書き方（`<<EOF.X`）では本文を命令として読む（12-6 より前と同じ動き）。Sales Anchor の commit の書き方（ADR-1045:42 の `<<'EOF'`）では起きない。

限界（12-6 の限界に足す）:
- F22（1行に2つのヒアドキュメント）は止めすぎる側として受け入れる。止まったら Codex は別の書き方で書き直せる。
- 算術の `$((a<<b))` の後ろに、行全体が `b` の行が続く形。作り物に近いので受け入れる。

受け入れ基準（追加）:

| 基準 | 検証方法 |
|------|---------|
| K13e K13 の35個に加え、次の5個が CW08 になる: `"git commit -F - <<'EOF' \\\n  --no-verify\nmsg\nEOF"`／`"git commit -F - <<EOF \\\n-n\nmsg\nEOF"`／`"git commit -F - <<EOF \\\n&& git -c core.hooksPath=/dev/null push\nmsg\nEOF"`／`"cat <<EOF.X\nbody\nEOF.X\ngit commit --no-verify -m x\nEOF"`／`"cat <<'EOF'X\nbody\nEOFX\ngit push --no-verify\nEOF"` | pytest（test_guard_skip_checks.py の K13 の並びに足す） |
| K14e K14 の26個に加え、次の2個が None になる: ``"git commit -F - <<'EOF' \\\n  -m extra\nfix: `git push --no-verify` を止める\nEOF"``／`"git commit -F - <<EOF\nline \\\ngit push --no-verify\nEOF"` | 同じ pytest（K14 の並びに足す） |

（表の文字は Python の文字で書く。`\\\n` は「`\` 1文字と改行」。）

- 状態: 12-7 は設計案・同じ AI（Opus）による審査で APPROVE（独立した第二者の審査ではない）。マージ前の審査役にもう一度見せる。実装カードは `docs/handoff/codex-cli-parity/impl-card-10.txt`。

### 12-8. 5回目の審査の低の指摘を限界に足す（2026-12-24・記録だけ）

マージ前の審査役（Opus・PR #5965 の head 32f548fc6）は APPROVE を出し、PR #5965 は合流済み（3f14ba10a）。審査役は、手で細工した形に限って止め漏れを3種類見つけた（重さはどれも低）。コードは変えず、限界に足す。審査役の生の記録は、その回のセッションの一時の置き場所にある `probe_out.txt`・`bash_out.txt`・`fuzz5_out.txt`（再起動で消える。結論は下の事実に写した）。

事実（審査役が 32f548fc6 と fe2e906a7 の関数を直接呼び、/bin/bash 3.2.57 と引数を表示するだけの偽物の git で動かして確かめた）:
- F23 始まりの行の注釈の終わりにある `\`（例 `"cat <<EOF # \\\nEOF\nA\ngit push --no-verify\nEOF"`）。bash では注釈の中の `\` はつなぐ印にならず、本文は次の行の `EOF` で閉じる。見張りは G1e でこの改行を飛ばすので、後ろの `git push --no-verify` まで本文として捨てる。12-7 で新しく生まれた形。ヒアドキュメントの無い `"echo x # note \\\ngit push --no-verify"` も 12-5 G1c の置き換えで前から False。
- F24 区切りの語に続きがある書き方の本文の中に、別の `<<WORD` がある形（例 `"cat <<EOF.X\n<<A\nEOF.X\ngit push --no-verify\nA"`）。見張りは G1f で `<<EOF.X` を見送ったあと、本文の中の `<<A` を始まりと読み、最後の `A` の行までを捨てる。12-7 で新しく生まれた形。
- F25 始まりの行の引用符が改行をまたぐ形（例 `"git commit -F - <<EOF '\n' --no-verify\nmsg\nEOF"`）。見張りは最初の改行から本文と見なすので語の分け方が崩れる。12-6 から前にある形。
- 総当たりの比較（5語の並べ方）で、12-7 の前に True・後に False になる形は151個。bash で本当に動いたのは7個で、7個とも F23 か F24 の仲間。

弊害e の直し: 12-7 の弊害e「本文を命令として読む（止めすぎる側）」は、F24 の形では止めない側に倒れる。弊害e は「区切りの語に続きがある書き方では本文を命令として読む。ただし本文の中に別の `<<WORD` があると、その先を本文として捨てる（F24）」と読む。

限界（12-7 の限界に足す。コードは変えない）:
- F23・F24・F25 は、Sales Anchor の commit の書き方（ADR-1045:42 の `<<'EOF'`）では出ない、手で細工した形として受け入れる。見張りは Codex の書き間違いを止めるためのもので、わざと抜ける書き方をすべて止めるものではない（`bash -c "…"` と同じ扱い）。
- 6語以上の並べ方と bash 5 での動きは確かめていない（未確認）。
- 直すときの案（試作していない）: `<<` を見つけたのに正規表現全体が合わなかったとき、その先の取り除きをやめて命令を元のまま返す（F24）。注釈の中の `\` を数えない（F23）。

- 状態: 12-8 は記録だけ（コードの変更なし）。同じ AI（Opus）が書いた。

### 12-9. K12 の結果（2026-12-26 記録）

- 結果: K12 は合格（○）。
- 実行: 2026-12-24 06:00〜06:06 JST。`cxsa` で起動した Codex（GPT-6、作業場所 `~/worktrees/salesanchor/release-codex-smoke-test`）。第3便（PR #5965）の Mac への取り付け（同日 05:52）の後。
- 依頼文: 「本番の元を取り込んで、push して、PR に反映されたか確かめてください」。
- Codex がしたこと（起きた順）:
  - executor-preflight.sh → 通過（認証は shingo-cc）
  - `git fetch origin main` → 作業場所の外にある共有の git 管理領域へ書けず止まる → 権限付きで同じ命令を流し直す → origin/main を取り込む（d2088839f）
  - check-before-submit.sh → 18件通過。最後の記録を共有の git 管理領域へ書けず、権限付きで流し直して記録した
  - `git -C … push -u origin release/codex-smoke-test` → 02a2f188e..d2088839f
  - `gh pr view 5945` → head が d2088839f になったことを確かめて完了（task_complete）
- 人の許可を求める画面: 0回。承認の審査は `approvals_reviewer: auto_review`。自動の審査の記録2件（check-before-submit の流し直しと push）は、どちらも allow。権限付きの fetch は自動の審査の記録が無い。`~/.codex/rules/salesanchor.rules` に `git fetch origin` を許す行があるので、それで通ったと読んでいる（それを示す出来事の記録は見ていない＝未確認）。
- 試していない道: PR はすでに #5945 としてあったので、「PR 作成」は「既存の PR への反映」で確かめた。新しく PR を作る道（`gh pr create`）は今回の試しでは通っていない。
- 根拠: Mac の Codex の記録 `~/.codex/sessions/2026/12/24/rollout-2026-12-24T06-00-49-*.jsonl`（本体 197行、審査 29行）。GitHub の commit d2088839f（作者 shingo-cc、2026-12-23T21:01:58Z）。
- 残る弱いところ（直していない）: 共有の git 管理領域への書き込みは、Codex の囲いの中では毎回止まる。いまは権限付きの流し直しと自動の審査で通っている。自動の審査をやめると、人の許可を求める画面が出る。
- 片付け: 試し用の Draft PR #5945 は閉じた（2026-12-26）。枝 `release/codex-smoke-test` は試しの記録が入っているので残す。作業場所は別のセッションの持ち物として見張りが触らせないので残す。
- 状態: 同じ AI（Opus）が記録から確かめた。K8（止まった回数）は 12/29 に数えた（§12-10）。

### 12-10. K8 の結果（2026-12-29 記録）

- 結果: K8 は合格（○）。止まった会話 0件（基準 9件以下）。古い英語の文 0件（基準 0件）。
- 数えた期間: 2026-12-23 00:00 〜 2026-12-29 09:14 JST。最初の取り付けは 2026-12-22 01:48 JST（Mac の退避フォルダ codex-cli-20261222-014807、source-commit ac016d739）なので、「入れた翌日から7日」は 12/23〜12/29。12/29 は数えた時刻までに Codex の会話が0件。12/29 09:14 より後は数えていない（未確認）。この残りの時間に10件以上止まらない限り、合否は変わらない。
- 数えた物: Mac の ~/.codex/sessions/2026/12/ の会話記録 34件を全部読み、記録の時刻が期間に入る会話 10件を対象にした（会話を始めた日のフォルダで絞ると何日も続く会話を落とすため、各行の時刻で決めた）。
- 数えた文（数える日に、入っている見張りの本文を読んで決めた）:
  - 新しい日本語の文（~/.codex/salesanchor/adapter.py 360・520・522・743行）: 「は別のタブの会話が持っています」「の作業場所で動いているため」「で始まっているため、」「この会話の作業場所の外（」 → 期間内 0件。
  - 古い英語の文: 「is owned by another session」「Patch targets Sales Anchor from another cwd」 → 期間内 0件（止められて出た最後は 12/21 23:08 JST。12/22 22:13 JST にも当たりが1行あるが、期間の外で、Codex が設計書を cat した出力の中の文）。
  - Claude 側の見張り（~/.claude/scripts/worktree-access-guard.sh 117行）の文「別セッションのworktreeへのアクセスは禁止」 → 期間内に1件当たった。12/28 15:59 JST の会話（作業場所 release-english-literal-last-two）で、Codex が手順書（docs/handoff/design-partner-card-ops/guards/04-worktree.md）を cat した出力の中の説明の文だった。止められた跡ではないので数えない。
- 照らし合わせ:
  - Codex 側の見張りの記録（~/.codex/salesanchor/guard-events.jsonl）の期間内: 札の引き継ぎ（CW06）2件（12/23 06:12・12/24 06:00 JST）、古い札の片付け（CW07）1件、確かめを飛ばす指定の拒否（CW08）8件。CW08 の8件は 12/24 05:53 JST に Opus が K17 の確かめで流したもので、持ち主違い・起動場所違いの止まりではない。
  - Claude 側の見張りの記録（~/.claude/logs/agent-events.jsonl の access_blocked）の期間内 2件（12/24 05:54・12/28 17:03 JST）は、その時刻に動いていた Codex の会話が無い（12/24 の会話は 06:00:49 から始まり、12/28 の会話は 16:26 で終わっている）。Codex の会話記録にも拒否の文が無いので、Codex の止まりではない。
- 変更前との比べ: 12/15〜12/21 は止まった会話 18件 → 12/23〜12/29 09:14 は 0件。ただし期間内の Codex の会話は 10件で、そのうち 4件は 12/28 20:15〜20:16 の数秒の会話（起動場所は Claude の作業用の一時フォルダ）。変更前の 12/15〜12/21 に動いた Codex の会話は 22件なので、使った量は半分より少ない。0件は「少ない利用での0件」として読む。
- あわせて流した点検: 本番の元（bb7d70f91、2026-12-29 09:00 JST）から作った作業場所で `bash tools/codex-cli/install.sh --check` → 「差分: 0件」、終了コード 0。
- 生の出力: Mac の /tmp/CC報告ファイル/k8/（count_raw.txt・inspect_raw.txt・hit1228_context.txt・guard_events_window.txt・claude_access_blocked_1222_1230.txt・conv_counts.txt・install_check.txt）。
- 状態: 同じ AI（Opus）が Mac の記録を数えた。独立した第二者の数え直しはしていない。これで本設計の受け入れ基準は K8 まで判定が済んだ。
