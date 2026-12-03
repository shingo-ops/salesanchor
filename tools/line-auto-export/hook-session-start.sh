#!/bin/bash
# Claude Code の SessionStart フックから呼ばれる。見張り番が立っていなければ立てる。
# 二重起動は見張り番側の flock が防ぐので、ここでは何も確認せず毎回呼んで良い。
# 公式の作法どおり、出力を捨てて即座に戻る（セッション開始を待たせない）。
setsid nohup bash /root/line-auto-export/adb-recover-loop.sh >/dev/null 2>&1 &
exit 0
