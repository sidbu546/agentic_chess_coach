# Optional endgame tablebases (Phase 8A)

Exact endgame evidence is **optional**. The coach and chess service work with zero tables installed.

## Providers

| Provider | Enable | Notes |
| --- | --- | --- |
| Local Syzygy | `CHESS_SYZYGY_PATH=/path/to/syzygy` | Via `python-chess` (`chess.syzygy`). Prefer **3–5 man** (~1 GB). |
| Remote Lichess | `CHESS_TABLEBASE_REMOTE=1` | `https://tablebase.lichess.ovh/standard`. Rate-limited; polite `User-Agent`. |

Local is preferred when configured and the metric is available. Remote is used only when explicitly enabled (and typically when local cannot answer).

## Progressive local install

1. No directory → probes return `provider_unavailable` / `not_configured`.
2. 3-man only → KQK / KRK / etc. when files present.
3. Selected 4–5 man material → only those files probe successfully; others → `tables_missing`.
4. Full 3–5 man (~939 MiB) → recommended offline default.
5. **Do not** require 6-man (~149 GiB) or 7-man (~17 TB) locally.

Sources (examples): [tablebase.sesse.net](http://tablebase.sesse.net/) Syzygy trees. Generated table files may be freely redistributed; see Syzygy project terms. **Do not commit table files to Git.**

## Important semantics

- WDL is five-valued: +2/+1/0/−1/−2 (cursed win / blessed loss preserved).
- **DTZ ≠ distance to mate.** DTM only when a provider returns it (Lichess typically ≤6).
- Local Syzygy WDL uses **fresh halfmove-counter** conventions; we do **not** invent exact current-clock outcomes from rounded DTZ.
- Castling rights ⇒ Syzygy-ineligible.
- Missing dependent capture/promotion tables ⇒ `tables_missing`, never a silent draw.

## Stockfish

Optional: point Stockfish `SyzygyPath` at the same directory for search. Explicit `/v1/tablebase-probe` remains the coaching evidence API and is independent of opaque engine search.

## Environment

| Variable | Default | Meaning |
| --- | --- | --- |
| `CHESS_SYZYGY_PATH` | unset | Local table directory |
| `CHESS_SYZYGY_PIECE_LIMIT` | `5` | Local probe piece-count cap |
| `CHESS_TABLEBASE_REMOTE` | `0` | Enable Lichess |
| `CHESS_TABLEBASE_REMOTE_TIMEOUT_S` | `2.5` | HTTP timeout |
| `CHESS_TABLEBASE_MAX_PROBES` | `16` | Per-request probe budget |
| `CHESS_TABLEBASE_MAX_CHILD_PROBES` | `8` | Cap when enumerating children locally |
| `CHESS_TABLEBASE_CACHE_SIZE` | `512` | In-memory raw evidence entries |
