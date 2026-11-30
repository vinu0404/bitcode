"use client";

import { Search, X } from "lucide-react";
import { useMemo, useState } from "react";
import Button from "@/components/ui/Button";
import Icon, { useIconMap } from "@/components/ui/Icon";
import Overlay from "./Overlay";

/** Pick a lucide icon from the curated set by name. Searchable; an option may
 * also have no icon at all. */
export default function IconPicker({
  value,
  allowNone,
  onPick,
  onClose,
}: {
  value: string | null;
  allowNone?: boolean;
  onPick: (name: string | null) => void;
  onClose: () => void;
}) {
  const map = useIconMap();
  const [query, setQuery] = useState("");
  const names = useMemo(() => {
    const all = Object.keys(map ?? {});
    const q = query.trim().toLowerCase().replace(/\s+/g, "-");
    return q ? all.filter((n) => n.includes(q)) : all;
  }, [map, query]);

  return (
    <Overlay label="Choose an icon" onClose={onClose} width={520}>
      <div style={{ padding: "20px 20px 8px", display: "flex", alignItems: "center", justifyContent: "space-between", gap: 12 }}>
        <h2 style={{ fontSize: 18, fontWeight: 600 }}>Choose an icon</h2>
        <Button variant="icon" onClick={onClose} aria-label="Close icon picker">
          <X size={16} aria-hidden />
        </Button>
      </div>
      <div style={{ padding: "0 20px 12px", position: "relative" }}>
        <Search size={15} aria-hidden style={{ position: "absolute", left: 32, top: 11, color: "var(--fg-faint)" }} />
        <input
          data-autofocus
          className="ui-input"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Search icons, for example timer or chip"
          aria-label="Search icons"
          style={{ width: "100%", paddingLeft: 34 }}
        />
      </div>
      <div className="bc-icon-grid" role="listbox" aria-label="Icons">
        {!map ? (
          <p style={{ gridColumn: "1 / -1", fontSize: 14, color: "var(--fg-muted)", padding: 8 }}>Loading icons</p>
        ) : names.length === 0 ? (
          <p style={{ gridColumn: "1 / -1", fontSize: 14, color: "var(--fg-muted)", padding: 8 }}>No icon matches &quot;{query}&quot;.</p>
        ) : (
          names.map((n) => (
            <button key={n} type="button" role="option" aria-selected={n === value} title={n} aria-label={n} className="bc-icon-cell" data-on={n === value} onClick={() => onPick(n)}>
              <Icon name={n} size={20} />
            </button>
          ))
        )}
      </div>
      <div style={{ padding: "12px 20px 16px", borderTop: "1px solid var(--border)", display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12 }}>
        <span className="mono" style={{ fontSize: 12, color: "var(--fg-muted)" }}>
          {value ?? "no icon"}
        </span>
        {allowNone && (
          <Button variant="ghost" onClick={() => onPick(null)} disabled={value === null}>
            Use no icon
          </Button>
        )}
      </div>
    </Overlay>
  );
}
