# Using the library from an AI agent

Three ways in, one set of answers. The MCP server, the command line with
`--json` and the Python interface all call `junkyard.api.Library`, and the
static files of the site are written from the same records. Every answer
carries `library_version`, `catalog_hash` and this sentence:

> Computed kinematics. Not checked for strength, fit or manufacture.

Repeat it when you pass values on.

## 1. MCP server

```sh
git clone https://github.com/Junkyard-robotics/Junkyard-library
cd Junkyard-library && uv sync
```

Register it with a client that speaks the Model Context Protocol (stdio):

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

### The first run

A fresh checkout does not solve the catalog. Each mechanism's record comes
from the local build cache (`.cache/build/`), else from the solved results
shipped in `prebuilt/`, used only when their content key (the mechanism's
three files and the engine code) matches the files in the checkout. Only a
mechanism that neither has is solved, with progress on stderr (never on
stdout, which carries the MCP messages). Measured on a fresh clone with no
build cache, on a 14-core Apple-silicon Mac busy with other work
(16 December 2026):

| Step | Time |
|---|---|
| `uv sync` (Python packages already in uv's download cache; a first install also downloads them) | under 1 s |
| `uv run junkyard simulate cam_intermittent.geneva_drive --set slots_count=6 --json` | 1.8 s |
| MCP: start `uv run junkyard mcp` and initialise the session | 1.3 s |
| MCP: first `search_mechanisms` call | 0.9 s |
| for comparison, a full `uv run junkyard build` with no cache | 35 min |

The answers, `catalog_hash` included, are the same bytes as after a full
`junkyard build`. If `prebuilt/` is out of date (a record or the engine code
changed and nobody ran a full build), the changed mechanisms are solved on
the first call, since every answer carries the `catalog_hash` of the whole
catalog: seconds for most mechanisms, minutes for some compliant ones, and
the 35 minutes above if the engine code changed.

| Tool | Use it to | Main arguments |
|---|---|---|
| `search_mechanisms` | find mechanisms for a need in plain words | `query`, `family`, `function`, `input_motion`, `output_motion`, `compliant`, `limit` |
| `search_by_motion` | find mechanisms by the shape of a traced path or of the output curve | `path`, `profile` or `like`, `closed`, `input_motion`, `output_motion`, `limit` |
| `get_mechanism` | read one full record | `id` |
| `get_kinematics` | read the geometry (points, bodies, joints, drivers) and computed values | `id` |
| `simulate_mechanism` | solve at other parameter values | `id`, `params`, `trajectory` |
| `compare_mechanisms` | put two or three side by side | `ids` |
| `list_vocabulary` | list the controlled words | `kind` |

All tools are read-only. Errors are ordinary answers with
`error: {code, message}`; the codes are `unknown_mechanism`, `unknown_param`,
`param_out_of_range`, `bad_request`, `not_solved` and `cannot_assemble`.

### How to work with it

1. Start with `search_mechanisms`. Say what goes in and what comes out:
   "turn rotation into a straight push" is read as input `rotation`, output
   `straight`, and records whose declared motions agree rank higher. The
   answer's `resolution` says how the query was read (functions, motions,
   words); if it misread the need, search again with a filter.
   Each result has a `match` of `strong`, `partial` or `weak`: the share of
   the query's weight that the record accounts for (`match_percent`). On
   needs the search was not tuned on, a `strong` first answer was right
   97 % of the time, a `partial` one 74 %, a `weak` one 54 %; every need
   outside the library came back `weak`. When the first result is `weak`, the
   answer carries a `note`: read the results as the nearest, not as answers.
2. If you know the motion you want but not its name, use `search_by_motion`.
   `path` is a list `[[x, y], ...]`; position, size, orientation, starting
   point and direction do not matter, and a mirror image counts as the same
   shape (the result says `reversed` or `mirrored` when one was needed).
   A path whose ends are far apart is read as open, a point sweeping along
   it and back, as a rocking point moves; `closed` overrides that reading,
   and `resolution.path_read_as` says which was used. `profile` is the output
   sampled at equal steps of the input over one cycle; its start, direction
   and sign do not matter. `like` takes a mechanism id and finds others whose
   motion has the same shape (each row then names its own trace it was matched
   from, `like_matched`). Filtering by motion types alone gives
   `distance: null`. `distance` has no unit: below 0.05 nearly the
   same shape (a circle and a 0.9 ellipse are 0.04 apart), 0.05 to 0.15
   alike (a circle and a square, 0.12), above 0.2 different.
3. `get_mechanism` gives the text, the parameters with their ranges, the
   computed values and the gates that passed.
4. `simulate_mechanism` solves the mechanism at your values (inside the
   declared ranges) and returns the same computed block, with `passed` and
   the gate results. A design that fails a gate is not a usable design.

## 2. Command line

```sh
uv run junkyard search "turn rotation into a straight push" --json
uv run junkyard search-motion --path '[[0,0],[10,0],[10,0.1],[0,0.1]]' --json
uv run junkyard search-motion --like linkage.jansen_leg
uv run junkyard get linkage.slider_crank --json
uv run junkyard simulate linkage.slider_crank --set crank_mm=25 --json
uv run junkyard compare linkage.slider_crank linkage.scotch_yoke --json
uv run junkyard vocab functions --json
```

## 3. Python

```python
from junkyard.api import Library

lib = Library()
hits = lib.search_mechanisms("exact straight line with only pin joints")
record = lib.get_mechanism(hits["results"][0]["id"])
run = lib.simulate_mechanism(record["id"], {"swing_deg": 30}, trajectory=True)
```

## 4. Static files (no install)

The site serves `llms.txt`, `llms-full.txt`, `catalog.json`,
`api/v1/vocabulary.json`, `api/v1/mechanisms/{id}.json`, `md/{id}.md`,
`motion/{id}/{variant}.json` and `models/{id}.glb`. A record read there
equals the `get_mechanism` answer field for field.

## Rules of the data

- Ids are `family.slug` and never change; a renamed mechanism still answers
  to its former id.
- Every number carries its unit in its name (`_mm`, `_deg`, `_teeth`,
  `_count`, `_ratio`, `_percent`, `_mpa`). Unknown is `null`, never 0.
- Speed ratios are magnitudes; `direction` says `same` or `opposite`.
- Values are ideal kinematics: rigid parts, perfect joints, no friction. For
  flexures: small-strain beam theory with a pseudo-rigid-body model.
- `dwell_fraction` is the share of the cycle in which an output moves slower
  than 2 % of its peak speed, in rests of at least three of the 120 frames; it
  is slightly larger than the exact standstill time.
- `mechanical_advantage.max` is `null` where the output reverses or rests.
- The same call on the same `catalog_hash` returns the same bytes.

## Benchmark

`uv run junkyard benchmark` writes `dist/benchmark-report.{json,md}`:

- **Text.** Needs written in plain words, each with the ids that answer it:
  how often the expected mechanism is the first answer, in the first three
  and in the first ten, the mean reciprocal rank, how often the first
  answer is right for each `match`, and how often a need outside the library
  is flagged `weak`. `benchmarks/need_to_mechanism.yaml` (100 needs) is the
  tuning set. `benchmarks/need_to_mechanism_held_out.yaml` (177 needs, 15 of
  them outside the library) was written separately from the search, from
  the mechanism names only, and is never used to adjust it; its numbers are
  the honest ones.
- **Motion.** Each mechanism's own path or output curve is moved, turned,
  drawn backwards, mirrored, drawn open or sketched with 25 wobbly points,
  and searched; the first answer counts when its motion has the same shape.

CI fails if any question set falls below 80 % in the first three, or any
motion change below 85 %.
