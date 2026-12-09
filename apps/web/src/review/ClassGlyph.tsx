import { BOOK_BADGE_URL, EXCELLENT_BADGE_URL } from "./iconAssets";
import { classMeta } from "./classifications";

/** Classification disc — Chess.com badge rasters for book/excellent; text glyphs otherwise. */
export function ClassGlyph({
  cls,
  size = 22,
  title,
}: {
  cls: string | null | undefined;
  size?: number;
  title?: string;
}) {
  const meta = classMeta(cls);
  const src = cls === "book" ? BOOK_BADGE_URL : cls === "excellent" ? EXCELLENT_BADGE_URL : null;

  if (src) {
    return (
      <img
        className="review-class-icon review-class-icon--img"
        src={src}
        width={size}
        height={size}
        alt={meta.label}
        title={title ?? meta.label}
        draggable={false}
      />
    );
  }

  // Sized to fill the disc like Book/Excellent — 2-char glyphs keep a bit more margin.
  const glyphScale = meta.glyph.length > 1 ? 0.52 : 0.62;

  return (
    <span
      className="review-class-icon"
      style={{
        background: meta.color,
        width: size,
        height: size,
        fontSize: size * glyphScale,
        color: "#fff",
      }}
      title={title ?? meta.label}
      aria-label={meta.label}
    >
      {meta.glyph}
    </span>
  );
}
