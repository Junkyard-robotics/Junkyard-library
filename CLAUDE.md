# CLAUDE.md

Guidance for coding agents working in this repo. The spec is the Phase 1 PRD
("the mechanism library", v1.0, 8 Dec 2026). It is kept in the owner's
workspace, not in this repository; `docs/decisions/phase1.md` carries its
decisions and invariants. `docs/archive/` holds the superseded M1 documents.

## Hard rules

1. **Copy nothing from any source.** No text, image, animation, code or CAD
   file. Write every description fresh; every animation comes from the engine.
2. **No source information in this repository** (invariant J3). Where a
   mechanism was found lives only in the private `research` checkout next to
   this one. `junkyard leak-check` enforces it; never add a key named `source`,
   `source_ref`, `seen_in`, `best_source_refs` or `credit`, nor a web address
   outside the allow-list in `src/junkyard/leakcheck.py`.
3. **Never publish a mechanism with a failed or disabled gate** (J1). After
   three failed attempts, move it to `deferred.md` in `research/inventory/`.
4. **No physical claims.** Say "computed motion". The words "tested", "proven",
   "validated", "verified" never appear in generated output (J6).
5. When a choice is open, take the simplest option that keeps the invariants
   and record it in `docs/decisions/auto.md` (what, why, how to undo).

## Invariants (tests in `tests/invariants/`)

| ID | Rule |
|---|---|
| J1 | No mechanism in `dist/` with a failed or skipped gate. |
| J2 | No animation that is not generated from the `motion.json` of the same build. |
| J3 | No source information in this repository (keys, columns, external addresses). |
| J4 | No copied text (`scripts/check_similarity.py` in `research`, which sees both; run it after each batch). |
| J5 | Same query and catalog give byte-identical output. |
| J6 | Banned words absent from `dist/`; disclaimer on every page and tool response. |
| J7 | Every numeric field has a unit suffix; unknown is `null`, never 0. |
| J8 | Ids never change; renames add `former_ids`. |

## Conventions

- Ids are `<family>.<slug>`; files live in `mechanisms/<family>/<slug>/`.
- Units in names: `_mm _deg _teeth _count _ratio _percent _mpa`.
- `description.yaml` draws the mechanism in one reference pose; points are
  formulas of the parameters (helpers in `src/junkyard/expr.py`).
- Every record declares `checks`: closed-form formulas the computed motion
  must reproduce within 0.5 %.
- README sections, in order: What it does, How it works, Typical uses,
  Choosing parameters, Strengths, Watch out for, Alternatives. 150 to 300
  words in total, plain English, original.
- `junkyard.kin` imports nothing from the rest of the package except the
  models and `expr` (it will move to its own repository).
- Schemas in `schemas/` are generated: `uv run junkyard schemas`.
- `src/junkyard/legacy/` and `tests/legacy/` are the dormant M1 code. Keep
  them green; do not build on them.

## Commands

```sh
uv sync
uv run pytest
uv run ruff check . && uv run ruff format --check .
uv run junkyard build [--only <id>] [--strict]
uv run junkyard new-mechanism <family.slug> --template four_bar
uv run junkyard schemas [--check]
uv run junkyard leak-check
uv run junkyard mcp                 # MCP server over stdio
uv run junkyard benchmark           # search benchmark: questions and sketched motions
uv run junkyard review-pack         # docs/REVIEW_PACK.md + docs/review/human.csv
uv run junkyard apply-review        # write the human marks into the records
```

## Authoring a mechanism

1. Take the next id from `build_order.md` in `research/inventory/`.
2. `junkyard new-mechanism <id> --template <nearest>`; edit the three files.
3. `junkyard build --only <id>` until every gate passes.
4. Commit in batches; one pull request per batch, with the contact sheet.

## Website

`web/` is an Astro site generated from `dist/`. `cd web && pnpm install &&
pnpm build` (run `uv run junkyard build` first). `pnpm preview`, then
`node scripts/screenshots.mjs http://127.0.0.1:4321/ screenshots` checks the
pages at 375 and 1440 px. `web/src/scripts/plate.js` must draw exactly what
`src/junkyard/render/svg.py` draws: change them together.

## Working with several authors

Write a mechanism folder completely before it appears under `mechanisms/`
(stage it elsewhere and copy it in), and build with `--only <id>`.

## Status

Steps 0, 1, 2A, 2B, 3A, 2D and the tooling of step 4 are done. Step 2D had a
second pass (search reads motions and reports `match`; phase-aware motion
signatures; held-out and motion benchmarks): tune the search on
`benchmarks/need_to_mechanism.yaml` only, never on the held-out file. 177 mechanisms
are ready (waves of 50, 45 and 31; step 2C added the oscillating cam follower,
the belt tensioner, CoreXY, seven event mechanisms, nine cam and latch
mechanisms, eleven beam mechanisms and twenty-one spatial mechanisms), each with an accepted independent
check. Step 2C so far: oscillating cam followers, keyframed drivers, belts
over several pulleys, events (one-way, slip and switched grips, intermittent
gearing), spring-held contact (`pressed`), scrolls, barrel cams, beams
(the elastic solver, `docs/kinematics/beams.md`) and spatial mechanisms (the
3D solver, `docs/kinematics/spatial.md`; plates are parallel projections with
a drawing order per frame). Step 2C is complete. Supplement A of the build order (37 compliant ids for the
flexure solver that exists) is not built yet.
After each batch: independent check (`docs/review/auto/`), `junkyard
benchmark`, `junkyard review-pack`, and the similarity check in `research`.
The preview deployment waits for the owner (see `docs/human-tasks.md`).
