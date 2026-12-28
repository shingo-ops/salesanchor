# 実装カード 便1b の前 直し1: 前の部分の伏せ方を強くし、偽の鍵を gitleaks の除外に足す

- 親: `docs/handoff/log-retention-archive/design.md`（正）§2-2 の「前の部分を伏せた形」（第 7.2 版）。前のカードは `docs/handoff/log-retention-archive/card-count.md`。
- 状態: PO 実装承認済み（2026-12-28「1」。同じ日に「このまま伏せ字の作業まで進める」で「1」）。担当はクラウドの Sonnet。PR・審査・GO 記録・マージは Opus が行う。
- 読んだ節: docs/handoff/design-partner-card-ops/guards/00-common.md・guards/03-file.md・guards/04-worktree.md・guards/10-executor.md。
- 最初に「受領確認: 記録の保管 便1b の前 直し1」と報告する。報告の冒頭に「本報告はカード 記録の保管 便1b の前 直し1 の実行結果である」と書く。
- 本カードの許可・禁止は過去便の禁止条項をすべて上書きする。1便1目的（マージ前の審査の 2 件を直す）。

## なぜ（マージ前の審査の結果。2026-12-28）

1. 前の部分を伏せた形に、同じ行の前にある短い値や記号を挟んだ値が残る。例: `password=p4ss/w0rd token=9f8e7d6c5b4a` の C2 の前の部分が `#=p4ss/w0rd token=` になる。
2. 必須の確かめ gitleaks が、試験とカードの偽の鍵 4 つ（generic-api-key）で赤。前の例（`.gitleaks.toml` の「PR #5013 の履歴に残るため除外」など）にならい、値そのものを除外に足す。偽の鍵は PR の履歴に残るので、値を変えても赤は消えない。

## 根拠（Opus が確かめた事実。2026-12-28）

- 下の新しい `_mask_prefix` と `scan_line` を Opus が手元の Python で流した。試験の見本の全部と 1 行に値が 2 つある行 5 形で、前の部分の 42 個に偽の値は 0 個。当たる式の番号は今の版と全部同じ（違い 0 行）。`test_prefix_mask` の `user=# #=` と ALLOWED の 3 行の前の部分も今と同じ。
- gitleaks が赤にした行: `monitoring/log-archive/test_count_suspects.py` の 22・25・26・33 行、`docs/handoff/log-retention-archive/card-count.md` の 154・157・158・165 行。値は `AbCd1234EfGh`・`9f8e7d6c5b4a`・`a1b2c3d4e5f6`・`AbC123xyz789`。

## 触るファイル（これ以外は 1 文字も変えない）

- `monitoring/log-archive/count_suspects.py`
- `monitoring/log-archive/test_count_suspects.py`
- `.gitleaks.toml`

## やること

0. 場所: 依頼文のとおり、`release/log-archive-count-suspects` の作業場所で `git merge --no-edit origin/release/log-archive-count-suspects` まで済ませる。

1. `monitoring/log-archive/count_suspects.py` の次の部分を Edit で置き換える。

置き換える前:

```python
_COMPILED = [(rule, rx.go_compat(pattern)) for rule, pattern in RULES]
_LONG_ALNUM = re.compile(r"[A-Za-z0-9]{8,}")
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")


def _mask_prefix(prefix: str) -> str:
    masked = _LONG_ALNUM.sub("#", prefix)[-40:]
    return _CONTROL.sub("?", masked)
```

置き換えた後:

```python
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
```

2. 同じファイルの `scan_line` を Edit で置き換える。

置き換える前:

```python
def scan_line(line: str) -> list[tuple[str, str, int, str]]:
    folded = rx.fold(line)
    hits = []
    for rule, pattern in _COMPILED:
        for match in pattern.finditer(folded):
            group = 1 if pattern.groups and match.group(1) is not None else 0
            value = match.group(group)
            start = match.start(group)
            hits.append((rule, _mask_prefix(line[:start]), len(value), _classes(value)))
    return hits
```

置き換えた後:

```python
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
```

3. `monitoring/log-archive/test_count_suspects.py` の `test_prefix_mask` の直後（`def test_go_compat_space(self):` の前）に、次の試験を Edit で足す（前後に空行 1 つ）。

```python
    def test_prefix_mask_two_values(self):
        cases = [
            (
                "password=Hunter2xyz api_key: AbCd1234EfGh",
                [("C1", "#=", 10, "ad"), ("C1", "#=# api_key: ", 12, "ad")],
            ),
            ("id=ab12 password=Hunter2xyz", [("C1", "id=# #=", 10, "ad")]),
            (
                "password=p4ss/w0rd token=9f8e7d6c5b4a",
                [("C1", "#=", 9, "ads"), ("C2", "#=# token=", 12, "ad")],
            ),
        ]
        for index, (line, expected) in enumerate(cases):
            self.assertEqual(count_suspects.scan_line(line), expected, f"case[{index}]")
```

4. `.gitleaks.toml` の `[allowlist]` の `regexes` の最後の項目 `"v102_condition_heading",` の次の行に、次の 5 行を Edit で足す（字下げは空白 2 つ）。

```toml
  # 記録の保管の数える道具の試験 monitoring/log-archive/test_count_suspects.py とカードの偽の鍵（実値でない。PR #6022 の履歴に残るため除外）
  "AbCd1234EfGh",
  "9f8e7d6c5b4a",
  "a1b2c3d4e5f6",
  "AbC123xyz789",
```

## 確かめること（生出力を報告に全文）

1. `git diff --stat origin/release/log-archive-count-suspects` で、変わったのが上の 3 本だけ。
2. `python3 monitoring/log-archive/test_count_suspects.py -v` で 13 件すべて ok（前の 12 件と新しい 1 件）。
3. `git diff origin/release/log-archive-count-suspects -- .gitleaks.toml` で、足した 5 行だけ。
4. `printf 'password=Hunter2xyz api_key: AbCd1234EfGh\n' | python3 monitoring/log-archive/count_suspects.py` の出力に `Hunter2xyz` と `AbCd1234EfGh` が無い。

## 想定される分岐

- 確かめ 2 で落ちる試験があったら、試験名と知らせの文を全文書いて、commit しないで NEEDS_DECISION: で止める。期待値は書き換えない。
- 置き換える前の文字が見つからないときは、その手順で止めて NEEDS_DECISION: で止める。

## 提出

- 3 本だけを `git add` し、1 つの commit にする。文: `fix(monitoring): mask earlier values in suspect counter prefix and allowlist fake keys for gitleaks (K20)`。最後の行に `Co-Authored-By: Claude Sonnet 5.6 <noreply@anthropic.com>`。
- `git -C 作業場所のフルパス push -u origin release/log-archive-count-suspects` を単独で流す。PR は作らない。
- 報告の最後の行を DONE・BLOCKED:・NEEDS_DECISION: のどれかにする。

## 停止したとき

- フックや自動判定に止められたら、言い換えて再試行せず、その場で停止する。止まった手順・最後のコマンド・理由の原文を報告し、BLOCKED: で終える。

END OF CARD
