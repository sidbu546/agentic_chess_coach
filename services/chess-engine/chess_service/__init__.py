"""Think64 chess truth service.

Layering (imports only ever point downwards):

    api       HTTP: routing, request validation, error mapping, CORS
    handlers  one function per endpoint; contract (v0.2) request/response shapes
    rules     deterministic chess state and relations, built on python-chess
    engine    Stockfish process, size-one queue, cache (never imported by rules)
"""

# The contract version this service implements. A test checks it against
# packages/analysis-schema/openapi.yaml so a contract bump cannot go unnoticed.
SCHEMA_VERSION = "0.2.0"
