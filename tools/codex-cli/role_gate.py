#!/usr/bin/env python3
"""Codex 用の合流の見張り role_gate（設計: docs/handoff/codex-solo-dev/design.md §4-7）。

標準入力の JSON（Codex の hook の入力）を読み、事件の名前で3つに分ける。
1. SubagentStop（審査役 reviewer）: 最後の行が「VERDICT: APPROVE|REVISE on <40桁sha> PR #<番号> repo shingo-ops/salesanchor」
   なら review-verdicts.jsonl に1行足す。ほかは何も書かない。
2. PreToolUse Bash: 合流の道の名前が元の文字に1つでも出たら、決まった3つの形（形1 salesanchor の合流・
   形2 ほかのリポジトリの単独の合流・形3 読むだけ）以外は全部止める。形1は審査役の APPROVE の記録・今の HEAD・
   確かめ（CI）が全部そろったときだけ通す。名前の出ない命令は gate.py（Claude 側の見張り）の網にも掛ける。
3. PreToolUse apply_patch: 見張りの置き場・hooks.json・審査役の決まりへの書き込みを止め、設計担当本人は docs/ と
   .claude-pipeline/ の外へ書けない。審査役は何も書けない。
止めるときは adapter.py と同じ permissionDecision: deny の形を返す。止めの理由は必ず「role_gate:」で始める。
gate.py は自分と同じフォルダの review_gate_detect.py として読む（試験では --gate か環境の値 ROLE_GATE_DETECT で差し替える）。
標準ライブラリのみ。本物の gh は --gh で差し替えられる。
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

M = "merge"
SALES = "shingo-ops/salesanchor"
READ_FIRST = {"cat", "head", "tail", "grep", "wc", "diff", "stat", "file"}
GUARD = ["role_gate", "review-verdicts", M + "-gate.jsonl", "review_gate_detect",
         ".codex/salesanchor", ".codex/sessions", ".codex/hooks.json"]
REDIR = re.compile(r"\d*[<>]&\d*-?|&>>?|>\|")
SPLIT = re.compile(r"[;&|()\n`{}]")
SHA = re.compile(r"^[0-9a-f]{40}$")
REPO = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
DIGITS = re.compile(r"^[0-9]+$")
VERDICT_LINE = re.compile(
    r"^VERDICT: (APPROVE|REVISE) on ([0-9a-f]{40}) PR #([0-9]+) repo shingo-ops/salesanchor$")

gate: Any = None  # review_gate_detect.py（gate.py の写し）。load_gate で入れる

STOP_TEXT = (
    "role_gate: 合流の道の名前（gh pr " + M + "・gh-pr-" + M + "-safe・check-pr-" + M
    + "-ready・aeon-release・pulls/…/" + M + "・graphql）を含む命令は、決まった3つの形だけ通します。"
    "①salesanchor の合流は `gh pr " + M + " N --repo shingo-ops/salesanchor --" + M
    + " --match-head-commit <40桁>` だけを、後ろに何も付けずに流す "
    "②ほかのリポジトリの合流は `--repo` を付けてそれだけを流す "
    "③読むだけなら cat・head・tail・grep・wc・diff・stat・file か git add・diff・log・show を、"
    "区切り・括弧・`$(` を付けずに流す。PR の題・本文・コメント・commit の文にこれらの語を書くときは、"
    "Write で作ったファイルを `--body-file`・`-F` で渡し、題には語 " + M + " を単独で書かない"
)


# ---------------------------------------------------------------- 名前の網（台本 role_gate_sim と同じ判定）

STRPFX = re.compile(r"(?<![A-Za-z0-9_])(?:[rRbBuUfF]|[rR][bBfF]|[bBfF][rR])(?=\\*['\"])")
ESC = re.compile(r"\\[ntr]")


def norm(cmd, pfx=False, esc=False):
    t = cmd.replace("\\\n", " ")
    if esc:
        t = ESC.sub(" ", t)
    if pfx:
        t = STRPFX.sub("", t)
    for ch in "'\"\\":
        t = t.replace(ch, "")
    return t.lower()


def norm_joined(cmd, pfx=False, esc=False):
    t = cmd.replace("\\\n", "")
    if esc:
        t = ESC.sub(" ", t)
    if pfx:
        t = STRPFX.sub("", t)
    for ch in "'\"\\":
        t = t.replace(ch, "")
    return t.lower()


def norms(cmd):
    """ならした文字・つないだ文字 × 前置きの字を消す/消さない × \\n 等を空白にする/しない の8つ。"""
    return {f(cmd, p, e) for f in (norm, norm_joined) for p in (False, True) for e in (False, True)}


SUB = "_sub_"


def collapse(t):
    """$(…)・`…`・${…} を内側から順に1語 _sub_ に縮める。中身は別の文として返す。"""
    inner = []
    changed = True
    while changed:
        changed = False
        i = t.find("$(")
        while i != -1:
            depth, j = 0, i + 1
            nested = False
            while j < len(t):
                if t.startswith("$(", j) and j != i:
                    nested = True
                    break
                if t[j] == "(":
                    depth += 1
                elif t[j] == ")":
                    depth -= 1
                    if depth == 0:
                        break
                j += 1
            if nested:
                i = t.find("$(", i + 2)
                continue
            if j >= len(t):
                break
            inner.append(t[i + 2:j])
            t = t[:i] + SUB + t[j + 1:]
            changed = True
            break
        m = re.search(r"`([^`]*)`", t)
        if m:
            inner.append(m.group(1))
            t = t[:m.start()] + SUB + t[m.end():]
            changed = True
        m = re.search(r"\$\{([^{}]*)\}", t)
        if m:
            inner.append(m.group(1))
            t = t[:m.start()] + SUB + t[m.end():]
            changed = True
    return t, inner


WORDSEP = re.compile(r"[\s,\[\]=<>!{}+.]+")
FOLD = re.compile(r"([,\[(])[ \t]*\n")


def hits_one(n):
    hits = []
    n = FOLD.sub(r"\1 ", n)
    for w in ["gh-pr-" + M + "-safe", "check-pr-" + M + "-ready", "aeon-release"]:
        if w in n:
            hits.append(w)
    if re.search(r"pulls/\S*" + M, n):
        hits.append("pulls/…/" + M)
    if re.search(r"repos/\S*/" + M + r"s\b", n):
        hits.append("repos/…/" + M + "s")
    if (M + "pullrequest") in n or ("enablepullrequestauto" + M) in n:
        hits.append("graphql mutation")
    if ("graphql" in n or "api.github.com" in n) and M in n:
        hits.append("graphql/api")
    for frag in re.split(r"[;&|()\n`]", REDIR.sub(" ", n)):
        ws = [w.lstrip("$").rsplit("/", 1)[-1] for w in WORDSEP.split(frag) if w]
        if "pr" in ws and M in ws[ws.index("pr") + 1:]:
            hits.append("pr…" + M)
        if "gh" in ws and "alias" in ws[ws.index("gh") + 1:]:
            hits.append("gh alias")
    return hits


REDIR_TOK = re.compile(r"[<>&]*[<>][<>&]*")


def tok_hits(cmd):
    """⑤: gate.tokenize の語（引用符の中は1語）を区切りの語で切り、語 pr の後ろに語 merge。shell の -c の引数にも掛ける。"""
    return _tok(cmd, 0)


def _tok(cmd, depth):
    hits = []
    if depth > 5:
        return hits
    for c in {cmd, cmd.replace("\\\n", "")}:
        c = gate.strip_heredocs(c, True)[0]
        try:
            toks = gate.tokenize(c)
        except Exception:
            continue
        seg = []
        for i, t in enumerate(toks):
            if (re.fullmatch(r"-[A-Za-z]*c[A-Za-z]*", t) and i + 1 < len(toks)
                    and any(gate.base(x) in gate.SHELLS for x in toks[max(0, i - 3):i])):
                hits += _tok(toks[i + 1], depth + 1)
        for t in toks + [";"]:
            if REDIR_TOK.fullmatch(t):
                continue
            if gate.is_punct(t):
                ws = [w.lower().rsplit("/", 1)[-1] for w in seg]
                if "pr" in ws and M in ws[ws.index("pr") + 1:]:
                    hits.append("語 pr…" + M)
                seg = []
            else:
                seg.append(t)
    return hits


# ⑥ 切らずに全体で見る。読む命令だけで始まる文には掛けず、ほかは全部に掛ける。
SAFE_START = {"gh", "git", "grep", "cat", "head", "tail", "wc", "diff", "ls", "cd", "echo", "printf",
              "test", "jq", "sort", "uniq", "cut", "tr", "mkdir", "touch", "cp", "mv", "true", "false",
              "stat", "file", "basename", "dirname", "realpath", "pwd", "date"}
SEG6 = re.compile(r"[;&|()\n`{}]")
KW = {"if", "then", "else", "elif", "do", "while", "until", "time", "!"}
_PRE = r"(?:(?:env|timeout[ \t]+[0-9]+[a-z]?|[a-z_][a-z0-9_]*=[^\s;&|()`]*|(?:bash|sh|zsh)[ \t]+-[a-z]*c)[ \t]+)*"
GITMERGE = re.compile(r"(^|[;&|(\n`{]|(?<![a-z0-9_-])(?:then|else|elif|do|if|while|until|time|!))([ \t]*)" + _PRE
                      + r"git(([ \t]+-[cC][ \t]+(\$\([^()]*\)|[^\s;&|()`]+))"
                      r"|([ \t]+--?[a-z][a-z-]*(=[^\s;&|()`]+)?))*[ \t]+" + M
                      + r"(?![a-z0-9_-])(?P<tail>[^;&|\n()`$,]*)")
WHOLE_PR = re.compile(r"(?<![a-z0-9_-])pr(?![a-z0-9_])")
WHOLE_M = re.compile(r"(?<![a-z0-9_-])" + M + r"(?![a-z0-9_-])")
WHOLE_API = re.compile(r"(?<![a-z0-9_-])gh(?![a-z0-9_-]).*(?<![a-z0-9_-])api(?![a-z0-9_-]).*pulls/.*/"
                       + M + r"(?![a-z0-9_])", re.S)
WHOLE_GH = re.compile(r"(?<![a-z0-9_-])gh(?![a-z0-9_-])")
WHOLE_APIW = re.compile(r"(?<![a-z0-9_-])api(?![a-z0-9_-])")
WHOLE_PATH = re.compile(r"pulls/.*/" + M + r"(?![a-z0-9_])|repos/.*/" + M + r"s(?![a-z0-9_])", re.S)
SEP_RE = re.compile(r"[;&|]")
WORD_PULLS = re.compile(r"(?<![a-z0-9_-])pulls(?![a-z0-9_-])")
WORD_REPOS = re.compile(r"(?<![a-z0-9_-])repos(?![a-z0-9_-])")
WORD_MERGES = re.compile(r"(?<![a-z0-9_-])" + M + r"s(?![a-z0-9_-])")
GIT_READ_STMT = re.compile(
    r"(^|[;&|()\n`])[ \t]*git[ \t]+(?:-C[ \t]+[^\s;&|()`]+[ \t]+)?(?:add|diff|status|log|show|commit)\b[^;&|()\n`]*")
REDIR16 = r"\d*[<>]&(?:\d+-?|-)"


def _drop_git(mo):
    if re.match(r"[ \t]*(?:\|(?!\|)|&>)", mo.string[mo.end():]):
        return mo.group(0)
    if ">" in mo.group(0):
        return mo.group(0)
    return mo.group(1)


def _base(name):
    return name.rsplit("/", 1)[-1]


def _quote_open(s):
    q = None
    for ch in s:
        if q:
            if ch == q:
                q = None
        elif ch in "'\"":
            q = ch
    return q is not None


def _used_elsewhere(target, cmd, line):
    rest = cmd.replace(line, "", 1)
    rest = re.sub(REDIR16, " ", rest)
    rest = GIT_READ_STMT.sub(_drop_git, rest)
    return _base(target) in rest


def _safe_heredoc(line, m, cmd):
    """<< を受け取る命令ごとに、本文を外してよいとき True（A: git commit・B: cat でファイルへ・C: tee でファイルへ）。"""
    if not m.group(2) or ">(" in line or "<(" in line:
        return False
    head = line[:m.start()]
    pre = SEP_RE.split(head)[-1]
    after = re.sub(REDIR16, " ", line[m.end():])
    pm = SEP_RE.search(after)
    post = after[:pm.start()] if pm else after
    nxt = after[pm.start()] if pm else ""
    if "$(" in post or "`" in post or "`" in pre:
        return False
    GC = r"\s*git\s+(?:-C\s+[^\s$`;&|]+\s+)?commit\b[^$`]*"
    if nxt != "|" and (re.fullmatch(GC, pre) or re.fullmatch(GC + r"\"?\$\(\s*cat\s*", pre)):
        return True
    if "$(" in pre:
        return False
    seg = pre + " " + post
    if re.match(r"\s*cat\s*$|\s*cat\s*>>?\s*(\S+)\s*$", pre):
        if nxt == "|" or re.search(r"(?<![0-9&<>])[0-9]+>|&>", seg):
            return False
        t = re.search(r"(?<![0-9&<>])>>?\s*([^\s>(&|;]+)", seg)
        if not t or "$" in t.group(1):
            return False
        return not _used_elsewhere(t.group(1), cmd, line)
    mt = re.fullmatch(r"\s*tee\s+(-a\s+)?([^\s|;&>]+)\s*", pre)
    if mt and nxt != "|":
        if "$" in mt.group(2):
            return False
        return not _used_elsewhere(mt.group(2), cmd, line)
    return False


def strip_safe_heredocs(cmd):
    """1行の heredoc を1つずつ決め、外してよい物の本文だけ外す。"""
    lines = cmd.split("\n")
    out, shell, i = [], [], 0
    while i < len(lines):
        line = lines[i]
        out.append(line)
        shell.append(line)
        i += 1
        for m in gate.HEREDOC_RE.finditer(line):
            before = "\n".join(shell[:-1] + [line[:m.start()]])
            if _quote_open(before) and not re.search(r"\"\$\(\s*cat\s*$", line[:m.start()]):
                continue
            tag, dash = m.group(3), m.group(1)
            found = None
            for j in range(i, len(lines)):
                cand = lines[j].lstrip("\t") if dash else lines[j]
                if cand.rstrip("\r") == tag:
                    found = j
                    break
            if found is None:
                continue
            if not _safe_heredoc(line, m, cmd):
                out.extend(lines[i:found + 1])
            else:
                out.append(tag)
            i = found + 1
    return "\n".join(out)


def _needs6(n):
    if any(s in n for s in ("$(", "`", "<(", ">(", "<<")):
        return True
    n = REDIR.sub(" ", n)
    for seg in SEG6.split(n):
        ws = [w for w in WORDSEP.split(seg) if w]
        while ws and ws[0] in KW:
            ws = ws[1:]
        if ws and ws[0].rsplit("/", 1)[-1] not in SAFE_START:
            return True
    return False


TAILWORD = re.compile(r"(?<![a-z0-9_-])(?:gh|pr|api|pulls|repos)(?![a-z0-9_-])")


def _drop_gm(mo):
    tail = mo.group("tail")
    if TAILWORD.search(tail):
        return mo.group(1) + " git_m " + tail
    return mo.group(1) + " git_m "


def whole_hits(cmd):
    hits = []
    s = strip_safe_heredocs(cmd)
    for n in norms(s):
        if not _needs6(n):
            continue
        if WHOLE_API.search(n):
            hits.append("全体 gh api pulls…/" + M)
        if WHOLE_GH.search(n) and WHOLE_APIW.search(n) and WHOLE_PATH.search(n):
            hits.append("全体 gh+api+道")
        t = GITMERGE.sub(_drop_gm, n)
        if WHOLE_GH.search(t) and WHOLE_APIW.search(t):
            pw, rw = WORD_PULLS.search(t), WORD_REPOS.search(t)
            if (pw and WHOLE_M.search(t, pw.end())) or (rw and WORD_MERGES.search(t, rw.end())):
                hits.append("全体 語 gh+api+pulls…" + M)
        p = WHOLE_PR.search(t)
        if p and WHOLE_M.search(t, p.end()):
            hits.append("全体 pr…" + M)
    return hits


def unbalanced(outer):
    d = 0
    for ch in outer:
        if ch == "(":
            d += 1
        elif ch == ")":
            d -= 1
            if d < 0:
                return True
    return d != 0 or "$(" in outer


def sub_whole(n):
    """縮めたあとに括弧の対が取れないときは、切らずに全体で語 pr の後ろに語 merge を見る（元の文字に $( が在るときだけ）。"""
    if "$(" not in n:
        return []
    outer, _ = collapse(n)
    if not unbalanced(outer):
        return []
    ws = [w.lstrip("$").rsplit("/", 1)[-1] for w in re.split(r"[\s,\[\]=<>!{}+.;&|()`]+", n) if w]
    if "pr" in ws and M in ws[ws.index("pr") + 1:]:
        return ["置き換えあり pr…" + M]
    return []


def name_hits(cmd):
    """合流の道の名前の網。当たった名前の一覧（空なら名前は出ていない）。"""
    hits = []
    for n0 in norms(cmd):
        outer, inner = collapse(n0)
        for t in [outer] + inner:
            hits += hits_one(t)
        hits += sub_whole(n0)
        for part in re.split(r"[;&|\n]", FOLD.sub(r"\1 ", n0)):
            if re.search(r"(?<![a-z0-9_-])gh(?![a-z0-9_-]).*(?<![a-z0-9_-])api(?![a-z0-9_-]).*pulls/.*/"
                         + M + r"(?![a-z0-9_])", part):
                hits.append("gh api pulls…/" + M)
    hits += tok_hits(cmd)
    hits += whole_hits(cmd)
    return sorted(set(hits))


def single(cmd):
    """単独の命令なら語の並び、そうでなければ None。"""
    if "$(" in cmd or "`" in cmd or "\n" in cmd or "<(" in cmd or ">(" in cmd or "$'" in cmd or "\\\n" in cmd:
        return None
    try:
        toks = gate.tokenize(cmd)
    except Exception:
        return None
    if any(gate.is_punct(t) for t in toks):
        return None
    return toks


def classify(toks):
    """3つの形のどれか。形1: ("form1", 番号, sha)・形2: ("form2", 番号, 持ち主/名前)・形3: ("form3",)。当たらなければ None。"""
    if toks and gate.base(toks[0]) == "gh" and toks[1:3] == ["pr", M]:
        r = toks[3:]
        if (len(r) == 6 and DIGITS.match(r[0]) and r[1:3] == ["--repo", SALES]
                and r[3:5] == ["--" + M, "--match-head-commit"] and SHA.match(r[5])):
            return ("form1", int(r[0]), r[5])
        if (len(r) >= 3 and DIGITS.match(r[0]) and r[1] == "--repo" and REPO.match(r[2])
                and r[2].lower() != SALES
                and all(x in ("--" + M, "--squash", "--rebase", "--delete-branch") for x in r[3:])):
            return ("form2", int(r[0]), r[2])
        return None
    if toks and toks[0] in READ_FIRST:
        return ("form3",)
    if len(toks) >= 2 and toks[0] == "git" and toks[1] in ("add", "diff", "log", "show"):
        return ("form3",)
    return None


# ---------------------------------------------------------------- 設定・記録・出力

@dataclass
class Config:
    state_dir: Path
    gh: str | None = None
    gate_path: Path | None = None


def deny_output(reason: str) -> dict[str, Any]:
    return {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": reason,
        }
    }


def event_name(event: Mapping[str, Any]) -> str:
    value = event.get("hook_event_name", event.get("hookEventName", ""))
    if isinstance(value, str):
        return value.lower().replace("_", "")
    return ""


def now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def append_jsonl(path: Path, row: Mapping[str, Any]) -> None:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    try:
        os.write(fd, (json.dumps(row, ensure_ascii=False) + "\n").encode("utf-8"))
    finally:
        os.close(fd)


def load_gate(path: Path | str | None) -> Any:
    """gate.py の写しを読む。読めなければ None。"""
    if not path:
        return None
    try:
        spec = importlib.util.spec_from_file_location("review_gate_detect", str(path))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    except Exception:
        return None


def default_gate_path() -> Path:
    return Path(os.environ.get("ROLE_GATE_DETECT") or Path(__file__).resolve().parent / "review_gate_detect.py")


def role_of(event: Mapping[str, Any], environ: Mapping[str, str]) -> str:
    return environ.get("CXSA_ROLE", "")


def is_lead(event: Mapping[str, Any], environ: Mapping[str, str]) -> bool:
    return environ.get("CXSA_ROLE", "") == "lead" and not event.get("agent_id")


def log_gate(cfg: Config, event: Mapping[str, Any], environ: Mapping[str, str], kind: str,
             decision: str, reason: str, pr: Any = None, sha: Any = None) -> None:
    row = {
        "time": now_iso(),
        "session_id": event.get("session_id"),
        "role": environ.get("CXSA_ROLE", ""),
        "agent_id": event.get("agent_id"),
        "kind": kind,
        "pr": pr,
        "sha": sha,
        "decision": decision,
        "reason": reason,
    }
    try:
        append_jsonl(cfg.state_dir / (M + "-gate.jsonl"), row)
    except OSError:
        pass


# ---------------------------------------------------------------- 1. SubagentStop

def record_verdict(cfg: Config, event: Mapping[str, Any]) -> None:
    if event.get("agent_type") != "reviewer":
        return
    text = event.get("last_assistant_message")
    if not isinstance(text, str):
        return
    lines = [x for x in text.splitlines() if x.strip()]
    if not lines:
        return
    found = VERDICT_LINE.match(lines[-1])
    if not found:
        return
    transcript = event.get("agent_transcript_path")
    if not isinstance(transcript, str) or not transcript or not os.path.isfile(transcript):
        return
    verdict, sha, pr = found.groups()
    append_jsonl(cfg.state_dir / "review-verdicts.jsonl", {
        "time": now_iso(),
        "session_id": event.get("session_id"),
        "agent_id": event.get("agent_id"),
        "agent_transcript_path": transcript,
        "verdict": verdict,
        "sha": sha,
        "pr": int(pr),
    })


# ---------------------------------------------------------------- 2. PreToolUse Bash

def under(path: str, root: str) -> bool:
    try:
        return os.path.commonpath((path, root)) == root
    except ValueError:
        return False


def latest_verdict(cfg: Config, n: int) -> dict[str, Any] | None:
    found = None
    try:
        text = (cfg.state_dir / "review-verdicts.jsonl").read_text(encoding="utf-8")
    except OSError:
        return None
    for line in text.splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict) and row.get("pr") == n:
            found = row
    return found


def check_form1(cfg: Config, n: int, sha: str, cwd: str) -> str | None:
    """形1の照らし合わせ（§4-7 の (f)）。止めるときは理由、通すときは None。"""
    view = gate.gh_view(n, SALES, cwd)
    if view is None:
        return "role_gate: PR #%d の HEAD を gh で確認できないため止めます（再実行してください）。" % n
    head, owner, repo = view
    if ("%s/%s" % (owner, repo)).lower() != SALES:
        return "role_gate: PR #%d は %s/%s の PR と gh が答えたため止めます（salesanchor の合流の形ではありません）。" % (
            n, owner, repo)
    if sha != head:
        return "role_gate: --match-head-commit の sha が今の HEAD %s と違うため止めます。" % head
    row = latest_verdict(cfg, n)
    need = "審査役（reviewer）を呼んで APPROVE をもらってください。"
    if row is None:
        return "role_gate: PR #%d の審査役の記録がありません。%s" % (n, need)
    if row.get("verdict") != "APPROVE" or row.get("sha") != head:
        return "role_gate: PR #%d の最新の記録が今の HEAD の APPROVE ではありません。%s" % (n, need)
    transcript = row.get("agent_transcript_path")
    sessions = os.path.realpath(os.path.expanduser("~/.codex/sessions"))
    if not isinstance(transcript, str) or not under(os.path.realpath(transcript), sessions):
        return "role_gate: 審査役の会話の記録が ~/.codex/sessions/ の下にないため止めます。%s" % need
    try:
        body = Path(transcript).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return "role_gate: 審査役の会話の記録のファイルが読めないため止めます。%s" % need
    if "VERDICT: APPROVE on %s PR #%d" % (head, n) not in body:
        return "role_gate: 審査役の会話の記録に同じ VERDICT の行がないため止めます。%s" % need
    checks = gate.gh_checks(n, owner, repo, cwd)
    if checks is None:
        return "role_gate: PR #%d の確かめ（CI）の一覧を gh で読めないため止めます。" % n
    bad = ["%s(%s)" % (name, bucket) for name, bucket in checks if bucket not in ("pass", "skipping")]
    if bad:
        return "role_gate: PR #%d の確かめ（CI）が緑でないため止めます: %s" % (n, "、".join(bad))
    comments = gh_comment_bodies(n, owner, repo, cwd)
    if comments is None:
        return "role_gate: PR #%d のコメントを gh で読めないため止めます（再実行してください）。" % n
    if not any(body.startswith("確認済み：") and head in body for body in comments):
        return "role_gate: PR #%d に今の HEAD の「確認済み：」のコメントがないため止めます。" % n
    return None


def gh_comment_bodies(n: int, owner: str, repo: str, wd: str) -> list[str] | None:
    """PR のコメント本文の一覧。読めないときは None（gate.gh_view と同じ呼び方・待ち時間60秒）。"""
    if not os.path.isdir(wd):
        return None
    cmd = [gate.gh_path(), "pr", "view", str(n), "--json", "comments", "--repo", "%s/%s" % (owner, repo)]
    try:
        r = subprocess.run(cmd, cwd=wd, capture_output=True, text=True, timeout=60)
        if r.returncode != 0:
            return None
        found = json.loads(r.stdout).get("comments")
        if not isinstance(found, list):
            return None
        return [c["body"] for c in found if isinstance(c, dict) and isinstance(c.get("body"), str)]
    except Exception:
        return None


def decide_bash(event: Mapping[str, Any], cfg: Config, environ: Mapping[str, str]) -> dict[str, Any] | None:
    tool_input = event.get("tool_input")
    if not isinstance(tool_input, Mapping) or not isinstance(tool_input.get("command"), str):
        return deny_output("role_gate: Bash の入力が読めないため止めます。")
    cmd = tool_input["command"]
    cwd = tool_input.get("workdir") or event.get("cwd") or os.getcwd()
    if cfg.gh:
        os.environ["REVIEW_GATE_GH"] = cfg.gh

    def stop(kind, reason, pr=None, sha=None, log=True):
        if log:
            log_gate(cfg, event, environ, kind, "deny", reason, pr, sha)
        return deny_output(reason)

    all_norms = norms(cmd)
    # (a) 見張りの語
    for w in GUARD:
        if any(w in x for x in all_norms):
            return stop("watch", "role_gate: 見張りの記録・台本・登録には触れません（%s）。" % w)
    if any("install.sh" in x and "--restore" in x for x in all_norms):
        return stop("watch", "role_gate: 見張りの登録を外す install.sh --restore は流せません。")
    # (b) 名前の付け替え
    if any("gh_repo=" in x or "gh_host=" in x for x in all_norms):
        return stop("rename", "role_gate: GH_REPO / GH_HOST の代入は止めます（gh の照合先が変わるため）。")
    # (c) eval
    if any(re.search(r"(^|[^a-z0-9_-])eval([^a-z0-9_-]|$)", x) and M in x for x in all_norms):
        return stop("eval", "role_gate: " + M + " を含む eval は止めます。")
    # gate.py が読めないとき
    if gate is None:
        if M in cmd.lower():
            return stop("load", "role_gate: gate.py（review_gate_detect.py）を読めないため、" + M + " を含む命令は止めます。")
        return None
    # (d) 合流の道の名前
    hits = name_hits(cmd)
    if hits:
        toks = single(cmd)
        form = classify(toks) if toks else None
        label = ",".join(hits)
        if form is None:
            return stop("name", STOP_TEXT + "（当たった名前: %s）" % label)
        if form[0] == "form3":
            log_gate(cfg, event, environ, "form3", "allow", "role_gate: 読むだけの形")
            return None
        if form[0] == "form2":
            _, n, repo = form
            view = gate.gh_view(n, repo, cwd)
            if view is None:
                return stop("form2", "role_gate: PR #%d の持ち主・名前を gh で確認できないため止めます。" % n, n)
            if ("%s/%s" % (view[1], view[2])).lower() == SALES:
                return stop("form2", "role_gate: gh が salesanchor の PR と答えたため、形2としては通しません。" + STOP_TEXT, n)
            log_gate(cfg, event, environ, "form2", "allow", "role_gate: ほかのリポジトリの合流", n, view[0])
            return None
        _, n, sha = form
        reason = check_form1(cfg, n, sha, cwd)
        if reason:
            return stop("form1", reason, n, sha)
        log_gate(cfg, event, environ, "form1", "allow", "role_gate: 審査役の APPROVE と一致", n, sha)
        return None
    # (g) 名前の出ない命令の網
    n = norm(cmd)
    if any(w in n for w in (M, "review-gate", "review_gate")):
        ctx = gate.Ctx(cmd)
        try:
            gate.analyze(cmd, cwd, 0, ctx, True, False)
        except gate.Block as exc:
            return stop("gate", "role_gate: %s。" % exc + STOP_TEXT)
        except Exception as exc:
            return stop("gate", "role_gate: 内部エラー（%s）のため止めます。" % type(exc).__name__)
        if ctx.checks:
            return stop("gate", "role_gate: 名前の網の外で合流が見つかったため止めます。" + STOP_TEXT)
    return None


# ---------------------------------------------------------------- 3. PreToolUse apply_patch

def load_adapter():
    spec = importlib.util.spec_from_file_location("adapter", str(Path(__file__).resolve().parent / "adapter.py"))
    module = importlib.util.module_from_spec(spec)
    sys.modules.setdefault("adapter", module)
    spec.loader.exec_module(module)
    return module


def decide_patch(event: Mapping[str, Any], cfg: Config, environ: Mapping[str, str]) -> dict[str, Any] | None:
    tool_input = event.get("tool_input")
    if not isinstance(tool_input, Mapping):
        return deny_output("role_gate: apply_patch の入力が読めないため止めます。")
    root = event.get("workspace_cwd") or event.get("cwd")
    if not isinstance(root, str) or not os.path.isabs(root):
        return deny_output("role_gate: apply_patch の作業場所が読めないため止めます。")
    try:
        targets = load_adapter().parse_patch(tool_input.get("command"), Path(root))
    except Exception as exc:
        return deny_output("role_gate: apply_patch の中身を読めないため止めます（%s）。" % exc)
    home = os.path.expanduser("~")
    protected_dirs = {os.path.realpath(os.path.join(home, ".codex", "salesanchor")),
                      os.path.realpath(str(cfg.state_dir))}
    protected_files = {os.path.realpath(os.path.join(home, ".codex", "hooks.json")),
                       os.path.realpath(os.path.join(home, ".codex", "agents", "reviewer.toml"))}
    paths = []
    for t in targets:
        paths += [str(t.lexical_path), str(t.canonical_path)]
    for p in paths:
        real = os.path.realpath(p)
        if real in protected_files or any(under(real, d) for d in protected_dirs):
            return deny_output("role_gate: 見張りの置き場・hooks.json・審査役の決まりへの書き込みは止めます（%s）。" % p)
    if event.get("agent_type") == "reviewer":
        return deny_output("role_gate: 審査役（reviewer）は書き込めません。")
    if is_lead(event, environ):
        allowed = [os.path.realpath(os.path.join(root, "docs")), os.path.realpath(os.path.join(root, ".claude-pipeline"))]
        for p in paths:
            real = os.path.realpath(p)
            if not any(under(real, a) for a in allowed):
                return deny_output(
                    "role_gate: 設計担当は docs/ と .claude-pipeline/ の外へ書けません（%s）。実装は係（generator）に頼んでください。" % p)
    return None


# ---------------------------------------------------------------- 入口

def process_event(event: Mapping[str, Any], cfg: Config, environ: Mapping[str, str] | None = None) -> dict[str, Any] | None:
    global gate
    environment = os.environ if environ is None else environ
    gate = load_gate(cfg.gate_path or default_gate_path())
    name = event_name(event)
    if name == "subagentstop":
        try:
            record_verdict(cfg, event)
        except Exception:
            pass
        return None
    if name not in ("", "pretooluse"):
        return None
    tool = event.get("tool_name")
    try:
        if tool == "Bash":
            return decide_bash(event, cfg, environment)
        if tool == "apply_patch":
            return decide_patch(event, cfg, environment)
    except Exception as exc:
        return deny_output("role_gate: 内部エラー（%s）のため止めます。" % type(exc).__name__)
    return None


def parse_args(argv) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state-dir", type=Path, default=Path("~/.codex/salesanchor").expanduser())
    parser.add_argument("--gh", default=None, help="gh の場所（試験で偽の gh に差し替える）")
    parser.add_argument("--gate", type=Path, default=None, help="gate.py の写しの場所（既定は同じフォルダの review_gate_detect.py）")
    return parser.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    cfg = Config(state_dir=args.state_dir, gh=args.gh, gate_path=args.gate)
    try:
        event = json.loads(sys.stdin.read())
        if not isinstance(event, dict):
            raise ValueError("Codex hook input must be a JSON object")
        output = process_event(event, cfg)
    except (ValueError, OSError, TypeError, AttributeError) as exc:
        print(json.dumps(deny_output("role_gate: 入力を読めないため止めます（%s）。" % exc), ensure_ascii=False,
                         separators=(",", ":")))
        return 0
    if output:
        print(json.dumps(output, ensure_ascii=False, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
