"""Explicit family associations for catalog names (not ECO-only / naive prefixes)."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class FamilyDef:
    family_id: str
    title: str
    # Ordered rules: if any name_contains match (casefold), associate
    name_contains: tuple[str, ...]
    # Optional ECO prefixes as weak secondary hints only
    eco_prefixes: tuple[str, ...] = ()
    # Exclude if name contains these
    name_excludes: tuple[str, ...] = ()


FAMILIES: tuple[FamilyDef, ...] = (
    FamilyDef("fam_italian", "Italian Game", ("Italian Game", "Giuoco Piano", "Giuoco Pianissimo", "Evans Gambit")),
    FamilyDef("fam_ruy", "Ruy Lopez", ("Ruy Lopez", "Spanish")),
    FamilyDef("fam_scotch", "Scotch Game", ("Scotch Game", "Scotch Gambit")),
    FamilyDef("fam_four_knights", "Four Knights", ("Four Knights",)),
    FamilyDef("fam_sicilian", "Sicilian Defence", ("Sicilian Defense", "Sicilian Defence")),
    FamilyDef("fam_french", "French Defence", ("French Defense", "French Defence")),
    FamilyDef("fam_caro", "Caro-Kann Defence", ("Caro-Kann",)),
    FamilyDef("fam_scandinavian", "Scandinavian Defence", ("Scandinavian Defense", "Scandinavian Defence", "Center Counter")),
    FamilyDef("fam_pirc_modern", "Pirc/Modern", ("Pirc Defense", "Pirc Defence", "Modern Defense", "Modern Defence")),
    FamilyDef("fam_alekhine", "Alekhine Defence", ("Alekhine Defense", "Alekhine Defence")),
    FamilyDef("fam_qga", "Queen's Gambit Accepted", ("Queen's Gambit Accepted",)),
    FamilyDef("fam_qgd", "Queen's Gambit Declined", ("Queen's Gambit Declined", "Queen's Gambit Declined:", "Orthodox Defense"), name_excludes=("Accepted",)),
    FamilyDef("fam_slav", "Slav/Semi-Slav", ("Slav Defense", "Slav Defence", "Semi-Slav")),
    FamilyDef("fam_kid", "King's Indian Defence", ("King's Indian Defense", "King's Indian Defence")),
    FamilyDef("fam_grunfeld", "Grünfeld Defence", ("Gruenfeld", "Grünfeld", "Grunfeld")),
    FamilyDef("fam_nimzo", "Nimzo-Indian Defence", ("Nimzo-Indian",)),
    FamilyDef("fam_queens_indian", "Queen's Indian", ("Queen's Indian", "Queens Indian")),
    FamilyDef("fam_catalan", "Catalan", ("Catalan Opening", "Catalan")),
    FamilyDef("fam_benoni", "Benoni/Benko", ("Benoni", "Benko")),
    FamilyDef("fam_dutch", "Dutch Defence", ("Dutch Defense", "Dutch Defence")),
    FamilyDef("fam_english", "English Opening", ("English Opening",)),
    FamilyDef("fam_reti", "Réti", ("Reti Opening", "Réti Opening", "Reti ")),
    FamilyDef("fam_london", "London System", ("London System",)),
    FamilyDef("fam_kings_gambit", "King's Gambit", ("King's Gambit",)),
    FamilyDef("fam_danish_center", "Center/Danish gambits", ("Danish Gambit", "Center Game")),
)


def families_for_opening_name(name: str, eco: str = "") -> list[str]:
    n = name.casefold()
    eco_u = (eco or "").upper()
    hits: list[str] = []
    for fam in FAMILIES:
        if any(ex.casefold() in n for ex in fam.name_excludes):
            continue
        if any(tok.casefold() in n for tok in fam.name_contains):
            hits.append(fam.family_id)
            continue
        # Weak ECO hint only if no name hit yet for this family and name didn't match others strongly
        if fam.eco_prefixes and any(eco_u.startswith(p) for p in fam.eco_prefixes):
            # Only use ECO if name is empty of stronger signals — still secondary
            if not hits and eco_u:
                hits.append(fam.family_id)
    # Deduplicate preserving order
    out: list[str] = []
    for h in hits:
        if h not in out:
            out.append(h)
    return out


def all_family_ids() -> list[str]:
    return [f.family_id for f in FAMILIES]
