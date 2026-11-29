#!/usr/bin/env python3
"""chrome_op_record.py - Claude in Chrome の道具の返事から、タブの住所を覚える（PostToolUse）。ADR-1085 便1。

設計: docs/handoff/browser-operation-delegation/design.md §5「今のタブの住所の覚え方」。
- 覚えてよいのは tabs_context_mcp の返事の JSON（availableTabs[] の tabId と url）だけ。文の部分は読まない。
- 何があっても exit 0（記録に失敗しても道具の返事を止めない）。返事の生の中身は記録に残さない。
"""
import datetime
import json
import os
import re
import sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import chrome_common as cm  # noqa: E402

TARGET = cm.PREFIX + "tabs_context_mcp"
READ_PAGE = cm.PREFIX + "read_page"

# 設計 §5「覚え方」。[0-9] は ASCII の数字だけ（\d は全角の数字にも当たる）
_ROW_RE = re.compile(r'^\s*(button|tab) "([^"\n]*)" \[(ref_[0-9]+)\]( .*)?$')
_LINK_RE = re.compile(r'^\s*link( "[^"\n]*")? \[(ref_[0-9]+)\] href="([^"\n]*)"( .*)?$')
_REF_ANY_RE = re.compile(r"ref_[0-9]+")
# LF 以外の改行になりうる文字。1つでもあればその返事では何も覚えない
_BAD_BREAKS = ("\r", "\x0b", "\x0c", "\x1c", "\x1d", "\x1e", "\x85", "\u2028", "\u2029")


def response_chunks(resp):
    """tool_response（文字列・塊の並び・{"content": [...]}）から text の塊を1つずつ取り出す。"""
    if isinstance(resp, dict) and isinstance(resp.get("content"), list):
        resp = resp["content"]
    if isinstance(resp, str):
        return [resp]
    if isinstance(resp, list):
        out = []
        for c in resp:
            if isinstance(c, str):
                out.append(c)
            elif isinstance(c, dict) and c.get("type") == "text" and isinstance(c.get("text"), str):
                out.append(c["text"])
        return out
    return []


def parse_tabs(resp):
    """塊ごとに全体を json.loads。availableTabs が list の塊がちょうど1つのときだけ、その list を返す。他は None。"""
    found = []
    for ch in response_chunks(resp):
        try:
            d = json.loads(ch)
        except Exception:
            continue
        if isinstance(d, dict) and isinstance(d.get("availableTabs"), list):
            found.append(d["availableTabs"])
    return found[0] if len(found) == 1 else None


def record_refs(hi, now, h=None):
    """read_page の返事から ref の表を覚える（設計 §5「覚え方」）。何があっても例外を外へ出さない。"""
    try:
        _record_refs(hi, now, h)
    except Exception:
        pass


def _picked_rows(text, ra):
    """返事の文から、覚えてよい行 {ref: {role,name,href}} を取り出す。条件に当たれば空。"""
    if any(c in text for c in _BAD_BREAKS):
        return {}
    counts = {}
    for m in _REF_ANY_RE.findall(text):
        counts[m] = counts.get(m, 0) + 1
    rows = []
    for line in text.split("\n"):
        m = _ROW_RE.match(line)
        if m:
            rows.append((m.group(1), m.group(2), m.group(3), "", line))
            continue
        m = _LINK_RE.match(line)
        if m:
            nm = m.group(1)
            rows.append(("link", nm.strip()[1:-1] if nm else "", m.group(2), m.group(3), line))
    if len(rows) > ra["max_entries"]:
        return {}
    out = {}
    for role, name, ref, href, line in rows:
        if counts.get(ref, 0) != 1 or "\\" in name or "\\" in href or line.count("[ref_") >= 2 \
                or len(name) > ra["max_name_len"]:
            continue
        out[ref] = {"role": role, "name": name, "href": href}
    return out


def _record_refs(hi, now, h):
    ti = hi.get("tool_input")
    if not isinstance(ti, dict):
        return
    tab_id = ti.get("tabId")
    if not isinstance(tab_id, int) or isinstance(tab_id, bool) or tab_id < 1:
        return
    sid = hi.get("session_id")
    sid = sid if isinstance(sid, str) and sid else "?"
    tiers = cm.load_tiers()
    ra = tiers["ref_allow"]
    entries = {}
    with cm.State(h) as st:
        key = cm.State.key(sid, tab_id)
        pend = st.data["refs_pending"].pop(key, None)
        if pend is not None:
            st.dirty = True
        eligible = set(ti.keys()) <= {"tabId", "filter", "max_chars"} and ti.get("filter") == "interactive"
        ok_pend = isinstance(pend, dict) and isinstance(pend.get("epoch"), list) \
            and pend["epoch"] == st.epoch(sid, tab_id)
        tabinfo = st.tab(sid, tab_id)
        url = tabinfo.get("url") if isinstance(tabinfo, dict) and tabinfo.get("status") == "verified" else None
        p = cm.parse_url(url) if isinstance(url, str) else None
        if eligible and ok_pend and p and p["scheme"] == "https" and p["host"] in ra["hosts"]:
            entries = _picked_rows("\n".join(response_chunks(hi.get("tool_response"))), ra)
            if entries:
                st.set_refs(sid, tab_id, url, entries, now.timestamp(), st.epoch(sid, tab_id), ra["max_age_sec"])
    rec = {"ts": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "type": "ref_map", "session": sid, "tabId": tab_id,
           "ref_count": len(entries)}
    if "agent_id" in hi:
        rec["agent_id"] = hi.get("agent_id")
    cm.append_log(rec, h)


def record(hi, now=None, h=None):
    now = now or datetime.datetime.now(datetime.timezone.utc)
    if isinstance(hi, dict) and hi.get("tool_name") == READ_PAGE:
        record_refs(hi, now, h)
        return
    if not isinstance(hi, dict) or hi.get("tool_name") != TARGET:
        return
    sid = hi.get("session_id")
    sid = sid if isinstance(sid, str) and sid else "?"
    tabs = parse_tabs(hi.get("tool_response"))
    entries, counts = [], {}
    if tabs is not None:
        for it in tabs:
            if isinstance(it, dict) and isinstance(it.get("tabId"), int) and not isinstance(it.get("tabId"), bool) \
                    and it.get("tabId") > 0 and isinstance(it.get("url"), str):
                entries.append((it["tabId"], it["url"]))
                counts[it["tabId"]] = counts.get(it["tabId"], 0) + 1
    parsed = tabs is not None and len(entries) > 0
    logged = []
    if entries:
        try:
            with cm.State(h) as st:
                for tid, url in entries:
                    p = cm.parse_url(url)
                    text = p["text"] if p else url
                    if counts[tid] > 1 or p is None:
                        st.mark_unknown(sid, tid, now.timestamp())
                    else:
                        st.set_verified(sid, tid, text, now.timestamp())
                    logged.append({"tabId": tid, "url": text})
                st.clear_all_unknown_if_done(sid)
        except Exception:
            parsed = False
            logged = []
    rec = {"ts": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "type": "tab_context", "session": sid,
           "tab_context_parsed": bool(parsed), "tabs": logged}
    if "agent_id" in hi:
        rec["agent_id"] = hi.get("agent_id")
    cm.append_log(rec, h)


def main():
    try:
        record(json.loads(sys.stdin.read()))
    except Exception:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
