# 独立審査の記録（Opus・2026-12-27）

対象: `release/drop-inbox-profile-modal`（起点 `03a424478`）。判定 **REQUEST_CHANGES** → 下記のとおり対応。

審査側が機械で測った事実（こちらでも再現済み）:

- `npx tsc --noEmit` 0件 / 受信箱の単体テスト 22ファイル・159テスト緑
- 変異試験: `useBodyScrollLock(showKartePanel)` を `useBodyScrollLock(false)` に変えると、残した1本が赤（1 failed）。
  戻すと緑＝守り手が本物であることを確認

| # | 指摘 | 受理・不受理 | 直し |
|---|---|---|---|
| 1 | 辞書キー2件（`leads.competitorDone` / `leads.competitorNotDone`）が消し残り。「41キーはすべて共用」という recon の根拠が事実と違う（実際は39件が共用・2件は専用） | **受理** | ja と en から2件ずつ削除（キー数は一致したまま 6276）。recon §5 と design §3 を「39件は共用で残す・2件は専用なので消す」に訂正し、復活時は辞書も戻す旨を §2-6 に明記 |
| 2 | `.right-panel-divider`（`frontend/src/pages/inbox/InboxPage.css:1367`）がモーダル専用のまま残っている。CSS の未使用クラスは型検査も lint も見ない | **受理** | 1行削除。他の `.right-panel-*` は `frontend/src/pages/inbox/InboxKartePanel.tsx` が使い続けるので残す（審査側の確認と一致） |
| 3 | 未使用トークン監査が1→2件に増える（`--modal-profile-min-w`） | **受理** | `frontend/src/tokens.css` から1行削除。削除後に `node frontend/scripts/check-unused-tokens.js` を流し、**1件（元からの `--col-width-url` のみ）に戻った**ことを実測 |
| 4 | design.md の引用範囲が2か所で終端1行足りない（`InboxPage.tsx:391-406` → `:391-407`、`InboxPage.css:1582-1600` → `:1582-1601`） | **受理** | 範囲を訂正（実装は閉じ括弧込みで正しく消していたので実害はゼロ） |

審査が「正しい」と確認し、こちらも現物で再確認した点:

- **到達不能性は証明された**。`setShowProfileModal(true)` は製品コードに0件。さらに旗を受け取れるのは
  `useInboxState()` を呼ぶ唯一の製品コード `frontend/src/pages/inbox/InboxPage.tsx` だけで、その用途は `onClose`（false）のみ。
  URL から読むのは `lead_id` と `page_id` だけ（`frontend/src/pages/inbox/useInboxState.ts:233,262`）＝
  URL 経由で開く道も無い。`frontend/tests-e2e/` からの参照も0件。**機能の削除には当たらない**
- **消しすぎは無い**。カルテパネルとは状態が完全に別（`karteTab` と `profileModalTab`）。
  共用の `.right-panel-tab` / `.right-panel-tabs` / `.right-panel-tab-content` は
  `frontend/src/pages/inbox/InboxKartePanel.tsx` が使い続ける。`--modal-profile-max-w` も使用中
- **守り手は減っていない**。復元した呼び出しは PR #6003 以前（`245c264cd`）の位置・コメントと同一。
  前便が足した `leadDetail !== null` の条件は「描画側が `showProfileModal && leadDetail` だった」ための
  ものであり、カルテパネルは常にマウントされる（`frontend/src/pages/inbox/InboxPage.tsx:260` で無条件に描画し、
  `frontend/src/pages/inbox/InboxKartePanel.tsx:136-138` がクラスの付け外しで見せる）ので同じ事故は起きない
- **ADR-122 と矛盾しない**。狙いは手書きモーダルに足りない a11y を標準部品で与えることであり、
  開けない画面を寄せても守る相手がいない。消して対象を31→30件に減らすのは趣旨に沿う
- **戻せる**。削除は単一コミットにまとまっており、`git show 03a424478:frontend/src/pages/inbox/InboxProfileModal.tsx`
  で全文が戻せる
