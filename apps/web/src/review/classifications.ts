/** KnightLife Game Review classification display (Phase 9B). */

import { BOOK_BADGE_DATA_URI, BOOK_BADGE_URL, EXCELLENT_BADGE_DATA_URI, EXCELLENT_BADGE_URL } from "./iconAssets";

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
  best: { label: "Best Move", glyph: "★", color: "#26c281" },
  // Colors sampled from Chess.com badge PNGs; glyph rendered via raster badge.
  excellent: { label: "Excellent", glyph: "", color: "#8db55b" },
  good: { label: "Good", glyph: "✓", color: "#a3b891" },
  inaccuracy: { label: "Inaccuracy", glyph: "?!", color: "#f2c94c", nag: 6 },
  mistake: { label: "Mistake", glyph: "?", color: "#f2994a", nag: 2 },
  miss: { label: "Miss", glyph: "✕", color: "#eb5757" },
  blunder: { label: "Blunder", glyph: "??", color: "#eb5757", nag: 4 },
  book: { label: "Book Move", glyph: "", color: "#cea683" },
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

export function reviewBadgeUrl(cls: string | null | undefined): string | null {
  if (cls === "book") return BOOK_BADGE_URL;
  if (cls === "excellent") return EXCELLENT_BADGE_URL;
  return null;
}

/** Tiny inline badge <img> HTML for move-tree annotations. */
export function reviewBadgeImgHtml(cls: "book" | "excellent", size = 12): string {
  const src = cls === "book" ? BOOK_BADGE_URL : EXCELLENT_BADGE_URL;
  const label = CLASS_META[cls].label;
  return `<img src="${src}" width="${size}" height="${size}" alt="${label}" style="display:inline-block;vertical-align:middle;border-radius:999px" />`;
}

/** Board badge (100×100 chessground customSvg): top-right, no white rim (Chess.com-style). */
export function reviewBadgeSvg(cls: string, color: string): string {
  const key = (cls in CLASS_META ? cls : "unclassified") as ReviewClass;
  const meta = CLASS_META[key];
  // Top-right corner: center stays inside the square, disc crosses top + right edges.
  // viewBox 0..100; r≈18 → overhangs past 0/100 while cx/cy remain in-bounds.
  const cx = 90;
  const cy = 10;
  const r = 18;
  const diam = r * 2;

  if (key === "excellent" || key === "book") {
    const href = key === "book" ? BOOK_BADGE_DATA_URI : EXCELLENT_BADGE_DATA_URI;
    const x = cx - r;
    const y = cy - r;
    return `<image href="${href}" x="${x}" y="${y}" width="${diam}" height="${diam}" preserveAspectRatio="xMidYMid meet"/>`;
  }

  // Match ClassGlyph ratios: ~62% disc for 1-char, ~52% for 2-char.
  const fs = Math.round(diam * (meta.glyph.length > 1 ? 0.52 : 0.62));
  const ty = cy + fs * 0.35;
  return `<circle cx="${cx}" cy="${cy}" r="${r}" fill="${color}"/><text x="${cx}" y="${ty}" text-anchor="middle" font-size="${fs}" font-weight="800" font-family="system-ui,sans-serif" fill="#fff">${meta.glyph}</text>`;
}
