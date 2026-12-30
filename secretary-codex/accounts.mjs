// ADR-1096 便 C: 会社ごとの ChatGPT のログイン（design.md §5-1・§5-2）。node の標準だけ。
// 共通の auth.json（CODEX_HOME の直下）は動かさない・写さない・消さない。会社の分は CODEX_HOME/tenants/<番号>/。
// 会社の番号・アカウント番号・メール・トークン・コード・アドレス・app-server の出力は記録しない。
import { execFile, spawn } from "node:child_process";
import { createHash, randomBytes } from "node:crypto";
import dns from "node:dns";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import readline from "node:readline";

const MAX_TENANT_ID = 2147483647;
const TENANT_NAME_RE = /^[1-9][0-9]{0,9}$/;
const LEFTOVER_RE = /^\.(pending|removed)-/;
const MAX_LINE_BYTES = 1024 * 1024;
// 控え（app-server が置き場に書く models_cache.json。固定の版 0.162.1 の形）を「今取れた一覧」と認める古さの上限
const MODELS_CACHE_FILE = "models_cache.json";
const MODELS_CACHE_MAX_AGE_MS = 300 * 1000;
const MODELS_MAX_PAGES = 20;
const MODEL_NAME_MAX = 200;

export const isTenantId = (v) => Number.isInteger(v) && v >= 1 && v <= MAX_TENANT_ID;
/** 問い合わせの文字列の番号。違えば null。 */
export const parseTenantId = (s) => (typeof s === "string" && TENANT_NAME_RE.test(s) && isTenantId(Number(s)) ? Number(s) : null);

const plain = (address) => String(address).replace(/^::ffff:/i, "");
/** 相手の住所が、名前引きの答えに含まれるか（IPv4 と IPv4 射影の IPv6 のどちらの形でも比べる）。 */
export function isAllowedPeer(remote, addresses) {
  if (!remote) return false;
  return addresses.some((a) => plain(a.address) === plain(remote));
}

/** 名前引きに失敗した時は拒否する。 */
export async function peerIs(host, remote) {
  try {
    return isAllowedPeer(remote, await dns.promises.lookup(host, { all: true }));
  } catch {
    return false;
  }
}

const readable = (file) => {
  try {
    fs.readFileSync(file);
    return true;
  } catch {
    return false;
  }
};

/** auth.json から ready・last_refresh・アカウントの印だけを取り出す。 */
function describeAuth(file) {
  let text;
  try {
    text = fs.readFileSync(file, "utf8");
  } catch {
    return { ready: false, last_refresh: null, account_mark: "" };
  }
  let value;
  try {
    value = JSON.parse(text);
  } catch {
    value = null;
  }
  const last = value?.last_refresh;
  const account = value?.tokens?.account_id;
  return {
    ready: true,
    last_refresh: typeof last === "string" && last.length <= 64 ? last : null,
    account_mark: typeof account === "string" && account ? createHash("sha256").update(account).digest("hex").slice(0, 8) : "",
  };
}

/** 控えの取得時刻・CLI の版・AI の id の集まりの3つが、今の答えと合う時だけ true（同梱の一覧を「使える」と見せない）。 */
function cacheMatches(home, ids, cliVersion) {
  let cache;
  try {
    cache = JSON.parse(fs.readFileSync(path.join(home, MODELS_CACHE_FILE), "utf8"));
  } catch {
    return false;
  }
  const age = Date.now() - Date.parse(cache?.fetched_at);
  if (!(Math.abs(age) <= MODELS_CACHE_MAX_AGE_MS)) return false;
  if (!cliVersion || cache.client_version !== cliVersion) return false;
  if (!Array.isArray(cache.models)) return false;
  const cached = new Set(cache.models.map((m) => m?.slug));
  const listed = new Set(ids);
  return cached.size === listed.size && [...listed].every((id) => cached.has(id));
}

export function createAccounts({ codexHome, codexArgs, acquire, release, log, startTimeoutMs, ttlMs, maxWaitMs, modelsTimeoutMs, modelRe }) {
  const sharedAuth = path.join(codexHome, "auth.json");
  const tenantsDir = path.join(codexHome, "tenants");
  const tenantDir = (id) => path.join(tenantsDir, String(id));
  const randomName = (kind, id) => path.join(tenantsDir, `.${kind}-${id}-${randomBytes(8).toString("hex")}`);
  const remove = (dir) => {
    try {
      fs.rmSync(dir, { recursive: true, force: true });
    } catch {
      // 残った物は次の起動で消す
    }
  };

  let current = null; // 進行中のログイン（順番待ちを含む）。全体で1件
  const results = new Map(); // 会社の番号 → { status, reported }

  /**
   * 会社の番号の頼みが使う置き場。登録の目印はフォルダそのもので、「無い」の時だけ共通を使う。
   * 返り値: { home, account } か、使えない時は { account? }。
   */
  function resolveHome(tenantId) {
    const dir = tenantDir(tenantId);
    try {
      fs.statSync(dir);
    } catch (e) {
      if (e?.code !== "ENOENT") return {}; // 登録があるか分からないので account を付けない
      return readable(sharedAuth) ? { home: codexHome, account: "shared" } : { account: "shared" };
    }
    return readable(path.join(dir, "auth.json")) ? { home: dir, account: "tenant" } : { account: "tenant" };
  }

  function list() {
    let names = [];
    try {
      names = fs.readdirSync(tenantsDir);
    } catch (e) {
      if (e?.code !== "ENOENT") throw e;
    }
    const accounts = names
      .filter((n) => parseTenantId(n) !== null)
      .map(Number)
      .sort((a, b) => a - b)
      .map((id) => ({ tenant_id: id, ...describeAuth(path.join(tenantDir(id), "auth.json")) }));
    return { accounts, shared: { account_mark: describeAuth(sharedAuth).account_mark } };
  }

  /** 起動の時に、途中で止まった一時の置き場だけを消す。 */
  function cleanupLeftovers() {
    try {
      for (const n of fs.readdirSync(tenantsDir)) if (LEFTOVER_RE.test(n)) remove(path.join(tenantsDir, n));
    } catch {
      // tenants がまだ無い
    }
  }

  // app-server を孫の処理ごと止める
  function signalGroup(child, signal) {
    if (!child.pid) return;
    try {
      process.kill(-child.pid, signal);
    } catch {
      // もう終わっている
    }
  }

  const within = (promise, ms) =>
    new Promise((resolve) => {
      const timer = setTimeout(() => resolve(false), ms);
      promise.then(() => {
        clearTimeout(timer);
        resolve(true);
      });
    });

  /** 終わったことを確かめられたら true。 */
  async function stopProcess(login) {
    signalGroup(login.child, "SIGTERM");
    const exited = await within(login.closed, 2000);
    signalGroup(login.child, "SIGKILL"); // 残った孫
    return exited || within(login.closed, 3000);
  }

  /** ログインを終える。status が null なら取り消し（結果を残さない）。 */
  function finish(login, status) {
    if (login.done) return login.cleanup;
    login.done = true;
    clearTimeout(login.startTimer);
    clearTimeout(login.ttlTimer);
    login.abort.abort();
    if (current === login) current = null;
    if (status === null) results.delete(login.tenantId);
    else results.set(login.tenantId, { status, reported: false });
    login.answer(null);
    login.cleanup = stopProcess(login).then(() => {
      remove(login.dir);
      remove(login.tmp);
    });
    return login.cleanup;
  }

  /** 会社の置き場へ入れる。同じボリュームの中の rename だけで行う。 */
  function install(login) {
    const source = path.join(login.dir, "auth.json");
    if (!fs.statSync(source).isFile()) throw new Error("no auth");
    fs.readFileSync(source);
    fs.chmodSync(source, 0o600);
    const target = tenantDir(login.tenantId);
    try {
      fs.statSync(target);
    } catch (e) {
      if (e?.code !== "ENOENT") throw e;
      // 初めての会社: 目印（フォルダ）と中身が同時にできるように、フォルダごと rename する
      const staging = randomName("pending", login.tenantId);
      fs.mkdirSync(staging, { mode: 0o700 });
      try {
        fs.chmodSync(staging, 0o700);
        fs.renameSync(source, path.join(staging, "auth.json"));
        fs.renameSync(staging, target);
      } finally {
        remove(staging);
      }
      return;
    }
    // 前のログインの控えを、新しいログインの物と取り違えない
    fs.rmSync(path.join(target, MODELS_CACHE_FILE), { force: true });
    fs.renameSync(source, path.join(target, "auth.json"));
  }

  async function commit(login) {
    login.succeeded = true; // この後の app-server の終了は失敗にしない
    clearTimeout(login.ttlTimer);
    const exited = await stopProcess(login);
    if (login.done) return;
    if (!exited) return void finish(login, "failed");
    const arrived = Date.now();
    const turn = await acquire("account", maxWaitMs, null, login.abort.signal);
    const waitSeconds = (Date.now() - arrived) / 1000;
    const entry = { kind: "account", direction: "login", waitSeconds, seconds: 0, blockedBy: null };
    if (login.done) {
      if (turn === "ok") release();
      return;
    }
    if (turn !== "ok") {
      log({ ...entry, code: "busy" });
      return void finish(login, "failed");
    }
    try {
      install(login);
      log({ ...entry, code: "ok" });
      finish(login, "completed");
    } catch {
      log({ ...entry, code: "failed" });
      finish(login, "failed");
    } finally {
      release();
    }
  }

  // app-server の1行（固定の版 0.162.1 の形）。違う形は失敗にする。
  function onLine(login, line) {
    if (login.done || line.length > MAX_LINE_BYTES) return;
    let m;
    try {
      m = JSON.parse(line);
    } catch {
      return void finish(login, "failed");
    }
    if (m === null || typeof m !== "object") return void finish(login, "failed");
    const write = (v) => login.child.stdin.write(`${JSON.stringify(v)}\n`);
    if (m.method === "account/login/completed") {
      const p = m.params;
      if (!login.loginId || (p?.loginId != null && p.loginId !== login.loginId)) return;
      if (p?.success !== true) return void finish(login, "failed");
      if (!login.succeeded) commit(login).catch(() => finish(login, "failed"));
      return;
    }
    if (m.method !== undefined) return; // ほかの知らせは読まない
    if (m.id === 1) {
      if (!m.result) return void finish(login, "failed");
      write({ method: "initialized" });
      write({ id: 2, method: "account/login/start", params: { type: "chatgptDeviceCode" } });
      return;
    }
    if (m.id !== 2) return;
    const r = m.result;
    const short = (v, max) => typeof v === "string" && v.length > 0 && v.length <= max;
    if (r?.type !== "chatgptDeviceCode" || !short(r.loginId, 200) || !short(r.userCode, 64) || !short(r.verificationUrl, 500) || !r.verificationUrl.startsWith("https://")) {
      return void finish(login, "failed");
    }
    login.loginId = r.loginId;
    clearTimeout(login.startTimer);
    login.ttlTimer = setTimeout(() => finish(login, "expired"), ttlMs);
    login.answer({ verification_url: r.verificationUrl, user_code: r.userCode });
  }

  /** 返り値: { status, body } */
  async function start(tenantId) {
    if (current) return { status: 409, body: { code: "login_in_progress" } };
    const failed = { status: 502, body: { code: "login_failed" } };
    let dir;
    let tmp;
    let child;
    try {
      fs.mkdirSync(tenantsDir, { recursive: true, mode: 0o700 });
      fs.chmodSync(tenantsDir, 0o700);
      dir = randomName("pending", tenantId);
      fs.mkdirSync(dir, { mode: 0o700 });
      fs.chmodSync(dir, 0o700);
      tmp = fs.mkdtempSync(path.join(os.tmpdir(), "sec-"));
      child = spawn("codex", ["app-server", ...codexArgs], {
        cwd: tmp,
        env: { PATH: process.env.PATH, CODEX_HOME: dir, HOME: tmp }, // 親の環境を丸ごと渡さない
        shell: false,
        detached: true,
        stdio: ["pipe", "pipe", "ignore"],
      });
    } catch {
      if (dir) remove(dir);
      if (tmp) remove(tmp);
      results.set(tenantId, { status: "failed", reported: false });
      return failed;
    }
    const login = { tenantId, dir, tmp, child, abort: new AbortController(), done: false, succeeded: false, loginId: null };
    const answered = new Promise((resolve) => (login.answer = resolve));
    login.closed = new Promise((resolve) => {
      child.on("close", resolve);
      child.on("error", resolve);
    });
    current = login;
    results.delete(tenantId);
    login.startTimer = setTimeout(() => finish(login, "failed"), startTimeoutMs);
    readline.createInterface({ input: child.stdout }).on("line", (line) => onLine(login, line));
    login.closed.then(() => {
      // 完了の合図の行を読み切ってから判断する
      setImmediate(() => {
        if (!login.succeeded) finish(login, "failed");
      });
    });
    child.stdin.on("error", () => {});
    child.stdin.write(`${JSON.stringify({ id: 1, method: "initialize", params: { clientInfo: { name: "secretary-codex", version: "1" } } })}\n`);
    const answer = await answered;
    if (answer === null) return failed;
    return { status: 200, body: { status: "pending", ...answer, expires_in_seconds: Math.round(ttlMs / 1000) } };
  }

  function status(tenantId) {
    if (current?.tenantId === tenantId) return { status: "pending" };
    const result = results.get(tenantId);
    if (!result) return { status: "none" };
    if (result.status !== "completed") return { status: result.status };
    const newly = !result.reported;
    result.reported = true;
    return { status: "completed", newly_completed: newly };
  }

  async function cancel(tenantId) {
    if (current?.tenantId === tenantId) await finish(current, null);
    else results.delete(tenantId);
    return { status: "none" };
  }

  /** 解除。頼んだ側が切れても、順番が来たら最後まで行う。返り値: { status, body } */
  async function logout(tenantId) {
    const arrived = Date.now();
    const turn = await acquire("account", maxWaitMs, null);
    const entry = { kind: "account", direction: "logout", waitSeconds: (Date.now() - arrived) / 1000, seconds: 0, blockedBy: null };
    if (turn !== "ok") {
      log({ ...entry, code: "busy" });
      return { status: 429, body: { code: "busy" } };
    }
    const removed = randomName("removed", tenantId);
    let found = true;
    try {
      // 進行中のログインも止める（順番を待っている入れ替えは、後から置き場を作らない）
      if (current?.tenantId === tenantId) finish(current, null);
      results.delete(tenantId);
      try {
        fs.renameSync(tenantDir(tenantId), removed);
      } catch (e) {
        if (e?.code !== "ENOENT") throw e;
        found = false;
      }
    } catch {
      log({ ...entry, code: "failed" });
      return { status: 500, body: { code: "internal" } };
    } finally {
      release();
    }
    if (found) remove(removed);
    log({ ...entry, code: "ok" });
    return { status: 200, body: { removed: found } };
  }

  /** 動いている CLI の版（"codex-cli 0.162.1" の番号）。読めなければ null。 */
  const cliVersion = () =>
    new Promise((resolve) => {
      execFile("codex", ["--version"], { env: { PATH: process.env.PATH }, timeout: 5000 }, (error, stdout) => {
        resolve(error ? null : (/\d+\.\d+\.\d+/.exec(String(stdout))?.[0] ?? null));
      });
    });

  /** app-server に account/read と model/list を頼み、必ず止める。取れなければ null。返り値の中にメール・札は持たない。 */
  async function askModels(home) {
    let tmp;
    let child;
    try {
      tmp = fs.mkdtempSync(path.join(os.tmpdir(), "sec-"));
      child = spawn("codex", ["app-server", ...codexArgs], {
        cwd: tmp,
        env: { PATH: process.env.PATH, CODEX_HOME: home, HOME: tmp },
        shell: false,
        detached: true,
        stdio: ["pipe", "pipe", "ignore"],
      });
    } catch {
      if (tmp) remove(tmp);
      return null;
    }
    const closed = new Promise((resolve) => {
      child.on("close", resolve);
      child.on("error", resolve);
    });
    const write = (v) => child.stdin.write(`${JSON.stringify(v)}\n`);
    const rows = [];
    let plan = null;
    let pages = 0;
    let timer;
    const answer = await new Promise((resolve) => {
      timer = setTimeout(() => resolve(null), modelsTimeoutMs);
      closed.then(() => setImmediate(() => resolve(null)));
      const askPage = (cursor) => write({ id: 3, method: "model/list", params: cursor ? { includeHidden: true, cursor } : { includeHidden: true } });
      readline.createInterface({ input: child.stdout }).on("line", (line) => {
        if (line.length > MAX_LINE_BYTES) return resolve(null);
        let m;
        try {
          m = JSON.parse(line);
        } catch {
          return resolve(null);
        }
        if (m === null || typeof m !== "object") return resolve(null);
        if (m.method !== undefined) return; // 知らせは読まない
        if (m.id === 1) {
          if (!m.result) return resolve(null);
          write({ method: "initialized" });
          write({ id: 2, method: "account/read", params: { refreshToken: false } }); // 札の更新は頼まない
        } else if (m.id === 2) {
          // 契約の種類だけを取り出す。読めなくても一覧は確かめられる
          const value = m.result?.account?.planType;
          plan = typeof value === "string" && value.length <= 64 ? value : null;
          askPage(null);
        } else if (m.id === 3) {
          const data = m.result?.data;
          if (!Array.isArray(data) || !data.every((x) => typeof x?.id === "string" && typeof x?.hidden === "boolean")) return resolve(null);
          for (const x of data) {
            const name = typeof x.displayName === "string" && x.displayName && x.displayName.length <= MODEL_NAME_MAX ? x.displayName : x.id;
            rows.push({ id: x.id, name, hidden: x.hidden });
          }
          const next = m.result.nextCursor;
          if (next === null || next === undefined) return resolve({ plan, rows });
          pages += 1;
          if (typeof next !== "string" || pages >= MODELS_MAX_PAGES) return resolve(null);
          askPage(next);
        }
      });
      child.stdin.on("error", () => {});
      write({ id: 1, method: "initialize", params: { clientInfo: { name: "secretary-codex", version: "1" } } });
    });
    clearTimeout(timer);
    await stopProcess({ child, closed });
    remove(tmp);
    return answer;
  }

  /**
   * 会社の置き場（無ければ共通）のログインで使える AI。順番を取った後に呼ぶ。返り値: { status, body }
   * 同梱の一覧（取得に失敗した時に CLI が返す物）は、控えの3条件で見分けて返さない。
   */
  async function models(tenantId) {
    const { home, account } = resolveHome(tenantId);
    if (!home) return { status: 503, body: { code: "not_ready", account } };
    const unknown = { status: 503, body: { code: "models_unknown", account } };
    const version = await cliVersion();
    const answer = await askModels(home);
    if (answer === null || !cacheMatches(home, answer.rows.map((r) => r.id), version)) return unknown;
    return { status: 200, body: { account, plan: answer.plan, models: answer.rows.filter((r) => modelRe.test(r.id)) } };
  }

  return { resolveHome, list, cleanupLeftovers, start, status, cancel, logout, models };
}
