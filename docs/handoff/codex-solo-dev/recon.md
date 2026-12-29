# recon: Codex 単体で役割を分けて開発する仕組み（cxsa）

**この文書は何か（1行）**: `cxsa` で起動した Codex が、ccopusgo と同じ分担（設計担当・作る係・審査役）で、合流と本番反映まで進めるための現状の事実。

- 調べた日: 2026-12-29
- 起点: origin/main 2e0f0aafb（作業場所 release/codex-solo-dev-design）
- 生出力の控え: /tmp/CC報告ファイル/codex_solo_recon_a〜m.txt（社内の Mac のみ）

## 1. PO の依頼と決定（原文）

- 「codexにもcodex単体で同じ用に役割分担させて開発を指せる仕組みを作りたい、設計者はopusと同じ用に動いて良い許可を与える」
- 「cxsaのコマンドでcodex単体で開発ができる状態にしてほしい、ccopusgoと同じ仕組みをcodex単独で再現させる」
- モデル: PO は Sol を希望 →「は無料では使えない」→ 契約を調べた結果を見て「3」（2026-12-29）。中身は「先に設計担当を Terra 5.6、作る係を Reserve にして仕組みを作る。あとで Plus に変える。モデルは設定を1か所変えれば Sol に差し替えられるように作る」。
- 「PRマージ、デプロイまで完走させてくれ」「GO記録や…必要な権限は全て必要な場合は使用して良い許可を与える」（2026-12-29）

## 2. 既存 ADR の検索

`git grep -i -l -E 'codex|cxsa|astra' docs/adr/` と `docs/adr/FEATURE-INDEX.md` を確認した。

- `docs/adr/ADR-1003-go-delegation-to-opus.md:14-17` GO 委任は「POの委任に基づくClaude Opus発行」名義だけ。Codex の名義は無い。
- `docs/adr/ADR-1003-go-delegation-to-opus.md:23-29` 委任の条件は CI 全通過・Reviewer APPROVE・PO への3行まとめ。
- `docs/adr/ADR-1003-go-delegation-to-opus.md:31-45` 例外（PO 本人の GO が必須）。
- `docs/handoff/go-record-transcription/opus-delegation.md:44-46` Opus への委任は有効。Codex の委任の記録は無い（同じフォルダに astra-delegation.md は無い）。
- `scripts/check-process-artifacts.js:43-45` 許される GO 発行者は `shingo-ops`・`Shingo`・`POの委任に基づくClaude Opus発行` の3つだけ。
- `scripts/check-process-artifacts.js:47` 委任の語 `/委任|opus|代理/i` を含む名義は、例外の PR で本人扱いにしない。
- 追加（審査3回目の任意2）: 上の検索語では当たらなかった `docs/adr/ADR-1029-review-gate-hook.md`。Claude の合流を、今の HEAD に Opus 審査役の APPROVE 記録が無ければ見張りで止める（`:22` の What 7 で、salesanchor の PR は確かめが全部 pass か skipping のときだけ通す。`:29` 道によって基準が違う状態をなくす。`:34` 難読化・eval は受け入れるリスク）。見張りの本体は `scripts/agent-hooks/review-gate/gate.py`（575行）。合流の命令を見つける部分（`analyze`・`check_segment`、374-442行・266-362行）と、記録と照らす部分（`resolve`、483-524行）が分かれている。`main` は `if __name__ == "__main__"`（574行）の中だけで動くので、import しても何も起きない。試験は `scripts/agent-hooks/review-gate/test_review_gate.sh` で、`.github/workflows/agent-hooks-test.yml:36` が `scripts/agent-hooks/**` の変わる PR で流す。`tools/codex-cli/tests` を流す CI の仕事は無い（`git grep -n codex-cli -- .github` で当たるのは deploy.yml:1087 の版の確認だけ）。

## 3. 起動の入口の今の形

- `tools/codex-cli/cxsa.zsh:152-155` cxsa は必ず `CXASTRAGO_ROLE=sol CXASTRAGO_MODEL=''` で起動する。モデルを指定しない。
- `tools/codex-cli/cxastrago.zsh:96-99` `CXASTRAGO_MODEL` が無ければ `gpt-6-astra`。
- `tools/codex-cli/cxastrago.zsh:103-113` 許す組は `astra:gpt-6-astra` と `sol:''` の2つだけ。ほかは停止。
- `tools/codex-cli/cxastrago.zsh:126-127` 表示は「Astra=Planner/Architect | Sol=Research/recon/Generator/Evaluator」「Luna/Haiku禁止 | GO委任は有効化待ち」。
- `tools/codex-cli/cxastrago.zsh:210-230` 起動前に 「~/.codex/hooks.json」 の adapter の登録が3件かを数える。
- `tools/codex-cli/cxastrago.zsh:232-247` 起動前に repo の guard の登録が2件かを数える。
- `tools/codex-cli/cxastrago.zsh:270-275` 起動は `codex -C <target> [--model] -c model_reasoning_effort=… --approve-for-me -c sandbox_workspace_write.network_access=true --search -- "$prompt"`。
- `tools/codex-cli/salesanchor-sol.md:1` Sol は「調査、実装、試験、結果確認を担当」「Astra は…このセッションでは起動しません」。
- `tools/codex-cli/salesanchor-sol.md:5` 実装前にレビュー済み設計と PO の明示承認を確かめ、欠けていれば止まって聞く。

## 4. モデルと契約（実測）

- Codex のログインは ChatGPT、契約は free（「~/.codex/auth.json」 の id_token から契約の種類だけを読んだ。値は出していない）。
- `codex exec --model <m>` に1問ずつ聞いた結果（控え: codex_probe_<model>.txt）:

| モデル | 結果 |
|---|---|
| gpt-6-astra | 失敗「not supported when using Codex with a ChatGPT account」 |
| gpt-6-sol | 失敗（同じ文面） |
| gpt-5.6-terra | 成功（返事「2」） |
| gpt-reserve | 成功（返事「2」） |

- 今の cxsa はモデル無指定のため、契約の既定（gpt-6-luna）で動く。一方 `cxastrago.zsh:127` は Luna 禁止と表示する。**食い違い**。
- 公式の案内では Sol を使える契約は Plus・Pro・Business・Enterprise・Edu。Plus は月20ドル（約3,100〜3,250円、1ドル155〜162円、2026-12-28 調べ）。

## 5. 係を呼ぶ仕組み（Context7 /openai/codex で確認）

- `spawn_agent` の引数: message、items、agent_type、model、reasoning_effort、service_tier、fork_context。
- 係の役割は `~/.codex/agents/<name>.toml`。欄は name・description・developer_instructions（必須）と ConfigToml の全部。`model`・`model_reasoning_effort`・`sandbox_mode` を書くとその係に固定される。
- 手元の `~/.codex/agents/` は architect・governance・planner・researcher の4つ。どれもモデルの指定が無い（recon_k.txt）。
- `codex features list`（0.178.0）: `multi_agent` deprecated true（使える）、`hooks` stable true、`multi_agent_v2` stable false。
- hooks の事件は14種。`SubagentStart`・`SubagentStop` は matcher が効き、matcher は spawn の役割名（agent_type、無指定は "default"）に当たる（hook_runtime.rs）。
- `SubagentStop` には agent_id・agent_type・agent_transcript_path・last_assistant_message が渡る（hook_runtime.rs、stop.rs）。block と理由を返すと係に続けさせられる。
- `PreToolUse` の入力には、係の中で動いたときだけ agent_id・agent_type が入る（schema.rs）。設計担当本人の操作には入らない。

## 6. 見張り（hooks）の今の形

- `tools/codex-cli/hooks.global.json:5-75` Bash・Read・Edit・Write・Glob・Grep に Claude と同じ見張り（worktree-only-guard、agent-danger-hook、worktree-access-guard、gh-scope-guard）。
- `tools/codex-cli/hooks.global.json:79-94,123-127` Bash と apply_patch に adapter（作業場所の札・PR 本文の点検）。
- `tools/codex-cli/adapter.py:78-86` 止めるときは `hookSpecificOutput.permissionDecision = "deny"` を返す。
- **合流前の審査の見張りが無い**: Claude 側は 「~/.claude/settings.json:171」 の SubagentHandback で審査役の結果を記録し、「~/.claude/settings.json:542」 の PreToolUse で合流を止める（review-gate）。Codex の hooks.global.json にはこの2つに当たる登録が無い。「~/.claude/scripts/agent-danger-hook.sh」 に `gh pr merge` を止める行も無い（grep で該当なし）。
- `~/.claude/scripts/gh-scope-guard.sh:19,214` は「他の PR 番号への merge」を止めるだけで、審査の有無は見ない。
- **設計担当がコードを書くことを止める見張りが無い**: Claude 側は Grep・Glob を外して起動している。Codex には同じ仕組みが無い。

## 7. 入れる仕組み（install.sh）

- `tools/codex-cli/install.sh:32-42` 入れ先の表は11行。「salesanchor-designer.md」・「salesanchor-astra-go.md」・「salesanchor-astra-sol.md」・`~/.codex/agents/*.toml` は表に無い（手で置かれたもの）。
- `tools/codex-cli/install.sh:45-47` 変換は `__HOME__` の置き換えだけ。
- `tools/codex-cli/install.sh:49-67` `--check` は表の全行を比べて差分を数える。
- 作業場所で `bash tools/codex-cli/install.sh --check` を流した結果:「差分: 0件」exit 0（codex_install_check.txt）。
- 試験: `tools/codex-cli/tests/` に 23 件。`.github/workflows/` で `tools/codex-cli` を流す行は無い（`.github/workflows/deploy.yml:1087` は版の確かめだけ）。PO 決定（2026-11-02）で試験はクラウドで流す。

## 8. 観測・仮説・未確認

- 観測: 上の 1〜7。
- 未確認: 0.178.0 の SubagentStop で agent_type が `reviewer` として実際に届くか（公式の作りでは届く）。→ 設計の受入条件 K7 で実機で確かめる。
- 未確認: free 契約で spawn_agent が動くか。→ K7 で確かめる。動かなければ止めて PO に戻す。
