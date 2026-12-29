# Sales Anchor: Codex Astra GO委任用入口（cxastra とは別）。
# Astra=設計統括 / 小モデル=recon（技術強制不可・禁止語法で指示）/ 中モデル=実装
# Codex CLI には --system-prompt 相当がないため役割定義と依頼は同一プロンプト内で構造分離する。
# 現状は承認ゲート未整備。起動だけでは委任を有効化しない。
cxastrago() {
  emulate -L zsh
  local go_base_file='/Users/tanizawashingo/.codex/prompts/salesanchor-designer.md'
  local go_mode_file='/Users/tanizawashingo/.codex/prompts/salesanchor-astra-go.md'
  local go_effort=medium
  local go_base go_mode go_prompt
  local -a go_user_args

  if [[ "${1-}" == '--help' ]]; then
    print -r -- '使い方: cxastrago [--high] [--] [依頼文]'
    print -r -- '状態確認: cxastrago --status'
    print -r -- 'Astra GO委任用入口。Astra=設計 / 小モデル=recon / 中モデル=実装。'
    print -r -- 'Codex CLI 制約により役割定義と依頼は同一プロンプト内で構造分離。'
    return 0
  fi

  if [[ "${1-}" == '--status' ]]; then
    print -r -- 'cxastrago: 登録済み / GO委任は有効化待ち / 24時間の期間は未開始'
    print -r -- '構成: Astra(設計統括) | 小モデル(recon) | 中モデル(実装)'
    return 0
  fi

  if [[ "${1-}" == '--high' ]]; then
    go_effort=high
    shift
  fi

  if [[ "${1-}" == '--' ]]; then
    shift
  elif [[ "${1-}" == --* ]]; then
    print -u2 -r -- 'cxastrago: 不明なオプションです。--help を確認してください。'
    return 2
  fi

  go_user_args=("$@")

  if [[ ! -r "$go_base_file" || ! -s "$go_base_file" || ! -r "$go_mode_file" || ! -s "$go_mode_file" ]]; then
    print -u2 -r -- 'cxastrago: 必要な起動指示を読めません。起動を停止しました。'
    return 2
  fi

  go_base="$(<"$go_base_file")"
  go_mode="$(<"$go_mode_file")"

  if [[ -z "${go_base//[[:space:]]/}" || -z "${go_mode//[[:space:]]/}" ]]; then
    print -u2 -r -- 'cxastrago: 起動指示が空です。起動を停止しました。'
    return 2
  fi

  # Codex CLI は positional arg が唯一の入力口。
  # 役割定義（go_base + go_mode）を先頭に置き、依頼を末尾に明示的に分離して渡す。
  go_prompt="$go_base"$'\n\n'"$go_mode"
  if (( ${#go_user_args[@]} > 0 )); then
    go_prompt+=$'\n\n---\n今回のPOの依頼（以下が唯一の作業指示）:\n'
    go_prompt+="${go_user_args[*]}"
  fi

  print -u2 -r -- 'cxastrago: Astra を起動します。GO委任は有効化待ちです（期間未開始）。'
  print -u2 -r -- '構成: Astra(設計統括) | 小モデル(recon) | 中モデル(実装)'
  (
    builtin cd /Users/tanizawashingo/salesanchor || exit
    command codex --model gpt-6-astra \
      -c "model_reasoning_effort=\"$go_effort\"" \
      --approve-for-me \
      -c 'sandbox_workspace_write.network_access=true' \
      --search -- "$go_prompt"
  )
}

# >>> salesanchor-codex-environment managed block >>>
# Generated from the reviewed repository template. Re-run installer to update.
cxastrago() {
  emulate -L zsh
  local go_main_root=/Users/tanizawashingo/salesanchor
  local go_codex_home=/Users/tanizawashingo/.codex
  local go_role="${CXASTRAGO_ROLE:-astra}"
  local go_model
  local go_base_file
  local go_go_file=''
  local go_mode_file=''
  local go_adapter="${go_codex_home}/salesanchor/adapter.py"
  local go_role_gate="${go_codex_home}/salesanchor/role_gate.py"
  local go_user_hooks="${go_codex_home}/hooks.json"
  local go_project_hooks="${go_main_root}/.codex/hooks.json"
  local go_cw_guard="${go_main_root}/.codex/hooks/pre_tool_use_guard.py"
  local go_target="${go_main_root}"
  local go_effort=medium
  local go_base go_go='' go_mode='' go_prompt go_branch go_remote go_recorded
  local go_codex_bin="${CXASTRAGO_CODEX_BIN:-codex}"
  local -a go_user_args
  local -a go_model_args

  if [[ -v CXASTRAGO_MODEL ]]; then
    go_model="$CXASTRAGO_MODEL"
  else
    go_model='gpt-6-astra'
  fi

  case "$go_role:$go_model" in
    astra:gpt-6-astra)
      go_base_file="${go_codex_home}/prompts/salesanchor-designer.md"
      go_go_file="${go_codex_home}/prompts/salesanchor-astra-go.md"
      go_mode_file="${go_codex_home}/prompts/salesanchor-astra-sol.md"
      ;;
    lead:__LEAD_MODEL__)
      go_base_file="${go_codex_home}/prompts/salesanchor-lead.md"
      ;;
    sol:__WORKER_MODEL__)
      go_base_file="${go_codex_home}/prompts/salesanchor-sol.md"
      ;;
    *)
      print -u2 -r -- 'cxastrago: 許可されていない役割またはモデルです。起動を停止しました。'
      return 2
      ;;
  esac

  while (( $# > 0 )); do
    case "$1" in
      --help)
        print -r -- '使い方: cxastrago [--high] [--worktree PATH|-C PATH] [--] [依頼文]'
        print -r -- '状態確認: cxastrago --status'
        print -r -- '既定はSales Anchor本店。明示worktreeは登録・識別子・hooksを検査してCodex -Cで起動。'
        return 0
        ;;
      --status)
        print -r -- 'cxastrago: Astra=Planner/Architect | Sol=Research/recon/Generator/Evaluator'
        print -r -- 'lead=設計担当・GO・合流 | generator=作る係 | reviewer=審査役 | Luna/Haiku禁止'
        print -r -- 'GO委任は有効化待ち | 24時間の期間は未開始'
        return 0
        ;;
      --high)
        go_effort=high
        shift
        ;;
      --worktree|-C)
        if (( $# < 2 )); then
          print -u2 -r -- 'cxastrago: --worktree/-C には絶対パスが必要です。'
          return 2
        fi
        go_target="$2"
        shift 2
        ;;
      --)
        shift
        go_user_args=("$@")
        break
        ;;
      --*)
        print -u2 -r -- 'cxastrago: 不明なオプションです。--help を確認してください。'
        return 2
        ;;
      *)
        go_user_args=("$@")
        break
        ;;
    esac
  done

  if [[ "$go_target" != /* || ! -d "$go_target" ]]; then
    print -u2 -r -- 'cxastrago: 起動先は実在する絶対ディレクトリで指定してください。'
    return 2
  fi
  go_target="$(python3 -c 'import os,sys; print(os.path.realpath(sys.argv[1]))' "$go_target")" || return 2
  go_main_root="$(python3 -c 'import os,sys; print(os.path.realpath(sys.argv[1]))' "$go_main_root")" || return 2

  go_remote="$(git -C "$go_target" remote get-url origin 2>/dev/null)" || {
    print -u2 -r -- 'cxastrago: 起動先のoriginを確認できません。'
    return 2
  }
  if [[ "$go_remote" != *github.com/shingo-ops/salesanchor.git && "$go_remote" != *github.com:shingo-ops/salesanchor.git ]]; then
    print -u2 -r -- 'cxastrago: Sales Anchor以外のディレクトリは起動先にできません。'
    return 2
  fi

  if [[ "$go_target" != "$go_main_root" ]]; then
    if ! git -C "$go_main_root" worktree list --porcelain | awk '/^worktree / {print substr($0,10)}' | grep -Fx -- "$go_target" >/dev/null; then
      print -u2 -r -- 'cxastrago: Gitに登録されていないworktreeです。'
      return 2
    fi
    if [[ ! -r "$go_target/.worktree-id" ]]; then
      print -u2 -r -- 'cxastrago: .worktree-idのないworktreeでは起動しません。'
      return 2
    fi
    go_recorded="$(python3 -c 'import json,os,sys; print(os.path.realpath(json.load(open(sys.argv[1], encoding="utf-8"))["worktree_path"]))' "$go_target/.worktree-id" 2>/dev/null)" || {
      print -u2 -r -- 'cxastrago: .worktree-idを検証できません。'
      return 2
    }
    if [[ "$go_recorded" != "$go_target" ]]; then
      print -u2 -r -- 'cxastrago: .worktree-idの作業場所が起動先と一致しません。'
      return 2
    fi
  fi

  go_branch="$(git -C "$go_target" branch --show-current 2>/dev/null)"
  if [[ -z "$go_branch" ]]; then
    print -u2 -r -- 'cxastrago: detached HEADでは起動しません。'
    return 2
  fi

  local go_required
  for go_required in \
    "$go_target/AGENTS.md" \
    "$go_target/CLAUDE.md" \
    "$go_target/docs/STANDARD-WORKFLOW.md" \
    "$go_target/docs/ai-agents/executor-checklist.md" \
    "$go_adapter" "$go_role_gate" "$go_base_file" "$go_user_hooks" \
    "$go_project_hooks" "$go_cw_guard"; do
    if [[ ! -r "$go_required" || ! -s "$go_required" ]]; then
      print -u2 -r -- "cxastrago: 必要な起動ファイルを読めません: $go_required"
      return 2
    fi
  done

  if ! python3 - "$go_user_hooks" "$go_adapter" <<'PY'
import json, sys
hooks, adapter = sys.argv[1:]
data = json.load(open(hooks, encoding="utf-8"))
commands = [
    hook.get("command", "")
    for groups in data.get("hooks", {}).values()
    for group in groups
    for hook in group.get("hooks", [])
]
raise SystemExit(0 if sum(adapter in command for command in commands) == 3 else 1)
PY
  then
    print -u2 -r -- 'cxastrago: Codex adapter hooksが期待どおり3件登録されていません。'
    return 2
  fi

  # role_gate の登録が3件あることを確かめる。登録の件数では信頼の済みは分からない（信頼は Codex の起動画面か /hooks で済ませる）。
  if ! python3 - "$go_user_hooks" "$go_role_gate" <<'PY'
import json, sys
hooks, role_gate = sys.argv[1:]
data = json.load(open(hooks, encoding="utf-8"))
commands = [
    hook.get("command", "")
    for groups in data.get("hooks", {}).values()
    for group in groups
    for hook in group.get("hooks", [])
]
raise SystemExit(0 if sum(role_gate in command for command in commands) == 3 else 1)
PY
  then
    print -u2 -r -- 'cxastrago: role_gate hooksが期待どおり3件登録されていません。'
    return 2
  fi

  if ! python3 - "$go_project_hooks" "$go_cw_guard" <<'PY'
import json, sys
hooks, guard = sys.argv[1:]
data = json.load(open(hooks, encoding="utf-8"))
commands = [
    hook.get("command", "")
    for group in data.get("hooks", {}).get("PreToolUse", [])
    for hook in group.get("hooks", [])
    if group.get("matcher") in {"Bash", "apply_patch"}
]
expected = f'python3 "{guard}"'
raise SystemExit(0 if commands.count(expected) == 2 else 1)
PY
  then
    print -u2 -r -- 'cxastrago: Project guardのcanonical絶対参照を確認できません。'
    return 2
  fi

  go_base="$(<"$go_base_file")"
  if [[ -n "$go_go_file" ]]; then
    go_go="$(<"$go_go_file")"
  fi
  if [[ -n "$go_mode_file" ]]; then
    go_mode="$(<"$go_mode_file")"
  fi
  if [[ -z "${go_base//[[:space:]]/}" || ( -n "$go_go_file" && -z "${go_go//[[:space:]]/}" ) || ( -n "$go_mode_file" && -z "${go_mode//[[:space:]]/}" ) ]]; then
    print -u2 -r -- 'cxastrago: 起動指示が空です。'
    return 2
  fi
  go_prompt="$go_base"
  [[ -n "$go_go" ]] && go_prompt+=$'\n\n'"$go_go"
  [[ -n "$go_mode" ]] && go_prompt+=$'\n\n'"$go_mode"
  if (( ${#go_user_args[@]} > 0 )); then
    go_prompt+=$'\n\n---\n今回のPOの依頼（以下が唯一の作業指示）:\n'
    go_prompt+="${go_user_args[*]}"
  fi

  print -u2 -r -- "cxastrago: ${go_role}を起動します（cwd=$go_target, branch=$go_branch）。"
  print -u2 -r -- 'Luna/Haikuは禁止です。既存の設計・承認・関所を守ります。'
  go_model_args=()
  [[ -n "$go_model" ]] && go_model_args=(--model "$go_model")
  CXSA_ROLE="$go_role" command "$go_codex_bin" -C "$go_target" "${go_model_args[@]}" \
    -c "model_reasoning_effort=\"$go_effort\"" \
    --approve-for-me \
    -c 'sandbox_workspace_write.network_access=true' \
    --search -- "$go_prompt"
}
# <<< salesanchor-codex-environment managed block <<<
