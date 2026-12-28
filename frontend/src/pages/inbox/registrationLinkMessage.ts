import type { i18n as I18nInstance } from "i18next";

/** 発行できるリンクの種類（backend の POST /registration-tokens の type と同じ） */
export type RegistrationLinkType = "register" | "add_address" | "change_billing";

/** 返信欄へ入れた結果。cannot_send は送れない会話、not_now は送信中・画像あり・確認画面・読み込み中・別の人の会話 */
export type RegistrationLinkInsertResult = "inserted" | "cannot_send" | "not_now";

const MESSAGE_KEYS: Record<RegistrationLinkType, string> = {
  register: "registration.linkMessage.register",
  add_address: "registration.linkMessage.addAddress",
  change_billing: "registration.linkMessage.changeBilling",
};

/**
 * 返信欄に入れる案内の文を作る。文は文言ファイルだけに置く。
 * 言語は相手に合わせる。「自動」は送信前の確認（ADR-142）と同じく日本語以外として扱い、英語にする。
 */
export function buildRegistrationLinkMessage(
  i18n: Pick<I18nInstance, "getFixedT">,
  type: RegistrationLinkType,
  url: string,
  recipientLanguage: "auto" | "ja" | "en",
): string {
  return i18n.getFixedT(recipientLanguage === "ja" ? "ja" : "en")(MESSAGE_KEYS[type], { url });
}
