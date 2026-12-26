branch: release/inbox-dialog-scroll-lock

| ブランチ名 | 担当機能エリア | 開始日時 | 状態 | PR# | main | 備考 |
|-----------|--------------|---------|------|-----|------|------|
| release/inbox-dialog-scroll-lock | 受信箱の全画面ダイアログ4つ（連絡先カルテ・送信下訳プレビュー・送信ガード確認・画像ライトボックス）を開いている間、背面（ページ全体）のスクロールを止める | 2026-12-26 12:41 | IN_PROGRESS | | | B-1区分。前便 PR #5970 の docs/handoff/modal-drawer-scroll-lock/design.md §5 G2。直すのは実質2行＝共通フック useBodyScrollLock を開閉状態で呼ぶだけ（正本は増やさない）。暗幕がダイアログの親なので touch-action は書かない（書くと中身をスクロールできなくなる）。二の矢として実際にスクロールする箱3つに overscroll-behavior: contain。金型への寄せ替えは見た目の作り直しを伴うため別便 G5、残る暗幕7か所は画面がばらばらなので別便 G6 |
