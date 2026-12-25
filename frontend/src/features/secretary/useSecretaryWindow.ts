/**
 * 秘書の窓の開閉と、出してよいかの 1 か所。
 * ShellSwitch（App.tsx）が 1 回だけ呼び、サイドメニューの項目と SecretaryChat の両方へ渡す。
 */
import { useCallback, useEffect, useState } from "react";
import { useSecretaryAccess } from "./useSecretaryAccess";

export interface SecretaryWindow {
  visible: boolean;
  open: boolean;
  openWindow: () => void;
  closeWindow: () => void;
  forbid: () => void;
}

export function useSecretaryWindow(): SecretaryWindow {
  const { allowed } = useSecretaryAccess();
  const [forbidden, setForbidden] = useState(false);
  const [open, setOpen] = useState(false);
  const visible = allowed && !forbidden;

  // 出せなくなったら閉じに戻す（また出せるようになった時に、窓が勝手に開かないため）
  useEffect(() => {
    if (!visible) setOpen(false);
  }, [visible]);

  const openWindow = useCallback(() => setOpen(true), []);
  const closeWindow = useCallback(() => setOpen(false), []);
  const forbid = useCallback(() => setForbidden(true), []);
  return { visible, open, openWindow, closeWindow, forbid };
}
