"""Deterministic chess rules layer.

Everything here is computed from the board alone with python-chess: exact state,
legal moves, and relations between pieces. It knows nothing about HTTP, the wire
contract, or a chess engine, and it never predicts what a move leads to.

Results are python-chess objects or small frozen dataclasses. Turning them into
contract JSON is the handlers' job.
"""
