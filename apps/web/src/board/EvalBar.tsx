import { Box, Text, Tooltip } from "@mantine/core";
import { useEffect, useRef, useState } from "react";
import type { Score } from "@schema";
import { formatScore, winChance } from "@/lib/chess";
import type { Orientation } from "@/state/settings";

interface Props {
  score: Score | null;
  orientation: Orientation;
  /** Shown in the tooltip, e.g. "mock engine" or "depth 18". */
  note?: string;
  /** Replaces the score text, e.g. "1-0" once the game is decided on the board. */
  result?: string;
  /** Position changed; previous score is shown until a fresh evaluation arrives. */
  pending?: boolean;
}

/** Persistent vertical evaluation bar (White's POV) with smooth animated transitions. */
export function EvalBar({ score, orientation, note, result, pending = false }: Props) {
  // Keep the last known score so remounts / position changes don't snap to 50%.
  const lastScore = useRef<Score | null>(score);
  if (score) lastScore.current = score;
  const shown = score ?? lastScore.current;

  const targetWhite = shown ? winChance(shown) : 50;
  const [white, setWhite] = useState(targetWhite);

  useEffect(() => {
    // Animate on the next frame so CSS transitions run from the previous height.
    const id = requestAnimationFrame(() => setWhite(targetWhite));
    return () => cancelAnimationFrame(id);
  }, [targetWhite]);

  const label = result ?? (shown ? formatScore(shown, 1).replace(/^[+-]/, "") : "");
  const whiteAhead = shown ? (shown.type === "mate" ? shown.value > 0 : shown.value >= 0) : true;
  const isMate = shown?.type === "mate";

  const blackPart = (
    <Box key="b" className="eval-part eval-black" style={{ height: `${100 - white}%` }}>
      {shown && !whiteAhead && (
        <Text
          fz={10}
          fw={600}
          ta="center"
          py={3}
          mt={orientation === "black" ? "auto" : undefined}
          c="gray.2"
          className={isMate ? "eval-mate" : undefined}
        >
          {label}
        </Text>
      )}
    </Box>
  );
  const whitePart = (
    <Box key="w" className="eval-part eval-white" style={{ height: `${white}%` }}>
      {shown && whiteAhead && (
        <Text
          fz={10}
          fw={600}
          ta="center"
          py={3}
          mt={orientation === "white" ? "auto" : undefined}
          c="dark.8"
          className={isMate ? "eval-mate" : undefined}
        >
          {label}
        </Text>
      )}
    </Box>
  );
  const parts = orientation === "white" ? [blackPart, whitePart] : [whitePart, blackPart];

  return (
    <Tooltip
      position="right"
      disabled={!shown}
      label={result ?? (shown ? `${formatScore(shown)}${note ? ` · ${note}` : ""}${pending ? " · pending" : ""}` : undefined)}
    >
      <Box
        className={`eval-bar${pending ? " eval-pending" : ""}`}
        aria-label={shown ? `Evaluation ${formatScore(shown)}${pending ? " (updating)" : ""}` : "No evaluation"}
      >
        {parts}
      </Box>
    </Tooltip>
  );
}
