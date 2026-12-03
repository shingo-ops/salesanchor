#!/usr/bin/env python3
"""chrome-allowlist-usage.py - 「1」なしで通すボタンの名前の使い所を数える（ADR-1085 便M1・読むだけ）。

使い方: python3 -I -B scripts/dev/chrome-allowlist-usage.py [--names <path>] [--src <dir>] [--ja <path>] [--snapshot <path>] [--print-json]
  --names     既定 docs/handoff/browser-operation-delegation/hooks/tiers.json（ref_allow.button_names を読む）
  --src       既定 frontend/src
  --ja        既定 <src>/locales/ja.json
  --snapshot  既定 docs/handoff/browser-operation-delegation/allowlist-usage-snapshot.json
  --print-json 比べずに、結果の JSON を標準出力に出すだけ（控えを作るとき用）

名前ごとに、ja.json から値が名前と完全に一致する鍵を拾い、<src> の .ts・.tsx・.js・.jsx（locales・.test.・.stories.・__tests__ を除く）で次を探す。
  (a) 鍵の文字全体が引用符で囲まれて出る
  (b) `${...}.<鍵の最後の部分>` の形（バッククォートの中）
  (c) 名前の文字そのものが引用符か > < で囲まれて出る
控えと比べ、増えた使い所があれば `## 増えた使い所` の下に出して終わりの値 1、無ければ `増えた使い所 0` で終わりの値 0。
何があってもファイルには書かない。
"""
import argparse
import json
import os
import re
import sys

EXTS = (".ts", ".tsx", ".js", ".jsx")
QUOTES = ("\"", "'", "`")


def flatten(obj, prefix=""):
    out = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            out += flatten(v, prefix + "." + k if prefix else k)
    elif isinstance(obj, str):
        out.append((prefix, obj))
    return out


def source_files(src):
    res = []
    for dp, dns, fns in os.walk(src):
        rel_dir = os.path.relpath(dp, src)
        parts = [] if rel_dir == "." else rel_dir.split(os.sep)
        if "locales" in parts or "__tests__" in parts:
            continue
        dns[:] = [d for d in dns if d not in ("locales", "__tests__")]
        for fn in fns:
            if not fn.endswith(EXTS) or ".test." in fn or ".stories." in fn:
                continue
            res.append(os.path.join(dp, fn))
    return sorted(res)


def usage(names, src, ja_path):
    with open(ja_path, encoding="utf-8") as f:
        flat = flatten(json.load(f))
    keys = {n: [k for k, v in flat if v == n] for n in names}
    files = []
    for p in source_files(src):
        with open(p, encoding="utf-8", errors="replace") as f:
            files.append((os.path.relpath(p, src).replace(os.sep, "/"), f.read()))
    result = {}
    for n in names:
        hit = set()
        for rel, text in files:
            found = False
            for k in keys[n]:
                if any(q + k + q in text for q in QUOTES):
                    found = True
                    break
                last = k.rsplit(".", 1)[-1]
                if re.search(r"`\$\{[^`]*\}\." + re.escape(last) + r"`", text):
                    found = True
                    break
            if not found:
                if any(q + n + q in text for q in QUOTES) or (">" + n + "<") in text:
                    found = True
            if found:
                hit.add(rel)
        result[n] = sorted(hit)
    return {n: result[n] for n in sorted(result)}


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    base = os.path.join(here, "..", "..", "docs", "handoff", "browser-operation-delegation")
    ap = argparse.ArgumentParser()
    ap.add_argument("--names", default=os.path.join(base, "hooks", "tiers.json"))
    ap.add_argument("--src", default="frontend/src")
    ap.add_argument("--ja")
    ap.add_argument("--snapshot", default=os.path.join(base, "allowlist-usage-snapshot.json"))
    ap.add_argument("--print-json", action="store_true")
    a = ap.parse_args()
    ja = a.ja or os.path.join(a.src, "locales", "ja.json")

    with open(a.names, encoding="utf-8") as f:
        names = json.load(f)["ref_allow"]["button_names"]
    res = usage(names, a.src, ja)

    if a.print_json:
        print(json.dumps(res, ensure_ascii=False, indent=2, sort_keys=True))
        return 0

    with open(a.snapshot, encoding="utf-8") as f:
        snap = json.load(f)
    added = []
    for n in sorted(res):
        old = set(snap.get(n, []))
        for p in res[n]:
            if p not in old:
                added.append((n, p))
    print("# 一覧の名前の使い所")
    print("")
    print("- 名前の数: %d・使い所のパスの数（延べ）: %d" % (len(res), sum(len(v) for v in res.values())))
    if added:
        print("")
        print("## 増えた使い所")
        for n, p in added:
            print("- %s: %s" % (n, p))
        return 1
    print("増えた使い所 0")
    return 0


if __name__ == "__main__":
    sys.exit(main())
