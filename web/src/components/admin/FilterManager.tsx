"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowDown, ArrowUp, GripVertical, Lock, Pencil, Plus, Trash2 } from "lucide-react";
import { useState } from "react";
import { useToast } from "@/components/bc/Toasts";
import Badge from "@/components/ui/Badge";
import Button from "@/components/ui/Button";
import Icon from "@/components/ui/Icon";
import { adminDeleteFilter, adminListFilters, adminReorderFilters, adminUpdateFilter, type AdminFilter } from "@/lib/api";
import { describeError } from "@/lib/errors";
import ConfirmDialog from "./ConfirmDialog";
import FilterPanel from "./FilterPanel";

export default function FilterManager() {
  const qc = useQueryClient();
  const toast = useToast();
  const [editing, setEditing] = useState<AdminFilter | "new" | null>(null);
  const [deleting, setDeleting] = useState<AdminFilter | null>(null);
  const [dragId, setDragId] = useState<string | null>(null);

  const q = useQuery({ queryKey: ["admin-filters"], queryFn: adminListFilters });
  const filters = q.data ?? [];

  const refresh = () => {
    qc.invalidateQueries({ queryKey: ["admin-filters"] });
    qc.invalidateQueries({ queryKey: ["filters"] });
  };
  const fail = (err: unknown, doing: string) => {
    const e = describeError(err, doing);
    toast({ kind: e.kind, title: e.title, body: e.body });
  };

  const reorder = useMutation({
    mutationFn: (ids: string[]) => adminReorderFilters(ids),
    onMutate: async (ids) => {
      await qc.cancelQueries({ queryKey: ["admin-filters"] });
      const prev = qc.getQueryData<AdminFilter[]>(["admin-filters"]);
      if (prev) qc.setQueryData(["admin-filters"], ids.map((id) => prev.find((f) => f.id === id)!).filter(Boolean));
      return { prev };
    },
    onError: (err, _ids, ctx) => {
      if (ctx?.prev) qc.setQueryData(["admin-filters"], ctx.prev);
      fail(err, "reorder the filters");
    },
    onSettled: refresh,
  });

  const toggle = useMutation({
    mutationFn: (f: AdminFilter) => adminUpdateFilter(f.id, { active: !f.active }),
    onSuccess: (f) => toast({ kind: "success", title: f.active ? "Shown to students" : "Hidden from students", body: f.name }),
    onError: (err) => fail(err, "update the filter"),
    onSettled: refresh,
  });

  const remove = useMutation({
    mutationFn: (f: AdminFilter) => adminDeleteFilter(f.id, f.usage_problems > 0),
    onSuccess: (_d, f) => {
      toast({ kind: "success", title: "Filter deleted", body: f.name });
      setDeleting(null);
    },
    onError: (err) => fail(err, "delete the filter"),
    onSettled: refresh,
  });

  function move(index: number, dir: -1 | 1) {
    const j = index + dir;
    if (j < 0 || j >= filters.length) return;
    const ids = filters.map((f) => f.id);
    [ids[index], ids[j]] = [ids[j], ids[index]];
    reorder.mutate(ids);
  }

  function drop(targetId: string) {
    if (!dragId || dragId === targetId) return;
    const ids = filters.map((f) => f.id).filter((id) => id !== dragId);
    ids.splice(ids.indexOf(targetId), 0, dragId);
    setDragId(null);
    reorder.mutate(ids);
  }

  return (
    <div>
      <div style={{ display: "flex", alignItems: "flex-end", justifyContent: "space-between", gap: 16, flexWrap: "wrap", marginBottom: 24 }}>
        <div>
          <h1 style={{ fontSize: 28, fontWeight: 600 }}>Filters</h1>
          <p style={{ color: "var(--fg-muted)", marginTop: 6, maxWidth: 560 }}>How problems are categorised and how students browse them. New filters appear in the problem editor and the student list straight away.</p>
        </div>
        <Button variant="primary" onClick={() => setEditing("new")}>
          <Plus size={16} aria-hidden /> New filter
        </Button>
      </div>

      {q.isLoading ? (
        <ul className="bc-flt-list" aria-busy="true" aria-label="Loading filters">
          {[0, 1, 2, 3].map((i) => (
            <li key={i} className="bc-flt-row" style={{ height: 76 }}>
              <span className="bc-skel" style={{ width: 40, height: 40, borderRadius: 10 }} />
              <span className="bc-skel" style={{ width: 180, height: 14 }} />
            </li>
          ))}
        </ul>
      ) : q.isError ? (
        <div role="alert" style={{ padding: 24, border: "1px solid var(--border-strong)", borderRadius: "var(--r-md)" }}>
          <p style={{ fontWeight: 600 }}>Could not load filters.</p>
          <Button variant="secondary" onClick={() => q.refetch()} style={{ marginTop: 12 }}>
            Try again
          </Button>
        </div>
      ) : (
        <ul className="bc-flt-list" aria-label="Filters, in the order students see them">
          {filters.map((f, i) => (
            <li
              key={f.id}
              className={dragId === f.id ? "bc-flt-row bc-flt-drag" : "bc-flt-row"}
              draggable
              onDragStart={() => setDragId(f.id)}
              onDragEnd={() => setDragId(null)}
              onDragOver={(e) => e.preventDefault()}
              onDrop={() => drop(f.id)}
              style={{ opacity: f.active ? 1 : 0.7 }}
            >
              <span className="bc-flt-grip" aria-hidden title="Drag to reorder">
                <GripVertical size={16} />
              </span>
              <span className="bc-flt-icon" aria-hidden>
                <Icon name={f.icon} size={20} />
              </span>
              <div style={{ minWidth: 0, flex: 1 }}>
                <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                  <button type="button" className="bc-flt-name" onClick={() => setEditing(f)}>
                    {f.name}
                  </button>
                  <Badge tone="neutral">{f.selection === "single" ? "One option" : "Several options"}</Badge>
                  {f.required && <Badge tone="accent">Required</Badge>}
                  {f.builtin && (
                    <Badge tone="neutral">
                      <Lock size={11} aria-hidden /> Built-in
                    </Badge>
                  )}
                  {!f.active && <Badge tone="warn">Hidden</Badge>}
                </div>
                <p className="mono tnum" style={{ fontSize: 12, color: "var(--fg-faint)", marginTop: 6 }}>
                  {f.options.length} {f.options.length === 1 ? "option" : "options"} · used by {f.usage_problems} {f.usage_problems === 1 ? "problem" : "problems"} · {f.slug}
                </p>
              </div>
              <label className="bc-flt-switch" title={f.active ? "Shown to students" : "Hidden from students"}>
                <input type="checkbox" className="bc-switch" role="switch" checked={f.active} onChange={() => toggle.mutate(f)} aria-label={`${f.name}: shown to students`} />
              </label>
              <div className="bc-flt-actions">
                <Button variant="icon" onClick={() => move(i, -1)} disabled={i === 0 || reorder.isPending} aria-label={`Move ${f.name} up`}>
                  <ArrowUp size={15} aria-hidden />
                </Button>
                <Button variant="icon" onClick={() => move(i, 1)} disabled={i === filters.length - 1 || reorder.isPending} aria-label={`Move ${f.name} down`}>
                  <ArrowDown size={15} aria-hidden />
                </Button>
                <Button variant="icon" onClick={() => setEditing(f)} aria-label={`Edit ${f.name}`}>
                  <Pencil size={15} aria-hidden />
                </Button>
                {!f.builtin && (
                  <Button variant="icon" onClick={() => setDeleting(f)} aria-label={`Delete ${f.name}`}>
                    <Trash2 size={15} aria-hidden />
                  </Button>
                )}
              </div>
            </li>
          ))}
        </ul>
      )}

      {editing && <FilterPanel key={editing === "new" ? "new" : editing.id} filter={editing === "new" ? undefined : editing} onClose={() => setEditing(null)} />}
      {deleting && (
        <ConfirmDialog
          title={`Delete "${deleting.name}"?`}
          body={
            deleting.usage_problems > 0
              ? `${deleting.usage_problems} ${deleting.usage_problems === 1 ? "problem uses" : "problems use"} this filter. Its values will be removed from ${deleting.usage_problems === 1 ? "it" : "them"}. This cannot be undone.`
              : "No problems use this filter. This cannot be undone."
          }
          confirmLabel="Delete filter"
          busy={remove.isPending}
          onCancel={() => setDeleting(null)}
          onConfirm={() => remove.mutate(deleting)}
        />
      )}
    </div>
  );
}
