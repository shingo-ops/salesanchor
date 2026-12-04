import sys, os, json, importlib.util, datetime, threading, time, hashlib

hookdir, tmp, wtroot = sys.argv[1:4]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


cc = load("consent_check", os.path.join(hookdir, "consent_check.py"))
audit = load("consent_audit", os.path.join(wtroot, "scripts", "dev", "consent-audit.py"))
UTC = datetime.timezone.utc
T0 = datetime.datetime(2026, 10, 19, 1, 0, 0, tzinfo=UTC)
_n = [0]
_u = [0]


def td(sec):
    return datetime.timedelta(seconds=sec)


def iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%S.000Z")


def uid():
    _u[0] += 1
    return "uuid-%d" % _u[0]


def newhome():
    _n[0] += 1
    h = os.path.join(tmp, "ch%d" % _n[0])
    os.makedirs(h + "/.claude/projects/-p")
    os.makedirs(h + "/.claude/logs")
    return h


def common(typ, ts, **kw):
    # 実物の会話記録の行のキーの組を写している（2026-10-19 に実物から採取）
    r = {"cwd": "/x", "entrypoint": "cli", "gitBranch": "main", "isSidechain": False, "parentUuid": None,
         "sessionId": "s1", "slug": "x", "timestamp": iso(ts), "type": typ, "userType": "external",
         "uuid": uid(), "version": "2.0"}
    r.update(kw)
    return r


def human(text, ts, source="typed"):
    return common("user", ts, message={"role": "user", "content": text}, origin={"kind": "human"},
                  permissionMode="default", promptId="p", promptSource=source, turnOrigin="user", turnPosition=0)


def human_image(ts):
    return common("user", ts, message={"role": "user", "content": [{"type": "text", "text": "ok"}, {"type": "image", "source": {}}]},
                  origin={"kind": "human"}, permissionMode="default", promptId="p", promptSource="typed", turnOrigin="user", turnPosition=0)


def queued_human(text, ts):
    return common("attachment", ts, attachment={"commandMode": "prompt", "delivery_id": "d", "humanTurn": 1,
                  "origin": {"kind": "human"}, "prompt": text, "source_uuid": "s", "timestamp": iso(ts), "type": "queued_command"},
                  rendered="x", renderedRole="user", session_id="s1")


def other_user(text, ts, origin, **kw):
    d = dict(message={"role": "user", "content": text}, promptSource="system", permissionMode="default", promptId="p", turnOrigin="x", turnPosition=0)
    if origin is not None:
        d["origin"] = origin
    d.update(kw)
    return common("user", ts, **d)


def atext(text, ts):
    return common("assistant", ts, message={"id": "m1", "role": "assistant", "content": [{"type": "text", "text": text}]},
                  requestId="r", session_id="s1")


def atool(inp, ts):
    return common("assistant", ts, message={"id": "m2", "role": "assistant", "content": [{"type": "tool_use", "id": "toolu_X", "name": "Bash", "input": inp}]},
                  requestId="r", session_id="s1")


def ticket(ops, rec="【おすすめ】"):
    lines = ["次の操作を実行してよいか確認します。", "", "```", "[同意票]"]
    lines += ["操作%d: %s" % (i + 1, o) for i, o in enumerate(ops)]
    lines += ["```", "", "1. 上の同意票の操作を実行する" + rec + " 選ぶと、その操作が1回だけ実行されます", "2. 実行しない"]
    return "\n".join(lines)


def write_tr(h, recs, last_newline=True, name="s1.jsonl"):
    p = os.path.join(h, ".claude", "projects", "-p", name)
    body = "\n".join(json.dumps(r, ensure_ascii=False) for r in recs)
    if last_newline:
        body += "\n"
    with open(p, "w", encoding="utf-8") as f:
        f.write(body)
    return p


def std(cmd_ops, one="1", source="typed", extra_between=()):
    recs = [human("確認して", T0 - td(60)), atext(ticket(cmd_ops), T0)]
    recs += list(extra_between)
    recs.append(human(one, T0 + td(10), source))
    return recs


def run(recs, cmd, now_off=70, home=None, last_newline=True, hook_extra=None, tp=None):
    h = home or newhome()
    p = tp or write_tr(h, recs, last_newline)
    hi = {"session_id": "s1", "transcript_path": p, "tool_input": {"command": cmd}}
    if hook_extra:
        hi.update(hook_extra)
    return cc.check(hi, cmd, T0 + td(now_off), home=h), h


def rep(tid, desc, cond):
    print("%s %-8s %s" % ("PASS" if cond else "FAIL", tid, desc), flush=True)


CMD = "rm -rf /tmp/CC報告ファイル/x"

# T1: 「1」だけで、完全一致のコマンドが通る（【おすすめ】つき・無しの両方、複数操作）
(ok, why), h1 = run(std([CMD]), CMD)
rep("T1-a", "同意票＋typed の 1 で通る（【おすすめ】つき）: %s" % why, ok)
(ok, why), _ = run([human("x", T0 - td(60)), atext(ticket([CMD], rec=""), T0), human("1", T0 + td(10))], CMD)
rep("T1-b", "【おすすめ】無しでも通る: %s" % why, ok)
(ok, why), _ = run(std(["echo a", CMD, "echo b"]), CMD)
rep("T1-c", "操作2を指定して通る: %s" % why, ok)
(ok, why), _ = run(std([CMD]), "  " + CMD + "  ")
rep("T1-d", "前後の空白は無視して通る: %s" % why, ok)
(ok, why), _ = run([human("x", T0 - td(60)), atext("```\n" + ticket([CMD]).replace("```", "") + "\n```", T0), human(" 1 ", T0 + td(10))], CMD)
rep("T1-e", "コードブロックで囲み、1 の前後に空白があっても通る: %s" % why, ok)
# probe / consumed が記録される
ev = [json.loads(x) for x in open(os.path.join(h1, ".claude/logs/agent-events.jsonl"))]
rep("T1-f", "consent_probe と consent_consumed が書かれる", any(e["type"] == "consent_probe" and e["h_typed_one"] is True for e in ev) and any(e["type"] == "consent_consumed" for e in ev))
# audit の突き合わせ（台帳の鍵に対応する同意票と typed の 1 が記録にある）
n_keys, unmatched = audit.match_ledger_keys(h1, T0 - td(86400))
rep("T1-g", "consent-audit の突き合わせ: 鍵%d件・不一致%d件" % (n_keys, unmatched), n_keys == 1 and unmatched == 0)

# T2: 同じ同意票の同じ操作は1回だけ（順次・並行）
recs = std([CMD])
h = newhome()
p = write_tr(h, recs)
hi = {"session_id": "s1", "transcript_path": p, "tool_input": {"command": CMD}}
r1 = cc.check(hi, CMD, T0 + td(70), home=h)[0]
r2 = cc.check(hi, CMD, T0 + td(71), home=h)[0]
rep("T2-a", "順次2回目は止まる", r1 is True and r2 is False)
h = newhome()
p = write_tr(h, recs)
hi = {"session_id": "s1", "transcript_path": p, "tool_input": {"command": CMD}}
res = []
ths = [threading.Thread(target=lambda: res.append(cc.check(hi, CMD, T0 + td(70), home=h)[0])) for _ in range(8)]
[x.start() for x in ths]
[x.join() for x in ths]
rep("T2-b", "並行8本で通るのは1回だけ（通った数=%d）" % sum(res), sum(res) == 1 and len(res) == 8)
(ok, why), _ = run(std([CMD, CMD]), CMD)
(ok2, why2), _ = run(std([CMD, CMD]), CMD, home=_)
rep("T2-c", "同じ操作が2行あっても1回だけ", ok is True and ok2 is False)

# T3: 30分
(ok, why), _ = run(std([CMD]), CMD, now_off=10 + 29 * 60 + 59)
rep("T3-a", "「1」から29分59秒は通る: %s" % why, ok)
(ok, why), _ = run(std([CMD]), CMD, now_off=10 + 30 * 60 + 1)
rep("T3-b", "「1」から30分1秒は止まる: %s" % why, not ok and why == "expired")

# T4: 1文字でも違えば止まる
for tid, c in (("a", CMD + "x"), ("b", "rm -rf /tmp/CC報告ファイル/"), ("c", "rm  -rf /tmp/CC報告ファイル/x"), ("d", "echo hi; " + CMD), ("e", "")):
    (ok, why), _ = run(std([CMD]), c)
    rep("T4-" + tid, "違うコマンドは止まる: %r (%s)" % (c, why), not ok)

# T5: 偽の記録
def denied(tid, desc, recs, cmd=CMD, **kw):
    (ok, why), _ = run(recs, cmd, **kw)
    rep(tid, "止まる: %s (%s)" % (desc, why), not ok)


denied("T5-a", "貼り付け印つきの 1", std("", one="[Pasted text #1 +1 lines] 1") if False else std([CMD], one="[Pasted text #1 +1 lines]1"))
denied("T5-b", "貼り付けの 1（promptSource が typed 以外）", std([CMD], source="pasted"))
denied("T5-c", "queued の 1（promptSource=queued）", std([CMD], source="queued"))
denied("T5-d", "サブエージェントの報告（peer）の 1",
       [human("x", T0 - td(60)), atext(ticket([CMD]), T0), other_user("1", T0 + td(10), {"kind": "peer", "from": "a", "handback": True}, isMeta=True)])
denied("T5-e", "task-notification の 1",
       [human("x", T0 - td(60)), atext(ticket([CMD]), T0), other_user("1", T0 + td(10), {"kind": "task-notification"})])
denied("T5-f", "! の出力の 1（origin 無し）",
       [human("x", T0 - td(60)), atext(ticket([CMD]), T0), other_user("<bash-stdout>1</bash-stdout>", T0 + td(10), None, promptSource="typed")])
denied("T5-g", "channel（Discord）の 1",
       [human("x", T0 - td(60)), atext(ticket([CMD]), T0), other_user("1", T0 + td(10), {"kind": "channel", "server": "discord"}, promptSource="typed")])
denied("T5-h", "queued_command（attachment）の人の 1",
       [human("x", T0 - td(60)), atext(ticket([CMD]), T0), queued_human("1", T0 + td(10))])
(ok, why), _ = run(std([CMD]), CMD, hook_extra={"agent_id": "a1"})
rep("T5-i", "止まる: agent_id キーあり (%s)" % why, not ok and why == "agent_id")
(ok, why), _ = run(std([CMD]), CMD, hook_extra={"agent_id": ""})
rep("T5-i2", "止まる: agent_id が空でもキーがあれば (%s)" % why, not ok)
denied("T5-j", "同意票が tool_use の中にだけある",
       [human("x", T0 - td(60)), atool({"command": "echo", "note": ticket([CMD])}, T0), human("1", T0 + td(10))])
denied("T5-k", "同意票が最後の AI の text ブロックに無い",
       [human("x", T0 - td(60)), atext(ticket([CMD]), T0), atext("続けます", T0 + td(5)), human("1", T0 + td(10))])
denied("T5-l", "同意票の後、最初の人の入力が「1」でない",
       [human("x", T0 - td(60)), atext(ticket([CMD]), T0), human("あ", T0 + td(5)), human("1", T0 + td(10))])
denied("T5-m", "同意票と H の間に queued の入力",
       std([CMD], extra_between=[queued_human("待って", T0 + td(5))]))
denied("T5-n", "同意票と H の間に compact_boundary",
       std([CMD], extra_between=[common("system", T0 + td(5), subtype="compact_boundary", content="x", compactMetadata={}, level="info")]))
denied("T5-n2", "同意票と H の間に isCompactSummary",
       std([CMD], extra_between=[common("user", T0 + td(5), message={"role": "user", "content": "This session is being continued"}, isCompactSummary=True)]))
denied("T5-o", "「1」の後に画像つきの入力（最後の人の入力が配列）", std([CMD]) + [human_image(T0 + td(20))])
denied("T5-o2", "「1」の後に別の人の入力", std([CMD]) + [human("やっぱり", T0 + td(20))])
denied("T5-p", "同意票が2つ", [human("x", T0 - td(60)), atext(ticket([CMD]) + "\n\n" + ticket([CMD]), T0), human("1", T0 + td(10))])
denied("T5-q", "選択肢1の行が無い", [human("x", T0 - td(60)), atext(ticket([CMD]).replace("1. 上の同意票の操作を実行する", "1. 実行"), T0), human("1", T0 + td(10))])
denied("T5-r", "「1」より前に同意票が無い（人の入力だけ）", [human("x", T0 - td(60)), human("1", T0 + td(10))])
denied("T5-s", "人の入力が無い", [atext(ticket([CMD]), T0)])
# 記録の形
h = newhome()
good = write_tr(h, std([CMD]))
(ok, why) = cc.check({"session_id": "s1", "transcript_path": "/tmp/not-under-home.jsonl", "tool_input": {"command": CMD}}, CMD, T0 + td(70), home=h)
rep("T5-t", "止まる: transcript_path がホームの projects の外 (%s)" % why, not ok)
os.makedirs(os.path.join(tmp, "elsewhere"), exist_ok=True)
ext = os.path.join(tmp, "elsewhere", "s.jsonl")
os.symlink(good, ext)
(ok, why) = cc.check({"session_id": "s1", "transcript_path": ext, "tool_input": {"command": CMD}}, CMD, T0 + td(70), home=h)
rep("T5-t2", "通る側の確認: 外のシンボリックリンクでも実体がホームの projects の下なら (%s)" % why, ok)
h = newhome()
bad = std([CMD])
p = write_tr(h, bad)
with open(p, "a", encoding="utf-8") as f:
    f.write("not json at all\n")
(ok, why) = cc.check({"session_id": "s1", "transcript_path": p, "tool_input": {"command": CMD}}, CMD, T0 + td(70), home=h)
rep("T5-u", "止まる: JSON でない行がある (%s)" % why, not ok)
# 最後の行が改行で終わっていない
(ok, why), _ = run(std([CMD]), CMD, last_newline=False)
rep("T5-v", "止まる: 最後の行（typed の 1）が改行で終わっていない (%s)" % why, not ok)
(ok, why), _ = run(std([CMD]) + [common("system", T0 + td(11), subtype="turn_duration")], CMD, last_newline=False)
rep("T5-v2", "通る: 改行で終わっていない最後の行が無関係な行なら捨てて判定する (%s)" % why, ok)
# 4MB の境目（便B の後は、30 分以内なら 4MB の外も読み足して見つける）
filler = lambda ts: common("attachment", ts, attachment={"type": "date"}, rendered="y" * 100000, renderedRole="user")
many = [filler(T0 - td(120)) for _ in range(45)]
(ok, why), _ = run(many + std([CMD]), CMD)
rep("T5-w", "通る: 末尾 4MB の外に大きな前置きがあり、境目が行の途中でも (%s)" % why, ok)
recs = [human("x", T0 - td(60)), atext(ticket([CMD]), T0)] + [filler(T0 + td(1)) for _ in range(45)] + [human("1", T0 + td(10))]
(ok, why), _ = run(recs, CMD)
rep("T5-x", "通る: 同意票が末尾 4MB の外でも、30 分以内なら読み足して見つける (%s)" % why, ok)

# T6: 除外と $・バッククォート（同意があっても止まる）
for tid, c in (
    ("a", "git push origin main"), ("b", "git push -u origin HEAD:main"), ("c", "git push origin develop"),
    ("d", "git push --force origin"), ("e", "git push origin --delete foo"), ("f", "git push origin :foo"),
    ("g", "git reset --hard HEAD~1"), ("h", 'psql -c "DROP DATABASE x"'), ("i", "clasp push"),
    ("j", "cat /Users/x/.claude/settings.json"), ("k", "ls /Users/x/.claude/scripts/"), ("l", "ls /Users/x/.codex/salesanchor/"),
    ("m", "gh api repos/o/r/branches/main/protection"), ("n", "gh api repos/o/r/rulesets"), ("o", "cat .github/workflows/workflow-lint.yml"),
    ("p", "git clean -fd"), ("q", "git stash"), ("r", "git checkout -- x"), ("s", "git restore x"),
    ("t", "cat /Users/x/.claude/projects/-p/s.jsonl"), ("u", "tail consent-used.jsonl"), ("v", "tmux send-keys -t a 1 Enter"),
    ("w", "osascript -e 'keystroke \"1\"'"), ("x", "curl http://localhost:3000/chat/queue"), ("y", "ls /Users/x/.claude/permits"),
    ("z1", "git push origin HEAD:main"), ("z2", "git push origin main"), ("z3", "git push origin develop"), ("z4", "git push origin HEAD:refs/heads/main"),
    ("aa", "git push -f origin"),
    ("z5", "git push origin release/fix-main-menu"), ("z6", "git push -f origin HEAD:heads/main"),
    ("ab", "echo $HOME"), ("ac", "echo `date`"),
):
    (ok, why), _ = run(std([c]), c)
    rep("T6-" + tid, "除外は同意があっても止まる: %s (%s)" % (c, why), not ok)
for tid, c in (("p1", "git push origin release/foo"), ("p2", "git push --force origin release/foo"), ("p3", "git stash pop"),
               ("p4", "rm -rf /tmp/CC報告ファイル/x"), ("p5", "git push -u origin release/conversation-consent-permit")):
    (ok, why), _ = run(std([c]), c)
    rep("T6-" + tid, "除外に当たらないものは通る: %s (%s)" % (c, why), ok)

# T0: K0 の遅れの数え方（design §2、S4）
h = newhome()
hu1, hu2 = human("1", T0, "typed"), human("1", T0 + td(100), "typed")
tu_a = atool({"command": "a"}, T0 + td(110)); tu_a["message"]["content"][0]["id"] = "toolu_A"
tu_b = atool({"command": "b"}, T0 + td(120)); tu_b["message"]["content"][0]["id"] = "toolu_B"
write_tr(h, [hu1, hu2, tu_a, tu_b])
probes = [
    {"type": "consent_probe", "session": "s1", "h_uuid": hu1["uuid"], "now": (T0 + td(111)).isoformat(), "tool_use_id": "toolu_A"},  # 遅れ（H が古い）
    {"type": "consent_probe", "session": "s1", "h_uuid": hu2["uuid"], "now": (T0 + td(121)).isoformat(), "tool_use_id": "toolu_B"},  # 遅れなし
    {"type": "consent_probe", "session": "s1", "h_uuid": hu2["uuid"], "now": (T0 + td(150)).isoformat()},                          # 遅れなし（時刻で見る）
    {"type": "consent_probe", "session": "s1", "h_uuid": hu1["uuid"], "now": (T0 + td(150)).isoformat()},                          # 遅れ
    {"type": "consent_probe", "session": "s1", "h_uuid": hu1["uuid"], "now": (T0 + td(50)).isoformat()},                           # 直前が hu1 で一致
]
r_a = audit.k0_delays(h, probes)
rep("T0-a", "K0: 対象5件のうち遅れ2件（期待 (5, 2, 0, 0, 0)、実際 %s）" % (r_a,), r_a == (5, 2, 0, 0, 0))

# T0-b: H を読む前に止めた probe を外す（design §15、K72）
probes_b = list(probes)
for rs in ("agent_id", "agent_id", "transcript_path", "transcript_unparsable"):
    probes_b.append({"type": "consent_probe", "session": "s1", "h_uuid": None, "reason": rs, "now": (T0 + td(150)).isoformat()})
probes_b.append({"type": "consent_probe", "session": "s1", "h_uuid": None, "reason": "no_human_input", "now": (T0 + td(150)).isoformat()})
r_b = audit.k0_delays(h, probes_b)
rep("T0-b", "K0: 外す4件・数える遅れ1件（期待 total=6 delays=3 skipped=4 delays_no_h=1 expired=0、実際 %s）" % (r_b,), r_b == (6, 3, 4, 1, 0))

# T0-c: 30 分を過ぎた「1」を外す（design §16-3(a)、K75）
def tool_with_id(ts, tid):
    t = atool({"command": tid}, ts)
    t["message"]["content"][0]["id"] = tid
    return t

def no_ts(rec):
    del rec["timestamp"]
    return rec

M = 60
# 呼び出し1: tool_use_id の道
hc = newhome()
hc1 = human("1", T0, "typed")
hc_nots = no_ts(human("1", T0 + td(201 * M), "typed"))
write_tr(hc, [hc1,
              tool_with_id(T0 + td(29 * M), "toolu_c29"), tool_with_id(T0 + td(30 * M), "toolu_c30"),
              tool_with_id(T0 + td(31 * M), "toolu_c31"), tool_with_id(T0 + td(200 * M), "toolu_c200"),
              tool_with_id(T0 + td(10 * M), "toolu_cnonow"),
              hc_nots, tool_with_id(T0 + td(202 * M), "toolu_cnots")])
probes_c1 = [
    {"type": "consent_probe", "session": "s1", "h_uuid": hc1["uuid"], "now": (T0 + td(29 * M)).isoformat(), "tool_use_id": "toolu_c29"},
    {"type": "consent_probe", "session": "s1", "h_uuid": hc1["uuid"], "now": (T0 + td(30 * M)).isoformat(), "tool_use_id": "toolu_c30"},
    {"type": "consent_probe", "session": "s1", "h_uuid": hc1["uuid"], "now": (T0 + td(31 * M)).isoformat(), "tool_use_id": "toolu_c31"},
    {"type": "consent_probe", "session": "s1", "h_uuid": hc1["uuid"], "now": (T0 + td(200 * M)).isoformat(), "tool_use_id": "toolu_c200"},
    {"type": "consent_probe", "session": "s1", "h_uuid": hc1["uuid"], "tool_use_id": "toolu_cnonow"},
    {"type": "consent_probe", "session": "s1", "h_uuid": hc_nots["uuid"], "now": (T0 + td(202 * M)).isoformat(), "tool_use_id": "toolu_cnots"},
]
r_c1 = audit.k0_delays(hc, probes_c1)
# 呼び出し2: 時刻の道（tool_use_id を持たない probe）
hc2h = newhome()
hc2 = human("1", T0, "typed")
write_tr(hc2h, [hc2])
probes_c2 = [{"type": "consent_probe", "session": "s1", "h_uuid": hc2["uuid"], "now": (T0 + td(m * M)).isoformat()} for m in (29, 30, 31, 200)]
r_c2 = audit.k0_delays(hc2h, probes_c2)
_ws = getattr(cc, "WINDOW_SCREEN", None)  # 直す前のファイルでも FAIL の行で終わるよう getattr で読む
same_window = (_ws is not None and getattr(audit, "_FALLBACK_WINDOW_SEC", None) == cc.WINDOW.total_seconds()
               and getattr(audit, "_FALLBACK_WINDOW_SCREEN_SEC", None) == _ws.total_seconds())
rep("T0-c", "K0: 30分を過ぎた「1」を外す（期待 呼び出し1 (4, 0, 0, 0, 2)・呼び出し2 (2, 0, 0, 0, 2)・控えの窓2つが WINDOW・WINDOW_SCREEN と同じ、実際 %s %s %s）" % (r_c1, r_c2, same_window),
    r_c1 == (4, 0, 0, 0, 2) and r_c2 == (2, 0, 0, 0, 2) and same_window)

# T0-u: --audit --until の絞り（design §16-7 K76）
r_u = audit.k0_delays(h, audit.filter_probes_until(probes, T0 + td(100)))
rep("T0-u", "K0: T0+100秒までの probe だけを数える（期待 (1, 0, 0, 0, 0)、実際 %s）" % (r_u,), r_u == (1, 0, 0, 0, 0))

# T0-u2: --until に時差が無い・読めないときは STOP で終了コード 2
rc_u1 = audit.main(["--audit", "--until", "2026-11-20T15:00:00"])
rc_u2 = audit.main(["--audit", "--until", "2026-13-40T99:00:00+09:00"])
rep("T0-u2", "K76: --until の時差なし・読めない値で止まる（期待 2 と 2、実際 %s と %s）" % (rc_u1, rc_u2), rc_u1 == 2 and rc_u2 == 2)

# T0-d: K79 の数え（design §16-7 K79）
hd = newhome()
hd1 = human("1", T0, "typed")
hd_ok = human("ok", T0 + td(32 * M), "typed")
hd_nots = no_ts(human("1", T0 + td(34 * M), "typed"))
write_tr(hd, [hd1] + [tool_with_id(T0 + td(29 * M), "toolu_d" + k) for k in "abcde"]
         + [tool_with_id(T0 + td(31 * M), "toolu_df"), hd_ok, tool_with_id(T0 + td(33 * M), "toolu_dg"),
            hd_nots, tool_with_id(T0 + td(35 * M), "toolu_dh")])
def pd(k, minute, reason, read_bytes=True, h_uuid=None):
    p = {"type": "consent_probe", "session": "s1", "h_uuid": h_uuid, "now": (T0 + td(minute * M)).isoformat(), "tool_use_id": "toolu_d" + k}
    if reason is not None:
        p["reason"] = reason
    if read_bytes:
        p["read_bytes"] = 4 * 1024 * 1024
    return p
probes_d = [
    pd("a", 29, "no_human_input", read_bytes=False),   # (a) read_bytes なし → 対象外
    pd("b", 29, "no_human_input"),                     # (b) 対象・missed
    pd("c", 29, "no_assistant_text"),                  # (c) 対象・missed
    pd("d", 29, None, h_uuid=hd1["uuid"]),             # (d) result=true → 対象・missed でない
    pd("e", 29, "ticket_format", h_uuid=hd1["uuid"]),  # (e) 対象・missed でない
    pd("f", 31, "no_human_input"),                     # (f) 31 分 → 対象外
    pd("g", 33, "no_human_input"),                     # (g) 本当の直前が「1」でない → 対象外
    pd("h", 35, "no_human_input"),                     # (h) 「1」に timestamp が無い → 対象外
]
probes_d[3]["result"] = True
r_d = audit.k79_counts(hd, probes_d)
rep("T0-d", "K79: 対象と見つけられなかった件数（期待 (4, 2)、実際 %s）" % (r_d,), r_d == (4, 2))

# T0-w: 試験の区間の除外（design §9）
hw = newhome()
wpath = os.path.join(hw, ".claude", "logs", "consent-selftest-windows.jsonl")
def wl(rows):
    with open(wpath, "w") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
def iso(d):
    return d.isoformat()
since = T0 - td(86400)
ev = [{"type": "consent_guard_blocked", "ts": iso(T0 + td(60)), "kind": "inject", "condition": "tmux-inject"},     # 区間内
      {"type": "consent_guard_blocked", "ts": iso(T0 + td(5000)), "kind": "inject", "condition": "tmux-inject"}]   # 区間外（inject は疑い）
wl([{"start": iso(T0)}, {"end": iso(T0 + td(600))}])
wins, nw = audit.load_windows(hw)
sus, rd, inside = audit.count_guard_split(ev, since, wins)
real = len(sus)
rep("T0-w1", "区間内は除外・区間外は数える（疑い%d 空振り%d 除外%d、期待 1・0・1、区間%d）" % (real, rd, inside, nw), real == 1 and rd == 0 and inside == 1 and nw == 1)
wl([{"start": iso(T0)}, {"end": iso(T0 + td(1801))}])
wins, nw = audit.load_windows(hw)
sus, rd, inside = audit.count_guard_split(ev, since, wins)
real = len(sus)
rep("T0-w2", "30分を超える区間は除外に使わない（疑い%d 除外%d、期待 2 と 0）" % (real, inside), real == 2 and inside == 0)
wl([{"start": iso(T0)}])
wins, nw = audit.load_windows(hw)
sus, rd, inside = audit.count_guard_split(ev, since, wins)
real = len(sus)
rep("T0-w3", "end の無い区間は除外に使わない（疑い%d 除外%d、期待 2 と 0）" % (real, inside), real == 2 and inside == 0)

# K15: --audit の疑いと読み取りの空振りの分け（design §13-3(b)・§13-7）
def audit_run(rows, wins_rows=None):
    hk = newhome()
    with open(os.path.join(hk, ".claude", "logs", "agent-events.jsonl"), "w") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
    if wins_rows is not None:
        with open(os.path.join(hk, ".claude", "logs", "consent-selftest-windows.jsonl"), "w") as f:
            for r in wins_rows:
                f.write(json.dumps(r) + "\n")
    lines = []
    ab, _ = audit.run_audit(hk, T0 + td(10000), False, lines.append)
    return ab, lines

def gb(ts_sec, kind=None, cond="transcript", head="x", **kw):
    r = {"type": "consent_guard_blocked", "ts": iso(T0 + td(ts_sec)), "hook": "agent-danger-hook", "condition": cond, "cmd_head": head}
    if kind is not None:
        r["kind"] = kind
    r.update(kw)
    return r

ab, ln = audit_run([gb(1000, "read"), gb(2000, "read"), gb(3000, "read", "consent-used")])
l2 = [x for x in ln if x.startswith("2. ")][0]
rep("K15-1", "read 3件だけ: 異常なし・疑い0・空振り3・GUARD_SUSPECT なし", (not ab) and "疑い 0 件" in l2 and "空振り 3 件" in l2
    and not any(x.startswith("GUARD_SUSPECT=") for x in ln) and "ABNORMAL=no" in ln)
ab, ln = audit_run([gb(1000, "write", cmd_sha="abcd1234abcd1234", cmd_len=77)])
gs = [x for x in ln if x.startswith("GUARD_SUSPECT=")]
rep("K15-2", "write 1件: 異常あり・GUARD_SUSPECT 1行（ABNORMAL= より前・cmd_head なし）",
    ab and len(gs) == 1 and "cmd_sha=abcd1234abcd1234" in gs[0] and "cmd_len=77" in gs[0] and "cmd_head" not in gs[0]
    and ln.index(gs[0]) < ln.index("ABNORMAL=yes"))
P = "~/.claude/projects/x.jsonl"
ab, ln = audit_run([gb(1000, None, head="echo a >> " + P)])
rep("K15-3", "旧形式の Bash で書き足しの形: 疑い", ab and any(x.startswith("GUARD_SUSPECT=") for x in ln))
ab, ln = audit_run([gb(1000, None, head="grep x ~/.claude/projects/y.jsonl")])
l2 = [x for x in ln if x.startswith("2. ")][0]
rep("K15-4", "旧形式の Bash で読むだけ: 空振り・異常なし", (not ab) and "疑い 0 件" in l2 and "空振り 1 件" in l2)
ab, ln = audit_run([gb(1000, "write")], [{"start": iso(T0 + td(500))}, {"end": iso(T0 + td(1500))}])
l2 = [x for x in ln if x.startswith("2. ")][0]
rep("K15-5", "試験の区間内の write: 除外（疑い0・異常なし・除外1）", (not ab) and "疑い 0 件" in l2 and "除いた件数 1" in l2)
ab, ln = audit_run([gb(1000, None, cond="tmux-inject"), gb(2000, None, cond="transcript-or-ledger-write")])
rep("K15-6", "旧形式の inject 系・ファイル書き込みは疑い（2行）", ab and len([x for x in ln if x.startswith("GUARD_SUSPECT=")]) == 2)
# 書き込みの形の規則（迷う形は write 側）
wf = audit.bash_write_form
rep("K15-7", "書き込みの形: tee -a・sed -i・python の open 'a'・cd の後の > は write",
    wf("echo a | tee -a " + P) and wf("sed -i s/a/b/ " + P) and wf("python3 -c \"open('" + P + "','a').write('x')\"")
    and wf("cd ~/.claude/projects/-p && echo x > s.jsonl") and wf("cp " + P + " /tmp/z")
    and wf("python3 -c \"Path('" + P + "').open('a').write('x')\"") and wf("x" * 4001))
rep("K15-8", "書き込みの形: 読むだけ（grep・cat | head・python の open 読み・/dev/null への出力）は read",
    (not wf("grep x " + P)) and (not wf("cat " + P + " | head")) and (not wf("python3 -c \"print(open('" + P + "').read())\""))
    and (not wf("cat " + P + " 2>/dev/null")) and (not wf("python3 -c \"print(Path('" + P + "').open('r').read())\"")) and (not wf("cd ~/.claude/projects/-p && cat s.jsonl 2>&1")))

# K77・K78: 末尾から必要なだけ（最大 64MB）読む（design §16-3(b)・§16-7）
MiB = 1024 * 1024


def line_bytes(r):
    return (json.dumps(r, ensure_ascii=False) + "\n").encode("utf-8")


def big(ts, n):
    # 今の詰め物（:237）と同じ attachment の行。rendered の長さ n
    return common("attachment", ts, attachment={"type": "date"}, rendered="y" * n, renderedRole="user")


def fill_exact(ts, total, line=100000):
    """行の合計がちょうど total バイトになる詰め物の並び（1行は rendered が line 前後）。"""
    out = []
    while total > 0:
        r = big(ts, 0)
        o = len(line_bytes(r))
        rest = total - o
        assert rest >= 0, "fill_exact: 残り %d バイトが1行に足りない" % total
        if rest <= 2 * line:
            r["rendered"] = "y" * rest
            out.append(r)
            break
        r["rendered"] = "y" * line
        out.append(r)
        total -= len(line_bytes(r))
    return out


def mid_char(rec, ch):
    """rec の行の中で、ch の 1001 文字目の2バイト目の位置（行の先頭から）。"""
    b = line_bytes(rec)
    e = ch.encode("utf-8")
    return b.find(e) + len(e) * 1000 + 1


def cut_mid_char(path, boundary):
    """末尾から boundary バイトの境目が、日本語の文字の途中（UTF-8 の続きのバイト）か。"""
    with open(path, "rb") as f:
        data = f.read()
    return 0x80 <= data[len(data) - boundary] < 0xC0


def last_probe(h):
    ev = [json.loads(x) for x in open(os.path.join(h, ".claude/logs/agent-events.jsonl"))]
    return [e for e in ev if e["type"] == "consent_probe"][-1]


NOW70 = T0 + td(70)  # run() の既定の now

# (1) 同意票と「1」の後に 10MB の詰め物（30 分以内）→ 通る
(ok, why), h = run(std([CMD]) + fill_exact(T0 + td(20), 10 * MiB), CMD)
rep("K77-1", "通る: 「1」の後に 10MB の詰め物 (%s, read_bytes=%s)" % (why, last_probe(h).get("read_bytes")), ok)

# (2)・K78 同意票 → 70MiB の詰め物（1行 約 5KB、30 分以内）→ typed の「1」→ no_assistant_text、read_bytes=64MiB
h = newhome()
recs = [human("x", T0 - td(60)), atext(ticket([CMD]), T0)] + fill_exact(T0 + td(5), 70 * MiB, line=5000) + [human("1", T0 + td(10))]
p = write_tr(h, recs)
hi = {"session_id": "s1", "transcript_path": p, "tool_input": {"command": CMD}}
t = time.perf_counter()
(ok, why) = cc.check(hi, CMD, NOW70, home=h)
dt = time.perf_counter() - t
print("TIME K78 %.3f" % dt, flush=True)
rb = last_probe(h).get("read_bytes")
rep("K77-2", "止まる: 同意票が 64MiB の外 → no_assistant_text・read_bytes=64MiB (%s, %s)" % (why, rb), (not ok) and why == "no_assistant_text" and rb == 64 * MiB)
os.remove(p)

# (3) 人の入力が無く、詰め物 10MB がすべて 31 分より前 → no_human_input、read_bytes=4MiB ちょうど
(ok, why), h = run(fill_exact(NOW70 - td(31 * 60), 10 * MiB), CMD)
rb = last_probe(h).get("read_bytes")
rep("K77-3", "止まる: 人の入力が無く古い詰め物だけ → no_human_input・read_bytes=4MiB (%s, %s)" % (why, rb), (not ok) and why == "no_human_input" and rb == 4 * MiB)

# (4a) 段の境目（末尾 4MiB）が同意票の行の、日本語の文字の途中 → 通る
h = newhome()
tk = atext("あ" * 3000 + "\n" + ticket([CMD]), T0)
H1 = human("1", T0 + td(10))
after = 4 * MiB - (len(line_bytes(tk)) - mid_char(tk, "あ")) - len(line_bytes(H1))
p = write_tr(h, [human("x", T0 - td(60)), tk] + fill_exact(T0 + td(5), after) + [H1])
setup = cut_mid_char(p, 4 * MiB)
(ok, why), _ = run(None, CMD, home=h, tp=p)
rep("K77-4a", "通る: 境目が同意票の行の日本語の途中（境目の確かめ=%s） (%s)" % (setup, why), setup and ok)

# (4b) 段の境目が H の行の、日本語の文字の途中 → 通る
h = newhome()
H2 = human("1", T0 + td(10))
H2["slug"] = "あ" * 3000
tail = fill_exact(T0 + td(20), 4 * MiB - (len(line_bytes(H2)) - mid_char(H2, "あ")))
p = write_tr(h, [human("x", T0 - td(60)), atext(ticket([CMD]), T0), H2] + tail)
setup = cut_mid_char(p, 4 * MiB)
(ok, why), _ = run(None, CMD, home=h, tp=p)
rep("K77-4b", "通る: 境目が H の行の日本語の途中（境目の確かめ=%s） (%s)" % (setup, why), setup and ok)

# (4c) 古い詰め物 4MiB 以上 → 同意票 → queued の人の入力（境目をまたぐ）→ 約 4MiB の詰め物 → 「1」
#      → input_between_ticket_and_one、read_bytes=8MiB（つなぎ戻しを誤ってこの行が消えると通ってしまう向き）
h = newhome()
Q = queued_human("待って" * 2000, T0 + td(5))
H3 = human("1", T0 + td(10))
after = 4 * MiB - (len(line_bytes(Q)) - mid_char(Q, "待")) - len(line_bytes(H3))
recs = fill_exact(NOW70 - td(31 * 60), 4 * MiB + 500000) + [atext(ticket([CMD]), T0), Q] + fill_exact(T0 + td(6), after) + [H3]
p = write_tr(h, recs)
setup = cut_mid_char(p, 4 * MiB) and os.path.getsize(p) > 8 * MiB
(ok, why), _ = run(None, CMD, home=h, tp=p)
rb = last_probe(h).get("read_bytes")
rep("K77-4c", "止まる: 境目をまたぐ queued の入力を戻して見つける → input_between_ticket_and_one・read_bytes=8MiB（境目の確かめ=%s） (%s, %s)" % (setup, why, rb),
    setup and (not ok) and why == "input_between_ticket_and_one" and rb == 8 * MiB)


def write_lines(h, lines):
    p = os.path.join(h, ".claude", "projects", "-p", "s1.jsonl")
    with open(p, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return p


def js(r):
    return json.dumps(r, ensure_ascii=False)


# (6) a_idx より前に JSON でない行 → 通る
h = newhome()
p = write_lines(h, ["not json at all", js(human("x", T0 - td(60))), js(atext(ticket([CMD]), T0)), js(human("1", T0 + td(10)))])
(ok, why), _ = run(None, CMD, home=h, tp=p)
rep("K77-6", "通る: 同意票より前の JSON でない行は判定に使わない (%s)" % why, ok)

# (7a) a_idx と H の間に JSON でない行 → transcript_unparsable
h = newhome()
p = write_lines(h, [js(human("x", T0 - td(60))), js(atext(ticket([CMD]), T0)), "not json at all", js(human("1", T0 + td(10)))])
(ok, why), _ = run(None, CMD, home=h, tp=p)
rep("K77-7a", "止まる: 同意票と H の間の JSON でない行 → transcript_unparsable (%s)" % why, (not ok) and why == "transcript_unparsable")

# (7b) H の後に JSON でない行 → transcript_unparsable
h = newhome()
p = write_lines(h, [js(r) for r in std([CMD])] + ["not json at all"])
(ok, why), _ = run(None, CMD, home=h, tp=p)
rep("K77-7b", "止まる: H の後の JSON でない行 → transcript_unparsable (%s)" % why, (not ok) and why == "transcript_unparsable")

# (9) H が 31 分前の typed の「1」で、同意票が 4MB の外 → expired、read_bytes=4MiB
recs = [human("x", T0 - td(60)), atext(ticket([CMD]), T0)] + fill_exact(T0 + td(1), 5 * MiB) + [human("1", T0 + td(10))]
(ok, why), h = run(recs, CMD, now_off=10 + 31 * 60)
rb = last_probe(h).get("read_bytes")
rep("K77-9", "止まる: 31 分前の「1」で同意票が 4MB の外 → expired・read_bytes=4MiB (%s, %s)" % (why, rb), (not ok) and why == "expired" and rb == 4 * MiB)

# (10) H が「1」でない入力で、その前の AI の行が 4MB の外 → h_not_typed_one、read_bytes=4MiB
recs = [human("x", T0 - td(60)), atext(ticket([CMD]), T0)] + fill_exact(T0 + td(1), 5 * MiB) + [human("あ", T0 + td(10))]
(ok, why), h = run(recs, CMD)
rb = last_probe(h).get("read_bytes")
rep("K77-10", "止まる: H が「1」でない → h_not_typed_one・read_bytes=4MiB (%s, %s)" % (why, rb), (not ok) and why == "h_not_typed_one" and rb == 4 * MiB)

# (p) probe の read_bytes: 読んだ呼び出しには付き、読む前に止めた呼び出し（agent_id）には付かない
(ok, why), h = run(std([CMD]), CMD)
pr_read = last_probe(h)
(ok2, why2), h2 = run(std([CMD]), CMD, hook_extra={"agent_id": "a1"})
pr_agent = last_probe(h2)
rep("K77-p", "probe: 読んだときは read_bytes あり（%s）・agent_id で止めたときは無し（%s）" % (pr_read.get("read_bytes"), "read_bytes" in pr_agent),
    ok and isinstance(pr_read.get("read_bytes"), int) and pr_read["read_bytes"] > 0 and "read_bytes" not in pr_agent)

# ── 便N: 画面同意票（ADR-1085・設計 design-batch-ticket.md） ──────────────────────────────

def screen_ticket(ops, rec="【おすすめ】"):
    lines = ["次の画面操作をまとめて実行してよいか確認します。", "", "```", "[画面同意票]"]
    lines += ["操作%d: %s" % (i + 1, o) for i, o in enumerate(ops)]
    lines += ["```", "", "1. 上の画面同意票の操作をまとめて実行する" + rec + " 選ぶと、上の操作が番号の順に実行されます", "2. 実行しない"]
    return "\n".join(lines)


def scr(ops, h_off=10):
    return [human("確認して", T0 - td(60)), atext(screen_ticket(ops), T0), human("1", T0 + td(h_off))]


def chrome_calls(recs, cmds, now_off=70, home=None):
    """同じ記録・同じホームに kind="chrome" で cmds を順に check する。[(通すか, 理由)...] と home。"""
    h = home or newhome()
    p = write_tr(h, recs)
    out = []
    for i, c in enumerate(cmds):
        hi = {"session_id": "s1", "transcript_path": p, "tool_input": {"command": c}}
        try:
            out.append(cc.check(hi, c, T0 + td(now_off + i), home=h, kind="chrome"))
        except TypeError as e:  # 直す前のファイルは kind を受けない。試験は FAIL の行で続ける
            out.append((False, "TypeError:%s" % e))
    return out, h


A = ["chrome op-%d" % i for i in range(1, 6)]

# T-N3b: 4MiB を超える記録の後、45分前の「1」の画面同意票 → kind=chrome は通る
recs = [human("x", T0 - td(60)), atext(screen_ticket(A[:1]), T0)] + fill_exact(T0 + td(1), 5 * MiB) + [human("1", T0 + td(10))]
r, h = chrome_calls(recs, [A[0]], now_off=10 + 45 * 60)
rep("T-N3b", "画面同意票は4MiBの外でも、45分前の「1」で通る (%s)" % (r,), r[0] == (True, "ok"))
# T-N3c: 同じ形の [同意票] で 31 分前 → expired
recs = [human("x", T0 - td(60)), atext(ticket([A[0]]), T0)] + fill_exact(T0 + td(1), 5 * MiB) + [human("1", T0 + td(10))]
r, h = chrome_calls(recs, [A[0]], now_off=10 + 31 * 60)
rep("T-N3c", "[同意票] は kind=chrome でも31分前なら expired (%s)" % (r,), r[0] == (False, "expired"))

# T-N4a: 1・3・5 番は通り、その後の 2・4 番は out_of_order
r, h = chrome_calls(scr(A), [A[0], A[2], A[4], A[1], A[3]])
rep("T-N4a", "1→3→5番は通り、その後の2・4番は out_of_order (%s)" % (r,),
    r[:3] == [(True, "ok")] * 3 and r[3:] == [(False, "out_of_order")] * 2)

# T-N4b: 3番の後に 1・2番は out_of_order、票に無い文は no_match
r, h = chrome_calls(scr(A[:3]), [A[2], A[0], A[1], "chrome not-in-ticket"])
rep("T-N4b", "3番の後の1・2番は out_of_order・票に無い文は no_match (%s)" % (r,),
    r == [(True, "ok"), (False, "out_of_order"), (False, "out_of_order"), (False, "no_match")])

# T-N4c: 票に1行だけの文を並行8本 → 通るのは1本
recs = scr(A[:1])
h = newhome()
p = write_tr(h, recs)
hi = {"session_id": "s1", "transcript_path": p, "tool_input": {"command": A[0]}}
res = []
def _chrome_one(res):
    try:
        res.append(cc.check(hi, A[0], T0 + td(70), home=h, kind="chrome")[0])
    except TypeError:  # 直す前のファイルは kind を受けない
        res.append(False)
ths = [threading.Thread(target=_chrome_one, args=(res,)) for _ in range(8)]
[x.start() for x in ths]
[x.join() for x in ths]
rep("T-N4c", "画面同意票でも並行8本で通るのは1本だけ（通った数=%d）" % sum(res), sum(res) == 1 and len(res) == 8)

# T-N4d: 2番が除外 → excluded・台帳に番号2の鍵が無い・3番は通る
ops_d = [A[0], "chrome git reset --hard HEAD", A[2]]
r, h = chrome_calls(scr(ops_d), [ops_d[1], ops_d[2]])
_ld = os.path.join(h, ".claude", "logs", "consent-used.jsonl")
keys_d = [json.loads(x)["key"] for x in open(_ld, encoding="utf-8") if x.strip()] if os.path.exists(_ld) else []
rep("T-N4d", "除外の2番は excluded:・3番は通る・台帳に番号2が無い (%s, %s)" % (r, keys_d),
    r[0][0] is False and r[0][1].startswith("excluded:") and r[1] == (True, "ok") and [k[2] for k in keys_d] == [3])

# T-N4e: 後ろに同じ文（2番と4番）→ 2→その文→3
ops_e = [A[0], "chrome same-x", A[2], "chrome same-x"]
r, h = chrome_calls(scr(ops_e), ["chrome same-x", "chrome same-x", A[2]])
rep("T-N4e", "同じ文は2番→4番と進み、その後の3番は out_of_order (%s)" % (r,),
    r == [(True, "ok"), (True, "ok"), (False, "out_of_order")])

# T-N4f: 台帳に同じ sha・同じ時刻で key[2] が True の行 → ledger_corrupt
recs = scr(A[:2])
def psha(text):
    """parse_ticket の戻り (種類, sha, ops) から sha を取る。読めなければ "none"（直す前のファイルでも FAIL の行で続ける）。"""
    p_ = cc.parse_ticket(text)
    return p_[1] if p_ and len(p_) == 3 else "none"


sha_f = psha(recs[1]["message"]["content"][0]["text"])
h = newhome()
with open(os.path.join(h, ".claude", "logs", "consent-used.jsonl"), "w", encoding="utf-8") as f:
    f.write(json.dumps({"key": [sha_f, recs[2]["timestamp"], True], "used_at": "x"}) + "\n")
r, h = chrome_calls(recs, [A[0]], home=h)
rep("T-N4f", "key[2] が True の壊れた行があれば ledger_corrupt (%s)" % (r,), r[0] == (False, "ledger_corrupt"))

# T-N4g: 台帳の持ち主が違う → ledger_unavailable
_real_getuid = cc.os.getuid
cc.os.getuid = lambda: _real_getuid() + 1
try:
    r, h = chrome_calls(scr(A[:1]), [A[0]])
finally:
    cc.os.getuid = _real_getuid
rep("T-N4g", "台帳の持ち主が違えば ledger_unavailable (%s)" % (r,), r[0] == (False, "ledger_unavailable"))

# T-N5a: 画面同意票で kind なし → ticket_format
(ok, why), h = run(scr(A[:1]), A[0])
rep("T-N5a", "画面同意票を kind なし（Bash）で使うと ticket_format (%s)" % why, (not ok) and why == "ticket_format")

# T-N5b: main()（Bash の見張り）は画面同意票を通さない
import io
_hn = newhome()
_pn = write_tr(_hn, scr(A[:1]))
_real_rh, _real_stdin = cc.real_home, sys.stdin
cc.real_home = lambda: _hn
sys.stdin = io.StringIO(json.dumps({"session_id": "s1", "transcript_path": _pn, "tool_input": {"command": A[0]}}))
try:
    rc_n5b = cc.main()
finally:
    cc.real_home, sys.stdin = _real_rh, _real_stdin
pr_n5b = last_probe(_hn)
rep("T-N5b", "main() は終了コード2・probe の reason は ticket_format（%s, %s）" % (rc_n5b, pr_n5b.get("reason")),
    rc_n5b == 2 and pr_n5b.get("reason") == "ticket_format")

# T-N9: consent-audit の数え方
hn9 = newhome()
hu9 = human("1", T0, "typed")
write_tr(hn9, [hu9])
probes_n9 = [{"type": "consent_probe", "session": "s1", "h_uuid": hu9["uuid"], "now": (T0 + td(45 * M)).isoformat(), "kind": "chrome"},
             {"type": "consent_probe", "session": "s1", "h_uuid": hu9["uuid"], "now": (T0 + td(45 * M)).isoformat()}]
r_n9a = audit.k0_delays(hn9, probes_n9)
r_n9b = audit.k79_counts(hn9, [dict(p, read_bytes=4 * MiB, reason="no_human_input") for p in probes_n9])
r, hl = chrome_calls(scr(A[:1]), [A[0]])
keys_n9 = audit.match_ledger_keys(hl, T0 - td(86400))
sha_n9 = psha(screen_ticket(["chrome item-hash-n9"]))
hh = newhome()
write_tr(hh, [atext(screen_ticket(["chrome item-hash-n9"]), T0)])
hs = newhome()
write_tr(hs, [atext(ticket(["item-hash-n9"]), T0)])
sha_std = hashlib.sha256(ticket(["item-hash-n9"]).encode("utf-8")).hexdigest()
has_screen = audit.consent_ticket_has_hash(hh, sha_n9, "item-hash-n9", T0)
has_std = audit.consent_ticket_has_hash(hs, sha_std, "item-hash-n9", T0)
rep("T-N9", "K0・K79は chrome を60分で数え kind なしは30分で外す・画面同意票の台帳も突き合う・権限の点検は画面同意票を認めない"
    "（%s, %s, %s, %s, %s）" % (r_n9a, r_n9b, keys_n9, has_screen, has_std),
    r_n9a == (1, 0, 0, 0, 1) and r_n9b == (1, 1) and keys_n9 == (1, 0) and has_screen is False and has_std is True)

# T-N2e〜: parse_ticket が None を返す形
txt_ok = screen_ticket(A[:2])
bad = [
    ("e", "[同意票] と [画面同意票] の両方", txt_ok.replace("```\n[画面同意票]", "```\n[同意票]\n[画面同意票]", 1)),
    ("f", "[画面同意票] が2つ", txt_ok.replace("[画面同意票]", "[画面同意票]\n[画面同意票]", 1)),
    ("g", "全角の数字の操作の行だけ", screen_ticket([]).replace("```\n\n1.", "操作１: chrome a\n```\n\n1.", 1)),
    ("h", "選択肢の行が無い", "\n".join(ln for ln in txt_ok.split("\n") if not ln.startswith("1. "))),
    ("i", "[同意票] の選択肢の行がある", txt_ok + "\n1. 上の同意票の操作を実行する"),
    ("j", "操作の行が0", screen_ticket([])),
]
for tid, desc, t in bad:
    rep("T-N2" + tid, "parse_ticket は None: %s" % desc, cc.parse_ticket(t) is None)
rep("T-N2ok", "parse_ticket は正しい画面同意票を (screen, sha, ops) で返す", (cc.parse_ticket(txt_ok) or [None])[0] == "screen")

# T-N2k: kind が bash・chrome 以外 → bad_kind・probe に kind が出る
h = newhome()
hi = {"session_id": "s1", "transcript_path": write_tr(h, scr(A[:1])), "tool_input": {"command": A[0]}}
try:
    res_k = cc.check(hi, A[0], T0 + td(70), home=h, kind="other")
except TypeError as e:
    res_k = (False, "TypeError:%s" % e)
try:
    pr_k = last_probe(h)
except (IndexError, OSError):
    pr_k = {}
rep("T-N2k", "kind=other は bad_kind・probe に kind が出る (%s, %s)" % (res_k, pr_k.get("kind")),
    res_k == (False, "bad_kind") and pr_k.get("kind") == "other" and pr_k.get("reason") == "bad_kind")

print("DONE", flush=True)
