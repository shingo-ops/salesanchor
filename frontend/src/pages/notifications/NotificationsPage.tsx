import { PageLayout } from "../../components/PageLayout";
import { usePermissions } from "../../hooks/usePermissions";
import { NoticeFallbackSection } from "./NoticeFallbackSection";

export default function NotificationsPage() {
  const { hasPermission } = usePermissions();
  return (
    <PageLayout navKey="nav.notifications" subtitleKey="notifications.pageSubtitle">
      {hasPermission("notifications.manage") && <NoticeFallbackSection />}
    </PageLayout>
  );
}
