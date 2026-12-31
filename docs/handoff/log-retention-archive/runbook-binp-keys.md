<!-- バッククォート内のパスはリポジトリルートからのフルパスのみ（ゲートが実在確認する）。
     リポジトリ外のパス（PO の Mac の中の場所）はバッククォートを付けない。 -->
# 便P 手順書 — 別保管を閉じる鍵（age）を PO が作る

**設計**: `docs/handoff/log-retention-archive/design.md`（§1-1・計画票の便P・§6）  
**ADR**: ADR-1097（Proposed）  
**日付**: 2026-12-31（第 1 版）  
**流す人**: PO 本人だけ（チャットの入力欄で、行の頭に `!` を付けて流す）。AI は秘密鍵の値を見ない・読まない・頼まない。

---

## 0. 先に知っておくこと

- `!` で流した命令の出力は、そのままチャットに出て AI にも見える。だから、この手順の命令は**秘密鍵の値を画面に出さない形だけ**にしてある。手順にない命令（特に秘密鍵のファイルを `cat` などで表示する命令）は流さない。
- 鍵は 2 本作る（主・控え）。どちらか 1 本あれば、別保管を開けられる。2 本ともなくすと、別保管は二度と開けられない（設計の F6）。
- 鍵の種類は、age 1.4 の標準の「量子計算機に強い形」（ML-KEM-768 と X25519 の組み合わせ）にする。理由は §4。
- 作るのは PO の Mac（age 1.4.0 が入っていることを 2026-12-31 に Opus が `age --version` で確かめた。出力 `v1.4.0`）。

## 1. 鍵を作る（`!` で 1 行ずつ）

（１）鍵の置き場を作る（PO だけが読める場所）。~/.age には前から別のファイルが 1 つある（2026-12-31 に Opus が数だけ確かめた。名前と中身は見ていない）ので、混ざらないように専用のフォルダ ~/.age/salesanchor-log-archive を作る。

```
! mkdir -p ~/.age/salesanchor-log-archive && chmod 700 ~/.age ~/.age/salesanchor-log-archive
```

（２）主の鍵を作る。画面に出るのは `Public key: age1pq1…`（公開鍵。人に見せてよい値）だけ。秘密鍵はファイルの中にだけ入る。同じ名前のファイルがあると age-keygen は上書きせずに止まる（`failed to open output file` と出る）。

```
! age-keygen -o ~/.age/salesanchor-log-archive/main.txt && chmod 600 ~/.age/salesanchor-log-archive/main.txt
```

（３）控えの鍵を作る（作り方は同じ。名前だけ違う）。

```
! age-keygen -o ~/.age/salesanchor-log-archive/backup.txt && chmod 600 ~/.age/salesanchor-log-archive/backup.txt
```

（４）公開鍵 2 本だけを 1 つのファイルに書き出す（`-y` は秘密鍵から公開鍵を作る。出すのは公開鍵だけ）。

```
! age-keygen -y ~/.age/salesanchor-log-archive/main.txt > ~/.age/salesanchor-log-archive/recipients.txt && age-keygen -y ~/.age/salesanchor-log-archive/backup.txt >> ~/.age/salesanchor-log-archive/recipients.txt && wc -l ~/.age/salesanchor-log-archive/recipients.txt
```

期待: 最後に `2` と出る。

## 2. 鍵が使えるか確かめる（`!` で 1 行ずつ）

（１）主の鍵で、公開鍵 2 本あてに閉じた文字を開けられるか。

```
! echo ok-main | age -R ~/.age/salesanchor-log-archive/recipients.txt | age -d -i ~/.age/salesanchor-log-archive/main.txt
```

期待: `ok-main` と出る。

（２）控えの鍵でも開けられるか。

```
! echo ok-backup | age -R ~/.age/salesanchor-log-archive/recipients.txt | age -d -i ~/.age/salesanchor-log-archive/backup.txt
```

期待: `ok-backup` と出る。

## 3. 鍵をしまう（ここは PO の手で）

> 2026-12-31 の実際: PO の決めで、2 本とも Mac のファイルに残し、Google Keep のメモ 2 つに入れた（パスワード管理ソフト・紙・(5) の消す手順は使っていない）。(3) の確かめは主・控えそれぞれで行い、どちらも `1`。置き場と弱みは `docs/handoff/log-retention-archive/design.md` §1-1（第 8.5 版）。

先に: クリップボードの履歴を残すアプリ（例: 履歴機能のある貼り付けアプリ）を使っている場合は、この節の間だけ止める。iPhone などへ貼り付け用の控えが渡る仕組み（ユニバーサルクリップボード）もあるので、ほかの Apple 機器で貼り付けない。

（１）主の鍵を、パスワード管理ソフトにも入れる。次の行は、鍵のファイルの中身を画面に出さずに、貼り付け用の控え（クリップボード）へ写す。

```
! pbcopy < ~/.age/salesanchor-log-archive/main.txt
```

パスワード管理ソフトで新しい項目（名前の例: 「Sales Anchor 記録の別保管の鍵（主）」）を作り、メモ欄に貼り付けて保存する。主の鍵のファイルは Mac に残す（開けるときに使う）。

（２）控えの鍵を、主とは別の保管庫（パスワード管理ソフトの別の保管庫、または紙）に入れる。

```
! pbcopy < ~/.age/salesanchor-log-archive/backup.txt
```

別の保管庫に新しい項目（名前の例: 「Sales Anchor 記録の別保管の鍵（控え）」）を作り、貼り付けて保存する。紙にする場合は、ファイルを開かずに印刷する（! lpr ~/.age/salesanchor-log-archive/backup.txt）。

（３）しまった控えが正しいかを確かめる（パスワード管理ソフトの場合）。別の保管庫の項目からメモ欄の中身を写し（コピー）、次の行を流す。写した中身から公開鍵を作り、公開鍵のファイルの 2 行目（控えの公開鍵）と同じかを数える。画面に出るのは数だけ。

```
! pbpaste | age-keygen -y | grep -cxF "$(sed -n 2p ~/.age/salesanchor-log-archive/recipients.txt)"
```

期待: `1` と出る。主の鍵を写してしまった場合は `0` になる（2 行目だけと比べるため）。`0` やエラーが出たら（４）（５）に進まず AI に知らせる（控えのファイルはまだ Mac にあるので、やり直せる）。紙の場合はこの確かめを飛ばし、3 か月ごとの開ける練習（設計の K8）で確かめる。

（４）貼り付け用の控えを空にする。

```
! pbcopy < /dev/null
```

（５）控えの鍵のファイルを Mac から消す（控えは Mac の外にだけ置く。Mac が壊れても控えが残るように）。消しても SSD の上に跡が残ることがあるが、PO だけが使う Mac なので許容する。

```
! rm ~/.age/salesanchor-log-archive/backup.txt && ls ~/.age/salesanchor-log-archive
```

期待: `main.txt` と `recipients.txt` の 2 つだけが出る。

## 4. 鍵の種類を「量子計算機に強い形」にした理由

- 別保管は 3 年置く。今の形（X25519 だけ）で閉じたファイルは、将来の量子計算機で開けられるおそれがある。age の公式の説明も、今の形は「将来の量子計算機に対して安全ではない」と書いている（age-keygen の説明書 `-pq=false` の項。Context7 `/filosottile/age` で 2026-12-31 に確認）。
- age 1.4 は、何も指定しなければこの形で作る（2026-12-31 に Mac の `age-keygen --help` で確認）。
- 弊害は 3 つ。どれも小さい。
  - 公開鍵が長い（1 本約 2,000 文字）。公開鍵はファイルで扱うので、手で写さない。
  - 閉じる側（prod2）に age 1.3.0 以上が要る（README「Support for post-quantum keys is built into age v1.3.0 and later」）。prod2 には今 age が無い（便0 の実行 52256222000 の記録 `cmd_age=no`）。便2a で公式の配布物を版とハッシュを固定して入れるので、1.3.0 以上を選ぶ。
  - 2 本の鍵は同じ形にそろえる必要がある（age は量子計算機に強い形と今の形を混ぜて閉じると `incompatible` で止まる）。この手順では 2 本とも同じ形で作る。

## 4-1. 手順の試し（2026-12-31 Opus）

- 作業者の手元の使い捨ての場所（本物の ~ ではない）で、§1・§2 の命令を同じ順に流した。公開鍵は 2 本とも `age1pq1` で始まり、`wc -l` は 2、`ok-main`・`ok-backup` が出た。同じ名前でもう一度作ると上書きせずに止まった。秘密鍵の行は `AGE-SECRET-KEY-PQ-1` で始まる 77 文字だった。試しの鍵はその場で消した。§3（３）の確かめも、正しい控えで `1`、主の鍵・違う中身・空で `0` と出て、秘密鍵の文字は 0 件だった（2026-12-31）。

## 5. 終わったら AI がすること

1. PO が「鍵できた」とチャットに書く。
2. AI は、公開鍵のファイル（~/.age/salesanchor-log-archive/recipients.txt）だけを読み、2 行あること・どちらの行も `age1pq1` で始まることを確かめる。秘密鍵のファイルは読まない。
3. AI は、その中身を `monitoring/log-archive/` の recipients.txt（新規）としてリポジトリに置く PR を出す（公開鍵は人に見せてよい値。設計 §1-1）。
4. 設計の K7 の式（秘密鍵の形）が、リポジトリと prod2 で 0 件であることを、便2a で数える。

## 6. 困ったとき

- §1 の（２）（３）で `failed to open output file` と出て止まった: 前に作った鍵が残っている。消さずに AI に知らせる（どちらを使うかを決める）。
- §2 で `ok-…` と出ない: 鍵をしまう（§3）に進まず、AI に知らせる。
- 鍵を 1 本なくした: 残りの 1 本で開けられる。新しい鍵を作り直し、公開鍵のファイルを入れ替える（古いファイルは古い鍵でしか開けない）。
