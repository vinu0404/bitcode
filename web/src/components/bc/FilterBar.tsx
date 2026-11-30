"use client";

import { SlidersHorizontal, X } from "lucide-react";
import { useEffect, useMemo, useRef, useState, type RefObject } from "react";
import { ShortcutChip } from "@/components/bc/Marks";
import { StatusIcon } from "@/components/bc/Status";
import Button from "@/components/ui/Button";
import Icon from "@/components/ui/Icon";
import type { FilterDef, ProblemStatus } from "@/lib/api";
import { useMediaQuery } from "@/lib/usePersistentState";

export interface FilterValue {
  filters: Record<string, string[]>;
  status?: ProblemStatus;
}

const STATUS: Array<{ id: ProblemStatus; label: string; kind: "pass" | "warn" | "pending" }> = [
  { id: "solved", label: "Solved", kind: "pass" },
  { id: "attempted", label: "Attempted", kind: "warn" },
  { id: "new", label: "New", kind: "pending" },
];

const mono: React.CSSProperties = { fontSize: 10, letterSpacing: "0.14em", textTransform: "uppercase", color: "var(--fg-faint)" };

export function countSelected(v: FilterValue): number {
  return Object.values(v.filters).reduce((n, o) => n + o.length, 0) + (v.status ? 1 : 0);
}

/** Single-choice filters swap their option; multiple-choice ones add or remove it. */
export function toggleOption(v: FilterValue, def: FilterDef, optionSlug: string): FilterValue {
  const have = v.filters[def.slug] ?? [];
  const next = have.includes(optionSlug)
    ? have.filter((s) => s !== optionSlug)
    : def.selection === "single"
      ? [optionSlug]
      : [...have, optionSlug];
  const filters = { ...v.filters };
  if (next.length) filters[def.slug] = next;
  else delete filters[def.slug];
  return { ...v, filters };
}

export interface ActiveChip {
  key: string;
  label: string;
  icon: string | null;
  remove: (v: FilterValue) => FilterValue;
}

export function activeChips(defs: FilterDef[], v: FilterValue): ActiveChip[] {
  const out: ActiveChip[] = [];
  for (const def of defs) {
    for (const slug of v.filters[def.slug] ?? []) {
      const option = def.options.find((o) => o.slug === slug);
      out.push({ key: `${def.slug}:${slug}`, label: option?.label ?? slug, icon: option?.icon ?? null, remove: (cur) => toggleOption(cur, def, slug) });
    }
  }
  if (v.status) {
    const s = STATUS.find((x) => x.id === v.status)!;
    out.push({ key: "status", label: s.label, icon: null, remove: (cur) => ({ ...cur, status: undefined }) });
  }
  return out;
}

/** Filters with nothing to find are noise: hide them, unless one is selected. */
function visibleDefs(defs: FilterDef[], v: FilterValue): FilterDef[] {
  return defs
    .map((d) => ({ ...d, options: d.options.filter((o) => o.count > 0 || (v.filters[d.slug] ?? []).includes(o.slug)) }))
    .filter((d) => d.options.length > 0);
}

function OptionChips({ def, value, onChange }: { def: FilterDef; value: FilterValue; onChange: (v: FilterValue) => void }) {
  const picked = value.filters[def.slug] ?? [];
  return (
    <>
      {def.options.map((o) => (
        <button key={o.id} type="button" className="bc-chip" aria-pressed={picked.includes(o.slug)} onClick={() => onChange(toggleOption(value, def, o.slug))}>
          {o.icon && <Icon name={o.icon} size={13} />}
          {o.label}
          <span className="mono tnum" style={{ fontSize: 10, color: "var(--fg-faint)" }} aria-label={`${o.count} problems`}>
            {String(o.count).padStart(2, "0")}
          </span>
        </button>
      ))}
    </>
  );
}

function StatusChips({ value, onChange }: { value: FilterValue; onChange: (v: FilterValue) => void }) {
  return (
    <>
      {STATUS.map((s) => (
        <button key={s.id} type="button" className="bc-chip" aria-pressed={value.status === s.id} onClick={() => onChange({ ...value, status: value.status === s.id ? undefined : s.id })}>
          <StatusIcon kind={s.kind} size={12} />
          {s.label}
        </button>
      ))}
    </>
  );
}

function ActiveRow({ chips, value, onChange, onClear }: { chips: ActiveChip[]; value: FilterValue; onChange: (v: FilterValue) => void; onClear: () => void }) {
  if (chips.length === 0) return null;
  return (
    <div className="bc-fb-active" role="group" aria-label="Active filters">
      <span className="mono" style={mono}>
        Active
      </span>
      {chips.map((c) => (
        <button key={c.key} type="button" className="bc-chip bc-chip-active" onClick={() => onChange(c.remove(value))} aria-label={`Remove filter ${c.label}`}>
          {c.icon && <Icon name={c.icon} size={12} />}
          {c.label}
          <X size={11} aria-hidden />
        </button>
      ))}
      <Button variant="ghost" size="sm" onClick={onClear}>
        Clear all
      </Button>
    </div>
  );
}

export default function FilterBar({
  defs,
  loading,
  error,
  onRetry,
  value,
  onChange,
  search,
  onSearch,
  searchRef,
}: {
  defs: FilterDef[];
  loading: boolean;
  error: boolean;
  onRetry: () => void;
  value: FilterValue;
  onChange: (v: FilterValue) => void;
  search: string;
  onSearch: (s: string) => void;
  searchRef: RefObject<HTMLInputElement | null>;
}) {
  const phone = useMediaQuery("(max-width: 720px)");
  const [sheet, setSheet] = useState(false);
  const groups = useMemo(() => visibleDefs(defs, value), [defs, value]);
  const chips = useMemo(() => activeChips(defs, value), [defs, value]);
  const count = countSelected(value);
  const clear = () => onChange({ filters: {}, status: undefined });

  const searchBox = (
    <div style={{ position: "relative", flex: 1, minWidth: 0 }}>
      <input
        ref={searchRef}
        className="ui-input"
        value={search}
        onChange={(e) => onSearch(e.target.value)}
        placeholder="Search title or number"
        aria-label="Search problems"
        style={{ width: "100%", paddingRight: 36 }}
      />
      {!phone && (
        <span style={{ position: "absolute", right: 8, top: "50%", transform: "translateY(-50%)", color: "var(--fg-faint)" }}>
          <ShortcutChip keys={["/"]} />
        </span>
      )}
    </div>
  );

  if (phone) {
    return (
      <div className="bc-filterbar bc-fb-phone">
        <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
          {searchBox}
          <Button variant="secondary" onClick={() => setSheet(true)} aria-haspopup="dialog" aria-label={count ? `Filters, ${count} selected` : "Filters"} icon={<SlidersHorizontal size={15} aria-hidden />}>
            Filters
            {count > 0 && (
              <span className="mono tnum bc-fb-badge" aria-hidden>
                {count}
              </span>
            )}
          </Button>
        </div>
        <ActiveRow chips={chips} value={value} onChange={onChange} onClear={clear} />
        {sheet && (
          <FilterSheet
            groups={groups}
            loading={loading}
            error={error}
            onRetry={onRetry}
            initial={value}
            onClose={() => setSheet(false)}
            onApply={(v) => {
              setSheet(false);
              onChange(v);
            }}
          />
        )}
      </div>
    );
  }

  return (
    <div className="bc-filterbar bc-fb-desktop">
      <div className="bc-fb-top">
        <div className="bc-fb-group" role="group" aria-label="Status">
          <span className="bc-fb-label mono" style={mono}>
            Status
          </span>
          <StatusChips value={value} onChange={onChange} />
        </div>
        <div style={{ marginLeft: "auto", display: "flex", alignItems: "center", flex: "1 1 220px", maxWidth: 320 }}>{searchBox}</div>
      </div>

      {loading && !defs.length ? (
        <div className="bc-fb-skel" aria-hidden>
          {[88, 120, 96, 140, 104].map((w, i) => (
            <span key={i} style={{ width: w }} />
          ))}
        </div>
      ) : error ? (
        <div className="bc-fb-error" role="alert">
          <span>The filters did not load.</span>
          <Button variant="secondary" size="sm" onClick={onRetry}>
            Try again
          </Button>
        </div>
      ) : (
        groups.map((def) => (
          <div key={def.id} className={def.options.length > 6 ? "bc-fb-group bc-fb-wide" : "bc-fb-group"} role="group" aria-label={def.name}>
            <span className="bc-fb-label mono" style={mono}>
              <Icon name={def.icon} size={12} />
              {def.name}
            </span>
            <OptionChips def={def} value={value} onChange={onChange} />
          </div>
        ))
      )}
      <ActiveRow chips={chips} value={value} onChange={onChange} onClear={clear} />
    </div>
  );
}

/** Phone filters: a bottom sheet with its own draft, applied in one go. */
function FilterSheet({
  groups,
  loading,
  error,
  onRetry,
  initial,
  onClose,
  onApply,
}: {
  groups: FilterDef[];
  loading: boolean;
  error: boolean;
  onRetry: () => void;
  initial: FilterValue;
  onClose: () => void;
  onApply: (v: FilterValue) => void;
}) {
  const [draft, setDraft] = useState(initial);
  const ref = useRef<HTMLDivElement>(null);
  const shown = useMemo(() => visibleDefs(groups, draft), [groups, draft]);

  useEffect(() => {
    const prev = document.activeElement as HTMLElement | null;
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    ref.current?.querySelector<HTMLElement>("button")?.focus();
    return () => {
      document.body.style.overflow = prevOverflow;
      prev?.focus();
    };
  }, []);

  const onKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "Escape") return onClose();
    if (e.key !== "Tab") return;
    const items = Array.from(ref.current?.querySelectorAll<HTMLElement>("button:not([disabled])") ?? []);
    if (!items.length) return;
    const first = items[0];
    const last = items[items.length - 1];
    if (e.shiftKey && document.activeElement === first) {
      e.preventDefault();
      last.focus();
    } else if (!e.shiftKey && document.activeElement === last) {
      e.preventDefault();
      first.focus();
    }
  };

  return (
    <>
      <div className="bc-sheet-backdrop" onClick={onClose} aria-hidden />
      <div ref={ref} role="dialog" aria-modal="true" aria-label="Filters" className="bc-sheet" onKeyDown={onKeyDown}>
        <div className="bc-sheet-head">
          <h2 style={{ fontSize: 17, fontWeight: 600 }}>Filters</h2>
          <Button variant="icon" onClick={onClose} aria-label="Close filters">
            <X size={16} aria-hidden />
          </Button>
        </div>
        <div className="bc-sheet-body">
          <div className="bc-fb-group bc-fb-wide" role="group" aria-label="Status">
            <span className="bc-fb-label mono" style={mono}>
              Status
            </span>
            <StatusChips value={draft} onChange={setDraft} />
          </div>
          {loading && !groups.length ? (
            <p style={{ fontSize: 14, color: "var(--fg-muted)" }}>Loading filters</p>
          ) : error ? (
            <div className="bc-fb-error" role="alert">
              <span>The filters did not load.</span>
              <Button variant="secondary" size="sm" onClick={onRetry}>
                Try again
              </Button>
            </div>
          ) : (
            shown.map((def) => (
              <div key={def.id} className="bc-fb-group bc-fb-wide" role="group" aria-label={def.name}>
                <span className="bc-fb-label mono" style={mono}>
                  <Icon name={def.icon} size={12} />
                  {def.name}
                  <span style={{ textTransform: "none", letterSpacing: 0 }}>{def.selection === "multiple" ? " (any)" : ""}</span>
                </span>
                <OptionChips def={def} value={draft} onChange={setDraft} />
              </div>
            ))
          )}
        </div>
        <div className="bc-sheet-foot">
          <Button variant="ghost" onClick={() => setDraft({ filters: {}, status: undefined })} disabled={countSelected(draft) === 0}>
            Clear all
          </Button>
          <Button variant="primary" onClick={() => onApply(draft)}>
            Show results
          </Button>
        </div>
      </div>
    </>
  );
}
