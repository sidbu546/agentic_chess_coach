"""Dependency direction: api -> handlers -> {rules, engine}, never the other way.

The rules layer must stay importable and testable on its own: no web framework, no
engine. These checks read the source, so they also catch imports inside functions.
"""
from __future__ import annotations

import ast
import pathlib
import subprocess
import sys

import pytest

from tests.support import SERVICE_ROOT

PACKAGE = SERVICE_ROOT / "chess_service"
WEB_FRAMEWORKS = {"fastapi", "starlette", "uvicorn", "pydantic", "httpx"}
ENGINE_MODULES = {"chess.engine", "chess.syzygy", "chess.gaviota", "stockfish",
                  "chess_service.engine", "chess_service.probes", "chess_service.skills"}


def imports_of(path: pathlib.Path) -> set[str]:
    """Absolute dotted names of everything a source file imports."""
    package = ".".join(path.relative_to(SERVICE_ROOT).with_suffix("").parts[:-1])
    found: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                base = package.split(".")[: len(package.split(".")) - node.level + 1]
                module = ".".join(base + ([node.module] if node.module else []))
                found.add(module)
                found.update(f"{module}.{alias.name}" for alias in node.names)
            else:
                found.add(node.module)
                found.update(f"{node.module}.{alias.name}" for alias in node.names)
    return found


def uses(imported: set[str], forbidden: set[str]) -> set[str]:
    return {name for name in imported for prefix in forbidden if name == prefix or name.startswith(prefix + ".")}


def sources(layer: str) -> list[pathlib.Path]:
    files = sorted((PACKAGE / layer).glob("*.py"))
    assert files, f"no source files in {layer}"
    return files


def test_layers_exist_as_expected():
    assert {p.name for p in PACKAGE.iterdir() if p.is_dir() and not p.name.startswith("__")} == {
        "api", "handlers", "rules", "engine", "skills", "openings", "endgames", "game_analysis"}
    assert {p.stem for p in sources("skills")} >= {
        "policy", "anchor", "forcedness", "review_move", "threat_analysis",
        "tactical_mechanism", "shared_budget", "strategic_reasoning",
        "endgame_investigation",
    }
    assert {p.stem for p in sources("rules")} >= {
        "board", "status", "material", "relations", "structure",
        "moves", "pgn", "claims", "mobility", "relationship_diff",
    }
    assert {p.stem for p in sources("engine")} >= {"types", "window", "worker", "pool", "cache", "budgets"}


@pytest.mark.parametrize("path", sources("rules"), ids=lambda p: p.name)
def test_rules_import_no_web_framework_no_engine_and_no_upper_layer(path):
    imported = imports_of(path)
    assert not uses(imported, WEB_FRAMEWORKS), "the rules layer must not depend on a web framework"
    assert not uses(imported, ENGINE_MODULES), "the rules layer must not depend on an engine"
    assert not uses(imported, {"chess_service.api", "chess_service.handlers", "chess_service.errors",
                               "chess_service.config"}), "the rules layer must not reach upwards"


@pytest.mark.parametrize("path", sources("engine"), ids=lambda p: p.name)
def test_engine_imports_no_web_framework_and_not_rules_or_handlers(path):
    if path.name == "fake_uci.py":
        return
    imported = imports_of(path)
    assert not uses(imported, WEB_FRAMEWORKS)
    assert not uses(imported, {"chess_service.api", "chess_service.handlers", "chess_service.rules"})


@pytest.mark.parametrize("path", sources("handlers"), ids=lambda p: p.name)
def test_handlers_import_no_web_framework_and_not_the_api_layer(path):
    imported = imports_of(path)
    assert not uses(imported, WEB_FRAMEWORKS), "handlers are plain functions: dict in, dict out"
    assert not uses(imported, {"chess_service.api"})
    # Handlers may use chess_service.engine, but not talk UCI themselves.
    assert not uses(imported, {"chess.engine", "stockfish"})


def test_only_the_api_layer_imports_the_web_framework():
    for path in sorted(PACKAGE.rglob("*.py")):
        if "api" in path.relative_to(PACKAGE).parts or path.name == "__main__.py":
            continue
        assert not uses(imports_of(path), WEB_FRAMEWORKS), path


def test_importing_the_rules_layer_loads_no_web_framework_and_no_upper_layer():
    script = (
        "import sys\n"
        "import chess_service.rules.board, chess_service.rules.status, chess_service.rules.material\n"
        "import chess_service.rules.relations, chess_service.rules.structure, chess_service.rules.moves\n"
        "import chess_service.rules.pgn, chess_service.rules.claims\n"
        "bad = sorted(m for m in sys.modules if m.split('.')[0] in "
        "{'fastapi', 'starlette', 'uvicorn', 'pydantic', 'httpx', 'yaml', 'jsonschema'}"
        " or m.startswith(('chess_service.api', 'chess_service.handlers', 'chess_service.errors',"
        " 'chess_service.engine')))\n"
        "print(bad)\n"
    )
    run = subprocess.run([sys.executable, "-c", script], cwd=SERVICE_ROOT, capture_output=True, text=True,
                         env={"PYTHONPATH": str(SERVICE_ROOT), "PYTHONDONTWRITEBYTECODE": "1"}, check=True)
    assert run.stdout.strip() == "[]"


def test_the_service_does_not_import_the_reference_implementation():
    for path in sorted(PACKAGE.rglob("*.py")):
        assert "chessref" not in path.read_text(), path


def test_openings_layer_avoids_engine_stockfish_and_web():
    """Phase 7A/7B opening intelligence stays deterministic (no SF / web / LLM clients)."""
    forbidden = WEB_FRAMEWORKS | {
        "chess.engine",
        "stockfish",
        "chess_service.engine",
        "openai",
        "anthropic",
    }
    for path in sorted((PACKAGE / "openings").rglob("*.py")):
        assert not uses(imports_of(path), forbidden), path


def test_endgames_layer_avoids_web_framework_stockfish_pool_and_llm():
    """Phase 8A tablebase evidence: may use chess.syzygy / stdlib urllib; not FastAPI/SF pool/LLM."""
    forbidden = WEB_FRAMEWORKS | {
        "chess.engine",
        "stockfish",
        "chess_service.engine",
        "chess_service.api",
        "openai",
        "anthropic",
        "httpx",
    }
    for path in sorted((PACKAGE / "endgames").rglob("*.py")):
        assert not uses(imports_of(path), forbidden), path
