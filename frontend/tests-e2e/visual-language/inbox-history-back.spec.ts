/**
 * visual-language/inbox-history-back.spec.ts — 受信箱をブラウザ／OS の「戻る」
 * （`page.goBack()`）で一覧に戻れることの画面検査（便1・案A）。
 *
 * なぜ別ファイルにするか: inbox-single-column.spec.ts は画面内の「←」ボタンを
 * クリックする経路（backToList）だけを確かめている。Chromium の
 * History Manipulation Intervention は「ブラウザの戻る／OS の戻るジェスチャー」
 * にだけ効き、アプリ内操作（`history.back()` 呼び出しを含む）には効かない
 * （Chromium 公式 docs/history_manipulation_intervention.md）。
 * ボタンのクリックだけを確かめる検査では、本物の戻る操作でしか起きない退行
 * （例: 履歴が2つ積まれていて1回の戻るでは閉じない）を見逃すため、
 * ここでは `page.goBack()`（ブラウザの戻る）を使って別に確かめる
 * （コーディネーター指示 2027-01-02）。
 *
 *   cd frontend && npm run test:e2e:vl
 */

import { expect, test } from "@playwright/test";
import type { Page, TestInfo } from "@playwright/test";
import {
  MOBILE_MAX_PX,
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
const backButton = (page: Page) => page.locator(".inbox-back-to-list");
/** スマホの下部タブバー（ADR-140）。会話を開いている間は隠れる */
const tabbar = (page: Page) => page.locator(".mobile-tabbar");

test.describe("visual-language: 受信箱 ブラウザ/OSの戻る（便1・案A）", () => {
  test("スマホ: 一覧 → 会話を開く → ブラウザの戻る(page.goBack) → 一覧が見えている", async ({ page }, testInfo) => {
    test.skip(projectWidth(testInfo) > MOBILE_MAX_PX, "スマホ用レイアウトの幅のみ対象");

    // 1. 一覧だけの状態で開く
    await openInboxList(page);
    await expect(list(page)).toBeVisible();
    await expect(thread(page)).toBeHidden();

    // 下部タブバーは一覧のときだけ出る（ADR-140）
    await expect(tabbar(page)).toBeVisible();

    // 2. 会話を選ぶと会話だけ（一覧の上に1枚重なる＝履歴が1つ積まれている想定）
    await openConversation(page);
    await expect(thread(page)).toBeVisible();
    await expect(list(page)).toBeHidden();
    await expect(backButton(page)).toBeVisible();
    // 会話を開いている間はタブバーが隠れる（ADR-140・2026-11-02 PO 指示）
    await expect(tabbar(page)).toBeHidden();

    // 3. 画面内の「←」ではなく、ブラウザの戻る（OS の戻るジェスチャー相当）で戻る
    await page.goBack();

    await expect(list(page)).toBeVisible({ timeout: 10_000 });
    await expect(thread(page)).toBeHidden();
    await expect(backButton(page)).toHaveCount(0);
    // 受け入れ基準 A8: 払って戻ると下部タブバーが元どおり出る
    await expect(tabbar(page)).toBeVisible();
    // #4165 の退行（URL に lead_id が残ったまま戻った結果、会話に戻ってしまう）の再発防止
    expect(new URL(page.url()).searchParams.get("lead_id")).toBeNull();

    // 4. 戻った後にもう一度会話を開ける（一度きりしか効かない状態を弾く）
    await openConversation(page);
    await expect(thread(page)).toBeVisible();
    await expect(list(page)).toBeHidden();
  });

  test("スマホ: 戻った直後にもう一度ブラウザの戻るを押すとアプリの外へ出る（履歴を1つしか積んでいない証拠）", async ({ page }, testInfo) => {
    test.skip(projectWidth(testInfo) > MOBILE_MAX_PX, "スマホ用レイアウトの幅のみ対象");

    await openInboxList(page);
    await openConversation(page);

    // 1回目: 会話 → 一覧
    await page.goBack();
    await expect(list(page)).toBeVisible({ timeout: 10_000 });
    await expect(page.getByRole("heading", { name: "受信箱" })).toBeVisible();

    // 2回目: この便で積んだ履歴は「会話を開く」の1つだけなので、受信箱を開く前の
    // ページまで戻る（＝受信箱の中に留め置かれない）。履歴が余分に積まれていると
    // ここでまだ受信箱の中（会話 or 一覧）に居続けてしまう。
    await page.goBack();
    await expect(page.getByRole("heading", { name: "受信箱" })).toHaveCount(0, { timeout: 10_000 });
  });

  test("PC・タブレット: 会話を選んでも一覧は消えたままにならない（履歴を積まない現状どおり）", async ({ page }, testInfo) => {
    test.skip(projectWidth(testInfo) <= MOBILE_MAX_PX, "スマホ用レイアウトの幅は対象外");

    await openInboxList(page);
    await openConversation(page);
    // PC・タブレットは会話を選んでも一覧が隠れない（既存仕様・historyLayer の enabled=false）。
    await expect(list(page)).toBeVisible();
    await expect(thread(page)).toBeVisible();
    await expect(backButton(page)).toBeHidden();
  });
});
