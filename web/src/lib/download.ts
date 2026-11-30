import type { Waveform } from "@/lib/api";

/** Save text as a file in the browser. */
export function downloadText(filename: string, text: string, mime = "text/plain") {
  const url = URL.createObjectURL(new Blob([text], { type: `${mime};charset=utf-8` }));
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

/** A filename-safe stamp like 20260131-142530. */
export function stamp(d = new Date()): string {
  const p = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}${p(d.getMonth() + 1)}${p(d.getDate())}-${p(d.getHours())}${p(d.getMinutes())}${p(d.getSeconds())}`;
}

/** Short VCD identifiers: printable ASCII from "!" upwards. */
function vcdId(n: number): string {
  let s = "";
  let i = n;
  do {
    s += String.fromCharCode(33 + (i % 94));
    i = Math.floor(i / 94) - 1;
  } while (i >= 0);
  return s;
}

/** Build a VCD file from the waveform the server already cut to what students
 * may see. Nothing here asks the server for more. */
export function waveformToVcd(wave: Waveform, scope: string): string {
  const safe = (s: string) => s.replace(/[^A-Za-z0-9_$.\[\]]/g, "_");
  const out: string[] = ["$version Bitcode $end", "$timescale 1ns $end", `$scope module ${safe(scope) || "top"} $end`];
  wave.signals.forEach((s, i) => out.push(`$var wire ${Math.max(1, s.width)} ${vcdId(i)} ${safe(s.name)} $end`));
  out.push("$upscope $end", "$enddefinitions $end");

  const byTime = new Map<number, string[]>();
  wave.signals.forEach((s, i) => {
    const id = vcdId(i);
    for (const [t, v] of s.changes) {
      const key = Math.max(0, Math.round(t));
      const val = s.width > 1 ? `b${v} ${id}` : `${v}${id}`;
      byTime.set(key, [...(byTime.get(key) ?? []), val]);
    }
  });
  for (const t of [...byTime.keys()].sort((a, b) => a - b)) {
    out.push(`#${t}`, ...byTime.get(t)!);
  }
  out.push(`#${Math.max(0, Math.round(wave.end_time))}`);
  return out.join("\n") + "\n";
}
