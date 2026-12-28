#!/usr/bin/env python3
"""ログの中の秘密らしき値を式 C1〜C9 で数える（design.md §2-2）。値と元の行は出さない。"""
import argparse
import collections
import io
import os
import re
import sys

import rx

RULES = [
    (
        "C1",
        r'''(?i)\b(?:[a-z0-9]+[_-])*(?:pass(?:word|wd)?|pwd|secret|api[_-]?key|access[_-]?key|private[_-]?key|credentials?|cookie)\x5c?["']?\s*[:=]\s*\x5c?["']?(?![*/])([^\s"'\x5c,&}<>]+)''',
    ),
    (
        "C2",
        r'''(?i)\b(?:(?:[a-z0-9]+[_-])*(?:token|refresh|auth(?:orization)?|sig(?:nature)?(?:-\d+)?)\x5c?["']?\s*[:=]\s*\x5c?["']?(?:(?:bearer|basic|bot|token|digest)\s+)?|bearer(?:\s|\u3000|\xa0)+)(?:sha(?:1|256)=)?(?!\*)(?=[^\s"'\x5c,&}<>*=]*[0-9])([^\s"'\x5c,&}<>*=]{8,})''',
    ),
    (
        "C3",
        r'''(?<![A-Za-z0-9+_-])(?<!SHA256:)(?<!SHA1:)(?![0-9a-f]{40}(?![0-9a-f]))(?![0-9a-f]{64}(?![0-9a-f]))([A-Za-z0-9+_-]{40,}={0,2})(?![A-Za-z0-9+_-])''',
    ),
    (
        "C4",
        r'''(?i)://[^/\s@*"']*:(?!\*)([^@\s"'?#]+)@''',
    ),
    (
        "C5",
        r'''(?i)(?:[?&;]|%3f|%26)[a-z_]*(?:token|key|code|sig|secret|pass)[a-z_]*(?:=|%3d)(?!\*)([^&\s"']{6,})''',
    ),
    (
        "C6",
        r'''\b(?:sk-|AIza|gh[pousr]_|github_pat_|EAA|eyJ)[A-Za-z0-9_-]{16,}''',
    ),
    (
        "C7",
        r'''(?i)(?:redis-cli\b.*\s-a|--(?:require)?pass(?:word)?)[ =](?!\*)([^\t\n\f\r ]{4,})''',
    ),
    (
        "C8",
        r'''(?i)\bpass(?:word)?\s+(?!for\b)(?=[^\t\n\f\r ]*\d)([^\t\n\f\r ]{6,})''',
    ),
    (
        "C9",
        r'''(?i)b["'](?:set-)?cookie["'],\s*b["'](?!\*)''',
    ),
]

_COMPILED = [(rule, rx.go_compat(pattern)) for rule, pattern in RULES]
_AFTER_DELIM = re.compile(r'''([:=])(?!/)[^\t\n\f\r "',&}<>#]+''')
_LONG_ALNUM = re.compile(r"[A-Za-z0-9]{8,}")
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")


def _mask_prefix(prefix: str, spans) -> str:
    # design.md §2-2 第 7.2 版の 4 段: 当てた値の範囲 → 区切りの後ろ → 8 文字以上の英数字 → 後ろ 40 文字と制御文字
    covered = [False] * len(prefix)
    for start, end in spans:
        for index in range(max(start, 0), min(end, len(prefix))):
            covered[index] = True
    parts = []
    index = 0
    while index < len(prefix):
        if covered[index]:
            while index < len(prefix) and covered[index]:
                index += 1
            parts.append("#")
        else:
            parts.append(prefix[index])
            index += 1
    masked = _AFTER_DELIM.sub(r"\1#", "".join(parts))
    masked = _LONG_ALNUM.sub("#", masked)[-40:]
    return _CONTROL.sub("?", masked)


def _classes(value: str) -> str:
    result = ""
    if re.search(r"[A-Za-z]", value):
        result += "a"
    if re.search(r"[0-9]", value):
        result += "d"
    if re.search(r"[^A-Za-z0-9]", value):
        result += "s"
    return result


def scan_line(line: str) -> list[tuple[str, str, int, str]]:
    folded = rx.fold(line)
    found = []
    for rule, pattern in _COMPILED:
        for match in pattern.finditer(folded):
            group = 1 if pattern.groups and match.group(1) is not None else 0
            found.append((rule, match.start(group), match.end(group), match.group(group)))
    spans = [(start, end) for _, start, end, _ in found]
    return [
        (rule, _mask_prefix(line[:start], spans), len(value), _classes(value))
        for rule, start, _, value in found
    ]


def load_allowlist(path) -> set[tuple[str, str, int]]:
    allowed = set()
    with open(path, encoding="utf-8") as handle:
        for raw in handle:
            row = raw.rstrip("\r\n")
            if not row or row.startswith("#"):
                continue
            columns = row.split("\t")
            allowed.add((columns[0], columns[1], int(columns[2])))
    return allowed


def _read_lines(files):
    if not files:
        stream = io.TextIOWrapper(sys.stdin.buffer, encoding="utf-8", errors="replace", newline="\n")
        yield from stream
        return
    for path in files:
        with open(path, encoding="utf-8", errors="replace", newline="\n") as handle:
            yield from handle


def main(argv=None) -> int:
    default_allowlist = os.path.join(os.path.dirname(os.path.abspath(__file__)), "allowlist.tsv")
    parser = argparse.ArgumentParser(description="秘密らしき値を数える（値は出さない）")
    parser.add_argument("--allowlist", default=default_allowlist)
    parser.add_argument("files", nargs="*", metavar="FILE")
    args = parser.parse_args(argv)

    allowed = load_allowlist(args.allowlist)
    counts = collections.Counter()
    lines = 0
    for raw in _read_lines(args.files):
        line = raw.removesuffix("\n").removesuffix("\r")
        lines += 1
        counts.update(scan_line(line))

    sys.stdout.reconfigure(encoding="utf-8")
    order = {rule: index for index, (rule, _) in enumerate(RULES)}
    per_rule = dict.fromkeys(order, 0)
    not_allowlisted = 0
    print("rule\tprefix_mask\tvalue_len\tclasses\tcount\tallowlisted")
    for key, count in sorted(counts.items(), key=lambda item: (order[item[0][0]], -item[1], item[0])):
        rule, prefix, value_len, classes = key
        is_allowed = (rule, prefix, value_len) in allowed
        per_rule[rule] += count
        if not is_allowed:
            not_allowlisted += count
        print(f"{rule}\t{prefix}\t{value_len}\t{classes}\t{count}\t{int(is_allowed)}")
    print(f"# lines={lines}")
    print("# hits " + " ".join(f"{rule}={count}" for rule, count in per_rule.items()))
    print(f"# not_allowlisted={not_allowlisted}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
