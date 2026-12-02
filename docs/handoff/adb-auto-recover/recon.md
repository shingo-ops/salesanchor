# recon: ADB自動復旧（無線デバッグの復旧とその見張り番）

調査日: 2026-11-29 / 2026-11-30（実機・端末 SC-51G）

## 何を調べたか

端末の無線デバッグ（ADB）が切れると、手元から端末を触る経路が全部死ぬ。人の手を借りずに
戻せるか、戻せているかを実機で確かめた。

## 既にあったもの

- 端末アプリ側の保守口（ADR-1092、PR #5803 / #5811 でマージ済み）。合図ファイルを置くと
  アプリが無線デバッグを開け直す。コードは tools/line-auto-export-app 配下。
- 手元の走査 tools/line-auto-export/adb-discover.sh（ポート 30000-55000 を順に試す）。
- 端末側の書き出し本体は `tools/termux-line-import/client.py`。ADB とは独立に動く
  （アプリ単独運転）ため、ADB の死は取り込みを止めない＝保守経路だけの問題。

## 実機で分かったこと（一次情報）

1. 合図経路は効く。2026-11-30 00:16 の通し試験で `recovered_by_signal waited=1669s`。
   合図はアプリの実行予約（scheduleAt）の中でしか見られないため、待ちは最大 30〜60 分。
2. 走査は自己接続で嘘の候補を出すことがあり、1サンプルで「ペア設定失効」と断定すると
   誤診する（23:43:43 に exit3 で誤診 → 同手順を 23:48:10 に流したら普通に復旧）。
3. `adb install -r` の直後に手元の adb サーバーだけが固まることがある（端末は無事）。
   直し方は kill-server → connect。
4. **自動復旧が黙って止まる経路があった**（2026-11-30 の事故。設計docの §1 に詳細）。
   15:27 を最後にログが増えず、その間ADBは落ちたまま。見張り番は生きて呼んでいた。
5. 端末はよく眠る。起動以来の合計サスペンドは 8,201 秒（稼働 29.8 時間中 2.28 時間）。
   眠っている間 sleep は進まないので、「30分おき」は実時間ではもっと伸びる。
   測り方: python3 で CLOCK_BOOTTIME と CLOCK_MONOTONIC の差を見る。

## 触った場所

- tools/line-auto-export/adb-recover.sh（単発の復旧）
- tools/line-auto-export/adb-recover-loop.sh（30分おきの見張り番）
- tools/line-auto-export/adb-discover.sh（走査・自己接続の除外）
- tools/line-auto-export/hook-session-start.sh（セッション開始で見張り番を立てる）
- tools/line-auto-export/termux-boot/10-adb-recover（端末起動で立てる）
- tools/line-auto-export/README-adb-recover.md（手順と限界）

## まだ分かっていないこと

- 端末起動時の段（Termux:Boot）が本当に働くかは次の再起動まで証明できない。
- 手元の adb サーバーが固まる経路（`adb_server_restarted`）は人工再現できていない。
