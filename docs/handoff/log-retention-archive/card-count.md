# 実装カード 便1b の前: 数える道具（C1〜C9）と試験（K20）を作る

- 親: `docs/handoff/log-retention-archive/design.md`（正）の §2-1（Python で式を使うときの決まり）・§2-2（数える式）・§2-3（伏せないと決めた形）・計画票「便1b の前」・受け入れ基準 K20
- 状態: PO 実装承認済み（2026-12-28「1」。同じ日に「このまま伏せ字の作業まで進める」で「1」）。担当はクラウドの Sonnet。PR・審査・GO 記録・マージ・本番の数えは Opus が行う。
- 読んだ節: docs/handoff/design-partner-card-ops/guards/00-common.md・guards/03-file.md・guards/04-worktree.md・guards/10-executor.md。
- 最初に「受領確認: 記録の保管 便1b の前」と報告する。報告の冒頭に「本報告はカード 記録の保管 便1b の前 の実行結果である」と書く。
- 本カードの許可・禁止は過去便の禁止条項をすべて上書きする。1便1目的（数える道具と試験を作り、CI で流す）。`monitoring/promtail/promtail.yml`・`.github/workflows/deploy.yml`・`.github/workflows/workflow-lint.yml` は触らない。伏せる式（R1〜R18）はこの便では書かない（便1b で入れる）。

## カード発行前チェック（design-partner.md §5.5）

| 項目 | 結果 |
|---|---|
| 1 記号をバッククォートで囲む | ○ |
| 2 PR は作らせない（Opus が作る） | ○ |
| 3 報告の宛先（完了報告の本文に生出力を全文） | ○ |
| 4 1便1目的（数える道具と試験だけ） | ○ |
| 5 枝は Opus が作った `release/log-archive-count-suspects` を使う | ○ |
| 6 書式は実例で示す（式・見本の全文） | ○ |
| 7 合格基準を出力まで縛る（見本ごとに当たる式の番号まで） | ○ |
| 8 数だけで止めない（合わない見本の番号と式を出す） | ○ |
| 9 出力量に上限 | ○ |
| 10 報告様式 3 点 | ○ |
| 11 期待値は実測から（下の見本 67 行を Opus が 2026-12-28 に Python 3 で流した結果） | ○ |
| 12 止めるのは push の前だけ | ○ |
| 13 委任文の定型 4 点 | ○ |

## 根拠（Opus が確かめた事実。2026-12-28）

- 数える式 C1〜C9 の正本は design.md §2-2 の枠の中の文字の並び。下の「やること 2」の式はその写しで、1 文字も変えない。
- 下の見本 67 行（偽の鍵 25・伏せた後 15・普通 19・当たってよい普通 3・伏せないと決めた形 5）を、下の `go_compat` と `fold` の決まりで組み立てた C1〜C9 に流すと、全部が下の「当たる式」の通りになった（合わない行 0）。
- `.github/workflows/monitoring-check.yml` の 64〜73 行が試験の段。73 行目は `          python3 monitoring/scripts/tests/test_promtail_apply.py -v`。変更の検出の式（30 行目）は `^(monitoring/|` で始まるので、`monitoring/log-archive/` の変更で試験が動く。

## 触るファイル（これ以外は 1 文字も変えない）

- `monitoring/log-archive/rx.py`（新規）
- `monitoring/log-archive/count_suspects.py`（新規）
- `monitoring/log-archive/test_count_suspects.py`（新規）
- `monitoring/log-archive/allowlist.tsv`（新規）
- `.github/workflows/monitoring-check.yml`（1 行足すだけ）

## やること

### 0. 場所

`git -C /home/user/salesanchor fetch origin release/log-archive-count-suspects` の後、`bash scripts/new-worktree.sh release/log-archive-count-suspects --claude --no-launch` で場所を作り、その中で作業する（枝は Opus が作り、このカードを commit 済み。その上に積む）。作れないときは `BLOCKED:` で止まる。

### 1. `monitoring/log-archive/rx.py`（新規）

Go（Promtail）の正規表現と同じ意味で Python の `re` を使うための関数だけを置く（design.md §2-1 の決まり）。伏せる式の読み込み（promtail.yml を読む関数）はこの便では作らない。

- `go_compat(pattern: str) -> re.Pattern`:
  - 式を 1 文字ずつ読む。`\` の次の 1 文字とは組で扱う（組のまま写す。`\]` で角かっこが閉じたと見ない）。
  - 角かっこの外の `\s` は `[\t\n\f\r ]` に、角かっこの中の `\s` は `\t\n\f\r ` に置き換える（どちらも `\t` などは逆斜線つきの 2 文字のまま書く。最後の 1 文字は半角の空白）。
  - `\S` があれば `ValueError` を出す（Go と意味がずれるため使わない決まり）。
  - それ以外の文字と組はそのまま写す。
  - `re.compile(置き換えた式, re.ASCII)` を返す。
- `fold(line: str) -> str`: `\u017f`（長い s）を `s` に、`\u212a`（ケルビン記号）を `k` に置き換えた文字列を返す（1 文字対 1 文字なので位置はずれない）。
- ファイルの先頭に、design.md §2-1 の決まりの写しであることを 3 行以内の注釈で書く。

### 2. `monitoring/log-archive/count_suspects.py`（新規）

数える式の正本はこのファイルの `RULES` の 1 か所。行は変えない。当たった値の中身は出さない。

- `RULES` は次の 9 組の並び（番号・式）。式は Python の 3 重の生の文字列 `r'''...'''` で書き、下の枠の文字の並びを 1 文字も変えない。`rx.go_compat` で組み立てる。

C1:

```
(?i)\b(?:[a-z0-9]+[_-])*(?:pass(?:word|wd)?|pwd|secret|api[_-]?key|access[_-]?key|private[_-]?key|credentials?|cookie)\x5c?["']?\s*[:=]\s*\x5c?["']?(?![*/])([^\s"'\x5c,&}<>]+)
```

C2:

```
(?i)\b(?:(?:[a-z0-9]+[_-])*(?:token|refresh|auth(?:orization)?|sig(?:nature)?(?:-\d+)?)\x5c?["']?\s*[:=]\s*\x5c?["']?(?:(?:bearer|basic|bot|token|digest)\s+)?|bearer(?:\s|\u3000|\xa0)+)(?:sha(?:1|256)=)?(?!\*)(?=[^\s"'\x5c,&}<>*=]*[0-9])([^\s"'\x5c,&}<>*=]{8,})
```

C3:

```
(?<![A-Za-z0-9+_-])(?<!SHA256:)(?<!SHA1:)(?![0-9a-f]{40}(?![0-9a-f]))(?![0-9a-f]{64}(?![0-9a-f]))([A-Za-z0-9+_-]{40,}={0,2})(?![A-Za-z0-9+_-])
```

C4:

```
(?i)://[^/\s@*"']*:(?!\*)([^@\s"'?#]+)@
```

C5:

```
(?i)(?:[?&;]|%3f|%26)[a-z_]*(?:token|key|code|sig|secret|pass)[a-z_]*(?:=|%3d)(?!\*)([^&\s"']{6,})
```

C6:

```
\b(?:sk-|AIza|gh[pousr]_|github_pat_|EAA|eyJ)[A-Za-z0-9_-]{16,}
```

C7:

```
(?i)(?:redis-cli\b.*\s-a|--(?:require)?pass(?:word)?)[ =](?!\*)([^\t\n\f\r ]{4,})
```

C8:

```
(?i)\bpass(?:word)?\s+(?!for\b)(?=[^\t\n\f\r ]*\d)([^\t\n\f\r ]{6,})
```

C9:

```
(?i)b["'](?:set-)?cookie["'],\s*b["'](?!\*)
```

- `scan_line(line: str) -> list[tuple[str, str, int, str]]`: 1 行を調べ、当たりを `(式の番号, 前の部分を伏せた形, 値の長さ, 文字の種類)` の並びで返す。
  - 当てるのは `rx.fold(line)` に対して。式ごとに `finditer` で全部の当たりを取る。
  - 値: 式にかっこのつかみがあり 1 番目が `None` でなければ 1 番目、そうでなければ当たり全体（C6・C9）。値の始まりの位置を `start` とする。
  - 前の部分を伏せた形: 元の行の `line[:start]` で、英数字（`[A-Za-z0-9]`）が 8 文字以上続く所をそれぞれ `#` 1 文字に置き換え、その後の末尾 40 文字。さらに、文字の番号が 0x20 未満か 0x7f の文字を `?` に置き換える（タブや改行で表が崩れないため）。
  - 値の長さ: 値の文字の数。
  - 文字の種類: 値に ASCII の英字があれば `a`、数字があれば `d`、それ以外の文字があれば `s` を、この順に続けた文字列（例 `ad`・`ads`）。
- `load_allowlist(path) -> set[tuple[str, str, int]]`: タブ区切り。空の行と `#` で始まる行は読み飛ばす。各行の 1〜3 列目（式の番号・前の部分を伏せた形・値の長さ）を組にする。4 列目（理由）は読むが使わない。
- 命令の形: `python3 monitoring/log-archive/count_suspects.py [--allowlist PATH] [FILE ...]`。
  - `--allowlist` の既定は、このファイルと同じ場所の `allowlist.tsv`。
  - FILE が無ければ標準入力を読む。どちらも UTF-8・`errors="replace"` で、各行の末尾の `\n` と、その前の `\r` を外してから調べる。
  - 標準出力の 1 行目は `rule\tprefix_mask\tvalue_len\tclasses\tcount\tallowlisted`。続けて `(式の番号, 前の部分を伏せた形, 値の長さ, 文字の種類)` の組ごとに件数を数えた行を、式の番号の順、同じ番号の中は件数の多い順に出す。`allowlisted` は許可一覧にあれば `1`、無ければ `0`。
  - 最後に次の 3 行を出す: `# lines=` に読んだ行の数を続けた行、`# hits C1=` から `C9=` まで式ごとの件数を空白で並べた行（例 `# hits C1=8 C2=8 C3=2 C4=1 C5=1 C6=2 C7=2 C8=1 C9=1`。9 本すべて。0 も出す）、`# not_allowlisted=` に許可一覧に無い当たりの件数の合計を続けた行。
  - 終わりの番号はいつも 0（数えるだけで失敗にしない）。
  - 値そのもの・元の行は、どこにも出さない（標準エラーにも出さない）。
- `set -x` に当たる書き方（行を画面に出す記録）をしない。

### 3. `monitoring/log-archive/allowlist.tsv`（新規）

次の 1 行だけを書く（中身の行は 0 行。Opus が本番の数えの後で足す）。区切りはタブ。

```
# rule	prefix_mask	value_len	reason
```

### 4. `monitoring/log-archive/test_count_suspects.py`（新規。K20）

`unittest` で書き、`python3 monitoring/log-archive/test_count_suspects.py -v` で動く形にする（同じ場所の `rx`・`count_suspects` を読み込めるよう、ファイルの場所を `sys.path` の先頭に足す）。見本は次の全文を 1 文字も変えずに使う。

```python
SECRET = [
    ("password=Hunter2xyz", {"C1"}),
    ('DB_PASS: "s3cr3tValue"', {"C1"}),
    ("設定password=abc123", {"C1"}),
    ("client_secret=Zq9xLmN0pQ", {"C1"}),
    ("api_key: AbCd1234EfGh", {"C1"}),
    ("認証pwd=abc12345", {"C1"}),
    ("password=abc12345\u3000rest", {"C1"}),
    ("token=9f8e7d6c5b4a", {"C2"}),
    ("変更token=a1b2c3d4e5f6", {"C2"}),
    ("Authorization: Bearer abc123def456ghi", {"C2"}),
    ("bearer a1b2c3d4", {"C2"}),
    ("Bearer\u3000x9y8z7w6v5", {"C2"}),
    ("Bearer\u00a0x9y8z7w6v5", {"C2"}),
    ("X-Hub-Signature-256: sha256=0123456789abcdef0123", {"C2"}),
    ("https://admin:p4ss/w0rd@db.example.com", {"C4"}),
    ("https://api.example.com/cb?access_token=AbC123xyz789", {"C2", "C5"}),
    ("key sk-ABCDEFGHIJKLMNOPQRSTUV", {"C6"}),
    ("jwt eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.abcDEF123", {"C6"}),
    ("redis-cli -h redis -a S3cretPass1 ping", {"C7"}),
    ("--requirepass Abcd1234", {"C7"}),
    ("password Hunter22x", {"C8"}),
    ("(b'cookie', b'sid=abc')", {"C9"}),
    ('"Zx8Qw7Er6Ty5Ui4Op3As2Df1Gh0JkLzXcVbNmQwErTy"', {"C3"}),
    ("https://discord.com/api/webhooks/123456789012345678/AbCdEfGhIjKlMnOpQrStUvWxYz0123456789_-AbCdEfGh", {"C3"}),
    ("pa\u017fsword=Abc12345", {"C1"}),
]

REDACTED = [
    "password=***",
    'DB_PASS: "***"',
    "設定password=***",
    "token=***",
    "Authorization: Bearer ***",
    "X-Hub-Signature-256: sha256=***",
    "https://admin:***@db.example.com",
    "https://api.example.com/cb?access_token=***",
    "key ***",
    "jwt ***",
    "redis-cli -h redis -a *** ping",
    "--requirepass ***",
    "(b'cookie', b'***')",
    "https://discord.com/api/webhooks/123456789012345678/***",
    "Cookie: ***",
]

NORMAL = [
    "Failed password for invalid user admin from 10.0.0.1 port 22 ssh2",
    "sudo: ubuntu : TTY=pts/0 ; PWD=/home/ubuntu ; USER=root ; COMMAND=/usr/bin/ls",
    "Accepted publickey for ubuntu from 10.0.0.2 port 51234 ssh2: ED25519 SHA256:AbCdEfGhIjKlMnOpQrStUvWxYz0123456789abcdefg",
    "commit 3f2a9c1b7e4d5f60812a3b4c5d6e7f8091a2b3c4",
    "container 0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef started",
    "csrf token: missing",
    "Invalid token: expired",
    "max_tokens=4096",
    "missing bearer token",
    "WWW-Authenticate: Bearer realm=api",
    "GET /assets/index-AbC123.js 200",
    "task-celery-worker-heartbeat-check ok",
    "compass: north author: bob passed=12",
    "token: /var/lib/x",
    "日本語だけの行です\u3000全角の空白あり",
    "user mail https://example.com/u?email=a@example.com",
    "token_refresh: success",
    "authorization: required",
    "tab\u000bseparated line",
]

ALLOWED = [
    ("risk-assessment-pipeline-abcdefghijklmnop", {"C3"}),
    ("GET /search?sort_key=created_at 200", {"C5"}),
    ("http://db.internal:5432/app@prod", {"C4"}),
]

KEPT = [
    ("password Hunter22x", {"C8"}),
    ("GET /register/AbCdEfGhIjKlMnOpQrStUvWxYz0123456789AbCdEf 200", {"C3"}),
    ("bearer a1b2c3d4", {"C2"}),
    ("Bearer\u3000x9y8z7w6v5", {"C2"}),
    ("Bearer\u00a0x9y8z7w6v5", {"C2"}),
]

FAKE_VALUES = [
    "Hunter2xyz", "s3cr3tValue", "Zq9xLmN0pQ", "AbCd1234EfGh", "9f8e7d6c5b4a",
    "a1b2c3d4e5f6", "abc123def456ghi", "x9y8z7w6v5", "0123456789abcdef0123",
    "p4ss/w0rd", "AbC123xyz789", "sk-ABCDEFGHIJKLMNOPQRSTUV", "S3cretPass1",
    "Abcd1234", "Hunter22x", "Zx8Qw7Er6Ty5Ui4Op3As2Df1Gh0JkLzXcVbNmQwErTy",
]
```

試験（どれも、合わないときは見本の番号・式の番号の集まりを `msg` に出す。値の中身は `msg` に出さない）:

- `test_secret_hits_exact`: `SECRET` の各行で、`scan_line` の当たりの式の番号の集まりが右の集まりと等しい。
- `test_redacted_zero`: `REDACTED` の各行で当たりが 0 件。
- `test_normal_zero`: `NORMAL` の各行で当たりが 0 件。
- `test_allowed_normal_hits`: `ALLOWED` の各行で、当たりの式の番号の集まりが右の集まりと等しい（design.md §2-3 の「数える式が当たる普通の行」3 形）。
- `test_kept_forms_hit`: `KEPT` の各行で、当たりの式の番号の集まりが右の集まりと等しい（§2-3 の伏せないと決めた形は、伏せた後も当たり続ける）。
- `test_cli_never_prints_values`: `SECRET` の全部の行を改行でつなぎ、`subprocess.run([sys.executable, COUNT_PY], input=..., capture_output=True, text=True)`（`COUNT_PY` は試験のファイルと同じ場所の `count_suspects.py` の絶対パス） で流す。終わりの番号が 0。標準出力と標準エラーのどちらにも `FAKE_VALUES` のどれも含まれない。標準出力の最後の 3 行が `# lines=25`・`# hits C1=8 C2=8 C3=2 C4=1 C5=1 C6=2 C7=2 C8=1 C9=1`・`# not_allowlisted=26` の形と一致する（数の内訳は上の `SECRET` の右の集まりから数えた値。1 行に同じ式が 2 回当たることは無い前提。合わなければ実際の 3 行を報告に貼って止まる）。
- `test_allowlist_marks_row`: `ALLOWED[0]` の行を `scan_line` に通して得た 1 件目の `(式の番号, 前の部分を伏せた形, 値の長さ)` を、一時ファイルの許可一覧に 1 行（理由の列 `test`）で書き、`--allowlist` で渡して `ALLOWED[0]` を流す。その組の行の `allowlisted` が `1`、`# not_allowlisted=0`。
- `test_prefix_mask`: `"user=abcdefgh123 password=Hunter2xyz"` を `scan_line` に通すと、C1 の当たりの前の部分を伏せた形が `"user=# #="`（`abcdefgh123` も `password` も 8 文字以上の英数字なので `#` になる）、値の長さが 10、文字の種類が `ad`。当たりは C1 の 1 件だけ。
- `test_go_compat_space`: `rx.go_compat(r"a\sb")` は `"a b"`・`"a\tb"` に当たり、`"a\u000bb"`・`"a\u3000b"`・`"a\u00a0b"` に当たらない。`rx.go_compat(r"[\s,]x")` は `" x"`・`",x"` に当たり、`"\u3000x"` に当たらない。
- `test_go_compat_rejects_upper_s`: `rx.go_compat(r"a\Sb")` が `ValueError`。
- `test_go_compat_word_boundary_ascii`: `rx.go_compat(r"\bpassword=")` は `"設定password="` に当たる。
- `test_fold`: `rx.fold("pa\u017fsword \u212aey")` が `"password key"`。

### 5. `.github/workflows/monitoring-check.yml`

73 行目 `          python3 monitoring/scripts/tests/test_promtail_apply.py -v` の次に、同じ字下げで次の 1 行を足す。ほかの行は変えない。

```
          python3 monitoring/log-archive/test_count_suspects.py -v
```

## 確かめること（出力を全部、完了報告の本文に貼る。1 つの出力が 300 行を超えたら先頭 150 行と末尾 150 行）

1. `git diff --stat origin/release/log-archive-count-suspects` に出るのが「触るファイル」の 5 本だけで、`.github/workflows/monitoring-check.yml` は `1 insertion(+)` だけ。
2. `git diff origin/release/log-archive-count-suspects -- .github/workflows/monitoring-check.yml` の全文。
3. `python3 monitoring/log-archive/test_count_suspects.py -v` の全文（全部 ok、数は 12）。
4. `python3 monitoring/scripts/tests/test_promtail_apply.py -v 2>&1 | tail -5`（今ある試験が壊れていない。docker が無ければ本物の像の試験は skip）。
5. `printf 'password=Hunter2xyz\nok line\n' | python3 monitoring/log-archive/count_suspects.py` の全文（`Hunter2xyz` が出ないこと）。
6. `grep -c "Hunter2xyz" monitoring/log-archive/count_suspects.py monitoring/log-archive/rx.py` がどちらも 0。

1〜6 のどれかが合わない時は push しないで `NEEDS_DECISION:` と生の出力を返す。

## 想定される分岐

停止するときは、どの分岐でも完了報告の本文に理由と生の出力を書いて終える（停止の報告の宛先は Opus）。

- `new-worktree.sh` の最後に Claude Code 起動のエラーが出る → 無視して `git worktree list` で場所の実在を確かめて続ける。
- `.github/workflows/monitoring-check.yml` の 73 行目が上の「根拠」と違う（main で書き換わっている）→ 変えずに `NEEDS_DECISION:` と `sed -n '60,80p'` の出力を返す。
- 見本のどれかが上の「当たる式」と合わない → 式も見本も変えずに、push せずに `NEEDS_DECISION:` と、合わない見本の番号・実際の式の番号の集まりを返す（値の中身は貼らない）。
- 試験が通らず、道具を直しても 3 回で通らない → push せずに `NEEDS_DECISION:` と最後の試験の出力を返す。
- 見張りに止められる → 言い換えずに止まり、止まった手順の番号・最後のコマンド・理由の原文を書いて `BLOCKED:` で終える。

## 提出

commit の文はファイルに Write で書き、`git commit -F` で渡す。commit は 1 つ。push は `git -C` の後に場所の絶対パスを付けた形で、`push -u origin release/log-archive-count-suspects` を単独で流す。

```
feat(monitoring): add suspect counter C1-C9 and its test for log redaction baseline (K20)

Co-Authored-By: Claude Sonnet 5.6 <noreply@anthropic.com>
```

END OF CARD
