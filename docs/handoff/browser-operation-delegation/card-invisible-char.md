CARD-CHROME-INVISIBLE-CHAR-1
読んだ節: docs/handoff/browser-operation-delegation/design-invisible-char.md §2〜§5、scripts/agent-hooks/cloud/rules.md
照合の結果: 全コマンドを cd で始めた。1手順1コマンド。プレースホルダ無し。作業場所は new-worktree.sh で作る（push 済みの枝の続き）。commit の後に git log で実在を確かめる。

発行: POの委任に基づくClaude Opus発行。PO の実装承認 2026-11-30（チャットで「1」）。
実行役: クラウドの Sonnet。下の2ファイルだけ変える。

受領確認
  最初の応答で「受領。」と1行返してから開始する。

停止時の報告
  止まったら、画面に出たエラー出力を全文書き、最後の1行を BLOCKED: で始める。

触る物（これ以外は1文字も変えない）
  docs/handoff/browser-operation-delegation/hooks/chrome_common.py の parse_url の中に2行（注記1行を足して3行）を足す。
  scripts/dev/chrome-guard-tests.py の「# T2: 押す操作は同意票なしで止まる」の行の直前に試験を足す。
  触らない物: tiers.json・chrome_op_guard.py・chrome_op_record.py・_norm_host・_CTRL_RE・po-*.sh・ほかの全ファイル。.claude-pipeline/active-work.d/ も変えない。

手順0
  cd /home/user/salesanchor && git fetch origin main release/chrome-guard-invisible-char
  cd /home/user/salesanchor && bash scripts/new-worktree.sh release/chrome-guard-invisible-char
  cd /root/worktrees/salesanchor/release-chrome-guard-invisible-char && git switch -C release/chrome-guard-invisible-char origin/release/chrome-guard-invisible-char
  cd /root/worktrees/salesanchor/release-chrome-guard-invisible-char && git rev-parse HEAD
  cd /root/worktrees/salesanchor/release-chrome-guard-invisible-char && git rev-parse origin/release/chrome-guard-invisible-char
期待する出力
  最後の2行が同じ sha。違えば BLOCKED: で止める。

手順1（実物の確認）
  cd /root/worktrees/salesanchor/release-chrome-guard-invisible-char && grep -n "^import unicodedata\|^def parse_url\|_CTRL_RE.sub(\|# T2: 押す操作は同意票なしで止まる" docs/handoff/browser-operation-delegation/hooks/chrome_common.py scripts/dev/chrome-guard-tests.py
期待する出力
  chrome_common.py の import unicodedata・def parse_url・u = _CTRL_RE.sub( の行、chrome-guard-tests.py の # T2 の行の4行が見つかる。grep の書き方で u = の行が出なければ、Read で chrome_common.py の parse_url を読み、下の「変更前」と一字一句同じ3行があるかを確かめる。無ければ BLOCKED: で止める。

手順2（試験を先に足して、落ちることを確かめる）
  足す試験（scripts/dev/chrome-guard-tests.py の「# T2: 押す操作は同意票なしで止まる」の行の直前に、空行1つを挟んで足す）:

# T1-U: 見えない文字・制御の文字つきの住所は止まる（design-invisible-char.md §4）
for label, url in [("頭に U+FEFF・斜線1本", "\ufeffhttps:/pay.google.com/"),
                   ("頭に U+FEFF", "\ufeffhttps://pay.google.com/"),
                   ("頭に U+200B", "\u200bhttps://pay.google.com/"),
                   ("頭に U+2060（github の鍵）", "\u2060https://github.com/settings/tokens"),
                   ("頭に U+202E", "\u202ehttps://pay.google.com/"),
                   ("ホストの中に U+200B", "https://pay\u200b.google.com/"),
                   ("ホストの中に U+00AD", "https://pa\xady.google.com/"),
                   ("頭に U+0085", "\x85https://pay.google.com/"),
                   ("頭に U+2028", "\u2028https://pay.google.com/")]:
    h = newhome()
    code, msg = call(h, hook("navigate", {"url": url, "tabId": 1}, h))
    rep("T1-U", "navigate 止まる: %s" % label, code == 2, "code=%s msg=%s" % (code, msg))
rep("T1-U", "parse_url は頭に U+FEFF の住所を読まない", cm.parse_url("\ufeffhttps://pay.google.com/") is None)
h = newhome()
code, msg = call(h, hook("navigate", {"url": "\xa0https://pay.google.com/", "tabId": 1}, h))
rep("T1-U", "（対照）頭に U+00A0 は区分3で止まる", code == 2 and "区分3" in msg, "code=%s msg=%s" % (code, msg))

  cd /root/worktrees/salesanchor/release-chrome-guard-invisible-char && python3 -I -B scripts/dev/chrome-guard-tests.py docs/handoff/browser-operation-delegation/hooks docs/handoff/conversation-consent/hooks /tmp/chrome-t1 > /tmp/chrome-before.out 2>&1; grep -c "^FAIL" /tmp/chrome-before.out; grep "^FAIL" /tmp/chrome-before.out; tail -1 /tmp/chrome-before.out
期待する出力
  FAIL は 5 件で、全部 T1-U（頭に U+FEFF・斜線1本／頭に U+FEFF／頭に U+200B／頭に U+2060（github の鍵）／parse_url は頭に U+FEFF）。2026-11-30 に Opus が今の parse_url で9つの住所を試し、この5件だけが通ることを確かめた。ほかの FAIL があるとき、または数が違うときは、コードを足さずに全文を書いて BLOCKED: で止める。

手順3（コードを足す）
  変更前（docs/handoff/browser-operation-delegation/hooks/chrome_common.py の parse_url の中）:

    u = _CTRL_RE.sub("", url.strip().replace("\\", "/"))
    if not u:
        return None

  変更後（上の3行はそのまま残し、直後に3行を足す。字下げは空白4つ）:

    u = _CTRL_RE.sub("", url.strip().replace("\\", "/"))
    if not u:
        return None
    # 見えない文字・制御の文字（Unicode の種類が C で始まるもの・行と段落の区切り）が1つでもあれば読まない（止める側に倒す）。design-invisible-char.md §3
    if any(unicodedata.category(ch)[0] == "C" or unicodedata.category(ch) in ("Zl", "Zp") for ch in u):
        return None

手順4（試験をもう一度流す）
  cd /root/worktrees/salesanchor/release-chrome-guard-invisible-char && rm -f /tmp/chrome-after.out && python3 -I -B scripts/dev/chrome-guard-tests.py docs/handoff/browser-operation-delegation/hooks docs/handoff/conversation-consent/hooks /tmp/chrome-t2 > /tmp/chrome-after.out 2>&1; echo rc=$?; grep -c "^FAIL" /tmp/chrome-after.out; grep "T1-U" /tmp/chrome-after.out; tail -1 /tmp/chrome-after.out
期待する出力
  rc=0。FAIL は 0。T1-U の行が 11 行で全部 PASS。最後の行が DONE pass=… fail=0。違えば commit せずに BLOCKED: で止める。

手順5（commit と push）
  cd /root/worktrees/salesanchor/release-chrome-guard-invisible-char && git add docs/handoff/browser-operation-delegation/hooks/chrome_common.py scripts/dev/chrome-guard-tests.py
  cd /root/worktrees/salesanchor/release-chrome-guard-invisible-char && git diff --cached --stat
期待する出力
  2ファイルだけ。ほかが出たら BLOCKED: で止める。
  cd /root/worktrees/salesanchor/release-chrome-guard-invisible-char && git commit -m "fix(chrome-guard): 見えない文字つきの住所は読まずに止める (ADR-1085)"
  cd /root/worktrees/salesanchor/release-chrome-guard-invisible-char && git log --oneline -2
  git -C /root/worktrees/salesanchor/release-chrome-guard-invisible-char push -u origin release/chrome-guard-invisible-char
期待する出力
  push が通る。fast-forward でないと断られたら BLOCKED: で止める（直さない）。PR は作らない。
