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
_LONG_ALNUM = re.compile(r"[A-Za-z0-9]{8,}")
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")
_TOKEN = re.compile(r'''[^\t\n\f\r :="'{}\[\](),;&<>#]+''')
_KEY = re.compile(r"[A-Za-z_][A-Za-z0-9_.-]{0,31}")
_KEY_BEFORE = "\t\n\f\r {([,;&\"'"
_KEY_AFTER = re.compile(r'''[ "']*[:=]''')


def _mask_tokens(text: str) -> str:
    # design.md §2-2 第 7.3 版の段②: 名前の形で前が区切りの始まり、後ろが : か = の語だけ残し、ほかの語は # にする
    def repl(match):
        token = match.group(0)
        if (
            _KEY.fullmatch(token)
            and (match.start() == 0 or text[match.start() - 1] in _KEY_BEFORE)
            and _KEY_AFTER.match(text, match.end())
        ):
            return token
        return "#"

    return _TOKEN.sub(repl, text)


def _mask_prefix(prefix: str, spans) -> str:
    # design.md §2-2 第 7.3 版の 4 段: 当てた値の範囲 → 名前でない語 → 8 文字以上の英数字 → 後ろ 40 文字と制御文字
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
    masked = _mask_tokens("".join(parts))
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


# design.md §2-2 第 8.1 版「受付の記録の頼まれた道の中の当たり」: nginx と uvicorn の受付の記録だけを見る
_ACCESS_LINES = [
    re.compile(r'^[^\t\n\f\r ]+ [^\t\n\f\r ]+ [^\t\n\f\r ]+ \[[^\]]*\] "((?:[^"\x5c]|\x5c.)*)" (\d{3}) ', re.ASCII),
    re.compile(r'^INFO: +[^\t\n\f\r ]+ - "((?:[^"\x5c]|\x5c.)*)" (\d{3}) ', re.ASCII),
]
_REQUEST = re.compile(r"^[A-Z]+ /[^ ]* HTTP/\d(?:\.\d)?$", re.ASCII)
_REQUEST_LINE_RULES = ("C3", "C8")


def _in_request_line(line: str, rule: str, start: int) -> bool:
    # 外すのは C3・C8 だけ。値の始まりが頼まれた道の中で、断った・回した返事か、壊れた頼みか、`?` より前のとき
    if rule not in _REQUEST_LINE_RULES:
        return False
    for access in _ACCESS_LINES:
        match = access.match(line)
        if match:
            break
    else:
        return False
    begin, end = match.span(1)
    if not begin <= start < end:
        return False
    request = match.group(1)
    if 300 <= int(match.group(2)) <= 499:
        return True
    if not _REQUEST.match(request):
        return True
    question = request.find("?")
    return question < 0 or start < begin + question


def classify_line(line: str) -> list[tuple[str, str, int, str, bool]]:
    folded = rx.fold(line)
    found = []
    for rule, pattern in _COMPILED:
        for match in pattern.finditer(folded):
            group = 1 if pattern.groups and match.group(1) is not None else 0
            found.append((rule, match.start(group), match.end(group), match.group(group)))
    spans = [(start, end) for _, start, end, _ in found]
    return [
        (
            rule,
            _mask_prefix(line[:start], spans),
            len(value),
            _classes(value),
            _in_request_line(line, rule, start),
        )
        for rule, start, _, value in found
    ]


def scan_line(line: str) -> list[tuple[str, str, int, str]]:
    return [hit[:4] for hit in classify_line(line)]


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


def summarize(lines_iter, allowed):
    """行を数える。(rows, lines, per_rule, request_line_hits, not_allowlisted) を返す。"""
    counts = collections.Counter()
    request_line_counts = collections.Counter()
    lines = 0
    for raw in lines_iter:
        line = raw.removesuffix("\n").removesuffix("\r")
        lines += 1
        for hit in classify_line(line):
            if hit[4]:
                request_line_counts[hit[0]] += 1
            else:
                counts[hit[:4]] += 1

    order = {rule: index for index, (rule, _) in enumerate(RULES)}
    per_rule = dict.fromkeys(order, 0)
    for rule, count in request_line_counts.items():
        per_rule[rule] += count
    not_allowlisted = 0
    rows = []
    for key, count in sorted(counts.items(), key=lambda item: (order[item[0][0]], -item[1], item[0])):
        rule, prefix, value_len, classes = key
        is_allowed = (rule, prefix, value_len) in allowed
        per_rule[rule] += count
        if not is_allowed:
            not_allowlisted += count
        rows.append((rule, prefix, value_len, classes, count, int(is_allowed)))
    return rows, lines, per_rule, sum(request_line_counts.values()), not_allowlisted


def main(argv=None) -> int:
    default_allowlist = os.path.join(os.path.dirname(os.path.abspath(__file__)), "allowlist.tsv")
    parser = argparse.ArgumentParser(description="秘密らしき値を数える（値は出さない）")
    parser.add_argument("--allowlist", default=default_allowlist)
    parser.add_argument("files", nargs="*", metavar="FILE")
    args = parser.parse_args(argv)

    allowed = load_allowlist(args.allowlist)
    rows, lines, per_rule, request_line_hits, not_allowlisted = summarize(_read_lines(args.files), allowed)

    sys.stdout.reconfigure(encoding="utf-8")
    print("rule\tprefix_mask\tvalue_len\tclasses\tcount\tallowlisted")
    for row in rows:
        print("\t".join(str(column) for column in row))
    print(f"# lines={lines}")
    print("# hits " + " ".join(f"{rule}={count}" for rule, count in per_rule.items()))
    print(f"# request_line_hits={request_line_hits}")
    print(f"# not_allowlisted={not_allowlisted}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
