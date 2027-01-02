/**
 * 便2（docs/handoff/mobile-slide-transition/design.md）の受け入れ基準 B8 の守り手。
 *
 * 「動きを減らす」設定にしている利用者には横スライドを出さない、という約束を機械で固定する。
 * ブラウザでの実動作は画面検査（CI の vl-mobile-390）でしか確かめられないが、
 * 「指定そのものを消してしまった」退行はここで止める。
 *
 * 既存の `frontend/src/hooks/useFocusTrap.test.tsx` の C11 と同じ「CSS の本文を読んで数える」型。
 */
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

const CSS_PATH = join(__dirname, "InboxPage.css");

/** `@media (...) {` の開き括弧から対応する閉じ括弧までを切り出す（入れ子に耐える） */
function blockAfter(text: string, startIndex: number): string {
  const open = text.indexOf("{", startIndex);
  if (open === -1) return "";
  let depth = 0;
  for (let i = open; i < text.length; i += 1) {
    if (text[i] === "{") depth += 1;
    else if (text[i] === "}") {
      depth -= 1;
      if (depth === 0) return text.slice(open + 1, i);
    }
  }
  return "";
}

describe("inbox mobile slide: prefers-reduced-motion and the visible-side delay (B8)", () => {
  const css = readFileSync(CSS_PATH, "utf8");

  it("mobile width block contains a prefers-reduced-motion rule", () => {
    const mobileAt = css.indexOf("@media (max-width: 767px)");
    expect(mobileAt).toBeGreaterThan(-1);
    const mobile = blockAfter(css, mobileAt);
    expect(mobile).toContain("@media (prefers-reduced-motion: reduce)");
  });

  it("the reduced-motion rule turns the slide off for both panels", () => {
    const mobileAt = css.indexOf("@media (max-width: 767px)");
    const mobile = blockAfter(css, mobileAt);
    const reducedAt = mobile.indexOf("@media (prefers-reduced-motion: reduce)");
    expect(reducedAt).toBeGreaterThan(-1);
    const reduced = blockAfter(mobile, reducedAt);
    // 一覧・会話の両方が対象で、transition が無効になっていること
    expect(reduced).toContain(".inbox-left-panel");
    expect(reduced).toContain(".inbox-center");
    expect(reduced.replace(/\s+/g, " ")).toContain("transition: none");
  });

  it("the shown side cancels the visibility delay (otherwise the slide is invisible)", () => {
    // 独立審査の指摘 止1: transition-delay は両方向に効くため、見える側で 0 に戻さないと
    // 入ってくるパネルが滑っている間ずっと隠れたままになり、滑りが見えない。
    const mobileAt = css.indexOf("@media (max-width: 767px)");
    const mobile = blockAfter(css, mobileAt).replace(/\s+/g, " ");
    // 両方の向きを固定する。片方（会話を開く向き）だけ消しても緑のままだと、
    // 利用者が一番見る向きが守られない（再審査の申し送り）。
    // 「その規則の中に transition-delay: 0s がある」ことを1つの条件として見る。
    const rule = mobile.match(
      /\.inbox-wrapper:not\(\.thread-open\) \.inbox-left-panel, \.inbox-wrapper\.thread-open \.inbox-center \{([^}]*)\}/,
    );
    expect(rule).not.toBeNull();
    expect(rule![1]).toContain("transition-delay: 0s");
  });
});
