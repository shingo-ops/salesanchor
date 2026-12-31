/**
 * スタッフ自己登録の招待リンク（ADR-1068・設計 §3-5）。
 * 「招待リンクを作る」Modal。作った直後の画面で取り消せる。メールは送らない（管理者が URL を手で送る）。
 */

import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Modal } from "../../components/Modal";
import { Select } from "../../components/Select";
import { Button } from "../../components/Button";
import ConfirmModal from "../../components/ConfirmModal";
import { TextFieldControl } from "../../components/TextField";
import { api } from "../../lib/api";
import type { StaffRole } from "./StaffFormFields";

interface InviteCreated {
  id: number;
  url: string;
  expires_at: string;
}

/** URL の読み取り専用の欄・コピーのボタン・期限。 */
function InviteLinkResult({ result }: { result: InviteCreated }) {
  const { t } = useTranslation();
  const [copied, setCopied] = useState(false);
  const [copyFailed, setCopyFailed] = useState(false);

  const copy = () => {
    setCopyFailed(false);
    navigator.clipboard.writeText(result.url).then(
      () => {
        setCopied(true);
        setTimeout(() => setCopied(false), 2000);
      },
      () => setCopyFailed(true),
    );
  };

  return (
    <div>
      <div className="form-group">
        <label htmlFor="staff_join_invite_url">{t("staff.join.inviteUrl")}</label>
        <div className="actions">
          <TextFieldControl id="staff_join_invite_url" readOnly value={result.url} onFocus={(e) => e.currentTarget.select()} />
          <Button type="button" variant="secondary" size="sm" onClick={copy}>
            {copied ? t("staff.join.copied") : t("staff.join.copy")}
          </Button>
        </div>
      </div>
      <p>{t("staff.join.inviteExpires", { date: new Date(result.expires_at).toLocaleString() })}</p>
      <p>{t("staff.join.inviteNoMail")}</p>
      {copyFailed && <div className="error-message">{t("staff.join.copyFailed")}</div>}
    </div>
  );
}

interface CreateProps {
  open: boolean;
  onClose: () => void;
  roles: StaffRole[];
}

/** 「招待リンクを作る」Modal。役割を選んで作成すると URL とコピーが出る。 */
export function StaffJoinInviteCreateModal({ open, onClose, roles }: CreateProps) {
  const { t } = useTranslation();
  const [roleId, setRoleId] = useState("");
  const [result, setResult] = useState<InviteCreated | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [confirmRevoke, setConfirmRevoke] = useState(false);
  const [revoked, setRevoked] = useState(false);

  const close = () => {
    // 取り消しの送信中は閉じない（次に開いた時に前の結果が出るため）。確認画面が開いている間も閉じない（Esc が外側にも届き、リンクが消えるため）
    if (confirmRevoke || (busy && result)) return;
    setRoleId("");
    setResult(null);
    setError("");
    setConfirmRevoke(false);
    setRevoked(false);
    onClose();
  };

  const create = async () => {
    if (busy || !roleId) return;
    setError("");
    setBusy(true);
    try {
      const created = await api.post<InviteCreated>("/staff/join-invites", { role_id: parseInt(roleId, 10) });
      setResult(created);
    } catch (err) {
      setError(err instanceof Error ? err.message : t("common.saveError"));
    } finally {
      setBusy(false);
    }
  };

  const revoke = async () => {
    setConfirmRevoke(false);
    if (busy || !result) return;
    setError("");
    setBusy(true);
    try {
      await api.post(`/staff/join-invites/${result.id}/revoke`, {});
      setResult(null);
      setRevoked(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : t("common.saveError"));
    } finally {
      setBusy(false);
    }
  };

  const body = () => {
    if (revoked) {
      return (
        <>
          <p>{t("staff.join.revoked")}</p>
          <div className="form-actions">
            <Button type="button" variant="secondary" size="md" onClick={close}>{t("common.close")}</Button>
          </div>
        </>
      );
    }
    if (result) {
      return (
        <>
          <InviteLinkResult result={result} />
          <div className="form-actions">
            <Button type="button" variant="danger" size="md" loading={busy} disabled={busy} onClick={() => setConfirmRevoke(true)}>
              {t("staff.join.revoke")}
            </Button>
            <Button type="button" variant="secondary" size="md" onClick={close} disabled={busy}>{t("common.close")}</Button>
          </div>
        </>
      );
    }
    return (
      <>
        <Select
          label={t("staff.role")}
          required
          value={roleId}
          onChange={(e) => setRoleId(e.target.value)}
          placeholder={t("common.pleaseSelect")}
          options={roles.map((r) => ({ value: String(r.id), label: r.name }))}
        />
        <div className="form-actions">
          <Button type="button" variant="secondary" size="md" onClick={close} disabled={busy}>{t("common.cancel")}</Button>
          <Button type="button" variant="primary" size="md" loading={busy} disabled={busy || !roleId} onClick={create}>
            {t("staff.join.create")}
          </Button>
        </div>
      </>
    );
  };

  return (
    <>
      <Modal open={open} onClose={close} title={t("staff.join.createTitle")} size="md">
        {error && <div className="error-message">{error}</div>}
        {body()}
      </Modal>
      <ConfirmModal
        open={confirmRevoke}
        title={t("staff.join.revokeTitle")}
        message={t("staff.join.revokeMessage")}
        confirmLabel={t("staff.join.revoke")}
        danger
        onConfirm={() => void revoke()}
        onCancel={() => setConfirmRevoke(false)}
      />
    </>
  );
}
