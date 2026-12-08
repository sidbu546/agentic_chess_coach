# Phase 8A — Endgame Evidence Foundation

**Branch:** `jitarth/phase8a-endgame-evidence-foundation`  
**Base:** `jitarth/phase7c-opening-coach-integration` @ `4eeac50`  
**Status:** Validated implementation checkpoint (Phase 8B not started)  
**Contract:** analysis-schema **v0.5.0** (additive)

---

## A. Existing capability audit

Reused without duplication:

- Deterministic Core: board history, status (mate/stalemate/insufficient/50/75/3/5-fold), material, structure, relations, mobility, claims.
- Stockfish pool/search (unchanged behavior; no second pool).
- ReviewMove / Threat / Tactics / Strategy skills (untouched production paths).
- Verification pipeline (`/v1/verify`) extended only with new claim types.
- Phase 7 packaging/routing patterns deferred to 8B/8C for endgame-context.

**New:** `chess_service/endgames/` evidence layer (providers, eligibility, cache, budgets, assemble, TB verify helpers) + `POST /v1/tablebase-probe`.

Architecture constraint preserved: `chess.syzygy` stays **out of** `rules/`; tablebase I/O lives in `endgames/`.

---

## B. Tablebase provider architecture

Interface: `TablebaseProvider.probe(board) → ProviderProbeResult`.

| Provider | Class | Enablement |
| --- | --- | --- |
| Local Syzygy | `LocalSyzygyProvider` | `CHESS_SYZYGY_PATH` directory |
| Remote Lichess | `RemoteLichessProvider` | `CHESS_TABLEBASE_REMOTE=1` |
| None | explicit statuses | default |

Preference: local exact WDL when configured and successful; else optional remote; else unavailable. No automatic downloads. No mandatory network.

Docs: `services/chess-engine/docs/tablebases.md`.

---

## C. Local configuration and storage

| Setup | Approx. size | Support |
| --- | --- | --- |
| None | 0 | Graceful `provider_unavailable` / `not_configured` |
| 3-man / partial 4–5 | varies | Probe succeeds only when required files (+ dependencies) exist |
| Full 3–5 man | ~939 MiB | Recommended offline default |
| 6 / 7 man local | ~149 GiB / ~17 TB | **Not required**; remote may cover ≤7 |

Files must not be committed to Git. Licensing: Syzygy table files freely redistributable; see Syzygy project notes. python-chess already depended on.

Optional Stockfish `SyzygyPath` documented; **not** silently enabled; explicit probe API remains separate from search.

---

## D. Remote provider semantics and reliability

- Endpoint: `https://tablebase.lichess.ovh/standard?fen=…` (spaces → `_`).
- Explicit enablement, `User-Agent`, timeout (`CHESS_TABLEBASE_REMOTE_TIMEOUT_S`, default 2.5s).
- HTTP 429 → `rate_limited` + short cooldown (no tight interactive retry loop).
- Schema validation; malformed → `schema_invalid`.
- Categories preserved; `maybe-*` / `syzygy-*` **not** mapped to unconditional ±2 WDL.
- Missing metrics remain `null` (not coerced to 0).
- Provider move lists reused for child evidence (avoids N remote child requests).

---

## E. Eligibility and coverage

Separated:

1. Geometric validity (Core board build).
2. Eligibility (piece limit, castling exclusion, EP flags).
3. Coverage (installed/remote success): `full` / `partial` / `missing_tables` / `not_configured` / …
4. Probe status: `ok`, `tables_missing`, `uncertain`, `terminal_no_probe`, etc.

A five-piece position with limit 5 can still be `tables_missing` if files/dependencies absent. Missing tables never become draws/losses/engine estimates.

Terminal game status checked first; TB does not override checkmate.

---

## F. WDL, DTZ and DTM semantics

Raw Syzygy-style WDL preserved: **+2 / +1 / 0 / −1 / −2**.

Normalized `outcome_class`: `win` / `cursed_win` / `draw` / `blessed_loss` / `loss` / `uncertain` / `unavailable`.

Claim licenses: `exact_fresh_counter` / `exact_with_50_caveat` / `uncertain_category` / `unavailable` / `terminal_game`.

- Perspective: provider = **side to move**.
- DTZ / precise_dtz / DTM exposed when present; DTZ labeled not-mate.
- Local: fresh-counter semantics flagged; `actual_clock_interpretation: unresolved` (no naive halfmove+DTZ arithmetic).
- Rounded DTZ uncertainty retained (`dtz_rounded`).

---

## G. Actual game-state and draw-rule handling

Uses existing `game_status` + `PositionRef` history:

- Automatic endings and claimable draws reported alongside TB.
- History availability notes that bare FEN cannot imply repetition.
- Castling ⇒ Syzygy ineligible.
- EP presence/legality recorded on eligibility.

---

## H. Outcome-preserving move evidence

Move records include: UCI/SAN, child raw metrics, root-player outcome class (WDL negated across ply), `relation_to_root` ∈ {preserves, worsens, improves, unavailable, …}, provenance.

Completeness: `all_legal` | `requested_subset` | `partial` | `none`.

`unique_winning_move` is boolean **only** when all legal moves are classified under compatible semantics; otherwise `null` (cannot license “only move”).

DTZ/DTM ranking is **not** treated as pedagogical best.

---

## I. Probe budgets and caching

- Per-request `ProbeBudget` (`CHESS_TABLEBASE_MAX_PROBES`, default 16).
- Child enumeration capped (`CHESS_TABLEBASE_MAX_CHILD_PROBES`).
- Bounded in-memory LRU cache; local keys omit halfmove/fullmove where Syzygy semantics allow; remote keys use **full FEN**.
- Verification reuses the same assemble/cache path (no fabricated evidence ids from the LLM).

---

## J. Verification integration

New claim types (service-layer probes, not rules, not Stockfish):

- `tablebase_wdl`
- `outcome_preserving_move`
- `outcome_worsening_move`
- `tablebase_unique_winning_move`

Unavailable tables → `unverifiable`. Does not prove strategic explanations.

---

## K. Worked examples (engineering diagnostics)

| Theme | Position / approach | Result in this environment |
| --- | --- | --- |
| 1. KQK | `8/8/8/8/8/4k3/8/4KQ2 w - - 0 1` | Eligible; **no local tables** → unavailable (mock remote can simulate win) |
| 2. KRK | analogous 3-man | Same without tables |
| 3. KPK | eval FEN `8/8/8/4k3/8/4K3/4P3/8 w - - 0 1` | Eligible; tables missing here |
| 4. Promotion transition | covered by child zeroing / terminal child paths in code | Unit-tested structure |
| 5. R+P vs R | 5-man eligible path | Needs installed/remote tables for exact WDL |
| 6. Multiple preserving moves | Remote mock with two loss-for-opponent moves | `unique_winning_move=false` |
| 7. Throwing away win | Remote mock draw child vs win root | `outcome_worsening_move` supported |
| 8. Fifty-move sensitivity | cursed/blessed + \|DTZ\|≥100 flags | License `exact_with_50_caveat` |
| 9. Cursed/blessed | WDL ±1 preserved in types/normalization | Unit-tested mapping |
| 10. Unavailable | default CI (no path, remote off) | `provider_unavailable` |

**No FINAL_TEST-derived learning records.** Exact WDL for real tables **not claimed** in CI without installed files or live remote.

---

## L. Actual provider availability and measurements

| Resource | This run |
| --- | --- |
| Local Syzygy files | **Not installed** in the agent environment |
| Remote Lichess | **Disabled** by default; exercised via deterministic mocks |
| Stockfish searches in TB path | **0** (enforced) |
| LLM calls | **0** |

Therefore: **no claimed real local/remote probe latency**. Mock/unit timings only (sub-ms eligibility; mocked remote parse). Do not treat as provider performance.

When tables are installed later, measure eligibility vs local probe vs remote RTT separately and record in a follow-up note.

---

## M. Regression results

Local validation on this checkpoint:

| Suite | Result |
| --- | --- |
| `services/chess-engine/tests` | **477 passed** |
| `packages/analysis-schema/tests/test_contract.py` | **72 passed**, 36 skipped |
| `services/coach/tests` | **116 passed** |

Disabled TB does not alter ReviewMove / opening / skills behavior.

---

## N. Remaining limitations

- No bundled table files; exact outcomes require operator-provided Syzygy or enabled remote.
- Clock-aware 50-move resolution intentionally unresolved (no false certainty).
- DTM only when provider returns it.
- Move uniqueness requires complete classification.
- Phase 8B recognizers/technique cards not implemented.
- ReviewMove production path not yet TB-aware (interfaces ready for 8C).

---

## O. Phase 8B integration readiness

8A provides:

- Stable probe response + move evidence for technique contrast.
- Verification hooks for outcome claims.
- Eligibility/coverage/failure vocabulary for endgame-context packaging.
- Budgets/cache suitable for coach prefetch.

8B should add recognizers + technique cards consuming this evidence without inventing WDL.

---

## P. Changed files, branch and commit

**Branch:** `jitarth/phase8a-endgame-evidence-foundation`

Primary paths:

- `services/chess-engine/chess_service/endgames/**`
- `services/chess-engine/chess_service/handlers/{tablebase_probe,verify}.py`
- `services/chess-engine/chess_service/api/app.py`
- `services/chess-engine/docs/tablebases.md`
- `packages/analysis-schema/openapi.yaml` (0.5.0), example `35-tablebase-probe-kqvk.json`, mock, README
- Tests under `services/chess-engine/tests/endgames/`, contract fixture updates
- This report

**Commit:** `b4f016272878d61eea32fa5e406f74329bff8076`
