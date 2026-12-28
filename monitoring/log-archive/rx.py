# design.md §2-1 の決まりの写し: Go（Promtail）の正規表現と同じ意味で Python の re を使う。
# re.ASCII で組み立て、\s は [\t\n\f\r ] に置き換え、\S は使わない。
# 当てる行は fold() で長い s とケルビン記号を s と k にそろえる（位置はずれない）。
import re

_SPACE = r"\t\n\f\r "


def go_compat(pattern: str) -> re.Pattern:
    out = []
    in_class = False
    i = 0
    while i < len(pattern):
        char = pattern[i]
        if char == "\\" and i + 1 < len(pattern):
            pair = pattern[i : i + 2]
            if pair == r"\S":
                raise ValueError(r"\S は Go と意味がずれるため使わない")
            if pair == r"\s":
                out.append(_SPACE if in_class else "[" + _SPACE + "]")
            else:
                out.append(pair)
            i += 2
            continue
        if char == "[" and not in_class:
            in_class = True
        elif char == "]" and in_class:
            in_class = False
        out.append(char)
        i += 1
    return re.compile("".join(out), re.ASCII)


def fold(line: str) -> str:
    return line.replace("\u017f", "s").replace("\u212a", "k")
