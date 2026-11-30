"use client";

import type { LucideIcon } from "lucide-react";
import { useEffect, useState } from "react";

let loaded: Record<string, LucideIcon> | null = null;
let loading: Promise<Record<string, LucideIcon>> | null = null;

/** The curated icon map, fetched once and shared. Components render a blank
 * box of the same size until it arrives, so nothing shifts. */
export function useIconMap(): Record<string, LucideIcon> | null {
  const [map, setMap] = useState(loaded);
  useEffect(() => {
    if (loaded) return;
    loading ??= import("@/lib/icons").then((m) => (loaded = m.ICONS));
    let alive = true;
    loading.then((m) => alive && setMap(m));
    return () => {
      alive = false;
    };
  }, []);
  return map;
}

export default function Icon({ name, size = 16, className }: { name?: string | null; size?: number; className?: string }) {
  const map = useIconMap();
  if (!map) return <span aria-hidden style={{ display: "inline-block", width: size, height: size, flex: "none" }} />;
  const Glyph = (name && map[name]) || map.tag;
  return <Glyph size={size} strokeWidth={1.75} aria-hidden className={className} style={{ flex: "none" }} />;
}
