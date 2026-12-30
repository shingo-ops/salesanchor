// ADR-1058 段3: secretary-codex。頼みの文を Codex CLI（PO の ChatGPT 月額契約）に 1 回だけ渡し、決まった形の JSON を返す。
// secretary-agent/server.mjs を写し、呼ぶ所だけ codex に変えた（design.md §5-1）。node の標準だけ。DB・redis を持たない。公開しない。
// ログは kind・direction・wait_seconds・seconds・code・blocked_by の6欄だけ（会社の番号を受けた頼みは account を足す）。標準エラー・利用者の文・訳・auth.json の中身は記録しない。
import http from "node:http";
import { spawn } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { createAccounts, isTenantId, parseTenantId, peerIs } from "./accounts.mjs";

const HERE = path.dirname(fileURLToPath(import.meta.url));
// 指示文と答えの形は secretary-agent のものを同じファイルとして使う（容器では /app に並ぶ。試験では secretary-agent を指す）。
const ASSET_DIR = process.env.SECRETARY_ASSET_DIR || HERE;
const PORT = Number(process.env.PORT || 8090);
const TIMEOUT_MS = Number(process.env.CODEX_TIMEOUT_MS || 80000); // 秘書の合計（待った時間を含む）
const INTENT_MAX_WAIT_MS = Number(process.env.INTENT_MAX_WAIT_MS || 45000);
const TRANSLATE_TIMEOUT_MS = Number(process.env.TRANSLATE_TIMEOUT_MS || 40000);
const TRANSLATE_MAX_WAIT_SECONDS = 20;
const QUEUE_MAX = { account: 2, intent: 2, translate: 5 };
const KILL_WAIT_MS = 3000; // 時間切れで強制終了した後、close を待つ上限（秘書の 80 秒と足しても backend の 85 秒に収まる）
const ACCOUNT_MAX_WAIT_MS = Number(process.env.ACCOUNT_MAX_WAIT_MS || 90000); // 解除・入れ替えが順番を待つ上限（秘書の1回より長い）
const LOGIN_START_TIMEOUT_MS = Number(process.env.LOGIN_START_TIMEOUT_MS || 20000);
const LOGIN_TTL_MS = Number(process.env.LOGIN_TTL_MS || 15 * 60 * 1000);
// ログインで使える AI の一覧: 順番を待つ上限と、app-server を動かす上限
const MODELS_MAX_WAIT_MS = Number(process.env.MODELS_MAX_WAIT_MS || 10000);
const MODELS_TIMEOUT_MS = Number(process.env.MODELS_TIMEOUT_MS || 15000);
// 会社ごとのログインの口（/accounts…）を受ける相手の名前。容器では既定のまま（backend だけ）。
const ACCOUNTS_CLIENT_HOST = process.env.ACCOUNTS_CLIENT_HOST || "backend";
const MAX_ACCOUNT_BODY = 1024;
const CODEX_HOME = process.env.CODEX_HOME || "/home/node/.codex";
const AUTH_FILE = path.join(CODEX_HOME, "auth.json");
const MAX_BODY = 16 * 1024;
const MAX_TRANSLATE_BODY = 64 * 1024;
const MAX_STDOUT = 1024 * 1024;
const MAX_STDERR = 64 * 1024;
const PROMPT = fs.readFileSync(path.join(ASSET_DIR, "prompt.txt"), "utf8");
const SCHEMA_PATH = path.join(ASSET_DIR, "schema.json");
JSON.parse(fs.readFileSync(SCHEMA_PATH, "utf8")); // 起動の時に読めることだけ確かめる（読めなければ起動しない）
// 頼みの文の組み立ては secretary-agent/compose.mjs を同じファイルとして使う（ADR-1077 便2a。容器では /app に並ぶ。試験では secretary-agent を指す）。
const { compose, readAsked, readKarte, readRules } = await import(pathToFileURL(path.join(ASSET_DIR, "compose.mjs")).href);

// 翻訳の指示文と答えの形の正本は backend/app/services/translation_prompts/（ADR-1096。容器では /app に並ぶ。試験では正本の置き場を指す）。
// 起動の時に全部読む。読めなければ起動しない。
const TRANSLATE_DIR = process.env.TRANSLATE_ASSET_DIR || HERE;
const readHere = (name) => fs.readFileSync(path.join(TRANSLATE_DIR, name), "utf8");
const TRANSLATE_PROMPTS = {
  inbound: { ja: readHere("translate-in-ja.txt"), en: readHere("translate-in-en.txt") },
  outbound: { ja: readHere("translate-out-ja.txt"), en: readHere("translate-out-en.txt") },
};
const TRANSLATE_SCHEMA_PATH = path.join(TRANSLATE_DIR, "translate-schema.json");
JSON.parse(readHere("translate-schema.json"));
const TRANSLATE_FIELDS = new Set(["text", "target_language", "direction", "model", "max_wait_seconds", "glossary", "customer_messages", "tenant_id"]);

// 止め設定（recon §5-2 の手元の試しの18組に、一時 VM で見つけた shell_snapshot を足した19組。card-3e）。web_search の値は引用符ごと渡す（手元の試しと同じ形）。
const DISABLED_FEATURES = [
  "shell_tool", "unified_exec", "view_image", "multi_agent", "apps", "plugins",
  "browser_use", "browser_use_external", "computer_use", "image_generation", "goals",
  "hooks", "sleep_tool", "code_mode_host", "tool_suggest", "skill_search", "remote_plugin",
  "shell_snapshot",
];
const HARDEN = ["-c", 'web_search="disabled"', ...DISABLED_FEATURES.flatMap((f) => ["-c", `features.${f}=false`])];

// 合図の点検（許す一覧で決める。文面では見分けない。design.md §5-1）
const OK_EVENTS = new Set(["thread.started", "turn.started", "turn.completed", "turn.failed", "error"]);
const ITEM_EVENTS = new Set(["item.started", "item.updated", "item.completed"]);
const OK_ITEMS = new Set(["agent_message", "reasoning", "todo_list", "error"]);
// 失敗の種類を見分けるためだけに標準エラーを読む（記録しない）
const AUTH_RE = /refresh_token_invalidated|token_revoked|\b401\b/;

// model は backend が担当表から読んで送る（ADR-1058）。容器は既定のモデルを持たない。
const MODEL_RE = /^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$/;

let running = null; // 動いている頼みの種類（intent / translate）。同時 1 本
const queues = { account: [], intent: [], translate: [] }; // 待ちの列（先に来た順）。account は会社のログインの解除と入れ替え

function send(res, status, obj) {
  const body = JSON.stringify(obj);
  res.writeHead(status, { "content-type": "application/json", "content-length": Buffer.byteLength(body) });
  res.end(body);
}

function log({ kind, direction, waitSeconds, seconds, code, blockedBy, account }) {
  console.log(JSON.stringify({
    kind,
    direction,
    wait_seconds: Number(waitSeconds.toFixed(2)),
    seconds: Number(seconds.toFixed(2)),
    code,
    blocked_by: blockedBy,
    account, // 会社の番号を受けた頼みだけ（"tenant" | "shared"）。番号は出さない
  }));
}

const since = (started) => Number(process.hrtime.bigint() - started) / 1e9;

// 順番を取る。返り値: "ok"（取れた）・"busy"（待てない）・"canceled"（待つ間に頼んだ側が切れた・取り消された）
// res が null の時（ログインの入れ替え・解除）は、頼んだ側の接続に関係なく待つ。
function acquire(kind, maxWaitMs, res, signal) {
  if (signal?.aborted) return Promise.resolve("canceled");
  if (running === null) {
    running = kind;
    return Promise.resolve("ok");
  }
  const queue = queues[kind];
  if (maxWaitMs <= 0 || queue.length >= QUEUE_MAX[kind]) return Promise.resolve("busy");
  if (res && (res.destroyed || !res.socket || res.socket.destroyed)) return Promise.resolve("canceled");
  return new Promise((resolve) => {
    let timer;
    const done = (result) => {
      clearTimeout(timer);
      res?.off("close", onClose);
      signal?.removeEventListener("abort", onClose);
      const i = queue.indexOf(waiter);
      if (i !== -1) queue.splice(i, 1);
      resolve(result);
    };
    const onClose = () => done("canceled");
    const waiter = () => done("ok");
    timer = setTimeout(() => done("busy"), maxWaitMs);
    res?.on("close", onClose);
    signal?.addEventListener("abort", onClose);
    queue.push(waiter);
  });
}

// 順番を返す。待っているログインの解除・入れ替えを先に、次に秘書を通す。
function release() {
  running = null;
  for (const kind of ["account", "intent", "translate"]) {
    const next = queues[kind][0];
    if (next) {
      running = kind;
      next();
      return;
    }
  }
}

// 順番を待って動かし、記録を1行出して返す。run は待った時間（ms）を受け取り { status, body } を返す。
async function inTurn(res, kind, direction, maxWaitMs, run) {
  const blockedBy = running;
  const arrived = process.hrtime.bigint();
  const turn = await acquire(kind, maxWaitMs, res);
  const waitSeconds = blockedBy === null ? 0 : since(arrived);
  const entry = { kind, direction, waitSeconds, blockedBy };
  if (turn === "canceled") return log({ ...entry, seconds: 0, code: "canceled" });
  if (turn === "busy") {
    log({ ...entry, seconds: 0, code: "busy" });
    return send(res, 429, { code: "busy" });
  }
  const started = process.hrtime.bigint();
  try {
    const { status, body } = await run(waitSeconds * 1000);
    log({ ...entry, seconds: since(started), code: status === 200 ? "ok" : body.code, account: body.account });
    return send(res, status, body);
  } finally {
    release();
  }
}

function readBody(req, limit) {
  return new Promise((resolve, reject) => {
    let size = 0;
    const chunks = [];
    req.on("data", (c) => {
      size += c.length;
      if (size > limit) {
        reject(Object.assign(new Error("too large"), { status: 413 }));
        req.destroy();
        return;
      }
      chunks.push(c);
    });
    req.on("end", () => resolve(Buffer.concat(chunks).toString("utf8")));
    req.on("error", reject);
  });
}

// auth.json は last_refresh の1つだけを取り出す。ほかの欄は返さない・記録しない（design.md §5-1）。
function health() {
  let lastRefresh = null;
  try {
    const value = JSON.parse(fs.readFileSync(AUTH_FILE, "utf8")).last_refresh;
    if (typeof value === "string" && value.length <= 64) lastRefresh = value;
  } catch (e) {
    if (e && e.code === "ENOENT") return { ready: false, last_refresh: null };
  }
  return { ready: fs.existsSync(AUTH_FILE), last_refresh: lastRefresh };
}

const nonNegInt = (v) => (Number.isInteger(v) && v >= 0 ? v : null);

// codex の --json の行を読む。返り値の toolUsed は許す一覧の外が1つでもあれば真。
function readEvents(out) {
  const r = { toolUsed: false, unreadable: false, failed: false, usage: null, message: null, errorEvents: 0 };
  for (const line of out.split("\n")) {
    if (!line.trim()) continue;
    let ev;
    try {
      ev = JSON.parse(line);
    } catch {
      r.unreadable = true;
      continue;
    }
    if (ev === null || typeof ev !== "object" || typeof ev.type !== "string") {
      r.unreadable = true;
      continue;
    }
    if (ITEM_EVENTS.has(ev.type)) {
      const itemType = ev.item !== null && typeof ev.item === "object" ? ev.item.type : undefined;
      if (!OK_ITEMS.has(itemType)) {
        r.toolUsed = true;
        continue;
      }
      if (ev.type === "item.completed" && itemType === "error") r.errorEvents += 1;
      if (ev.type === "item.completed" && itemType === "agent_message") r.message = ev.item.text;
      continue;
    }
    if (!OK_EVENTS.has(ev.type)) {
      r.toolUsed = true;
      continue;
    }
    if (ev.type === "error") r.errorEvents += 1;
    if (ev.type === "turn.failed") r.failed = true;
    if (ev.type === "turn.completed") r.usage = ev.usage !== null && typeof ev.usage === "object" ? ev.usage : {};
  }
  return r;
}

const isObject = (v) => v !== null && typeof v === "object" && !Array.isArray(v);
const hasOnly = (v, keys) => Object.keys(v).every((k) => keys.includes(k));

// 答えの検査。通れば返す中身、違えば null。
const checkIntent = (v) => (isObject(v) ? { intent: v } : null);
function checkTranslation(v) {
  if (!isObject(v) || !hasOnly(v, ["translated_text", "confidence", "original_language", "flagged_terms"])) return null;
  const { translated_text, confidence, original_language, flagged_terms } = v;
  if (typeof translated_text !== "string" || !translated_text.trim()) return null;
  if (!Number.isFinite(confidence) || typeof original_language !== "string") return null;
  const okTerm = (t) => isObject(t) && hasOnly(t, ["term", "reason"]) && typeof t.term === "string" && typeof t.reason === "string";
  if (!Array.isArray(flagged_terms) || !flagged_terms.every(okTerm)) return null;
  return { translation: { translated_text, confidence, original_language, flagged_terms } };
}

// 指示文の差し込みは、指示文のファイルに対して1回だけ（差し込んだ値の中の {{…}} や $& はそのまま残る）。
function composeTranslation({ text, target_language, direction, glossary, customer_messages }) {
  const filled = TRANSLATE_PROMPTS[direction][target_language].replace(
    /\{\{glossary\}\}\n|\{\{customer_messages\}\}/g,
    (mark) => {
      if (mark === "{{customer_messages}}") return JSON.stringify(customer_messages);
      return glossary === "" ? "" : `\n${glossary}\n\n`;
    },
  );
  return filled + text;
}

// /translate の形の検査。通れば欄を埋めた値、違えば null。
function readTranslate(raw) {
  let v;
  try {
    v = JSON.parse(raw);
  } catch {
    return null;
  }
  if (!isObject(v) || !Object.keys(v).every((k) => TRANSLATE_FIELDS.has(k))) return null;
  const { text, target_language, direction, model, max_wait_seconds, glossary = "", customer_messages = [], tenant_id } = v;
  if (Object.hasOwn(v, "tenant_id") && !isTenantId(tenant_id)) return null;
  if (typeof text !== "string" || !text.trim()) return null;
  if (target_language !== "ja" && target_language !== "en") return null;
  if (direction !== "inbound" && direction !== "outbound") return null;
  if (typeof model !== "string" || !MODEL_RE.test(model)) return null;
  if (typeof max_wait_seconds !== "number" || !(max_wait_seconds >= 0 && max_wait_seconds <= TRANSLATE_MAX_WAIT_SECONDS)) return null;
  if (typeof glossary !== "string") return null;
  if (!Array.isArray(customer_messages) || customer_messages.length > 3) return null;
  if (!customer_messages.every((m) => typeof m === "string")) return null;
  if (direction === "inbound" && customer_messages.length > 0) return null;
  return { text, target_language, direction, model, max_wait_seconds, glossary, customer_messages, tenant_id };
}

// codex を 1 回動かす（秘書と翻訳で同じ）。home はログインの置き場。返り値: { status, body }
function runCodex({ input, model, schemaPath, timeoutMs, check, home }) {
  return new Promise((resolve) => {
    const dir = fs.mkdtempSync(path.join(os.tmpdir(), "sec-"));
    let settled = false;
    let timer;
    let killTimer;
    let timedOut = false;
    const finish = (status, body) => {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      clearTimeout(killTimer);
      fs.rmSync(dir, { recursive: true, force: true });
      resolve({ status, body });
    };
    const child = spawn(
      "codex",
      [
        "exec",
        "--ephemeral",
        "--ignore-user-config",
        "--ignore-rules",
        "--skip-git-repo-check",
        "--sandbox", "read-only",
        ...HARDEN,
        "--output-schema", schemaPath,
        "--json",
        "-m", model,
        "-", // 頼みの文は標準入力から（引数に入れない）
      ],
      {
        cwd: dir,
        env: { PATH: process.env.PATH, CODEX_HOME: home, HOME: dir }, // 親の環境を丸ごと渡さない
        shell: false,
        detached: true, // 時間切れの時に孫の処理ごと止めるため、自分の組を持たせる
        stdio: ["pipe", "pipe", "pipe"],
      },
    );
    timer = setTimeout(() => {
      try {
        process.kill(-child.pid, "SIGKILL");
      } catch {
        // もう終わっている
      }
      // close を待ってから返す（先に返すと、直後の頼みが busy になりうる）
      timedOut = true;
      killTimer = setTimeout(() => finish(504, { code: "timeout" }), KILL_WAIT_MS);
    }, timeoutMs);
    let out = "";
    let outSize = 0;
    let tooLarge = false;
    let err = "";
    // 1文字がかたまりをまたいで届いても壊さずに読む（大きさの上限はバイトで数える）
    const decoder = new TextDecoder();
    child.stdout.on("data", (d) => {
      outSize += d.length;
      if (outSize > MAX_STDOUT) {
        tooLarge = true;
        return;
      }
      out += decoder.decode(d, { stream: true });
    });
    child.stderr.on("data", (d) => {
      if (err.length < MAX_STDERR) err += d;
    });
    child.on("error", () => finish(502, { code: "cli_failed" }));
    child.on("close", () => {
      if (timedOut) finish(504, { code: "timeout" });
    });
    child.on("close", (exitCode) => {
      if (settled) return;
      const r = readEvents(out);
      if (r.toolUsed) return finish(502, { code: "tool_used" }); // 終了コードより先に見る（K2）
      if (tooLarge) return finish(502, { code: "unreadable" });
      if (exitCode !== 0) return finish(502, { code: AUTH_RE.test(err) ? "auth_failed" : "cli_failed" });
      if (r.failed) return finish(502, { code: "cli_failed" });
      if (r.unreadable || r.usage === null || typeof r.message !== "string") {
        return finish(502, { code: "unreadable" });
      }
      let answer;
      try {
        answer = check(JSON.parse(r.message));
      } catch {
        return finish(502, { code: "unreadable" });
      }
      if (answer === null) return finish(502, { code: "unreadable" });
      const usage = {
        input_tokens: nonNegInt(r.usage.input_tokens),
        cached_input_tokens: nonNegInt(r.usage.cached_input_tokens),
        output_tokens: nonNegInt(r.usage.output_tokens),
        reasoning_output_tokens: nonNegInt(r.usage.reasoning_output_tokens),
      };
      finish(200, { ...answer, usage, error_events: r.errorEvents });
    });
    child.stdin.on("error", () => {});
    child.stdin.end(input);
  });
}

const accounts = createAccounts({
  codexHome: CODEX_HOME,
  codexArgs: HARDEN,
  acquire,
  release,
  log,
  startTimeoutMs: LOGIN_START_TIMEOUT_MS,
  ttlMs: LOGIN_TTL_MS,
  maxWaitMs: ACCOUNT_MAX_WAIT_MS,
  modelsTimeoutMs: MODELS_TIMEOUT_MS,
  modelRe: MODEL_RE,
});
accounts.cleanupLeftovers();

// 順番を取った後に動かす。会社の番号がある頼みは、この時点で置き場を決め（待つ間の解除・入れ替えに従う）、答えに account を足す。
async function runFor(tenantId, options) {
  if (tenantId === undefined) return runCodex({ ...options, home: CODEX_HOME });
  const { home, account } = accounts.resolveHome(tenantId);
  if (!home) return { status: 503, body: { code: "not_ready", account } };
  const { status, body } = await runCodex({ ...options, home });
  return { status, body: { ...body, account } };
}

// 本文が tenant_id を持つ頼みか（読めない本文は持たない扱い＝今までと同じ道）
function namesTenant(raw) {
  try {
    const v = JSON.parse(raw);
    return isObject(v) && Object.hasOwn(v, "tenant_id");
  } catch {
    return false;
  }
}

// 会社ごとのログインの口（backend からだけ。design.md §5-2）
async function accountRoute(req, res, url) {
  if (!(await peerIs(ACCOUNTS_CLIENT_HOST, req.socket.remoteAddress))) return send(res, 403, { code: "forbidden" });
  if (req.method === "GET" && url.pathname === "/accounts") return send(res, 200, accounts.list());
  if (req.method === "GET" && url.pathname === "/accounts/login/status") {
    const values = url.searchParams.getAll("tenant_id");
    const tenantId = values.length === 1 ? parseTenantId(values[0]) : null;
    if (tenantId === null) return send(res, 400, { code: "bad_request" });
    return send(res, 200, accounts.status(tenantId));
  }
  if (req.method === "GET" && url.pathname === "/accounts/models") {
    const values = url.searchParams.getAll("tenant_id");
    const tenantId = values.length === 1 ? parseTenantId(values[0]) : null;
    if (tenantId === null) return send(res, 400, { code: "bad_request" });
    // ログインの札を2つの処理が同時に書き換えないよう、同時1本の順番に並ぶ
    return await inTurn(res, "account", "models", MODELS_MAX_WAIT_MS, () => accounts.models(tenantId));
  }
  const actions = { "/accounts/login/start": "start", "/accounts/login/cancel": "cancel", "/accounts/logout": "logout" };
  const action = req.method === "POST" && Object.hasOwn(actions, url.pathname) ? actions[url.pathname] : null;
  if (action === null) return send(res, 404, { code: "not_found" });
  let v;
  try {
    v = JSON.parse(await readBody(req, MAX_ACCOUNT_BODY));
  } catch (e) {
    return send(res, e.status || 400, { code: "bad_request" });
  }
  if (!isObject(v) || !hasOnly(v, ["tenant_id"]) || !isTenantId(v.tenant_id)) return send(res, 400, { code: "bad_request" });
  if (action === "cancel") return send(res, 200, await accounts.cancel(v.tenant_id));
  const { status, body } = await accounts[action](v.tenant_id);
  return send(res, status, body);
}

const server = http.createServer(async (req, res) => {
  try {
    if (req.method === "GET" && req.url === "/health") {
      return send(res, 200, health());
    }
    if (req.url === "/accounts" || req.url.startsWith("/accounts/") || req.url.startsWith("/accounts?")) {
      return await accountRoute(req, res, new URL(req.url, "http://localhost"));
    }
    if (req.method === "POST" && req.url === "/intent") {
      let raw;
      try {
        raw = await readBody(req, MAX_BODY);
      } catch (e) {
        return send(res, e.status || 400, { code: "bad_request" });
      }
      const forTenant = namesTenant(raw);
      if (!forTenant && !fs.existsSync(AUTH_FILE)) return send(res, 503, { code: "not_ready" });
      let text, now, model, rules, karte, asked, tenantId;
      try {
        ({ text, now, model, rules, karte, asked, tenant_id: tenantId } = JSON.parse(raw));
      } catch {
        return send(res, 400, { code: "bad_request" });
      }
      if (forTenant && !isTenantId(tenantId)) return send(res, 400, { code: "bad_request" });
      if (typeof text !== "string" || typeof now !== "string" || !text) {
        return send(res, 400, { code: "bad_request" });
      }
      if (typeof model !== "string" || !MODEL_RE.test(model)) {
        return send(res, 400, { code: "bad_request" });
      }
      rules = readRules(rules);
      if (rules === null) return send(res, 400, { code: "bad_request" });
      karte = readKarte(karte);
      asked = readAsked(asked);
      if (karte === undefined || asked === undefined) return send(res, 400, { code: "bad_request" });
      return await inTurn(res, "intent", null, INTENT_MAX_WAIT_MS, (waitedMs) =>
        runFor(forTenant ? tenantId : undefined, {
          input: compose(PROMPT, now, text, rules, karte, asked),
          model,
          schemaPath: SCHEMA_PATH,
          timeoutMs: Math.max(1, TIMEOUT_MS - waitedMs),
          check: checkIntent,
        }),
      );
    }
    if (req.method === "POST" && req.url === "/translate") {
      let raw;
      try {
        raw = await readBody(req, MAX_TRANSLATE_BODY);
      } catch (e) {
        return send(res, e.status || 400, { code: "bad_request" });
      }
      if (!namesTenant(raw) && !fs.existsSync(AUTH_FILE)) return send(res, 503, { code: "not_ready" });
      const asked = readTranslate(raw);
      if (asked === null) return send(res, 400, { code: "bad_request" });
      return await inTurn(res, "translate", asked.direction, asked.max_wait_seconds * 1000, () =>
        runFor(asked.tenant_id, {
          input: composeTranslation(asked),
          model: asked.model,
          schemaPath: TRANSLATE_SCHEMA_PATH,
          timeoutMs: TRANSLATE_TIMEOUT_MS,
          check: checkTranslation,
        }),
      );
    }
    return send(res, 404, { code: "not_found" });
  } catch {
    return send(res, 500, { code: "internal" });
  }
});

server.listen(PORT, "0.0.0.0");
