"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { motion } from "framer-motion";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useMemo, useRef, useState } from "react";
import AppHeader from "@/components/bc/AppHeader";
import CommandPalette from "@/components/bc/CommandPalette";
import FilterBar, { activeChips, type FilterValue } from "@/components/bc/FilterBar";
import { DifficultySignal, KindChip, LanguageChip } from "@/components/bc/Marks";
import { EmptyState, TraceLoader } from "@/components/bc/States";
import { StatusIcon } from "@/components/bc/Status";
import Button, { ArrowIcon } from "@/components/ui/Button";
import Pager from "@/components/ui/Pager";
import { getProblem, listProblems, type ProblemListItem, type ProblemStatus } from "@/lib/api";
import { pad2, padNumber } from "@/lib/meta";
import { useFilterName, useFiltersQuery, useOption } from "@/lib/useFilters";
import { useHotkeys } from "@/lib/hotkeys";
import { useRequireAuth } from "@/lib/useRequireAuth";
import { markTransitionReady, navigateWithTransition, vtName } from "@/lib/viewTransition";

const PAGE_SIZE = 50;

const STATUS_ICON: Record<ProblemStatus, { kind: "pass" | "warn" | "pending"; label: string }> = {
  solved: { kind: "pass", label: "Solved" },
  attempted: { kind: "warn", label: "Attempted" },
  new: { kind: "pending", label: "New" },
};

export default function ProblemsPage() {
  return (
    <Suspense fallback={null}>
      <ProblemsPageInner />
    </Suspense>
  );
}

function ProblemsPageInner() {
  const authed = useRequireAuth();
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();

  // What can be filtered is data: the admin defines it, the API lists it.
  const defsQuery = useFiltersQuery();
  const defs = useMemo(() => defsQuery.data ?? [], [defsQuery.data]);

  // The URL is the state: ?difficulty=easy,medium&skill=fsm&status=new&q=...
  const value: FilterValue = useMemo(() => {
    const picked: Record<string, string[]> = {};
    for (const d of defs) {
      const raw = params.get(d.slug);
      if (raw) picked[d.slug] = raw.split(",").filter(Boolean);
    }
    return { filters: picked, status: (params.get("status") as ProblemStatus) || undefined };
  }, [defs, params]);
  const q = params.get("q") || undefined;
  const offset = Number(params.get("offset") || 0);

  // The search box types into local state; the URL (and the query) follow
  // 300ms after the last keystroke.
  const [search, setSearch] = useState(q ?? "");
  const searchRef = useRef<HTMLInputElement>(null);

  function setParam(key: string, value: string | undefined) {
    const next = new URLSearchParams(params.toString());
    if (value) next.set(key, value);
    else next.delete(key);
    if (key !== "offset") next.delete("offset");
    const qs = next.toString();
    router.replace(`${pathname}${qs ? `?${qs}` : ""}`, { scroll: false });
  }

  function setValue(next: FilterValue) {
    const qs = new URLSearchParams(params.toString());
    for (const d of defs) {
      const vals = next.filters[d.slug];
      if (vals?.length) qs.set(d.slug, vals.join(","));
      else qs.delete(d.slug);
    }
    if (next.status) qs.set("status", next.status);
    else qs.delete("status");
    qs.delete("offset");
    router.replace(`${pathname}${qs.toString() ? `?${qs}` : ""}`, { scroll: false });
  }

  useEffect(() => {
    const t = setTimeout(() => {
      if ((q ?? "") !== search.trim()) setParam("q", search.trim() || undefined);
    }, 300);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [search]);

  useHotkeys([{ combo: "/", handler: () => searchRef.current?.focus(), allowInInputs: false }]);

  const query = useQuery({
    queryKey: ["problems", value, q, offset],
    queryFn: () => listProblems({ filters: value.filters, status: value.status, q, limit: PAGE_SIZE, offset }),
    // Wait for the filter list: without it a URL like ?skill=fsm would load unfiltered first.
    enabled: authed === true && (defsQuery.isSuccess || defsQuery.isError),
    placeholderData: (prev) => prev,
  });

  // Coming back from a problem: the rows are on screen, let the morph run.
  useEffect(() => {
    if (query.data) markTransitionReady();
  }, [query.data]);

  const chips = activeChips(defs, value);
  const anyFilter = chips.length > 0 || Boolean(q);
  const items = query.data?.items ?? [];

  return (
    <>
      <AppHeader />
      <CommandPalette />
      <main style={{ maxWidth: 1240, margin: "0 auto", padding: "56px 24px 96px" }}>
        <div style={{ display: "flex", alignItems: "flex-end", justifyContent: "space-between", gap: 24, flexWrap: "wrap", marginBottom: 32 }}>
          <h1 className="display" style={{ fontSize: "clamp(56px, 9vw, 120px)" }}>
            Problems.
          </h1>
          <p className="mono tnum" role="status" aria-live="polite" style={{ fontSize: 12, color: "var(--fg-muted)", letterSpacing: "0.08em", paddingBottom: 10 }}>
            {query.data ? `${pad2(query.data.total)} ${query.data.total === 1 ? "PROBLEM" : "PROBLEMS"}${anyFilter ? " MATCH" : ""}` : " "}
          </p>
        </div>

        <FilterBar
          defs={defs}
          loading={defsQuery.isLoading}
          error={defsQuery.isError}
          onRetry={() => defsQuery.refetch()}
          value={value}
          onChange={setValue}
          search={search}
          searchRef={searchRef}
          onSearch={setSearch}
        />

        <section
          aria-label="Problem list"
          aria-busy={query.isFetching}
          style={{ border: "1px solid var(--border)", borderTop: 0, borderRadius: "0 0 var(--r-md) var(--r-md)", overflow: "hidden" }}
        >
          <ListHeader />
          {authed === null || (query.isLoading && !query.data) ? (
            <TraceLoader label="Loading problems" />
          ) : query.isError ? (
            <EmptyState
              tone="error"
              title="Could not load problems"
              body={(query.error as Error).message}
              action={
                <Button variant="secondary" size="sm" onClick={() => query.refetch()}>
                  Try again
                </Button>
              }
            />
          ) : items.length === 0 ? (
            <EmptyState
              title={anyFilter ? "No problems match these filters" : "No problems published yet"}
              body={anyFilter ? "Remove one of these to widen the search." : "Published problems appear here."}
              extra={
                anyFilter ? (
                  <div style={{ display: "flex", flexWrap: "wrap", gap: 8, justifyContent: "center", maxWidth: 520 }}>
                    {chips.map((c) => (
                      <button key={c.key} className="bc-chip" onClick={() => setValue(c.remove(value))} aria-label={`Remove filter ${c.label}`}>
                        {c.label}
                        <svg width="9" height="9" viewBox="0 0 10 10" aria-hidden>
                          <path d="M2 2l6 6M8 2l-6 6" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
                        </svg>
                      </button>
                    ))}
                    {q && (
                      <button
                        className="bc-chip"
                        onClick={() => {
                          setSearch("");
                          setParam("q", undefined);
                        }}
                        aria-label={`Remove search ${q}`}
                      >
                        {`"${q}"`}
                        <svg width="9" height="9" viewBox="0 0 10 10" aria-hidden>
                          <path d="M2 2l6 6M8 2l-6 6" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
                        </svg>
                      </button>
                    )}
                  </div>
                ) : undefined
              }
              action={
                anyFilter ? (
                  <Button variant="secondary" size="sm" onClick={() => router.replace(pathname)}>
                    Clear filters
                  </Button>
                ) : undefined
              }
            />
          ) : (
            <motion.div initial="hidden" animate="show" variants={{ hidden: {}, show: { transition: { staggerChildren: 0.03 } } }}>
              {items.map((p) => (
                <ProblemRow key={p.id} p={p} />
              ))}
            </motion.div>
          )}
        </section>

        {query.data && (
          <Pager total={query.data.total} limit={PAGE_SIZE} offset={offset} onOffsetChange={(o) => setParam("offset", o ? String(o) : undefined)} />
        )}
      </main>
    </>
  );
}

/** A column heading is the name the admin gave that filter. */
function NameCell({ slug }: { slug: string }) {
  const n = useFilterName(slug);
  return <>{n.state === "ready" || n.state === "fallback" ? n.label : ""}</>;
}

function ListHeader() {
  const cell: React.CSSProperties = { fontSize: 10, letterSpacing: "0.14em", textTransform: "uppercase", color: "var(--fg-faint)" };
  return (
    <div className="bc-row mono" style={{ minHeight: 36, padding: "0 20px", background: "var(--bg-subtle)" }} aria-hidden>
      <span />
      <span style={cell}>No.</span>
      <span style={cell}>Title</span>
      <span className="bc-hide-narrow" style={cell}>
        <NameCell slug="kind" />
      </span>
      <span className="bc-hide-narrow" style={cell}>
        <NameCell slug="language" />
      </span>
      <span className="bc-hide-narrow" style={cell}>
        <NameCell slug="difficulty" />
      </span>
      <span className="bc-hide-narrow" style={{ ...cell, textAlign: "right" }}>
        Accept
      </span>
      <span />
    </div>
  );
}

function ProblemRow({ p }: { p: ProblemListItem }) {
  const router = useRouter();
  const qc = useQueryClient();
  const status = STATUS_ICON[p.status];
  const href = `/bitcode/${p.slug}`;
  // Fetch the problem on intent, so the morph into the workspace never
  // waits on the network.
  const prefetch = () => qc.prefetchQuery({ queryKey: ["problem", p.slug], queryFn: () => getProblem(p.slug), staleTime: 30_000 });
  const topic = p.topics.map((t) => t.name).join(", ");
  const level = useOption("difficulty", p.difficulty);
  const levelName = level.state === "ready" || level.state === "fallback" ? level.label : null;
  return (
    <motion.div variants={{ hidden: { opacity: 0, y: 6 }, show: { opacity: 1, y: 0, transition: { duration: 0.3, ease: [0.16, 1, 0.3, 1] } } }}>
      <Link
        href={href}
        onMouseEnter={prefetch}
        onFocus={prefetch}
        onClick={(e) => {
          if (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || e.button !== 0) return;
          e.preventDefault();
          navigateWithTransition(router, href);
        }}
        className="bc-row"
        aria-label={[`${padNumber(p.number)} ${p.title}`, levelName, status.label].filter(Boolean).join(", ")}
      >
        <span title={status.label} style={{ display: "inline-flex" }}>
          <StatusIcon kind={status.kind} size={16} />
        </span>
        <span className="mono tnum" style={{ fontSize: 13, color: "var(--fg-muted)", viewTransitionName: vtName("num", p.slug) } as React.CSSProperties}>
          {padNumber(p.number)}
        </span>
        <span className="bc-row-title" style={{ minWidth: 0 }}>
          <span
            style={{
              display: "block",
              width: "fit-content",
              maxWidth: "100%",
              fontSize: 18,
              fontWeight: 600,
              lineHeight: 1.25,
              overflow: "hidden",
              textOverflow: "ellipsis",
              whiteSpace: "nowrap",
              viewTransitionName: vtName("title", p.slug),
            } as React.CSSProperties}
          >
            {p.title}
          </span>
          {topic && <span style={{ display: "block", fontSize: 13, color: "var(--fg-muted)", marginTop: 2 }}>{topic}</span>}
        </span>
        <span className="bc-hide-narrow">
          <KindChip kind={p.kind} />
        </span>
        <span className="bc-hide-narrow">
          <LanguageChip language={p.language} />
        </span>
        <span className="bc-hide-narrow">
          <DifficultySignal difficulty={p.difficulty} />
        </span>
        <span className="bc-hide-narrow mono tnum" style={{ fontSize: 13, color: "var(--fg-muted)", textAlign: "right" }}>
          {p.acceptance === null ? "--" : `${Math.round(p.acceptance)}%`}
        </span>
        <span className="bc-solve" aria-hidden>
          <ArrowIcon />
        </span>
      </Link>
    </motion.div>
  );
}
