#!/usr/bin/env python3
"""logcli の jsonl の line の値だけを伏せ直し、伏せた後の当たりの数を書く（design.md §3 の 4.・5.）。行の中身は出さない。"""
import argparse
import json
import sys

import count_suspects
import rx


class BadLine(Exception):
    def __init__(self, number):
        super().__init__(number)
        self.number = number


def redacted_lines(source, destination, patterns):
    # 1 行ずつ伏せて書き戻し、伏せた後の line の値を順に返す
    for number, raw in enumerate(source, 1):
        try:
            obj = json.loads(raw.decode("utf-8"))
            if not isinstance(obj, dict) or not isinstance(obj.get("line"), str):
                raise ValueError("line")
            obj["line"] = rx.redact(obj["line"], patterns)
            encoded = (json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
        except (ValueError, RecursionError):
            raise BadLine(number) from None
        destination.write(encoded)
        yield obj["line"]


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="jsonl の line を伏せ直す（値は出さない）")
    parser.add_argument("--promtail", required=True)
    parser.add_argument("--allowlist", required=True)
    parser.add_argument("input")
    parser.add_argument("output")
    parser.add_argument("counts")
    args = parser.parse_args(argv)

    patterns = rx.load_replace_patterns(args.promtail)
    allowed = count_suspects.load_allowlist(args.allowlist)
    try:
        with open(args.input, "rb") as source, open(args.output, "wb") as destination:
            _, lines, per_rule, _, not_allowlisted = count_suspects.summarize(
                redacted_lines(source, destination, patterns), allowed
            )
    except BadLine as error:
        print(f"bad_jsonl line={error.number}", file=sys.stderr)
        return 2

    with open(args.counts, "w", encoding="utf-8") as handle:
        handle.write(f"lines={lines}\n")
        handle.write("hits " + " ".join(f"{rule}={count}" for rule, count in per_rule.items()) + "\n")
        handle.write(f"not_allowlisted={not_allowlisted}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
