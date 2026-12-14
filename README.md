# Junkyard library

Open library of robot mechanisms with computed motion. Search by need or by
motion, compare, simulate. Python, CLI, MCP.

[![CI](https://github.com/Junkyard-robotics/Junkyard-library/actions/workflows/ci.yml/badge.svg)](https://github.com/Junkyard-robotics/Junkyard-library/actions/workflows/ci.yml)
[![License: Apache-2.0 / CC BY 4.0](docs/assets/readme/badge-license.svg)](#license)
[![Python 3.11 or later](docs/assets/readme/badge-python.svg)](pyproject.toml)
[![156 mechanisms](docs/assets/readme/badge-mechanisms.svg)](https://junkyard-robotics.github.io/Junkyard-library/mechanisms/)

[![Computed motion of nine mechanisms from the library: crank-rocker four-bar, slider-crank, Jansen leg, planetary gear set, Geneva drive, disc cam with roller follower, ratchet and pawl, cross-strip flexure pivot, parallel jaw gripper](docs/assets/readme/hero.svg)](https://junkyard-robotics.github.io/Junkyard-library/)

<sub>Row by row: crank-rocker four-bar, slider-crank, Jansen leg, planetary gear
set, Geneva drive, disc cam with roller follower, ratchet and pawl, cross-strip
flexure pivot, parallel jaw gripper. Each animation is drawn by the library from
its own computed motion.</sub>

**Live site:** <https://junkyard-robotics.github.io/Junkyard-library/> (every
mechanism with its animation, parameters and computed values).

> Computed kinematics. Not checked for strength, fit or manufacture.
> Check dimensions, clearances and loads yourself before you print or build anything.

## What you can do

- **Search by need**, in plain words:
  `junkyard search "convert rotation to back-and-forth motion"`
- **Search by motion**, with a path you sketched (or the shape of another mechanism's motion):
  `junkyard search-motion --path '[[0,0],[10,0],[10,0.1],[0,0.1]]'` or
  `junkyard search-motion --like linkage.jansen_leg`
- **Inspect a mechanism**: parameters and their ranges, computed motion, gates passed, text:
  `junkyard get linkage.slider_crank`
- **Simulate at other parameters** (inside the declared ranges), with the motion gates run again:
  `junkyard simulate linkage.slider_crank --set crank_mm=25`
- **Compare** two or three side by side:
  `junkyard compare linkage.slider_crank linkage.scotch_yoke`
- **Take the files**: `junkyard build` writes, for every mechanism, a still and an
  animated SVG plate, a PNG thumbnail, a glTF model (`.glb`), the motion of every
  frame as JSON, the record as JSON and Markdown, and `llms.txt`. The site serves
  the same files (see [Static files](#static-files-no-install)).

`search`, `search-motion`, `get`, `simulate`, `compare`, `vocab` and `build` take
`--json` for machine-readable output.

## Quickstart

Needs [uv](https://docs.astral.sh/uv/) and Python 3.11 or later.

```sh
git clone https://github.com/Junkyard-robotics/Junkyard-library
cd Junkyard-library
uv sync
```

The first command that reads the library solves every mechanism and keeps the
results in `.cache/`. On a fresh clone this took about 35 minutes on a laptop; after
that each command takes a few seconds.

**Search by need**

```sh
uv run junkyard search "convert rotation to back-and-forth motion" --limit 5
```

```text
understood as  functions: rotate; motions (input: rotation; output: reciprocation)
  strong   cam_intermittent.cylindrical_cam_translating_follower A groove cut round a turning drum carries a pin and slider …
  strong   linkage.scotch_yoke                          A crank pin riding in the slot of a sliding yoke moves the yoke …
  strong   linkage.slider_crank                         A turning crank pushes and pulls a slider along a straight line …
  strong   linkage.slider_crank_offset                  A slider-crank whose slide line misses the crank pivot, …
  strong   linkage.hoecken_straight_line                A crank-rocker whose extended coupler end moves along a nearly …
```

**Read one mechanism**

```sh
uv run junkyard get linkage.slider_crank
```

```text
# Slider-crank

`linkage.slider_crank` · family: Linkages · solver: planar · review: unreviewed

> A turning crank pushes and pulls a slider along a straight line through a connecting rod.
...
## Parameters

| Name | Unit | Default | Range | Meaning |
|---|---|---|---|---|
| `crank_mm` | mm | 30 | 10 to 40 | Length of the crank; the stroke is twice this. |
| `rod_mm` | mm | 100 | 70 to 140 | Length of the connecting rod. |
...
```

**Simulate at other parameters**

```sh
uv run junkyard simulate linkage.slider_crank --set crank_mm=25
```

```text
linkage.slider_crank  params: crank_mm=25, rod_mm=100
  pass  mobility: 1 degree(s) of freedom on every frame
  pass  closure: largest joint error 1.3e-08 mm over 120 frames
  pass  continuity: no jump between consecutive frames (0 step halvings)
  pass  cycle: full 360 deg rotation completed; every body and traced path closes
  pass  closed_form: outputs.slider_travel_mm.stroke within 0%; outputs.slider_travel_mm.max within 0.00014%
  pass  contact: no cam in this mechanism
  pass  frame: swept extent 186.5 mm fits the plate
  slider_travel_mm: -35.1281 to 14.8719 mm
Computed kinematics. Not checked for strength, fit or manufacture.
```

## Use with an AI agent

`junkyard mcp` serves the library over the
[Model Context Protocol](https://modelcontextprotocol.io/) on stdio. Run
`uv sync` in the clone once, then register it with your client.

**Claude Code**

```sh
claude mcp add junkyard -- uv run --directory /path/to/Junkyard-library junkyard mcp
```

**Claude Desktop and other stdio clients** (for Claude Desktop, in
`claude_desktop_config.json`):

```json
{
  "mcpServers": {
    "junkyard": {
      "command": "uv",
      "args": ["run", "--directory", "/path/to/Junkyard-library", "junkyard", "mcp"]
    }
  }
}
```

Seven read-only tools: `search_mechanisms`, `search_by_motion`, `get_mechanism`,
`get_kinematics`, `simulate_mechanism`, `compare_mechanisms`, `list_vocabulary`.
[`docs/agents.md`](docs/agents.md) describes each tool and how to read the answers.

Example. Asked *"I need to turn a motor's rotation into a back-and-forth push.
What could I use?"*, an agent calls:

```json
{"name": "search_mechanisms", "arguments": {"query": "turn a motor rotation into a back-and-forth push", "limit": 3}}
```

and gets (trimmed):

```json
{
  "resolution": {"functions": ["rotate"], "motions": {"input": ["rotation"], "output": ["reciprocation", "straight"]}},
  "results": [
    {"id": "linkage.crank_shaper_quick_return", "match": "strong"},
    {"id": "linkage.whitworth_quick_return", "match": "strong"},
    {"id": "linkage.slider_crank", "match": "strong"}
  ],
  "disclaimer": "Computed kinematics. Not checked for strength, fit or manufacture."
}
```

### Static files (no install)

The site serves the same data as plain files, for agents that only fetch URLs:

| File | What it is |
|---|---|
| [`llms.txt`](https://junkyard-robotics.github.io/Junkyard-library/llms.txt) | Index of the library for language models ([`llms-full.txt`](https://junkyard-robotics.github.io/Junkyard-library/llms-full.txt): every record in one file) |
| [`catalog.json`](https://junkyard-robotics.github.io/Junkyard-library/catalog.json) | Every mechanism in short form, with counts and the catalog hash |
| [`api/v1/vocabulary.json`](https://junkyard-robotics.github.io/Junkyard-library/api/v1/vocabulary.json) | Families, functions, motions, traits |
| [`api/v1/mechanisms/{id}.json`](https://junkyard-robotics.github.io/Junkyard-library/api/v1/mechanisms/linkage.slider_crank.json) | Full record: parameters, computed values, gates, text |
| [`md/{id}.md`](https://junkyard-robotics.github.io/Junkyard-library/md/linkage.slider_crank.md) | The same record as Markdown |
| [`motion/{id}/{variant}.json`](https://junkyard-robotics.github.io/Junkyard-library/motion/linkage.slider_crank/default.json) | Position of every body on every frame |
| [`models/{id}.glb`](https://junkyard-robotics.github.io/Junkyard-library/models/linkage.slider_crank.glb) | glTF model |

## Python API

```python
from junkyard.api import Library

lib = Library()  # loads the catalog; solves what is not cached yet
hits = lib.search_mechanisms("exact straight line with only pin joints", limit=3)
for hit in hits["results"]:
    print(hit["match"], hit["id"])

record = lib.get_mechanism(hits["results"][0]["id"])
run = lib.simulate_mechanism(record["id"], {})
print(run["passed"], [g["gate"] for g in run["gates"]])
```

```text
strong linkage.scott_russell
strong linkage.peaucellier_lipkin
strong linkage.watt_straight_line
True ['mobility', 'closure', 'continuity', 'cycle', 'closed_form', 'contact', 'frame']
```

The MCP server, the command line and the static files all answer from this same
`Library`, so they agree field for field.

## How it works

Each mechanism is three small text files in `mechanisms/<family>/<slug>/`: a
record (`mechanism.yaml`), a kinematic description (`description.yaml`: bodies,
joints, drivers, drawn in one reference pose) and a short explanation
(`README.md`). The library's own kinematics core (`src/junkyard/kin/`) solves the
description over its whole input range. Before a mechanism is published it must
pass every automatic gate; a mechanism that fails one is left out and listed in
`dist/build-report.json`.

| Gate | Checks |
|---|---|
| `mobility` | The joints leave exactly the degrees of freedom the record declares, on every frame |
| `closure` | Every loop closes: the largest joint error stays below a tolerance set by the mechanism's size |
| `continuity` | No sudden change of direction between frames (a jump to another assembly) |
| `cycle` | After one input cycle every body is back where it started |
| `closed_form` | Computed values match the textbook formulas declared in the record within 0.5 %, and exact ratios |
| `frame` | The swept motion stays inside the drawing frame |
| `contact` | Cam followers touch the cam profile on every frame |
| `text` | The explanation has every section, no banned words and no source information |

The first seven are in [`src/junkyard/kin/gates.py`](src/junkyard/kin/gates.py);
`text` is in [`src/junkyard/build/mechanism.py`](src/junkyard/build/mechanism.py).

```mermaid
flowchart LR
  A["mechanisms/family/slug/<br/>record · description · text"] --> B["kinematics core<br/>(junkyard.kin)"]
  B --> C{"gates"}
  C -- "all pass" --> D["dist/<br/>JSON · Markdown · motion · SVG · PNG · glTF · llms.txt"]
  C -- "any fails" --> E["dist/build-report.json"]
  D --> F["website"]
  D --> G["static JSON API"]
  B --> H["Library: Python · CLI · MCP"]
```

## What's inside

| Family | Id | Mechanisms | Compliant |
|---|---|---:|---:|
| Linkages | `linkage` | 33 | 0 |
| Gears and reducers | `gear` | 15 | 0 |
| Belts, chains, cables and screws | `flexible_drive` | 12 | 0 |
| Cams and intermittent motion | `cam_intermittent` | 9 | 0 |
| Couplings, clutches, brakes, bearings and guides | `coupling_guide` | 11 | 1 |
| Locks, latches, detents and over-centre devices | `lock` | 6 | 1 |
| Compliant joints | `compliant_joint` | 9 | 9 |
| Compliant mechanisms | `compliant` | 14 | 14 |
| Grippers and end effectors | `gripper` | 15 | 1 |
| Actuation principles and drivetrains | `actuation` | 7 | 1 |
| Legs, wheels and suspensions | `mobility` | 7 | 0 |
| Arms, wrists, parallel and continuum architectures | `arm` | 11 | 1 |
| Concept plates | `concept` | 7 | 0 |
| **Total** | | **156** | **28** |

Generated from `dist/catalog.json` (`counts` and `families`) after
`uv run junkyard build`. The same counts are on the
[site](https://junkyard-robotics.github.io/Junkyard-library/mechanisms/).

## Benchmark

The benchmark measures the search, not the mechanisms. Two parts
([`src/junkyard/benchmark.py`](src/junkyard/benchmark.py)):

- **Needs in plain words.** Each question is a need with the ids that answer
  it. [`benchmarks/need_to_mechanism.yaml`](benchmarks/need_to_mechanism.yaml)
  is the tuning set (the search may be adjusted on it);
  [`benchmarks/need_to_mechanism_held_out.yaml`](benchmarks/need_to_mechanism_held_out.yaml)
  was written separately and is never used to adjust the search. The held-out
  set also holds needs the library cannot answer, which should come back with
  `match: weak`.
- **Sketched motions.** Each mechanism's own traced path or output curve is
  moved, turned, reversed, mirrored, drawn open or redrawn as a rough 25-point
  sketch, then searched with `search_by_motion`.

Results at this commit (from `uv run junkyard benchmark`, which writes
`dist/benchmark-report.md` and `dist/benchmark-report.json`):

| Needs in plain words | Tuning set | Held-out set |
|---|---:|---:|
| Questions asked | 100 | 162 |
| Expected mechanism is the first answer | 76.0 % | 67.3 % |
| In the first three | 94.0 % | 86.4 % |
| In the first ten | 99.0 % | 94.4 % |
| Needs outside the library flagged `weak` | none asked | 93.3 % of 15 |

| Sketched motions | Cases | First answer right | In the first three |
|---|---:|---:|---:|
| Paths moved, scaled and turned | 112 | 100.0 % | 100.0 % |
| Paths drawn backwards | 112 | 100.0 % | 100.0 % |
| Paths mirrored | 112 | 100.0 % | 100.0 % |
| Paths sketched (25 points, with a wobble) | 112 | 97.3 % | 100.0 % |
| Paths drawn open | 54 | 94.4 % | 94.4 % |
| Output curves shifted | 137 | 100.0 % | 100.0 % |
| Output curves sketched | 137 | 94.2 % | 99.3 % |

There is no comparison with other search tools yet. CI fails if any question
set falls below 80 % in the first three, or any motion test below 85 %. To
reproduce: `uv run junkyard build && uv run junkyard benchmark`.

## Status and limits

Works today:

- 156 mechanisms build and pass every gate; the website, the MCP server, the
  command line, the Python API and the static files serve them.
- Search by need and search by motion, with the benchmark above.
- Simulation at any parameter values inside the declared ranges.

Not done yet:

- **No human review.** No record has been reviewed by a person yet (0 of 156
  marked in [`docs/review/human.csv`](docs/review/human.csv)); every record says
  `review: unreviewed`. Each record has passed an independent automated check
  ([`docs/review/auto/`](docs/review/auto/)).
- **No strength, fit or manufacturing check.** The values are ideal kinematics:
  rigid parts, perfect joints, no friction. Flexures and bending strips use
  simplified elastic models ([`docs/kinematics/beams.md`](docs/kinematics/beams.md)).
- **Geometry is not checked for printing.** The drawings show how a mechanism
  moves; they are not part files.
- **Planar only.** Every mechanism is solved in a plane; spatial mechanisms are
  not in the library yet.
- **Bricks and parts are not in use.** The earlier brick and part models in
  `src/junkyard/legacy/` are kept with their tests; nothing uses them in this phase.

Computed kinematics. Not checked for strength, fit or manufacture. Check
dimensions, clearances and loads yourself before you print or build anything.

## Repository layout

```text
mechanisms/        one folder per mechanism: mechanism.yaml, description.yaml, README.md
vocab/             controlled words: families, functions, motions, traits
src/junkyard/
  kin/             kinematics core: planar solver, gears, cams, belts, events, flexures, beams, gates
  build/           pipeline from the text files to dist/
  render/, shapes/ display geometry; SVG, PNG and glTF output
  api.py, cli.py, mcp_server.py   the Library and its three front doors
  legacy/          earlier brick and part models: kept with their tests, unused in this phase
schemas/           JSON Schemas generated from the record models
benchmarks/        search questions (tuning set and held-out set)
tests/             tests, including the invariants in tests/invariants/
web/               the website (Astro), built from dist/
docs/              agent guide, authoring guide, kinematics notes, decisions, reviews
```

## Contributing

Issues and pull requests are welcome. To add a mechanism, follow
[`docs/authoring-a-mechanism.md`](docs/authoring-a-mechanism.md): scaffold it
with `junkyard new-mechanism <family.slug> --template four_bar`, edit the three
files, and run `junkyard build --only <family.slug>` until every gate passes.
Write every description yourself; copy no text, image or drawing from anywhere.
[`CLAUDE.md`](CLAUDE.md) lists the rules the repository enforces.

## Development

```sh
uv sync
uv run pytest
uv run ruff check . && uv run ruff format --check .
uv run junkyard schemas --check
uv run junkyard leak-check
uv run junkyard build --strict
uv run junkyard benchmark
```

The website: `uv run junkyard build`, then `cd web && pnpm install && pnpm build`.
The README images in `docs/assets/readme/` are made by
[`make_assets.py`](docs/assets/readme/make_assets.py) from the build.

## Part of Junkyard

This library is one part of [Junkyard](https://github.com/Junkyard-robotics)
([site](https://junkyard-robotics.github.io/)).
[`biomimicry`](https://github.com/Junkyard-robotics/biomimicry) turns a video of
an animal into a robot joint model.

## License

Code: Apache-2.0 ([`LICENSE`](LICENSE)). Data, text and renders: CC BY 4.0
([`LICENSE-DATA`](LICENSE-DATA)).

## Citation

See [`CITATION.cff`](CITATION.cff), or use "Cite this repository" on GitHub.
