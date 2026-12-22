/**
 * Guidance message inserted into the reply box for karte registration links.
 */
import { createInstance, type i18n as I18nInstance } from "i18next";
import { beforeAll, describe, expect, it } from "vitest";
import en from "../../locales/en.json";
import ja from "../../locales/ja.json";
import { buildRegistrationLinkMessage, type RegistrationLinkType } from "./registrationLinkMessage";

const URL = "https://app.salesanchor.jp/register/abc?x=1&y=a=b";

const CASES: [RegistrationLinkType, "register" | "addAddress" | "changeBilling"][] = [
  ["register", "register"],
  ["add_address", "addAddress"],
  ["change_billing", "changeBilling"],
];

describe("buildRegistrationLinkMessage", () => {
  let instance: I18nInstance;

  beforeAll(async () => {
    instance = createInstance();
    await instance.init({
      lng: "ja",
      resources: { en: { translation: en }, ja: { translation: ja } },
      interpolation: { escapeValue: false },
    });
  });

  it.each(CASES)("%s uses the text for the recipient language", (type, key) => {
    const expected = (locale: typeof en) => locale.registration.linkMessage[key].replace("{{url}}", URL);
    expect(buildRegistrationLinkMessage(instance, type, URL, "ja")).toBe(expected(ja));
    expect(buildRegistrationLinkMessage(instance, type, URL, "en")).toBe(expected(en));
    expect(buildRegistrationLinkMessage(instance, type, URL, "auto")).toBe(expected(en));
    for (const language of ["ja", "en", "auto"] as const) {
      const lines = buildRegistrationLinkMessage(instance, type, URL, language).split("\n");
      expect(lines[lines.length - 1]).toBe(URL);
    }
  });
});
