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
from .investigation import InvestigationState, relationship_digest, sufficiency_checklist
from .knowledge import retrieve_knowledge
from .knowledge.retrieve import format_retrieval_block
from .positions import DISPLAYED_ID, PositionRegistry, RegisteredPosition

SAN_LIST = {"type": "array", "items": {"type": "string"}}
POSITION_ID_PROP = {
    "type": ["string", "null"],
    "description": (
        "Registered investigation position id for this tool call "
        "(default null = active investigation root, usually 'displayed' until changed). "
        "Results stamp the actual id used. Register roots with register_game_position / register_line. "
        "Do not invent ids. Note: claim position_id omitted means the displayed board only — not this active root."
    ),
}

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
            "SLIGHT_ONLY, CONCRETE, GRADUAL), gap, optional concrete anchor, a short refutation line, forcedness, "
            "and investigation_hints (what evidence may still be needed). Prefer this for move-review questions. "
            "Call once per candidate; results are cached for this request. A verdict is not by itself a full "
            "explanation — use inspect_relationships / explore_line when the player asks why. Do not invent a "
            "causal story beyond what evidence supports under the returned license."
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
    {
        "name": "inspect_relationships",
        "description": (
            "List deterministic board relationships already known to the rules engine in the CURRENT position "
            "(or after an optional SAN line): pins, hanging pieces, checks, x-rays, open/semi-open files. "
            "Use to form explanatory hypotheses (e.g. pressure on a pin, take a hanging piece) before or after "
            "review_move. Relationships are facts, not proof that exploiting them is best — verify with "
            "review_move / explore_line / compare_moves. Optional focus_squares filters to nearby facts."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "after": {
                    "type": ["array", "null"],
                    "items": {"type": "string"},
                    "description": "Optional SAN moves from the current position before inspecting (max 8).",
                },
                "focus_squares": {
                    "type": ["array", "null"],
                    "items": {"type": "string"},
                    "description": "Optional squares of interest (e.g. [\"c6\", \"e5\"]). Null = all relationships.",
                },
                "hypothesis": {
                    "type": ["string", "null"],
                    "description": "Optional short operational hypothesis being investigated (for audit; not shown to the player).",
                },
            },
            "required": ["after", "focus_squares", "hypothesis"],
            "additionalProperties": False,
        },
    },
    {
        "name": "consult_knowledge",
        "description": (
            "Retrieve a small set of conditional chess principles that may be relevant given current board facts "
            "and the player's question. Results are advisory investigation hints — not proof. Use when forming "
            "hypotheses after seeing relationships or a review_move verdict. Do not narrate a principle unless "
            "you verify it applies. Prefer the principles already listed in context when sufficient."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "focus": {
                    "type": ["string", "null"],
                    "description": "Optional focus phrase (e.g. \"pin\", \"hanging\", \"equal captures\").",
                }
            },
            "required": ["focus"],
            "additionalProperties": False,
        },
    },
    {
        "name": "analyze_threats",
        "description": (
            "Investigate tactical threats with a bounded Core+Stockfish procedure: what is threatened, whether it "
            "is credible, material/mate consequences, and examined defenses. Use for 'what is my opponent "
            "threatening?', 'is this piece really in danger?', 'what does this move threaten?', 'can I ignore "
            "this attack?', or 'how should I defend?'. Returns structured evidence — not coaching prose. Do not "
            "call for every review_move; only when threat investigation is needed and existing evidence is "
            "insufficient. Objectives: immediate_opportunities (threats you can create now), opponent_pressure "
            "(hanging/in-check pressure you face — no illegal pass), after_move (after a proposed move), "
            "investigate_candidate (one supplied move)."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "objective": {
                    "type": "string",
                    "enum": [
                        "immediate_opportunities",
                        "opponent_pressure",
                        "after_move",
                        "investigate_candidate",
                    ],
                    "description": "Which threat question to answer.",
                },
                "proposed_move": {
                    "type": ["string", "null"],
                    "description": "SAN/UCI required for after_move: the move whose threats to investigate.",
                },
                "candidate_move": {
                    "type": ["string", "null"],
                    "description": "SAN/UCI required for investigate_candidate.",
                },
                "focus_squares": {
                    "type": ["array", "null"],
                    "items": {"type": "string"},
                    "description": "Optional squares of interest (e.g. [\"b4\", \"a3\"]).",
                },
                "hypothesis": {
                    "type": ["string", "null"],
                    "description": "Optional operational hypothesis being investigated (audit only).",
                },
            },
            "required": ["objective", "proposed_move", "candidate_move", "focus_squares", "hypothesis"],
            "additionalProperties": False,
        },
    },
    {
        "name": "analyze_tactics",
        "description": (
            "Investigate why a tactical idea works: board relationships → hypothesis → candidate → sampled "
            "defenses → consequence. Use for 'why does this tactic work?', 'how do I exploit this pin?', "
            "'why is this piece trapped?', 'what tactical idea did I miss?', or contrasting why A beats B "
            "tactically. Returns mechanism evidence levels (geometric → supported_in_scope / refuted / "
            "unresolved) — not coaching prose. Do not call after every review_move/analyze_threats; only when "
            "mechanism explanation is needed. Objectives: explain_move, investigate_hypothesis, "
            "identify_mechanisms, contrast_moves, investigate_trapped."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "objective": {
                    "type": "string",
                    "enum": [
                        "explain_move",
                        "investigate_hypothesis",
                        "identify_mechanisms",
                        "contrast_moves",
                        "investigate_trapped",
                    ],
                },
                "candidate_move": {
                    "type": ["string", "null"],
                    "description": "SAN/UCI for explain_move / investigate_hypothesis / contrast_moves.",
                },
                "comparison_move": {
                    "type": ["string", "null"],
                    "description": "SAN/UCI alternative for contrast_moves.",
                },
                "mechanism_hypothesis": {
                    "type": ["string", "null"],
                    "description": "Optional hypothesis text (e.g. 'absolute pin', 'fork', 'trapped knight').",
                },
                "focus_squares": {
                    "type": ["array", "null"],
                    "items": {"type": "string"},
                    "description": "Required for investigate_trapped (target square); optional otherwise.",
                },
            },
            "required": [
                "objective",
                "candidate_move",
                "comparison_move",
                "mechanism_hypothesis",
                "focus_squares",
            ],
            "additionalProperties": False,
        },
    },
    {
        "name": "analyze_strategy",
        "description": (
            "Investigate positional opportunities and conditional plans: open files, pawn structure, "
            "piece improvement, pawn breaks, exchanges, quiet-move explanations, and practical differences "
            "between alternatives. Use for 'what is my plan?', 'which piece should I improve?', "
            "'which pawn break?', 'should I exchange?', or why a quiet move is preferable — when existing "
            "evidence is insufficient. Returns structured strategic evidence (facts / opportunities / "
            "plans with evidence levels) — not coaching prose. Do NOT auto-call merely because "
            "review_move returned GRADUAL or NONE. Objectives: assess_opportunities, investigate_plan, "
            "explain_quiet_move, compare_alternatives, investigate_piece_improvement, "
            "investigate_pawn_break, investigate_exchange."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "objective": {
                    "type": "string",
                    "enum": [
                        "assess_opportunities",
                        "investigate_plan",
                        "explain_quiet_move",
                        "compare_alternatives",
                        "investigate_piece_improvement",
                        "investigate_pawn_break",
                        "investigate_exchange",
                    ],
                },
                "candidate_move": {
                    "type": ["string", "null"],
                    "description": "SAN/UCI for plan/quiet-move/break/exchange/compare objectives.",
                },
                "comparison_move": {
                    "type": ["string", "null"],
                    "description": "SAN/UCI alternative for compare_alternatives.",
                },
                "strategic_hypothesis": {
                    "type": ["string", "null"],
                    "description": "Optional hypothesis (e.g. 'occupy open h-file', 'central pawn break').",
                },
                "focus_squares": {
                    "type": ["array", "null"],
                    "items": {"type": "string"},
                    "description": "Optional focus piece/square for piece-improvement investigations.",
                },
            },
            "required": [
                "objective",
                "candidate_move",
                "comparison_move",
                "strategic_hypothesis",
                "focus_squares",
            ],
            "additionalProperties": False,
        },
    },
    {
        "name": "analyze_endgame",
        "description": (
            "Investigate complex endgames: conversion plans, competing objectives, defensive resources, "
            "fortress hypotheses, liquidation/transitions, and unresolved technique milestones. "
            "Use when tablebase/endgame_context is insufficient — e.g. conversion outside TB coverage, "
            "uncertain defense, proposed queen/rook exchange into an ending, or Lucena/Philidor milestone "
            "resolution. Do NOT call automatically merely because the position is an endgame. "
            "Returns structured evidence (hypotheses/plans/resources) — not coaching prose. "
            "Engine viability ≠ strategic proof; fortress is never an unconditional classifier; "
            "do not transfer tablebase outcomes through unproven sequences."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "objective": {
                    "type": "string",
                    "enum": [
                        "assess_conversion",
                        "investigate_conversion_plan",
                        "compare_conversion_plans",
                        "investigate_defensive_resources",
                        "investigate_drawing_mechanism",
                        "evaluate_exchange",
                        "compare_liquidation",
                        "investigate_transition",
                        "resolve_technique_milestone",
                        "explain_endgame_decision",
                        "investigate_fortress_hypothesis",
                    ],
                },
                "candidate_move": {
                    "type": ["string", "null"],
                    "description": "SAN/UCI for plan/exchange/transition objectives.",
                },
                "comparison_move": {
                    "type": ["string", "null"],
                    "description": "SAN/UCI alternative for compare_* objectives.",
                },
                "technique_id": {
                    "type": ["string", "null"],
                    "description": "Optional technique id (lucena, philidor, wrong_bishop_rook_pawn, ...).",
                },
                "strategic_hypothesis": {
                    "type": ["string", "null"],
                    "description": "Optional conversion/defense hypothesis to investigate.",
                },
                "include_tablebase": {
                    "type": ["boolean", "null"],
                    "description": "Allow nested tablebase probes when eligible (default true).",
                },
            },
            "required": [
                "objective",
                "candidate_move",
                "comparison_move",
                "technique_id",
                "strategic_hypothesis",
                "include_tablebase",
            ],
            "additionalProperties": False,
        },
    },
    {
        "name": "opening_context",
        "description": (
            "Fetch deterministic opening identity, conceptual knowledge, structures, and short illustrative "
            "trajectories (no Stockfish). Use for opening ideas, variation comparisons, structures/plans, or "
            "when the question names an opening different from the board. Prefer the prefetched opening block "
            "in context when present; call this only if you need another projection, a named opening_query, or "
            "a contrast_with alternative."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "opening_query": {
                    "type": ["string", "null"],
                    "description": "Opening name to explain even if unrelated to the current board.",
                },
                "contrast_with": {
                    "type": ["string", "null"],
                    "description": "Second opening/variation name for comparison.",
                },
                "projection": {
                    "type": ["string", "null"],
                    "description": (
                        "opening_identification | general_opening_explanation | variation_explanation | "
                        "variation_comparison | structure_and_plan | opening_recommendation | "
                        "position_specific_investigation"
                    ),
                },
            },
            "required": ["opening_query", "contrast_with", "projection"],
            "additionalProperties": False,
        },
    },
    {
        "name": "endgame_context",
        "description": (
            "Fetch deterministic endgame recognition, technique knowledge, milestones, and optional "
            "illustrative trajectories (Phase 8B/8C). Prefer the prefetched endgame block when present. "
            "Use for teaching techniques, assessing Lucena/Philidor applicability, milestones, or defense. "
            "Do not treat recognition as a theoretical outcome. Distinguish the requested teaching reference "
            "from the actual board."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "projection": {
                    "type": ["string", "null"],
                    "description": (
                        "material_factual | general_technique | named_theoretical | position_technique | "
                        "outcome_inquiry | candidate_comparison | defensive_technique | endgame_transition"
                    ),
                },
                "technique_ids": {
                    "type": ["array", "null"],
                    "items": {"type": "string"},
                    "description": "Optional technique ids (e.g. lucena, philidor, kr_mate).",
                },
                "position_id": {
                    "type": ["string", "null"],
                    "description": "Optional curated teaching position id (not a substitute for evaluating the player's move).",
                },
                "include_tablebase": {
                    "type": ["boolean", "null"],
                    "description": "Request optional tablebase evidence when projection needs outcomes.",
                },
                "include_candidates": {
                    "type": ["boolean", "null"],
                    "description": "Include bounded candidate comparisons when useful.",
                },
            },
            "required": ["projection", "technique_ids", "position_id", "include_tablebase", "include_candidates"],
            "additionalProperties": False,
        },
    },
    {
        "name": "tablebase_probe",
        "description": (
            "Optional exact tablebase probe (Syzygy/Lichess when configured). Use for theoretical outcomes, "
            "outcome-preserving moves, or forfeited wins/draws. Prefer cached/prefetched evidence. "
            "Do not invent WDL when unavailable. DTZ is not mate distance. Raw WDL is not an automatic "
            "actual-game result under the halfmove clock."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "include_moves": {
                    "type": ["boolean", "null"],
                    "description": "Include move classifications when available.",
                },
                "moves": {
                    "type": ["array", "null"],
                    "items": {"type": "string"},
                    "description": "Optional UCI candidates to classify (subset).",
                },
                "compare_only": {
                    "type": ["boolean", "null"],
                    "description": "Prefer comparing only the requested moves.",
                },
            },
            "required": ["include_moves", "moves", "compare_only"],
            "additionalProperties": False,
        },
    },
    {
        "name": "request_endgame_escalation",
        "description": (
            "Request bounded escalation from conceptual/tablebase teaching to selective engine investigation "
            "when essential evidence is missing (e.g. unresolved tactic invalidating a heuristic). "
            "Provide a concrete reason. Provisional concept flags alone are refused. At most one grant per request."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "reason": {
                    "type": "string",
                    "description": "Concrete missing-evidence reason (not merely 'uncertain').",
                },
                "need_engine_skills": {
                    "type": ["boolean", "null"],
                    "description": "Whether Stockfish-backed skills are required after escalation.",
                },
            },
            "required": ["reason", "need_engine_skills"],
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


def _inject_position_id(tool_defs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Add optional investigation_id to position-dependent tools (Phase 8E).

    Named investigation_id (not position_id) so endgame teaching ``position_id`` stays distinct.
    """
    skip = {
        "review_game",  # whole game from displayed history
        "list_investigation_positions",
        "register_game_position",
        "register_line",
        "set_active_investigation",
        "request_endgame_escalation",
        "consult_knowledge",
    }
    out: list[dict[str, Any]] = []
    for tool in tool_defs:
        name = tool["name"]
        if name in skip:
            out.append(tool)
            continue
        params = dict(tool.get("parameters") or {})
        props = dict(params.get("properties") or {})
        if "investigation_id" not in props:
            props["investigation_id"] = POSITION_ID_PROP
            req = list(params.get("required") or [])
            if "investigation_id" not in req:
                req.append("investigation_id")
            params = {**params, "properties": props, "required": req}
            tool = {**tool, "parameters": params}
        out.append(tool)
    return out


# Re-bind definitions with position_id (keeps a single TOOL_DEFINITIONS export).
TOOL_DEFINITIONS = _inject_position_id(TOOL_DEFINITIONS)

# Scope-management tools (not position-bound).
TOOL_DEFINITIONS = TOOL_DEFINITIONS + [
    {
        "name": "list_investigation_positions",
        "description": (
            "List registered investigation positions for this request (displayed board, historical plies, "
            "branches, teaching refs). Use before analyzing a non-displayed root."
        ),
        "parameters": {"type": "object", "properties": {}, "required": [], "additionalProperties": False},
    },
    {
        "name": "register_game_position",
        "description": (
            "Register an earlier position from the ACTUAL supplied game history by ply count "
            "(0 = start, k = after k moves). Use for 'what should I have played on move N', "
            "'go back after exf4', or another trap from an earlier branch. Does not change the displayed board."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "ply": {"type": "integer", "description": "Number of half-moves from the game start_fen (0..len(moves))."},
                "description": {"type": ["string", "null"], "description": "Short label, e.g. 'after 3...exf4'."},
                "set_active": {"type": ["boolean", "null"], "description": "If true, make this the active investigation root."},
            },
            "required": ["ply", "description", "set_active"],
            "additionalProperties": False,
        },
    },
    {
        "name": "register_line",
        "description": (
            "Play a SAN line from a registered root and register the resulting position "
            "(alternative branch / hypothetical / trap continuation). Never treat this as the player's actual game."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "from_position_id": {
                    "type": ["string", "null"],
                    "description": "Root id (null/active = current active investigation root).",
                },
                "moves": {**SAN_LIST, "description": "SAN plies from that root."},
                "description": {"type": ["string", "null"], "description": "Label for the resulting position."},
                "origin": {
                    "type": ["string", "null"],
                    "description": "alternative_branch | hypothetical | opening_reference | line_result (default alternative_branch).",
                },
                "set_active": {"type": ["boolean", "null"], "description": "If true, set result as active investigation root."},
            },
            "required": ["from_position_id", "moves", "description", "origin", "set_active"],
            "additionalProperties": False,
        },
    },
    {
        "name": "set_active_investigation",
        "description": (
            "Set the active investigation root for subsequent tools that omit position_id. "
            "Does not change the player's displayed board."
        ),
        "parameters": {
            "type": "object",
            "properties": {"position_id": {"type": "string", "description": "Registered position id."}},
            "required": ["position_id"],
            "additionalProperties": False,
        },
    },
]


class ChessTools:
    """Executes tool calls for one coach request; supports multiple investigation roots (Phase 8E)."""

    def __init__(
        self,
        client: ChessClient,
        position: dict[str, Any],
        fen: str,
        limits: dict[str, Any],
        engine_real: bool = True,
        player_color: str | None = None,
        game_sans: list[str] | None = None,
        question: str = "",
        knowledge_enabled: bool = True,
        knowledge_limit: int = 4,
        initial_facts: list[dict[str, Any]] | None = None,
        opening_enabled: bool = True,
        opening_max_skill_calls: int = 2,
        opening_path: str | None = None,
        endgame_enabled: bool = True,
        endgame_max_skill_calls: int = 2,
        endgame_max_tb_probes: int = 4,
        endgame_path: str | None = None,
        endgame_tablebase_review: bool = True,
        prefer_branch_ply: int | None = None,
    ):
        self.client = client
        self.position = position  # displayed PositionRef (UI)
        self.fen = fen  # displayed FEN
        self.limits = limits
        self.engine_real = engine_real  # from /v1/health; False against the mock
        self.used: list[str] = []  # chess API endpoints called, shown in the UI
        self.called: list[str] = []  # coach tools the model called, in order (for the evaluation harness)
        self.engine_is_mock = not engine_real
        self.player_color = player_color  # None = unknown, review both sides
        self.game_sans = game_sans or []
        # Mistakes found in the player's moves by review_last_move / review_game; player memory stores them.
        self.mistakes: list[dict[str, Any]] = []
        self.question = question or ""
        self.knowledge_enabled = knowledge_enabled
        self.knowledge_limit = knowledge_limit
        self.initial_facts = list(initial_facts or [])
        self.opening_enabled = opening_enabled
        self.endgame_enabled = endgame_enabled
        self.endgame_tablebase_review = endgame_tablebase_review
        self.prefer_branch_ply = prefer_branch_ply
        self.registry = PositionRegistry()
        self.registry.register_displayed(position, fen)
        self.investigation = InvestigationState(question=self.question, fen=fen)
        self.investigation.active_position_id = DISPLAYED_ID
        if opening_path:
            self.investigation.opening_path = opening_path
            self.investigation.opening_max_skill_calls = opening_max_skill_calls
        if endgame_path:
            self.investigation.endgame_path = endgame_path
            self.investigation.endgame_max_skill_calls = endgame_max_skill_calls
            self.investigation.endgame_max_tb_probes = endgame_max_tb_probes

    def _opening_skill_gate(self, name: str) -> dict[str, Any] | None:
        """Gate engine skills in opening mode; Path B may escalate with a small budget."""
        path = self.investigation.opening_path
        if path is None or path == "none":
            return None
        if not self.investigation.opening_skill_allowed():
            if path == "conceptual_synthesis" and self.investigation.opening_max_skill_calls <= 0:
                return {
                    "error": (
                        f"Opening path {path} forbids engine skill {name} without escalation. "
                        "Answer from the opening evidence block for ordinary conceptual questions."
                    ),
                    "orchestration_note": (
                        "Opening Mode Path B: use prefetched opening_context; do not call Stockfish "
                        "unless escalation was granted for a concrete soundness/tactical question."
                    ),
                }
            return {
                "error": "Opening investigation skill budget exhausted for this request.",
                "budget": {
                    "skill_calls": self.investigation.opening_skill_calls,
                    "max": self.investigation.opening_max_skill_calls,
                    "notes": self.investigation.opening_budget_notes[-4:],
                },
            }
        return None

    def _endgame_skill_gate(self, name: str) -> dict[str, Any] | None:
        """Gate engine skills in endgame mode; escalation may grant a small budget."""
        path = self.investigation.endgame_path
        if path is None or path == "none":
            return None
        if not self.investigation.endgame_skill_allowed():
            if path in {"factual_direct", "conceptual_technique", "tablebase_supported"} and not self.investigation.endgame_escalation_granted:
                return {
                    "error": (
                        f"Endgame path {path} forbids engine skill {name} without escalation. "
                        "Use endgame_context / tablebase_probe evidence, or call request_endgame_escalation "
                        "with a concrete missing-evidence reason."
                    ),
                    "orchestration_note": (
                        "Endgame Mode: ordinary conceptual teaching stays inexpensive. Escalate only when "
                        "essential tactical/concrete evidence is missing."
                    ),
                }
            return {
                "error": "Endgame investigation skill budget exhausted for this request.",
                "budget": {
                    "skill_calls": self.investigation.endgame_skill_calls,
                    "max": self.investigation.endgame_max_skill_calls,
                    "notes": self.investigation.endgame_budget_notes[-4:],
                    "escalations": self.investigation.endgame_escalations,
                },
            }
        return None

    def _skill_gate(self, name: str) -> dict[str, Any] | None:
        return self._opening_skill_gate(name) or self._endgame_skill_gate(name)

    def _record_domain_skill(self, name: str) -> None:
        if self.investigation.opening_path in {"active_investigation", "conceptual_synthesis"}:
            self.investigation.record_opening_skill(name)
        eg = self.investigation.endgame_path
        if eg in {"engine_assisted", "tablebase_supported", "conceptual_technique", "factual_direct"}:
            if eg == "engine_assisted" or self.investigation.endgame_escalation_granted or self.investigation.endgame_max_skill_calls > 0:
                self.investigation.record_endgame_skill(name)

    def _note(self, endpoint: str) -> None:
        if endpoint not in self.used:
            self.used.append(endpoint)

    @property
    def _fullmove(self) -> int:
        return int(self.fen.split()[5])

    @property
    def _white_to_move(self) -> bool:
        return self.fen.split()[1] == "w"

    def resolve_position_ref(self, investigation_id: str | None = None) -> dict[str, Any]:
        """PositionRef for verification / tools. Raises KeyError if unknown."""
        rec = self.registry.require(investigation_id)
        return {"start_fen": rec.position["start_fen"], "moves": list(rec.position.get("moves") or [])}

    def _target(self, investigation_id: str | None = None) -> RegisteredPosition:
        return self.registry.require(investigation_id)

    def _fen_meta(self, fen: str) -> tuple[int, bool]:
        parts = fen.split()
        return int(parts[5]), parts[1] == "w"

    async def run(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        self.called.append(name)
        handler = getattr(self, f"_tool_{name}", None)
        if handler is None:
            return {"error": f"unknown tool {name}"}
        try:
            return await handler(**args)
        except KeyError as exc:
            return {"error": f"unknown or unavailable investigation position: {exc}"}
        except ChessApiError as exc:
            return {"error": f"chess API: {exc}"}
        except TypeError as exc:  # wrong arguments from the model
            return {"error": f"bad arguments for {name}: {exc}"}
        except RuntimeError as exc:
            return {"error": str(exc)}

    # ---------------------------------------------------------------- tools

    async def _tool_list_investigation_positions(self) -> dict[str, Any]:
        return {
            "active_id": self.registry.active_id,
            "displayed_fen": self.fen,
            "positions": self.registry.list(),
            "hint": (
                "Use register_game_position for earlier game plies; register_line for alternatives. "
                "Displayed board stays fixed in the UI."
            ),
        }

    async def _tool_register_game_position(
        self,
        ply: int,
        description: str | None = None,
        set_active: bool | None = None,
    ) -> dict[str, Any]:
        moves = list(self.position.get("moves") or [])
        ply = int(ply)
        if ply < 0 or ply > len(moves):
            return {
                "error": f"ply {ply} out of range for supplied game history (0..{len(moves)})",
                "history_complete": True,
                "available_plies": len(moves),
            }
        pref = {"start_fen": self.position["start_fen"], "moves": moves[:ply]}
        self._note("position")
        data = await self.client.position(pref)
        fen = data["position"]["fen"]
        pid = self.registry.historical_id(ply)
        rec = self.registry.register(
            RegisteredPosition(
                id=pid,
                position=pref,
                fen=fen,
                origin="historical_game",
                description=(description or f"game ply {ply}").strip()[:120],
                parent_id=DISPLAYED_ID if ply < len(moves) else None,
                game_ply=ply,
                history_complete=True,
                provenance="request.position.moves prefix",
            )
        )
        if set_active:
            self.registry.set_active(pid)
            self.investigation.active_position_id = pid
        self.investigation.position_notes.append(f"register_game_position:{pid}")
        return {"registered": rec.wire(), "active_id": self.registry.active_id}

    async def _tool_register_line(
        self,
        from_investigation_id: str | None = None,
        moves: list[str] | None = None,
        description: str | None = None,
        origin: str | None = None,
        set_active: bool | None = None,
    ) -> dict[str, Any]:
        root = self._target(from_position_id)
        pref = self.resolve_position_ref(root.id)
        pos = {"start_fen": pref["start_fen"], "moves": list(pref["moves"])}
        played: list[str] = []
        self._note("move")
        for san in list(moves or [])[:40]:
            data = await self.client.move(pos, san, "san")
            if not data["legal"]:
                return {
                    "error": f"illegal at {san}",
                    "played": played,
                    "reason": (data.get("reason") or {}).get("message", "illegal"),
                    "from_position_id": root.id,
                }
            played.append(data["move"]["san"])
            pos = data["next"]
        self._note("position")
        after = await self.client.position(pos)
        fen = after["position"]["fen"]
        origin_s = (origin or "alternative_branch").strip()
        if origin_s not in {"alternative_branch", "hypothetical", "opening_reference", "line_result", "endgame_reference"}:
            origin_s = "alternative_branch"
        pid = self.registry.new_id("line")
        rec = self.registry.register(
            RegisteredPosition(
                id=pid,
                position={"start_fen": pos["start_fen"], "moves": list(pos["moves"])},
                fen=fen,
                origin=origin_s,  # type: ignore[arg-type]
                description=(description or " ".join(played)[:80] or "line").strip()[:120],
                parent_id=root.id,
                game_ply=len(pos["moves"]),
                continuation_sans=played,
                history_complete=True,
                provenance=f"register_line from {root.id}",
            )
        )
        if set_active:
            self.registry.set_active(pid)
            self.investigation.active_position_id = pid
        self.investigation.position_notes.append(f"register_line:{pid}")
        return {
            "registered": rec.wire(),
            "active_id": self.registry.active_id,
            "played": played,
            "note": "This continuation is not the player's actual game unless constructed only from historical moves.",
        }

    async def _tool_set_active_investigation(self, position_id: str) -> dict[str, Any]:
        rec = self.registry.set_active(position_id)
        self.investigation.active_position_id = rec.id
        return {"active_id": rec.id, "fen": rec.fen, "description": rec.description, "origin": rec.origin}

    async def _tool_opening_context(
        self,
        opening_query: str | None = None,
        contrast_with: str | None = None,
        projection: str | None = None,
        investigation_id: str | None = None,
    ) -> dict[str, Any]:
        if not self.opening_enabled:
            return {"error": "opening_context disabled"}
        if self.investigation.opening_fetches >= self.investigation.opening_max_fetches:
            return {
                "error": "opening_context already fetched for this request; reuse the context block.",
                "orchestration_note": "Do not refetch identical opening evidence.",
            }
        self.investigation.opening_fetches += 1
        self._note("opening-context")
        target = self._target(investigation_id)
        pref = self.resolve_position_ref(target.id)
        body: dict[str, Any] = {
            "position": pref,
            "question": self.question,
            "projection": projection or "general_opening_explanation",
            "execution_path": self.investigation.opening_path or "conceptual_synthesis",
            "include_trajectories": True,
            "opening_query": opening_query,
            "contrast_with": contrast_with,
        }
        data = await self.client.opening_context(body)
        return {
            "position_id": target.id,
            "fen": target.fen,
            "prompt_text": data.get("prompt_text"),
            "prompt_context": data.get("prompt_context"),
            "direct_answer": data.get("direct_answer"),
            "meta": data.get("meta"),
            "name_resolution": data.get("name_resolution"),
            "stockfish_searches": (data.get("meta") or {}).get("stockfish_searches", 0),
            "note": "Catalog/concept evidence only — not engine evaluation or historical frequency.",
        }

    async def _tool_endgame_context(
        self,
        projection: str | None = None,
        technique_ids: list[str] | None = None,
        position_id: str | None = None,
        include_tablebase: bool | None = None,
        include_candidates: bool | None = None,
        investigation_id: str | None = None,
    ) -> dict[str, Any]:
        if not self.endgame_enabled:
            return {"error": "endgame_context disabled"}
        if self.investigation.endgame_fetches >= self.investigation.endgame_max_fetches:
            return {
                "error": "endgame_context already fetched for this request; reuse the context block.",
                "orchestration_note": "Do not refetch identical endgame evidence.",
            }
        self.investigation.endgame_fetches += 1
        self._note("endgame-context")
        want_tb = bool(include_tablebase)
        target = self._target(investigation_id)
        pref = self.resolve_position_ref(target.id)
        body: dict[str, Any] = {
            "position": pref,
            "question": self.question,
            "projection": projection or "position_technique",
            "technique_ids": technique_ids or None,
            "position_id": position_id,  # curated teaching reference id (API), not investigation registry
            "include_tablebase": want_tb,
            "include_candidates": bool(include_candidates),
            "include_trajectories": True,
            "max_probes": self.investigation.endgame_max_tb_probes,
        }
        data = await self.client.endgame_context(body)
        # Count TB usage from package budget when present (shared server ProbeBudget).
        pkg = data.get("package") or {}
        budget = pkg.get("probe_budget") or (data.get("prompt_context") or {}).get("probe_budget") or {}
        used = int(budget.get("used") or 0)
        if used:
            self.investigation.endgame_tb_probes += used
            self.investigation.endgame_budget_notes.append(f"endgame_context_tb_used:{used}")
        return {
            "prompt_text": data.get("prompt_text"),
            "prompt_context": data.get("prompt_context"),
            "meta": data.get("meta"),
            "uncertainty": (data.get("prompt_context") or {}).get("uncertainty")
            or (pkg.get("uncertainty") if isinstance(pkg, dict) else None),
            "stockfish_searches": (data.get("meta") or {}).get("stockfish_searches", 0),
            "llm_calls": (data.get("meta") or {}).get("llm_calls", 0),
            "note": (
                "Recognition and technique evidence only unless tablebase was requested. "
                "Named patterns ≠ WDL. Do not substitute a teaching reference for evaluating the player's move."
            ),
        }

    async def _tool_tablebase_probe(
        self,
        include_moves: bool | None = None,
        moves: list[str] | None = None,
        compare_only: bool | None = None,
        investigation_id: str | None = None,
    ) -> dict[str, Any]:
        target = self._target(investigation_id)
        pref = self.resolve_position_ref(target.id)
        if not self.endgame_enabled:
            return {"error": "tablebase_probe disabled"}
        fen_key = target.fen
        # Reuse exact same request shape when possible (FEN-scoped — Phase 8E)
        cache_key = fen_key + "|" + str(bool(include_moves)) + "|" + ",".join(moves or []) + "|" + str(bool(compare_only))
        cached = self.investigation.tablebase_cache.get(cache_key)
        if cached is not None:
            self.investigation.reuse_notes.append("Reusing prior tablebase_probe for this position/request.")
            return {**cached, "reused": True, "orchestration_note": "Reuse cached tablebase evidence; do not re-probe.", "investigation_id": target.id}
        if not self.investigation.tb_probe_allowed():
            return {
                "error": "tablebase probe budget exhausted for this request",
                "budget": {
                    "used": self.investigation.endgame_tb_probes,
                    "max": self.investigation.endgame_max_tb_probes,
                },
            }
        self.investigation.record_tb_probe(fen_key, "tablebase_probe_tool")
        self._note("tablebase-probe")
        body: dict[str, Any] = {
            "position": pref,
            "include_moves": bool(include_moves),
            "compare_only": bool(compare_only),
            "max_probes": max(1, self.investigation.endgame_max_tb_probes - self.investigation.endgame_tb_probes + 1),
        }
        if moves:
            body["moves"] = moves[:32]
        data = await self.client.tablebase_probe(body)
        slim = {
            "probe_status": data.get("probe_status"),
            "provider": data.get("provider"),
            "raw_outcome": data.get("raw_outcome"),
            "normalized_outcome": data.get("normalized_outcome"),
            "perspective": data.get("perspective"),
            "clock": data.get("clock"),
            "completeness": data.get("completeness"),
            "unique_winning_move": data.get("unique_winning_move"),
            "moves": (data.get("moves") or [])[:24],
            "limitations": data.get("limitations"),
            "failure": data.get("failure"),
            "game_status": data.get("game_status"),
            "meta": data.get("meta"),
            "note": (
                "Exact evidence under provider conventions when available. "
                "Do not treat Stockfish scores as tablebase WDL. "
                "Outcome-preserving ≠ pedagogically best; DTZ ≠ mate distance."
            ),
        }
        self.investigation.tablebase_cache[cache_key] = slim
        return slim

    async def _tool_request_endgame_escalation(
        self,
        reason: str,
        need_engine_skills: bool | None = None,
    ) -> dict[str, Any]:
        if not self.endgame_enabled:
            return {"error": "endgame escalation disabled"}
        ok = self.investigation.grant_endgame_escalation(
            reason,
            skill_calls=2 if need_engine_skills else 1,
        )
        return {
            "granted": ok,
            "reason": reason,
            "need_engine_skills": bool(need_engine_skills),
            "endgame_path": self.investigation.endgame_path,
            "max_skill_calls": self.investigation.endgame_max_skill_calls,
            "escalations": list(self.investigation.endgame_escalations),
            "notes": self.investigation.endgame_budget_notes[-6:],
            "orchestration_note": (
                "Escalation granted — you may use a bounded engine skill if still needed."
                if ok
                else "Escalation refused — continue with existing endgame evidence or acknowledge uncertainty."
            ),
        }

    async def _attach_tablebase_review(
        self, uci: str, payload: dict[str, Any], *, investigation_id: str | None = None
    ) -> dict[str, Any]:
        """Optional TB overlay for ReviewMove — does not replace engine verdicts."""
        if not self.endgame_tablebase_review:
            return payload
        if self.investigation.endgame_path in {None, "none"} and not self.endgame_enabled:
            return payload
        # Only attach when endgame path wants TB or low-material engine-assisted review.
        path = self.investigation.endgame_path
        if path not in {"tablebase_supported", "engine_assisted", "factual_direct"} and path != "conceptual_technique":
            # Still allow when explicitly enabled and piece count low
            piece_count = sum(1 for c in self.fen.split()[0] if c.isalpha())
            if piece_count > 7:
                return payload
        target = self._target(investigation_id)
        pref = self.resolve_position_ref(target.id)
        cache_key = target.fen + "|True|" + uci + "|True"
        probe = self.investigation.tablebase_cache.get(cache_key)
        if probe is None:
            if not self.investigation.tb_probe_allowed():
                payload["tablebase_evidence"] = {
                    "available": False,
                    "reason": "probe_budget_exhausted",
                    "note": "Engine ReviewMove unchanged; tablebase overlay skipped.",
                }
                return payload
            self.investigation.record_tb_probe(target.fen, "review_move_tb_overlay")
            self._note("tablebase-probe")
            try:
                data = await self.client.tablebase_probe(
                    {
                        "position": pref,
                        "include_moves": True,
                        "compare_only": True,
                        "moves": [uci],
                        "max_probes": 8,
                    }
                )
            except ChessApiError as exc:
                payload["tablebase_evidence"] = {"available": False, "reason": str(exc)}
                return payload
            probe = {
                "probe_status": data.get("probe_status"),
                "raw_outcome": data.get("raw_outcome"),
                "normalized_outcome": data.get("normalized_outcome"),
                "clock": data.get("clock"),
                "completeness": data.get("completeness"),
                "moves": data.get("moves") or [],
                "failure": data.get("failure"),
                "limitations": data.get("limitations"),
            }
            self.investigation.tablebase_cache[cache_key] = probe

        root_wdl = (probe.get("raw_outcome") or {}).get("wdl")
        move_ev = None
        for m in probe.get("moves") or []:
            if m.get("uci") == uci:
                move_ev = m
                break
        relation = (move_ev or {}).get("relation_to_root")
        root_player_class = (move_ev or {}).get("root_player_outcome_class")
        transition = None
        if relation == "preserves":
            transition = "outcome_preserved"
        elif relation == "worsens":
            transition = "outcome_worsened"
        elif relation == "improves":
            transition = "outcome_improved"
        elif relation == "unavailable":
            transition = "outcome_unavailable"
        payload["tablebase_evidence"] = {
            "available": probe.get("probe_status") == "ok" and root_wdl is not None,
            "probe_status": probe.get("probe_status"),
            "root_wdl": root_wdl,
            "normalized": probe.get("normalized_outcome"),
            "clock": probe.get("clock"),
            "completeness": probe.get("completeness"),
            "reviewed_uci": uci,
            "relation_to_root": relation,
            "root_player_outcome_class": root_player_class,
            "outcome_transition": transition,
            "failure": probe.get("failure"),
            "note": (
                "Tablebase overlay is separate from engine ReviewMove verdicts. "
                "Preserving a theoretical win is not a mistake solely for missing a teaching milestone; "
                "apparent geometric progress is not sound if outcome evidence worsens. "
                "Raw WDL ≠ automatic actual-game result; cursed/blessed remain distinct."
            ),
            "limitations": (probe.get("limitations") or [])[:3],
        }
        return payload

    async def _tool_analyze_position(self, multipv: int = 3, investigation_id: str | None = None) -> dict[str, Any]:
        blocked = self._skill_gate("analyze_position")
        if blocked:
            return blocked
        self._record_domain_skill("analyze_position")
        target = self._target(investigation_id)
        pref = self.resolve_position_ref(target.id)
        fullmove, white = self._fen_meta(target.fen)
        multipv = max(1, min(5, int(multipv)))
        self.investigation.analyzes += 1
        if self.investigation.analyzes > 1 and self.investigation.reviews:
            note = (
                "You already have review_move evidence for "
                f"{', '.join(self.investigation.reviews)}; prefer inspect_relationships / explore_line "
                "instead of another full analyze unless candidates are still unknown."
            )
            self.investigation.reuse_notes.append(note)
        else:
            note = None
        self._note("analyze")
        data = await self.client.analyze(pref, {**self.limits, "multipv": multipv})
        a = data["analysis"]
        self.engine_is_mock |= a["engine"]["name"] == "mock"
        out = {
            "position_id": target.id,
            "fen": target.fen,
            "engine": a["engine"]["name"],
            "engine_note": _mock_note(a["engine"]["name"]),
            "depth": a["depth"],
            "lines": [
                {
                    "rank": c["rank"],
                    "move": c["move"]["san"],
                    "score": fmt_score(c["score"]),
                    "line": numbered([m["san"] for m in c["pv"][:10]], fullmove, white),
                }
                for c in a["candidates"]
            ],
            "game_over": not a["candidates"],
        }
        if note:
            out["orchestration_note"] = note
        return out

    async def _tool_compare_moves(self, moves: list[str], investigation_id: str | None = None) -> dict[str, Any]:
        blocked = self._skill_gate("compare_moves")
        if blocked:
            return blocked
        self._record_domain_skill("compare_moves")
        target = self._target(investigation_id)
        pref = self.resolve_position_ref(target.id)
        fullmove, white = self._fen_meta(target.fen)
        moves = list(moves)[:5]
        self.investigation.compares += 1
        self._note("move")
        ucis, illegal = [], []
        for san in moves:
            uci, reason = await self.client.to_uci(pref, san)
            (ucis.append(uci) if uci else illegal.append({"move": san, "reason": reason}))
        result: dict[str, Any] = {"illegal": illegal, "position_id": target.id, "fen": target.fen}
        if not ucis:
            return result
        self._note("compare")
        data = await self.client.compare(pref, ucis, self.limits)
        best = data["best"]
        result["best"] = {
            "move": best["move"]["san"],
            "score": fmt_score(best["score"]),
            "line": numbered([m["san"] for m in best["pv"][:10]], fullmove, white),
        }
        result["lines"] = [
            {
                "move": ln["move"]["san"],
                "score": fmt_score(ln["score"]),
                "loss_cp": ln["loss_cp"],
                "verdict": "best" if ln["is_best"] else classify_loss(ln["loss_cp"]),
                "line": numbered([m["san"] for m in ln["pv"][:10]], fullmove, white),
                "differences": [describe_difference(d) for d in ln["differences"]],
            }
            for ln in data["lines"]
        ]
        return result

    async def _tool_explore_line(self, moves: list[str], investigation_id: str | None = None) -> dict[str, Any]:
        self.investigation.explores += 1
        self._note("move")
        target = self._target(investigation_id)
        pref = self.resolve_position_ref(target.id)
        fullmove, white = self._fen_meta(target.fen)
        pos = {"start_fen": pref["start_fen"], "moves": list(pref["moves"])}
        played: list[str] = []
        for san in list(moves)[:40]:
            data = await self.client.move(pos, san, "san")
            if not data["legal"]:
                return {
                    "legal": False,
                    "position_id": target.id,
                    "played": numbered(played, fullmove, white),
                    "illegal_move": san,
                    "reason": (data.get("reason") or {}).get("message", "illegal"),
                }
            played.append(data["move"]["san"])
            pos = data["next"]
        self._note("position")
        after = await self.client.position(pos)
        result: dict[str, Any] = {
            "legal": True,
            "position_id": target.id,
            "root_fen": target.fen,
            "line": numbered(played, fullmove, white),
            "resulting_position": position_brief(after, played[-1] if played else None),
            "note": "Hypothetical/alternative lines are not the player's actual game unless origin is historical_game.",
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

    async def _tool_review_move(self, move: str, investigation_id: str | None = None) -> dict[str, Any]:
        blocked = self._skill_gate("review_move")
        if blocked:
            return blocked
        self._record_domain_skill("review_move")
        self._note("move")
        target = self._target(investigation_id)
        pref = self.resolve_position_ref(target.id)
        uci, reason = await self.client.to_uci(pref, move)
        if not uci:
            return {"error": reason or f"{move} is not legal here", "position_id": target.id}
        san_key = move.strip()
        cache_key = f"{target.fen}|{uci}"
        cached = self.investigation.reviews.get(cache_key)
        if cached:
            note = f"Reusing prior review_move for {cached.get('reviewed_move') or san_key} at {target.id}; do not search again."
            self.investigation.reuse_notes.append(note)
            return {**{k: v for k, v in cached.items() if not k.startswith("_")}, "reused": True, "orchestration_note": note, "position_id": target.id}
        self._note("review-move")
        data = await self.client.review_move(pref, uci)
        mode = (data.get("explanation") or {}).get("mode")
        anchor = (data.get("explanation") or {}).get("anchor")
        gap = data.get("gap") or {}
        ref = data.get("refutation_line") or []
        verdict = data.get("verdict")
        reviewed_san = (data.get("reviewed_move") or {}).get("san") or san_key
        fullmove, white = self._fen_meta(target.fen)
        payload = {
            "position_id": target.id,
            "fen": target.fen,
            "reviewed_move": reviewed_san,
            "best_move": (data.get("best_move") or {}).get("san"),
            "verdict": verdict,
            "explanation_mode": mode,
            "explanation_license": _license_text(mode, verdict),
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
                fullmove,
                white,
            )
            if ref
            else None,
            "forcedness": data.get("forcedness"),
            "forcedness_guidance": _forcedness_text(data.get("forcedness")),
            "evidence_ids": {
                "anchor_id": (anchor or {}).get("id") if anchor else None,
                "search_ids": [s.get("id") for s in (data.get("searches") or []) if s.get("id")],
            },
            "investigation_hints": sufficiency_checklist(verdict, mode, self.question),
            "_uci": uci,
        }
        payload = await self._attach_tablebase_review(uci, payload, investigation_id=target.id)
        from .evidence_precedence import reconcile_review_move_evidence

        payload = reconcile_review_move_evidence(payload)
        self.investigation.reviews[cache_key] = payload
        return {k: v for k, v in payload.items() if not k.startswith("_")}

    async def _tool_inspect_relationships(
        self,
        after: list[str] | None = None,
        focus_squares: list[str] | None = None,
        hypothesis: str | None = None,
        investigation_id: str | None = None,
    ) -> dict[str, Any]:
        """Deterministic relationship scan — composes /v1/position facts (no new Core skill)."""
        self.investigation.relationship_inspects += 1
        target = self._target(investigation_id)
        pref = self.resolve_position_ref(target.id)
        pos = {"start_fen": pref["start_fen"], "moves": list(pref["moves"])}
        played: list[str] = []
        for san in list(after or [])[:8]:
            self._note("move")
            data = await self.client.move(pos, san, "san")
            if not data["legal"]:
                return {
                    "legal": False,
                    "position_id": target.id,
                    "illegal_move": san,
                    "played": played,
                    "reason": (data.get("reason") or {}).get("message", "illegal"),
                }
            played.append(data["move"]["san"])
            pos = data["next"]
        self._note("position")
        after_pos = await self.client.position(pos)
        facts = after_pos.get("facts") or []
        focus = {s.lower() for s in (focus_squares or []) if isinstance(s, str)}
        if focus:
            filtered = []
            for f in facts:
                blob = json.dumps(f).lower()
                if any(sq in blob for sq in focus):
                    filtered.append(f)
            facts = filtered
        relationships = relationship_digest(facts)
        status = "proposed"
        if hypothesis:
            # Presence of related facts = supporting observations only — never supported_in_scope by itself.
            status = "supporting_observations" if relationships else "unresolved"
            self.investigation.note_hypothesis(
                hypothesis,
                status=status,
                evidence_refs=[r.split(":")[0] for r in relationships[:6]],
                note="relationships observed; not yet a verified mechanism — use explore_line/review_move",
            )
        return {
            "legal": True,
            "position_id": target.id,
            "fen": target.fen,
            "after": played or None,
            "relationships": relationships,
            "relationship_count": len(relationships),
            "hypothesis_recorded": hypothesis,
            "hypothesis_status": status if hypothesis else None,
            "caution": (
                "These are observed board relationships, not proof that exploiting them is beneficial. "
                "Verify candidate moves and opponent resources before asserting a mechanism. "
                "Do not mark a hypothesis supported_in_scope from relationships alone."
            ),
        }

    async def _tool_consult_knowledge(self, focus: str | None = None) -> dict[str, Any]:
        self.investigation.knowledge_consults += 1
        q = self.question
        if focus:
            q = f"{q} {focus}"
        hits = retrieve_knowledge(
            facts=self.initial_facts,
            question=q,
            limit=self.knowledge_limit,
            enabled=self.knowledge_enabled,
        )
        retrieved = [h.record.id for h in hits]
        # Track ignored high-level peers briefly for debugging (same query, beyond limit).
        all_hits = retrieve_knowledge(
            facts=self.initial_facts,
            question=q,
            limit=self.knowledge_limit + 4,
            enabled=self.knowledge_enabled,
        )
        ignored = [h.record.id for h in all_hits if h.record.id not in retrieved]
        self.investigation.knowledge_retrieved = retrieved
        self.investigation.knowledge_ignored = ignored
        if not self.knowledge_enabled:
            return {"enabled": False, "principles": [], "note": "Knowledge retrieval disabled for this request."}
        return {
            "enabled": True,
            "focus": focus,
            "principles": [
                {
                    "id": h.record.id,
                    "concept": h.record.concept,
                    "score": h.score,
                    "reasons": h.reasons,
                    "card": h.record.advisory_card(),
                }
                for h in hits
            ],
            "ignored_ids": ignored,
            "caution": "Advisory only. Retrieval does not establish applicability or truth.",
            "text": format_retrieval_block(hits) if hits else "No strongly matching principles.",
        }

    async def _tool_analyze_threats(
        self,
        objective: str = "immediate_opportunities",
        proposed_move: str | None = None,
        candidate_move: str | None = None,
        focus_squares: list[str] | None = None,
        hypothesis: str | None = None,
        investigation_id: str | None = None,
    ) -> dict[str, Any]:
        target = self._target(investigation_id)
        pref = self.resolve_position_ref(target.id)
        blocked = self._skill_gate("analyze_threats")
        if blocked:
            return blocked
        self._record_domain_skill("analyze_threats")
        self.investigation.threat_analyses += 1
        proposed_uci = None
        candidate_uci = None
        if proposed_move:
            self._note("move")
            proposed_uci, reason = await self.client.to_uci(pref, proposed_move)
            if not proposed_uci:
                return {"error": reason or f"{proposed_move} is not legal here"}
        if candidate_move:
            # For after_move, candidate is relative to the after-move board — resolve at root for investigate_candidate.
            pos = pref
            if objective == "after_move" and proposed_uci:
                # Candidate would be after proposed; leave as-is for investigate at root only.
                pass
            self._note("move")
            candidate_uci, reason = await self.client.to_uci(pos, candidate_move)
            if not candidate_uci:
                return {"error": reason or f"{candidate_move} is not legal here"}
        # Reuse review_move concrete evidence when it already answers the threat question.
        if self.investigation.reviews and objective in ("immediate_opportunities", "opponent_pressure"):
            for san, rev in self.investigation.reviews.items():
                if rev.get("explanation_mode") == "CONCRETE" and rev.get("anchor"):
                    note = (
                        f"Prior review_move for {san} already has CONCRETE anchor "
                        f"{(rev.get('anchor') or {}).get('kind')}; reuse before re-searching broadly."
                    )
                    self.investigation.reuse_notes.append(note)
                    # Still run threat analysis if explicitly requested, but surface the reuse hint.
                    break
            else:
                note = None
        else:
            note = None

        self._note("analyze-threats")
        try:
            data = await self.client.analyze_threats(
                pref,
                objective=objective,
                proposed_move=proposed_uci,
                candidate_move=candidate_uci,
                focus_squares=focus_squares,
            )
        except ChessApiError as exc:
            return {"error": f"{exc.code}: {exc}"}

        threats = data.get("threats") or []
        compact = []
        for t in threats[:8]:
            compact.append(
                {
                    "id": t.get("id"),
                    "kind": t.get("candidate_kind") or t.get("kind"),
                    "candidate": (t.get("candidate") or {}).get("san") or t.get("candidate"),
                    "target": t.get("target"),
                    "severity": t.get("severity"),
                    "status": t.get("status"),
                    "mover_material_gain_cp": t.get("mover_material_gain_cp"),
                    "mate": t.get("mate"),
                    "defenses": [
                        {
                            "san": (d.get("move") or {}).get("san"),
                            "classification": d.get("classification"),
                            "mover_net_cp_vs_root": d.get("mover_net_cp_vs_root"),
                        }
                        for d in (t.get("defenses_investigated") or [])[:4]
                    ],
                    "note": t.get("note"),
                    "limitations": t.get("limitations") or t.get("defense_scope"),
                }
            )
        if hypothesis:
            supported = any(
                t.get("status") in ("supported", "supported_vs_sampled_defenses") for t in threats
            )
            self.investigation.note_hypothesis(
                hypothesis,
                status="supported_in_scope" if supported else "investigation_pending",
                evidence_refs=[t.get("id") for t in threats if t.get("id")][:6],
                note="analyze_threats evidence; teach only supported/defensible findings; not exhaustive force",
            )
        budget = data.get("budget") or {}
        out = {
            "objective": data.get("objective"),
            "prefix": [m.get("san") for m in (data.get("analysis_position_prefix") or [])],
            "threats": compact,
            "threat_count": len(threats),
            "budget": {
                "engine_calls": budget.get("engine_calls"),
                "nodes_used": budget.get("nodes_used"),
                "exhausted": budget.get("exhausted"),
            },
            "notes": data.get("notes"),
            "semantics": data.get("semantics"),
            "caution": (
                "Structured threat evidence only. Do not claim forcing/forced outcomes beyond status and "
                "examined defenses (supported_vs_sampled ≠ mathematically forced). Do not confuse engine eval "
                "with material counts. Prefer piece-language material from material_after.summary when present."
            ),
        }
        if note:
            out["orchestration_note"] = note
        return out

    async def _tool_analyze_tactics(
        self,
        objective: str = "identify_mechanisms",
        candidate_move: str | None = None,
        comparison_move: str | None = None,
        mechanism_hypothesis: str | None = None,
        focus_squares: list[str] | None = None,
        investigation_id: str | None = None,
    ) -> dict[str, Any]:
        target = self._target(investigation_id)
        pref = self.resolve_position_ref(target.id)
        blocked = self._skill_gate("analyze_tactics")
        if blocked:
            return blocked
        self._record_domain_skill("analyze_tactics")
        self.investigation.tactical_mechanisms += 1
        cand_uci = None
        cmp_uci = None
        if candidate_move:
            self._note("move")
            cand_uci, reason = await self.client.to_uci(pref, candidate_move)
            if not cand_uci:
                return {"error": reason or f"{candidate_move} is not legal here"}
        if comparison_move:
            self._note("move")
            cmp_uci, reason = await self.client.to_uci(pref, comparison_move)
            if not cmp_uci:
                return {"error": reason or f"{comparison_move} is not legal here"}
        self._note("analyze-tactics")
        try:
            data = await self.client.analyze_tactics(
                pref,
                objective=objective,
                candidate_move=cand_uci,
                comparison_move=cmp_uci,
                mechanism_hypothesis=mechanism_hypothesis,
                focus_squares=focus_squares,
            )
        except ChessApiError as exc:
            return {"error": f"{exc.code}: {exc}"}
        mechanisms = data.get("mechanisms") or []
        compact = []
        for m in mechanisms[:6]:
            compact.append(
                {
                    "id": m.get("id"),
                    "kind": m.get("kind"),
                    "evidence_level": m.get("evidence_level"),
                    "hypothesis": m.get("hypothesis"),
                    "candidate": (m.get("candidate") or {}).get("san") or m.get("candidate"),
                    "relationships": (m.get("relationships") or [])[:6],
                    "threat_status": (m.get("threat_evidence") or {}).get("status"),
                    "note": m.get("note"),
                    "forcedness_claim": m.get("forcedness_claim"),
                }
            )
        if mechanism_hypothesis:
            supported = any(m.get("evidence_level") == "mechanism_supported_in_scope" for m in mechanisms)
            self.investigation.note_hypothesis(
                mechanism_hypothesis,
                status="supported_in_scope" if supported else "investigation_pending",
                evidence_refs=[m.get("id") for m in mechanisms if m.get("id")][:6],
                note="analyze_tactics evidence; motif alone is not support",
            )
        budget = data.get("budget") or {}
        return {
            "objective": data.get("objective"),
            "candidate": (data.get("candidate_move") or {}).get("san"),
            "comparison": (data.get("comparison_move") or {}).get("san"),
            "mechanisms": compact,
            "mechanism_count": len(mechanisms),
            "contrast_caution": (data.get("contrast") or {}).get("caution"),
            "budget": {
                "engine_calls": budget.get("engine_calls"),
                "nodes_used": budget.get("nodes_used"),
                "exhausted": budget.get("exhausted"),
            },
            "notes": data.get("notes"),
            "semantics": data.get("semantics"),
            "caution": (
                "Mechanism evidence only. Do not treat geometric motifs or engine preference as proof. "
                "supported_in_scope is vs sampled defenses — not exhaustive force. Name motifs only when useful."
            ),
        }

    async def _tool_analyze_endgame(
        self,
        objective: str = "assess_conversion",
        candidate_move: str | None = None,
        comparison_move: str | None = None,
        technique_id: str | None = None,
        strategic_hypothesis: str | None = None,
        include_tablebase: bool | None = True,
        investigation_id: str | None = None,
    ) -> dict[str, Any]:
        target = self._target(investigation_id)
        pref = self.resolve_position_ref(target.id)
        blocked = self._skill_gate("analyze_endgame")
        if blocked:
            return blocked
        self._record_domain_skill("analyze_endgame")
        cand_uci = None
        cmp_uci = None
        if candidate_move:
            self._note("move")
            cand_uci, reason = await self.client.to_uci(pref, candidate_move)
            if not cand_uci:
                return {"error": reason or f"{candidate_move} is not legal here"}
        if comparison_move:
            self._note("move")
            cmp_uci, reason = await self.client.to_uci(pref, comparison_move)
            if not cmp_uci:
                return {"error": reason or f"{comparison_move} is not legal here"}
        self._note("analyze-endgame")
        try:
            data = await self.client.analyze_endgame(
                pref,
                objective=objective,
                candidate_move=cand_uci,
                comparison_move=cmp_uci,
                technique_id=technique_id,
                strategic_hypothesis=strategic_hypothesis,
                include_tablebase=True if include_tablebase is None else bool(include_tablebase),
            )
        except ChessApiError as exc:
            return {"error": f"{exc.code}: {exc}"}
        if strategic_hypothesis:
            self.investigation.note_hypothesis(
                strategic_hypothesis,
                status=data.get("support_status") or "investigation_pending",
                evidence_refs=[p.get("id") for p in (data.get("plans") or []) if p.get("id")][:6],
                note="analyze_endgame evidence; engine viability ≠ strategic mechanism proof",
            )
        return {
            "objective": data.get("objective"),
            "support_status": data.get("support_status"),
            "hypotheses": [
                {
                    "id": h.get("id"),
                    "objective": h.get("strategic_objective"),
                    "status": h.get("investigation_status"),
                    "note": h.get("note"),
                }
                for h in (data.get("hypotheses") or [])[:4]
            ],
            "plans": [
                {
                    "id": p.get("id"),
                    "move": (p.get("move") or {}).get("san") or (p.get("move") or {}).get("uci"),
                    "objective": p.get("objective"),
                    "status": p.get("investigation_status"),
                    "engine": p.get("engine_viability"),
                }
                for p in (data.get("plans") or [])[:4]
            ],
            "competing_objectives": (data.get("competing_objectives") or [])[:2],
            "defensive_resources": {
                "kinds": [r.get("kind") for r in ((data.get("defensive_resources") or {}).get("resources") or [])[:6]],
                "distinctions": ((data.get("defensive_resources") or {}).get("distinctions") or [])[:4],
            }
            if data.get("defensive_resources")
            else None,
            "fortress_hypothesis": {
                "label": (data.get("fortress_hypothesis") or {}).get("label"),
                "status": (data.get("fortress_hypothesis") or {}).get("investigation_status"),
                "terminology": (data.get("fortress_hypothesis") or {}).get("terminology"),
            }
            if data.get("fortress_hypothesis")
            else None,
            "transition": {
                "guaranteed": (data.get("transition") or {}).get("transition_guaranteed"),
                "resulting_fen": ((data.get("transition") or {}).get("resulting_position") or {}).get("fen"),
                "opponent_can_decline": ((data.get("transition") or {}).get("resulting_position") or {}).get(
                    "opponent_can_decline_recapture"
                ),
                "tablebase_descendant_note": (
                    ((data.get("transition") or {}).get("resulting_position") or {}).get("tablebase") or {}
                ).get("note"),
            }
            if data.get("transition")
            else None,
            "milestones": data.get("milestones"),
            "tablebase_root_wdl": ((data.get("tablebase_evidence") or {}).get("root") or {}).get("wdl"),
            "unresolved_questions": (data.get("unresolved_questions") or [])[:4],
            "budget": data.get("budget"),
            "computational": data.get("computational"),
            "notes": (data.get("notes") or [])[:6],
            "limitations": (data.get("search_scope_limitations") or [])[:4],
            "orchestration_note": (
                "Teach objectives and relationships. Keep theoretical outcome, engine quality, "
                "technique alignment, and pedagogy as separate channels. "
                "Do not claim a unique plan when multiple viable approaches remain."
            ),
        }

    async def _tool_analyze_strategy(
        self,
        objective: str = "assess_opportunities",
        candidate_move: str | None = None,
        comparison_move: str | None = None,
        strategic_hypothesis: str | None = None,
        focus_squares: list[str] | None = None,
        investigation_id: str | None = None,
    ) -> dict[str, Any]:
        target = self._target(investigation_id)
        pref = self.resolve_position_ref(target.id)
        blocked = self._skill_gate("analyze_strategy")
        if blocked:
            return blocked
        self._record_domain_skill("analyze_strategy")
        self.investigation.strategic_analyses += 1
        cand_uci = None
        cmp_uci = None
        if candidate_move:
            self._note("move")
            cand_uci, reason = await self.client.to_uci(pref, candidate_move)
            if not cand_uci:
                return {"error": reason or f"{candidate_move} is not legal here"}
        if comparison_move:
            self._note("move")
            cmp_uci, reason = await self.client.to_uci(pref, comparison_move)
            if not cmp_uci:
                return {"error": reason or f"{comparison_move} is not legal here"}
        self._note("analyze-strategy")
        try:
            data = await self.client.analyze_strategy(
                pref,
                objective=objective,
                candidate_move=cand_uci,
                comparison_move=cmp_uci,
                strategic_hypothesis=strategic_hypothesis,
                focus_squares=focus_squares,
            )
        except ChessApiError as exc:
            return {"error": f"{exc.code}: {exc}"}
        plans = data.get("plans") or []
        opportunities = data.get("opportunities") or []
        compact_plans = []
        for p in plans[:5]:
            compact_plans.append(
                {
                    "id": p.get("id"),
                    "objective": p.get("strategic_objective"),
                    "evidence_level": p.get("evidence_level"),
                    "hypothesis": p.get("hypothesis"),
                    "candidates": [
                        (m.get("san") if isinstance(m, dict) else m)
                        for m in (p.get("candidate_first_moves") or [])[:3]
                    ],
                    "opponent_resources": (p.get("opponent_resources") or [])[:4],
                    "competing": (p.get("competing_interpretations") or [])[:3],
                    "engine_best": ((p.get("engine_viability") or {}).get("best_move") or {}).get("san"),
                    "tactical_screen": {
                        "hanging_after": (p.get("tactical_screen") or {}).get("own_pieces_hanging_after"),
                        "threat_status": (p.get("tactical_screen") or {}).get("threat_status"),
                    }
                    if p.get("tactical_screen")
                    else None,
                    "note": p.get("note"),
                    "forcedness_claim": p.get("forcedness_claim"),
                }
            )
        compact_opps = [
            {
                "id": o.get("id"),
                "kind": o.get("kind"),
                "evidence_level": o.get("evidence_level"),
                "hypothesis": o.get("hypothesis"),
            }
            for o in opportunities[:6]
        ]
        if strategic_hypothesis:
            supported = any(p.get("evidence_level") == "supported_in_scope" for p in plans)
            self.investigation.note_hypothesis(
                strategic_hypothesis,
                status="supported_in_scope" if supported else "investigation_pending",
                evidence_refs=[p.get("id") for p in plans if p.get("id")][:6],
                note="analyze_strategy evidence; positional feature ≠ plan support",
            )
        facts = data.get("positional_facts") or {}
        budget = data.get("budget") or {}
        return {
            "objective": data.get("objective"),
            "candidate": (data.get("candidate_move") or {}).get("san"),
            "comparison": (data.get("comparison_move") or {}).get("san"),
            "positional_facts": {
                "open_files": [
                    {"file": f.get("file"), "kind": f.get("kind")}
                    for f in (facts.get("open_files") or [])[:4]
                ],
                "enemy_isolated": (facts.get("enemy_isolated") or [])[:4],
                "own_passed": (facts.get("own_passed") or [])[:4],
                "undeveloped_minors": facts.get("undeveloped_minors") or [],
                "candidate_outposts": [
                    o.get("square") for o in (facts.get("candidate_outposts") or [])[:4]
                ],
            },
            "opportunities": compact_opps,
            "plans": compact_plans,
            "plan_count": len(plans),
            "budget": {
                "engine_calls": budget.get("engine_calls"),
                "nodes_used": budget.get("nodes_used"),
                "exhausted": budget.get("exhausted"),
            },
            "notes": data.get("notes"),
            "semantics": data.get("semantics"),
            "caution": (
                "Strategic evidence only. Positional facts ≠ importance; engine preference ≠ unique plan; "
                "feature diffs ≠ causality. Multiple viable plans and unresolved outcomes are valid. "
                "Do not dump feature lists as coaching."
            ),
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


def _license_text(mode: str | None, verdict: str | None = None) -> str:
    if mode == "NONE" and verdict == "BEST":
        return (
            "License NONE with BEST: the move is preferred under the search policy, but this does not "
            "explain the mechanism. Do not invent superiority over uncompared alternatives. You may "
            "investigate and describe verified relationships/continuations when the player asks why."
        )
    if mode == "NONE" and verdict == "EFFECTIVELY_EQUAL":
        return (
            "License NONE with EFFECTIVELY_EQUAL: do not invent objective superiority. You may still "
            "investigate and explain practical differences (structure, development, complexity, king safety)."
        )
    return {
        "NONE": (
            "License NONE: do not invent a causal superiority story. You may describe verified board "
            "relationships and practical differences without claiming unsupported superiority."
        ),
        "SLIGHT_ONLY": (
            "License SLIGHT_ONLY: you may state a small engine preference. Do not present a concrete "
            "tactical cause as established, and do not escalate this into a major mistake."
        ),
        "CONCRETE": (
            "License CONCRETE: explain using the returned anchor, refutation line, and forcedness. "
            "Stay grounded in that evidence; investigate only enough to make the consequence clear. "
            "Do not call a PV forced unless forcedness supports it."
        ),
        "GRADUAL": (
            "License GRADUAL: the preference is meaningful, but no single verified tactical event was "
            "established. You may investigate a plausible mechanism; if it does not verify, say so. "
            "Do not invent a forcing tactic or claim material loss without evidence. Absence of a "
            "concrete anchor does not prove the reason is positional."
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
