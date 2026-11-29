#!/bin/bash
# ワイヤレスデバッグ(ADB)が落ちたときに人の手なしで復旧する。
#
# 使い方: 単発実行で使う。
#   bash adb-recover.sh
# cron 等での常駐実行はまだ入れない（PO判断待ち、2026-11-29設計）。
#
# 試す順序（最初に成功した時点で終了する）:
#   0. 手元の adb サーバー自体の健康診断（下記「なぜ手順0が必要か」参照）。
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
# なぜ手順0・合図直前の最終確認が必要か（2026-11-29 20:41 実機）:
#   版30のAPKを `adb install -r` した直後、`timeout 10 adb devices` 自体が10秒で返らなく
#   なった（exit 124）。端末は生きていて、無線デバッグのポート(41417)も変わっていなかった。
#   つまり「端末のadbdが死んだ」のではなく「手元のadbサーバーが固まった」ケースがある。
#   直し方は `adb kill-server` → `adb connect` で即復帰（server再起動のみで端末側は無関係）。
#   これを放置すると、手順1・2が両方タイムアウトで失敗 → 待ち受けゼロと誤認して手順3に
#   進み、生きている adbd に対して無駄に合図を置いてcycleさせてしまう（しかも手元の
#   サーバーが固まったままなので、どのみち復旧もしない）。つまり壊しに行く動きになる。
#   これを塞ぐため、(0)開始時に手元のサーバーの応答を確認して必要なら立て直し、
#   (3直前)合図を置く直前にもう一度応答を確認する、の二重の歯止めを入れる。
#
# 結果の語（ログ2列目）: already_connected / recovered_by_scan / recovered_by_signal /
#   signal_not_consumed / no_listener_after_cycle / pairing_expired / scan_failed /
#   adb_server_restarted（手順0でサーバーを立て直した時だけ書く例外行・滅多に起きない） /
#   adb_server_unhealthy
#
# 終了コード:
#   0  = 復旧した（既に繋がっていた場合も含む）
#   1  = 走査自体が失敗した（adb-discover.sh exit=1、python3が無い等）
#   10 = 合図が消費されない（アプリが止まっている疑い）
#   11 = cycle後も待ち受けゼロ
#   12 = 待ち受けはあるが device にならない（ペア設定失効の疑い＝人の手が必要）
#   13 = 合図を置く直前の最終確認で手元のadbサーバーがまだ不健康（人の手が必要）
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

# 手順0: 手元の adb サーバー自体の健康診断。timeout 10 adb devices が時間切れ(exit 124)
# または異常終了したら、手元のサーバーが固まっている（端末側は無関係）とみなして
# kill-server→2秒待ち→start-server で立て直す。立て直した後は手順1から通常どおり続ける
# （この行は滅多に起きないため、ログを汚さない例外として許可されている）。
timeout 10 adb devices >/dev/null 2>&1
health_rc=$?
if [ "$health_rc" -ne 0 ]; then
  detail="after=exit=$health_rc"
  [ "$health_rc" -eq 124 ] && detail="after=hang"
  timeout 20 adb kill-server >/dev/null 2>&1
  sleep 2
  timeout 20 adb start-server >/dev/null 2>&1
  # start-server が無いバージョンでも、次の adb devices が自動でサーバーを起動する。
  timeout 10 adb devices >/dev/null 2>&1
  log adb_server_restarted "$detail"
fi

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

# 手順3の直前の最終確認: 手元の adb サーバーがまだ正常に応答するか確認する（上記「なぜ
# 手順0・この確認が必要か」参照）。手順0を通過していても、走査中に再度サーバーが固まる
# 可能性はゼロではない。ここが壊れている状態で合図を置くと、サーバー不在で復旧を確認
# できないまま生きている adbd を不要にcycleさせてしまうため、置く前に必ず確認する。
timeout 10 adb devices >/dev/null 2>&1
if [ $? -ne 0 ]; then
  log adb_server_unhealthy "合図を置く前の最終確認で adb devices が異常終了（手元のサーバー不健康の疑い）"
  exit 13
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
