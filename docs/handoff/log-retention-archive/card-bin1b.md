# 実装カード 便1b: Promtail で鍵を伏せてから送る（R1〜R19 を 4 つの係に）

- 親: `docs/handoff/log-retention-archive/design.md`（正）§2-1・K1・K2・K3・K18・§10 低2。計画の表の「便1b」の行。
- 状態: PO 実装承認済み（2026-12-28「1」記録の保管を作る・2026-12-29「1」伏せ字まで進める）。担当はクラウドの Sonnet。PR・審査・GO 記録・マージ・本番の確かめは Opus が行う。
- 読んだ節: docs/handoff/design-partner-card-ops/guards/00-common.md・guards/03-file.md・guards/04-worktree.md・guards/10-executor.md。
- 最初に「受領確認: 記録の保管 便1b」と報告する。報告の冒頭に「本報告はカード 記録の保管 便1b の実行結果である」と書く。
- 本カードの許可・禁止は過去便の禁止条項をすべて上書きする。1便1目的（送る前に鍵を伏せる）。

## なぜ（2026-12-29）

- 今は記録（ログ）がそのまま Loki に送られ、鍵が平文で 90 日残りうる。design.md §2-1 の 19 本の式で、Promtail が送る前に値を `***` にする。
- §10 低2: R8 の名前に `code_verifier` を足した（第 8.2 版。この枝の design.md に入っている）。

## 根拠（Opus が確かめた事実。2026-12-29）

- 下の「作る台本」を、この枝の design.md と `origin/main` の `monitoring/promtail/promtail.yml`（87 行）に当てた結果は 320 行、SHA-256 `ad763453d8afcb5fc768db8a18c7b3e31a506644da0777f0355d03530aa63973`。yaml で読むと 4 つの係とも伏せ字が 19 本で、design.md の 19 本と順番まで同じ、どれも `replace: '***'`、各係の最後の 19 段が伏せ字だった。
- 下の「見本」を、下の「rx.py に足す関数」と同じ手順の Python で流すと、必須 35 行・変わってよい 12 行・残す 10 行がすべて期待どおり（違い 0）。必須の各行は、名前の付いた式 1 本だけでも変わった。
- 見本は `.gitleaks.toml` を使った gitleaks で漏れ 0。
- 手元の Mac では docker が動かないため、本物の Promtail での確かめは CI（`monitoring-check.yml`）で行う。

## 触るファイル（この 4 本だけ）

1. `monitoring/promtail/promtail.yml`（台本で作る。手で写さない）
2. `monitoring/log-archive/rx.py`（関数 2 つを末尾に足す）
3. `monitoring/scripts/tests/test_promtail_redact.py`（新しく作る）
4. `.github/workflows/monitoring-check.yml`（試験の行を 1 行足す）

## やること

1. 下の「作る台本」（`~~~~python` と `~~~~` の間）を Write で `/tmp/gen_promtail.py` に一字一句そのまま書き、`python3 /tmp/gen_promtail.py docs/handoff/log-retention-archive/design.md monitoring/promtail/promtail.yml /tmp/promtail.new.yml` を流し、`cp /tmp/promtail.new.yml monitoring/promtail/promtail.yml`。`shasum -a 256 monitoring/promtail/promtail.yml` が上の値と一致すること。
2. `monitoring/log-archive/rx.py` の末尾に次を足す（他は変えない）:

```python
def load_replace_patterns(path):
    # promtail.yml を正として伏せ字の式を読む。4 つの係の並びが違えば止める（K3）。
    import yaml

    with open(path, encoding="utf-8") as f:
        data = yaml.safe_load(f)
    lists = [
        [s["replace"]["expression"] for s in job.get("pipeline_stages") or [] if "replace" in s]
        for job in data["scrape_configs"]
    ]
    if not lists or not lists[0] or any(x != lists[0] for x in lists):
        raise ValueError("係ごとの伏せ字の並びが違う")
    return [go_compat(p) for p in lists[0]]


def redact(line, compiled):
    # Promtail の replace と同じ: 式を順に、前の結果へ当て、1 番目のかっこの中だけを *** にする。
    for pattern in compiled:
        folded = fold(line)
        out = []
        prev = 0
        for m in pattern.finditer(folded):
            if m.start(1) < 0:
                continue
            start, end = m.span(1)
            out.append(line[prev:start] + "***")
            prev = end
        line = "".join(out) + line[prev:]
    return line
```

3. `monitoring/scripts/tests/test_promtail_redact.py` を unittest で作る。下の「見本」を一字一句そのまま試験の中に置く（値を足し引きしない）。組み:
   - (a) 形の試験（docker 不要, K3）: promtail.yml の伏せ字が 4 係とも同じ・19 本・design.md §2-1 の「**式（R1〜R19。この順番で固定）**」から「- R19 を足した理由」までの ``` の中身 19 本と順番まで同じ・各 `replace` が `***`・式に `\\` と `$` が無い・各係の最後の 19 段が伏せ字。
   - (b) Python の試験（docker 不要, K1・K2・K18 の片側）: `rx.load_replace_patterns` と `rx.redact` で、REQUIRED は期待どおりで、その行に名前の式 1 本だけを当てても変わる。MAY_CHANGE は期待どおり。MUST_KEEP と NORMAL は変わらない。
   - (c) 本物の試験（K1・K2・K18 の Go 側）: `grafana/promtail:3.6.11`。docker の判定は `monitoring/scripts/tests/test_promtail_apply.py` の `docker_usable` と `RealImageTests.setUpClass` と同じ（CI で docker が無ければ失敗、ほかは skip）。係ごとに設定を作る: promtail.yml の生の文字列から、`scrape_configs:` より前の部分と、その係の `  - job_name:` から次の `  - job_name:` の前までを切り出してつなぐ（yaml で書き直さない。`\\` が出るのを避けるため）。試験の中で `http.server` の受け手を `127.0.0.1` の空いた番号に立て、`/loki/api/v1/push` に 204 を返し、本文（snappy の block 形式で縮めた protobuf）を自前で解く（解き方は Loki の `pkg/push/push.proto` を確かめて使う。外の部品を入れない）。`docker run --rm -i --network host -e PROMTAIL_LOKI_URL=http://127.0.0.1:番号/loki/api/v1/push -v 設定:/etc/promtail/config.yml:ro grafana/promtail:3.6.11 -config.file=/etc/promtail/config.yml -config.expand-env=true -stdin` に行を流す（-dry-run は付けない）。受け取った行の数が送った数になるまで最大 60 秒待ち、なっても終わらなければ止める。最初に伏せ字に当たらない印の行 1 本だけを流し、それがそのまま 1 本戻ることで解き方を確かめてから本題に入る。containers の係には `{"log": 行 + "\n", "stream": "stdout", "attrs": {"tag": "t"}}` の JSON 1 行として渡す。比べるときは送った側・受けた側とも末尾の改行 1 つを除き、並びは問わず数ごと（sorted）で比べる。4 係すべてで REQUIRED・MAY_CHANGE は期待どおり、MUST_KEEP と NORMAL は変わらない。
   - NORMAL は 200 行を試験の中に文字で書く（作って足す。本番の行は写さない）。形は次の 9 種を混ぜ、鍵らしい語を含めない: sshd の syslog 行（ISO の時刻）・Go の記録行（`2026/12/29 12:00:00 x: y/9: ...`）・nginx の受け付け行・nginx の誤り行（`[error] 9#9: *9 ...`）・logfmt（`level=info ts=... caller=...`）・uvicorn（`INFO:     1.2.3.4:5678 - "GET /a/b HTTP/1.1" 200`）・celery（`[2026-12-29 12:00:00,123: INFO/MainProcess] ...`）・日本語の文を含む行・JSON の行。
4. `.github/workflows/monitoring-check.yml` の `python3 monitoring/log-archive/test_count_suspects.py -v` の次の行に、同じ字下げで `python3 monitoring/scripts/tests/test_promtail_redact.py -v` を足す。

## 作る台本（/tmp/gen_promtail.py。一字一句このまま）

~~~~python
# 使い方: python3 gen_promtail.py 設計書 今のpromtail.yml 出力先
import re, sys
design, src, dst = sys.argv[1:4]
t = open(design, encoding="utf-8").read()
sec = t.split("**式（R1〜R19。この順番で固定）**")[1].split("- R19 を足した理由")[0]
pats = re.findall(r"```\n(.*?)\n```", sec, re.S)
assert len(pats) == 19, len(pats)
for p in pats:
    assert "\n" not in p and "$" not in p and "\\\\" not in p, p
lines = ["      # 伏せ字（ADR-1097。docs/handoff/log-retention-archive/design.md §2-1 の R1〜R19 をこの順で。4 つの係で同じ並びにする）"]
for i, p in enumerate(pats, 1):
    lines += ["      - replace:", "          expression: '" + p.replace("'", "''") + "'", "          replace: '***'"]
block = "\n".join(lines) + "\n"
y = open(src, encoding="utf-8").read()
anchors = [
    ("          __path__: /var/log/docker/*log\n", "    pipeline_stages:\n" + block),
    ("          __path__: /var/log/nginx/error.log\n    pipeline_stages:\n      - regex:\n          expression: '(?P<level>emerg|alert|crit|error|warn|notice|info|debug)'\n      - labels:\n          level:\n", block),
    ("          __path__: /var/log/auth.log\n    pipeline_stages:\n      - regex:\n          expression: '(?P<level>error|warning|info|Failed|Accepted|Invalid)'\n      - labels:\n          level:\n", block),
    ("      - output:\n          source: output\n", block),
]
for a, add in anchors:
    assert y.count(a) == 1, a
    y = y.replace(a, a + add)
open(dst, "w", encoding="utf-8").write(y)
~~~~

## 見本（試験の中に一字一句このまま置く）

~~~~python
LONG44 = "1AbCdEfGhIjKlMnOpQrStUvWxYz0123456789AbCdEfGh"
HEX64 = "0123456789abcdef" * 4
JWT = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.abcDEF123_-x"
REQUIRED = [
    ("R1", "post https://discord.com/api/webhooks/123456789012345678/AbCdEf-_123xyz sent", "post https://discord.com/api/webhooks/123456789012345678/*** sent"),
    ("R1", "url=https%3A%2F%2Fdiscordapp.com%2Fapi%2Fv10%2Fwebhooks%2F1234%2FAbCd123", "url=https%3A%2F%2Fdiscordapp.com%2Fapi%2Fv10%2Fwebhooks%2F1234%2F***"),
    ("R2", '{"password": "p@ss w,o&r\'d"}', '{"password": "***"}'),
    ("R2", '{\\"token\\": \\"abc123\\"}', '{\\"token\\": \\"***\\"}'),
    ("R3", "secret='Abc 123'", "secret='***'"),
    ("R4", "DB_PASS=Hunter2xyz&next=1", "DB_PASS=***"),
    ("R4", "設定password=abc123", "設定password=***"),
    ("R4", "password=abc12345\u3000rest", "password=***"),
    ("R4", "password=abc12345\u00a0rest", "password=***"),
    ("R4", "password=abc12345\u000brest", "password=***"),
    ("R4", "pa\u017fsword=Abc12345", "pa\u017fsword=***"),
    ("R4", "api_\u212aey=Abc12345", "api_\u212aey=***"),
    ("R5", "invite_token=abc123&x=1", "invite_token=***&x=1"),
    ("R5", "変更token=a1b2c3d4e5f6", "変更token=***"),
    ("R6", "META_TOKEN: EAA" + "x" * 25, "META_TOKEN: ***"),
    ("R7", "認証pwd=abc12345", "認証pwd=***"),
    ("R8", "GET /cb?access_token=AbC%2B123&x=1 HTTP/1.1", "GET /cb?access_token=***&x=1 HTTP/1.1"),
    ("R8", "GET /cb?code_verifier=AbCdEfGhIjKlMnOpQrStUvWxYz0123456789AbCdEfG HTTP/1.1", "GET /cb?code_verifier=*** HTTP/1.1"),
    ("R8", "next=%2Fcb%3Fcode%3Dxyz123%26state%3D1", "next=%2Fcb%3Fcode%3D***%26state%3D1"),
    ("R9", "postgresql://app:Pa55word@db_host:5432/x", "postgresql://app:***@db_host:5432/x"),
    ("R10", "Authorization: Bearer abc.def-ghi_123456", "Authorization: Bearer ***"),
    ("R11", "Authorization: AbCdEfGhIjKlMnOpQr", "Authorization: ***"),
    ("R12", "sent with bearer AbCdEfGhIjKlMnOpQr", "sent with bearer ***"),
    ("R13", "jwt " + JWT, "jwt ***"),
    ("R14", "key sk-proj-ABCDEFGHIJKLMNOPQRSTUV", "key ***"),
    ("R14", "key AIza" + "A" * 35, "key ***"),
    ("R14", "key ghp_" + "a" * 36, "key ***"),
    ("R15", "redis-cli -h redis -a S3cretPass1 ping", "redis-cli -h redis -a *** ping"),
    ("R15", "--password=Abcd1234 --x", "--password=*** --x"),
    ("R16", "Cookie: sid=abc; csrftoken=def", "Cookie: ***"),
    ("R16", "Set-Cookie: a=b; Path=/", "Set-Cookie: ***"),
    ("R17", "(b'set-cookie', b'sid=abc; Path=/')", "(b'set-cookie', b'***')"),
    ("R18", "X-Hub-Signature-256: sha256=" + HEX64, "X-Hub-Signature-256: sha256=***"),
    ("R19", "[dist] spreadsheetId 検証 OK: " + LONG44 + " / title=x", "[dist] spreadsheetId 検証 OK: *** / title=x"),
    ("R19", "spreadsheet_id=" + LONG44 + " owners=x", "spreadsheet_id=*** owners=x"),
]
MAY_CHANGE = [
    ("password: required", "password: ***"),
    ("cookie: missing", "cookie: ***"),
    ("password: str = Field(...)", "password: *** = Field(...)"),
    ("GET /x?page_token=abc HTTP/1.1", "GET /x?page_token=*** HTTP/1.1"),
    ('{"token": "missing"}', '{"token": "***"}'),
    ('token="expired"', 'token="***"'),
    ('refresh: "true"', 'refresh: "***"'),
    ("max_token=100", "max_token=***"),
    ("next_token=None", "next_token=***"),
    ("pwd: command not found", "pwd: *** not found"),
    ("Authorization: token required", "Authorization: token ***"),
    ("Cookie: missing from request headers", "Cookie: ***"),
]
MUST_KEEP = [
    "token: /var/lib/x", "csrf token: missing", "Invalid token: expired",
    "sudo: ubuntu : TTY=pts/0 ; PWD=/home/ubuntu ; USER=root ; COMMAND=/usr/bin/ls",
    "spreadsheet sync ok", "spreadsheet_id=abcdefghij0123456789abcd x",
    "GET /cb?code_challenge=AbCd HTTP/1.1",
    "task-celery-worker-heartbeat-check ok", "disk-usage-collector-0123456789abcdef ok", "risk-assessment-pipeline-abcdefghijklmnop",
]
~~~~

## 確かめること（生の出力を全部貼る）

1. `git diff --stat origin/main...HEAD` と `git status --short` で、変わったのが「触るファイル」の 4 本と design.md・このカードだけ（design.md とカードは Opus の commit）。
2. `shasum -a 256 monitoring/promtail/promtail.yml` が `ad763453d8afcb5fc768db8a18c7b3e31a506644da0777f0355d03530aa63973`。
3. `python3 monitoring/scripts/tests/test_promtail_redact.py -v`（docker が無ければ (c) は skip と出る。skip の数も貼る）。
4. `python3 monitoring/scripts/tests/test_promtail_apply.py -v` と `python3 monitoring/log-archive/test_count_suspects.py -v` がすべて ok（または今までどおりの skip）。
5. `gitleaks detect --no-git --source monitoring/scripts/tests/test_promtail_redact.py --config .gitleaks.toml --no-banner` が漏れ 0。

## 想定される分岐

- 確かめ 2 の SHA-256 が合わなければ、commit せず NEEDS_DECISION:。台本も design.md も直さない。
- (b) で、NORMAL に書いた行が変わったら、その行と変わった後を全文書いて NEEDS_DECISION:。行を消したり言い換えたりして通さない。REQUIRED・MAY_CHANGE・MUST_KEEP の期待値と式は書き換えない。
- docker が使える環境で (c) が落ちたら、係・行・受けた値を全文書いて NEEDS_DECISION:。
- protobuf の番号が確かめられない場合は、確かめられなかったことを書いたうえで、印の行で解き方が合うかどうかを (c) の中で確かめる形にして進める。
- 確かめ 5 で漏れが出たら、まず `gitleaks detect --no-git --source monitoring/scripts/tests/test_promtail_redact.py --config .gitleaks.toml --no-banner --redact --report-format json --report-path /tmp/gl.json` を流し、`python3 -c "import json; [print(f['RuleID'], f['StartLine']) for f in json.load(open('/tmp/gl.json'))]"` で規則の名前と行番号だけを出す（値は出さない・書かない）。その行が上の「見本」から写した行なら、直さず NEEDS_DECISION:。その行が自分で作った行（NORMAL の行・試験の組み立ての文字）なら、その 1 行だけを同じ種類の別の行に作り直す（鍵らしい語・長い英数字の並びを入れない）。直すのは 1 回だけで、確かめ 3〜5 を流し直す。まだ漏れが出たら、件数・規則の名前・行番号だけ書いて NEEDS_DECISION:。`.gitleaks.toml` は触らない（2026-12-29 Opus 追記。1 回目の流しで generic-api-key が 1 件出たため）。
- R6 の見本は 2026-12-29 Opus が `"META_TOKEN: EAA" + "x" * 25` に替えた。2 回目の流しで、CI と同じ版 8.24.3 の gitleaks が前の見本（英字と数字が全部ならぶ 33 字）を generic-api-key と読んだため。替えた値も R6 に当たり 16 字以上で、伏せた形 `META_TOKEN: ***` は変わらない。AIza・ghp_ の見本と同じく文字のつなぎで書き、検査に札の形で見えないようにする。

## 提出

- 「触るファイル」の 4 本だけを `git add` し、1 つの commit にする。文: `feat(monitoring): redact secrets in promtail before sending to Loki (ADR-1097 bin 1b)`。最後の行に `Co-Authored-By: Claude Sonnet 5.6 <noreply@anthropic.com>`。
- `git -C 作業場所のフルパス push -u origin release/log-redact-bin1b` を単独で流す。PR は作らない。force push はしない。
- 報告の最後の行を DONE・BLOCKED:・NEEDS_DECISION: のどれかにする。

## 停止したとき

- フックや自動判定に止められたら、言い換えて再試行せず、その場で停止する。止まった手順・最後のコマンド・理由の原文を報告し、BLOCKED: で終える。

END OF CARD
