# Phase 1 decisions (the mechanism library)

Recorded from the Phase 1 PRD, section 2, on 2026-12-08. They replace D1 to
D14 of `accepted.md` for this phase; where the two disagree, this file wins.

| ID | Decision | In the repo |
|---|---|---|
| P1 | The unit is the mechanism. No bricks, parts, ports, bills of material or printable files in Phase 1. The M1 code stays, unused. | `src/junkyard/legacy/`, `tests/legacy/`, `schemas/legacy/` |
| P2 | No CAD kernel in Phase 1. Display geometry is generated in Python as 2D profiles and simple extrusions. build123d is an optional extra, not imported by the core. | `src/junkyard/shapes/`, `render/`; `[project.optional-dependencies] cad` |
| P3 | Core dependencies: numpy, scipy, pydantic, pyyaml, typer, the MCP Python SDK. Anything else needs an Apache-2.0-compatible licence and an entry in `auto.md`. | `pyproject.toml` |
| P4 | Source of truth: YAML files in Git. Compiled outputs: `catalog.json`, per-mechanism JSON and Markdown, `catalog.sqlite`, `llms.txt`, motion files, glTF, SVG. | `mechanisms/`, `junkyard build` |
| P5 | Website: Astro, static, deployed from `main` to a preview address until the final review. | Not built yet (step 2B) |
| P6 | Licences: code Apache-2.0, data and text CC BY 4.0. | `LICENSE`, `LICENSE-DATA` |
| P7 | Records carry no source or credit field. | `src/junkyard/leakcheck.py`, gate `text` |
| P8 | Wording: "computed motion", "computed deformation". Banned in generated output: "tested", "proven", "validated", "verified". Every page and tool response carries the disclaimer. | `junkyard.DISCLAIMER`, `junkyard.BANNED_WORDS` |
| P9 | Deterministic search; byte-identical output for the same query and catalog. No embeddings. | `src/junkyard/api.py`, `tests/invariants/` |
| P10 | The kinematics core is a separable package inside this repository. | `src/junkyard/kin/` |

## Invariants

J1 to J8 are listed in `CLAUDE.md` with the tests that hold them.
