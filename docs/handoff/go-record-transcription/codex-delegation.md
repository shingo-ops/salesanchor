# GO 発行の Codex 設計担当への委任（ADR-1003 追記 2026-12-29）

**この文書は何か（専門用語なしの1行）**: PO が、Claude Opus と同じ GO の権限を Codex の設計担当にも渡した記録。開始・範囲・例外・解除・記録の形をここにまとめる。

---

## 状態

**有効**（2026-12-29 開始。この仕組みの PR が合流し、Mac で `bash tools/codex-cli/install.sh` と信頼の手順が済んだ時から実際に使える）

## 開始（PO 発言の原文）

- 2026-12-29「codexにもcodex単体で同じ用に役割分担させて開発を指せる仕組みを作りたい、設計者はopusと同じ用に動いて良い許可を与える」
- 2026-12-29「cxsaのコマンドでcodex単体で開発ができる状態にしてほしい、ccopusgoと同じ仕組みをcodex単独で再現させる」

対象 ADR: [ADR-1003](../../adr/ADR-1003-go-delegation-to-opus.md) の「追記（2026-12-29）Codex 設計担当への同じ委任」
設計: `docs/handoff/codex-solo-dev/design.md` §5

## 誰が

`cxsa` で起動した Codex の役割 `lead`（設計担当）だけ。作る係（`generator`）と審査役（`reviewer`）は GO を出さない。

## 範囲

`opus-delegation.md` の「範囲」と「範囲の追加（2026-10-15：設計どおりの計画）」と同じ。ただし審査役の APPROVE は、Codex の `reviewer` の係が返し、見張り（`role_gate.py`）が記録した物に限る。

## 例外（PO 本人の GO が必要）

- ADR-1003「例外」の7種と、CLAUDE.md「不可逆操作は必ず PO 確認」の全部。
- 本番サーバー上の作業（ADR-1003 追記 2026-11-02）は与えない。無制限鍵を Codex に渡さない。
- `shingo-ops` 名義の Approve（`opus-delegation.md`「Approve の委任」）は与えない。

## 記録の形式

PR 本文の `### GO記録` に次を書く。

- GO発行者: POの委任に基づくCodex設計担当発行
- 日時（日本時間）
- PR 番号と合流した HEAD の sha
- 変更の要約（設計書のパスと項目）
- 審査の根拠: 審査役の判定の1行の写し
- CI の結果
- バックアップ確認

PO の GO 原文は作らない。

## 解除

- PO の「委譲停止」で Opus と Codex の両方が止まる。
- PO の「Codex 委譲停止」で Codex だけが止まる。
- 止めたら、この文書の「状態」を **停止**（日付と原文）に書き換える。
