#!/bin/bash
# ワイヤレスデバッグの接続先を探して再接続する。
# Wi-Fi が切れて復帰すると Android はワイヤレスデバッグを新しいポートで起動し直すため、
# 保存済みの接続先では復帰できない（2026-09-23: 40359 -> 44861 に変わり約6時間停止した）。
# mDNS（adb mdns services）は同端末で何も返さず、getprop は proot から権限が無いため、
# ローカルのポート走査で探す（実測: 30000-55000 の走査で約64秒・候補2個）。
# 候補の検証に `adb shell` を使うと offline 相手で数分待たされるため、devices の状態で判定する。
set -u
export PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
DIR=/root/line-auto-export
FROM=${SCAN_FROM:-30000}
TO=${SCAN_TO:-55000}

candidates=$(timeout 180 python3 - "$FROM" "$TO" <<'PY'
import socket,sys
from concurrent.futures import ThreadPoolExecutor
lo,hi=int(sys.argv[1]),int(sys.argv[2])
def probe(p):
    s=socket.socket(); s.settimeout(0.15)
    try:
        s.connect(('127.0.0.1',p))
        # 自己接続の除外（2026-11-29実機確認）: source port が偶然 p と同じ番号を引くと、
        # p に待ち受けが無くても自分自身への connect が成功してしまう。走査ごとに毎回
        # 違う1ポートが誤検出として出るのはこれが原因。getsockname()のポート番号が p と
        # 同じならそれは自己接続であり、本物の待ち受けではないので候補から外す。
        if s.getsockname()[1] == p:
            return None
        return p
    except Exception: return None
    finally: s.close()
with ThreadPoolExecutor(max_workers=600) as ex:
    print('\n'.join(str(r) for r in ex.map(probe,range(lo,hi+1)) if r))
PY
)
scan_rc=$?
# 走査自体が失敗/タイムアウトした場合（python3が無い、timeout 180 で打ち切られた等）。
[ "$scan_rc" -ne 0 ] && exit 1
# 走査範囲に待ち受けポートが1つも無い＝ワイヤレスデバッグOFF、またはWi-Fi未接続。
# または adb_wifi_enabled が1のまま adbd が死んだ状態（2026-11-27実機確認、cycleで復旧）。
[ -z "$candidates" ] && exit 2

for p in $candidates; do
  timeout 15 adb connect "127.0.0.1:$p" >/dev/null 2>&1
  state=$(timeout 10 adb devices 2>/dev/null | awk -v d="127.0.0.1:$p" '$1==d{print $2}')
  if [ "$state" = "device" ]; then
    echo "127.0.0.1:$p" > "$DIR/endpoint"
    echo "127.0.0.1:$p"
    exit 0
  fi
  timeout 10 adb disconnect "127.0.0.1:$p" >/dev/null 2>&1
done
# 待ち受けポートは見つかったが、どれも device にならない＝ペア設定失効の疑い。
# 標準出力は汚さず、候補ポートは標準エラーに出す。
echo "candidates:" $candidates >&2
exit 3
