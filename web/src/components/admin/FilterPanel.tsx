"use client";

import { useQueryClient } from "@tanstack/react-query";
import { ChevronDown, ChevronUp, Lock, Plus, Trash2, X } from "lucide-react";
import { useState } from "react";
import { useToast } from "@/components/bc/Toasts";
import Button from "@/components/ui/Button";
import { Field, Input } from "@/components/ui/Field";
import Icon from "@/components/ui/Icon";
import {
  adminAddOption,
  adminCreateFilter,
  adminDeleteOption,
  adminReorderOptions,
  adminUpdateFilter,
  adminUpdateOption,
  type AdminFilter,
  type FilterSelection,
} from "@/lib/api";
import { describeError } from "@/lib/errors";
import { Segmented } from "./Choice";
import ConfirmDialog from "./ConfirmDialog";
import IconPicker from "./IconPicker";
import Overlay from "./Overlay";

const FIXED = ["difficulty", "kind", "language"];
const mono: React.CSSProperties = { fontSize: 11, fontWeight: 600, letterSpacing: "0.12em", textTransform: "uppercase", color: "var(--fg-muted)" };

type Row = { key: string; id?: string; slug?: string; label: string; icon: string | null; usage: number };
type Picker = { target: "filter" } | { target: "row"; key: string } | { target: "new" };

/** Create or edit one filter. Creating sends everything in one go. Editing
 * saves the filter's own fields with the button, and every option change at
 * once (rename, icon, add, remove, reorder), so nothing is lost by closing. */
export default function FilterPanel({ filter, onClose }: { filter?: AdminFilter; onClose: () => void }) {
  const qc = useQueryClient();
  const toast = useToast();
  const isNew = !filter;
  const [current, setCurrent] = useState<AdminFilter | null>(filter ?? null);
  const [name, setName] = useState(filter?.name ?? "");
  const [icon, setIcon] = useState(filter?.icon ?? "tag");
  const [selection, setSelection] = useState<FilterSelection>(filter?.selection ?? "multiple");
  const [required, setRequired] = useState(filter?.required ?? false);
  const [active, setActive] = useState(filter?.active ?? true);
  const [draftRows, setDraftRows] = useState<Row[]>([]);
  const [newLabel, setNewLabel] = useState("");
  const [newIcon, setNewIcon] = useState<string | null>(null);
  const [picker, setPicker] = useState<Picker | null>(null);
  const [confirm, setConfirm] = useState<Row | null>(null);
  const [errors, setErrors] = useState<{ name?: string; options?: string; selection?: string }>({});
  const [busy, setBusy] = useState<string | null>(null);

  const builtin = Boolean(current?.builtin);
  const fixedOptions = Boolean(current && FIXED.includes(current.binds_to ?? ""));
  const rows: Row[] = current ? current.options.map((o) => ({ key: o.id, id: o.id, slug: o.slug, label: o.label, icon: o.icon, usage: o.usage })) : draftRows;

  const changed = !current || name.trim() !== current.name || icon !== current.icon || selection !== current.selection || required !== current.required || active !== current.active;

  const refresh = () => {
    qc.invalidateQueries({ queryKey: ["admin-filters"] });
    qc.invalidateQueries({ queryKey: ["filters"] });
  };
  const fail = (err: unknown, doing: string) => {
    const e = describeError(err, doing);
    toast({ kind: e.kind, title: e.title, body: e.body });
  };

  /** Edit mode: run one option change and adopt the server's answer. */
  async function op(key: string, doing: string, fn: () => Promise<AdminFilter>) {
    setBusy(key);
    try {
      setCurrent(await fn());
      refresh();
    } catch (err) {
      fail(err, doing);
    } finally {
      setBusy(null);
    }
  }

  const labelIssue = (label: string, ignoreKey?: string): string | null => {
    const t = label.trim();
    if (!t) return "Give the option a name.";
    if (t.length > 40) return "Keep it under 40 characters.";
    if (rows.some((r) => r.key !== ignoreKey && r.label.trim().toLowerCase() === t.toLowerCase())) return `"${t}" is already an option.`;
    return null;
  };

  function addOption() {
    const issue = labelIssue(newLabel);
    if (issue) return setErrors((e) => ({ ...e, options: issue }));
    setErrors((e) => ({ ...e, options: undefined }));
    const label = newLabel.trim();
    if (current) {
      op("add", "add the option", () => adminAddOption(current.id, { label, icon: newIcon })).then(() => {
        setNewLabel("");
        setNewIcon(null);
      });
    } else {
      setDraftRows((r) => [...r, { key: `n${Date.now()}`, label, icon: newIcon, usage: 0 }]);
      setNewLabel("");
      setNewIcon(null);
    }
  }

  function rename(row: Row, label: string) {
    const issue = labelIssue(label, row.key);
    if (issue) {
      setErrors((e) => ({ ...e, options: issue }));
      return;
    }
    setErrors((e) => ({ ...e, options: undefined }));
    const next = label.trim();
    if (next === row.label) return;
    if (current && row.id) op(row.key, "rename the option", () => adminUpdateOption(row.id!, { label: next }));
    else setDraftRows((r) => r.map((x) => (x.key === row.key ? { ...x, label: next } : x)));
  }

  function setRowIcon(key: string, value: string | null) {
    if (current) op(key, "change the icon", () => adminUpdateOption(key, { icon: value }));
    else setDraftRows((r) => r.map((x) => (x.key === key ? { ...x, icon: value } : x)));
  }

  function move(index: number, dir: -1 | 1) {
    const j = index + dir;
    if (j < 0 || j >= rows.length) return;
    const next = [...rows];
    [next[index], next[j]] = [next[j], next[index]];
    if (current) op("order", "reorder the options", () => adminReorderOptions(current.id, next.map((r) => r.id!)));
    else setDraftRows(next);
  }

  async function remove(row: Row, confirmed = false) {
    if (current && row.id) {
      if (row.usage > 0 && !confirmed) return setConfirm(row);
      await op(row.key, "remove the option", () => adminDeleteOption(row.id!, confirmed));
      setConfirm(null);
    } else {
      setDraftRows((r) => r.filter((x) => x.key !== row.key));
    }
  }

  async function save() {
    const next: typeof errors = {};
    if (!name.trim()) next.name = "Give the filter a name.";
    else if (name.trim().length > 40) next.name = "Keep it under 40 characters.";
    const options = rows.filter((r) => r.label.trim());
    if (!current && options.length === 0) next.options = "Add at least one option.";
    setErrors(next);
    if (next.name || next.options) return;

    setBusy("save");
    try {
      if (current) {
        const patch: Parameters<typeof adminUpdateFilter>[1] = {};
        if (name.trim() !== current.name) patch.name = name.trim();
        if (icon !== current.icon) patch.icon = icon;
        if (!builtin && selection !== current.selection) patch.selection = selection;
        if (!builtin && required !== current.required) patch.required = required;
        if (active !== current.active) patch.active = active;
        setCurrent(await adminUpdateFilter(current.id, patch));
        toast({ kind: "success", title: "Saved", body: `${name.trim()} is up to date.` });
      } else {
        const made = await adminCreateFilter({ name: name.trim(), icon, selection, required, active, options: options.map((r) => ({ label: r.label.trim(), icon: r.icon })) });
        toast({ kind: "success", title: "Filter created", body: `${made.name} now appears when you edit a problem${made.active ? " and in the student list once a published problem uses it" : ""}.` });
      }
      refresh();
      onClose();
    } catch (err) {
      const message = err instanceof Error ? err.message : "";
      const status = (err as { status?: number }).status;
      if (status === 409 && /already exists|reserved/i.test(message)) setErrors({ name: message });
      else if (status === 409 && /single choice/i.test(message)) {
        setErrors({ selection: message });
        setSelection(current?.selection ?? "multiple");
      } else fail(err, "save the filter");
    } finally {
      setBusy(null);
    }
  }

  const previewOptions = rows.filter((r) => r.label.trim());

  return (
    <Overlay kind="panel" label={isNew ? "New filter" : `Edit ${filter!.name}`} onClose={onClose} width={560}>
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 12, padding: "20px 24px 12px" }}>
        <div>
          <h2 style={{ fontSize: 20, fontWeight: 600, display: "flex", alignItems: "center", gap: 8 }}>
            {isNew ? "New filter" : filter!.name}
            {builtin && (
              <span title="Built-in filter" aria-label="Built-in filter" style={{ color: "var(--fg-faint)", display: "inline-flex" }}>
                <Lock size={14} aria-hidden />
              </span>
            )}
          </h2>
          <p style={{ fontSize: 13, color: "var(--fg-muted)", marginTop: 4 }}>
            {builtin ? "A built-in filter. Rename it, change its icon or hide it; its choices stay tied to how problems work." : "A way for students to browse problems, and for you to categorise them."}
          </p>
        </div>
        <Button variant="icon" onClick={onClose} aria-label="Close panel">
          <X size={16} aria-hidden />
        </Button>
      </div>

      <div style={{ flex: 1, overflowY: "auto", padding: "8px 24px 24px", display: "flex", flexDirection: "column", gap: 22 }}>
        <div style={{ display: "grid", gridTemplateColumns: "minmax(0, 1fr) auto", gap: 12, alignItems: "end" }}>
          <Field label="Name" htmlFor="filter-name" hint="Shown to students, for example Skill or Level." error={errors.name}>
            <Input id="filter-name" data-autofocus value={name} maxLength={40} onChange={(e) => setName(e.target.value)} placeholder="Skill" aria-invalid={Boolean(errors.name)} />
          </Field>
          <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
            <span style={mono}>Icon</span>
            <Button variant="secondary" onClick={() => setPicker({ target: "filter" })} aria-label={`Icon: ${icon}. Change`} style={{ height: 40 }}>
              <Icon name={icon} size={18} />
              <span className="mono" style={{ fontSize: 12, color: "var(--fg-muted)" }}>
                {icon}
              </span>
            </Button>
          </div>
        </div>

        <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
          <span style={mono}>Choices per problem</span>
          <Segmented<FilterSelection>
            disabled={builtin}
            label="Choices per problem"
            value={selection}
            onChange={(v) => {
              setSelection(v);
              setErrors((e) => ({ ...e, selection: undefined }));
            }}
            options={[
              { value: "single", label: "One option" },
              { value: "multiple", label: "Several options" },
            ]}
          />
          <p style={{ fontSize: 13, color: errors.selection ? "var(--fail-text)" : "var(--fg-muted)" }} role={errors.selection ? "alert" : undefined}>
            {errors.selection ??
              (builtin
                ? "Fixed for built-in filters."
                : selection === "single"
                  ? "Each problem has one value, like a difficulty. Students pick one."
                  : "A problem can have several values, like topics. Students can combine them.")}
          </p>
        </div>

        <label style={{ display: "flex", alignItems: "flex-start", gap: 12, cursor: builtin ? "default" : "pointer", opacity: builtin ? 0.6 : 1 }}>
          <input type="checkbox" className="bc-switch" role="switch" checked={required} disabled={builtin} onChange={(e) => setRequired(e.target.checked)} style={{ marginTop: 2 }} />
          <span>
            <span style={{ display: "block", fontSize: 14.5, fontWeight: 600 }}>Required</span>
            <span style={{ display: "block", fontSize: 13, color: "var(--fg-muted)", marginTop: 2 }}>
              {builtin ? "Built-in filters keep their own rule." : "A problem needs a value for this before it can be published."}
            </span>
          </span>
        </label>

        <label style={{ display: "flex", alignItems: "flex-start", gap: 12, cursor: "pointer" }}>
          <input type="checkbox" className="bc-switch" role="switch" checked={active} onChange={(e) => setActive(e.target.checked)} style={{ marginTop: 2 }} />
          <span>
            <span style={{ display: "block", fontSize: 14.5, fontWeight: 600 }}>Shown to students</span>
            <span style={{ display: "block", fontSize: 13, color: "var(--fg-muted)", marginTop: 2 }}>Turn off to hide it from the problem list. Existing values are kept.</span>
          </span>
        </label>

        <div>
          <div style={{ display: "flex", alignItems: "baseline", justifyContent: "space-between", marginBottom: 8 }}>
            <span style={mono}>Options</span>
            <span className="mono tnum" style={{ fontSize: 12, color: "var(--fg-faint)" }}>
              {previewOptions.length}
            </span>
          </div>
          <ul style={{ listStyle: "none", margin: 0, padding: 0, display: "flex", flexDirection: "column", gap: 6 }}>
            {rows.map((r, i) => (
              <li key={r.key} className="bc-opt-row" aria-busy={busy === r.key || undefined}>
                <button type="button" className="bc-opt-icon" onClick={() => setPicker({ target: "row", key: r.key })} aria-label={`Icon for ${r.label || "option"}: ${r.icon ?? "none"}. Change`}>
                  {r.icon ? <Icon name={r.icon} size={17} /> : <span style={{ fontSize: 11, color: "var(--fg-faint)" }}>None</span>}
                </button>
                <input
                  key={`${r.key}:${r.label}`}
                  className="ui-input"
                  defaultValue={r.label}
                  placeholder="Option name"
                  maxLength={40}
                  aria-label={`Option ${i + 1} name`}
                  onBlur={(e) => r.label !== e.target.value.trim() && rename(r, e.target.value)}
                  onKeyDown={(e) => e.key === "Enter" && (e.currentTarget.blur(), e.preventDefault())}
                />
                {fixedOptions && r.slug && (
                  <span className="mono" title="Value fixed: the grader relies on it. Only the name and icon change." style={{ display: "inline-flex", alignItems: "center", gap: 4, fontSize: 11, color: "var(--fg-faint)", whiteSpace: "nowrap" }}>
                    <Lock size={11} aria-hidden /> {r.slug}
                  </span>
                )}
                {current && r.usage > 0 && (
                  <span className="mono tnum" title={`${r.usage} problems`} style={{ fontSize: 11, color: "var(--fg-faint)", whiteSpace: "nowrap" }}>
                    {r.usage} used
                  </span>
                )}
                <Button variant="icon" onClick={() => move(i, -1)} disabled={i === 0 || busy !== null} aria-label={`Move ${r.label || "option"} up`}>
                  <ChevronUp size={15} aria-hidden />
                </Button>
                <Button variant="icon" onClick={() => move(i, 1)} disabled={i === rows.length - 1 || busy !== null} aria-label={`Move ${r.label || "option"} down`}>
                  <ChevronDown size={15} aria-hidden />
                </Button>
                {!fixedOptions && (
                  <Button variant="icon" onClick={() => remove(r)} disabled={busy !== null} aria-label={`Remove ${r.label || "option"}`}>
                    <Trash2 size={15} aria-hidden />
                  </Button>
                )}
              </li>
            ))}
          </ul>

          {!fixedOptions ? (
            <div style={{ marginTop: 10 }}>
              <div className="bc-opt-row">
                <button type="button" className="bc-opt-icon" onClick={() => setPicker({ target: "new" })} aria-label={`Icon for the new option: ${newIcon ?? "none"}. Change`}>
                  {newIcon ? <Icon name={newIcon} size={17} /> : <Plus size={15} aria-hidden />}
                </button>
                <input
                  className="ui-input"
                  value={newLabel}
                  maxLength={40}
                  placeholder="Add an option, then press Enter"
                  aria-label="New option name"
                  onChange={(e) => {
                    setNewLabel(e.target.value);
                    setErrors((er) => ({ ...er, options: undefined }));
                  }}
                  onKeyDown={(e) => {
                    if (e.key === "Enter") {
                      e.preventDefault();
                      addOption();
                    }
                  }}
                />
                <Button variant="secondary" size="sm" onClick={addOption} disabled={!newLabel.trim() || busy !== null} loading={busy === "add"} loadingLabel="Adding">
                  Add
                </Button>
              </div>
            </div>
          ) : (
            <p style={{ fontSize: 13, color: "var(--fg-muted)", marginTop: 10 }}>The values of this built-in filter are fixed because the grader relies on them. You can rename the options, change their icons and reorder them, and the new names show everywhere.</p>
          )}
          {errors.options && (
            <p role="alert" style={{ fontSize: 13, color: "var(--fail-text)", marginTop: 8 }}>
              {errors.options}
            </p>
          )}
        </div>

        <div>
          <span style={mono}>How students see it</span>
          <div className="bc-fb-group" style={{ marginTop: 10, padding: "12px 14px", border: "1px dashed var(--border-strong)", borderRadius: "var(--r-md)" }} aria-label="Preview">
            <span className="bc-fb-label mono" style={{ fontSize: 10, letterSpacing: "0.14em", textTransform: "uppercase", color: "var(--fg-faint)" }}>
              <Icon name={icon} size={12} />
              {name.trim() || "Name"}
            </span>
            {previewOptions.length === 0 ? (
              <span style={{ fontSize: 13, color: "var(--fg-faint)" }}>Options appear here as you add them.</span>
            ) : (
              previewOptions.slice(0, 8).map((o) => (
                <span key={o.key} className="bc-chip" aria-hidden>
                  {o.icon && <Icon name={o.icon} size={13} />}
                  {o.label}
                </span>
              ))
            )}
          </div>
        </div>
      </div>

      <div style={{ display: "flex", justifyContent: "flex-end", gap: 8, padding: "14px 24px 18px", borderTop: "1px solid var(--border)" }}>
        <Button variant="secondary" onClick={onClose}>
          {current ? "Close" : "Cancel"}
        </Button>
        <Button variant="primary" onClick={save} loading={busy === "save"} loadingLabel={isNew ? "Creating" : "Saving"} disabled={Boolean(current) && !changed}>
          {isNew ? "Create filter" : "Save changes"}
        </Button>
      </div>

      {picker && (
        <IconPicker
          value={picker.target === "filter" ? icon : picker.target === "new" ? newIcon : (rows.find((r) => r.key === picker.key)?.icon ?? null)}
          allowNone={picker.target !== "filter"}
          onClose={() => setPicker(null)}
          onPick={(n) => {
            if (picker.target === "filter") setIcon(n ?? "tag");
            else if (picker.target === "new") setNewIcon(n);
            else setRowIcon(picker.key, n);
            setPicker(null);
          }}
        />
      )}
      {confirm && (
        <ConfirmDialog
          title={`Remove "${confirm.label}"?`}
          body={`${confirm.usage} ${confirm.usage === 1 ? "problem uses" : "problems use"} this option. It will be removed from ${confirm.usage === 1 ? "it" : "them"}${current?.binds_to === "topic" ? ", and the topic itself will be deleted" : ""}. This cannot be undone.`}
          confirmLabel="Remove option"
          busy={busy === confirm.key}
          onCancel={() => setConfirm(null)}
          onConfirm={() => remove(confirm, true)}
        />
      )}
    </Overlay>
  );
}
