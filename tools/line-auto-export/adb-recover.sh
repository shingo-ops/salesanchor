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
#      合図ファイルを置く。アプリ側の `checkSignalFile` は `scheduleAt`（実行予約）の中でしか
#      走らない＝毎回の実行完了時にしか見に来ない。通常は補完周期（日中30分・深夜0:00-6:59は
#      60分）の間隔でしか予約が回らないため、何十分も見に来ないのが正常（実測2026-11-27で
#      47秒だったのは、たまたまアプリが defer_in_use で1分おきに再予約していた例外的な状態
#      だったから）。消えたのを確認してから再走査する。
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
#   signal_not_consumed / signal_pending / no_listener_after_cycle / pairing_expired /
#   scan_failed / adb_server_restarted（手順0でサーバーを立て直した時だけ書く例外行・
#   滅多に起きない） / adb_server_unhealthy / lock_stuck（ロックの保持者が別の
#   adb-recover.sh ではなかった＝競合ではなく故障。下記「ロック用fdを子に渡さない」参照）
#
# 終了コード:
#   0  = 復旧した（既に繋がっていた場合も含む）
#   1  = 走査自体が失敗した（adb-discover.sh exit=1、python3が無い等）
#   10 = 合図ファイルを置けない（書き込み経路そのものの故障。アプリの生死とは無関係）
#   11 = cycle後も待ち受けゼロ
#   12 = 待ち受けはあるが device にならない（SCAN_RETRY_MAX回試しても同じ結果＝
#        ペア設定失効の疑い、人の手が必要）
#   13 = 合図を置く直前の最終確認で手元のadbサーバーがまだ不健康（人の手が必要）
#   14 = SIGNAL_WAIT_SEC内に合図が消費されなかった（合図は消さずに残す＝次回の
#        scheduleAt で消費される見込みなので、これ自体は異常終了ではない）
set -u
export PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin

DIR=$(cd "$(dirname "$0")" && pwd)
ENDPOINT="$DIR/endpoint"
DISCOVER="$DIR/adb-discover.sh"
LOG="$DIR/adb-recover.log"
LOCKFILE="$DIR/.adb-recover.lock"
# アプリ側（MaintenanceChannel）の合図ファイル。固定パス（run-*.jsonl と同じディレクトリ）。
SIGNAL=/sdcard/Download/sa-line-notify/maintenance-open
# 既定2400秒(40分): アプリが合図を見に来られるのは scheduleAt（実行予約）が呼ばれた時だけで、
# その間隔の上限は補完周期（CORE_COMPLEMENT_INTERVAL_MS）＝日中30分・深夜0:00-6:59は60分
# （2026-11-29実機確認）。日中の最悪値30分を確実に超える値が必要なため40分とした。深夜帯の
# 60分は1回の待ちでは足りないことがあるが、合図は消さずに残すので（signal_pending）、
# 見張り番（30分おき運用を想定）の次の回で拾える。
SIGNAL_WAIT_SEC=${SIGNAL_WAIT_SEC:-2400}
# 待ちの刻み。40分を15秒刻みで回す必要はないため30秒に広げた。
SIGNAL_POLL_SEC=${SIGNAL_POLL_SEC:-30}
# adb-discover.sh が exit 3（待ち受けはあるが device にならない）を返したときの再試行回数と
# 待ち時間。2026-11-29 23:42実機: exit3は立ち上がり途中のadbdを1回見ただけでも起こり得る
# （23:43:43にexit3でpairing_expiredにしたが、ペア設定は切れておらず、同じ手順を23:48:10に
# 走らせたら recovered_by_scan で普通に復旧した）。1サンプルで「人の手が必要」と判定しない
# よう再試行する。走査自体が60〜80秒かかるので、既定3回（初回+再試行2回）＝最悪4分強。
SCAN_RETRY_MAX=${SCAN_RETRY_MAX:-3}
SCAN_RETRY_WAIT_SEC=${SCAN_RETRY_WAIT_SEC:-10}

log() {
  printf '%s\t%s\t%s\n' "$(date +%Y-%m-%dT%H:%M:%S%z)" "$1" "$2" >> "$LOG"
}

# ロック用fdを子に渡さない（2026-11-30 実測の真因）:
#   adb の最初の呼び出しは常駐する adb サーバー（adb -L tcp:5037 fork-server）を起こす。
#   この常駐プロセスはロック用の fd 9 をそのまま相続して生き続けるため、adb-recover.sh が
#   終わってもロックが解放されない（実測: /proc/<adbサーバーのpid>/fd/9 が
#   .adb-recover.lock を指しており、adb kill-server した瞬間にロックが空いた）。
#   結果、それ以降の実行はすべて下の flock で静かに exit 0 し、ログに1行も残らないまま
#   自動復旧だけが止まる。実害: 2026-11-30 15:27〜20:55 の5時間28分、ADBが落ちたまま
#   誰も気づけなかった（見張り番は生きていて、30分おきに呼んではいた）。
#   対策は2つ。(a) adb を起こしうる子プロセスは必ず fd 9 を閉じて呼ぶ（adbq / run_discover）。
#   (b) それでもロックが残ったときに黙り続けないよう、保持者を調べて lock_stuck を残す。
#   bash の自動割当fd（exec {VAR}>file）でも子に漏れることを実測済みなので、
#   「閉じて渡す」以外の近道は無い。
# $1 = タイムアウト秒、以降 = adb に渡す引数。
adbq() {
  local t=$1; shift
  timeout "$t" adb "$@" 9>&-
}

# ロックファイルを開いているプロセスを "pid=NNN cmd=..." の形で返す（無ければ空）。
# lsof/fuser が無い環境のため /proc を直接見る。
# cmdline は絶対に切り詰めない。切り詰めると判定語（adb-recover.sh）が消えて
# 「正当な競合」を見落とす（2026-11-30 試験Cで実測：60文字で切ったら長い実行パスの
# 後ろにある adb-recover.sh が落ちた）。長さを詰めるのは記録するときだけにする。
lock_holders() {
  local d fd target out=
  for d in /proc/[0-9]*; do
    for fd in "$d"/fd/*; do
      target=$(readlink "$fd" 2>/dev/null) || continue
      [ "$target" = "$LOCKFILE" ] || continue
      out="$out pid=${d#/proc/} cmd=$(tr '\0' ' ' < "$d/cmdline" 2>/dev/null)"
      break
    done
  done
  printf '%s' "${out# }"
}

# 二重起動防止。別の adb-recover.sh が動いていれば静かに抜ける。
# 「already_running」はログに書かない（毎回同じ理由で埋まり、他の結果を読みにくくするため）。
exec 9>"$LOCKFILE"
if ! flock -n 9; then
  # 保持者を調べる前に自分の fd 9 を閉じる。閉じないと自分自身（と調査中に fork される
  # 自分の分身）が保持者に数えられ、cmdline が adb-recover.sh なので「正当な競合」と
  # 誤判定して黙って抜けてしまう（2026-11-30 試験Aで実測）。
  exec 9>&-
  holders=$(lock_holders)
  case "$holders" in
    *adb-recover.sh*) exit 0 ;;  # 正当な競合（別の実行中）。静かに抜ける。
    *)
      # 正当な保持者がいない＝上記(a)の漏れや古い版が残した「死んだロック」。
      # ここで黙って抜けると自動復旧が永久に止まるので、記録して処理を続ける
      # （保持者が adb-recover.sh でないなら、そもそも競合は存在しない）。
      log lock_stuck "holders=[$(printf '%s' "${holders:-不明}" | cut -c1-300)] ロックを無視して続行"
      # 以降の子に渡す fd 9 を用意し直す（ロックは取れないまま＝持っているつもりにならない）。
      exec 9>"$LOCKFILE"
      ;;
  esac
fi

# $1=接続先(host:port) の adb devices 上の状態（device/offline/unauthorized等、無ければ空）を返す。
state_of() {
  adbq 10 devices 2>/dev/null | awk -v d="$1" '$1==d{print $2}'
}

# adb-discover.sh を実行し、exit 3 のときだけ SCAN_RETRY_WAIT_SEC 秒待って
# SCAN_RETRY_MAX 回まで試す（exit 0/1/2 はその場で確定、再試行しない）。
# 標準エラー（adb-discover.sh がexit3のとき候補ポートを書く "candidates: ..." 行）は
# 捨てずに一時ファイルで受け取り、グローバル変数 DISCOVER_ERR に残す。
# 呼び出し元が使うグローバル変数: scan_out（標準出力）, scan_rc（最終exit）,
# DISCOVER_ERR（最終試行の標準エラー）, DISCOVER_TRIES（実際に試した回数）。
run_discover() {
  local errfile
  errfile=$(mktemp)
  trap 'rm -f "$errfile"' RETURN
  DISCOVER_TRIES=0
  while :; do
    DISCOVER_TRIES=$((DISCOVER_TRIES + 1))
    scan_out=$("$DISCOVER" 2>"$errfile" 9>&-)
    scan_rc=$?
    if [ "$scan_rc" -ne 3 ]; then
      break
    fi
    if [ "$DISCOVER_TRIES" -ge "$SCAN_RETRY_MAX" ]; then
      break
    fi
    sleep "$SCAN_RETRY_WAIT_SEC"
  done
  DISCOVER_ERR=$(cat "$errfile" 2>/dev/null)
  return "$scan_rc"
}

# 手順0: 手元の adb サーバー自体の健康診断。timeout 10 adb devices が時間切れ(exit 124)
# または異常終了したら、手元のサーバーが固まっている（端末側は無関係）とみなして
# kill-server→2秒待ち→start-server で立て直す。立て直した後は手順1から通常どおり続ける
# （この行は滅多に起きないため、ログを汚さない例外として許可されている）。
adbq 10 devices >/dev/null 2>&1
health_rc=$?
if [ "$health_rc" -ne 0 ]; then
  detail="after=exit=$health_rc"
  [ "$health_rc" -eq 124 ] && detail="after=hang"
  adbq 20 kill-server >/dev/null 2>&1
  sleep 2
  adbq 20 start-server >/dev/null 2>&1
  # start-server が無いバージョンでも、次の adb devices が自動でサーバーを起動する。
  adbq 10 devices >/dev/null 2>&1
  log adb_server_restarted "$detail"
fi

# 手順1: 保存済みの接続先へ最短経路で繋ぎ直す。
if [ -s "$ENDPOINT" ]; then
  ep=$(cat "$ENDPOINT")
  adbq 15 connect "$ep" >/dev/null 2>&1
  ep_state=$(state_of "$ep")
  if [ "$ep_state" = "device" ]; then
    log already_connected "$ep"
    exit 0
  fi
  if [ -n "$ep_state" ]; then
    # device にならない古い行（実測 offline）を残したまま走査すると、同じ端末が2行に
    # 見える「more than one device」の罠を作る（2026-11-27に実害あり）。走査前に外す。
    adbq 10 disconnect "$ep" >/dev/null 2>&1
  fi
fi

# 手順2: 保存先がだめなら走査し直す（exit3のときは run_discover 内部で再試行済み）。
run_discover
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
  # 3回試しても device にならない場合だけ「人の手が必要」と判定する。
  log pairing_expired "adb-discover.sh exit=3 $DISCOVER_ERR retried=$((DISCOVER_TRIES - 1))"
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
adbq 10 devices >/dev/null 2>&1
if [ $? -ne 0 ]; then
  log adb_server_unhealthy "合図を置く前の最終確認で adb devices が異常終了（手元のサーバー不健康の疑い）"
  exit 13
fi

# 手順3: 待ち受けゼロ(exit 2)のときだけ合図ファイルを置く。ここに来る時点でADBは死んでいる
# ことが走査で確認済みなので、cycle で生きている接続を切る心配は無い。
# 既に合図ファイルがある（前回の実行が置いたまま）場合は置き直さず、そのまま待ちに入る
# （置き直しても消費のタイミングは変わらず、ログだけが紛らわしくなるため）。
started_at=$(date +%s)
if [ -e "$SIGNAL" ]; then
  reused=1
else
  reused=0
  : > "$SIGNAL" 2>/dev/null
  if [ ! -e "$SIGNAL" ]; then
    # ここで exit 10 になるのは「書き込み経路そのものが壊れている」ときだけ。
    # アプリが止まっているかどうかとは無関係（そちらは signal_pending/exit 14 で扱う）。
    log signal_not_consumed "合図ファイルを置けない($SIGNAL)"
    exit 10
  fi
fi

elapsed=0
consumed=0
while [ "$elapsed" -lt "$SIGNAL_WAIT_SEC" ]; do
  sleep "$SIGNAL_POLL_SEC"
  elapsed=$((elapsed + SIGNAL_POLL_SEC))
  if [ ! -e "$SIGNAL" ]; then
    consumed=1
    break
  fi
done

if [ "$consumed" -ne 1 ]; then
  # 時間切れでも合図ファイルは消さずに残す。消してしまうと「次に scheduleAt が走った
  # 時点でアプリが消費して開け直す」という復旧の芽を自分で潰すことになる（2026-11-29
  # 実機: 補完周期中で scheduleAt が呼ばれる前に180秒の旧既定値で待ち切れ、rm していた）。
  log signal_pending "waited=${elapsed}s 合図は置いたまま（次の実行予約で消費される見込み） reused=$reused"
  exit 14
fi

# 合図の消費(ファイル削除)とcycle本体(0→約2秒待ち→1)は同じ処理の中で順に起きるため、
# 消えた直後に走査すると間に合わないことがある。5秒待ってから再走査する
# （ここも exit3 のときは run_discover 内部で再試行する＝同じ「1サンプルで断定しない」考え方）。
sleep 5
run_discover
scan_rc=$?
waited=$(( $(date +%s) - started_at ))

if [ "$scan_rc" -eq 0 ]; then
  log recovered_by_signal "$scan_out waited=${waited}s reused=$reused"
  exit 0
fi
if [ "$scan_rc" -eq 3 ]; then
  log pairing_expired "adb-discover.sh exit=3 after cycle, $DISCOVER_ERR retried=$((DISCOVER_TRIES - 1)) waited=${waited}s"
  exit 12
fi
if [ "$scan_rc" -eq 1 ]; then
  log scan_failed "adb-discover.sh exit=1 after cycle, waited=${waited}s"
  exit 1
fi

log no_listener_after_cycle "adb-discover.sh exit=$scan_rc waited=${waited}s"
exit 11
