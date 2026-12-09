/** Split a multi-game PGN blob into individual game texts (headers + moves). */

export type PgnGamePreview = {
  index: number;
  text: string;
  event?: string;
  white?: string;
  black?: string;
  result?: string;
  date?: string;
};

function tag(text: string, name: string): string | undefined {
  const m = text.match(new RegExp(`\\[${name}\\s+"([^"]*)"\\]`, "i"));
  return m?.[1]?.trim() || undefined;
}

/** Split on a new `[Event ` that starts a subsequent game (PGN convention). */
export function splitPgnGames(raw: string): string[] {
  const text = raw.replace(/^\uFEFF/, "").trim();
  if (!text) return [];
  const parts = text.split(/\n(?=\[Event\s+")/i);
  const games = parts.map((p) => p.trim()).filter(Boolean);
  return games.length ? games : [text];
}

export function previewPgnGames(raw: string): PgnGamePreview[] {
  return splitPgnGames(raw).map((g, index) => ({
    index,
    text: g,
    event: tag(g, "Event"),
    white: tag(g, "White"),
    black: tag(g, "Black"),
    result: tag(g, "Result"),
    date: tag(g, "Date"),
  }));
}
