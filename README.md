# Junkyard

An open library of mechanisms and compliant mechanisms for robots. Each entry
is three small text files: a record, a kinematic description and a short
explanation. Junkyard's own kinematics core solves the description, and the
build turns the result into motion data, an animation, and files that people
and AI agents can query.

> **Status: early development (Phase 1).** 156 mechanisms build today, in 13
> families (28 of them compliant), each passing every gate. The website is at
> <https://junkyard-robotics.github.io/Junkyard-library/>, and an MCP server
> serves the library to AI agents (`uv run junkyard mcp`; see
> [`docs/agents.md`](docs/agents.md)).

Computed kinematics. Not checked for strength, fit or manufacture.

## Try it

```sh
uv sync
uv run junkyard search "turn rotation into a straight push"
uv run junkyard get linkage.slider_crank
uv run junkyard simulate linkage.slider_crank --set crank_mm=20 --json
uv run junkyard build                       # solve, gate, render, write dist/
```

The first three commands answer in seconds on a fresh checkout: they read the
solved results shipped in `prebuilt/` and solve only a mechanism whose files
changed since. `junkyard build` solves every mechanism and takes much longer
the first time (it is cached in `.cache/build/` after that).

## What is here

| Path | Contents |
|---|---|
| `mechanisms/<family>/<slug>/` | `mechanism.yaml` (record), `description.yaml` (bodies, joints, drivers), `README.md` (text) |
| `vocab/` | Families, functions, motions and traits |
| `src/junkyard/kin/` | Kinematics core: planar constraint solver, exact train ratios, cams, stepping mechanisms, flexure hinges, gates |
| `src/junkyard/shapes/`, `render/` | Display geometry from parameters; SVG, PNG and glTF output |
| `src/junkyard/build/` | The pipeline from text files to `dist/` |
| `src/junkyard/api.py`, `cli.py`, `mcp_server.py` | Search, get, compare and simulate, from Python, the command line or an MCP client |
| `prebuilt/` | Solved results of a full build, keyed by content, so a fresh checkout need not solve the catalog |
| `web/` | The website, generated from `dist/` |
| `schemas/` | JSON Schemas generated from the models |
| `docs/decisions/` | Decisions and the defaults taken along the way |

Every mechanism must pass a set of automatic gates before it is published:
mobility, loop closure, continuity, full cycle, agreement with closed-form
formulas, drawing frame, and text checks. A mechanism that fails a gate is left
out of `dist/` and listed in `dist/build-report.json`.

`src/junkyard/legacy/` holds the earlier brick and part models. They are kept,
tested and unused in this phase.

## Development

```sh
uv run pytest
uv run ruff check . && uv run ruff format --check .
uv run junkyard schemas --check
uv run junkyard leak-check
```

Python 3.11 or later. Package name `junkyard-robotics`; import name `junkyard`.

## License

Code: Apache-2.0 (`LICENSE`). Data, text and renders: CC BY 4.0 (`LICENSE-DATA`).
