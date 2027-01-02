/* eslint-disable local/no-japanese-literal -- 日本語の表示文を期待値として確かめる試験 */
import { readFileSync, readdirSync, statSync } from "node:fs";
import { join } from "node:path";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import i18n from "../../i18n";
import { LEAD_STATUS_CODES } from "../../constants/leadStatus";
import { elapsedLabel, formatAbsolute, FOLLOWUP_EXCLUDED, relativeTime, STATUS_TABS } from "./inbox.types";

const NOW = new Date("2026-10-30T12:00:00");
const ago = (sec: number) => new Date(NOW.getTime() - sec * 1000).toISOString();

describe("inbox time labels", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    vi.setSystemTime(NOW);
  });
  afterEach(async () => {
    vi.useRealTimers();
    await i18n.changeLanguage("ja");
  });

  it("ja: 経過の言葉", async () => {
    await i18n.changeLanguage("ja");
    const t = i18n.t.bind(i18n);
    expect(relativeTime(ago(30), t, "ja")).toBe("たった今");
    expect(relativeTime(ago(5 * 60), t, "ja")).toBe("5分前");
    expect(relativeTime(ago(3 * 3600), t, "ja")).toBe("3時間前");
    expect(relativeTime(ago(2 * 86400), t, "ja")).toBe("2日前");
    expect(elapsedLabel(ago(5 * 60), t)).toBe("5分前");
  });

  it("en: 5分前は 5m ago", async () => {
    await i18n.changeLanguage("en");
    const t = i18n.t.bind(i18n);
    expect(relativeTime(ago(5 * 60), t, "en")).toBe("5m ago");
  });

  it("10日前は今の言語の月日", () => {
    const t = i18n.t.bind(i18n);
    const iso = ago(10 * 86400);
    const d = new Date(iso);
    for (const lang of ["ja", "en-US"]) {
      expect(relativeTime(iso, t, lang)).toBe(
        d.toLocaleDateString(lang, { month: "2-digit", day: "2-digit" }),
      );
    }
  });

  it("formatAbsolute は言語で形を作り、null は —", () => {
    const iso = ago(3600);
    const d = new Date(iso);
    expect(formatAbsolute(iso, "ja")).toBe(
      d.toLocaleString("ja", {
        year: "numeric", month: "2-digit", day: "2-digit",
        hour: "2-digit", minute: "2-digit",
      }),
    );
    expect(formatAbsolute(null, "ja")).toBe("—");
  });
});

describe("archive and follow-up exclusion stages", () => {
  it("K5: out_of_scope is in the archive tab and excluded from follow-up", () => {
    const archive = STATUS_TABS.find((tab) => tab.key === "archive");
    expect(archive?.statuses).toContain("out_of_scope");
    expect(FOLLOWUP_EXCLUDED.has("out_of_scope")).toBe(true);
  });

  it("every archive and follow-up exclusion stage is a known lead status", () => {
    const archive = STATUS_TABS.find((tab) => tab.key === "archive");
    const known = new Set<string>(LEAD_STATUS_CODES);
    for (const stage of [...(archive?.statuses ?? []), ...FOLLOWUP_EXCLUDED]) {
      expect(known.has(stage)).toBe(true);
    }
  });
});

// ---------------------------------------------------------------------------
// SSOT の守り手（ADR-1105・PO 指示 2027-01-02「配線とDBのSSOTは遵守してデータを
// 分散させることは禁止」）。useFocusTrap.test.tsx の C11 と同じ型。
//
// 受信箱の URL のキー（lead_id）と履歴の目印は、読む側・書く側・消す側で別々に
// 書くと片方だけ直したときに黙って食い違う。定義が1か所だけであることを機械で固定し、
// 直書きが増えたらここで落とす。
// ---------------------------------------------------------------------------

describe("受信箱の URL のキーと履歴の目印は1か所でだけ定義する（ADR-1105）", () => {
  const SRC_ROOT = join(__dirname, "..", "..");

  function walk(dir: string, out: string[] = []): string[] {
    for (const name of readdirSync(dir)) {
      const full = join(dir, name);
      if (statSync(full).isDirectory()) {
        if (name === "node_modules") continue;
        walk(full, out);
      } else if (/\.tsx?$/.test(name)) {
        out.push(full);
      }
    }
    return out;
  }

  // 走査と読み込みは1回だけ。6本の検査がそれぞれ 900 ファイルを walk＋read すると
  // vitest の既定の 5 秒に収まらず、負荷の高い端末で時間切れになる（6回目の審査で実際に発生）。
  let sources: { rel: string; text: string }[] = [];
  let nonTest: { rel: string; text: string }[] = [];
  beforeAll(() => {
    sources = walk(SRC_ROOT)
      .filter((f) => f !== __filename)
      .map((f) => ({ rel: f.replace(SRC_ROOT, "frontend/src"), text: readFileSync(f, "utf8") }));
    nonTest = sources.filter((f) => !/\.test\.tsx?$/.test(f.rel));
  });

  const definersOf = (rx: RegExp) => sources.filter((f) => rx.test(f.text)).map((f) => f.rel);
  const SSOT = ["frontend/src/pages/inbox/inbox.types.ts"];

  it("LEAD_ID_PARAM の定義は inbox.types.ts だけ", () => {
    expect(definersOf(/\bconst\s+LEAD_ID_PARAM\s*=/)).toEqual(SSOT);
  });

  it("INBOX_HISTORY_MARKER の定義は inbox.types.ts だけ", () => {
    expect(definersOf(/\bconst\s+INBOX_HISTORY_MARKER\s*=/)).toEqual(SSOT);
  });

  // 呼び出しの形ではなく「値そのもの」を数える。
  // 独立審査の2回目・4回目・5回目（2027-01-02）で、形に頼った検査も引用符だけの検査も
  //   next.set("lead_id", ...) / sp.get('lead_id') / const 別名 = `lead_id`
  //   navigate(`/lead-chat?lead_id=${id}`) / state: { inboxLayer: true }
  //   location.state?.inboxLayer
  // を素通りさせることが実地で確かめられたため、次の4つの形を全部見る。
  // 採用前に frontend/src 全体で誤検出 0 件であることを確認済み。
  // 試験ファイルは URL の中身を期待値として書くので対象外（正本が変われば落ちる側）。
  //
  // 既知の限界（機械では塞げないと判断して受け入れたもの）:
  //   - 文字列の結合（"lead" + "_id"）。一般に静的解析でしか追えない。
  //     （引用符の無いオブジェクトのキーは下の5本目で塞いだ。残るのはこの結合だけ）
  //   - 生成物 src/api/generated/schema.d.ts は lead_id を多数含むが、現在は
  //     引用符つきが 0 件なので緑。将来 openapi-typescript が引用符つきで出すように
  //     なったら、この検査の allow-list にその1ファイルを足して逃がすこと（生成物を
  //     手で直してはいけない）。
  const scan = (rx: RegExp): string[] => nonTest.filter((f) => rx.test(f.text)).map((f) => f.rel);

  it("URL のキー lead_id を引用符で書いてよいのは inbox.types.ts だけ", () => {
    expect(scan(/["'`]lead_id["'`]/)).toEqual(SSOT);
  });

  it("URL を手で組み立てて lead_id= と書いている箇所が無い", () => {
    expect(scan(/lead_id=/)).toEqual([]);
  });

  // 引用符の無いオブジェクトのキー。setSearchParams({ lead_id: x }) / new URLSearchParams({ lead_id: x })
  // はこの repo で現に使われている書き方（例: AnalysisRulesPage.tsx の setSearchParams({ section: key })）
  // なので、便1.5 で別ファイルに書かれる現実的な再発経路。独立審査5回目の指摘 S1。
  // `\blead_id\s*:` だけで見ると API 型・モック・生成物の 12 ファイルを誤検出するため、
  // URL を作る呼び出しの中に限定する（採用前に frontend/src 全体で誤検出 0 件を確認）。
  it("setSearchParams / URLSearchParams の引数に lead_id をキーとして直に書いていない", () => {
    expect(scan(/(?:setSearchParams|URLSearchParams)\s*\(\s*\{[^}]*\blead_id\b/s)).toEqual([]);
  });

  it("履歴の目印 inboxLayer を書いてよいのは inbox.types.ts だけ（裸の識別子も含む）", () => {
    expect(scan(/\binboxLayer\b/)).toEqual(SSOT);
  });
});
