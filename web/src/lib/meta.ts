import type { Difficulty } from "./api";

/** Drawn as bars, not named: the names come from the filters the admin edits. */
export const DIFFICULTY_LEVEL: Record<Difficulty, number> = { easy: 1, medium: 2, hard: 3 };

/** The file extension of a language: a format, not a name. */
export const LANGUAGE_EXT: Record<string, string> = { sv: "sv", v: "v" };

export function padNumber(n: number): string {
  return String(n).padStart(4, "0");
}

export function pad2(n: number): string {
  return String(n).padStart(2, "0");
}
