# Sales Anchor専用のCodex起動入口。
# `cxsa <作業名>` は隔離worktreeを作り、検査済みの起動器へ渡す。
cxsa() {
  emulate -L zsh
  local cxsa_main_root='/Users/tanizawashingo/salesanchor'
  local cxsa_launcher='/Users/tanizawashingo/.codex/shell/cxastrago.zsh'
  local cxsa_last_worktree_file='/Users/tanizawashingo/.codex/salesanchor/last-worktree'
  local cxsa_worktree=''
  local cxsa_slug=''
  local cxsa_branch=''
  local cxsa_effort=''
  local cxsa_dry_run=0
  local cxsa_list=0
  local cxsa_existing=0
  local cxsa_handover="${cxsa_last_worktree_file:h}/claim_handover.py"
  local -a cxsa_user_args

  while (( $# > 0 )); do
    case "$1" in
      --help)
        print -r -- '使い方: cxsa [--high] [--] [依頼文]'
        print -r -- '        cxsa <英小文字の作業名> [--high] [--dry-run] [--] [依頼文]'
        print -r -- '        cxsa --worktree <絶対パス> [--high] [--dry-run] [--] [依頼文]'
        print -r -- '        cxsa --list   最近の作業場所を一覧します'
        print -r -- '引数なしでは、前回安全に開いたSales Anchor作業を、確かめてから再開します。'
        print -r -- '新しい作業は隔離した専用フォルダを作ってから開きます。'
        print -r -- '例: cxsa whatsapp-groups -- "WhatsAppグループを実装して"'
        return 0
        ;;
      --status)
        print -r -- 'cxsa: Sales Anchorの隔離worktree専用Codex起動入口（mainは既定にしません）'
        print -r -- 'cxsa: 役割=lead・モデル=__LEAD_MODEL__・係=generator(__WORKER_MODEL__)/reviewer(__REVIEWER_MODEL__)'
        return 0
        ;;
      --high) cxsa_effort='--high'; shift ;;
      --dry-run) cxsa_dry_run=1; shift ;;
      --list) cxsa_list=1; shift ;;
      --worktree|-C)
        if (( $# < 2 )); then
          print -u2 -r -- 'cxsa: --worktree には既存worktreeの絶対パスが必要です。'
          return 2
        fi
        cxsa_worktree="$2"; shift 2
        ;;
      --) shift; cxsa_user_args=("$@"); break ;;
      --*)
        print -u2 -r -- 'cxsa: 不明なオプションです。--help を確認してください。'
        return 2
        ;;
      *)
        if [[ -n "$cxsa_worktree" || -n "$cxsa_slug" ]]; then
          cxsa_user_args=("$@"); break
        fi
        cxsa_slug="$1"; shift
        ;;
    esac
  done

  if [[ -n "$cxsa_worktree" && -n "$cxsa_slug" ]]; then
    print -u2 -r -- 'cxsa: 作業名と --worktree は同時に指定できません。'
    return 2
  fi
  if [[ ! -r "$cxsa_launcher" || ! -s "$cxsa_launcher" ]]; then
    print -u2 -r -- 'cxsa: 安全なCodex起動器を読めません。起動を停止しました。'
    return 2
  fi

  if (( cxsa_list )); then
    zmodload zsh/stat zsh/datetime 2>/dev/null
    local cxsa_dir cxsa_b cxsa_t cxsa_o
    local -a cxsa_dirs
    cxsa_dirs=( ${HOME}/worktrees/salesanchor/*(/Nom) )
    cxsa_dirs=( ${^cxsa_dirs}(N) )
    local cxsa_n=0
    for cxsa_dir in "${cxsa_dirs[@]}"; do
      [[ -r "$cxsa_dir/.worktree-id" ]] || continue
      (( cxsa_n++ >= 10 )) && break
      cxsa_b="$(git -C "$cxsa_dir" branch --show-current 2>/dev/null)"
      cxsa_t="$(zstat +mtime "$cxsa_dir/.worktree-id" 2>/dev/null)"
      cxsa_o="$(python3 -c 'import json,sys
try:
    c=json.load(open(sys.argv[1])).get(sys.argv[2]) or {}
    print("今のタブ" if c.get("session")==sys.argv[3] else ("別のタブ" if c else "札なし"))
except Exception:
    print("不明")' "$cxsa_main_root/.claude-pipeline/claims.json" "$cxsa_b" "$TERM_SESSION_ID" 2>/dev/null)"
      print -r -- "${cxsa_b}  $(strftime '%m/%d %H:%M' "$cxsa_t")  札: ${cxsa_o}  ${cxsa_dir}"
    done
    return 0
  fi

  if [[ -z "$cxsa_worktree" && -z "$cxsa_slug" ]]; then
    if [[ ! -r "$cxsa_last_worktree_file" ]]; then
      print -u2 -r -- 'cxsa: 再開する作業がまだありません。最初だけ cxsa <作業名> を指定してください。'
      return 2
    fi
    cxsa_worktree="$(<"$cxsa_last_worktree_file")"
    if [[ -z "$cxsa_worktree" ]]; then
      print -u2 -r -- 'cxsa: 前回の作業場所が空です。最初だけ cxsa <作業名> を指定してください。'
      return 2
    fi
    if [[ -d "$cxsa_worktree" ]] && (( ! cxsa_dry_run )); then
      local cxsa_prev_branch cxsa_prev_time cxsa_reply
      zmodload zsh/stat zsh/datetime 2>/dev/null
      cxsa_prev_branch="$(git -C "$cxsa_worktree" branch --show-current 2>/dev/null)"
      cxsa_prev_time="$(strftime '%m/%d %H:%M' "$(zstat +mtime "$cxsa_worktree/.worktree-id" 2>/dev/null)" 2>/dev/null)"
      print -n -r -- "前回の作業: ${cxsa_prev_branch}（最終更新 ${cxsa_prev_time}）。開きますか [Y/n] "
      read -r cxsa_reply
      if [[ "$cxsa_reply" == [nN]* ]]; then
        print -r -- 'cxsa --list で最近の作業場所を確かめ、cxsa --worktree <パス> で開いてください。'
        return 1
      fi
    fi
  fi

  if [[ -n "$cxsa_slug" ]]; then
    if [[ ! "$cxsa_slug" =~ '^[a-z0-9]+([a-z0-9-]*[a-z0-9]+)?$' ]]; then
      print -u2 -r -- 'cxsa: 作業名は英小文字・数字・ハイフンだけで指定してください。'
      return 2
    fi
    cxsa_branch="release/${cxsa_slug}"
    cxsa_worktree="/Users/tanizawashingo/worktrees/salesanchor/release-${cxsa_slug}"
    if (( cxsa_dry_run )); then
      print -r -- "cxsa: 作成予定 branch=${cxsa_branch}"
      print -r -- "cxsa: 起動予定 cwd=${cxsa_worktree}"
    elif [[ -r "$cxsa_worktree/.worktree-id" ]]; then
      cxsa_existing=1
    else
      (builtin cd "$cxsa_main_root" && bash scripts/new-worktree.sh "$cxsa_branch") || return
    fi
  fi

  if (( cxsa_dry_run )); then
    print -r -- "cxsa: 検査予定 cwd=${cxsa_worktree}"
    print -r -- 'cxsa: 役割=lead・モデル=__LEAD_MODEL__・係=generator(__WORKER_MODEL__)/reviewer(__REVIEWER_MODEL__)'
    print -r -- 'cxsa: Codexは起動しません。'
    return 0
  fi

  # 既存の作業場所を開く道では、起動前に札の持ち主を確かめ、必要なら確認のうえ引き継ぐ。
  if [[ -z "$cxsa_slug" || "$cxsa_existing" == 1 ]]; then
    python3 "$cxsa_handover" --worktree "$cxsa_worktree" --owner "${TERM_SESSION_ID:-}" || return
  fi

  # 起動先の最終的な安全検査は cxastrago が行う。この記録は次回の再開先だけに使う（引き継ぎが通った後にだけ書く）。
  if [[ -d "$cxsa_worktree" && -r "$cxsa_worktree/.worktree-id" ]]; then
    print -r -- "$cxsa_worktree" > "$cxsa_last_worktree_file" || {
      print -u2 -r -- 'cxsa: 前回の作業場所を記録できません。起動を停止しました。'
      return 2
    }
  fi

  source "$cxsa_launcher" || return
  if [[ -n "$cxsa_effort" ]]; then
    CXASTRAGO_ROLE=lead CXASTRAGO_MODEL='__LEAD_MODEL__' cxastrago --worktree "$cxsa_worktree" "$cxsa_effort" -- "${cxsa_user_args[*]}"
  else
    CXASTRAGO_ROLE=lead CXASTRAGO_MODEL='__LEAD_MODEL__' cxastrago --worktree "$cxsa_worktree" -- "${cxsa_user_args[*]}"
  fi
}
