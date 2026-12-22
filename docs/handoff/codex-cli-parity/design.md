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
| 2 | PR を作る前に PR 本文の見張りで止まった（「対象ADR: 行が見つかりません」） | 案内に PR 本文の必須項目（`.github/pull_request_template.md` 起点）が無い。手順書を書いた Opus も渡し忘れた | Codex の報告（PO の貼り付け） | §11-3 F1 |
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
  3. 「PR は .github/pull_request_template.md を起点に本文を書き、「### 標準ワークフロー確認」「対象ADR:」「recon と設計のパス」「触るファイル:」「削除するファイル:」を埋めて、本文をファイルに書いてから gh pr create --draft で作ります。」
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
