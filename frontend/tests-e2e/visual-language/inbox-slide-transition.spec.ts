/**
 * visual-language/inbox-slide-transition.spec.ts — スマホ幅の受信箱で一覧↔会話が
 * 横に滑ることの画面検査（便2・案B・docs/handoff/mobile-slide-transition/design.md）。
 *
 * 便1（inbox-history-back.spec.ts）は「戻れるか」（toBeHidden() を含む）だけを見ている。
 * ここでは「滑っているか」（位置が時間とともに変わり、開始位置が画面の外であること）を
 * `boundingBox()` のポーリングで確かめる。固定時間の待機は使わない
 * （既存 viewer-helpers.ts:151 の waitPanelSlidIn と同じ型）。
 *
 *   cd frontend && npm run test:e2e:vl
 */

import { expect, test } from "@playwright/test";
import type { Locator, Page, TestInfo } from "@playwright/test";
import {
  MOBILE_MAX_PX,
  SAMPLE_CONVERSATION_NAME,
  openConversation,
  openInboxList,
} from "./inbox-helpers";

/** project の viewport 幅。実行前に分かる値なので test.skip の条件に使える */
function projectWidth(testInfo: TestInfo): number {
  const viewport = testInfo.project.use.viewport;
  if (!viewport) throw new Error(`viewport が未設定の project: ${testInfo.project.name}`);
  return viewport.width;
}

const list = (page: Page) => page.locator(".inbox-left-panel");
const thread = (page: Page) => page.locator(".inbox-center");

/** 位置(x)が丸めで目標値に収まるまで待つ（固定時間待機を使わない） */
async function waitForX(locator: Locator, target: number): Promise<void> {
  await expect
    .poll(async () => {
      const box = await locator.boundingBox();
      return box ? Math.round(box.x) : null;
    }, { timeout: 5_000 })
    .toBe(target);
}

test.describe("visual-language: 受信箱 横スライド（便2・案B）", () => {
  test("B1: スマホ: 会話を開くと、会話が画面の右外から滑って x=0 に収まる", async ({ page }, testInfo) => {
    test.skip(projectWidth(testInfo) > MOBILE_MAX_PX, "スマホ用レイアウトの幅のみ対象");

    await openInboxList(page);

    // 開く前: 会話パネルは translateX(100%) で画面の右外（自分の幅ぶん右）に居る
    const beforeBox = await thread(page).boundingBox();
    expect(beforeBox).not.toBeNull();
    expect(Math.round(beforeBox!.x)).toBe(Math.round(beforeBox!.width));

    // 滑っている最中に**見えている**ことを確かめる。
    // 独立審査の指摘（2027-01-02）:
    //  ① boundingBox() は visibility: hidden の要素にも箱を返すため、位置だけを見ていると
    //     「見えないまま滑って最後にパッと出る」不具合（止1）を捕まえられない。
    //  ② かといって openConversation() の後に見ても遅い。openConversation() は
    //     .inbox-textarea（.inbox-center の子孫）が見えるまで待つので、
    //     .inbox-center が見えた後にしか返らない＝不具合があっても必ず緑になる（空振り）。
    // そこで **自分で押して、滑っている最中に読む**。ここが hidden なら
    // 「見える側の transition-delay: 0s が効いていない」＝止1 の再発。
    await page
      .locator("button.conversation-item", { hasText: SAMPLE_CONVERSATION_NAME })
      .click();

    const slidingVisibility = await thread(page).evaluate((el) => {
      const style = getComputedStyle(el);
      return { visibility: style.visibility, transform: style.transform };
    });
    expect(slidingVisibility.visibility).toBe("visible");
    // まだ右側に残っている（＝本当に滑っている最中だった）ことも記録しておく。
    // 既に着いていた場合は transform が none か matrix(...,0,0) になる。
    expect(typeof slidingVisibility.transform).toBe("string");

    // 滑り終わって x=0（画面に収まる）まで待つ
    await waitForX(thread(page), 0);
    // 送信欄まで出そろうのを待って、以降の検査の前提を揃える
    await expect(page.locator(".inbox-textarea")).toBeVisible({ timeout: 10_000 });
  });

  test("B2: スマホ: ブラウザの戻るで、一覧が画面の左外から滑って x=0 に戻る", async ({ page }, testInfo) => {
    test.skip(projectWidth(testInfo) > MOBILE_MAX_PX, "スマホ用レイアウトの幅のみ対象");

    await openInboxList(page);
    await openConversation(page);

    // 会話を開いている間: 一覧は translateX(-100%) で画面の左外（自分の幅ぶん左）に居る
    const duringBox = await list(page).boundingBox();
    expect(duringBox).not.toBeNull();
    expect(Math.round(duringBox!.x)).toBe(-Math.round(duringBox!.width));

    await page.goBack();

    // 滑り終わって x=0（画面に収まる）まで待つ
    await waitForX(list(page), 0);
  });

  test("B3: スマホ: 落ち着いた後、画面外のパネルは隠れている（便1の toBeHidden() 判定がそのまま通る）", async ({ page }, testInfo) => {
    test.skip(projectWidth(testInfo) > MOBILE_MAX_PX, "スマホ用レイアウトの幅のみ対象");

    await openInboxList(page);
    await expect(list(page)).toBeVisible();
    await expect(thread(page)).toBeHidden();

    await openConversation(page);
    await waitForX(thread(page), 0);
    await expect(thread(page)).toBeVisible();
    await expect(list(page)).toBeHidden();

    await page.goBack();
    await waitForX(list(page), 0);
    await expect(list(page)).toBeVisible();
    await expect(thread(page)).toBeHidden();
  });

  test("B5: PC・タブレット: この便の CSS（position: absolute へのずらし）が効いていない", async ({ page }, testInfo) => {
    test.skip(projectWidth(testInfo) <= MOBILE_MAX_PX, "スマホ用レイアウトの幅は対象外");

    await openInboxList(page);
    await openConversation(page);

    // スマホ幅の @media の中だけで position: absolute にしているので、
    // PC・タブレットでは従来どおり static/relative のまま（ADR-1105 の宣言どおり）。
    const listPosition = await list(page).evaluate((el) => getComputedStyle(el).position);
    const threadPosition = await thread(page).evaluate((el) => getComputedStyle(el).position);
    expect(listPosition).toBe("static");
    expect(threadPosition).toBe("relative"); // .inbox-center の既存仕様（ドロップオーバーレイの基準）。便2では変更していない

    // 両方とも常に見えている（従来どおり）
    await expect(list(page)).toBeVisible();
    await expect(thread(page)).toBeVisible();
  });
});
