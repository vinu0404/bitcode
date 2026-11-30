import type { Difficulty, Kind } from "./api";

export const DIFFICULTY_LEVEL: Record<Difficulty, number> = { easy: 1, medium: 2, hard: 3 };

export const KIND_ORDER: Kind[] = ["combinational", "sequential"];
export const KIND_LABEL: Record<Kind, string> = { combinational: "Combinational", sequential: "Sequential" };
export const KIND_SHORT: Record<Kind, string> = { combinational: "COMB", sequential: "SEQ" };

export const LANGUAGE_LABEL: Record<string, string> = { sv: "SV", v: "V" };
export const LANGUAGE_NAME: Record<string, string> = { sv: "SystemVerilog", v: "Verilog" };
export const LANGUAGE_EXT: Record<string, string> = { sv: "sv", v: "v" };

export function padNumber(n: number): string {
  return String(n).padStart(4, "0");
}

export function pad2(n: number): string {
  return String(n).padStart(2, "0");
}
