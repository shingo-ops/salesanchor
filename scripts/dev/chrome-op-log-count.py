#!/usr/bin/env python3
"""chrome-op-log-count.py - Chrome の見張りの記録（chrome-ops.jsonl）を数える（ADR-1085 便L・読むだけ）。

使い方: python3 -I -B scripts/dev/chrome-op-log-count.py [--log <path>] [--since <ISO時刻>] [--days <N>] [--tiers <path>]
  --log   既定 ~/.claude/logs/chrome-ops.jsonl
  --since 既定は `site` の欄を持つ最初の行の ts
  --days  既定は区切らない。指定時は since から N 日
  --tiers 既定は docs/handoff/browser-operation-delegation/hooks/tiers.json（ref_allow.hosts を読む）
  表3（便M1）: 「1」なしで通した物（reason が ref_allow の行）を site × ref_role × 名前で数える。
  合計の行（便M1）: 自社アプリのボタンの ref の左押しを、「1」で通した数と一覧で通した数に分けて出す。
標準出力に Markdown を出す。ファイルには何も書かない。
"""
import argparse
import collections
import datetime
import json
import os
import sys

TARGET_REASONS = ("no_consent", "tab_unverified")
PUSH_ACTIONS = {"left_click", "right_click", "double_click", "triple_click", "middle_click", "left_click_drag",
                "type", "key", "hold_key", "left_mouse_down", "left_mouse_up"}


def parse_ts(v):
    if not isinstance(v, str):
        return None
    try:
        return datetime.datetime.fromisoformat(v.replace("Z", "+00:00")).astimezone(datetime.timezone.utc)
    except ValueError:
        return None


def is_target(r):
    return r.get("decision") == "consent_pass" or r.get("reason") in TARGET_REASONS


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    ap = argparse.ArgumentParser()
    ap.add_argument("--log", default=os.path.join(os.path.expanduser("~"), ".claude", "logs", "chrome-ops.jsonl"))
    ap.add_argument("--since")
    ap.add_argument("--days", type=int)
    ap.add_argument("--tiers", default=os.path.join(here, "..", "..", "docs", "handoff", "browser-operation-delegation", "hooks", "tiers.json"))
    a = ap.parse_args()

    with open(a.tiers, encoding="utf-8") as f:
        hosts = set(json.load(f)["ref_allow"]["hosts"])

    rows, unreadable = [], 0
    with open(a.log, encoding="utf-8", errors="replace") as f:
        for line in f:
            if not line.strip():
                continue
            try:
                r = json.loads(line)
            except ValueError:
                unreadable += 1
                continue
            if not isinstance(r, dict):
                unreadable += 1
                continue
            rows.append(r)

    since = parse_ts(a.since) if a.since else None
    if a.since and since is None:
        print("--since が読めません: %s" % a.since, file=sys.stderr)
        return 2
    if since is None:
        for r in rows:
            if "site" in r:
                since = parse_ts(r.get("ts"))
                if since is not None:
                    break
    until = since + datetime.timedelta(days=a.days) if (since is not None and a.days is not None) else None
    if since is not None:
        sel = []
        for r in rows:
            ts = parse_ts(r.get("ts"))
            if ts is None or ts < since or (until is not None and ts >= until):
                continue
            sel.append(r)
        rows = sel
    tg = [r for r in rows if is_target(r)]

    k1a = sum(1 for r in tg if "site" not in r or "click_by" not in r or r.get("log_detail_error") is True)
    cp = [r for r in tg if r.get("decision") == "consent_pass"]
    unk = [r for r in cp if "site" in r and r["site"] is None]
    k1b_none = sum(1 for r in unk if r.get("tab_status") == "none")
    k1b_tid = sum(1 for r in unk if "tab_id" in r and r["tab_id"] is None)
    k1b_unknown = sum(1 for r in unk if r.get("tab_status") == "unknown")
    k2 = sum(1 for r in tg if r.get("click_by") == "ref" and "ref_role" not in r and "ref_check" not in r)

    print("# Chrome 操作の記録の数え")
    print("")
    print("- 期間: %s 〜 %s" % (since.strftime("%Y-%m-%dT%H:%M:%SZ") if since else "（指定なし）",
                                until.strftime("%Y-%m-%dT%H:%M:%SZ") if until else "（指定なし）"))
    print("- 対象の行（consent_pass・no_consent・tab_unverified）: %d" % len(tg))
    print("")
    print("K1a 欠け: %d" % k1a)
    print("K1b サイト不明: %d（tab_status=none %d・tab_id=null %d・tab_status=unknown %d）" % (len(unk), k1b_none, k1b_tid, k1b_unknown))
    print("K2 欠け: %d" % k2)
    print("")

    def cat(r):
        if r.get("decision") == "consent_pass":
            return 0
        return 1 if r.get("reason") == "no_consent" else 2

    t1 = collections.defaultdict(lambda: [0, 0, 0])
    for r in tg:
        site = r["site"] if "site" in r and r["site"] is not None else ("サイト不明" if "site" in r else "（欄なし）")
        key = (site, str(r.get("tool")), str(r.get("action")), str(r.get("click_by")), str(r.get("ref_check")))
        t1[key][cat(r)] += 1
    print("## 表1: サイト × tool × action × click_by × ref_check")
    print("")
    print("| site | tool | action | click_by | ref_check | consent_pass | no_consent | tab_unverified |")
    print("|---|---|---|---|---|---|---|---|")
    for k in sorted(t1):
        v = t1[k]
        print("| %s | %s | %s | %s | %s | %d | %d | %d |" % (k + (v[0], v[1], v[2])))
    print("")

    t2 = collections.Counter()
    for r in tg:
        if r.get("site") not in hosts or "ref_role" not in r:
            continue
        if "ref_name_masked" in r and r["ref_name_masked"]:
            what = "伏せた名前"
        elif "ref_name" in r:
            what = str(r["ref_name"])
        elif "ref_href" in r:
            what = str(r["ref_href"])
        elif r.get("ref_href_listed") is False:
            what = "一覧の外のリンク"
        elif "ref_name_len" in r:
            what = "タブ"
        else:
            what = "（押した物の欄なし）"
        t2[(str(r["ref_role"]), what)] += 1
    print("## 表2: 自社アプリで押した物（ref_role × 名前・住所）")
    print("")
    print("| ref_role | 押した物 | 数 |")
    print("|---|---|---|")
    for k in sorted(t2):
        print("| %s | %s | %d |" % (k[0], k[1], t2[k]))
    print("")

    t3 = collections.Counter()
    for r in rows:
        if r.get("reason") != "ref_allow":
            continue
        role = str(r.get("ref_role"))
        if role == "button":
            what = str(r.get("ref_name"))
        elif role == "tab":
            what = "(タブ)"
        elif role == "link":
            what = str(r.get("ref_href"))
        else:
            what = "(欄なし)"
        t3[(str(r.get("site")), role, what)] += 1
    print("## 表3: 「1」なしで通した物（ref_allow）")
    print("")
    print("| site | ref_role | 名前 | 数 |")
    print("|---|---|---|---|")
    for k in sorted(t3):
        print("| %s | %s | %s | %d |" % (k + (t3[k],)))
    print("")

    def own_btn(r):
        return (r.get("site") in hosts and r.get("tool") == "computer" and r.get("action") == "left_click"
                and r.get("click_by") == "ref" and r.get("ref_role") == "button")

    print("自社アプリのボタンを「1」で通した数: %d" % sum(1 for r in rows if own_btn(r) and r.get("decision") == "consent_pass"))
    print("自社アプリのボタンを一覧で通した数: %d" % sum(1 for r in rows if own_btn(r) and r.get("reason") == "ref_allow"))
    print("")

    print("## 危ない操作の候補")
    print("")
    for r in rows:
        dw = r.get("ref_check") == "deny_word"
        outside = (r.get("decision") == "consent_pass" and r.get("site") not in hosts
                   and ((r.get("tool") == "computer" and r.get("action") in PUSH_ACTIONS) or r.get("tool") == "form_input"))
        if dw or outside:
            site = r["site"] if r.get("site") is not None else "サイト不明"
            print("- %s | %s | %s | %s | %s | %s" % (r.get("ts"), site, r.get("tool"), r.get("action"), r.get("ref_check"),
                                                    r.get("ref_name", "")))
    print("")
    print("読めない行 %d" % unreadable)
    return 0


if __name__ == "__main__":
    sys.exit(main())
