/**
 * API連携 > AI アカウント（ADR-1096・docs/handoff/ai-tenant-accounts/design.md §6-1。鍵のカードは Gemini と OpenAI API、
 * 月額の ChatGPT は対象の会社だけ）。
 *
 * 会社の鍵を登録・確かめ・削除する。Gemini は鍵が無い会社は全社共通の鍵で動く。OpenAI API に共通の鍵は無い。
 * 鍵の値はサーバーから返らない（末尾4字だけ）。権限の無い人には読むだけで出す。
 * ChatGPT は、アドレスと短いコードを出して本人がログインし、画面は状態を3秒おきに確かめる（閉じたら止める）。
 * ChatGPT の欄は、ログインで使える AI と契約の種類も出す（chatgpt-model-select の design.md §5）。
 * 一覧は取るのが重いので画面の本体と別に取り、5分覚える（取れなかった答えは覚えない）。ログインの登録・解除の後は取り直す。
 * 一番上は AI の使い所の表（AiUsesSection）。
 */

import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { api, ApiError } from "../../lib/api";
import { useApiQuery, useInvalidateApi, useResetApi } from "../../lib/query/apiQuery";
import type { components } from "../../api/generated/schema";
import { PageLayout } from "../../components/PageLayout";
import { Badge } from "../../components/Badge";
import type { BadgeProps } from "../../components/Badge";
import { Button } from "../../components/Button";
import { ButtonLink } from "../../components/ButtonLink";
import ConfirmModal from "../../components/ConfirmModal";
import { TextFieldControl } from "../../components/TextField";
import { LoadingBlock } from "../../components/loading";
import { SectionCard } from "../../components/SectionCard";
import { Stack } from "../../components/Stack";
import AiUsesSection from "./AiUsesSection";
import type { ModelsView } from "./AiUsesSection";

type AiAccounts = components["schemas"]["AiAccountsOut"];
type KeyStatus = components["schemas"]["AiKeyStatusOut"];
type ChatgptStatus = components["schemas"]["AiChatgptStatusOut"];
type LoginStart = components["schemas"]["AiChatgptLoginStartOut"];
type LoginState = components["schemas"]["AiChatgptLoginStatusOut"]["status"];
type Action = "save" | "test" | "delete";

const PATH = "/integrations/ai";
const CHATGPT_PATH = `${PATH}/chatgpt`;
const LOGIN_PATH = `${CHATGPT_PATH}/login`;
const POLL_MS = 3000;
// サーバーは容器の解除を100秒まで待つ
const LOGOUT_TIMEOUT_MS = 110_000;
// サーバーは容器の一覧を30秒まで待つ
const MODELS_PATH = `${CHATGPT_PATH}/models`;
const MODELS_TIMEOUT_MS = 40_000;
const MODELS_STALE_MS = 5 * 60 * 1000;
const MODELS_CACHE = "ai-chatgpt-models";

/** 契約の種類（ログインの札の値）→ 文言キー。知らない値は「その他」 */
const PLAN_KEYS: Record<string, string> = {
  free: "aiAccounts.planFree",
  go: "aiAccounts.planGo",
  plus: "aiAccounts.planPlus",
  pro: "aiAccounts.planPro",
  team: "aiAccounts.planTeam",
  business: "aiAccounts.planBusiness",
  enterprise: "aiAccounts.planEnterprise",
  edu: "aiAccounts.planEdu",
};
// ログインの画面を開いてよい相手（その下の名前を含む）
const LOGIN_HOSTS = ["openai.com", "chatgpt.com"];

/** サーバーの合図（detail.code）→ 文言キー */
const ERROR_KEYS: Record<string, string> = {
  key_rejected: "aiAccounts.errorKeyRejected",
  model_unavailable: "aiAccounts.errorModelUnavailable",
  verify_unreachable: "aiAccounts.errorUnreachable",
  invalid_key_format: "aiAccounts.errorKeyFormat",
  rate_limited: "aiAccounts.errorRateLimited",
  key_missing: "aiAccounts.errorKeyMissing",
  key_in_use: "aiAccounts.errorKeyInUse",
};

/** ChatGPT のログインの合図 → 文言キー */
const CHATGPT_ERROR_KEYS: Record<string, string> = {
  login_in_progress: "aiAccounts.chatgptInProgress",
  login_failed: "aiAccounts.chatgptFailed",
  not_ready: "aiAccounts.chatgptNotReady",
  rate_limited: "aiAccounts.errorRateLimited",
  busy: "aiAccounts.chatgptBusy",
  timeout: "aiAccounts.chatgptTimeout",
};

/** 確かめが pending 以外になった時の文。成功だけ notice */
const LOGIN_END: Record<Exclude<LoginState, "pending">, { notice?: string; error?: string }> = {
  completed: { notice: "aiAccounts.chatgptRegistered" },
  failed: { error: "aiAccounts.chatgptFailed" },
  expired: { error: "aiAccounts.chatgptExpired" },
  none: { error: "aiAccounts.chatgptRestart" },
};

/** 容器の状態 → 札。「登録済み」は動くことまで確かめたものではない */
const CHATGPT_STATES: Record<ChatgptStatus["state"], { key: string; variant: BadgeProps["variant"] }> = {
  own: { key: "aiAccounts.chatgptStateOwn", variant: "success" },
  own_unready: { key: "aiAccounts.chatgptStateOwnUnready", variant: "warning" },
  shared: { key: "aiAccounts.chatgptStateShared", variant: "neutral" },
  none: { key: "aiAccounts.chatgptStateNone", variant: "neutral" },
  unknown: { key: "aiAccounts.chatgptStateUnknown", variant: "warning" },
};

/** AI ごとのカードの違い（文言キーと id） */
const CARDS = {
  gemini: {
    titleKey: "aiAccounts.geminiTitle",
    hintKey: "aiAccounts.hint",
    keyLabelKey: "aiAccounts.keyLabel",
    inputId: "ai-gemini-key",
    deleteTitleKey: "aiAccounts.deleteTitle",
    deleteMessageKey: "aiAccounts.deleteMessage",
    deletedKey: "aiAccounts.deleted",
  },
  openai: {
    titleKey: "aiAccounts.openaiTitle",
    hintKey: "aiAccounts.openaiHint",
    keyLabelKey: "aiAccounts.openaiKeyLabel",
    inputId: "ai-openai-key",
    deleteTitleKey: "aiAccounts.openaiDeleteTitle",
    deleteMessageKey: "aiAccounts.openaiDeleteMessage",
    deletedKey: "aiAccounts.openaiDeleted",
  },
} as const;

function codeOf(err: unknown): string | null {
  if (!(err instanceof ApiError)) return null;
  const code = (err.responseDetail as { code?: unknown } | null | undefined)?.code;
  return typeof code === "string" ? code : null;
}

function errorKeyOf(err: unknown): string {
  if (err instanceof Error && err.name === "AbortError") return "aiAccounts.errorUnreachable";
  const code = codeOf(err);
  return code && code in ERROR_KEYS ? ERROR_KEYS[code] : "common.operationError";
}

/** timeoutKey は画面側の時間切れ（AbortError）の時の文。操作ごとに違う */
function chatgptErrorKeyOf(err: unknown, timeoutKey: string): string {
  if (err instanceof Error && err.name === "AbortError") return timeoutKey;
  const code = codeOf(err);
  return code && code in CHATGPT_ERROR_KEYS ? CHATGPT_ERROR_KEYS[code] : "common.operationError";
}

/** https で、相手が openai.com か chatgpt.com（その下の名前を含む）の時だけ開ける */
function isLoginUrl(value: string): boolean {
  if (!value.startsWith("https://")) return false;
  try {
    const { hostname } = new URL(value);
    return LOGIN_HOSTS.some((host) => hostname === host || hostname.endsWith(`.${host}`));
  } catch {
    return false;
  }
}

/** 残り時間（分:秒） */
function formatRemaining(seconds: number): string {
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
}

function KeyCard({
  provider,
  status,
  canManage,
}: {
  provider: keyof typeof CARDS;
  status: KeyStatus;
  canManage: boolean;
}) {
  const { t } = useTranslation();
  const invalidate = useInvalidateApi();
  const [apiKey, setApiKey] = useState("");
  const [busy, setBusy] = useState<Action | null>(null);
  const [errorKey, setErrorKey] = useState<string | null>(null);
  const [noticeKey, setNoticeKey] = useState<string | null>(null);
  const [confirming, setConfirming] = useState(false);
  const card = CARDS[provider];
  const keyPath = `${PATH}/keys/${provider}`;
  const own = status.source === "own";

  const run = async (action: Action, call: () => Promise<unknown>, doneKey: string) => {
    setBusy(action);
    setErrorKey(null);
    setNoticeKey(null);
    try {
      await call();
      if (action === "save") setApiKey("");
      setNoticeKey(doneKey);
    } catch (e) {
      setErrorKey(errorKeyOf(e));
    } finally {
      // 失敗しても読み直す（途中で応答が切れた時に画面と実物がずれないように）
      await invalidate(["integrations", "ai"]);
      setBusy(null);
    }
  };

  return (
    <SectionCard title={t(card.titleKey)}>
      <p>
        <Badge variant={own ? (status.hint ? "success" : "warning") : "neutral"}>
          {own
            ? status.hint
              ? t("aiAccounts.statusOwn", { hint: status.hint })
              : t("aiAccounts.statusOwnUnreadable")
            : status.source === "none"
              ? t("aiAccounts.statusNone")
              : t("aiAccounts.statusShared")}
        </Badge>
      </p>
      <p className="form-hint">{t(card.hintKey)}</p>
      <p className="form-hint">{t("aiAccounts.dataHandling")}</p>

      {canManage ? (
        <>
          <div className="form-group">
            <label htmlFor={card.inputId}>{t(card.keyLabelKey)}</label>
            <TextFieldControl
              id={card.inputId}
              type="password"
              value={apiKey}
              autoComplete="new-password"
              onChange={(e) => setApiKey(e.target.value)}
            />
          </div>
          <div className="form-actions">
            {noticeKey && <p className="success-message">{t(noticeKey)}</p>}
            {own && (
              <>
                <Button variant="secondary" size="md" disabled={busy !== null} onClick={() => setConfirming(true)}>
                  {t("aiAccounts.delete")}
                </Button>
                <Button
                  variant="secondary"
                  size="md"
                  loading={busy === "test"}
                  disabled={busy !== null}
                  onClick={() => run("test", () => api.post(`${keyPath}/test`, {}), "aiAccounts.tested")}
                >
                  {t("aiAccounts.test")}
                </Button>
              </>
            )}
            <Button
              variant="primary"
              size="md"
              loading={busy === "save"}
              disabled={busy !== null || apiKey.trim() === ""}
              onClick={() => run("save", () => api.put(keyPath, { api_key: apiKey }), "aiAccounts.saved")}
            >
              {t("aiAccounts.save")}
            </Button>
          </div>
        </>
      ) : (
        <p className="form-hint">{t("aiAccounts.readOnly")}</p>
      )}

      {errorKey && <p className="error-message">{t(errorKey)}</p>}

      <ConfirmModal
        open={confirming}
        title={t(card.deleteTitleKey)}
        message={t(card.deleteMessageKey)}
        confirmLabel={t("aiAccounts.delete")}
        danger
        onCancel={() => setConfirming(false)}
        onConfirm={() => {
          setConfirming(false);
          void run("delete", () => api.delete(keyPath), card.deletedKey);
        }}
      />
    </SectionCard>
  );
}

/** 開いたログインの手続き。アドレスとコードは画面の中だけに持つ */
type Attempt = LoginStart & { deadline: number };

/** 契約の種類と使える AI。今の担当で一覧に無い物（理由つき）は数えない */
function ChatgptModels({ view }: { view: ModelsView }) {
  const { t } = useTranslation();
  if (view.status === "off") return null;
  if (view.status === "loading") return <LoadingBlock inline size="sm" label={t("aiAccounts.chatgptModelsLoading")} />;
  if (view.status === "unavailable") return <p className="form-hint">{t("aiAccounts.chatgptModelsUnavailable")}</p>;

  const { plan } = view.data;
  const planKey = plan === null ? "aiAccounts.planUnknown" : (PLAN_KEYS[plan] ?? "aiAccounts.planOther");
  // 使い所の順（翻訳が先）に、同じ AI は1回だけ
  const usable = new Map<string, { name: string; verified: boolean }>();
  for (const choice of view.data.uses.flatMap((u) => u.choices)) {
    if (choice.reason === null && !usable.has(choice.model)) usable.set(choice.model, choice);
  }

  return (
    <>
      <p>{t("aiAccounts.chatgptPlan", { plan: t(planKey) })}</p>
      <p className="form-hint">{t("aiAccounts.chatgptPlanNote")}</p>
      <p>{t("aiAccounts.chatgptModels")}</p>
      <ul>
        {[...usable].map(([model, ai]) => (
          <li key={model}>{ai.verified ? ai.name : t("aiAccounts.modelUnverified", { ai: ai.name })}</li>
        ))}
      </ul>
    </>
  );
}

function ChatgptCard({
  status,
  canManage,
  models,
}: {
  status: ChatgptStatus;
  canManage: boolean;
  models: ModelsView;
}) {
  const { t } = useTranslation();
  const invalidate = useInvalidateApi();
  const reset = useResetApi();
  const [pending, setPending] = useState(status.login_pending);
  const [attempt, setAttempt] = useState<Attempt | null>(null);
  const [now, setNow] = useState(() => Date.now());
  const [busy, setBusy] = useState<"start" | "cancel" | "remove" | null>(null);
  const [errorKey, setErrorKey] = useState<string | null>(null);
  const [pollErrorKey, setPollErrorKey] = useState<string | null>(null);
  const [noticeKey, setNoticeKey] = useState<string | null>(null);
  const [confirming, setConfirming] = useState(false);
  const registered = status.state === "own" || status.state === "own_unready";
  const current = CHATGPT_STATES[status.state];

  const reload = () => invalidate(["integrations", "ai"]);

  const endLogin = () => {
    setPending(false);
    setAttempt(null);
    setPollErrorKey(null);
  };

  const showEnd = (state: Exclude<LoginState, "pending">) => {
    setNoticeKey(LOGIN_END[state].notice ?? null);
    setErrorKey(LOGIN_END[state].error ?? null);
  };

  // 手続きの途中だけ、前の確かめが返ってから3秒後に次を確かめる。画面を閉じたら止める
  useEffect(() => {
    if (!pending) return;
    let stopped = false;
    let timer: number;
    const check = async () => {
      try {
        const answer = await api.get<{ status: LoginState }>(LOGIN_PATH);
        if (stopped) return;
        setPollErrorKey(null);
        if (answer.status !== "pending") {
          setPending(false);
          setAttempt(null);
          setNoticeKey(LOGIN_END[answer.status].notice ?? null);
          setErrorKey(LOGIN_END[answer.status].error ?? null);
          if (answer.status === "completed") void reset([MODELS_CACHE]);
          void invalidate(["integrations", "ai"]);
          return;
        }
      } catch (e) {
        if (stopped) return;
        setPollErrorKey(chatgptErrorKeyOf(e, "aiAccounts.chatgptCheckTimeout"));
      }
      timer = window.setTimeout(check, POLL_MS);
    };
    timer = window.setTimeout(check, POLL_MS);
    return () => {
      stopped = true;
      window.clearTimeout(timer);
    };
  }, [pending, invalidate, reset]);

  // 残り時間の表示
  useEffect(() => {
    if (!attempt) return;
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [attempt]);

  const cancelRequest = () => api.post<{ status: LoginState }>(`${LOGIN_PATH}/cancel`, {});

  /** 自社の手続きが進行中か。読めない時は false */
  const isLoginPending = () =>
    api.get<{ status: LoginState }>(LOGIN_PATH).then(
      (answer) => answer.status === "pending",
      () => false,
    );

  const start = async () => {
    setBusy("start");
    setErrorKey(null);
    setNoticeKey(null);
    try {
      const answer = await api.post<LoginStart>(LOGIN_PATH, {});
      if (!isLoginUrl(answer.verification_url)) {
        setErrorKey("aiAccounts.chatgptUnsafeUrl");
        // 使わないログインは残さない（消せなくても期限で消える）
        await cancelRequest().catch(() => undefined);
        return;
      }
      const startedAt = Date.now();
      setNow(startedAt);
      setAttempt({ ...answer, deadline: startedAt + answer.expires_in_seconds * 1000 });
      setPending(true);
    } catch (e) {
      // 返事だけが届かなかった時と 409 は、自社の手続きが進行中のことがある。その時は取り消せる形にする
      if ((!(e instanceof ApiError) || e.status === 409) && (await isLoginPending())) {
        setPending(true);
        return;
      }
      setErrorKey(chatgptErrorKeyOf(e, "aiAccounts.chatgptStartTimeout"));
    } finally {
      setBusy(null);
    }
  };

  const cancel = async () => {
    setBusy("cancel");
    setErrorKey(null);
    setNoticeKey(null);
    setPending(false); // 取り消しの間は確かめない
    try {
      const answer = await cancelRequest();
      endLogin();
      // 取り消す前にログインが終わっていた時は、登録できている
      if (answer.status === "completed") {
        showEnd("completed");
        void reset([MODELS_CACHE]);
      } else setNoticeKey("aiAccounts.chatgptCanceled");
    } catch (e) {
      setPending(true);
      setErrorKey(chatgptErrorKeyOf(e, "aiAccounts.chatgptCancelTimeout"));
    } finally {
      await reload();
      setBusy(null);
    }
  };

  const remove = async () => {
    setBusy("remove");
    setErrorKey(null);
    setNoticeKey(null);
    endLogin(); // 解除は進行中のログインも止める
    try {
      await api.delete(CHATGPT_PATH, LOGOUT_TIMEOUT_MS);
      setNoticeKey("aiAccounts.chatgptRemoved");
    } catch (e) {
      setErrorKey(chatgptErrorKeyOf(e, "aiAccounts.chatgptTimeout"));
    } finally {
      // 途中で切れても実物を読み直して出す
      void reset([MODELS_CACHE]);
      await reload();
      setBusy(null);
    }
  };

  const remaining = attempt ? Math.max(0, Math.ceil((attempt.deadline - now) / 1000)) : 0;

  return (
    <SectionCard title={t("aiAccounts.chatgptTitle")}>
      <p>
        <Badge variant={current.variant}>{t(current.key)}</Badge>
      </p>
      {status.same_as_shared && <p className="form-hint">{t("aiAccounts.chatgptSameAsShared")}</p>}
      <p className="form-hint">{t("aiAccounts.chatgptHint")}</p>
      <p className="form-hint">{t("aiAccounts.dataHandling")}</p>
      <ChatgptModels view={models} />

      {canManage ? (
        <>
          {attempt && (
            <div className="form-group">
              <ButtonLink
                variant="secondary"
                href={attempt.verification_url}
                target="_blank"
                rel="noopener noreferrer"
              >
                {t("aiAccounts.chatgptOpen")}
              </ButtonLink>
              <p>{t("aiAccounts.chatgptCode")}</p>
              <p>
                <strong>{attempt.user_code}</strong>
              </p>
              <p className="form-hint">
                {t("aiAccounts.chatgptRemaining", { time: formatRemaining(remaining) })}
              </p>
            </div>
          )}
          {pending && !attempt && <p>{t("aiAccounts.chatgptPending")}</p>}
          {busy === "remove" && <p className="form-hint">{t("aiAccounts.chatgptRemoving")}</p>}
          <div className="form-actions">
            {noticeKey && <p className="success-message">{t(noticeKey)}</p>}
            {registered && (
              <Button
                variant="secondary"
                size="md"
                loading={busy === "remove"}
                disabled={busy !== null}
                onClick={() => setConfirming(true)}
              >
                {t("aiAccounts.chatgptRemove")}
              </Button>
            )}
            {pending || busy === "cancel" ? (
              <Button variant="secondary" size="md" loading={busy === "cancel"} disabled={busy !== null} onClick={cancel}>
                {t("aiAccounts.chatgptCancel")}
              </Button>
            ) : (
              <Button variant="primary" size="md" loading={busy === "start"} disabled={busy !== null} onClick={start}>
                {t("aiAccounts.chatgptLogin")}
              </Button>
            )}
          </div>
        </>
      ) : (
        <p className="form-hint">{t("aiAccounts.readOnly")}</p>
      )}

      {errorKey && <p className="error-message">{t(errorKey)}</p>}
      {pollErrorKey && <p className="error-message">{t(pollErrorKey)}</p>}

      <ConfirmModal
        open={confirming}
        title={t("aiAccounts.chatgptRemoveTitle")}
        message={t("aiAccounts.chatgptRemoveMessage")}
        confirmLabel={t("aiAccounts.chatgptRemove")}
        danger
        onCancel={() => setConfirming(false)}
        onConfirm={() => {
          setConfirming(false);
          void remove();
        }}
      />
    </SectionCard>
  );
}

export default function AiAccountsPage() {
  const { t } = useTranslation();
  const query = useApiQuery<AiAccounts>(PATH);
  const data = query.data;

  // 一覧は管理者が、ログインが使える状態の時だけ取りに行く
  const listable = !!data?.can_manage && (data.chatgpt?.state === "own" || data.chatgpt?.state === "shared");
  const modelsQuery = useApiQuery<components["schemas"]["AiChatgptModelsOut"]>(MODELS_PATH, {
    enabled: listable,
    timeoutMs: MODELS_TIMEOUT_MS,
    // 取れなかった答えは覚えない（開き直すと取り直す）
    staleTime: (answer) => (answer?.available ? MODELS_STALE_MS : 0),
    cacheName: MODELS_CACHE,
  });
  const listed = modelsQuery.data;
  const models: ModelsView = !listable
    ? { status: "off" }
    : listed?.available
      ? { status: "ready", data: listed }
      : !modelsQuery.isFetching && (listed || modelsQuery.isError)
        ? { status: "unavailable" }
        : { status: "loading" };

  return (
    <PageLayout navKey="nav.integrationAi" subtitleKey="aiAccounts.subtitle">
      {query.isError && !data && <p className="error-message">{t("aiAccounts.loadError")}</p>}
      {query.isPending && !query.isError && <LoadingBlock />}

      {data && data.gemini && (
        <Stack gap="4">
          <AiUsesSection data={data} models={models} />

          <KeyCard provider="gemini" status={data.gemini} canManage={data.can_manage} />
          {/* 古いサーバーの答えには openai の欄が無い（配備の途中） */}
          {data.openai && <KeyCard provider="openai" status={data.openai} canManage={data.can_manage} />}
          {/* 月額の対象でない会社と古いサーバーには chatgpt の欄が無い */}
          {data.chatgpt && <ChatgptCard status={data.chatgpt} canManage={data.can_manage} models={models} />}
        </Stack>
      )}
    </PageLayout>
  );
}
