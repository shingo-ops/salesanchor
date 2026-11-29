#!/bin/bash
# ワイヤレスデバッグ(ADB)が落ちたときに人の手なしで復旧する。
#
# 使い方: 単発実行で使う。
#   bash adb-recover.sh
# cron 等での常駐実行はまだ入れない（PO判断待ち、2026-11-29設計）。
#
# 試す順序（最初に成功した時点で終了する）:
#   1. endpoint ファイルに保存済みの接続先へ adb connect（走査なし・約1秒）。
#      ADBが生きていればここで即終了する。
#   2. 失敗したら adb-discover.sh でポート走査（30000-55000、約60〜180秒）し直す。
#   3. 走査が「待ち受けゼロ」(exit 2) のときだけ、自作アプリの保守口（MaintenanceChannel）に
#      合図ファイルを置く。アプリは実行予約のたび（実測で1分おき程度）に合図を確認し、
#      見つけると adb_wifi_enabled を強制的に開け閉め(cycle)してファイルを消す。消えたのを
#      確認してから再走査する（実測2026-11-29: 合図を置いてから47秒で復旧）。
#   4. それでも繋がらなければ原因別の終了コードで終わる。
#
# ADBが生きている間は絶対に合図を置かない。cycle は動いているADB接続を自分で切ってしまう
# ため、生きている接続に対して撃つと自爆する。これは「手順1か2で成功したら即 exit する」
# 構造そのもので保証している（手順3に到達するのは待ち受けゼロ、つまりADBが死んでいる
# ことが走査で確認できた場合だけ）。
#
# 終了コード:
#   0  = 復旧した（既に繋がっていた場合も含む）
#   1  = 走査自体が失敗した（adb-discover.sh exit=1、python3が無い等）
#   10 = 合図が消費されない（アプリが止まっている疑い）
#   11 = cycle後も待ち受けゼロ
#   12 = 待ち受けはあるが device にならない（ペア設定失効の疑い＝人の手が必要）
set -u
export PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin

DIR=$(cd "$(dirname "$0")" && pwd)
ENDPOINT="$DIR/endpoint"
DISCOVER="$DIR/adb-discover.sh"
LOG="$DIR/adb-recover.log"
LOCKFILE="$DIR/.adb-recover.lock"
# アプリ側（MaintenanceChannel）の合図ファイル。固定パス（run-*.jsonl と同じディレクトリ）。
SIGNAL=/sdcard/Download/sa-line-notify/maintenance-open
SIGNAL_WAIT_SEC=${SIGNAL_WAIT_SEC:-180}

# 二重起動防止。既に動いていれば静かに抜ける。
# 「already_running」はログに書かない（毎回同じ理由で埋まり、他の結果を読みにくくするため）。
exec 9>"$LOCKFILE"
flock -n 9 || exit 0

log() {
  printf '%s\t%s\t%s\n' "$(date +%Y-%m-%dT%H:%M:%S%z)" "$1" "$2" >> "$LOG"
}

# $1=接続先(host:port) の adb devices 上の状態（device/offline/unauthorized等、無ければ空）を返す。
state_of() {
  timeout 10 adb devices 2>/dev/null | awk -v d="$1" '$1==d{print $2}'
}

# 手順1: 保存済みの接続先へ最短経路で繋ぎ直す。
if [ -s "$ENDPOINT" ]; then
  ep=$(cat "$ENDPOINT")
  timeout 15 adb connect "$ep" >/dev/null 2>&1
  if [ "$(state_of "$ep")" = "device" ]; then
    log already_connected "$ep"
    exit 0
  fi
fi

# 手順2: 保存先がだめなら走査し直す。
scan_out=$("$DISCOVER" 2>/dev/null)
scan_rc=$?

if [ "$scan_rc" -eq 0 ]; then
  log recovered_by_scan "$scan_out"
  exit 0
fi
if [ "$scan_rc" -eq 1 ]; then
  log scan_failed "adb-discover.sh exit=1"
  exit 1
fi
if [ "$scan_rc" -eq 3 ]; then
  log pairing_expired "adb-discover.sh exit=3"
  exit 12
fi
if [ "$scan_rc" -ne 2 ]; then
  # adb-discover.sh の終了コードは 0/1/2/3 のみの想定。想定外は安全側（走査失敗扱い）に倒す。
  log scan_failed "adb-discover.sh exit=$scan_rc (想定外)"
  exit 1
fi

# 手順3: 待ち受けゼロ(exit 2)のときだけ合図ファイルを置く。ここに来る時点でADBは死んでいる
# ことが走査で確認済みなので、cycle で生きている接続を切る心配は無い。
started_at=$(date +%s)
: > "$SIGNAL" 2>/dev/null
if [ ! -e "$SIGNAL" ]; then
  log signal_not_consumed "合図ファイルを置けない($SIGNAL)"
  exit 10
fi

elapsed=0
consumed=0
while [ "$elapsed" -lt "$SIGNAL_WAIT_SEC" ]; do
  sleep 15
  elapsed=$((elapsed + 15))
  if [ ! -e "$SIGNAL" ]; then
    consumed=1
    break
  fi
done

if [ "$consumed" -ne 1 ]; then
  log signal_not_consumed "waited=${elapsed}s (アプリ停止の疑い)"
  rm -f "$SIGNAL" 2>/dev/null
  exit 10
fi

# 合図の消費(ファイル削除)とcycle本体(0→約2秒待ち→1)は同じ処理の中で順に起きるため、
# 消えた直後に走査すると間に合わないことがある。5秒待ってから再走査する。
sleep 5
scan_out=$("$DISCOVER" 2>/dev/null)
scan_rc=$?
waited=$(( $(date +%s) - started_at ))

if [ "$scan_rc" -eq 0 ]; then
  log recovered_by_signal "$scan_out waited=${waited}s"
  exit 0
fi
if [ "$scan_rc" -eq 3 ]; then
  log pairing_expired "adb-discover.sh exit=3 after cycle, waited=${waited}s"
  exit 12
fi
if [ "$scan_rc" -eq 1 ]; then
  log scan_failed "adb-discover.sh exit=1 after cycle, waited=${waited}s"
  exit 1
fi

log no_listener_after_cycle "adb-discover.sh exit=$scan_rc waited=${waited}s"
exit 11
