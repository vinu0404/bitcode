"use client";

import { useQuery } from "@tanstack/react-query";
import Button from "@/components/ui/Button";
import { Field } from "@/components/ui/Field";
import Icon from "@/components/ui/Icon";
import { adminListFilters, type AdminFilter } from "@/lib/api";
import TopicInput from "./TopicInput";

export interface CategoryValues {
  difficulty: string;
  kind: string;
  language: string;
  topics: string[];
  filterValues: Record<string, string[]>;
}

const mono: React.CSSProperties = { display: "inline-flex", alignItems: "center", gap: 8, fontFamily: "var(--f-mono)", fontSize: 11, fontWeight: 600, letterSpacing: "0.12em", textTransform: "uppercase", color: "var(--fg-muted)" };

/** Filters this step shows: every built-in (difficulty, type and language
 * define a problem even when hidden from students) and the active custom ones. */
export function shownFilters(filters: AdminFilter[] | undefined): AdminFilter[] {
  return (filters ?? []).filter((f) => f.binds_to !== null || f.active);
}
export function activeCustomFilters(filters: AdminFilter[] | undefined): AdminFilter[] {
  return shownFilters(filters).filter((f) => f.binds_to === null);
}

/** Names of required custom filters with no value yet. */
export function missingCategories(filters: AdminFilter[] | undefined, values: Record<string, string[]>): string[] {
  return activeCustomFilters(filters)
    .filter((f) => f.required && !((values[f.slug]?.length ?? 0) > 0))
    .map((f) => f.name);
}

/** The "Categories" step: one control per filter, built from whatever filters
 * the admin has defined. Built-in filters write to the problem's own fields. */
export default function CategoriesStep({ values, onChange }: { values: CategoryValues; onChange: (patch: Partial<CategoryValues>) => void }) {
  const q = useQuery({ queryKey: ["admin-filters"], queryFn: adminListFilters });

  if (q.isLoading) {
    return (
      <div className="bc-fb-skel" aria-busy="true" aria-label="Loading categories">
        <span style={{ width: 220 }} />
        <span style={{ width: 160 }} />
      </div>
    );
  }
  if (q.isError || !q.data) {
    return (
      <div role="alert" style={{ padding: 20, border: "1px solid var(--border-strong)", borderRadius: "var(--r-md)" }}>
        <p style={{ fontWeight: 600 }}>Could not load the categories.</p>
        <Button variant="secondary" onClick={() => q.refetch()} style={{ marginTop: 12 }}>
          Try again
        </Button>
      </div>
    );
  }

  const read = (f: AdminFilter): string[] => {
    if (f.binds_to === "difficulty") return [values.difficulty];
    if (f.binds_to === "kind") return [values.kind];
    if (f.binds_to === "language") return [values.language];
    return values.filterValues[f.slug] ?? [];
  };
  const write = (f: AdminFilter, next: string[]) => {
    if (f.binds_to === "difficulty") return onChange({ difficulty: next[0] ?? values.difficulty });
    if (f.binds_to === "kind") return onChange({ kind: next[0] ?? values.kind });
    if (f.binds_to === "language") return onChange({ language: next[0] ?? values.language });
    onChange({ filterValues: { ...values.filterValues, [f.slug]: next } });
  };

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 26 }}>
      {shownFilters(q.data).map((f) => {
        if (f.binds_to === "topic") {
          return (
            <Field key={f.id} label={f.name} htmlFor="topics" hint="Shown under the title in the list, for example Counters, Arithmetic. Enter adds one.">
              <TopicInput topics={values.topics} onChange={(v) => onChange({ topics: v })} />
            </Field>
          );
        }
        const chosen = read(f);
        const single = f.selection === "single";
        const needed = f.required || f.binds_to !== null;
        const pick = (slug: string) => {
          if (single) write(f, chosen[0] === slug && !needed ? [] : [slug]);
          else write(f, chosen.includes(slug) ? chosen.filter((s) => s !== slug) : [...chosen, slug]);
        };
        return (
          <fieldset key={f.id} style={{ border: 0, padding: 0, margin: 0, minWidth: 0 }}>
            <legend style={{ ...mono, padding: 0, marginBottom: 10 }}>
              <Icon name={f.icon} size={14} />
              {f.name}
              {f.required && f.binds_to === null && <span style={{ color: "var(--warn)" }}>Required</span>}
            </legend>
            <div role={single ? "radiogroup" : "group"} aria-label={f.name} style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
              {f.options.map((o) => {
                const on = chosen.includes(o.slug);
                return (
                  <button
                    key={o.id}
                    type="button"
                    role={single ? "radio" : "checkbox"}
                    aria-checked={on}
                    className={on ? "bc-chip bc-chip-active" : "bc-chip"}
                    onClick={() => pick(o.slug)}
                  >
                    {o.icon && <Icon name={o.icon} size={14} />}
                    {o.label}
                  </button>
                );
              })}
            </div>
            <p style={{ fontSize: 13, color: "var(--fg-muted)", marginTop: 8 }}>
              {single ? (needed ? "Choose one." : "Choose one, or none.") : "Choose any that apply."}
            </p>
          </fieldset>
        );
      })}
    </div>
  );
}
