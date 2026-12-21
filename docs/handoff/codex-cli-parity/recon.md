<!-- バッククォート内のパスはリポジトリルートからのフルパスのみ。リポジトリ外のパスはバッククォートを付けない。 -->
# Phase 2 現在地 — Codex CLI をターミナルで Claude Code と同じように使える状態にする

**日付**: 2026-12-22
**担当**: Planner（Claude Opus・ccopusgo 設計パートナー）
**PO の依頼原文**: 「codexがフックやワークツリーの作成がうまくいかず開発が停止する、claude codeと同様に開発が出来るように修正をしてCLIでターミナルで開発ができる状態にしてくれ」
**PO の進め方の選択**: 2026-12-22「1」= 設定一式をリポジトリに入れて、クラウドで直す

---

## 1. 既存 ADR・文書の検索結果

- `docs/adr/FEATURE-INDEX.md` 95行: Codex 関連は ADR-011／012／039／040／048／051／053／055／081／082／113／150／999。いずれも役割分担・Codex を実装役の代わりに使う決まり（ADR-082 generator-executor）で、作業場所の持ち主札（claims.json）の決まりを定めた ADR は無い。
- `git grep -l -i -E 'claims\.json|worktree-access-guard' docs/adr` → 0件。
- `docs/ai-agents/codex-operations.md` 1–140行: Codex の役割（UI/UX補助・第二レビュー・Fallback）と許可・禁止。持ち主札・起動命令の記載は無い。
- 以前の同目的のブランチ release/codex-development-parity: `git log` の先頭は他 PR のマージだけ（a681ffd17 ほか）。`gh pr list --head release/codex-development-parity` → 0件。作業場所のフォルダは無い。中身として引き継げる成果は無い。

## 2. 事実（観測した値）

### 2-1. Codex の設定一式はリポジトリの外にだけある

| 部品 | 場所（リポジトリ外） | 大きさ・更新日 | git 管理 |
|------|------|------|------|
| 見張りの本体 | ~/.codex/salesanchor/adapter.py | 30978 バイト・9/25 | 無し |
| 許可の橋渡し | ~/.codex/salesanchor/permit_bridge.py | 4686 バイト・9/11 | 無し |
| 全体用フック | ~/.codex/hooks.json | 4688 バイト・9/25 | 無し |
| 起動命令 cxsa | ~/.codex/shell/cxsa.zsh | 4372 バイト・12/20 | 無し |
| 起動前点検 cxastrago | ~/.codex/shell/cxastrago.zsh | 10475 バイト・12/20 | 無し |
| 実装役への指示 | ~/.codex/prompts/salesanchor-sol.md | 1309 バイト・12/20 | 無し |
| リポジトリ用フック | 本店の写しの .codex/hooks.json | 1586 バイト・9/25 | 無し（未追跡） |
| 書き込み範囲の見張り | 本店の写しの .codex/hooks/pre_tool_use_guard.py | 5724 バイト・9/21 | 無し（未追跡） |

- origin/main で追跡されている Codex 設定は `.codex/config.toml`（`sandbox_permissions = ["disk-full-read-access"]` のみ）だけ。
- 上の8ファイルに token／secret／password／api key／sk- の値は無い（`grep -i` の一致は adapter.py の関数名 tokenize_* だけ）。

### 2-2. 作業場所の作成は成功している

- new-worktree.sh は 12/14・12/15・12/18・12/20 の Codex 会話で毎回「✅ worktree を作成しました」で終わっている（Codex 会話記録 ~/.codex/sessions/2026/12/ の該当行）。

### 2-3. 止まり方A：持ち主札がターミナルのタブ単位

- adapter.py `owner_identity`: 持ち主＝環境変数 TERM_SESSION_ID（macOS ターミナルのタブごとに違う値）。無ければ `codex:{session_id}`。
- adapter.py 332–375行 `claim_worktree`: 札の持ち主が自分と違えば `Worktree <branch> is owned by another session: <owner>` で拒否。札を移す・外す道は adapter に無い。
- Claude 側 ~/.claude/scripts/worktree-access-guard.sh も同じ claims.json と同じ TERM_SESSION_ID で判定する（111行に WORKTREE_ACCESS_OVERRIDE=1 の強制通過があるが、迂回なので使わない）。
- ~/.claude/scripts/agent-start-hook.sh 70–94行: Claude 側は札を鍵なしで書く。他人の札は上書きしない。
- 12/21 23:07 の会話（rollout-2026-12-21T23-07-05／23-07-30）: 起動場所 release-whatsapp-direct-connection で、札の持ち主 7C89A0ED-…（12/15–12/17 に adapter が付けた札）と今のタブ 2FE490A0-… が違い拒否。
- 「is owned by another session」が出た Codex 会話: 12/17〜12/21 に 7件。
- claims.json（本店 .claude-pipeline/claims.json）は 25件。多くは作業場所のフォルダがもう無い古い札。

### 2-4. 止まり方B：起動場所と書き込み先の作業場所が違う

- adapter.py 715–725行: 起動場所が Sales Anchor でない会話から Sales Anchor のファイルを書き換えると `Patch targets Sales Anchor from another cwd; launch Codex in the registered worktree.` で拒否。
- この文言が出た Codex 会話: 12/15〜12/20 に 11件。うち 12/20 07:33 の2件は起動場所がホームフォルダ。
- Codex は会話の途中で作業場所を作っても、起動場所（-C で決まる）は変わらない。
- cxsa.zsh 62–72行: 作業名なしの `cxsa` は ~/.codex/salesanchor/last-worktree（前回の作業場所）を確認なしで開く。

### 2-5. 動いている Codex から使用中の作業場所は分からない

- `lsof -d cwd` で見える Codex は 2つ（pid 27729・88093）。どちらも `codex app-server`（共通の常駐役）で、作業場所はホームフォルダ。ターミナルの会話ごとの作業場所は、ここからは見分けられない。
- そのため「その作業場所を今だれかが使っているか」は、プロセスでなく最後に動いた時刻で判断するしかない。

### 2-6. 事前点検

- `./scripts/dev/executor-preflight.sh` → PREFLIGHT OK（gh・git 名義とも shingo-cc）。
- 本店の写しは origin/main より 10851 件古い。根拠は origin/main と本作業場所（release/codex-cli-parity、688151038 起点）で読んだ。

## 3. 推測と未確認

- 【推測】Claude Code で止まりにくいのは、1回の作業ごとに新しい作業場所とタブで始める使い方のため。決まり自体は同じ。
- 【未確認】Codex CLI 0.178 が、会話の途中で起動場所を変える公式の方法を持つか（`codex --help` の範囲では -C／--worktree の起動時指定だけ）。設計はこれに頼らない。
