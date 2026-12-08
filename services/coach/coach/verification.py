"""Turning the LLM's claims into contract claims, checking them with /v1/verify, and describing
exactly what was checked.

- Moves the model writes in SAN are converted to UCI by the chess API (/v1/move), never here.
- A claim may be about the position after a line (`after`); it is then verified in that position.
- A claim whose type cannot test its own sentence (e.g. a legal_line attached to "White has the
  bishop pair") is not counted as verified; it goes back to the model.
- Every result carries `checked`: a plain description of what the verifier actually tested, so a
  green tick in the UI never implies more than that. Moves in it are the chess API's SAN, so a
  "+" or "#" appears only when the rules engine says so.
- `checkmate` is checked by the coach itself from /v1/position's game status after the line (the
  rules engine decides; no contract claim type is needed and no engine is involved).
"""
from __future__ import annotations

import re
from typing import Any

from .chess_client import ChessApiError, ChessClient
from .schemas import CheckedClaim

SQUARE = re.compile(r"^[a-h][1-8]$")
FILE = re.compile(r"^[a-h]$")

# legal_move / legal_line prove only that moves can be played. Sentences about anything else
# need a claim type that tests it.
OVERREACH = re.compile(
    r"\b(material|equal|up a|down a|pawn up|piece up|exchange|file|semi-open|open|structure|doubled|isolated|"
    r"passed|bishop pair|two bishops|weak|weakness|strong|better|worse|best|advantage|winning|losing|threat|"
    r"attack|attacks|pressure|initiative|control|controls|space|safe|unsafe|mate|check)\b",
    re.I,
)

# Prose that frames material as a pawn-count metaphor (Phase 6A / DEV L003 / 6D.1).
# Includes digit and common word counts; "ahead"/"behind" are treated as metaphors too.
_PAWN_COUNT = r"(?:\d+(?:\.\d+)?|one|two|three|four|five|six|seven|eight|nine|ten|a|an)"
PAWN_METAPHOR = re.compile(
    rf"\b{_PAWN_COUNT}\s*pawns?\s+(?:up|ahead|down|behind)\b|"
    rf"\b(?:up|ahead|down|behind)\s+{_PAWN_COUNT}\s*pawns?\b|"
    rf"\b{_PAWN_COUNT}\s*pawns?\s+ahead\b|"
    rf"\bahead\s+(?:by\s+)?{_PAWN_COUNT}\s*pawns?\b|"
    rf"\bbehind\s+(?:by\s+)?{_PAWN_COUNT}\s*pawns?\b",
    re.I,
)
PIECE_WIN_TALK = re.compile(
    r"\b(wins?|winning|won|up|ahead)\s+(an?\s+)?(exchange|rook|queen|knight|bishop|piece|minor)\b|"
    r"\b(rook|queen|knight|bishop|exchange|piece)\s+(up|ahead)\b|"
    r"\bup\s+(an?\s+)?(exchange|rook|queen|knight|bishop|piece)\b|"
    r"\bahead\s+(?:by\s+)?(an?\s+)?(exchange|rook|queen|knight|bishop|piece)\b|"
    r"\b(winning|won)\s+(an?\s+)?(bishop|knight|rook|queen|piece)\b",
    re.I,
)


class Unresolved(Exception):
    """A claim decided without calling /v1/verify (bad fields, illegal SAN, type mismatch)."""

    def __init__(self, verdict: str, reason: str):
        super().__init__(reason)
        self.verdict = verdict
        self.reason = reason


class ClaimChecker:
    def __init__(
        self,
        chess: ChessClient,
        position: dict[str, Any],
        limits: dict[str, Any],
        *,
        resolve_root: Any | None = None,
        default_start_fen: str | None = None,
    ):
        self.chess = chess
        self.position = position  # displayed / default root PositionRef
        self.limits = limits
        # Optional: (position_id|None) -> PositionRef dict. Unknown ids must raise KeyError.
        self.resolve_root = resolve_root
        self.default_start_fen = default_start_fen or (position.get("start_fen") if isinstance(position, dict) else None)
        self._after_cache: dict[tuple[Any, ...], tuple[dict[str, Any], list[str]]] = {}
        self._line_san: dict[str, list[str]] = {}
        self._after_steps: dict[tuple[Any, ...], list[dict[str, Any]]] = {}
        # legal_line / legal_move / best_move claims, step by step (uci, san, fen and status after each move), keyed by claim id.
        # Only the ones /v1/verify supports are shown to the player as playable lines.
        self.lines: dict[str, list[dict[str, Any]]] = {}
        # claim id → start FEN of the investigation root used for that claim (Phase 8E).
        self.line_start_fen: dict[str, str] = {}
        self._current_root_id: str = ""

    def _root_position(self, position_id: str | None) -> dict[str, Any]:
        """Resolve claim root. Omitted/null position_id → displayed board only (not active tool root)."""
        pid = position_id if position_id not in (None, "", "null") else None
        if pid is None:
            return self.position  # displayed PositionRef from the request
        if pid in ("displayed", "active") and self.resolve_root is not None:
            # "displayed" is allowed as an explicit alias; "active" is rejected — claims must not use active root silently.
            if pid == "active":
                raise Unresolved(
                    "unverifiable",
                    "claim position_id 'active' is not allowed; omit for the displayed board or use an explicit registered id",
                )
            try:
                return self.resolve_root("displayed")
            except KeyError:
                return self.position
        if self.resolve_root is None:
            raise Unresolved("unverifiable", f"position_id {pid!r} was set but no investigation registry is available")
        try:
            return self.resolve_root(pid)
        except KeyError as exc:
            raise Unresolved("unverifiable", f"unknown or unavailable investigation position_id {pid!r}") from exc

    async def check(self, raw_claims: list[dict[str, Any]]) -> list[CheckedClaim]:
        raw_claims = raw_claims[:20]
        out: list[CheckedClaim | None] = [None] * len(raw_claims)
        # Group by (root_id, after_line) so multi-root claims verify against the correct board.
        groups: dict[tuple[Any, ...], list[tuple[int, dict[str, Any]]]] = {}

        for i, raw in enumerate(raw_claims):
            cid = f"c{i}"
            text = raw.get("text", "")
            try:
                root_id = raw.get("position_id") if isinstance(raw.get("position_id"), str) else None
                self._current_root_id = root_id or ""
                root = self._root_position(root_id)
                pos, line = await self._position_after(raw.get("after"), root=root, root_id=root_id)
                root_fen = root.get("start_fen") or self.default_start_fen or ""
                # Prefer FEN of the root position itself when moves already applied in the PositionRef.
                try:
                    root_fen = (await self.chess.position(root))["position"]["fen"]
                except ChessApiError:
                    pass
                self.line_start_fen[cid] = root_fen
                checked = describe(raw, line)
                if root_id:
                    checked = f"[position_id={root_id}] {checked}"
                if raw.get("type") == "checkmate":
                    out[i] = CheckedClaim(text=text, checked=checked, result=await self._checkmate(pos, raw, cid))
                    continue
                claim = await self._to_contract(raw, pos, cid)
                if claim.pop("_san", None) is not None:  # legal_line: describe it with the API's SAN
                    checked = describe({**raw, "moves": self._line_san[cid]}, line)
                    if root_id:
                        checked = f"[position_id={root_id}] {checked}"
                group_key = (root_id or "", tuple(line))
                groups.setdefault(group_key, []).append((i, claim))
                out[i] = CheckedClaim(text=text, checked=checked, result={})
            except Unresolved as u:
                out[i] = CheckedClaim(text=text, checked=describe(raw, raw.get("after") or []), result={"id": cid, "verdict": u.verdict, "reason": u.reason})

        for group_key, items in groups.items():
            pos, _ = self._after_cache[group_key]
            results = await self._verify(pos, [c for _, c in items])
            line = list(group_key[1])
            for (i, claim), res in zip(items, results):
                raw = raw_claims[i]
                res = await self._postcheck_material(raw, claim, res, pos)
                # Prefer inventory-based checked text when the service returned a summary.
                checked = out[i].checked
                mat = res.get("material") if isinstance(res, dict) else None
                if claim.get("type") in ("material_balance", "material_piece_delta") and isinstance(mat, dict):
                    summary = mat.get("summary")
                    if summary:
                        prefix = f"after {' '.join(line)}: " if line else ""
                        checked = f"{prefix}{summary}"
                out[i] = out[i].model_copy(update={"result": res, "checked": checked})
        return [c for c in out if c is not None]

    async def _postcheck_material(
        self, raw: dict[str, Any], claim: dict[str, Any], res: dict[str, Any], pos: dict[str, Any]
    ) -> dict[str, Any]:
        """Reject pawn-metaphor prose when the imbalance is not a pure pawn delta (DEV L003)."""
        if claim.get("type") != "material_balance":
            return res
        text = raw.get("text") or ""
        if not PAWN_METAPHOR.search(text):
            return res
        mat = res.get("material")
        if not isinstance(mat, dict):
            # Older services may omit the bag; fetch position inventory via a lightweight verify no-op path.
            try:
                probe = await self.chess.verify(
                    pos, [{"id": "inv", "type": "material_balance", "balance_cp": int(claim["balance_cp"])}], self.limits
                )
                mat = (probe.get("results") or [{}])[0].get("material")
            except ChessApiError:
                mat = None
        if isinstance(mat, dict) and mat.get("pure_pawn_imbalance") is False:
            summary = mat.get("summary") or "non-pawn piece imbalance"
            return {
                **res,
                "verdict": "refuted",
                "reason": (
                    f"claim text describes a pawn-count advantage, but piece counts show {summary}; "
                    "describe the actual pieces (e.g. up a rook), not pawn metaphors"
                ),
            }
        # Even for pure pawn imbalances, piece-win talk + pawn metaphor is contradictory.
        if PIECE_WIN_TALK.search(text) and PAWN_METAPHOR.search(text):
            summary = (mat or {}).get("summary") if isinstance(mat, dict) else "piece imbalance"
            return {
                **res,
                "verdict": "refuted",
                "reason": (
                    f"claim mixes winning a piece with a pawn-count metaphor ({summary}); "
                    "use piece language for piece wins"
                ),
            }
        return res

    # ------------------------------------------------------------------ helpers

    async def _position_after(
        self,
        after: list[str] | None,
        *,
        root: dict[str, Any] | None = None,
        root_id: str | None = None,
    ) -> tuple[dict[str, Any], list[str]]:
        base = root if root is not None else self.position
        after_t = tuple(after or [])
        key = (root_id or "", after_t)
        if key in self._after_cache:
            return self._after_cache[key]
        pos = {"start_fen": base["start_fen"], "moves": list(base.get("moves") or [])}
        sans: list[str] = []
        steps: list[dict[str, Any]] = []
        for san in after_t[:40]:
            data = await self.chess.move(pos, san, "san")
            if not data["legal"]:
                raise Unresolved("refuted", f"the line is illegal at {san}: {(data.get('reason') or {}).get('message', 'illegal')}")
            sans.append(data["move"]["san"])
            steps.append(_step(data))
            pos = data["next"]
        self._after_cache[key] = (pos, sans)
        self._after_steps[key] = steps
        return pos, sans

    async def _verify(self, pos: dict[str, Any], claims: list[dict[str, Any]]) -> list[dict[str, Any]]:
        try:
            return (await self.chess.verify(pos, claims, self.limits))["results"]
        except ChessApiError as exc:
            if exc.status != 422:
                raise
        # One claim the service can't take (e.g. an older contract version) must not sink the rest.
        results = []
        for c in claims:
            try:
                results.append((await self.chess.verify(pos, [c], self.limits))["results"][0])
            except ChessApiError as exc:
                if exc.status != 422:
                    raise
                results.append({"id": c["id"], "verdict": "unverifiable", "reason": f"the chess service can't check {c['type']} claims"})
        return results

    async def _checkmate(self, pos: dict[str, Any], raw: dict[str, Any], cid: str) -> dict[str, Any]:
        winner = raw.get("color")
        if winner not in ("white", "black"):
            return {"id": cid, "verdict": "unverifiable", "reason": "checkmate claim is missing color (the winner)"}
        status = (await self.chess.position(pos))["status"]
        if status["state"] == "checkmate" and status["winner"] == winner:
            return {"id": cid, "verdict": "supported", "reason": f"the position is checkmate; {winner} wins"}
        if status["state"] == "checkmate":
            return {"id": cid, "verdict": "refuted", "reason": f"it is checkmate, but {status['winner']} wins"}
        state = "check, not checkmate" if status["in_check"] else status["state"].replace("_", " ")
        return {"id": cid, "verdict": "refuted", "reason": f"the position is not checkmate ({state})"}

    async def _uci(self, pos: dict[str, Any], san: str) -> str:
        uci, reason = await self.chess.to_uci(pos, san)
        if not uci:
            raise Unresolved("refuted", reason or f"{san} is not a legal move")
        return uci

    async def _to_contract(self, raw: dict[str, Any], pos: dict[str, Any], cid: str) -> dict[str, Any]:
        t = raw.get("type")

        def need(*fields: str) -> None:
            gone = [f for f in fields if raw.get(f) in (None, "", [])]
            if gone:
                raise Unresolved("unverifiable", f"claim is missing {', '.join(gone)}")

        def square(field: str) -> str:
            need(field)
            if not SQUARE.match(str(raw[field])):
                raise Unresolved("unverifiable", f"{raw[field]!r} is not a square")
            return raw[field]

        if t in ("legal_move", "legal_line") and OVERREACH.search(raw.get("text", "")):
            raise Unresolved(
                "unverifiable",
                f"a {t} claim only checks that moves can be played, not this statement; use a claim type that tests it, or drop it",
            )
        if t in ("legal_move", "best_move"):
            need("move")
            uci = await self._uci(pos, raw["move"])
            # A suggested move is playable on the board too (one step, or after its `after` line).
            data = await self.chess.move(pos, uci, "uci")
            after_key = (self._current_root_id, tuple(raw.get("after") or []))
            self.lines[cid] = self._after_steps.get(after_key, []) + [_step(data)]
            return {"id": cid, "type": t, "move": uci}
        if t == "better_than":
            need("move", "than")
            return {"id": cid, "type": t, "move": await self._uci(pos, raw["move"]), "than": await self._uci(pos, raw["than"])}
        if t == "legal_line":
            need("moves")
            p, ucis, sans, steps = {**pos, "moves": list(pos["moves"])}, [], [], []
            for san in raw["moves"][:40]:
                data = await self.chess.move(p, san, "san")
                if not data["legal"]:
                    raise Unresolved("refuted", f"{san} is not legal at that point in the line")
                ucis.append(data["move"]["uci"])
                sans.append(data["move"]["san"])
                steps.append(_step(data))
                p = data["next"]
            self._line_san[cid] = sans
            after_key = (self._current_root_id, tuple(raw.get("after") or []))
            self.lines[cid] = self._after_steps.get(after_key, []) + steps
            return {"id": cid, "type": t, "moves": ucis, "_san": True}
        if t == "mate_in":
            need("mate_in_moves", "winner")
            return {"id": cid, "type": t, "moves": max(1, min(20, int(raw["mate_in_moves"]))), "winner": raw["winner"]}
        if t in ("pinned", "hanging", "isolated_pawn", "passed_pawn"):
            claim = {"id": cid, "type": t, "square": square("square")}
            if t == "pinned" and raw.get("absolute") is not None:
                claim["absolute"] = bool(raw["absolute"])
            return claim
        if t in ("attacks", "defends"):
            return {"id": cid, "type": t, "from": square("from"), "to": square("to")}
        if t == "piece_on":
            need("piece_type", "color")
            return {"id": cid, "type": t, "square": square("square"), "piece_type": raw["piece_type"], "color": raw["color"]}
        if t in ("in_check", "bishop_pair"):
            need("color")
            return {"id": cid, "type": t, "color": raw["color"]}
        if t == "material_balance":
            need("balance_cp")
            # Pawn metaphors for non-pawn captures are rejected after verify via _postcheck_material.
            return {"id": cid, "type": t, "balance_cp": int(raw["balance_cp"])}
        if t == "material_piece_delta":
            need("color", "piece_type", "delta")
            pt = str(raw["piece_type"]).lower()
            if pt not in ("pawn", "knight", "bishop", "rook", "queen"):
                raise Unresolved("unverifiable", f"unknown piece_type {raw['piece_type']!r}")
            return {
                "id": cid,
                "type": t,
                "color": raw["color"],
                "piece_type": pt,
                "delta": int(raw["delta"]),
            }
        if t in ("open_file", "doubled_pawns"):
            need("file")
            if not FILE.match(str(raw["file"])):
                raise Unresolved("unverifiable", f"{raw['file']!r} is not a file")
            if t == "open_file":
                return {"id": cid, "type": t, "file": raw["file"], "open_for": raw.get("open_for")}
            need("color")
            return {"id": cid, "type": t, "color": raw["color"], "file": raw["file"]}
        if t == "tablebase_wdl":
            need("wdl")
            wdl = int(raw["wdl"])
            if wdl not in (-2, -1, 0, 1, 2):
                raise Unresolved("unverifiable", f"wdl must be in -2..2, got {wdl}")
            return {"id": cid, "type": t, "wdl": wdl, "perspective": "side_to_move"}
        if t in ("outcome_preserving_move", "outcome_worsening_move", "tablebase_unique_winning_move"):
            need("move")
            uci = await self._uci(pos, raw["move"])
            return {"id": cid, "type": t, "move": uci}
        raise Unresolved("unverifiable", f"unknown claim type {t!r}")


def _step(move_response: dict[str, Any]) -> dict[str, Any]:
    status = move_response["status"]
    return {
        "uci": move_response["move"]["uci"],
        "san": move_response["move"]["san"],
        "fen": move_response["position"]["fen"],
        "state": status["state"],
        "in_check": status["in_check"],
        "winner": status["winner"],
    }


def describe(raw: dict[str, Any], line: list[str]) -> str:
    """What the verifier tests for this claim, in plain words (independent of the model's text)."""
    t, g = raw.get("type"), raw.get
    what = {
        "legal_move": lambda: f"{g('move')} can be played",
        "legal_line": lambda: f"the moves {' '.join(g('moves') or [])} can be played",
        "best_move": lambda: f"{g('move')} is within 0.3 pawns of the engine's best move",
        "better_than": lambda: f"{g('move')} scores better than {g('than')} for the side to move",
        "mate_in": lambda: f"{g('winner')} can force mate in {g('mate_in_moves')} or fewer",
        "pinned": lambda: f"the piece on {g('square')} is {'absolutely ' if g('absolute') else ''}pinned",
        "hanging": lambda: f"the piece on {g('square')} is attacked and undefended",
        "attacks": lambda: f"the piece on {g('from')} attacks {g('to')}",
        "defends": lambda: f"the piece on {g('from')} defends {g('to')}",
        "piece_on": lambda: f"a {g('color')} {g('piece_type')} is on {g('square')}",
        "in_check": lambda: f"{g('color')} is in check",
        "material_balance": lambda: _material_words(g("balance_cp")),
        "material_piece_delta": lambda: (
            f"{g('color')} is ahead by {g('delta')} {g('piece_type')}(s) in piece count"
        ),
        "open_file": lambda: f"the {g('file')}-file is " + ("open" if g("open_for") is None else f"semi-open for {g('open_for')}"),
        "bishop_pair": lambda: f"{g('color')} has the bishop pair",
        "doubled_pawns": lambda: f"{g('color')} has doubled {g('file')}-pawns",
        "isolated_pawn": lambda: f"the pawn on {g('square')} is isolated",
        "passed_pawn": lambda: f"the pawn on {g('square')} is passed",
        "tablebase_wdl": lambda: f"tablebase WDL for the side to move is {g('wdl')}",
        "outcome_preserving_move": lambda: f"{g('move')} preserves the theoretical outcome",
        "outcome_worsening_move": lambda: f"{g('move')} worsens the theoretical outcome",
        "tablebase_unique_winning_move": lambda: f"{g('move')} is the unique outcome-preserving win among all legal moves",
        "checkmate": lambda: f"it is checkmate; {g('color')} wins",
    }.get(t)
    text = what() if what else f"{t} claim"
    return f"after {' '.join(line)}: {text}" if line else text


def _material_words(cp: Any) -> str:
    """Describe the nominal balance without teaching 'N pawns up' for arbitrary cp totals."""
    if cp is None:
        return "nominal material balance"
    if int(cp) == 0:
        return "material is equal (nominal piece values)"
    side = "White" if int(cp) > 0 else "Black"
    return (
        f"{side} has a nominal material balance of {abs(int(cp))} cp "
        f"(piece values: pawn 100, minor 300, rook 500, queen 900 — not a pawn-count metaphor)"
    )
