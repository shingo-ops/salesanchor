#!/bin/bash
# adb-recover.sh のロック周りの自己試験（2026-11-30 の事故の再発防止）。
#
# 使い方: bash adb-recover-selftest.sh   （実機の proot 内で。所要1分弱）
#   TARGET=/path/to/adb-recover.sh を渡せば任意の版を試験できる（既定は実機の配布先）。
#
# 何を確かめるか:
#   A 死んだロック（adbサーバーが fd を相続して握ったまま）→ lock_stuck を記録して続行する
#   B 普通に実行 → 実行後にロックが空（＝fd が adb サーバーに漏れていない）
#   C 別の adb-recover.sh が実行中 → 何も記録せず静かに exit 0
#
# 注意: 試験Aと試験Bは adb kill-server を使う（手元のサーバーだけを落とす。端末側は無関係）。
# 見張り番が同時に動くと試験Cが揺れるので、結果が不安定なときは見張り番を止めてから回す。
set -u
export PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin

TARGET=${TARGET:-/root/line-auto-export/adb-recover.sh}
DIR=$(cd "$(dirname "$TARGET")" && pwd)
LOCK="$DIR/.adb-recover.lock"
LOG="$DIR/adb-recover.log"
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT
fails=0

lines() { wc -l < "$LOG"; }
since() { tail -n +$(( $1 + 1 )) "$LOG"; }
lock_free() { timeout 5 flock -n "$LOCK" -c true >/dev/null 2>&1; }
ok()   { printf '  合格: %s\n' "$1"; }
ng()   { printf '  不合格: %s\n' "$1"; fails=$((fails + 1)); }

echo "試験対象: $TARGET"

# --- 試験A: 死んだロックを作る（旧版と同じやり方＝fd 9 を相続させて adb サーバーを起こす）
echo "試験A: 死んだロックが残っていても記録して続行するか"
( exec 9>"$LOCK"; flock -n 9 || exit 1
  timeout 20 adb kill-server >/dev/null 2>&1
  timeout 15 adb devices >/dev/null 2>&1 )
if lock_free; then
  ng "下準備できず（死んだロックが作れなかった）"
else
  before=$(lines)
  timeout 300 bash "$TARGET" >/dev/null 2>&1
  out=$(since "$before")
  if printf '%s' "$out" | grep -q lock_stuck; then ok "lock_stuck を記録した"; else ng "lock_stuck が無い: ${out:-（ログ0行）}"; fi
  if [ "$(printf '%s\n' "$out" | grep -c .)" -ge 2 ]; then ok "続行して結果も記録した"; else ng "続行していない（結果行が無い）"; fi
fi

# --- 試験B: 漏れがないか
echo "試験B: 実行後にロックが空か（fd が adb サーバーに漏れていないか）"
timeout 20 adb kill-server >/dev/null 2>&1
if ! lock_free; then
  ng "下準備できず（kill-server 後もロックが空かない）"
else
  timeout 300 bash "$TARGET" >/dev/null 2>&1
  if lock_free; then ok "実行後もロックは空"; else ng "実行後もロックが握られている（漏れている）"; fi
fi

# --- 試験C: 正当な競合は静かに抜ける
echo "試験C: 別の adb-recover.sh が実行中なら静かに抜けるか"
mkdir -p "$TMP/fake"
cat > "$TMP/fake/adb-recover.sh" <<INNER
#!/bin/bash
exec 9>"$LOCK"
flock -n 9 || exit 9
sleep 25
INNER
setsid nohup bash "$TMP/fake/adb-recover.sh" >/dev/null 2>&1 &
sleep 2
if lock_free; then
  ng "下準備できず（偽の実行中プロセスがロックを取れなかった）"
else
  before=$(lines)
  timeout 60 bash "$TARGET" >/dev/null 2>&1; rc=$?
  added=$(( $(lines) - before ))
  if [ "$rc" -eq 0 ] && [ "$added" -eq 0 ]; then ok "exit 0 で追記0行"; else ng "exit=$rc 追記=${added}行（0/0 であるべき）"; fi
fi
for p in $(pgrep -f "$TMP/fake/adb-recover.sh"); do kill "$p" 2>/dev/null; done
for p in $(pgrep -x sleep); do
  [ "$(tr '\0' ' ' < "/proc/$p/cmdline" 2>/dev/null)" = "sleep 25 " ] && kill "$p" 2>/dev/null
done

echo
if [ "$fails" -eq 0 ]; then echo "すべて合格"; else echo "不合格 ${fails}件"; fi
exit "$fails"
