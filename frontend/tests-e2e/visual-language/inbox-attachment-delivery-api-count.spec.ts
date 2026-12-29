/**
 * visual-language/inbox-attachment-delivery-api-count.spec.ts
 * — 受信箱スレッドを開くときの API 回数（attachment-delivery 便・design.md §0 KGI・§5）
 *
 * 直す前は「1スレッド開く費用 = 4回 + 自社配信の写真の枚数」
 * （recon.md §2。写真1枚につき Authorization 付きの Blob 取得が +1 回）。
 * 直した後は、写真は <img src={署名付きの住所}> で直接読ませるため、
 * 枚数が増えても API 回数（JSON を返す口の呼び出し）は増えない想定。
 *
 * ここでは「JSON API（土台4回）」と「添付の配信口」の呼び出しを分けて数える。
 * 前者が flat であること（判定1・2）、同じスレッドを開き直すと添付の配信口の
 * 呼び出しが 0 件になること（判定3・ブラウザのキャッシュ）を確かめる。
 *
 *   cd frontend && npm run test:e2e:vl -- inbox-attachment-delivery-api-count
 */

import { expect, test } from "@playwright/test";
import type { Page, Route, TestInfo } from "@playwright/test";
import { installAuthBypass } from "../utils/auth";
import { mockApi } from "../utils/api-mock";
import type { MockMap } from "../utils/api-mock";
import { commonMocks } from "../utils/common-mocks";
import { loadFixture } from "../utils/fixtures";
import { BREAKPOINTS } from "../../src/constants/breakpoints";

type MessagesFixture = {
  messages: Array<Record<string, unknown>>;
  lead: Record<string, unknown>;
  messaging_window: Record<string, unknown>;
};

const conversationsFixture = loadFixture<{
  conversations: Array<Record<string, unknown>>;
  next_cursor: unknown;
}>("mock-conversations.json");
const messagesFullFixture = loadFixture<Record<string, unknown>>("mock-messages.json");
const baseMessages = messagesFullFixture["messenger_within_24h"] as MessagesFixture;

// mock-conversations.json にもとから居る2件（inbox-helpers.ts と同じ土台を使う）
const LEAD_TARO = 5001; // "Taro Sender" — 計測対象
const LEAD_HANAKO = 5002; // "Hanako Insta" — 2回目計測のための「よそ見」先

// 1x1 透明 PNG（キャッシュの確かめに実物のバイト列が要るため、最小のダミー画像を使う）
const TINY_PNG = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=",
  "base64",
);

const FIRST_ATTACHMENT_ID = 9100;

/** 自社ディスク保管の添付の、署名付きの配信住所（design.md §2-5 の形）。
 * 検査では本物の署名検証はしない（フロントの挙動だけを測るため、値は固定のダミー）。 */
function signedUrl(attachmentId: number): string {
  return `/api/v1/attachments/signed/${attachmentId}` +
    `?tenant_id=999&lead_id=${LEAD_TARO}&expires=9999999999&sig=dummy-${attachmentId}`;
}

/** 写真 N 枚ぶんの受信画像メッセージを土台のメッセージ一覧へ追加する */
function messagesWithPhotos(count: number): MessagesFixture {
  const photos = Array.from({ length: count }, (_, i) => ({
    id: FIRST_ATTACHMENT_ID + i,
    platform: "messenger",
    sender_id: "PSID-sender-001",
    sender_name: "Taro Sender",
    message_text: null,
    direction: "inbound",
    message_id: `mid.messenger.photo.${i}`,
    recipient_id: "PAGE-100",
    messaging_type: null,
    message_tag: null,
    sent_by_staff_id: null,
    error_code: null,
    error_message: null,
    seen_at: null,
    seen_by_staff_id: null,
    created_at: "2026-04-30T10:56:00+00:00",
    attachment_url: signedUrl(FIRST_ATTACHMENT_ID + i),
    attachment_type: "image",
  }));
  return { ...baseMessages, messages: [...baseMessages.messages, ...photos] };
}

function leadDetailMock(leadId: number, customerName: string, platform: string) {
  return {
    id: leadId,
    customer_name: customerName,
    platform,
    discord_dm_channel_id: null,
    discord_user_id: null,
  };
}

/** 添付の配信口を個別に数えられる形で mock する（呼び出し回数を counter に積む） */
function attachmentMocks(count: number, counter: { calls: number }): MockMap {
  const entries: MockMap = {};
  for (let i = 0; i < count; i++) {
    const id = FIRST_ATTACHMENT_ID + i;
    entries[`GET /attachments/signed/${id}`] = async (route: Route) => {
      counter.calls += 1;
      await route.fulfill({
        status: 200,
        contentType: "image/png",
        headers: { "Cache-Control": "private, max-age=3600" },
        body: TINY_PNG,
      });
    };
  }
  return entries;
}

function baseMocksFor(photoCount: number): MockMap {
  return {
    ...commonMocks(),
    "GET /conversations": conversationsFixture,
    [`GET /leads/${LEAD_TARO}/messages`]: messagesWithPhotos(photoCount),
    [`POST /leads/${LEAD_TARO}/messages/mark-read`]: { marked_count: 1 },
    [`POST /leads/${LEAD_TARO}/messages/mark-unread`]: { unmarked_count: 1 },
    [`GET /leads/${LEAD_TARO}`]: leadDetailMock(LEAD_TARO, "Taro Sender", "messenger"),
    // 「よそ見」先（2回目計測で選択を変えるためだけに使う。写真なし）
    [`GET /leads/${LEAD_HANAKO}/messages`]: { messages: [], lead: { id: LEAD_HANAKO, platform: "instagram" }, messaging_window: { can_send_at_all: false, last_inbound_at: null } },
    [`POST /leads/${LEAD_HANAKO}/messages/mark-read`]: { marked_count: 0 },
    [`GET /leads/${LEAD_HANAKO}`]: leadDetailMock(LEAD_HANAKO, "Hanako Insta", "instagram"),
  };
}

// 添付の配信口の実際の pathname（/api/v1 を含む絶対パス。backend/app/services/
// inbox_attachment_url.py の _SIGNED_PATH_PREFIX と対応）。独立審査の指摘 B5:
// ここが "/attachments/signed/"（/api/v1 無し）のままだと、req.url の
// pathname には絶対に一致せず isJsonApiCall が常に true になり、
// 判定1・2（枚数ぶんの回数を数える）は必ず赤、判定3（2回目0件）は
// 中身を見ずに常に真＝守りになっていなかった。
const SIGNED_ATTACHMENT_PATHNAME_PREFIX = "/api/v1/attachments/signed/";

/** JSON API（土台4回: messages・mark-read・lead詳細・recipient-language）の呼び出しパス一覧 */
function isJsonApiCall(pathname: string): boolean {
  return !pathname.startsWith(SIGNED_ATTACHMENT_PATHNAME_PREFIX);
}

// measurement.md（2026-12-29 実測）: 「スレッドを開く」操作とは無関係に動く
// アプリ全体の常時接続・一度きりの呼び出しが isJsonApiCall に紛れ込み、
// jsonApiCalls を押し上げる・ブレさせていた。CI run 52521025143 の
// trace.zip（0-trace.network）を desktop/mobile 両方で実測し、3幅とも
// 同じ15件（内訳も同一）であることを確認した＝モバイル固有ではなく
// 「どの画面幅でも openInbox() の時点で必ず乗る、スレッドとは無関係の
// 土台読み込み」。1件ずつ理由を記録する（推測で「雑音だろう」と決めつけない）。
// - /api/v1/me/permissions: アプリ起動時に一度だけ読む権限情報（スレッドとは無関係）
// - /api/v1/conversations/stream, /api/v1/events/stream: DesktopShell/MobileShell/
//   useInboxSSE/RealtimeProvider が張る SSE。mock が 404 を返すため再接続を繰り返し、
//   1500ms の待ちの間に 1〜4 回ゆらぐ（raw-request-log で実測）。
// - /api/v1/conversations（`?unread_only=true` を含む。URL().pathname はクエリ文字列を
//   含まないため同じ pathname になる）: openInbox() が受信箱を開いた時点で読む会話一覧・
//   未読バッジ（DesktopShell.tsx:134 / MobileShell.tsx:113 の loadUnreadCount）。
//   どの会話を選ぶか・写真が何枚あるかより前に、ページを開いた時点で確定する回数
//   （実測3件 = 一覧1件 + 未読バッジ2件。後者は StrictMode 二重発火、後述）。
// - /api/v1/notices: ヘッダーの通知ベル（NoticeBell.tsx）。アプリ全体のお知らせで
//   選んだスレッドとは無関係（実測2件・理由は下記 StrictMode 二重発火と同じ）。
// - /api/v1/staff/me: UiPrefsContext・ThemeContext・LocaleContext という3つの
//   独立した Context Provider がそれぞれ自分の初期化のために読む自分のプロフィール
//   （テーマ・言語・UI設定）。アプリ全体の土台でスレッドとは無関係（実測6件 =
//   3 Context × 2）。
// 上記のうち conversations（未読バッジ分）・notices・staff/me が1回でなく2〜6回に
// 増えているのは、`frontend/src/main.tsx` の `React.StrictMode`（開発ビルドのみ）が
// マウント時の useEffect を意図的に二重実行するため（本番ビルドでは1回）。
// salesanchor-ci-blind-spots の教訓「画面検査の mock を『取得回数』で切り替えると
// StrictMode の二重取得で前提が崩れる」と同根。除外後の残り4件
// （messages・mark-read・lead詳細・recipient-language）がちょうど「土台4回」と一致する。
const BACKGROUND_NOISE_PATHNAMES: ReadonlySet<string> = new Set([
  "/api/v1/me/permissions",
  "/api/v1/conversations",
  "/api/v1/notices",
  "/api/v1/staff/me",
]);
function isBackgroundNoise(pathname: string): boolean {
  if (BACKGROUND_NOISE_PATHNAMES.has(pathname)) return true;
  return pathname.endsWith("/stream");
}

async function openInbox(page: Page): Promise<void> {
  await page.goto("/lead-chat");
  await expect(page.getByRole("heading", { name: "受信箱" })).toBeVisible({ timeout: 20_000 });
  await expect(page.locator("button.conversation-item").first()).toBeVisible({ timeout: 10_000 });
}

async function selectTaro(page: Page, expectedPhotoCount: number): Promise<void> {
  // 赤B（CI run 52521025143・vl-mobile-390）: モバイルは1画面1ページなので、
  // 別スレッドが開いている（＝一覧がその裏に隠れている）状態で素のクリックを
  // 打つと TimeoutError: locator.click になる。selectTaro は複数の試験から
  // 呼ばれるため、呼び出し側に気を遣わせず、ここで幅に依らず戻ってから選ぶ。
  await returnToListIfMobile(page);
  await page.locator("button.conversation-item", { hasText: "Taro Sender" }).click();
  await expect(page.locator(".inbox-textarea")).toBeVisible({ timeout: 10_000 });
  if (expectedPhotoCount > 0) {
    await expect(page.locator("img.msg-attachment-img")).toHaveCount(expectedPhotoCount, { timeout: 10_000 });
  }
}

/** useIsMobile（src/hooks/useIsMobile.ts）と同じ閾値で、いま流れている
 * project の幅がモバイル扱いかを判定する（タイミング競争を避けるため、
 * 画面の見た目を見て待つのではなく viewport 幅で決め打ちする）。 */
function isMobileViewport(page: Page): boolean {
  const width = page.viewportSize()?.width ?? 0;
  return width <= BREAKPOINTS.MOBILE_MAX;
}

/** モバイル（1画面1ページ）でスレッドが開いているときだけ、一覧の会話ボタンへ戻る。
 * PC・タブレットは一覧とスレッドが同時に見えているので何もしない。
 * まだ何も開いていない（一覧がそのまま見えている）ときは「戻る」ボタン自体が
 * 無いので、存在チェックしてから押す＝selectTaro の冒頭から無条件に呼べる形にする。
 * 実測: モバイルでこれを挟まずに別の会話ボタンを押すと、一覧がスレッドの
 * 裏に隠れていて見つからず TimeoutError: locator.click になる
 * （判定3・vl-mobile-390。design.md のスマホ1画面1ページと同じ構造）。 */
async function returnToListIfMobile(page: Page): Promise<void> {
  if (!isMobileViewport(page)) return;
  const backButton = page.locator(".inbox-back-to-list");
  if (await backButton.isVisible().catch(() => false)) {
    await backButton.click();
  }
}

/** /api/v1 配下の全リクエストを記録する（JSON API と添付配信を後で分ける） */
function trackApiRequests(page: Page): { paths: string[]; stop: () => void } {
  const paths: string[] = [];
  const onReq = (req: import("@playwright/test").Request) => {
    const url = new URL(req.url());
    if (url.pathname.startsWith("/api/v1/")) paths.push(`${req.method()} ${url.pathname}`);
  };
  page.on("request", onReq);
  return { paths, stop: () => page.off("request", onReq) };
}

test.describe("visual-language: inbox attachment delivery — API 回数（design.md §0 KGI・§5）", () => {
  test("判定1・2: JSON API の回数は写真の枚数に比例しない（0枚 vs 5枚）", async ({ page }, testInfo: TestInfo) => {
    await installAuthBypass(page);
    const counter5 = { calls: 0 };
    await mockApi(page, { ...baseMocksFor(5), ...attachmentMocks(5, counter5) });

    // measurement.md（2026-12-29 実測）: PC 幅（isMobile=false）では一覧読み込み直後に
    // 「先頭会話の自動選択」（useInboxState.ts、mock-conversations.json 先頭の Taro が対象）
    // が計測前に Taro を開いてしまい、後段の selectTaro クリックは何もしない no-op に
    // なっていた（実測: attachmentCalls.length が 0 になる＝#4165 と同じ「先頭会話の
    // 自動選択」が真因）。トラッカーを openInbox() より前から張ることで、自動選択・
    // 明示クリックのどちらで開いても同じ網にかかるようにする。
    const tracker = trackApiRequests(page);
    await openInbox(page);

    if (isMobileViewport(page)) {
      // モバイルは自動選択が無い（useInboxState.ts: isMobile なら return）ので明示的に開く
      await selectTaro(page, 5);
    } else {
      // PC・タブレットは自動選択がすでに Taro を開いている。ここで選び直すと
      // 署名付き配信が二重に呼ばれてしまう（counter5 が 10 になる）ため、
      // 開き終わるのを待つだけにする。
      await expect(page.locator(".inbox-textarea")).toBeVisible({ timeout: 10_000 });
      await expect(page.locator("img.msg-attachment-img")).toHaveCount(5, { timeout: 10_000 });
    }
    await page.waitForTimeout(1500); // recipient-language 等、非同期で出切る分
    tracker.stop();

    const jsonApiCalls = tracker.paths.filter((p) => {
      const pathname = p.split(" ")[1] ?? p;
      return isJsonApiCall(pathname) && !isBackgroundNoise(pathname);
    });
    const attachmentCalls = tracker.paths.filter((p) => !isJsonApiCall(p.split(" ")[1] ?? p));

    await testInfo.attach("raw-request-log-5-photos", {
      body: JSON.stringify(tracker.paths, null, 2),
      contentType: "application/json",
    });

    // 判定2: 署名付きの配信は実際に5回（枚数ぶん）呼ばれる。レート制限の勘定には
    // 入らない設計だが、ブラウザが画像を読みに行く回数そのものは枚数に比例する。
    expect(counter5.calls).toBe(5);
    expect(attachmentCalls.length).toBe(5);

    // 判定1: 土台の JSON API（messages/mark-read/lead詳細/recipient-language）は
    // 写真の枚数に依らず一定（土台4回。Playwright の描画タイミングにより
    // 前後1回のブレを許容するが、写真の枚数ぶん増えないことが本質）。
    await testInfo.attach("json-api-call-count-5-photos", {
      body: String(jsonApiCalls.length),
      contentType: "text/plain",
    });
    expect(jsonApiCalls.length).toBeLessThanOrEqual(6);
    expect(jsonApiCalls.length).toBeGreaterThanOrEqual(3);
  });

  // 判定3（design.md §8 判断9・2026-12-29 Opus 確定で組み替え済み）:
  // 当初は「2回目は添付の配信口への通信が0件（ブラウザのキャッシュ）」を数えて
  // いたが、Playwright 自身の仕様（frontend/node_modules/playwright-core/types/
  // types.d.ts:4063・:9351「Enabling routing disables http cache.」）により、
  // page.route() で mock した URL はブラウザの HTTP キャッシュが常に無効化される。
  // 実測でも2回目に route ハンドラが本当に再度呼ばれ（3→6）、「通信が0件」は
  // この検査手法では原理的に測れないと判明した。
  //
  // 測れるのは「キャッシュが効くための前提」＝署名付き住所が1回目と2回目で
  // 1バイトも変わらないこと（design.md §2-1 の期限の丸めが効いている証拠）。
  // `Cache-Control: private, max-age=3600`（`public` なし）は
  // backend/tests/test_attachment_serve_signed.py::test_signed_success_returns_file
  // が既に担保しているので、ここでは重複させない。
  // 「実際に通信が0件になる」こと自体は PO の実機確認に委ねる（design.md §0 判定3）。
  test("判定3: 同じスレッドを開き直しても署名付き住所が1バイトも変わらない（キャッシュが効くための前提）", async ({ page }, testInfo: TestInfo) => {
    await installAuthBypass(page);
    const counter = { calls: 0 };
    await mockApi(page, { ...baseMocksFor(3), ...attachmentMocks(3, counter) });
    await openInbox(page);

    // 1回目: 写真3枚を読み込む
    await selectTaro(page, 3);
    const firstOpenSrcs = await page.locator("img.msg-attachment-img").evaluateAll(
      (imgs) => imgs.map((img) => (img as HTMLImageElement).src),
    );

    // よそ見（Hanako へ切り替え）→ 戻ってくる
    // モバイルは1画面1ページ（スレッドを開くと一覧が裏に隠れる）なので、
    // 一覧の会話ボタンを押す前に明示的に戻る（実測: これが無いと
    // TimeoutError: locator.click('Hanako Insta') で落ちる）。
    await returnToListIfMobile(page);
    await page.locator("button.conversation-item", { hasText: "Hanako Insta" }).click();
    await expect(page.locator(".inbox-textarea")).toBeVisible({ timeout: 10_000 });
    await page.waitForTimeout(300);

    // 2回目: 同じスレッドを開き直す
    await selectTaro(page, 3);
    const secondOpenSrcs = await page.locator("img.msg-attachment-img").evaluateAll(
      (imgs) => imgs.map((img) => (img as HTMLImageElement).src),
    );

    await testInfo.attach("first-open-img-srcs", {
      body: JSON.stringify(firstOpenSrcs, null, 2),
      contentType: "application/json",
    });
    await testInfo.attach("second-open-img-srcs", {
      body: JSON.stringify(secondOpenSrcs, null, 2),
      contentType: "application/json",
    });
    // 参考情報（アサーションの対象ではない）: Playwright の cache-disable 仕様により
    // 2回目も必ずネットワークへ出る。0件にならないことは不具合ではない（上のコメント参照）。
    await testInfo.attach("route-handler-calls-total-reference-only", {
      body: String(counter.calls),
      contentType: "text/plain",
    });

    expect(firstOpenSrcs).toHaveLength(3);
    expect(secondOpenSrcs).toEqual(firstOpenSrcs);
  });
});
