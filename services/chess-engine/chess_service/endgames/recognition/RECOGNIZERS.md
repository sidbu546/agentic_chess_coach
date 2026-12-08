# Endgame recognizers (Phase 8B)

Recognition is geometric/material only. **It does not establish theoretical outcomes.**

| Recognizer | Mechanical meaning | Applicability | Limitations / does not establish |
| --- | --- | --- | --- |
| `material_signature` | Piece-type codes and relative attacker/defender key | Any legal board | Not an evaluation; equal material → no attacker |
| `assign_roles` | Side with more nominal material = attacker | Uses signature units | Heuristic when material “equal” |
| `opposition_geometry` | Direct/distant opposition geometry | Two kings present | Not a win/draw claim; tempi/key squares decide |
| `square_rule` | Geometric square of a passed pawn | Single passed pawn focus | Other pieces invalidate; approximate double-step |
| `key_squares_kp` | Simplified textbook key squares for K+P vs K | Non-rook-pawn KPK-class | Not corresponding-squares theory; rook pawns differ |
| `passed_pawns` / `connected_passed_pawns` | No enemy pawns ahead on file/adjacent | Pawn endings | Not conversion proof |
| `rook_cuts_king` | Rook vs king rank/file cutoff candidate | Rook present | Not permanent restriction; checks matter |
| `defending_king_edge_metrics` | Edge/corner location | Any king | Mobility reduction ≠ permanent confinement |
| `wrong_bishop_rook_pawn_geometry` | Bishop color vs rook-pawn promo square | KBP vs K with rook pawn | Draw only if corner holdable |
| Patterns (`lucena`, `philidor`, mates, …) | Named pattern tiers | See `patterns.py` | Named pattern ≠ tablebase WDL; material alone ≠ Lucena/Philidor |

Match tiers: `exact_canonical` → `verified_pattern` → `related_geometry` → `suspected_applicability` → `no_match`.
