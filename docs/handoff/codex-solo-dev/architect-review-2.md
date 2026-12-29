判定: REVISE（必須 2件・任意 11件）

# 設計審査 2回目: Codex 単体で役割を分けて開発する仕組み（cxsa）

- 対象: `release/codex-solo-dev-design` の d0907404cf506dcc13fcd2041ba376e867e999b4、`docs/handoff/codex-solo-dev/design.md`（以下「設計」）
- 審査日: 2026-12-29。審査役は Claude（クラウド）。直しも実装もしていない。
- 書き方: 「合流の命令」は gh の pr の merge を指す。クラウドの見張りに当たるため、続けた形では書かない。

## 1. §12 の4点の直しの見立て

| 点 | 見立て | 根拠 |
|---|---|---|
| CXSA_ROLE の渡し方 | 足りる。ただし実機の確かめ（K12）が成り立っていない（必須2） | 起動は `cxastrago.zsh:271` の1か所。見張りが起動時の環境を読む形は、既に `adapter.py:104` の `TERM_SESSION_ID` が使っている |
| つないだ合流・API・別名の止め方 | **足りない**（必須1） | 設計 §4-7 の 2 は、続いた文字を「含む」ときだけ見る |
| 記録の偽造への対処 | うっかりは止まる。わざと作る道は残る（任意1）。設計 §8 が受け入れた「台本を書いて流す道」と同じ強さの残り | 設計 §4-7 の 2・3 |
| 試験の件数 15件 | 合う | `install.sh:32-42` は11行。足すのは role_gate.py・salesanchor-lead.md・generator.toml・reviewer.toml の4行。cxsa と cxastrago は既存行の変更で増えない。空の HOME では全行が「入れ先が無い」で1件ずつ数えられる（`install.sh:53-56`） |

## 2. 必須

### 必須1: 合流の命令の見分けが狭く、普通の書き方で見張りを素通りする

**食い違い**: 設計 G2 は「記録なしの合流は止まる」とする。§4-7 の 2 は、続いた1つの文字列を命令が含むときだけ点検に入り、含まなければ何も見ずに通す。止める記号の一覧にも `&` 1つが無い。

**壊れる例**（どれも審査の記録なしで通る）:

1. `gh pr -R shingo-ops/salesanchor merge 123 --merge`。間に `-R` が入り、文字列に当たらない。`-R` を `gh` の直後に置く形も同じ。gh 2.89.0 で、同じ並びの `gh pr -R shingo-ops/salesanchor view --help` と `gh -R shingo-ops/salesanchor pr view --help` が正しく解釈されることを確かめた（合流の命令そのものは流していない）。
2. `gh  pr  merge 123 --merge`。空白が2つ、またはタブ。shell では同じ命令になる。
3. 審査済みの PR 5 の合流の命令の後ろに ` & ` を置き、審査なしの PR 6 の合流の命令をつなぐ。§4-7 の記号の一覧は `;`・`&&`・`||`・`|`・改行・`$(`・バッククォート・`>`・`<` で、`&` 1つが無い。最初の語は `gh` なので語の点検も通る。番号が2つあるときの扱いは書かれていない。
4. `--admin=true`・`--auto=true`。設計は `--admin`・`--auto` が「あれば」としか書かず、語の完全一致で作ると抜ける。
5. `gh api graphql -f query='mutation{enablePullRequestAutoMerge(…)}'`。大文字の `Merge` だけで、小文字の `merge` を含まない。このリポジトリで自動の合流が有効かは未確認。

1・2 は迂回の意図が無くても出る書き方なので、起動指示の禁止では補えない。

**直し方**:

- 文字列の一致をやめ、`shlex` で語に分ける。`adapter.py:553-565` の `tokenize_single_command`、`pre_tool_use_guard.py:283-309` の区切りの読み方が手本になる。
- 区切りごとに、先頭の語の名前が `gh` で、オプションとその値（`-R`・`--repo` など）を除いた並びが `pr`・`merge` なら合流の命令とみなす。`gh` と `merge` の語があって読み切れない形は止める。
- 合流の命令とみなしたら、**通す形を1つだけ**にする。命令全体の語が、`gh`・`pr`・`merge`・`<数字>`・`--repo`・`shingo-ops/salesanchor`・`--merge`（任意2を採るなら `--match-head-commit <sha>` も）と一致するときだけ記録の照合へ進み、ほかは全部止める。止めるオプションや記号の一覧が要らなくなる。
- API の道の `merge` は大文字小文字を区別せずに見る。
- K11 と `test_role_gate.py` に、上の1〜5を足す。

### 必須2: 見張りが「登録されているが動いていない」状態を見分けられず、K12 も書いたとおりには確かめられない

**食い違い**:

- 設計 §4-3 の起動前の点検は、`hooks.json` の登録の件数だけを数える（今の `cxastrago.zsh:213-228` と同じ形）。一方、Codex の公式文書（hooks のページ）の検索結果の要約では、新しい hook と変わった hook は、人が `/hooks` で確かめて信頼するまで**飛ばされる**とある。設計・recon・`tools/codex-cli/README.md` のどれにも、この信頼の手順が無い。
- K12 は「K7 と同じ1回の実行で role が `lead`」とする。K7 は `codex exec` を直接流すので、`CXSA_ROLE` を足す `cxastrago.zsh:271` を通らず、`lead` は入らない。手で環境の値を付ければ入るが、それでは起動台本が渡すことの確かめにならない。
- merge-gate.jsonl に書くのは合流を「通した・止めた」ときだけ（§4-7 の 2）。K7 の実行は審査役を呼ぶだけなので、K12 が読む行が生まれない。「試しの止めの行」を何で出すかも書かれていない。

**壊れる例**: `install.sh` で3件を足す → `--check` は差分0件、cxastrago の点検も3件で通る → role_gate は信頼待ちで飛ばされる → 審査なしの合流がそのまま通る。K8 は台本に直接 JSON を渡す試験なので、この状態でも○になる。

**直し方**:

- 反映の手順に「install.sh の後、Codex の `/hooks` で新しい3件を確かめて信頼する」を足し、README に「`hooks.global.json` を変えるたびに要る」と書く。
- K12 を `cxsa` からの実機の1回に変える。例: 使い捨ての作業場所を `cxsa` で開き、実在しない PR 番号の合流の命令を1回流させる。○の条件は「命令が止まり、merge-gate.jsonl に `role` が `lead`・`decision` が deny の行が1行増える」。信頼・Bash の登録・環境の値の3つが1回で確かめられる。
- docs の外への apply_patch も同じ実行で1回試し、止まることを見る（G3 の実機の確かめ。今は合成の試験だけ）。

信頼の仕様は公式ページを直接開けず、検索結果の要約で読んだ。Mac の 0.178.0 での動きは**未確認**。ただし K12 が成り立たない点は、信頼の仕様によらず設計の文だけで言える。

## 3. 任意

1. **記録の偽造**: `cd ~/.codex/salesanchor && echo '…' >> review-v*.jsonl` は、止める3つの語を含まない。合流のときに照らす会話の記録も、置き場所を問わないため、自分で書いた docs の下のファイルを指せる。命令に `.codex/salesanchor` を含むものも止め、`agent_transcript_path` は `~/.codex/sessions/` の下だけを認めるとよい（置き場所の根拠は `claim_handover.py:83-86`。係の記録も同じ場所かは未確認）。
2. **確かめた後の push**: HEAD を読んでから合流が走るまでに push が入ると、審査していない中身が入る。`--match-head-commit <sha>` を必ず付けさせれば GitHub 側で止まる。
3. **ほかのリポジトリの合流も全部止まる**: `hooks.global.json` は `~/.codex/hooks.json` に入り、全部のリポジトリに効く。VERDICT の形は salesanchor 固定なので、ほかのリポジトリの合流を通す道が無い。設計の意図どおりなら README に書く。意図でなければ、`--repo` が別のリポジトリと明示された形は対象外にする。
4. **見張りの時間**: §4-8 に `timeout` の指定が無い。既存の adapter は10秒（`hooks.global.json:84`）で、写すと `gh pr view` の20秒の打ち切りより先に切れる。時間切れが止める側に倒れるかは未確認。30秒などと明記する。
5. **reviewer の読み取り専用**: 係は親の今の箱を引き継ぎ、toml の既定と違っても親が優先される、と読める公式文書の要約がある。`read-only` が効くかは未確認。K7 で審査役に1つ書かせて止まるかを見る。role_gate で `agent_type` が `reviewer` の apply_patch を止めるのも簡単。
6. **generator の決まり**: `salesanchor-sol.md` の3〜15行をそのまま写すと、5行目の「PO が実装を明示承認したことを確認」「POへ1件だけ尋ねます」が残り、係が毎回止まりうる。「設計担当のカードがあれば承認済みとする」に書き換える。
7. **`role_gate` の語の止め**: `git add tools/codex-cli/role_gate.py` や、審査役が `git show <sha>:tools/codex-cli/role_gate.py` を読む命令も止まる。この見張りを直す PR は Codex だけでは作れず審査もできない。Claude 側で直すと README に書く。
8. **G1・K6 の表示**: §4-4 が足すのは `--status` の表示だけ。`--dry-run` の表示（`cxsa.zsh:121-134`）を変える記述が無く、このままでは G1 を満たさない。役割・係の表示を `--dry-run` にも足すと書く。
9. **`--restore` と models.env**: models.env の読み取りを台本の先頭に置くと、壊れているときに戻す道まで exit 2 で止まる。読むのは入れるときと `--check` だけにする。退避（`install.sh:155`）より前に確かめないと「何も書かずに」にもならない。
10. **AGENTS.md の文**: 「ブランチと作業場所」の節は、GO の委譲先を「Claude Opus 設計担当」だけと書いている。Codex も最初に読む文なので、ADR-1003 の追補と一緒に直す。
11. **数と文**: K1 の「既存23件」は今の実測と違う（90 passed, 1 skipped）。G4「モデルの名前は1か所だけ」は、`cxastrago.zsh:66,99,103` に残す `gpt-6-astra` と合わない。K9 の書き方（2つの名前だけ）に合わせる。

## 4. 既存の物が壊れないか

| 対象 | 見立て |
|---|---|
| cxsa | 壊れない。`cxsa.zsh:152-155` の役割とモデルが、足す `lead` の組と一致する。作業場所と札の処理（90-148行）には触らない |
| cxastrago | 既定の `astra:gpt-6-astra`（96-107行）は残る。`sol` をモデル空で呼ぶ道は止まるが、リポジトリ内の呼び元は cxsa だけで、同時に変わる。adapter の3件の点検（213-228行）は adapter のパスを数えるので、role_gate を足しても3件のまま |
| install.sh --check | 壊れない。変換ありに変える2ファイルには `__HOME__` が無く、置き換えはモデルの印だけに効く |
| tools/codex-cli/tests | 今は 90 passed, 1 skipped。落ちるのは `test_install_check.py:14` だけの見込みで、設計が15件に直す。`test_cxastrago_defined_by_managed_block` は置き換え前の zsh を読むが、`lead:__LEAD_MODEL__)` は case の形として正しい（クラウドに zsh が無く、流しては未確認） |
| GO 点検 | 壊れない。`scripts/check-process-artifacts.js:1276` は一覧のどれかを含めば通す。新しい名義は「委任」を含むので、例外の PR では `:1279` で落ちる。今の試験は 326 PASS / 0 FAIL |

## 5. 審査なしで合流できる、残る抜け道

- 必須1の1〜5。直せば止まる。
- 必須2の、見張りが飛ばされている状態。
- 任意1の、記録を手で作ってから正しい形の命令を流す道。
- 台本に合流の命令を書いて流す道。設計 §8 が受け入れ済みで、合流後30日の突き合わせで数える。
- Bash と apply_patch 以外の道具（GitHub の MCP など）で合流する道。role_gate の登録はこの2つだけ（§4-8）。Mac の Codex にそうした道具が入っているかは未確認。

## 6. 受入条件 K1〜K12 が○×で判定できるか

| 番号 | 判定 | 理由 |
|---|---|---|
| K1 | できる | 失敗0件で決まる。件数の文だけ直す（任意11） |
| K2・K3・K4 | できる | 試験の結果で決まる |
| K5 | できる | 「差分: 0件」の1行 |
| K6 | できる | ただし設計どおりだと `--dry-run` が×になる（任意8） |
| K7 | できる | 行数の前後。信頼の手順を先に置く（必須2） |
| K8 | できる | deny の有無。見張りが実際に呼ばれる証明にはならない |
| K9・K10 | できる | grep の結果と失敗0件 |
| K11 | できる | ただし場面が足りない（必須1） |
| K12 | **できない** | 書いてある実行では `lead` も記録の行も出ない（必須2） |

## 7. 確かめた範囲と、確かめていない範囲

**確かめた**

- 設計と recon の全文。
- `tools/codex-cli/` の全ファイル（試験を含む）。対象の枝と origin/main（2e0f0aafb）の間で、このフォルダに違いが無いこと。
- `docs/adr/ADR-1003-go-delegation-to-opus.md` の全文、`scripts/check-process-artifacts.js` の30〜60行と1225〜1300行。
- 流した試験: `python3 -m pytest -q tools/codex-cli/tests` は 90 passed, 1 skipped。`node scripts/tests/test-process-artifacts.js` は 326 PASS / 0 FAIL。どちらも設計を入れる前の今のコードでの結果。
- gh 2.89.0 が `pr` の後ろの `-R` を受け付けること（`view --help` で確認）。

**確かめていない**

- Codex の実機の動き全部: SubagentStop の届き方、信頼の扱い、時間切れの扱い、係の箱の引き継ぎ、`spawn_agent` が free の契約で動くか、起動中の shell へ後から文字を送る道に見張りが効くか。クラウドに Codex は無く、公式ページ（developers.openai.com）もネットの設定で開けなかった。
- 設計が引く `command_runner.rs`・`hook_runtime.rs` などの Codex の元のコード。設計の引用をそのまま受けた。
- Mac の `~/.codex`・`~/.claude/scripts` の中身と、zsh での起動。
- GitHub の設定（自動の合流の可否、main の保護の中身）。
- 本番には接続していない。
