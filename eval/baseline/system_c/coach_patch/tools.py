"""The chess tools the coach's LLM can call.

Definitions are provider-neutral JSON Schema (strict: every property required, no extras), so the
same set works with any LLM adapter. Every tool is a thin wrapper over the chess truth API; results
are compact JSON with SAN moves and spelled-out scores.
"""
from __future__ import annotations

import json
from typing import Any

from .memory import THEMES, detect_patterns, material_given_away, opening_habits
from .board_text import describe_fact, fmt_score, position_brief
from .chess_client import ChessApiError, ChessClient

SAN_LIST = {"type": "array", "items": {"type": "string"}}

TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "name": "analyze_position",
        "description": (
            "Run Stockfish on the CURRENT position. Returns the engine's best candidate moves (SAN), each with a "
            "score from White's point of view and its principal variation. Use it for 'best move', 'who is better' "
            "and 'what is the plan' questions."
        ),
        "parameters": {
            "type": "object",
            "properties": {"multipv": {"type": "integer", "description": "Number of candidate lines, 1-5."}},
            "required": ["multipv"],
            "additionalProperties": False,
        },
    },
    {
        "name": "compare_moves",
        "description": (
            "Compare specific moves in the CURRENT position against the engine's best move. Returns, per move, how "
            "many centipawns it loses and structured differences (material won or lost, pins or checks created or "
            "removed, mates). Use it for 'why is X better than Y' or 'what about X?'."
        ),
        "parameters": {
            "type": "object",
            "properties": {"moves": {**SAN_LIST, "description": "1-5 moves in SAN, e.g. [\"Nf3\", \"Bxf7+\"]."}},
            "required": ["moves"],
            "additionalProperties": False,
        },
    },
    {
        "name": "explore_line",
        "description": (
            "Play a sequence of moves (SAN, alternating sides, starting with the side to move) from the CURRENT "
            "position and describe the resulting position: legality, check/mate/draw, rules-engine facts and the "
            "engine's view. Use it for 'what if' questions and to check a plan before you describe it."
        ),
        "parameters": {
            "type": "object",
            "properties": {"moves": {**SAN_LIST, "description": "1-40 moves (plies) in SAN, both sides alternating."}},
            "required": ["moves"],
            "additionalProperties": False,
        },
    },
    {
        "name": "review_game",
        "description": (
            "Go through every move the player made in the game on the board (both sides if their side is unknown) "
            "and report mistake patterns found by the rules engine: pieces left undefended, free pieces not taken, "
            "new pins on their pieces, and opening habits (knight to the edge, early queen, slow development). With "
            "a real engine it also reports each move's loss. Use it for questions about the whole game, the "
            "player's habits, or what they should stop repeating. Found patterns are saved to player memory."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "side": {
                    "type": ["string", "null"],
                    "enum": ["white", "black", "both", None],
                    "description": "The side the player plays. If the question says it ('I am Black'), use that; otherwise null (the board orientation).",
                }
            },
            "required": ["side"],
            "additionalProperties": False,
        },
    },
    {
        "name": "review_last_move",
        "description": (
            "Judge the move that led to the CURRENT position: centipawn loss versus the engine's best move in the "
            "previous position, the better alternative and what changed. Use it for 'was that a mistake?' or 'why "
            "was my last move bad?' when you are reviewing the move already played onto this board. For reviewing a "
            "named candidate or comparing alternatives with an explanation license, prefer review_move."
        ),
        "parameters": {"type": "object", "properties": {}, "required": [], "additionalProperties": False},
    },
    {
        "name": "review_move",
        "description": (
            "Review a played or proposed move in the CURRENT position and determine whether it is best, effectively "
            "equal, slightly worse, or meaningfully worse than Stockfish's best move, and whether a concrete "
            "explanation has actually been established. Returns verdict, explanation_mode (evidence license: NONE, "
            "SLIGHT_ONLY, CONCRETE, GRADUAL), gap, optional concrete anchor, a short refutation line, and forcedness. "
            "Prefer this for 'why was my move bad?', 'was this a mistake?', 'why is X better than Y?', or "
            "'what was wrong with Nf5?'. Do not invent a causal story beyond the returned explanation_mode."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "move": {"type": "string", "description": "The move to review, in SAN (e.g. \"Nf5\") or UCI."}
            },
            "required": ["move"],
            "additionalProperties": False,
        },
    },
]


def classify_loss(loss_cp: int) -> str:
    if loss_cp <= 20:
        return "best or near-best"
    if loss_cp <= 50:
        return "good"
    if loss_cp <= 100:
        return "inaccuracy"
    if loss_cp <= 300:
        return "mistake"
    return "blunder"


def numbered(sans: list[str], fullmove: int, white_to_move: bool) -> str:
    out, n, white = [], fullmove, white_to_move
    for i, s in enumerate(sans):
        if white:
            out.append(f"{n}. {s}")
        else:
            out.append(f"{n}... {s}" if i == 0 else s)
            n += 1
        white = not white
    return " ".join(out)


def describe_difference(d: dict[str, Any]) -> str:
    k = d.get("kind")
    if k == "material":
        return f"material balance goes from {d['balance_cp_before'] / 100:+.0f} to {d['balance_cp_after'] / 100:+.0f} pawns (White minus Black) after {d['after_plies']} plies"
    if k == "mate":
        return f"forced mate in {d['in_moves']} for {d['winner']}"
    if k in ("fact_created", "fact_removed"):
        text = describe_fact(d["fact"]) or d["fact"].get("kind", "fact")
        return f"after {d['at_ply']} plies {'appears' if k == 'fact_created' else 'disappears'}: {text}"
    return json.dumps(d)


class ChessTools:
    """Executes tool calls for one coach request, against one position."""

    def __init__(
        self,
        client: ChessClient,
        position: dict[str, Any],
        fen: str,
        limits: dict[str, Any],
        engine_real: bool = True,
        player_color: str | None = None,
        game_sans: list[str] | None = None,
    ):
        self.client = client
        self.position = position
        self.fen = fen
        self.limits = limits
        self.engine_real = engine_real  # from /v1/health; False against the mock
        self.used: list[str] = []  # chess API endpoints called, shown in the UI
        self.called: list[str] = []  # coach tools the model called, in order (for the evaluation harness)
        self.engine_is_mock = not engine_real
        self.player_color = player_color  # None = unknown, review both sides
        self.game_sans = game_sans or []
        # Mistakes found in the player's moves by review_last_move / review_game; player memory stores them.
        self.mistakes: list[dict[str, Any]] = []

    def _note(self, endpoint: str) -> None:
        if endpoint not in self.used:
            self.used.append(endpoint)

    @property
    def _fullmove(self) -> int:
        return int(self.fen.split()[5])

    @property
    def _white_to_move(self) -> bool:
        return self.fen.split()[1] == "w"

    async def run(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        self.called.append(name)
        handler = getattr(self, f"_tool_{name}", None)
        if handler is None:
            return {"error": f"unknown tool {name}"}
        try:
            return await handler(**args)
        except ChessApiError as exc:
            return {"error": f"chess API: {exc}"}
        except TypeError as exc:  # wrong arguments from the model
            return {"error": f"bad arguments for {name}: {exc}"}

    # ---------------------------------------------------------------- tools

    async def _tool_analyze_position(self, multipv: int = 3) -> dict[str, Any]:
        multipv = max(1, min(5, int(multipv)))
        self._note("analyze")
        data = await self.client.analyze(self.position, {**self.limits, "multipv": multipv})
        a = data["analysis"]
        self.engine_is_mock |= a["engine"]["name"] == "mock"
        return {
            "engine": a["engine"]["name"],
            "engine_note": _mock_note(a["engine"]["name"]),
            "depth": a["depth"],
            "lines": [
                {
                    "rank": c["rank"],
                    "move": c["move"]["san"],
                    "score": fmt_score(c["score"]),
                    "line": numbered([m["san"] for m in c["pv"][:10]], self._fullmove, self._white_to_move),
                }
                for c in a["candidates"]
            ],
            "game_over": not a["candidates"],
        }

    async def _tool_compare_moves(self, moves: list[str]) -> dict[str, Any]:
        moves = list(moves)[:5]
        self._note("move")
        ucis, illegal = [], []
        for san in moves:
            uci, reason = await self.client.to_uci(self.position, san)
            (ucis.append(uci) if uci else illegal.append({"move": san, "reason": reason}))
        result: dict[str, Any] = {"illegal": illegal}
        if not ucis:
            return result
        self._note("compare")
        data = await self.client.compare(self.position, ucis, self.limits)
        best = data["best"]
        result["best"] = {
            "move": best["move"]["san"],
            "score": fmt_score(best["score"]),
            "line": numbered([m["san"] for m in best["pv"][:10]], self._fullmove, self._white_to_move),
        }
        result["lines"] = [
            {
                "move": ln["move"]["san"],
                "score": fmt_score(ln["score"]),
                "loss_cp": ln["loss_cp"],
                "verdict": "best" if ln["is_best"] else classify_loss(ln["loss_cp"]),
                "line": numbered([m["san"] for m in ln["pv"][:10]], self._fullmove, self._white_to_move),
                "differences": [describe_difference(d) for d in ln["differences"]],
            }
            for ln in data["lines"]
        ]
        return result

    async def _tool_explore_line(self, moves: list[str]) -> dict[str, Any]:
        self._note("move")
        pos = {**self.position, "moves": list(self.position["moves"])}
        played: list[str] = []
        for san in list(moves)[:40]:
            data = await self.client.move(pos, san, "san")
            if not data["legal"]:
                return {
                    "legal": False,
                    "played": numbered(played, self._fullmove, self._white_to_move),
                    "illegal_move": san,
                    "reason": (data.get("reason") or {}).get("message", "illegal"),
                }
            played.append(data["move"]["san"])
            pos = data["next"]
        self._note("position")
        after = await self.client.position(pos)
        result: dict[str, Any] = {
            "legal": True,
            "line": numbered(played, self._fullmove, self._white_to_move),
            "resulting_position": position_brief(after, played[-1] if played else None),
        }
        if not after["status"]["is_game_over"]:
            self._note("analyze")
            limits = {**self.limits, "multipv": 2, "depth": min(self.limits.get("depth", 16), 14)}
            a = (await self.client.analyze(pos, limits))["analysis"]
            self.engine_is_mock |= a["engine"]["name"] == "mock"
            stm_white = after["position"]["side_to_move"] == "white"
            result["engine_after"] = {
                "engine_note": _mock_note(a["engine"]["name"]),
                "lines": [
                    {"move": c["move"]["san"], "score": fmt_score(c["score"]),
                     "line": numbered([m["san"] for m in c["pv"][:8]], after["position"]["fullmove_number"], stm_white)}
                    for c in a["candidates"]
                ],
            }
        return result

    async def _tool_review_move(self, move: str) -> dict[str, Any]:
        self._note("move")
        uci, reason = await self.client.to_uci(self.position, move)
        if not uci:
            return {"error": reason or f"{move} is not legal here"}
        self._note("review-move")
        data = await self.client.review_move(self.position, uci)
        mode = (data.get("explanation") or {}).get("mode")
        anchor = (data.get("explanation") or {}).get("anchor")
        gap = data.get("gap") or {}
        ref = data.get("refutation_line") or []
        return {
            "reviewed_move": (data.get("reviewed_move") or {}).get("san"),
            "best_move": (data.get("best_move") or {}).get("san"),
            "verdict": data.get("verdict"),
            "explanation_mode": mode,
            "explanation_license": _license_text(mode),
            "expected_delta": gap.get("expected_delta"),
            "best_score": fmt_score(gap.get("best_score")) if gap.get("best_score") else None,
            "reviewed_score": fmt_score(gap.get("reviewed_score")) if gap.get("reviewed_score") else None,
            "anchor": None
            if not anchor
            else {
                "id": anchor.get("id"),
                "kind": anchor.get("kind"),
                "at_ply": anchor.get("at_ply"),
                "summary": anchor.get("summary"),
            },
            "refutation_line": numbered(
                [m["san"] for m in ref[:8]],
                self._fullmove,
                self._white_to_move,
            )
            if ref
            else None,
            "forcedness": data.get("forcedness"),
            "forcedness_guidance": _forcedness_text(data.get("forcedness")),
            "evidence_ids": {
                "anchor_id": (anchor or {}).get("id") if anchor else None,
                "search_ids": [s.get("id") for s in (data.get("searches") or []) if s.get("id")],
            },
        }

    async def _tool_review_last_move(self) -> dict[str, Any]:
        moves = self.position["moves"]
        if not moves:
            return {"available": False, "reason": "No move has been played from the start position."}
        parent = {**self.position, "moves": moves[:-1]}
        self._note("compare")
        data = await self.client.compare(parent, [moves[-1]], self.limits)
        line, best = data["lines"][0], data["best"]
        parent_fen = data["position"]["fen"]
        full, white = int(parent_fen.split()[5]), parent_fen.split()[1] == "w"
        # Mistake patterns come from the rules engine's facts before and after the move.
        self._note("position")
        before = await self.client.position(parent, pieces=True)
        after = await self.client.position(self.position, pieces=True)
        mover = "white" if white else "black"
        patterns = detect_patterns(before, after, mover, line["move"])
        if self.engine_real:  # with a real engine, only moves it rates as mistakes count
            if line["loss_cp"] <= 100:
                patterns = []
            elif not patterns:
                patterns = [{"theme": "engine_mistake", "detail": f"{line['move']['san']} loses about {line['loss_cp'] / 100:.1f} pawns compared with {best['move']['san']}"}]
        if patterns and self.player_color in (None, mover):  # don't blame the player for the opponent's move
            self.mistakes.append({"fen": parent_fen, "move": line["move"]["san"], "color": mover, "patterns": patterns})
        return {
            "available": True,
            "engine_note": _mock_note("mock" if not self.engine_real else ""),
            "patterns_from_rules_engine": [p["detail"] for p in patterns],
            "played": line["move"]["san"],
            "played_by": "white" if white else "black",
            "loss_cp": line["loss_cp"],
            "verdict": "best" if line["is_best"] else classify_loss(line["loss_cp"]),
            "score_after_played": fmt_score(line["score"]),
            "engine_best": best["move"]["san"],
            "engine_best_score": fmt_score(best["score"]),
            "engine_best_line": numbered([m["san"] for m in best["pv"][:10]], full, white),
            "played_line": numbered([m["san"] for m in line["pv"][:10]], full, white),
            "differences": [describe_difference(d) for d in line["differences"]],
        }


    async def _tool_review_game(self, side: str | None = None) -> dict[str, Any]:
        start, moves = self.position["start_fen"], self.position["moves"]
        side = None if side == "both" else (side or self.player_color)
        if not moves:
            return {"available": False, "reason": "No moves have been played in this game yet."}
        first = max(0, len(moves) - 80)  # the last 80 plies at most
        self._note("position")
        positions = [await self.client.position({"start_fen": start, "moves": moves[:i]}, pieces=True) for i in range(first, len(moves) + 1)]
        findings, summary, reviewed = [], {}, 0
        for k, i in enumerate(range(first, len(moves))):
            before, after = positions[k], positions[k + 1]
            mover = before["position"]["side_to_move"]
            if side and mover != side:
                continue
            reviewed += 1
            move = {"uci": moves[i], "san": self.game_sans[i] if i < len(self.game_sans) else moves[i]}
            tactical = detect_patterns(before, after, mover, move)
            if not tactical and k + 3 < len(positions):  # after the reply and the player's next move
                reply = self.game_sans[i + 1] if i + 1 < len(self.game_sans) else "the reply"
                tactical = material_given_away(before, positions[k + 3], mover, move, reply)
            loss = None
            if self.engine_real:
                self._note("compare")
                limits = {**self.limits, "depth": min(self.limits.get("depth", 16), 12)}
                line = (await self.client.compare({"start_fen": start, "moves": moves[:i]}, [moves[i]], limits))["lines"][0]
                loss = line["loss_cp"]
                if loss <= 100:
                    tactical = []
                elif not tactical:
                    tactical = [{"theme": "engine_mistake", "detail": f"{move['san']} loses about {loss / 100:.1f} pawns"}]
            patterns = tactical + opening_habits(before, mover, move)
            if not patterns:
                continue
            full = int(before["position"]["fen"].split()[5])
            findings.append({
                "move": f"{full}{'.' if mover == 'white' else '...'} {move['san']}",
                "by": mover,
                "patterns": [p["detail"] for p in patterns],
                **({"loss_cp": loss} if loss is not None else {}),
            })
            for p in patterns:
                summary[THEMES[p["theme"]]] = summary.get(THEMES[p["theme"]], 0) + 1
            self.mistakes.append({"fen": before["position"]["fen"], "move": move["san"], "color": mover, "patterns": patterns})
        return {
            "available": True,
            "reviewed": f"{reviewed} {side or 'white and black'} moves" + (f" (the last {len(moves) - first} plies)" if first else ""),
            "engine_note": _mock_note("mock" if not self.engine_real else ""),
            "summary": summary or "no mistake patterns found by the rules engine",
            "findings": findings[:30],
        }


def _mock_note(engine_name: str) -> str | None:
    if engine_name == "mock":
        return "MOCK ENGINE: these scores and moves are placeholders, not real analysis. Do not present them as engine evaluations or best moves."
    return None


def _license_text(mode: str | None) -> str:
    return {
        "NONE": (
            "License NONE: do not invent a causal superiority story. You may say the moves are "
            "essentially equivalent or that there is no meaningful engine difference."
        ),
        "SLIGHT_ONLY": (
            "License SLIGHT_ONLY: you may state a small engine preference. Do not present a concrete "
            "tactical cause as established, and do not escalate this into a major mistake."
        ),
        "CONCRETE": (
            "License CONCRETE: explain using the returned anchor, refutation line, and forcedness. "
            "Stay grounded in that evidence."
        ),
        "GRADUAL": (
            "License GRADUAL: the preference is meaningful, but no single verified tactical event was "
            "established. Say so explicitly; treat further strategic comments as interpretation."
        ),
    }.get(mode or "", "Unknown explanation mode — do not invent a mechanism.")


def _forcedness_text(kind: str | None) -> str:
    return {
        "UNIQUE_OR_NEAR_UNIQUE": (
            "One reply is particularly strong; you may highlight it. Do not automatically say 'forced'."
        ),
        "MULTIPLE_STRONG_REPLIES": (
            "Several replies are similarly strong; do not present the first PV move as the only move."
        ),
        "UNKNOWN": "No forcedness claim is licensed.",
    }.get(kind or "", "No forcedness claim is licensed.")
