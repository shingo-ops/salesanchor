<!-- バッククォート内のパスはリポジトリルートからのフルパスのみ（ゲートが実在確認する）。
     このPRに含まれないファイル・リポジトリ外のパスはバッククォートを付けない。 -->
# Phase 3 設計 — Codex CLI をターミナルで Claude Code と同じように使える状態にする

**対象ADR**: 新規 ADR は起こさない（理由: 持ち主札の決まり「他の会話の作業場所には入れない」は変えず、引き継ぎの手順と案内を足すだけのため）。関係: ADR-082（Codex を実装役の代わりに使う）
**recon**: docs/handoff/codex-cli-parity/recon.md
**日付**: 2026-12-22
**担当**: Planner（Claude Opus）
**状態**: 設計案作成済み・設計審査待ち・PO の実装承認待ち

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
| 6 | 古い札が残る（25件の多く） | claim_handover.py --prune が、フォルダが無い作業場所の札だけを外す（install.sh と cxsa が呼ぶ） |
| 7 | 実装役への指示に「別の作業場所が要るとき」の決まりが無い | salesanchor-sol.md に「別の作業場所が要るときは書き込まず、PO に `cxsa <作業名>` を案内して止まる」を足す |

## 4. 作り方（Generator が迷わない粒度）

### 4-1. 置き場所（新規・すべて tools/codex-cli/ 配下）

- adapter.py・permit_bridge.py・pre_tool_use_guard.py・cxsa.zsh・cxastrago.zsh・salesanchor-sol.md: recon §2-1 の今の中身をそのまま写し、§4-3・§4-4 の差分だけを足す。
- hooks.global.json・hooks.repo.json: 今の ~/.codex/hooks.json と本店 .codex/hooks.json の写し。ホームの絶対パスは `__HOME__` に置き換え、install.sh が入れるときに戻す。
- claim_handover.py（新規）・install.sh（新規）・tests/（新規・pytest）。
- README.md: 入れ方・戻し方・試し方を書く。

### 4-2. claim_handover.py

- 呼び方: `python3 claim_handover.py --worktree <絶対パス> --owner <TERM_SESSION_ID>`／`--prune`。
- 鍵: adapter.py と同じ鍵ファイル（claims.json と同じフォルダの .claims.json.codex.lock、fcntl.flock 排他）を取ってから読む。
- 判定（上から最初に当てはまったもの）:
  1. 作業場所が登録済みでない・.worktree-id が無い／不一致・ブランチが main/develop/master → 終了コード 2「この場所は開けません」。
  2. 札が無い、または持ち主が今のタブ → 終了コード 0（何もしない。札付けは今まで通り adapter が行う）。
  3. 最後の動き＝次の最大値: その作業場所の git の index ファイルの更新時刻／~/.codex/salesanchor/session-locks 配下でその札の持ち主名を含むファイルの更新時刻／札の claimed_at。これが今から30分以内 → 終了コード 3「別の会話が HH:MM に使っています。そのタブで続けるか、30分たってから開き直してください」。
  4. 30分より前 → /dev/tty に「前の持ち主: <先頭8字>／最後の動き: <月/日 時:分>。このタブに引き継ぎますか [y/N]」を出し、/dev/tty から1行読む。y／Y 以外、または /dev/tty が無い → 終了コード 4（札は変えない）。
  5. y → 札を {session: 今のタブ, worktree_path: 同じ, claimed_at: 今, handover_from: 前の持ち主} に書き換え、読み直して確かめる。~/.codex/salesanchor/guard-events.jsonl に `{"code":"CW06","event":"handover",...}` を1行足す。終了コード 0。
- --prune: worktree_path のフォルダが無い札だけを外す。外した件数とブランチ名を表示し、guard-events.jsonl に CW07 を1行。フォルダがある札は1件も触らない。

### 4-3. adapter.py の差分（拒否の条件は変えず、文だけ）

- 「is owned by another session」の文を次に変える: 「この作業場所（<branch>）は別のタブの会話が持っています。続けるには、新しいタブで `cxsa --worktree <path>` を打って引き継いでください。」
- 「Patch targets Sales Anchor from another cwd」の文を次に変える: 「この会話は <cwd> で始まっているため、<対象の作業場所> は書き換えられません。新しいタブで `cxsa <作業名>`（作成済みなら `cxsa --worktree <path>`）を打ってください。」

### 4-4. cxsa.zsh の差分

- 既存の作業場所を開く道（作業名なし・--worktree・作成済みの作業名）では、cxastrago を呼ぶ前に claim_handover.py を呼ぶ。終了コード 0 以外なら Codex を起動しない。
- 作業名なし: 開く前に「前回の作業: <branch>（最終更新 <月/日 時:分>）。開きますか [Y/n]」。n なら止まり `cxsa --list` を案内。
- `--list`: ~/worktrees/salesanchor 配下で .worktree-id がある作業場所を最終更新の新しい順に10件表示（ブランチ名・時刻・札の持ち主が今のタブか）。
- 新しい作業名の道（new-worktree.sh で作る）は今まで通り。

### 4-5. install.sh

- `--check`: 入れ先との差分だけを表示し、何も書かない。
- 引数なし: 入れ先の今のファイルを ~/.codex/backups/<YYYYMMDD-HHMMSS>/ へ写してから、tools/codex-cli/ の中身を入れる（`__HOME__` を戻す）。最後に claim_handover.py --prune と `--check`（差分0件）を流す。
- `--restore <日時>`: その退避からそのまま戻す。
- ~/.zshrc は触らない（今の読み込み行 147–148行がそのまま使える）。
- PO が `!` で1回だけ流す（台本の実行は PO・中身は AI が用意）。

## 5. 外部・過去事例の参照と我々への応用

- 該当なし：Mac 1台・PO 1人のための手元の起動手順の直しで、比べられる外部の数値事例が無い。直接の根拠は recon §2 の自社の記録（止まった会話 7件＋11件）を使う。
- 過去事例: release/codex-development-parity（9/25）は成果物なしで止まった（recon §1）。今回は控えをリポジトリに入れ、試験で確かめてから入れる形にして、同じ止まり方を避ける。

## 6. 受け入れ基準

| 基準 | 検証方法 |
|------|---------|
| K1 札の持ち主が別のタブ・最後の動きが30分より前の作業場所を、新しいタブの `cxsa --worktree` で y と答えて開くと、Codex の書き換えと git commit が止まらない | pytest（tools/codex-cli/tests の引き継ぎ試験）＋ PO が実機で1回 |
| K2 `cxsa <新しい作業名>` で開き、ファイル1つの書き換え→commit→push→`gh pr create --draft` が止まらない | PO が実機で1回（試し用の作業名で作り、PR は閉じる） |
| K3 最後の動きが30分以内の作業場所は、Codex を起動する前に止まり、時刻を表示する | pytest |
| K4 作業場所Aで起動した Codex が作業場所Bを書き換えようとすると止まり、文に `cxsa` が入っている | pytest（adapter の拒否文の試験） |
| K5 N と答える・端末が無いときは札が1文字も変わらない | pytest（前後の claims.json のバイト一致） |
| K6 --prune はフォルダの無い札だけを外し、フォルダのある札は変えない | pytest |
| K7 install.sh を流した後、`install.sh --check` の差分が0件で、退避フォルダができている | PO の `!` 実行の出力 |
| K8 入れてから7日（12/23〜12/29、入れた日で後ろへずらす）の Codex 会話で、変更前の英語の拒否文2種が0件 | 7日後に Opus が ~/.codex/sessions の該当日を数える |

## 7. 技術 How・KPI

- KPI: Codex の「作業場所に入れず止まった会話」— 変更前 12/15〜12/21 で 18件（7件＋11件・重なりあり）→ 7日間で、案内文なしの止まり 0件。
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
| 1 | 本設計の審査（クラウド・architect） | Opus がクラウドへ依頼 |
| 2 | PO の実装承認 | PO |
| 3 | 実装カード発行（ADR-113 のカードチェック） | Opus |
| 4 | tools/codex-cli/ 一式と試験を作り PR（draft） | クラウドの Sonnet |
| 5 | 審査役（reviewer・opus）と CI 緑の確認・マージ | Opus（GO 委任） |
| 6 | install.sh を `!` で流す（K7） | PO（台本は Opus が用意） |
| 7 | K1・K2 を実機で1回ずつ | PO（手順は Opus が用意） |
| 8 | 7日後に K8 を数えて報告 | Opus |

## 10. 継続

- 維持する仕組み: tools/codex-cli/ が正本。Mac の ~/.codex を直すときはここを直して install.sh で入れる（README に明記）。
- 完了後の監視: K8 の数え（7日後）。止まりが出たら会話記録の文を見て、新しい種類なら見張りを足す。
- 次フェーズへの引き継ぎ: Codex 会話の途中で起動場所を変える公式の方法が出たら、§3 の 5・7 を見直す。
