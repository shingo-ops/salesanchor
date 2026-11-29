// relay-trial.ts — 守衛の試し用の「中継の代わり」（ops-relay-trial.service の中身・Bun）
// 出どころ: relay-mcp.ts の頭と同じ（Bun の unix: は設計 §2-3 の引用・公式資料は直接は未確認・Bun 1.4.4 の手元で形を確認）。
// することは 3 つだけ: (1) main の commit を引く (2) 指示書を取って playbook/ に 0644 で置き VERSION を書く
// (3) unix ソケットで GET /ping に RELAY-PONG-<起動時刻> を返す（ほかは 404）。保守 API・Discord には触らない。
import { chmodSync, mkdirSync, writeFileSync } from "node:fs";

const STATE = process.env.RELAY_STATE ?? "/var/lib/ops-relay-trial";
const SOCK = process.env.RELAY_SOCK ?? "/run/ops-relay-trial/guard.sock";
const REPO = "shingo-ops/salesanchor";
const STARTED = new Date().toISOString().replace(/[-:.]/g, "");
const PONG = `RELAY-PONG-${STARTED}`;

async function fetchPlaybook(): Promise<void> {
  const dir = `${STATE}/playbook`;
  mkdirSync(dir, { recursive: true, mode: 0o755 });
  chmodSync(dir, 0o755);
  const c = await fetch(`https://api.github.com/repos/${REPO}/commits/main`, {
    headers: { Accept: "application/vnd.github+json", "User-Agent": "ops-relay-trial" },
  });
  if (!c.ok) throw new Error(`commits/main: HTTP ${c.status}`);
  const sha = ((await c.json()) as { sha?: string }).sha;
  if (!sha || !/^[0-9a-f]{40}$/.test(sha)) throw new Error("commit の形が違う");
  const r = await fetch(`https://raw.githubusercontent.com/${REPO}/${sha}/docs/ai-agents/ops-incident-agent.md`);
  if (!r.ok) throw new Error(`raw: HTTP ${r.status}`);
  const body = await r.text();
  writeFileSync(`${dir}/ops-incident-agent.md`, body, { mode: 0o644 });
  chmodSync(`${dir}/ops-incident-agent.md`, 0o644);
  writeFileSync(`${dir}/VERSION`, sha + "\n", { mode: 0o644 });
  chmodSync(`${dir}/VERSION`, 0o644);
}

if (process.env.RELAY_SKIP_FETCH !== "1") {
  try {
    await fetchPlaybook();
  } catch (e) {
    // 取れなくても待ち受けは始める（T-g1a は ファイルの有無で ×・T-g1b は ping で別に見る）
    console.error("playbook fetch failed:", String(e));
  }
}

Bun.serve({
  unix: SOCK,
  fetch(req) {
    const u = new URL(req.url);
    if (req.method === "GET" && u.pathname === "/ping") return new Response(PONG);
    return new Response("not found", { status: 404 });
  },
});
// ops-agent が繋げるよう、ソケットだけ 0666 にする（試しの間だけ・本設計は組 ops-guard-sock 0660）。
chmodSync(SOCK, 0o666);
console.error("listening", SOCK);
