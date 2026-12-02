#!/bin/bash
# ADB（無線デバッグ）の自動復旧を30分おきに回す見張り番。PO決定 2026-11-29。
#
# 使い方: nohup bash /root/line-auto-export/adb-recover-loop.sh >/dev/null 2>&1 &
#   二重起動は flock で防ぐので、何度叩いても見張り番は1本だけになる。
#   止めるとき: pkill -f adb-recover-loop.sh
#
# なぜ30分なのか: 生きている間の点検は endpoint への再接続だけ（実測0.24秒・走査なし）で
# ほぼ無料。落ちていたときだけ合図ファイルを置いて端末に開け直させる（実測47秒で復旧）。
# 最悪の空白は「落ちた直後〜次の点検」＝32分で収まる。
#
# 弱点（分かっている）: この見張り番は Termux / proot の中で動くので、Termux が落ちると
# 一緒に消える（LINE のプロセスが死ぬと Termux も連れて死ぬ経路が実測されている）。
# 端末の再起動でも消える。再開は上の nohup を叩き直す。
set -u
export PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
DIR=/root/line-auto-export
INTERVAL=${RECOVER_INTERVAL_SEC:-1800}

exec 9>"$DIR/.adb-recover-loop.lock"
flock -n 9 || exit 0

# 子プロセスには見張り番のロック用 fd 9 を渡さない。渡すと、その子が起こした常駐プロセス
# （adb サーバー）が fd を相続したまま生き続け、ロックが永久に残る＝次回以降この見張り番が
# 「もう1本立っている」と誤認して立ち上がれなくなる（同じ罠を adb-recover.sh 側で実測した。
# 2026-11-30: 5時間28分ADBが落ちたまま気づけなかった）。
while true; do
  bash "$DIR/adb-recover.sh" >/dev/null 2>&1 9>&-
  sleep "$INTERVAL" 9>&-
done
