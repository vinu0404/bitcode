"use client";

import { useQuery } from "@tanstack/react-query";
import { listFilters, type FilterDef } from "./api";

/** One query key, one fetch, one cache: the filter bar, every chip and every
 * label read the same data, so an admin's rename shows up everywhere at once. */
export const FILTERS_KEY = ["filters"] as const;

export function useFiltersQuery() {
  return useQuery({ queryKey: FILTERS_KEY, queryFn: listFilters, staleTime: 60_000 });
}

export type Named =
  | { state: "loading" }
  /** The filter is switched off by an admin, so nothing about it is shown. */
  | { state: "off" }
  /** The name comes from the API. */
  | { state: "ready"; label: string; icon: string | null }
  /** The request failed, or the option is unknown: the stored value as it is. */
  | { state: "fallback"; label: string; icon: null };

export function findFilter(filters: FilterDef[] | undefined, slug: string): FilterDef | undefined {
  return filters?.find((f) => f.slug === slug);
}

/** The label and icon an admin gave one option of one filter, if it exists. */
export function optionOf(filters: FilterDef[] | undefined, filterSlug: string, value: string) {
  const option = findFilter(filters, filterSlug)?.options.find((o) => o.slug === value);
  return option ? { label: option.label, icon: option.icon } : null;
}

/** What to call `value` of the filter `filterSlug`. Never a guess: while the
 * filters load there is no label, so the old name can never flash. */
export function useOption(filterSlug: string, value: string): Named {
  const q = useFiltersQuery();
  if (q.isPending) return { state: "loading" };
  if (q.isError && !q.data) return { state: "fallback", label: value, icon: null };
  const filter = findFilter(q.data, filterSlug);
  if (!filter) return { state: "off" };
  const o = optionOf(q.data, filterSlug, value);
  return o ? { state: "ready", ...o } : { state: "fallback", label: value, icon: null };
}

/** The name an admin gave the filter itself ("Type", "Level", ...). */
export function useFilterName(filterSlug: string): Named {
  const q = useFiltersQuery();
  if (q.isPending) return { state: "loading" };
  if (q.isError && !q.data) return { state: "fallback", label: filterSlug, icon: null };
  const filter = findFilter(q.data, filterSlug);
  return filter ? { state: "ready", label: filter.name, icon: filter.icon } : { state: "off" };
}

/** Plain-text labels for places that build strings in bulk (search results,
 * menus). The returned function gives null while loading or when the filter
 * is off, so callers simply leave the label out; if the request failed it
 * gives the stored value as it is. */
export function useLabeller(): (filterSlug: string, value: string) => string | null {
  const q = useFiltersQuery();
  return (filterSlug, value) => {
    if (q.isPending) return null;
    if (q.isError && !q.data) return value;
    if (!findFilter(q.data, filterSlug)) return null;
    return optionOf(q.data, filterSlug, value)?.label ?? value;
  };
}
