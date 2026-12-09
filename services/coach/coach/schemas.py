"""Web app <-> coach service types. Mirrors apps/web/src/coach/types.ts; Person 2 owns both ends.

Chess types (PositionRef, Move, ClaimResult) follow packages/analysis-schema/openapi.yaml.
"""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

AnnotationColor = Literal["green", "red", "blue", "yellow"]
SQUARE = r"^[a-h][1-8]$"


class PositionRef(BaseModel):
    start_fen: str = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
    moves: list[str] = Field(default_factory=list)


class Move(BaseModel):
    uci: str
    san: str


class ChatTurn(BaseModel):
    role: Literal["user", "coach"]
    content: str
    # FEN of the position this turn was about; turns about other positions are labelled for the LLM.
    fen: str | None = None


PLAYER_ID = r"^p_[A-Za-z0-9_-]{1,64}$"
Level = Literal["beginner", "intermediate", "advanced"]
ExplanationDepth = Literal["short", "normal", "detailed"]


class WorkspaceContext(BaseModel):
    """Client board/workspace snapshot for stale-action rejection (Phase 9).

    `game_version` is a game *revision* (new game / import / reset), not the
    selected-node cursor. Relative navigation resolves to absolute targets using
    `current_node_id` / `current_ply` from request time.
    """

    game_version: int = 0
    current_node_id: str | None = None
    current_ply: int = 0
    path_length: int = 0


class WorkspaceAction(BaseModel):
    """Typed UI action the frontend validates and executes. Not executable code."""

    type: Literal[
        "go_start",
        "go_end",
        "go_relative",
        "go_ply",
        "go_move",
        "show_line",
        "close_line",
    ]
    delta: int | None = None
    ply: int | None = None
    move_number: int | None = Field(default=None, ge=1, le=300)
    color: Literal["white", "black"] | None = None
    when: Literal["after", "before"] = "after"
    line_index: int | None = Field(default=None, ge=0, le=20)
    # Absolute anchors (Phase 9.0): prefer these over stepping from whatever node is selected when the reply arrives.
    from_node_id: str | None = None
    target_node_id: str | None = None
    target_ply: int | None = None
    # Stable playable variation (not merely line_index in the current answer).
    variation_id: str | None = None
    line: dict[str, Any] | None = None
    expected_game_version: int | None = None
    label: str | None = None


class CoachRequest(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    position: PositionRef
    last_move: Move | None = None
    player_id: str = Field(default="p_anonymous", pattern=PLAYER_ID)
    history: list[ChatTurn] = Field(default_factory=list, max_length=12)
    # Optional override of the automatic routing ("think harder").
    depth: Literal["auto", "fast", "deep"] = "auto"
    # Groups questions into sessions in player memory (one per page load in the web app).
    session_id: str | None = Field(default=None, max_length=64)
    # The side the player plays (the web app sends the board orientation). None = unknown.
    player_color: Literal["white", "black"] | None = None
    # Phase 9: displayed-board workspace (not investigation roots).
    workspace: WorkspaceContext | None = None
    # Phase 9C: bind follow-ups to a Game Explanations artifact (session store).
    explanation_id: str | None = Field(default=None, max_length=64)
    # Phase 9D: interactive Game Review session (shared coach; not a second agent).
    review_session_id: str | None = Field(default=None, max_length=64)
    review_perspective: Literal["white", "black", "observer"] | None = None
    review_stage: Literal["report", "interactive"] | None = None


class BoardArrow(BaseModel):
    from_: str = Field(alias="from", pattern=SQUARE)
    to: str = Field(pattern=SQUARE)
    color: AnnotationColor

    model_config = {"populate_by_name": True}


class BoardHighlight(BaseModel):
    square: str = Field(pattern=SQUARE)
    color: AnnotationColor


class BoardAnnotations(BaseModel):
    arrows: list[BoardArrow] = Field(default_factory=list)
    highlights: list[BoardHighlight] = Field(default_factory=list)


class CheckedClaim(BaseModel):
    # The model's own words.
    text: str
    # What the verifier actually tested, written by the coach (e.g. "the pawn on d4 is passed").
    checked: str = ""
    # ClaimResult from /v1/verify: {id, verdict, reason, facts?}
    result: dict[str, Any]


class LineStep(BaseModel):
    uci: str
    san: str
    # Position and game status after this move, from the chess API.
    fen: str
    state: str
    in_check: bool
    winner: Literal["white", "black"] | None = None


class CoachLine(BaseModel):
    """A line from the answer that /v1/verify supported, ready to play back on the board."""

    title: str
    # The position the line starts from (the position the question was asked in).
    start_fen: str
    steps: list[LineStep]


class Usage(BaseModel):
    input_tokens: int = 0
    cached_tokens: int = 0
    output_tokens: int = 0
    reasoning_tokens: int = 0
    llm_calls: int = 0
    cost_usd: float = 0.0


class CoachResponse(BaseModel):
    answer: str
    annotations: BoardAnnotations
    claims: list[CheckedClaim]
    tools_used: list[str]
    # Coach tools the model called (analyze_position, review_game, ...), for evaluation.
    tools_called: list[str] = Field(default_factory=list)
    model: str
    tier: Literal["fast", "deep", "fallback"] = "fast"
    usage: Usage = Field(default_factory=Usage)
    # Verified lines the player can play back on the board.
    lines: list[CoachLine] = Field(default_factory=list)
    # What player memory told the coach, so the UI can show who it answered for.
    level: Level = "intermediate"
    explanation_depth: ExplanationDepth = "normal"
    # Phase 9: explicit board/workspace actions (validated by the frontend).
    workspace_actions: list[WorkspaceAction] = Field(default_factory=list)

    def to_json(self) -> dict[str, Any]:
        return self.model_dump(by_alias=True)


class PlayerUpdate(BaseModel):
    """PATCH /v1/players/{id}. Only the fields sent are changed; null clears rating or level."""

    rating: int | None = Field(default=None, ge=100, le=3500)
    level: Level | None = None
    explanation_depth: ExplanationDepth | None = None

    model_config = {"extra": "forbid"}


class GameExplanationRequest(BaseModel):
    """POST /v1/game-explanations — start AI Game Explanations from shared Game Review evidence."""

    review_report: dict[str, Any]
    game: dict[str, Any] | None = None
    analysis_job_id: str | None = None
    start_fen: str | None = None
    mainline_uci: list[str] | None = None
    perspective: Literal["white", "black", "observer"] = "observer"
    player_id: str = Field(default="p_anonymous", pattern=PLAYER_ID)
    session_id: str | None = Field(default=None, max_length=64)
    max_moments: int = Field(default=6, ge=2, le=10)
    prioritize_ply: int | None = Field(default=None, ge=0, le=600)
    force: bool = False
    # Phase 9D: summary = compact progressive overview; full = deeper moment investigation.
    mode: Literal["summary", "full"] = "full"

    model_config = {"extra": "forbid"}


class GameUrlImportRequest(BaseModel):
    """POST /v1/import-game-url — fetch a public game PGN from an allowlisted provider."""

    url: str = Field(min_length=12, max_length=500)

    model_config = {"extra": "forbid"}
