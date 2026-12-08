"""Initial endgame technique library (Phase 8B).

Prioritize reusable concepts over record count. Tier-1 entries get deterministic
progress predicates where valuable; Tier-2/3 may be conceptual only.
"""
from __future__ import annotations

from .schema import EndgameTechnique, SubgoalSpec

_P = dict  # provenance helper alias clarity


def _prov(ptype: str, **extra):
    return {"type": ptype, **extra}


TECHNIQUES: list[EndgameTechnique] = [
    # ---- Tier 1 elementary mates ----
    EndgameTechnique(
        id="kq_mate",
        title="King and Queen Mate",
        summary="Drive the defending king to the edge/corner, coordinate king support, deliver mate.",
        category="elementary_mate",
        applicability_band="current_board",
        conceptual_explanation=(
            "With king and queen versus lone king, the winning plan is to restrict the defending "
            "king with the queen (often cutting ranks/files), bring the attacking king up to "
            "support, and mate on the edge. Avoid stalemate when the defender has no legal moves "
            "but is not in check."
        ),
        overall_objective="Checkmate the lone king with king and queen.",
        material_constraints=["KQvK"],
        required_pattern_ids=["kq_mate"],
        subgoals=[
            SubgoalSpec("restrict_king", "Restrict defending king", "Cut ranks/files to shrink the box.", "kq_restrict"),
            SubgoalSpec("coordinate_king", "Coordinate attacking king", "Bring king close enough to support mate.", "kq_king_near"),
            SubgoalSpec("avoid_stalemate", "Maintain rook-safe / avoid stalemate", "Keep the defender legal moves or in check.", "kq_not_stalemate_risk"),
            SubgoalSpec("edge_confinement", "Establish edge confinement", "Defender on edge or corner.", "kq_on_edge"),
            SubgoalSpec("deliver_mate", "Execute mate", "Mating configuration available or delivered.", "kq_mate_ready"),
        ],
        candidate_maneuver_classes=["queen_cutoff_moves", "king_approach", "mating_checks"],
        progress_indicators=["defender_edge", "queen_cutoff", "king_proximity"],
        defensive_resources=["stalemate_traps", "centralize_while_possible"],
        common_mistakes=["stalemate_with_queen_too_close", "queen_checks_without_king"],
        illustrative_position_ids=["pos_kqk_basic", "pos_kqk_edge"],
        trajectory_ids=["traj_kqk_restrict"],
        question_tags=["queen mate", "KQK", "king and queen"],
        has_deterministic_progress=True,
        tier=1,
        provenance=_prov("established_conceptual", notes="Standard elementary mating technique."),
        validation_status="ESTABLISHED_CONCEPTUAL",
    ),
    EndgameTechnique(
        id="kr_mate",
        title="King and Rook Mate",
        summary="Cut off the king with the rook, advance the cutoff, support with the king, mate on the edge.",
        category="elementary_mate",
        applicability_band="current_board",
        conceptual_explanation=(
            "King and rook versus king wins by progressively cutting the defending king from ranks "
            "or files, using the attacking king to oppose and shrink the available area, then "
            "mating on the edge. The rook must stay safe from the defending king."
        ),
        overall_objective="Checkmate with king and rook.",
        material_constraints=["KRvK"],
        required_pattern_ids=["kr_mate"],
        subgoals=[
            SubgoalSpec("rook_cutoff", "Restrict defending king", "Rook cuts a rank/file fencing the king.", "kr_rook_cutoff"),
            SubgoalSpec("king_opposition", "Coordinate attacking king", "King approaches / uses opposition-like geometry.", "kr_king_near"),
            SubgoalSpec("rook_safety", "Maintain rook safety", "Rook not adjacent unprotected to defending king.", "kr_rook_safe"),
            SubgoalSpec("reduce_space", "Reduce available space", "Defender confined toward edge.", "kr_on_edge"),
            SubgoalSpec("mate_config", "Establish mating configuration", "Mate pattern ready or delivered.", "kr_mate_ready"),
        ],
        candidate_maneuver_classes=["rook_cutoff_moves", "king_approach", "waiting_rook_moves"],
        defensive_resources=["attack_unprotected_rook", "stay_central"],
        common_mistakes=["rook_too_close_unprotected", "no_king_participation"],
        illustrative_position_ids=["pos_krk_open", "pos_krk_partial"],
        trajectory_ids=["traj_krk_cutoff"],
        question_tags=["rook mate", "KRK", "king and rook"],
        has_deterministic_progress=True,
        tier=1,
        provenance=_prov("established_conceptual"),
        validation_status="ESTABLISHED_CONCEPTUAL",
    ),
    EndgameTechnique(
        id="kbb_mate",
        title="Two-Bishop Mate",
        summary="Coordinate two bishops and king to drive the defender to a corner and mate.",
        category="elementary_mate",
        applicability_band="current_board",
        conceptual_explanation=(
            "Two bishops and king versus king win by controlling adjacent diagonals, driving the "
            "king to a corner, and delivering mate with king support. Progress predicates in 8B "
            "are limited; treat as conceptual with optional investigation."
        ),
        overall_objective="Mate with two bishops.",
        material_constraints=["KBBvK"],
        required_pattern_ids=["kbb_mate"],
        subgoals=[
            SubgoalSpec("coordinate_bishops", "Coordinate bishops", "Bishops control complementary diagonals."),
            SubgoalSpec("drive_corner", "Drive to corner", "Force defending king toward a corner."),
            SubgoalSpec("king_support", "King support", "Attacking king assists confinement."),
            SubgoalSpec("deliver_mate", "Execute mate", "Deliver corner mate."),
        ],
        defensive_resources=["stay_central", "seek_opposite_corner_delay"],
        needs_live_investigation=True,
        question_tags=["two bishops", "KBBK"],
        tier=1,
        provenance=_prov("established_conceptual"),
    ),
    EndgameTechnique(
        id="kbn_mate",
        title="Bishop and Knight Mate",
        summary="Drive the king to a corner of the bishop's color and mate — long technique.",
        category="elementary_mate",
        applicability_band="current_board",
        conceptual_explanation=(
            "Bishop and knight versus king is generally winning but lengthy. The defender is "
            "driven to a corner controlled by the bishop. Phase 8B provides conceptual framing; "
            "detailed progress predicates are deferred."
        ),
        overall_objective="Mate with bishop and knight.",
        material_constraints=["KBNvK"],
        required_pattern_ids=["kbn_mate"],
        subgoals=[
            SubgoalSpec("correct_corner", "Target correct corner", "Drive toward bishop-color corner."),
            SubgoalSpec("coordinate", "Coordinate pieces", "King, bishop, knight work together."),
            SubgoalSpec("deliver_mate", "Execute mate", "Deliver mate."),
        ],
        needs_live_investigation=True,
        question_tags=["bishop and knight", "KBNK"],
        tier=1,
        provenance=_prov("established_conceptual"),
        validation_status="ESTABLISHED_CONCEPTUAL",
    ),
    # ---- Pawn endings ----
    EndgameTechnique(
        id="opposition",
        title="Opposition",
        summary="Use direct or distant opposition to outflank or prevent king penetration.",
        category="pawn_ending",
        applicability_band="general_explanation",
        conceptual_explanation=(
            "Opposition is a king geometry where kings face each other with one square between "
            "(direct) or at even distance on a line (distant). The side not to move often holds "
            "useful opposition. It is a tool for key-square fights — not an automatic win."
        ),
        overall_objective="Use opposition to gain or deny king access.",
        material_constraints=["KPvK"],
        required_pattern_ids=["opposition"],
        required_pattern_min_tier="verified_pattern",
        subgoals=[
            SubgoalSpec("assess_opposition", "Assess opposition", "Determine if opposition geometry exists.", "opp_geometry"),
            SubgoalSpec("key_square_link", "Link to key squares", "See whether opposition helps seize key squares.", "opp_key_link"),
            SubgoalSpec("outflank", "Outflanking opportunities", "Identify lateral penetration paths.", "opp_outflank_candidate"),
            SubgoalSpec("preserve_tempi", "Preserve useful tempi", "Avoid wasting pawn tempi prematurely."),
        ],
        defensive_resources=["take_opposition_when_stm_helps", "shoulder_off"],
        common_mistakes=["assuming_opposition_always_wins", "ignoring_key_squares"],
        illustrative_position_ids=["pos_opp_direct", "pos_opp_insufficient"],
        question_tags=["opposition", "king opposition"],
        has_deterministic_progress=True,
        tier=1,
        provenance=_prov("established_conceptual"),
    ),
    EndgameTechnique(
        id="key_squares",
        title="Key Squares",
        summary="Occupy critical squares in front of a pawn so the pawn can be escorted to promotion.",
        category="pawn_ending",
        applicability_band="current_board",
        conceptual_explanation=(
            "In king and pawn versus king (non-rook-pawn), certain key squares in front of the "
            "pawn, if occupied by the attacking king, typically force promotion against best "
            "defense. Exact sets depend on pawn rank; rook pawns differ. Recognition uses a "
            "simplified textbook set — not corresponding-squares theory."
        ),
        overall_objective="Occupy or contest key squares to escort the pawn.",
        material_constraints=["KPvK"],
        required_pattern_ids=["key_squares"],
        subgoals=[
            SubgoalSpec("identify_keys", "Identify key squares", "Compute relevant key-square set.", "ks_identified"),
            SubgoalSpec("access", "Assess access", "Can attacking king reach a key square?", "ks_access"),
            SubgoalSpec("occupy", "Occupy key square", "Attacking king on a key square.", "ks_occupied"),
            SubgoalSpec("escort", "Escort and promote", "Advance pawn safely after key control.", "ks_escort"),
        ],
        defensive_resources=["bar_key_squares", "opposition_to_deny_entry"],
        common_mistakes=["rook_pawn_wrong_key_table", "confusing_proximity_with_key_control"],
        illustrative_position_ids=["pos_key_access", "pos_opp_insufficient"],
        question_tags=["key squares", "critical squares"],
        has_deterministic_progress=True,
        tier=1,
        provenance=_prov("established_conceptual", notes="Simplified key-square tables."),
    ),
    EndgameTechnique(
        id="outflanking",
        title="Outflanking",
        summary="Move the king around the opponent's king to seize key squares or promote.",
        category="pawn_ending",
        applicability_band="general_explanation",
        conceptual_explanation=(
            "Outflanking is the lateral maneuver that converts opposition into penetration. "
            "When direct advance is blocked, the king circles to a neighboring file to enter "
            "key squares."
        ),
        overall_objective="Penetrate via lateral king routes.",
        material_constraints=["KPvK"],
        subgoals=[
            SubgoalSpec("identify_route", "Identify outflanking route", "Find lateral path around opposing king."),
            SubgoalSpec("execute", "Execute outflank", "Reach a key or invasion square."),
        ],
        question_tags=["outflanking", "outflank"],
        tier=1,
        provenance=_prov("established_conceptual"),
    ),
    EndgameTechnique(
        id="square_rule",
        title="Square Rule",
        summary="Geometric test whether a king can catch a passed pawn racing to promote.",
        category="pawn_ending",
        applicability_band="general_explanation",
        conceptual_explanation=(
            "The square of the pawn is a geometric region; if the defending king is outside it "
            "(with appropriate side-to-move), the pawn may promote unassisted. Other pieces "
            "invalidate the pure rule."
        ),
        overall_objective="Judge bare pawn races geometrically.",
        required_pattern_ids=["square_rule"],
        subgoals=[
            SubgoalSpec("draw_square", "Assess square", "Determine if king is inside/outside.", "sq_outside"),
            SubgoalSpec("race", "Evaluate race", "Account for STM and interpositions."),
        ],
        defensive_resources=["enter_the_square", "interpose_or_capture"],
        question_tags=["square rule", "rule of the square"],
        has_deterministic_progress=True,
        tier=1,
        provenance=_prov("established_conceptual"),
    ),
    EndgameTechnique(
        id="reserve_tempi",
        title="Reserve Tempi",
        summary="Preserve pawn moves that can lose a move to gain opposition or key-square access.",
        category="pawn_ending",
        applicability_band="general_explanation",
        conceptual_explanation=(
            "Spare pawn tempi are waiting moves that can transfer the move to the opponent at a "
            "critical moment. Advancing pawns carelessly can forfeit the reserve."
        ),
        overall_objective="Keep useful waiting moves for the king fight.",
        question_tags=["tempi", "reserve tempi", "waiting moves"],
        tier=1,
        provenance=_prov("established_conceptual"),
    ),
    EndgameTechnique(
        id="pawn_races",
        title="Pawn Races and Breakthroughs",
        summary="Compare promotion races and sacrificial breakthrough motifs.",
        category="pawn_ending",
        applicability_band="general_explanation",
        conceptual_explanation=(
            "In mutual passed-pawn races, count tempi to promotion and check for checking "
            "promotions, captures, and breakthrough sacrifices that create an unstoppable passer."
        ),
        overall_objective="Win (or hold) promotion races and breakthroughs.",
        candidate_maneuver_classes=["pawn_advance", "breakthrough_sacrifice"],
        defensive_resources=["enter_square", "stop_with_check", "blockade"],
        needs_live_investigation=True,
        question_tags=["pawn race", "breakthrough"],
        illustrative_position_ids=["pos_pawn_race", "pos_breakthrough"],
        tier=1,
        provenance=_prov("established_conceptual"),
    ),
    # ---- Rook endings ----
    EndgameTechnique(
        id="lucena",
        title="Lucena Position",
        summary="Build a bridge so the king can escape checks and the pawn can promote.",
        category="rook_ending",
        applicability_band="current_board",
        conceptual_explanation=(
            "The Lucena position is a winning rook-and-pawn vs rook technique when the pawn is "
            "near promotion, the attacking king shelters near the pawn, and the defending king "
            "is cut off. The key idea is bridging: the rook interposes against checks so the "
            "king can leave the pawn's file and the pawn can promote. Material KRPvKR alone "
            "is not Lucena."
        ),
        overall_objective="Promote the pawn via bridge-building.",
        material_constraints=["KRPvKR"],
        required_pattern_ids=["lucena"],
        required_pattern_min_tier="verified_pattern",
        subgoals=[
            SubgoalSpec("confirm_applicable", "Confirm Lucena relationships", "Pawn near promo; kings/rooks placed suitably.", "luc_applicable"),
            SubgoalSpec("restrict_king", "Restrict defending king", "Keep defending king cut off.", "luc_cutoff"),
            SubgoalSpec("shelter", "Establish shelter from checks", "King/rook geometry for bridging.", "luc_shelter"),
            SubgoalSpec("coordinate", "Coordinate king, rook, pawn", "Prepare bridge maneuver.", "luc_coordinate"),
            SubgoalSpec("advance", "Advance toward safe promotion", "Push or clear path to promote.", "luc_advance"),
        ],
        candidate_maneuver_classes=["bridge_rook_moves", "king_emergence", "pawn_advance"],
        defensive_resources=["distant_checks", "side_checks", "rear_checks", "attack_bridging_rook"],
        common_mistakes=["calling_any_krp_lucena", "leaving_cutoff"],
        illustrative_position_ids=["pos_lucena_canonical", "pos_lucena_like_fail"],
        trajectory_ids=["traj_lucena_bridge"],
        question_tags=["lucena", "bridge"],
        has_deterministic_progress=True,
        needs_live_investigation=True,
        tier=1,
        provenance=_prov(
            "established_conceptual",
            notes="Canonical technique; exact FENs validated for legality; outcomes via TB when available.",
        ),
    ),
    EndgameTechnique(
        id="philidor",
        title="Philidor Defense",
        summary="Hold the third rank with the rook until the pawn advances, then check from behind.",
        category="rook_ending",
        applicability_band="current_board",
        conceptual_explanation=(
            "Philidor's defense draws many rook endings with a pawn: the defending rook holds "
            "the third rank (relative), preventing the attacking king from crossing, and when "
            "the pawn reaches the sixth, the rook switches to checking from behind. "
            "Preconditions matter — not every KRPvKR is Philidor."
        ),
        overall_objective="Hold a draw with correct third-rank defense.",
        material_constraints=["KRPvKR"],
        required_pattern_ids=["philidor"],
        required_pattern_min_tier="verified_pattern",
        subgoals=[
            SubgoalSpec("third_rank", "Establish defensive rank", "Rook on relative third rank.", "phi_third"),
            SubgoalSpec("bar_king", "Prevent attacking king advancement", "King cannot cross the rank easily.", "phi_bar"),
            SubgoalSpec("maintain", "Maintain arrangement", "Keep the setup until pawn advances.", "phi_maintain"),
            SubgoalSpec("transition", "Recognize pawn advance change", "When pawn hits 6th, switch plan.", "phi_transition"),
            SubgoalSpec("checks", "Use checking resources", "Check from behind after transition.", "phi_checks"),
        ],
        candidate_maneuver_classes=["maintain_third_rank", "rear_checks"],
        defensive_resources=["third_rank_hold", "rear_checks", "active_rook_harassment"],
        common_mistakes=["passive_second_rank_too_early", "leaving_third_prematurely"],
        illustrative_position_ids=["pos_philidor_canonical", "pos_philidor_fail"],
        question_tags=["philidor", "third rank"],
        has_deterministic_progress=True,
        tier=1,
        provenance=_prov("established_conceptual"),
    ),
    EndgameTechnique(
        id="wrong_bishop_rook_pawn",
        title="Wrong-Colored Bishop and Rook Pawn",
        summary="Draw if the bishop does not control the rook-pawn's promotion square and the king reaches the corner.",
        category="minor_piece_ending",
        applicability_band="current_board",
        conceptual_explanation=(
            "With bishop and rook pawn versus king, if the bishop does not control the promotion "
            "square's color, the defender draws by reaching and holding that corner — the bishop "
            "cannot force the king out. If the defending king is cut off from the corner, the "
            "attacker may still win."
        ),
        overall_objective="Recognize the drawing motif or the exception when the corner is unreachable.",
        material_constraints=["KBPvK"],
        required_pattern_ids=["wrong_bishop_rook_pawn"],
        subgoals=[
            SubgoalSpec("color_check", "Bishop vs promo color", "Does bishop control promo square color?", "wb_color"),
            SubgoalSpec("corner_access", "Defender corner access", "Can defending king reach/hold corner?", "wb_corner"),
            SubgoalSpec("attacker_bar", "Attacker tries to bar corner", "Cut off king from corner."),
        ],
        defensive_resources=["run_to_promo_corner", "hold_corner_stalemate_themes"],
        common_mistakes=["assuming_always_draw", "ignoring_king_cut_off"],
        illustrative_position_ids=["pos_wrong_bishop_hold", "pos_wrong_bishop_cutoff"],
        question_tags=["wrong bishop", "rook pawn bishop"],
        has_deterministic_progress=True,
        tier=1,
        provenance=_prov("established_conceptual"),
    ),
    EndgameTechnique(
        id="rook_cutoff",
        title="Rook Activity and Cutting Off Kings",
        summary="Use the rook to cut the enemy king from ranks/files and support passed pawns.",
        category="rook_ending",
        applicability_band="general_explanation",
        conceptual_explanation=(
            "An active rook cutting the enemy king vertically or horizontally is a major "
            "practical weapon: it restricts counterplay and supports pawn advances. "
            "Geometric cutoff candidates are not permanent without tactics considered."
        ),
        overall_objective="Restrict the enemy king with rook cutoffs.",
        candidate_maneuver_classes=["rook_cutoff_moves"],
        defensive_resources=["challenge_rook", "cross_behind", "checks"],
        question_tags=["cutoff", "cutting off", "rook activity"],
        tier=1,
        provenance=_prov("established_conceptual"),
    ),
    # ---- Tier 2 ----
    EndgameTechnique(
        id="vancura",
        title="Vancura",
        summary="Defensive lateral rook checks vs a rook pawn to hold a draw.",
        category="rook_ending",
        applicability_band="related_investigation",
        conceptual_explanation=(
            "Vancura is a drawing method against a rook pawn where the defending rook checks "
            "from the side and keeps the attacking king from sheltering. Requires precise "
            "geometry; treat as investigation-oriented in 8B."
        ),
        overall_objective="Hold with lateral checks vs rook pawn.",
        material_constraints=["KRPvKR"],
        needs_live_investigation=True,
        question_tags=["vancura"],
        tier=2,
        provenance=_prov("established_conceptual"),
    ),
    EndgameTechnique(
        id="triangulation",
        title="Triangulation",
        summary="Lose a tempo with the king to put the opponent in zugzwang.",
        category="pawn_ending",
        applicability_band="general_explanation",
        conceptual_explanation=(
            "Triangulation is a three-move king path that returns to the same square with the "
            "opponent to move — a tempo-losing maneuver for zugzwang. Claims should remain "
            "limited without concrete analysis."
        ),
        overall_objective="Transfer the move via triangulation.",
        needs_live_investigation=True,
        question_tags=["triangulation", "zugzwang"],
        tier=2,
        provenance=_prov("established_conceptual"),
    ),
    EndgameTechnique(
        id="corresponding_squares",
        title="Corresponding Squares",
        summary="Mapped king squares in pawn endings — limited claims only.",
        category="pawn_ending",
        applicability_band="related_investigation",
        conceptual_explanation=(
            "Corresponding squares generalize opposition. Phase 8B only acknowledges the concept; "
            "no attempt to compute full correspondence maps."
        ),
        overall_objective="Understand that opposition is a special case of correspondence.",
        needs_live_investigation=True,
        question_tags=["corresponding squares"],
        tier=2,
        provenance=_prov("established_conceptual", notes="Limited claims — no full table computation."),
    ),
    EndgameTechnique(
        id="connected_passers",
        title="Connected Passed Pawns",
        summary="Connected passers support each other and often outweigh a piece.",
        category="pawn_ending",
        applicability_band="general_explanation",
        conceptual_explanation=(
            "Connected passed pawns protect mutual advance squares and can be extremely strong. "
            "Recognition of connectivity is geometric; conversion still needs calculation."
        ),
        overall_objective="Advance or restrain connected passers.",
        question_tags=["connected passed", "connected pawns"],
        tier=2,
        provenance=_prov("established_conceptual"),
    ),
    EndgameTechnique(
        id="outside_passer",
        title="Outside Passed Pawn",
        summary="A distant passer deflects the defending king.",
        category="pawn_ending",
        applicability_band="general_explanation",
        conceptual_explanation=(
            "An outside passed pawn can decoy the defending king, allowing invasion on the other wing."
        ),
        overall_objective="Use or stop an outside passer decoy.",
        question_tags=["outside passed pawn"],
        tier=2,
        provenance=_prov("established_conceptual"),
    ),
    EndgameTechnique(
        id="opposite_bishops",
        title="Opposite-Colored Bishops",
        summary="Drawing tendencies and blockade themes with bishops on opposite colors.",
        category="minor_piece_ending",
        applicability_band="general_explanation",
        conceptual_explanation=(
            "Opposite-colored bishop endings often favor defense via blockades on the bishop's "
            "color; extra pawns may still win. Highly context-dependent."
        ),
        overall_objective="Evaluate blockade vs conversion chances.",
        needs_live_investigation=True,
        question_tags=["opposite bishops", "opposite-colored"],
        tier=2,
        provenance=_prov("established_conceptual"),
    ),
    EndgameTechnique(
        id="knight_blockade",
        title="Knight Blockades",
        summary="Blockade passed pawns with a knight on a firm square.",
        category="minor_piece_ending",
        applicability_band="general_explanation",
        conceptual_explanation="Knights are classic blockaders of passed pawns when securely posted.",
        overall_objective="Establish or break a knight blockade.",
        question_tags=["blockade", "knight blockade"],
        tier=2,
        provenance=_prov("established_conceptual"),
    ),
    EndgameTechnique(
        id="queen_perpetual",
        title="Queen Perpetual-Check Mechanisms",
        summary="Defensive perpetual checks with a queen against superior material.",
        category="queen_ending",
        applicability_band="related_investigation",
        conceptual_explanation=(
            "Queens often save inferior endings by perpetual check. Geometric checking distance "
            "is not proof of a perpetual — needs investigation."
        ),
        overall_objective="Seek or avoid perpetual check.",
        needs_live_investigation=True,
        defensive_resources=["perpetual_check", "checks_from_distance"],
        question_tags=["perpetual", "queen checks"],
        tier=2,
        provenance=_prov("established_conceptual"),
    ),
    EndgameTechnique(
        id="piece_activity",
        title="Piece Activity and Coordination",
        summary="Active pieces and coordination often outweigh raw material in endings.",
        category="general_principle",
        applicability_band="general_explanation",
        conceptual_explanation=(
            "In endings, activity (especially of rooks and kings) and coordination frequently "
            "decide practical results."
        ),
        overall_objective="Maximize useful activity.",
        question_tags=["activity", "coordination"],
        tier=2,
        provenance=_prov("established_conceptual"),
    ),
    EndgameTechnique(
        id="simplification",
        title="Favorable Exchanges and Simplification",
        summary="Trade into known winning or drawing endings; avoid bad liquidations.",
        category="general_principle",
        applicability_band="general_explanation",
        conceptual_explanation=(
            "Simplifying into a theoretically favorable ending is a core practical skill. "
            "Liquidation decisions often need engine/tablebase support (Phase 8C)."
        ),
        overall_objective="Choose beneficial exchanges.",
        needs_live_investigation=True,
        question_tags=["simplify", "exchange", "liquidation"],
        tier=2,
        provenance=_prov("established_conceptual"),
    ),
    EndgameTechnique(
        id="active_defense",
        title="Active Defense",
        summary="Counterplay and piece activity as defensive resources.",
        category="general_principle",
        applicability_band="general_explanation",
        conceptual_explanation=(
            "Passive defense often fails; active counterplay (checks, attacks on supporting "
            "pieces, pawn breaks) is essential."
        ),
        overall_objective="Defend actively when passive setups fail.",
        defensive_resources=["checks", "counterattack", "pawn_breaks"],
        question_tags=["active defense", "counterplay"],
        tier=2,
        provenance=_prov("established_conceptual"),
    ),
    # ---- Tier 3 hypothesis-oriented ----
    EndgameTechnique(
        id="fortresses",
        title="Complex Fortresses",
        summary="Hypothesis-oriented: durable defensive setups that resist material advantage.",
        category="mixed",
        applicability_band="related_investigation",
        conceptual_explanation=(
            "Fortresses are durable defensive configurations. Detection is hard; Phase 8B only "
            "names the concept for future investigation."
        ),
        overall_objective="Recognize potential fortress themes for investigation.",
        needs_live_investigation=True,
        question_tags=["fortress"],
        tier=3,
        provenance=_prov("llm_assisted_draft", notes="Hypothesis-oriented; not a detector."),
        validation_status="HYPOTHESIS",
    ),
    EndgameTechnique(
        id="multi_piece_conversion",
        title="Multi-Piece Conversion",
        summary="Converting complex multi-piece advantages — investigation required.",
        category="mixed",
        applicability_band="related_investigation",
        conceptual_explanation="Complex conversions need calculation, not a single named technique.",
        overall_objective="Plan conversion with selective engine/TB help later.",
        needs_live_investigation=True,
        tier=3,
        provenance=_prov("established_conceptual"),
        validation_status="HYPOTHESIS",
    ),
    EndgameTechnique(
        id="practical_resistance",
        title="Practical Defensive Resistance",
        summary="Maximize drawing chances in theoretically difficult positions.",
        category="general_principle",
        applicability_band="general_explanation",
        conceptual_explanation=(
            "Even losing endings may offer practical resistance via stalemate traps, checks, "
            "and complications."
        ),
        overall_objective="Maximize practical saving chances.",
        tier=3,
        provenance=_prov("established_conceptual"),
        validation_status="HYPOTHESIS",
    ),
]


_BY_ID = {t.id: t for t in TECHNIQUES}


def get_technique(technique_id: str) -> EndgameTechnique | None:
    return _BY_ID.get(technique_id)


def all_techniques() -> list[EndgameTechnique]:
    return list(TECHNIQUES)


def library_stats() -> dict:
    return {
        "technique_count": len(TECHNIQUES),
        "tier1": sum(1 for t in TECHNIQUES if t.tier == 1),
        "tier2": sum(1 for t in TECHNIQUES if t.tier == 2),
        "tier3": sum(1 for t in TECHNIQUES if t.tier == 3),
        "with_deterministic_progress": sum(1 for t in TECHNIQUES if t.has_deterministic_progress),
    }
