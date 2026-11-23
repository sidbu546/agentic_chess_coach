"""Deterministic test corpora: positions, moves, claims and PGNs.

Everything is generated from a fixed seed, so a failure can be reproduced exactly.
"""
from __future__ import annotations

import random
from collections.abc import Iterator

import chess
import chess.pgn

# Positions chosen because something specific happens in them.
EDGE_FENS = {
    "start": chess.STARTING_FEN,
    "absolute pin, knight": "rnbqk2r/pppp1ppp/4pn2/8/1bPP4/2N5/PP2PPPP/R1BQKBNR w KQkq - 2 4",
    "relative pin, bishop shields rook": "3qk3/8/8/8/3B4/8/8/3RK3 w - - 0 1",
    "relative pin, pinned piece can take the pinner": "4k3/8/8/8/6b1/5B2/8/3QK3 w - - 0 1",
    "absolute pin, rook may move along the file": "4r1k1/8/8/8/8/8/4R3/4K3 w - - 0 1",
    "pinned from two directions": "3rk3/b7/8/8/3N4/8/8/3Q2K1 w - - 0 1",
    "equal value alignment": "4k3/8/8/8/8/b7/1N6/2B1K3 w - - 0 1",
    "queen in front of rook": "3rk3/8/8/8/8/3Q4/8/3RK3 w - - 0 1",
    "check by a pinned knight": "8/8/8/8/1b2k3/2N5/8/4K3 b - - 0 1",
    "defender is pinned": "4r1k1/8/8/2p5/3N4/4B3/8/4K3 w - - 0 1",
    "en passant available": "rnbqkbnr/1pp1pppp/p7/3pP3/8/8/PPPP1PPP/RNBQKBNR w KQkq d6 0 3",
    "en passant exposes the king": "8/8/8/KPp4r/8/8/8/7k w - c6 0 1",
    "en passant answers a check": "8/8/8/2k5/3Pp3/8/8/4K3 b - d3 0 1",
    "castling both sides": "r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1",
    "castling through check": "4kr2/8/8/8/8/8/8/R3K2R w KQ - 0 1",
    "castling into check": "4k1r1/8/8/8/8/8/8/R3K2R w KQ - 0 1",
    "castling while in check": "4k3/8/8/8/8/8/4r3/R3K2R w KQ - 0 1",
    "castling with b1 attacked": "1r2k3/8/8/8/8/8/8/R3K2R w KQ - 0 1",
    "promotion": "8/P7/8/8/8/8/8/k6K w - - 0 1",
    "promotion by capture": "1n6/P7/8/8/8/8/8/k6K w - - 0 1",
    "black promotion": "K6k/8/8/8/8/8/p7/8 b - - 0 1",
    "double check": "4k3/8/5N2/8/8/8/8/4R1K1 b - - 0 1",
    "checkmate": "rnb1kbnr/pppp1ppp/8/4p3/6Pq/5P2/PPPPP2P/RNBQKBNR w KQkq - 1 3",
    "stalemate": "7k/5Q2/6K1/8/8/8/8/8 b - - 0 1",
    "bare kings": "8/8/8/8/8/8/8/K6k w - - 0 1",
    "king and knight": "8/8/8/8/8/8/8/KN5k w - - 0 1",
    "same colour bishops": "8/8/8/8/8/8/8/KB3b1k w - - 0 1",
    "opposite colour bishops": "8/8/8/8/8/8/8/KB4bk w - - 0 1",
    "fifty moves, clock 98": "8/8/8/8/8/5k2/8/5K1R w - - 98 80",
    "fifty moves, clock 99": "8/8/8/8/8/5k2/8/5K1R w - - 99 80",
    "fifty moves, clock 100": "8/8/8/8/8/5k2/8/5K1R w - - 100 80",
    "seventy-five moves": "8/8/8/8/8/5k2/8/5K1R w - - 150 110",
    "ambiguous knights, file": "4k3/8/8/8/8/2N5/8/4K1N1 w - - 0 1",
    "ambiguous knights, rank": "4k3/8/8/2N5/8/2N5/8/4K3 w - - 0 1",
    "doubled and isolated pawns": "4k3/pp3p2/8/3P4/3P4/8/P5PP/4K3 w - - 0 1",
    "middlegame": "r1bq1rk1/pp2bppp/2n1pn2/2pp4/3P1B2/2PBPN2/PP1N1PPP/R2Q1RK1 b - - 5 8",
    "queens and loose pieces": "r3k2r/ppp2ppp/2n5/3qp3/1b1P2b1/2N1BN2/PPP2PPP/R2QKB1R w KQkq - 4 8",
    "pawn race": "8/5pk1/6p1/8/1P6/P7/5K2/8 w - - 0 40",
    "rook ending": "8/8/4k3/8/2R5/8/3rK3/8 w - - 10 60",
}

# Start FENs for random playouts: the initial position plus positions where
# promotions, en passant and castling are close at hand.
PLAYOUT_STARTS = [
    chess.STARTING_FEN,
    chess.STARTING_FEN,
    chess.STARTING_FEN,
    "r3k2r/pppq1ppp/2npbn2/2b1p3/2B1P3/2NPBN2/PPPQ1PPP/R3K2R w KQkq - 6 8",
    "8/1P3k2/8/8/8/8/2K3p1/8 w - - 0 1",
    "4k3/2p1p1p1/8/1P1P1P2/1p1p1p2/8/2P1P1P1/4K3 w - - 0 1",
    "r1bqk2r/pp1nbppp/2p1pn2/3p2B1/2PP4/2N1PN2/PP3PPP/R2QKB1R w KQkq - 3 7",
    "2r3k1/5ppp/8/8/8/8/5PPP/2R3K1 w - - 0 1",
    "6k1/8/6K1/8/8/8/8/3Q4 w - - 0 1",
]


def _pick_move(board: chess.Board, rng: random.Random) -> chess.Move:
    """A random legal move, biased towards captures, checks and promotions so that
    playouts reach tactical positions and endings instead of shuffling."""
    legal = sorted(board.legal_moves, key=chess.Move.uci)
    if rng.random() < 0.4:
        forcing = [m for m in legal if board.is_capture(m) or m.promotion or board.gives_check(m)]
        if forcing:
            return rng.choice(forcing)
    return rng.choice(legal)


def playout(rng: random.Random, start_fen: str, max_plies: int) -> chess.Board:
    """A board with a random legal game on its move stack."""
    board = chess.Board(start_fen)
    while len(board.move_stack) < max_plies and not board.is_game_over(claim_draw=False):
        board.push(_pick_move(board, rng))
    return board


def _ref_at(game: chess.Board, ply: int, style: str, rng: random.Random) -> dict:
    """A PositionRef for the position after `ply` moves of `game`, in one of three shapes."""
    moves = game.move_stack[:ply]
    if style == "history":  # everything from the start of the game
        cut = 0
    elif style == "fen":  # a bare FEN, no history
        cut = ply
    else:  # the last few moves on top of an intermediate FEN
        cut = max(0, ply - rng.randint(1, 6))
    start = game.root()
    for move in moves[:cut]:
        start.push(move)
    ref = {"start_fen": start.fen(), "moves": [move.uci() for move in moves[cut:]]}
    if cut == 0 and ref["start_fen"] == chess.STARTING_FEN and rng.random() < 0.5:
        del ref["start_fen"]  # the contract's default
    return ref


def position_refs(seed: int, games: int, max_plies: int = 90, per_game: int = 8) -> Iterator[dict]:
    """PositionRefs sampled from seeded random games, always including the final position."""
    rng = random.Random(seed)
    for index in range(games):
        game = playout(rng, PLAYOUT_STARTS[index % len(PLAYOUT_STARTS)], rng.randint(10, max_plies))
        total = len(game.move_stack)
        plies = set(rng.sample(range(total + 1), min(per_game, total + 1))) | {total}
        for ply in sorted(plies):
            yield _ref_at(game, ply, rng.choice(["history", "history", "fen", "tail"]), rng)


def edge_refs() -> Iterator[dict]:
    for fen in EDGE_FENS.values():
        yield {"start_fen": fen, "moves": []}


def board_of(ref: dict) -> chess.Board:
    board = chess.Board(ref.get("start_fen", chess.STARTING_FEN))
    for uci in ref.get("moves", []):
        board.push_uci(uci)
    return board


# ---------------------------------------------------------------- moves to try

_GARBAGE = ["", "e2", "e2e9", "z9z9", "a1a1", "0000", "--", "Zz9", "O-O-O-O", "e4e5e6", "Nf3!", " e2e4", "E2E4", "♘f3"]


def move_attempts(board: chess.Board, rng: random.Random) -> list[tuple[str, str]]:
    """(text, notation) pairs: legal moves in both notations, illegal ones and garbage."""
    attempts: list[tuple[str, str]] = []
    legal = sorted(board.legal_moves, key=chess.Move.uci)
    for move in rng.sample(legal, min(3, len(legal))):
        attempts.append((move.uci(), "uci"))
        attempts.append((board.san(move), "san"))
        attempts.append((board.san(move).rstrip("+#"), "san"))
    for _ in range(3):  # random square pairs: mostly illegal, sometimes pinned or blocked pieces
        a, b = rng.sample(range(64), 2)
        attempts.append((chess.Move(a, b).uci(), "uci"))
    for square in rng.sample(sorted(chess.SquareSet(board.occupied)), min(2, chess.popcount(board.occupied))):
        target = rng.choice(sorted(board.attacks(square)) or [square ^ 1])
        if target != square:
            attempts.append((chess.Move(square, target).uci(), "uci"))  # a geometric move, legal or not
    for text in rng.sample(_GARBAGE, 4):
        attempts.append((text, rng.choice(["uci", "san"])))
    attempts.append(("Nd4", "san"))
    attempts.append(("O-O", "san"))
    return attempts


# ---------------------------------------------------------------- claims to check

_COLORS = ["white", "black"]
_PIECE_TYPES = ["king", "queen", "rook", "bishop", "knight", "pawn"]


def claims_for(board: chess.Board, rng: random.Random, focus: list[int] = ()) -> list[dict]:
    """A varied batch of claims about `board`, true and false, for all 17 claim types.

    `focus` squares get `pinned` and `hanging` claims in addition to random squares.
    """
    name = chess.square_name
    occupied = sorted(chess.SquareSet(board.occupied))
    legal = sorted(board.legal_moves, key=chess.Move.uci)
    claims: list[dict] = []

    def add(kind: str, **fields) -> None:
        claims.append({"id": f"c{len(claims) + 1}", "type": kind, **fields})

    # moves
    random_move = chess.Move(*rng.sample(range(64), 2)).uci()
    add("legal_move", move=random_move)
    if legal:
        add("legal_move", move=rng.choice(legal).uci())
        line, walk = [], board.copy()
        for _ in range(rng.randint(1, 4)):
            replies = sorted(walk.legal_moves, key=chess.Move.uci)
            if not replies:
                break
            line.append(rng.choice(replies))
            walk.push(line[-1])
        add("legal_line", moves=[m.uci() for m in line])
        add("legal_line", moves=[m.uci() for m in line] + [random_move])
    for square in occupied:  # a piece's geometric move that may be illegal (pins, checks)
        targets = sorted(board.attacks(square))
        if targets and board.color_at(square) == board.turn and rng.random() < 0.15:
            add("legal_move", move=chess.Move(square, rng.choice(targets)).uci())

    # pieces and relations
    for square in rng.sample(occupied, min(2, len(occupied))):
        piece = board.piece_at(square)
        add("piece_on", square=name(square), piece_type=chess.piece_name(piece.piece_type),
            color=_COLORS[0] if piece.color else _COLORS[1])
        targets = sorted(board.attacks(square))
        if targets:
            add("attacks", **{"from": name(square), "to": name(rng.choice(targets))})
            add("defends", **{"from": name(square), "to": name(rng.choice(targets))})
    add("piece_on", square=name(rng.randrange(64)), piece_type=rng.choice(_PIECE_TYPES), color=rng.choice(_COLORS))
    add("attacks", **{"from": name(rng.randrange(64)), "to": name(rng.randrange(64))})
    add("defends", **{"from": name(rng.randrange(64)), "to": name(rng.randrange(64))})
    for square in sorted(set(focus) | set(rng.sample(range(64), 3))):
        add("pinned", square=name(square))
        add("pinned", square=name(square), absolute=rng.choice([True, False]))
        add("hanging", square=name(square))
    add("in_check", color="white")
    add("in_check", color="black")

    # material and structure
    balance = sum(v * (len(board.pieces(p, True)) - len(board.pieces(p, False)))
                  for p, v in ((1, 100), (2, 300), (3, 300), (4, 500), (5, 900)))
    add("material_balance", balance_cp=balance)
    add("material_balance", balance_cp=balance + rng.choice([-300, -100, 100, 500]))
    for file in rng.sample("abcdefgh", 3):
        add("open_file", file=file, open_for=rng.choice([None, "white", "black"]))
        add("doubled_pawns", color=rng.choice(_COLORS), file=file)
    add("bishop_pair", color="white")
    add("bishop_pair", color="black")
    pawns = sorted(board.pieces(chess.PAWN, chess.WHITE) | board.pieces(chess.PAWN, chess.BLACK))
    for square in rng.sample(pawns, min(3, len(pawns))) + [rng.randrange(64)]:
        add("isolated_pawn", square=name(square))
        add("passed_pawn", square=name(square))

    # engine-backed
    add("mate_in", moves=rng.randint(1, 5), winner=rng.choice(_COLORS))
    if legal:
        add("best_move", move=rng.choice(legal).uci())
        add("better_than", move=rng.choice(legal).uci(), than=rng.choice(legal).uci())
    return claims


def batches(claims: list[dict], size: int = 20) -> Iterator[list[dict]]:
    """The contract allows at most 20 claims per request."""
    for start in range(0, len(claims), size):
        yield claims[start:start + size]


# ---------------------------------------------------------------- PGNs

_COMMENTS = ["good move", "a mistake", "[%clk 0:03:00]", "threatens mate", "book", "?? loses a piece"]
_RESULTS = ["1-0", "0-1", "1/2-1/2", "*"]


def random_pgn(rng: random.Random, start_fen: str, max_plies: int = 60) -> str:
    """A PGN with random comments, NAGs and nested variations, optionally from a custom position."""
    board = chess.Board(start_fen)
    game = chess.pgn.Game()
    if start_fen != chess.STARTING_FEN:
        game.setup(board)
    game.headers["Event"] = f"Corpus {rng.randrange(1000)}"
    game.headers["White"] = "Student"
    game.headers["Black"] = "Opponent"
    game.headers["Result"] = rng.choice(_RESULTS)
    if rng.random() < 0.3:
        game.comment = "starting comment"

    def extend(node: chess.pgn.GameNode, plies: int, depth: int) -> None:
        for _ in range(plies):
            position = node.board()
            legal = sorted(position.legal_moves, key=chess.Move.uci)
            if not legal:
                return
            main = _pick_move(position, rng)
            if depth < 2 and len(legal) > 1 and rng.random() < 0.15:
                for alternative in rng.sample([m for m in legal if m != main], min(rng.randint(1, 2), len(legal) - 1)):
                    side = node.add_variation(alternative)
                    if rng.random() < 0.5:
                        side.comment = rng.choice(_COMMENTS)
                    extend(side, rng.randint(0, 5), depth + 1)
                # python-chess keeps the first added variation as the main line
                node.promote_to_main(node.add_variation(main))
                node = node.variation(0)
            else:
                node = node.add_variation(main)
            if rng.random() < 0.2:
                node.comment = rng.choice(_COMMENTS)
            if rng.random() < 0.15:
                node.nags.add(rng.choice([1, 2, 3, 4, 5, 6, 10, 14, 18]))

    extend(game, rng.randint(0, max_plies), 0)
    return str(game)


HAND_WRITTEN_PGNS = {
    "movetext only": "1. e4 e5 2. Nf3 Nc6 3. Bb5 a6",
    "headers and result": '[Event "Test"]\n[White "A"]\n[Black "B"]\n[Result "1/2-1/2"]\n\n1. d4 d5 2. c4 e6 1/2-1/2\n',
    "comments": "1. e4 {best by test} e5 ; a line comment\n2. Nf3 {develops} {and attacks e5} Nc6 *",
    "nags and symbols": "1. e4! e5?! 2. Nf3 $1 Nc6 $2 $14 3. Bc4!! Nd4?? *",
    "variations": "1. e4 e5 (1... c5 2. Nf3 (2. Nc3 Nc6) 2... d6) (1... e6 2. d4) 2. Nf3 Nc6 *",
    "variation on the first move": "1. e4 (1. d4 d5 2. c4) (1. c4) 1... e5 *",
    "custom start": '[SetUp "1"]\n[FEN "8/P7/8/8/8/8/8/k6K w - - 0 1"]\n\n1. a8=Q+ Kb2 2. Qb8+ *',
    "custom start, black to move": '[FEN "4k3/8/8/8/8/8/4p3/2K5 b - - 3 57"]\n[SetUp "1"]\n\n57... e1=N 58. Kd1 Nd3 *',
    "castling and en passant": "1. e4 a6 2. e5 d5 3. exd6 Nf6 4. Nf3 e6 5. Be2 Bxd6 6. O-O O-O *",
    "long castling with zeros": "1. d4 d5 2. Nc3 Nc6 3. Bf4 Bf5 4. Qd2 Qd7 5. 0-0-0 0-0-0 *",
    "mate": "1. f3 e5 2. g4 Qh4# 0-1",
    "unknown result header": '[Result "resigned"]\n\n1. e4 e5 *',
    "two games": '[Event "One"]\n\n1. e4 e5 *\n\n[Event "Two"]\n\n1. d4 d5 *\n',
    "no moves": '[Event "Empty"]\n[Result "*"]\n\n*\n',
    "illegal move": "1. e4 e5 2. Ke3 *",
    "ambiguous move": '[FEN "4k3/8/8/8/8/2N5/8/4K1N1 w - - 0 1"]\n\n1. Ne2 *',
    "words": "this is not a game",
    "whitespace": "   \n\t\n",
    "unbalanced variation": "1. e4 e5 (1... c5 2. Nf3",
    "bad FEN header": '[FEN "not a fen"]\n\n1. e4 *',
}
