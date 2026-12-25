branch: release/modal-drawer-scroll-lock

| ブランチ名 | 担当機能エリア | 開始日時 | 状態 | PR# | main | 備考 |
|-----------|--------------|---------|------|-----|------|------|
| release/modal-drawer-scroll-lock | Modal・Drawer・スマホの「もっと」シートを開いている間、背面（ページ全体）のスクロールを止める | 2026-12-24 01:00 | IN_PROGRESS | | | B-1区分。前便 PR #5969（Sheet 金型）の docs/handoff/inbox-mobile-filter-ui/design.md §5 に残した宿題。共通フック useBodyScrollLock を金型から呼ぶだけで呼び出し側 90 ファイルの変更は 0。Modal は暗幕がダイアログの親なので touch-action を書くと中身がスクロールできなくなる（書かない）。独立審査で前便の副作用も判明＝暗幕の touch-action: none が2本指の拡大まで禁止していたため pinch-zoom へ是正。金型を通らない全画面ダイアログ4つ（受信箱3・送信翻訳1）は次便 |
