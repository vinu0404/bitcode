"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const TABS = [
  { href: "/admin", label: "Problems", match: (p: string) => p === "/admin" || p.startsWith("/admin/problems") },
  { href: "/admin/filters", label: "Filters", match: (p: string) => p.startsWith("/admin/filters") },
];

export default function AdminNav() {
  const path = usePathname() ?? "";
  return (
    <nav aria-label="Admin sections" className="bc-admin-nav">
      {TABS.map((t) => {
        const on = t.match(path);
        return (
          <Link key={t.href} href={t.href} className={on ? "bc-admin-tab bc-admin-tab-on" : "bc-admin-tab"} aria-current={on ? "page" : undefined}>
            {t.label}
          </Link>
        );
      })}
    </nav>
  );
}
