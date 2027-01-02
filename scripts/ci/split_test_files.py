#!/usr/bin/env python3
"""試験ファイルを、ファイルごとの秒数で CI の台へ配る。

使い方: split_test_files.py <全ファイルの一覧> <秒数の表> <台の数> <台の番号(1から)>

- 秒数の表は「秒<TAB>道」。`#` で始まる行と空の行は飛ばす。
- 表に無いファイルは、表にある値の中央値で数える。
- 秒数の長い順（同じ秒数は道の名前の順）に、合計がいちばん軽い台
  （同じなら番号の小さい台）へ1つずつ配る。
- 選んだ台のファイルを標準出力へ1行1つ、件数と各台の合計秒を標準エラーへ出す。
"""
import statistics
import sys
from collections import Counter


def read_list(path):
    with open(path, encoding="utf-8") as f:
        return [line.rstrip("\n") for line in f if line.strip()]


def read_durations(path):
    durations = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.rstrip("\n")
            if not line.strip() or line.startswith("#"):
                continue
            seconds, name = line.split("\t", 1)
            durations[name] = float(seconds)
    return durations


def split(files, durations, count):
    median = statistics.median(durations.values())
    shards = [[] for _ in range(count)]
    totals = [0.0] * count
    for name in sorted(files, key=lambda n: (-durations.get(n, median), n)):
        index = min(range(count), key=lambda i: (totals[i], i))
        shards[index].append(name)
        totals[index] += durations.get(name, median)
    return shards, totals


def main(argv):
    if len(argv) != 4:
        print("usage: split_test_files.py <list> <durations> <count> <number>", file=sys.stderr)
        return 1
    files = read_list(argv[0])
    durations = read_durations(argv[1])
    count = int(argv[2])
    number = int(argv[3])
    if count < 1 or not 1 <= number <= count:
        print(f"ERROR: shard number {number} is out of range 1..{count}", file=sys.stderr)
        return 1

    shards, totals = split(files, durations, count)

    placed = Counter(name for shard in shards for name in shard)
    if placed != Counter(files) or any(times != 1 for times in placed.values()):
        print("ERROR: every file must be placed in exactly one shard", file=sys.stderr)
        return 1

    unknown = sum(1 for name in files if name not in durations)
    print(f"all={len(files)} unknown={unknown}", file=sys.stderr)
    for i, total in enumerate(totals, start=1):
        print(f"shard {i}: files={len(shards[i - 1])} seconds={total:.1f}", file=sys.stderr)

    for name in sorted(shards[number - 1]):
        print(name)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
