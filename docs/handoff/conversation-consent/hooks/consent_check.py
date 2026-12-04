#!/usr/bin/env python3
"""consent_check.py - 会話での同意（同意票＋PO の「1」）を許可券の代わりにする判定部品。

設計: docs/handoff/conversation-consent/design.md §4-1〜4-4・§16-3(b)（ADR-1033）。

呼び方: python3 ~/.claude/scripts/consent_check.py < <フックの入力 JSON>
  通すときだけ標準出力に allow を出して終了コード 0。それ以外は何も出さず終了コード 2。
  判定の関数は check(hook_input, command, now)。単体試験はこの関数を直接呼ぶ。
  例外が起きたら必ず不可（False）。
  `main()`（Bash の見張り）は `check()` に kind を渡さない。入力の JSON から kind を決めない。画面同意票は kind="chrome" のときだけ使える（ADR-1085 What 5）。
"""
import datetime
import fcntl
import hashlib
import json
import os
import pwd
import re
import sys

TAIL_BYTES = 4 * 1024 * 1024
MAX_TAIL_BYTES = 64 * 1024 * 1024  # 読む範囲の上限（design §16-3(b)・R14）。上げる・外すときは審査をやり直す
WINDOW = datetime.timedelta(minutes=30)
WINDOW_SCREEN = datetime.timedelta(minutes=60)
SCREEN_MAX_OPS = 50
HEADING = "[同意票]"
HEADING_SCREEN = "[画面同意票]"
OPTION_PREFIX_SCREEN = "1. 上の画面同意票の操作をまとめて実行する"
OP_SCREEN_RE = re.compile(r"^操作([0-9]+): (.+)$")
OPTION_PREFIX = "1. 上の同意票の操作を実行する"
OP_RE = re.compile(r"^操作([1-9]|10): (.+)$")


def real_home():
    """環境変数 HOME ではなく、アカウントの本物のホーム（danger_sanitize.py と同じ）。"""
    return pwd.getpwuid(os.getuid()).pw_dir


# ── 除外（§4-4）: 同意では通さない操作 ───────────────────────────────

_MASKS = [
    re.compile(r"(?i)(token|secret|password|passwd|api_key|apikey)[A-Za-z_]*\s*[=:]\s*\S+"),
    re.compile(r"Bearer\s+\S+"),
    re.compile(r"https://discord(app)?\.com/api/webhooks/\S+"),
]


def mask(s):
    for p in _MASKS:
        s = p.sub("***", s)
    return s


def guard_reason(cmd):
    """§4-5 の Bash の見張りの5条件。当たれば条件名、無ければ None（agent-danger-hook.sh と同じ規則）。"""
    if ".claude/projects/" in cmd and ".jsonl" in cmd:
        return "transcript"
    if "consent-used" in cmd:
        return "consent-used"
    if "tmux" in cmd and any(w in cmd for w in ("send-keys", "paste-buffer", "load-buffer", "set-buffer")):
        return "tmux-inject"
    if "osascript" in cmd and "keystroke" in cmd:
        return "osascript-keystroke"
    if ("127.0.0.1" in cmd or "localhost" in cmd) and "/chat/queue" in cmd:
        return "chat-queue"
    return None


_GIT_PUSH_RE = re.compile(r"\bgit\b(?:\s+-[Cc]\s+\S+|\s+--[\w-]+(?:=\S+)?)*\s+push\b(.*)", re.S)
_SPLIT_RE = re.compile(r"&&|\|\||;|\||\n")


def _git_push_excluded(cmd):
    """git push の除外3種。コマンドを &&・||・;・|・改行で区切り、git push を含む区間ごとに引数を見る。"""
    for seg in _SPLIT_RE.split(cmd):
        m = _GIT_PUSH_RE.search(seg)
        if not m:
            continue
        toks = [t.strip("\"'") for t in m.group(1).split()]
        toks = [t for t in toks if t]
        # main / develop への push: 設計 §4-4 どおり、引数に main か develop の語が部分一致すれば除外
        # （release/fix-main-menu も当たるが、止まる側なので受け入れる）
        if re.search(r"\b(main|develop)\b", m.group(1)):
            return "git push main/develop"
        # --delete / : で始まる refspec
        if any(t in ("--delete", "-d") or t.startswith(":") for t in toks):
            return "git push delete"
        # 強制 push で refspec（ブランチ名）が無い
        force = any(
            t in ("--force", "-f") or t.startswith("--force-with-lease") or re.fullmatch(r"-[A-Za-z]*f[A-Za-z]*", t)
            for t in toks
        )
        if force:
            positional = [t for t in toks if not t.startswith("-")]
            # 先頭の位置引数は送り先（remote）、2つ目以降が refspec
            if len(positional) < 2:
                return "git push force without refspec"
    return None


_EXCLUDE_RES = [
    (re.compile(r"\bgit\b[^\n]*\breset\b[^\n]*--hard", re.I), "git reset --hard"),
    (re.compile(r"drop\s+database", re.I), "DROP DATABASE"),
    (re.compile(r"\bclasp\s+push\b", re.I), "clasp push"),
    (re.compile(r"\.claude/permits"), "permits"),
    (re.compile(r"settings(\.local)?\.json"), "settings"),
    (re.compile(r"\.claude/scripts/"), "claude scripts"),
    (re.compile(r"\.codex/salesanchor/"), "codex salesanchor"),
    (re.compile(r"\bgh\s+api\b.*(branches/.*/protection|rulesets)", re.S), "gh api protection"),
    (re.compile(r"workflow-lint\.yml"), "workflow-lint"),
    # 本店の破壊系 git（agent-danger-hook.sh:238-241 と同じ4つ）を同意の対象にしない
    (re.compile(r"git\s+clean\b", re.I), "git clean"),
    (re.compile(r"git\s+stash\b(?!\s+(pop|show|list|apply))", re.I), "git stash"),
    (re.compile(r"git\s+checkout\s+--\s", re.I), "git checkout --"),
    (re.compile(r"git\s+restore\b", re.I), "git restore"),
]


def excluded(cmd):
    """除外に当たれば理由、当たらなければ None。コマンド全体に当てる。"""
    r = _git_push_excluded(cmd)
    if r:
        return r
    for rx, label in _EXCLUDE_RES:
        if rx.search(cmd):
            return label
    g = guard_reason(cmd)
    if g:
        return "guard:" + g
    return None


# ── 会話記録の読み取り ──────────────────────────────────────────────

def _parse_ts(s):
    if not isinstance(s, str):
        return None
    try:
        dt = datetime.datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=datetime.timezone.utc)
    return dt.astimezone(datetime.timezone.utc)


class _Unparsable:
    """JSON でない行の印。捨てずに並びの元の位置に残す（design §16-3(b)）。"""
    __slots__ = ()


UNPARSABLE = _Unparsable()


class _TailReader:
    """記録を末尾から段々に読み足す（4・8・16・32・64MiB。design §16-3(b)）。

    - 大きさは最初に1回だけ測る（fstat）。判定の途中で記録が伸びても、伸びた分は読まない。
    - 読み始めが 0 でない段では、最初の改行までを carry に取っておき、次の段で足した部分とつないで1行に戻す。
    - 改行で終わらない最後の行は捨てる。
    - どの行も JSON にするのは1回だけ。JSON でない行は UNPARSABLE を置く。
    """

    def __init__(self, f):
        self.f = f
        self.size = os.fstat(f.fileno()).st_size
        self.start = self.size   # 読んだ範囲の先頭のバイト位置
        self.carry = b""         # 前の段で捨てた、途中から始まる最初の行
        self.tail_cut = False    # 改行で終わらない最後の行を捨て終えたか
        self.recs = []           # 読んだ行（古い順）
        self.step = 0            # 最後に読んだ段の大きさ（0 は未読）
        self.read_bytes = 0      # 末尾から読んだ大きさ
        self.more()

    def exhausted(self):
        return self.start == 0 or self.step >= MAX_TAIL_BYTES

    def more(self):
        """次の段を読む。読めたら True、もう読めなければ False。"""
        if self.step and self.exhausted():
            return False
        self.step = TAIL_BYTES if not self.step else self.step * 2
        new_start = max(0, self.size - self.step)
        self.f.seek(new_start)
        data = self.f.read(self.start - new_start) + self.carry
        self.start = new_start
        self.read_bytes = self.size - new_start
        self.carry = b""
        if not self.tail_cut:
            j = data.rfind(b"\n")
            if j < 0:
                return True  # まだ最後の行の途中。次の段で続きを捨てる
            data = data[: j + 1]
            self.tail_cut = True
        if self.start > 0:
            i = data.find(b"\n")
            if i < 0:
                self.carry = data
                return True
            self.carry = data[:i]
            data = data[i + 1:]
        new = []
        for raw in data.split(b"\n"):
            if not raw.strip():
                continue
            try:
                new.append(json.loads(raw.decode("utf-8")))
            except Exception:
                new.append(UNPARSABLE)
        self.recs = new + self.recs
        return True


def _oldest_ts_expired(recs, now, window=WINDOW):
    """範囲の中で timestamp の読める一番前の行が、now − window より前なら True（design §16-3(b) 判定の順 1）。"""
    for r in recs:
        if isinstance(r, dict):
            ts = _parse_ts(r.get("timestamp"))
            if ts is not None:
                return now - ts > window
    return False


def _is_human(r):
    if not isinstance(r, dict):
        return False
    if r.get("type") == "user":
        o = r.get("origin")
        return isinstance(o, dict) and o.get("kind") == "human"
    if r.get("type") == "attachment":
        a = r.get("attachment")
        if isinstance(a, dict) and a.get("type") == "queued_command":
            o = a.get("origin")
            return isinstance(o, dict) and o.get("kind") == "human"
    return False


def _is_compact(r):
    if not isinstance(r, dict):
        return False
    if r.get("isCompactSummary"):
        return True
    return r.get("type") == "system" and r.get("subtype") == "compact_boundary"


def _is_typed_one(r):
    if r.get("type") != "user" or r.get("promptSource") != "typed":
        return False
    msg = r.get("message")
    c = msg.get("content") if isinstance(msg, dict) else None
    return isinstance(c, str) and c.strip() == "1"


def parse_ticket(text):
    """最後の text ブロックから同意票を読む。(種類, ブロックの sha256, [(番号, 操作)]) か None。

    種類は "standard"（[同意票]）か "screen"（[画面同意票]。便N・ADR-1085）。
    """
    lines = [ln.strip() for ln in text.split("\n")]
    heads = [i for i, ln in enumerate(lines) if ln == HEADING]
    heads_screen = [i for i, ln in enumerate(lines) if ln == HEADING_SCREEN]
    if heads and heads_screen:
        return None
    sha = hashlib.sha256(text.encode("utf-8")).hexdigest()
    if heads_screen:
        if len(heads_screen) != 1:
            return None
        opts_screen = [i for i, ln in enumerate(lines) if ln.startswith(OPTION_PREFIX_SCREEN)]
        opts_std = [i for i, ln in enumerate(lines) if ln.startswith(OPTION_PREFIX)]
        if len(opts_screen) != 1 or opts_std:
            return None
        ops = []
        for ln in lines[heads_screen[0] + 1:]:
            m = OP_SCREEN_RE.match(ln)
            if m:
                ops.append((int(m.group(1)), m.group(2).strip()))
        if not ops or len(ops) > SCREEN_MAX_OPS:
            return None
        nums = [n for n, _ in ops]
        if len(set(nums)) != len(nums):
            return None
        if any(n < 1 or n > SCREEN_MAX_OPS for n in nums):
            return None
        if any(not op.startswith("chrome ") for _, op in ops):
            return None
        return "screen", sha, ops
    opts = [i for i, ln in enumerate(lines) if ln.startswith(OPTION_PREFIX)]
    if len(heads) != 1 or len(opts) != 1:
        return None
    ops = []
    for ln in lines[heads[0] + 1:]:
        m = OP_RE.match(ln)
        if m:
            ops.append((int(m.group(1)), m.group(2).strip()))
    if not ops:
        return None
    nums = [n for n, _ in ops]
    if len(set(nums)) != len(nums):
        return None
    return "standard", sha, ops


# ── 台帳（消費済みの鍵） ────────────────────────────────────────────

def _ledger_consume(ledger_path, key, now):
    """鍵がまだ無ければ追記して True。あれば False。flock で排他。追記できなければ False。"""
    os.makedirs(os.path.dirname(ledger_path), mode=0o700, exist_ok=True)
    fd = os.open(ledger_path, os.O_RDWR | os.O_CREAT | os.O_APPEND | os.O_NOFOLLOW, 0o600)
    try:
        if os.fstat(fd).st_uid != os.getuid():
            return False
        fcntl.flock(fd, fcntl.LOCK_EX)
        os.lseek(fd, 0, os.SEEK_SET)
        chunks = []
        while True:
            b = os.read(fd, 1 << 20)
            if not b:
                break
            chunks.append(b)
        for raw in b"".join(chunks).split(b"\n"):
            if not raw.strip():
                continue
            try:
                if json.loads(raw.decode("utf-8")).get("key") == key:
                    return False
            except Exception:
                continue
        rec = {"key": key, "used_at": now.strftime("%Y-%m-%dT%H:%M:%SZ")}
        os.write(fd, (json.dumps(rec, ensure_ascii=False) + "\n").encode("utf-8"))
        os.fsync(fd)
        return True
    finally:
        os.close(fd)  # close で flock も外れる


def _ledger_consume_next(ledger_path, sha, h_ts, ops, cmd, now):
    """画面同意票用（便N）。(通すか, 理由, 鍵)。番号の順に前へだけ進む。

    1回の flock の中で、同じ票（sha・h_ts が同じ鍵）の最後の番号を台帳から読み、
    それより大きい番号で文が cmd と完全一致する一番小さい番号を消費する。
    開けない・持ち主が違う・ロックが取れないときは ledger_unavailable。
    JSON でない行・辞書でない行は _ledger_consume と同じく読み飛ばす。
    """
    try:
        os.makedirs(os.path.dirname(ledger_path), mode=0o700, exist_ok=True)
        fd = os.open(ledger_path, os.O_RDWR | os.O_CREAT | os.O_APPEND | os.O_NOFOLLOW, 0o600)
    except OSError:
        return False, "ledger_unavailable", None
    try:
        try:
            if os.fstat(fd).st_uid != os.getuid():
                return False, "ledger_unavailable", None
            fcntl.flock(fd, fcntl.LOCK_EX)
        except OSError:
            return False, "ledger_unavailable", None
        os.lseek(fd, 0, os.SEEK_SET)
        chunks = []
        while True:
            b = os.read(fd, 1 << 20)
            if not b:
                break
            chunks.append(b)
        last = 0
        for raw in b"".join(chunks).split(b"\n"):
            if not raw.strip():
                continue
            try:
                k = json.loads(raw.decode("utf-8")).get("key")
            except Exception:
                continue
            if not (isinstance(k, list) and len(k) >= 2 and k[0] == sha and k[1] == h_ts):
                continue
            if len(k) != 3 or isinstance(k[2], bool) or not isinstance(k[2], int):
                return False, "ledger_corrupt", None
            last = max(last, k[2])
        later = [n for n, op in sorted(ops) if n > last and op == cmd]
        if not later:
            if any(op == cmd and n <= last for n, op in ops):
                return False, "out_of_order", None
            return False, "no_match", None
        key = [sha, h_ts, later[0]]
        rec = {"key": key, "used_at": now.strftime("%Y-%m-%dT%H:%M:%SZ")}
        os.write(fd, (json.dumps(rec, ensure_ascii=False) + "\n").encode("utf-8"))
        os.fsync(fd)
        return True, "ok", key
    finally:
        os.close(fd)  # close で flock も外れる


def _append_event(events_path, rec):
    try:
        os.makedirs(os.path.dirname(events_path), mode=0o700, exist_ok=True)
        with open(events_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except Exception:
        pass


def _iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


# ── 判定本体 ────────────────────────────────────────────────────────

def _check_inner(hook_input, command, now, home, info, kind="bash"):
    # 票を読む前の打ち切りの窓。kind="chrome" だけ画面同意票の窓（60分）まで待つ。票の種類ごとの窓は parse_ticket の後で当てる
    pre_window = WINDOW_SCREEN if kind == "chrome" else WINDOW
    # 1. サブエージェントからの呼び出し（agent_id キーがあれば値が空でも不可）
    if "agent_id" in hook_input:
        return False, "agent_id"
    # 2. transcript_path が本物のホームの .claude/projects/ の下の .jsonl
    tp = hook_input.get("transcript_path")
    if not isinstance(tp, str) or not tp.endswith(".jsonl"):
        return False, "transcript_path"
    root = os.path.realpath(os.path.join(home, ".claude", "projects"))
    real_tp = os.path.realpath(tp)
    if not real_tp.startswith(root + os.sep) or not real_tp.endswith(".jsonl") or not os.path.isfile(real_tp):
        return False, "transcript_path"
    # 3〜6. 末尾から必要なだけ（最大 MAX_TAIL_BYTES）読む（design §16-3(b)）
    with open(real_tp, "rb") as f:
        rd = _TailReader(f)
        while True:
            info["read_bytes"] = rd.read_bytes
            recs = rd.recs
            # 4. 最後の人の入力 H（JSON でない行の印は _is_human が False なので飛ばす）
            h_idx = None
            for i in range(len(recs) - 1, -1, -1):
                if _is_human(recs[i]):
                    h_idx = i
                    break
            if h_idx is None:
                if rd.exhausted() or _oldest_ts_expired(recs, now, pre_window):
                    return False, "no_human_input"
                rd.more()
                continue
            H = recs[h_idx]
            info["h_uuid"] = H.get("uuid")
            info["h_timestamp"] = H.get("timestamp")
            info["h_typed_one"] = _is_typed_one(H)
            # 5. H が typed の「1」
            if not info["h_typed_one"]:
                return False, "h_not_typed_one"
            # 6. H の直前の AI の行
            a_idx = None
            for i in range(h_idx - 1, -1, -1):
                r = recs[i]
                if isinstance(r, dict) and r.get("type") == "assistant" and not r.get("isSidechain"):
                    a_idx = i
                    break
            if a_idx is not None:
                break
            if rd.exhausted():
                return False, "no_assistant_text"
            h_ts = _parse_ts(H.get("timestamp"))
            if h_ts is not None and now - h_ts > pre_window:
                return False, "expired"
            rd.more()
    # JSON でない行が a_idx から末尾までにあれば不可（a_idx より前は判定に使わない。R19）
    if any(r is UNPARSABLE for r in recs[a_idx:]):
        return False, "transcript_unparsable"
    msg = recs[a_idx].get("message")
    content = msg.get("content") if isinstance(msg, dict) else None
    if not isinstance(content, list) or not content:
        return False, "ticket_not_text_block"
    if any(not isinstance(b, dict) or b.get("type") != "text" for b in content):
        return False, "ticket_not_text_block"
    text = content[-1].get("text")
    if not isinstance(text, str):
        return False, "ticket_not_text_block"
    for r in recs[a_idx + 1:h_idx]:
        if _is_human(r) or _is_compact(r):
            return False, "input_between_ticket_and_one"
    parsed = parse_ticket(text)
    if parsed is None:
        return False, "ticket_format"
    ticket_kind, sha, ops = parsed
    info["ticket"] = ticket_kind
    # 画面同意票は kind="chrome" のときだけ。Bash では無いのと同じ（ADR-1085 What 5）
    if ticket_kind == "screen" and kind != "chrome":
        return False, "ticket_format"
    # 7. H から 30 分以内（画面同意票は 60 分以内）
    h_ts = _parse_ts(H.get("timestamp"))
    if h_ts is None:
        return False, "h_timestamp"
    if now - h_ts > (WINDOW_SCREEN if ticket_kind == "screen" else WINDOW):
        return False, "expired"
    if ticket_kind == "screen":
        # compact が「1」より後ろにあれば不可（票の「1」を出した後の要約で文脈が変わった）
        if any(_is_compact(r) for r in recs[h_idx + 1:]):
            return False, "compact_after_consent"
        cmd = command.strip()
        if "$" in cmd or "`" in cmd:
            return False, "dollar_or_backtick"
        ex = excluded(command)
        if ex:
            return False, "excluded:" + ex
        ledger = os.path.join(home, ".claude", "logs", "consent-used.jsonl")
        ok, reason, key = _ledger_consume_next(ledger, sha, H.get("timestamp"), ops, cmd, now)
        if not ok:
            return False, reason
        info["consumed_key"] = key
        return True, "ok"
    # 8. コマンドが操作のどれかと完全一致（`$`・バッククォートを含む操作は不可）
    cmd = command.strip()
    opnum = None
    for n, op in sorted(ops):
        if op == cmd:
            opnum = n
            break
    if opnum is None:
        return False, "command_mismatch"
    if "$" in cmd or "`" in cmd:
        return False, "dollar_or_backtick"
    # 9. 除外
    ex = excluded(command)
    if ex:
        return False, "excluded:" + ex
    # 10. 台帳（session_id は鍵に入れない）
    key = [sha, H.get("timestamp"), opnum]
    ledger = os.path.join(home, ".claude", "logs", "consent-used.jsonl")
    if not _ledger_consume(ledger, key, now):
        return False, "already_used"
    info["consumed_key"] = key
    return True, "ok"


def check(hook_input, command, now, home=None, *, kind="bash"):
    """(通すか, 理由)。例外は必ず False。probe は結果に関係なく finally で1行書く（K0）。

    kind は "bash"（既定）か "chrome"。それ以外は bad_kind。
    """
    home = home or real_home()
    events = os.path.join(home, ".claude", "logs", "agent-events.jsonl")
    info = {"h_uuid": None, "h_timestamp": None, "h_typed_one": None, "read_bytes": None}
    ok, reason = False, "exception"
    try:
        if kind not in ("bash", "chrome"):
            ok, reason = False, "bad_kind"
        elif not isinstance(hook_input, dict) or not isinstance(command, str):
            ok, reason = False, "bad_input"
        else:
            ok, reason = _check_inner(hook_input, command, now, home, info, kind)
    except Exception:
        ok, reason = False, "exception"
    finally:
        try:
            hi = hook_input if isinstance(hook_input, dict) else {}
            probe = {
                "ts": _iso(now),
                "type": "consent_probe",
                "session": hi.get("session_id"),
                "h_uuid": info["h_uuid"],
                "h_timestamp": info["h_timestamp"],
                "h_typed_one": info["h_typed_one"],
                "now": now.isoformat(),
                "result": bool(ok),
                "reason": reason,
                "kind": kind if kind in ("bash", "chrome") else str(kind)[:120],
            }
            if info.get("ticket"):
                probe["ticket"] = info["ticket"]
            if hi.get("tool_use_id"):
                probe["tool_use_id"] = hi.get("tool_use_id")
            if info.get("read_bytes") is not None:
                probe["read_bytes"] = info["read_bytes"]
            _append_event(events, probe)
            if ok:
                _append_event(events, {
                    "ts": _iso(now),
                    "type": "consent_consumed",
                    "session": hi.get("session_id"),
                    "key": info.get("consumed_key"),
                    "cmd_head": mask(command.strip())[:120],
                    "kind": kind,
                    "ticket": info.get("ticket"),
                })
        except Exception:
            pass
    return bool(ok), reason


def main():
    try:
        hook_input = json.loads(sys.stdin.read())
        ti = hook_input.get("tool_input", {}) if isinstance(hook_input, dict) else {}
        command = ti.get("command", "") if isinstance(ti, dict) else ""
        now = datetime.datetime.now(datetime.timezone.utc)
        ok, _reason = check(hook_input, command, now)
    except Exception:
        ok = False
    if ok:
        sys.stdout.write("allow\n")
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
