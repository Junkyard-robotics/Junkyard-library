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

| Tool | Use it to | Main arguments |
|---|---|---|
| `search_mechanisms` | find mechanisms for a need in plain words | `query`, `family`, `function`, `input_motion`, `output_motion`, `compliant`, `limit` |
| `search_by_motion` | find mechanisms by the shape of a traced path or of the output curve | `path` or `profile`, `input_motion`, `output_motion`, `limit` |
| `get_mechanism` | read one full record | `id` |
| `get_kinematics` | read the geometry (points, bodies, joints, drivers) and computed values | `id` |
| `simulate_mechanism` | solve at other parameter values | `id`, `params`, `trajectory` |
| `compare_mechanisms` | put two or three side by side | `ids` |
| `list_vocabulary` | list the controlled words | `kind` |

All tools are read-only. Errors are ordinary answers with
`error: {code, message}`; the codes are `unknown_mechanism`, `unknown_param`,
`param_out_of_range`, `bad_request`, `not_solved` and `cannot_assemble`.

### How to work with it

1. Start with `search_mechanisms`. The answer's `resolution` says which
   functions and words the query was read as; if it misread the need, search
   again with a filter.
2. If you know the motion you want but not its name, use `search_by_motion`:
   `path` is a closed curve as `[[x, y], ...]` (position, size and orientation
   do not matter); `profile` is the output sampled at equal steps of the input
   over one cycle. `distance` is 0 for the same shape; it has no unit.
3. `get_mechanism` gives the text, the parameters with their ranges, the
   computed values and the gates that passed.
4. `simulate_mechanism` solves the mechanism at your values (inside the
   declared ranges) and returns the same computed block, with `passed` and
   the gate results. A design that fails a gate is not a usable design.

## 2. Command line

```sh
uv run junkyard search "turn rotation into a straight push" --json
uv run junkyard search-motion --path '[[0,0],[10,0],[10,0.1],[0,0.1]]' --json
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

`uv run junkyard benchmark` asks 100 needs written in plain words
(`benchmarks/need_to_mechanism.yaml`) and writes
`dist/benchmark-report.{json,md}`: how often the expected mechanism is the
first answer, in the first three and in the first ten. It measures the text
search only.
