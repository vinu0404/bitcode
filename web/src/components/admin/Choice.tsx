"use client";

import { useRef, type ReactNode } from "react";

/** Arrow keys move the selection inside a radio group, like native radios. */
function useRovingKeys<T extends string>(values: T[], value: T, onChange: (v: T) => void) {
  const refs = useRef<Array<HTMLButtonElement | null>>([]);
  const onKeyDown = (e: React.KeyboardEvent) => {
    const i = values.indexOf(value);
    let next = -1;
    if (e.key === "ArrowRight" || e.key === "ArrowDown") next = (i + 1) % values.length;
    if (e.key === "ArrowLeft" || e.key === "ArrowUp") next = (i - 1 + values.length) % values.length;
    if (next < 0) return;
    e.preventDefault();
    onChange(values[next]);
    refs.current[next]?.focus();
  };
  return { refs, onKeyDown };
}

/** A segmented control for a small, fixed set of options. */
export function Segmented<T extends string>({
  options,
  value,
  onChange,
  label,
  id,
  disabled,
}: {
  options: Array<{ value: T; label: string; icon?: ReactNode }>;
  value: T;
  onChange: (v: T) => void;
  label: string;
  id?: string;
  disabled?: boolean;
}) {
  const { refs, onKeyDown } = useRovingKeys(
    options.map((o) => o.value),
    value,
    onChange,
  );
  return (
    <div
      id={id}
      role="radiogroup"
      aria-label={label}
      aria-disabled={disabled || undefined}
      onKeyDown={disabled ? undefined : onKeyDown}
      style={{ display: "inline-flex", padding: 3, gap: 2, borderRadius: "var(--r-sm)", border: "1px solid var(--border-strong)", background: "var(--bg-sunken)" }}
    >
      {options.map((o, i) => {
        const on = o.value === value;
        return (
          <button
            key={o.value}
            ref={(el) => {
              refs.current[i] = el;
            }}
            type="button"
            role="radio"
            aria-checked={on}
            tabIndex={on ? 0 : -1}
            disabled={disabled}
            onClick={() => onChange(o.value)}
            className={on ? "bc-seg bc-seg-on" : "bc-seg"}
          >
            {o.icon}
            {o.label}
          </button>
        );
      })}
    </div>
  );
}
