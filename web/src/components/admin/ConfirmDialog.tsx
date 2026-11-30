"use client";

import Button from "@/components/ui/Button";
import Overlay from "./Overlay";

export default function ConfirmDialog({
  title,
  body,
  confirmLabel,
  danger = true,
  busy,
  onConfirm,
  onCancel,
}: {
  title: string;
  body: React.ReactNode;
  confirmLabel: string;
  danger?: boolean;
  busy?: boolean;
  onConfirm: () => void;
  onCancel: () => void;
}) {
  return (
    <Overlay label={title} onClose={onCancel} width={440}>
      <div style={{ padding: 24 }}>
        <h2 style={{ fontSize: 19, fontWeight: 600, marginBottom: 10 }}>{title}</h2>
        <div style={{ fontSize: 14.5, lineHeight: 1.55, color: "var(--fg-muted)" }}>{body}</div>
        <div style={{ display: "flex", justifyContent: "flex-end", gap: 8, marginTop: 22 }}>
          <Button variant="secondary" onClick={onCancel} data-autofocus>
            Cancel
          </Button>
          <Button variant={danger ? "danger" : "primary"} onClick={onConfirm} loading={busy} loadingLabel="Working">
            {confirmLabel}
          </Button>
        </div>
      </div>
    </Overlay>
  );
}
