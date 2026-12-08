# Defaults taken without asking

Each entry: what was chosen, why, and how to undo it. Reviewed by the owner at
the end of the phase.

| # | Date | What | Why | How to undo |
|---|---|---|---|---|
| A1 | 2026-12-08 | The M1 code moved to `junkyard.legacy` (models, registry, SDK), its tests to `tests/legacy/`, its schemas to `schemas/legacy/`. | P1 keeps it unused; moving it frees the names `junkyard.models` and `junkyard.vocab` for the mechanism library. | `git mv` the folders back and restore the imports. |
| A2 | 2026-12-08 | The superseded M1 documents moved to `docs/archive/`. The copies of the earlier project documents were removed from `docs/`. | They describe bricks and parts and would mislead a reader of Phase 1. | Restore from Git history. |
| A3 | 2026-12-08 | One planar constraint solver handles linkages and also gear, rack, belt, screw, worm, cam, Geneva, ratchet and flexure joints. The `ratio` solver is an exact, independent calculation used to check it. | One description format and one animation path for every family; the exact ratios give a closed-form check for free. | The joint compilers are separate functions in `kin/system.py`; a family can be given its own solver without changing the files of the mechanisms. |
| A4 | 2026-12-08 | Records have a `checks` list (quantity, formula, tolerance of at most 0.5 %) and a `former_ids` list, which the PRD's field list does not name. | The closed-form gate needs the formulas next to the record; J8 needs a place for earlier ids. | Remove the fields from `models/mechanism.py`; the gate then reports "no closed-form check declared". |
| A5 | 2026-12-08 | Aliases are grouped by language (`en`, `fr`, `de`) instead of one flat list. | Search and the site can show the right language without guessing. | Flatten in `models/mechanism.py` and in the records. |
| A6 | 2026-12-08 | Thumbnails are drawn by a small rasteriser in `render/png.py`; no imaging dependency. | P3 fixes the dependency list. | Replace with any renderer that reads the motion document. |
| A7 | 2026-12-08 | The leak check allows web addresses only from a short list (the project, licences, format specifications, build tools) and skips the dormant M1 code and lock files, each with its reason. | J3 asks for an allow-list; M1 part records cite datasheets by design. | Edit `ALLOWED_URLS` and `EXCLUDED` in `src/junkyard/leakcheck.py`. |
| A8 | 2026-12-08 | The first build wave holds 50 mechanisms, but 51 ids were reserved for it. The crossed belt drive opens the second wave instead. | It is a variant of the open belt drive, which stays in the first 50. | Swap it with another id in the private build order. |
| A9 | 2026-12-08 | The Python query interface (`junkyard.api`) and the commands `search`, `get`, `compare`, `simulate` exist already, ahead of step 2D. The MCP server, search by motion and the benchmark are still to come. | The command line needed them to inspect builds. | None needed; step 2D extends them. |
| A10 | 2026-12-08 | The Phase 1 PRD is not copied into this repository. | It is the owner's working document; whether to publish it is the owner's call. | Add it under `docs/`. |
