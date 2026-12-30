/**
 * APIクライアント。
 * アクセストークン（自社ログインのトークン）をAuthorizationヘッダーに自動付与する。
 *
 * 変更履歴:
 *   2026-04-17: デプロイ直後の一時的な 502/503/504 エラーで画面が崩れる問題対策として
 *     GET/HEAD リクエストの自動リトライ（指数バックオフ）を追加
 *   2026-04-28: ApiError クラスを追加し、4xx エラー時の構造化レスポンス
 *     （例: 409 の詳細 dict）を呼び出し側で参照できるようにした（Phase 1-C M-MVP Q9）
 */

export class ApiError extends Error {
  status: number;
  // FastAPI HTTPException が detail に dict を渡した場合の構造化情報
  // 例: 409 で {id, name_ja, blocking_references, detail} を返したいとき
  responseDetail: unknown;

  constructor(message: string, status: number, responseDetail: unknown) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.responseDetail = responseDetail;
  }
}

import i18n from "../i18n";
import { getClientId } from "./realtime/clientId";
import { isDevSession } from "./auth/devSessionSlot";
import { expireSession, getAccessToken, selfRefresh } from "./auth/selfAuth";
import { apiErrorReasonMessage } from "./apiErrorReason";

const API_BASE = "/api/v1";

// リトライ対象のHTTPステータス（一時的なインフラエラー）
const RETRYABLE_STATUS = new Set([502, 503, 504]);
// 最大リトライ回数（GET/HEAD の冪等なリクエストのみ）
const MAX_RETRIES = 3;
// 初回リトライまでの待機時間（ミリ秒）。指数バックオフで 500ms → 1000ms → 2000ms
const BASE_DELAY_MS = 500;
// fetchタイムアウト（ミリ秒）。重いSQLが最適化されたら 10_000 に短縮予定
const FETCH_TIMEOUT_MS = 25_000;
// getAccessToken()（自社の refresh）のタイムアウト（ミリ秒）。
// トークン取得は fetch() の前に呼ばれるため FETCH_TIMEOUT の AbortController に
// 守られない。Promise.race でここでタイムアウトを設けることで永久ペンディングを防ぐ。
const AUTH_TIMEOUT_MS = 10_000;
// Blob取得（CSVエクスポート等）のタイムアウト（ミリ秒）
const BLOB_FETCH_TIMEOUT_MS = 120_000;

async function getAuthHeaders(): Promise<HeadersInit> {
  const token = await Promise.race([
    getAccessToken(),
    new Promise<never>((_, reject) =>
      setTimeout(
        () => reject(new Error(i18n.t("common.authTimeout"))),
        AUTH_TIMEOUT_MS,
      )
    ),
  ]);
  return {
    Authorization: `Bearer ${token}`,
    "Content-Type": "application/json",
    "X-Client-Id": getClientId(),
  };
}

const sleep = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

// 401 がログインの切れた印になる自社 API の口（refresh しない口の中で、画面をログイン画面へ移すもの）
const SESSION_END_PATHS = new Set(["/auth/password/change", "/auth/logout"]);
// ログイン後に使うパスキーの口（登録・一覧・削除）。/auth/ 配下でも 401 では更新を 1 回送る
const REAUTH_AUTH_PREFIXES = ["/auth/passkey/register/", "/auth/passkeys"];

const PASSWORD_CHANGE_PATH = "/password-change";

/**
 * 仮パスワードのままの人は、backend が 403 password_change_required で断る（ADR-1068）。
 * その返事を受けたら変更ページへ移す。今そのページにいるときは移さない（同じページへ何度も移すのを防ぐ）。
 * 返事はそのまま呼び出し側へ返す（ここでは読み取りの複製だけを使う）。
 */
async function moveToPasswordChangeIfRequired(res: Response): Promise<void> {
  if (res.status !== 403 || isDevSession()) return;
  if (window.location.pathname === PASSWORD_CHANGE_PATH) return;
  try {
    const body = (await res.clone().json()) as { detail?: unknown };
    if (body?.detail === "password_change_required") window.location.assign(PASSWORD_CHANGE_PATH);
  } catch {
    // 読めない返事は何もしない
  }
}

/**
 * fetch の 401 を自社ログインの規則で扱う（開発用の偽ログインのときは素通し）。
 * - /auth/ で始まる口の 401 では refresh しない（login・refresh 自身の 401 で往復しないため）。
 *   そのうち password/change・logout の 401 はログインが切れた印なので、セッションを捨てる
 *   パスキーの登録・一覧・削除はログイン後の口なので、ほかの口と同じく更新する
 * - それ以外の口の 401 は refresh を 1 回送り、成功したら元の要求を 1 回だけ送り直す
 *   （401 は backend が処理の前に断った印なので、POST などでも二重にならない）
 * - 送り直しも 401、または refresh が失敗したら、セッションを捨てる（ProtectedRoute がログイン画面へ移す）
 */
async function fetchWithReauth(url: string, init: RequestInit, path: string): Promise<Response> {
  const res = await fetch(url, init);
  await moveToPasswordChangeIfRequired(res);
  if (res.status !== 401 || isDevSession()) return res;

  if (path.startsWith("/auth/") && !REAUTH_AUTH_PREFIXES.some((p) => path.startsWith(p))) {
    if (SESSION_END_PATHS.has(path)) expireSession();
    return res;
  }
  let token: string;
  try {
    token = await selfRefresh();
  } catch {
    expireSession();
    return res;
  }
  const retried = await fetch(url, {
    ...init,
    headers: { ...(init.headers as Record<string, string>), Authorization: `Bearer ${token}` },
  });
  await moveToPasswordChangeIfRequired(retried);
  if (retried.status === 401) expireSession();
  return retried;
}

/** 失敗の応答の detail から ApiError.message を作る（request と requestForm の共通・ADR-1071） */
function errorMessageFromDetail(detail: unknown, status: number): string {
  // 共通の理由コード・「見つからない」のコードなら画面の言語の文、
  // それ以外の文字列ならそのまま、dict なら detail フィールドを優先
  const reasonMessage = apiErrorReasonMessage(detail);
  if (reasonMessage) return reasonMessage;
  if (typeof detail === "string") return detail;
  return (detail as { detail?: string } | null | undefined)?.detail || i18n.t("common.httpError", { status });
}

async function request<T>(
  path: string,
  options: RequestInit = {},
  timeoutMs: number = FETCH_TIMEOUT_MS,
): Promise<T> {
  const headers = await getAuthHeaders();
  const method = (options.method || "GET").toUpperCase();
  // POST/PATCH/PUT/DELETE は二重送信防止のためリトライしない
  const idempotent = method === "GET" || method === "HEAD";
  const maxRetries = idempotent ? MAX_RETRIES : 0;

  let lastError: Error | null = null;

  for (let attempt = 0; attempt <= maxRetries; attempt++) {
    if (attempt > 0) {
      // 指数バックオフ: 500ms, 1000ms, 2000ms
      await sleep(BASE_DELAY_MS * Math.pow(2, attempt - 1));
    }

    const controller = new AbortController();
    const timeoutId = setTimeout(() => controller.abort(), timeoutMs);

    try {
      const res = await fetchWithReauth(
        `${API_BASE}${path}`,
        {
          ...options,
          headers: { ...headers, ...options.headers },
          signal: controller.signal,
        },
        path,
      );

      // 5xx 系の一時エラーはリトライ
      if (RETRYABLE_STATUS.has(res.status) && attempt < maxRetries) {
        lastError = new Error(i18n.t("common.httpError", { status: res.status }));
        continue;
      }

      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        const detail = body?.detail;
        throw new ApiError(errorMessageFromDetail(detail, res.status), res.status, detail);
      }
      if (res.status === 204) return undefined as T;
      return res.json();
    } catch (err) {
      // タイムアウト（AbortError）はリトライせず即座に伝播
      if (err instanceof Error && err.name === "AbortError") throw err;
      // ネットワークエラー（fetch 自体の失敗）はリトライ
      // fetch は TypeError を投げる（例: net::ERR_CONNECTION_REFUSED）
      if (err instanceof TypeError && attempt < maxRetries) {
        lastError = err;
        continue;
      }
      throw err;
    } finally {
      clearTimeout(timeoutId);
    }
  }

  throw lastError || new Error(i18n.t("common.requestFailed"));
}

/**
 * Blob 取得用（CSV エクスポート等）。Authorization ヘッダー付きで Blob を返す。
 * spec.md v1.1 F2 (Sprint 2) で導入。リトライは GET と同じ扱い。
 */
async function requestBlob(path: string): Promise<Blob> {
  const headers = await getAuthHeaders();
  // Blob 取得は Content-Type を勝手に上書きしない（サーバー側の text/csv を尊重）
  const { "Content-Type": _ct, ...authOnly } = headers as Record<string, string>;
  let lastError: Error | null = null;
  for (let attempt = 0; attempt <= MAX_RETRIES; attempt++) {
    if (attempt > 0) {
      await sleep(BASE_DELAY_MS * Math.pow(2, attempt - 1));
    }
    const blobController = new AbortController();
    const blobTimeoutId = setTimeout(() => blobController.abort(), BLOB_FETCH_TIMEOUT_MS);

    try {
      const res = await fetchWithReauth(
        `${API_BASE}${path}`,
        { method: "GET", headers: authOnly, signal: blobController.signal },
        path,
      );
      if (RETRYABLE_STATUS.has(res.status) && attempt < MAX_RETRIES) {
        lastError = new Error(i18n.t("common.httpError", { status: res.status }));
        continue;
      }
      if (!res.ok) {
        const body = await res.text().catch(() => "");
        throw new ApiError(body || i18n.t("common.httpError", { status: res.status }), res.status, body);
      }
      return await res.blob();
    } catch (err) {
      if (err instanceof Error && err.name === "AbortError") throw err;
      if (err instanceof TypeError && attempt < MAX_RETRIES) {
        lastError = err;
        continue;
      }
      throw err;
    } finally {
      clearTimeout(blobTimeoutId);
    }
  }
  throw lastError || new Error(i18n.t("common.blobFetchFailed"));
}

/**
 * multipart/form-data POST（CSV import 等）。
 * fetch に FormData を渡すと boundary 付き Content-Type を自動付与してくれるため、
 * 既存の application/json ヘッダーは上書きする必要がある。
 */
async function requestForm<T>(path: string, body: FormData): Promise<T> {
  const headers = await getAuthHeaders();
  const { "Content-Type": _ct, ...authOnly } = headers as Record<string, string>;
  const res = await fetchWithReauth(
    `${API_BASE}${path}`,
    { method: "POST", headers: authOnly, body },
    path,
  );
  if (!res.ok) {
    const errBody = await res.json().catch(() => ({}));
    const detail = (errBody as { detail?: unknown }).detail;
    throw new ApiError(errorMessageFromDetail(detail, res.status), res.status, detail);
  }
  if (res.status === 204) return undefined as T;
  return res.json();
}

/**
 * JSON を POST して Blob を受け取る（秘書の読み上げ・MP3）。繰り返さない（429・503 を重ねて頼まない）。
 * 待ち時間は呼ぶ側が決める。
 */
async function requestBlobPost(path: string, data: unknown, timeoutMs: number): Promise<Blob> {
  const headers = await getAuthHeaders();
  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const res = await fetchWithReauth(
      `${API_BASE}${path}`,
      { method: "POST", headers, body: JSON.stringify(data), signal: controller.signal },
      path,
    );
    if (!res.ok) {
      const errBody = await res.json().catch(() => ({}));
      const detail = (errBody as { detail?: unknown }).detail;
      throw new ApiError(errorMessageFromDetail(detail, res.status), res.status, detail);
    }
    return await res.blob();
  } finally {
    clearTimeout(timeoutId);
  }
}

export const api = {
  // get と put の待ち時間も delete と同じ形（渡さなければ既定の 25 秒）
  get: <T>(path: string, timeoutMs?: number) => request<T>(path, {}, timeoutMs),
  post: <T>(path: string, data: unknown) =>
    request<T>(path, { method: "POST", body: JSON.stringify(data) }),
  // 待ち時間を呼ぶ側で決める POST（秘書チャットの口など。既定の口の動きは変えない）
  postWithTimeout: <T>(path: string, data: unknown, timeoutMs: number) =>
    request<T>(path, { method: "POST", body: JSON.stringify(data) }, timeoutMs),
  put: <T>(path: string, data: unknown, timeoutMs?: number) =>
    request<T>(path, { method: "PUT", body: JSON.stringify(data) }, timeoutMs),
  patch: <T>(path: string, data: unknown) =>
    request<T>(path, { method: "PATCH", body: JSON.stringify(data) }),
  // 待ち時間は長くかかる口だけ渡す（渡さなければ既定の 25 秒）
  delete: (path: string, timeoutMs?: number) =>
    request<void>(path, { method: "DELETE" }, timeoutMs),
  // spec.md v1.1 F2 (Sprint 2)
  getBlob: (path: string) => requestBlob(path),
  postForm: <T>(path: string, body: FormData) => requestForm<T>(path, body),
  postBlob: (path: string, data: unknown, timeoutMs: number) => requestBlobPost(path, data, timeoutMs),
};
