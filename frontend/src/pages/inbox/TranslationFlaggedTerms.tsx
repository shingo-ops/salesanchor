/**
 * AI があやしいと答えた語の一覧（ADR-110）。送る前の確認画面と、会話の訳の下で使う。
 */
import { useTranslation } from "react-i18next";
import type { FlaggedTerm } from "../../lib/messages";

export function TranslationFlaggedTerms({ terms }: { terms: FlaggedTerm[] }) {
  const { t } = useTranslation();
  if (terms.length === 0) return null;
  return (
    <div className="outbound-translation-flags">
      <div className="outbound-translation-flags-title">
        {t("translation.outbound.flaggedTermsTitle")}
      </div>
      {terms.map((ft, i) => (
        <div key={i} className="outbound-translation-flag-item">
          <span className="outbound-translation-flag-term">「{ft.term}」</span>
          {ft.reason && (
            <span className="outbound-translation-flag-reason">— {ft.reason}</span>
          )}
        </div>
      ))}
    </div>
  );
}
