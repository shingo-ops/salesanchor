# ADB（無線デバッグ）の自動復旧

端末のADBが落ちても人の手なしで戻すための道具。2026-11-29 に実機で確立。

## 二段構え

| 段 | 何が立つか | 効く場面 | 必要なもの |
|---|---|---|---|
| 端末側 | アプリ（`MaintenanceChannel`）が起動時に無線デバッグを開け直す | 端末の再起動後（**初回解錠のあと**） | 既に稼働中（実績4回） |
| 手元・段A | Claude Code の `SessionStart` フックが見張り番を立てる | Termux が落ちて戻った／セッションを開いた | `~/.claude/settings.json`（`hook-session-start.sh`） |
| 手元・段B | Termux:Boot が端末起動時に見張り番を立てる | 誰もセッションを開かないとき | `com.termux.boot`（F-Droid版）＋ `termux-boot/10-adb-recover` |

## ファイル

- `adb-discover.sh` — 無線デバッグのポートを走査して接続。**自己接続の誤検出を除く修正入り**。
- `adb-recover.sh` — 単発の復旧。endpoint再接続 → 走査 → （待ち受けゼロのときだけ）合図ファイル → 再走査。
- `adb-recover-loop.sh` — 30分おきに `adb-recover.sh` を回す見張り番（PO決定 2026-11-29）。`flock` で1本だけ。
- `hook-session-start.sh` — `SessionStart` フックから呼ぶ。見張り番を立てて即戻る。
- `termux-boot/10-adb-recover` — Termux:Boot の起動時スクリプト。置き場は `~/.termux/boot/`（Termux側のホーム）。

## 導入（端末側・2026-11-29 実施済み）

1. F-Droid版 Termux:Boot を入れる。**GitHub版は署名が違うので使えない**（Termux本体と同じ鍵が必須）。
   端末のTermuxの署名は `228fb2cf…`（CN=FDroid）で、F-Droid版 Termux:Boot（versionCode 1000）と一致を実測。
2. 入れるときADB経由の検査にはじかれる場合は、`settings put global verifier_verify_adb_installs 0` で一時的に外し、**導入直後に必ず元へ戻す**（元は未設定＝`settings delete global ...`）。
3. 公式手順どおり一度起動する（`am start -n com.termux.boot/.BootActivity` で代用できる。`stopped=false` になれば合図を受け取れる）。
4. `~/.termux/boot/10-adb-recover` を置いて `chmod 700`。
5. Termux:Boot は Termux と同じ uid（10420）なので、省電力の除外は既存の `com.termux` の設定を共有する（追加設定は不要）。

## 実機への配り方（正本は repo 側）

`tools/line-auto-export/` が正本。実機（端末の proot）で動くのは `/root/line-auto-export/` の
コピーなので、**直した後に必ず配る**。

```sh
D=/root/line-auto-export
cp tools/line-auto-export/adb-recover.sh      "$D/"; chmod 755 "$D/adb-recover.sh"
cp tools/line-auto-export/adb-recover-loop.sh "$D/"
cp tools/line-auto-export/adb-discover.sh     "$D/"; chmod 711 "$D/adb-discover.sh"
for f in adb-recover.sh adb-recover-loop.sh adb-discover.sh hook-session-start.sh; do
  diff -q "tools/line-auto-export/$f" "$D/$f" || echo "DIFFER $f"
done
pkill -f adb-recover-loop.sh   # 見張り番を配った版で立て直す
setsid nohup bash $D/adb-recover-loop.sh >/dev/null 2>&1 &
```

配り忘れの実例（2026-11-30）: exit3 の再試行（`71595575e`）は repo にしか無く、実機は
古い版のまま回っていた。「直した＝効いている」ではないので、上の `diff -q` で毎回確かめる。

## 自己試験

`adb-recover-selftest.sh` が下の3つを実機で確かめる（所要1分弱・ADBを壊さない）。

```sh
bash tools/line-auto-export/adb-recover-selftest.sh
```

| 試験 | 作る状況 | 合格の条件 |
|---|---|---|
| A | 死んだロック（adbサーバーが握ったまま） | `lock_stuck` を記録して**続行**する |
| B | ロックを空にして普通に実行 | 実行後もロックが**空**（＝fdが漏れていない） |
| C | 別の `adb-recover.sh` が実行中 | 何も記録せず静かに exit 0 |

## 分かっている限界

- **初回解錠まではADBもアプリも動けない**（端末がファイル単位暗号化のため）。ここは設計で埋められない。
- 見張り番は Termux / proot の中で動くので、Termux が落ちると消える（段Aと段Bで立て直す）。
- `termux-wake-lock` は意図的に使わない（電池切れで端末が落ちた実績があるため）。
- **ロック用の fd を子プロセスに渡してはいけない**（2026-11-30 実測の事故）。adb の呼び出しは
  常駐する adb サーバーを起こし、その常駐プロセスが fd を相続したままロックを握り続けるため、
  以降の実行が全部 `flock` で静かに終わり、**自動復旧だけが黙って止まる**（実害: 15:27〜20:55
  の5時間28分、ADBが落ちたまま誰も気づけなかった。見張り番は生きていて呼んではいた）。
  対策は `adbq`（`9>&-` 付きで adb を呼ぶ包み）と、死んだロックを見つけたら `lock_stuck` を
  記録して続行する安全網。bash の自動割当fd（`exec {VAR}>file`）でも漏れることを実測済み。
- 見張り番が止まっても誰も気づけない（ログが増えないだけ）。外から見る仕組みは別件
  （`/api/health/line-import` は LINE取込の空白を見るもので、ADBの死は見ていない）。
