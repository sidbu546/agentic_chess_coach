# Opening catalog data (Phase 7A)

## Upstream

Pinned CC0 dataset from [lichess-org/chess-openings](https://github.com/lichess-org/chess-openings).

See `lichess_chess_openings/PIN.json` for the exact git revision and `SHA256SUMS` for file checksums.

## Update procedure

```bash
# From repo root
REV=<new_commit_sha>
DEST=services/chess-engine/data/openings/lichess_chess_openings
for f in a.tsv b.tsv c.tsv d.tsv e.tsv COPYING.txt README.md; do
  curl -sL "https://raw.githubusercontent.com/lichess-org/chess-openings/${REV}/${f}" -o "$DEST/$f"
done
(cd "$DEST" && shasum -a 256 a.tsv b.tsv c.tsv d.tsv e.tsv) > "$DEST/SHA256SUMS"
# Edit PIN.json revision + pinned_at, then rebuild:
cd services/chess-engine && PYTHONPATH=. .venv/bin/python -m chess_service.openings.build_catalog
```

License: Creative Commons CC0 1.0 (public domain dedication). See `COPYING.txt`.
