CARD-CHROME-INVISIBLE-CHAR-2（1枚目の直し）
読んだ節: card-invisible-char.md 手順2、commit 2698932c1 の差分
照合の結果: 全コマンドを cd で始めた。1手順1コマンド。プレースホルダ無し。

発行: POの委任に基づくClaude Opus発行。PO の実装承認 2026-11-30（チャットで「1」）の範囲の直し。
実行役: クラウドの Sonnet。

なぜ直すか
  1枚目は試験の住所を「逆斜線 u ＋4桁」の書き表しで書く決まりだった。commit 2698932c1 では、scripts/dev/chrome-guard-tests.py の T1-U の塊（「# T1-U:」の行から「# T2: 」の行の前まで）に、見えない文字そのものが8行入った。U+202E は画面の文字の並びを逆にして見せるので、審査で読み違える。
  Opus が手元の写しで下の台本を試し、直した後の Python の構文木が直す前と同じこと（試験の中身が変わらないこと）を確かめた。

触る物（これ以外は1文字も変えない）
  scripts/dev/chrome-guard-tests.py の T1-U の塊だけ。塊の外にある前からの見えない文字（865・866・1001・1012 行目）は触らない。

手順0
  cd /home/user/salesanchor && git fetch origin release/chrome-guard-invisible-char
  cd /home/user/salesanchor && bash scripts/new-worktree.sh release/chrome-guard-invisible-char
  cd /root/worktrees/salesanchor/release-chrome-guard-invisible-char && git switch -C release/chrome-guard-invisible-char origin/release/chrome-guard-invisible-char
  cd /root/worktrees/salesanchor/release-chrome-guard-invisible-char && git log --oneline -3
期待する出力
  3行の中に 2698932c1 の行がある（先頭はこのカードを足した docs の commit）。無ければ BLOCKED: で止める。

手順1（書き表しに直す。下の台本は逆斜線を1つも含まない。文字を足し引きせずそのまま流す）
  cd /root/worktrees/salesanchor/release-chrome-guard-invisible-char && python3 - <<'EOF'
import unicodedata
p = "scripts/dev/chrome-guard-tests.py"
s = open(p, encoding="utf-8").read()
a = s.index("# T1-U:")
b = s.index("# T2: ")
def esc(c):
    k = unicodedata.category(c)
    if c in (chr(10), chr(9)) or not (k[0] == "C" or k in ("Zl", "Zp") or c == chr(160)):
        return c
    return chr(92) + ("x%02x" % ord(c) if ord(c) < 256 else "u%04x" % ord(c))
blk = "".join(esc(c) for c in s[a:b])
open(p, "w", encoding="utf-8").write(s[:a] + blk + s[b:])
print("changed", sum(1 for x, y in zip(s[a:b], blk) if x != y) if len(s[a:b]) == len(blk) else "len-changed")
EOF

手順2（確かめる）
  cd /root/worktrees/salesanchor/release-chrome-guard-invisible-char && git diff --stat
  cd /root/worktrees/salesanchor/release-chrome-guard-invisible-char && python3 - <<'EOF'
import ast, subprocess, unicodedata
old = subprocess.run(["git", "show", "HEAD:scripts/dev/chrome-guard-tests.py"], capture_output=True, text=True).stdout
new = open("scripts/dev/chrome-guard-tests.py", encoding="utf-8").read()
print("AST same:", ast.dump(ast.parse(old)) == ast.dump(ast.parse(new)))
blk = new[new.index("# T1-U:"):new.index("# T2: ")]
print("raw in block:", sum(1 for c in blk if c not in (chr(10), chr(9)) and (unicodedata.category(c)[0] == "C" or unicodedata.category(c) in ("Zl", "Zp") or c == chr(160))))
EOF
  cd /root/worktrees/salesanchor/release-chrome-guard-invisible-char && python3 -I -B scripts/dev/chrome-guard-tests.py docs/handoff/browser-operation-delegation/hooks docs/handoff/conversation-consent/hooks /tmp/chrome-t3 > /tmp/chrome-fix.out 2>&1; echo rc=$?; grep -c "^FAIL" /tmp/chrome-fix.out; tail -1 /tmp/chrome-fix.out
期待する出力
  diff は scripts/dev/chrome-guard-tests.py の1ファイルだけ。AST same: True。raw in block: 0。rc=0・FAIL 0・DONE pass=257 fail=0。1つでも違えば commit せずに BLOCKED: で止める。

手順3（commit と push）
  cd /root/worktrees/salesanchor/release-chrome-guard-invisible-char && git add scripts/dev/chrome-guard-tests.py
  cd /root/worktrees/salesanchor/release-chrome-guard-invisible-char && git commit -m "test(chrome-guard): T1-U の見えない文字を書き表しに直す (ADR-1085)"
  cd /root/worktrees/salesanchor/release-chrome-guard-invisible-char && git log --oneline -2
  git -C /root/worktrees/salesanchor/release-chrome-guard-invisible-char push -u origin release/chrome-guard-invisible-char
期待する出力
  push が通る。fast-forward でないと断られたら BLOCKED: で止める（直さない）。PR は作らない。
