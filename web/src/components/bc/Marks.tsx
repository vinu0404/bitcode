"use client";

import type { Difficulty, Kind } from "@/lib/api";
import Icon from "@/components/ui/Icon";
import { DIFFICULTY_LEVEL } from "@/lib/meta";
import { useOption } from "@/lib/useFilters";

/** A small outlined tag in the mono face. Neutral on purpose: colour is kept
 * for status, so a row of tags never competes with a verdict. Long names are
 * cut with an ellipsis and keep their full text in the tooltip. */
export function StaticTag({ children, title, icon }: { children: string; title?: string; icon?: string | null }) {
  return (
    <span
      className="mono"
      title={title ?? children}
      style={{
        display: "inline-flex",
        alignItems: "center",
        gap: 5,
        height: 20,
        maxWidth: 132,
        padding: "0 8px",
        borderRadius: "var(--r-inline)",
        border: "1px solid var(--border-strong)",
        color: "var(--fg-muted)",
        fontSize: 10,
        fontWeight: 600,
        letterSpacing: "0.14em",
        textTransform: "uppercase",
        whiteSpace: "nowrap",
        flex: "none",
      }}
    >
      {icon ? <Icon name={icon} size={11} /> : null}
      <span style={{ overflow: "hidden", textOverflow: "ellipsis", minWidth: 0 }}>{children}</span>
    </span>
  );
}

/** Same footprint as a chip, so the row does not move when the name arrives. */
function ChipSkeleton({ width = 76 }: { width?: number }) {
  return <span aria-hidden className="bc-chip-skel" style={{ width }} />;
}

/** The one way to show a type, language or difficulty anywhere: the icon and
 * name an admin chose in the filters page. Nothing is shown until they are
 * known (no old name can flash), and nothing at all if the admin has turned
 * that filter off. */
export function OptionChip({ filter, value }: { filter: string; value: string }) {
  const o = useOption(filter, value);
  if (o.state === "loading") return <ChipSkeleton />;
  if (o.state === "off") return null;
  return (
    <StaticTag title={o.label} icon={o.state === "ready" ? o.icon : undefined}>
      {o.label}
    </StaticTag>
  );
}

/** The language the problem is written in. */
export function LanguageChip({ language }: { language: string }) {
  return <OptionChip filter="language" value={language} />;
}

/** Whether the design is combinational or clocked, under whatever name the admin gave it. */
export function KindChip({ kind }: { kind: Kind }) {
  return <OptionChip filter="kind" value={kind} />;
}

const BAR_HEIGHTS = [6, 10, 14];

export function DifficultySignal({ difficulty, label = true }: { difficulty: Difficulty; label?: boolean }) {
  const level = DIFFICULTY_LEVEL[difficulty] ?? 1;
  const o = useOption("difficulty", difficulty);
  const name = o.state === "ready" || o.state === "fallback" ? o.label : null;
  return (
    <span style={{ display: "inline-flex", alignItems: "center", gap: 8 }} aria-label={name ? `Difficulty: ${name}` : undefined}>
      <span style={{ display: "inline-flex", alignItems: "flex-end", gap: 2, height: 14 }} aria-hidden>
        {BAR_HEIGHTS.map((h, i) => (
          <span
            key={h}
            className={i < level ? "bc-bar bc-bar-on" : "bc-bar"}
            style={{ width: 4, height: h, borderRadius: 1 }}
          />
        ))}
      </span>
      {label &&
        (o.state === "loading" ? (
          <span aria-hidden className="bc-chip-skel" style={{ width: 44, height: 10 }} />
        ) : (
          name && (
            <span className="mono" style={{ fontSize: 11, color: "var(--fg-muted)", letterSpacing: "0.08em", textTransform: "uppercase" }}>
              {name}
            </span>
          )
        ))}
    </span>
  );
}

export function ShortcutChip({ keys }: { keys: string[] }) {
  return (
    <span style={{ display: "inline-flex", gap: 3 }} aria-hidden>
      {keys.map((k) => (
        <kbd
          key={k}
          className="mono"
          style={{
            fontSize: 10,
            lineHeight: "14px",
            padding: "1px 5px",
            border: "1px solid var(--border-strong)",
            borderRadius: "var(--r-inline)",
            color: "inherit",
            opacity: 0.8,
            fontFamily: "var(--f-mono)",
            background: "transparent",
          }}
        >
          {k}
        </kbd>
      ))}
    </span>
  );
}

/** Flat trace plus a single edge: the "nothing here yet" mark. */
export function FlatTrace({ width = 220, color = "var(--fg-faint)" }: { width?: number; color?: string }) {
  return (
    <svg width={width} height={24} viewBox={`0 0 ${width} 24`} aria-hidden>
      <path d={`M0 18H${width * 0.42}V6H${width * 0.58}V18H${width}`} fill="none" stroke={color} strokeWidth="1.5" />
    </svg>
  );
}
