/**
 * /super-admin/settings/translation-terms — 全社共通の用語（運営専用・ADR-1101）。
 * 運営以外を断るのは外側の SettingsHubPage。画面の中身は会社用と同じ TermCardsView。
 */
import TermCardsView from "../../translation-terms/TermCardsView";
import { SHARED_TARGET } from "../../translation-terms/terms";

export default function SharedTermsPage() {
  return <TermCardsView target={SHARED_TARGET} navKey="nav.superAdminSharedTerms" canSend canManage />;
}
