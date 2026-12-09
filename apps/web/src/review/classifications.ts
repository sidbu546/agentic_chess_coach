/** KnightLife Game Review classification display (Phase 9B). */

export type ReviewClass =
  | "brilliant"
  | "great"
  | "best"
  | "excellent"
  | "good"
  | "inaccuracy"
  | "mistake"
  | "miss"
  | "blunder"
  | "book"
  | "unclassified";

export const CLASS_META: Record<
  ReviewClass,
  { label: string; glyph: string; color: string; nag?: number }
> = {
  brilliant: { label: "Brilliant", glyph: "!!", color: "#2ec4b6", nag: 3 },
  great: { label: "Great", glyph: "!", color: "#3b82f6", nag: 1 },
  best: { label: "Best", glyph: "★", color: "#22c55e" },
  excellent: { label: "Excellent", glyph: "●", color: "#4ade80" },
  good: { label: "Good", glyph: "○", color: "#86efac" },
  inaccuracy: { label: "Inaccuracy", glyph: "?!", color: "#eab308", nag: 6 },
  mistake: { label: "Mistake", glyph: "?", color: "#f97316", nag: 2 },
  miss: { label: "Miss", glyph: "✕", color: "#ef4444" },
  blunder: { label: "Blunder", glyph: "??", color: "#dc2626", nag: 4 },
  book: { label: "Book", glyph: "📖", color: "#a78b5b" },
  unclassified: { label: "Unclassified", glyph: "·", color: "#94a3b8" },
};

export const CLASS_ORDER: ReviewClass[] = [
  "brilliant",
  "great",
  "best",
  "excellent",
  "good",
  "inaccuracy",
  "mistake",
  "miss",
  "blunder",
  "book",
];

export function classMeta(c: string | null | undefined) {
  if (c && c in CLASS_META) return CLASS_META[c as ReviewClass];
  return CLASS_META.unclassified;
}
