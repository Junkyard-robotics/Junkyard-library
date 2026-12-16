"""``junkyard``: the command line (also the scriptable interface: every command takes ``--json``)."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Annotated

import typer

from junkyard import DISCLAIMER, __version__
from junkyard.project import REPO_ROOT

app = typer.Typer(
    help="Junkyard: an open library of mechanisms with computed motion.",
    no_args_is_help=True,
    add_completion=False,
    pretty_exceptions_enable=False,
)

RootOption = Annotated[
    Path, typer.Option("--root", help="Repository root (holds mechanisms/ and vocab/).")
]
JsonOption = Annotated[bool, typer.Option("--json", help="Print machine-readable JSON.")]


def _print_json(data) -> None:
    typer.echo(json.dumps(data, indent=2, sort_keys=True, ensure_ascii=False))


def _fail(message: str, code: int = 1) -> None:
    typer.echo(message, err=True)
    raise typer.Exit(code)


def _load(root: Path):
    from junkyard.catalog import load_catalog
    from junkyard.issues import RegistryError

    try:
        return load_catalog(root)
    except RegistryError as exc:
        _fail(str(exc))


@app.command()
def version() -> None:
    """Print the library version."""
    typer.echo(__version__)


@app.command()
def check(root: RootOption = REPO_ROOT) -> None:
    """Validate every record and reference without solving anything."""
    catalog = _load(root)
    typer.echo(
        f"{len(catalog.entries)} mechanisms, {len(catalog.vocab.functions)} functions, {len(catalog.vocab.families)} families: all valid"
    )


@app.command()
def build(
    root: RootOption = REPO_ROOT,
    out: Annotated[
        Path | None, typer.Option(help="Output directory (default: <root>/dist).")
    ] = None,
    only: Annotated[
        list[str] | None, typer.Option("--only", help="Solve only these ids and write nothing.")
    ] = None,
    no_cache: Annotated[bool, typer.Option("--no-cache", help="Ignore the build cache.")] = False,
    strict: Annotated[
        bool, typer.Option("--strict", help="Exit with an error if any mechanism fails a gate.")
    ] = False,
    as_json: JsonOption = False,
) -> None:
    """Solve, gate, render and emit dist/ (PRD section 7)."""
    from junkyard.build import build as run
    from junkyard.issues import RegistryError

    def progress(result, hit: bool) -> None:
        if as_json:
            return
        mark = "ready " if result.ready else "FAILED"
        typer.echo(
            f"  {mark} {result.id}  ({len(result.variants)} variants{', cached' if hit else ''})"
        )
        for failure in result.failures():
            where = f" [{failure['variant']}]" if failure["variant"] else ""
            typer.echo(f"         {failure['gate']}{where}: {failure['detail']}")

    try:
        report, builds, _ = run(root, out, only, not no_cache, progress)
    except RegistryError as exc:
        _fail(str(exc))
    except KeyError as exc:
        _fail(str(exc.args[0]))
    if not only:
        # The solved results a fresh checkout reads instead of solving (prebuilt/).
        import junkyard
        from junkyard import prebuilt
        from junkyard.build.mechanism import engine_fingerprint

        engine = engine_fingerprint(Path(junkyard.__file__).parent)
        prebuilt.write(root, builds, engine)
    if as_json:
        if only:
            _print_json(
                {
                    "mechanisms": [
                        {
                            "id": b.id,
                            "ready": b.ready,
                            "gates": b.gate_summary(),
                            "failures": b.failures(),
                        }
                        for b in builds
                    ]
                }
            )
        else:
            _print_json(report)
    else:
        counts = report["counts"]
        typer.echo(
            f"{counts['ready']} of {counts['total']} mechanisms ready"
            + ("" if only else f"; wrote {out or root / 'dist'}")
        )
    if strict and report["counts"]["ready"] != report["counts"]["total"]:
        raise typer.Exit(2)


@app.command("new-mechanism")
def new_mechanism(
    mechanism_id: Annotated[str, typer.Argument(help="<family>.<slug>, e.g. linkage.my_linkage")],
    template: Annotated[
        str, typer.Option(help="Template to start from: four_bar, slider_crank, gear_pair.")
    ] = "four_bar",
    root: RootOption = REPO_ROOT,
) -> None:
    """Scaffold a mechanism from a family template."""
    from junkyard.build.templates import scaffold

    try:
        path = scaffold(root, mechanism_id, template)
    except ValueError as exc:
        _fail(str(exc))
    typer.echo(f"created {path.relative_to(root)}/ (mechanism.yaml, description.yaml, README.md)")
    typer.echo(f"next: edit the files, then run  junkyard build --only {mechanism_id}")


@app.command()
def simulate(
    mechanism_id: str,
    set_: Annotated[
        list[str] | None, typer.Option("--set", help="Parameter override name=value (repeatable).")
    ] = None,
    trajectory: Annotated[bool, typer.Option(help="Include the per-frame values.")] = False,
    root: RootOption = REPO_ROOT,
    as_json: JsonOption = False,
) -> None:
    """Solve one mechanism at given parameters and print its computed values."""
    from junkyard import api

    params = {}
    for item in set_ or []:
        name, _, value = item.partition("=")
        try:
            params[name.strip()] = float(value)
        except ValueError:
            _fail(f"--set expects name=number, got {item!r}")
    result = api.Library(root).simulate_mechanism(mechanism_id, params, trajectory)
    if as_json or "error" in result:
        _print_json(result)
        if "error" in result:
            raise typer.Exit(1)
        return
    typer.echo(
        f"{result['id']}  params: " + ", ".join(f"{k}={v:g}" for k, v in result["params"].items())
    )
    for gate in result["gates"]:
        typer.echo(f"  {'pass' if gate['passed'] else 'FAIL'}  {gate['gate']}: {gate['detail']}")
    for name, out in result["computed"]["outputs"].items():
        typer.echo(f"  {name}: {out['min']:g} to {out['max']:g} {out['unit']}")
    typer.echo(DISCLAIMER)


@app.command()
def search(
    query: Annotated[
        str,
        typer.Argument(help="A need in plain words, e.g. 'turn rotation into a straight push'."),
    ] = "",
    family: Annotated[str | None, typer.Option(help="Filter by family id.")] = None,
    function: Annotated[str | None, typer.Option(help="Filter by function id.")] = None,
    input_motion: Annotated[
        str | None, typer.Option("--input", help="Filter by input motion id.")
    ] = None,
    output_motion: Annotated[
        str | None, typer.Option("--output", help="Filter by output motion id.")
    ] = None,
    compliant: Annotated[
        bool | None, typer.Option("--compliant/--rigid", help="Only compliant, or only rigid.")
    ] = None,
    limit: Annotated[int, typer.Option(help="How many results.")] = 10,
    root: RootOption = REPO_ROOT,
    as_json: JsonOption = False,
) -> None:
    """Find mechanisms by need. Deterministic: the same query always gives the same answer."""
    from junkyard import api

    result = api.Library(root).search_mechanisms(
        query,
        family=family,
        function=function,
        input_motion=input_motion,
        output_motion=output_motion,
        compliant=compliant,
        limit=limit,
    )
    if as_json:
        _print_json(result)
        return
    r = result["resolution"]
    motions = "; ".join(f"{side}: {', '.join(c)}" for side, c in r["motions"].items())
    understood = [
        f"functions: {', '.join(r['functions'])}" if r["functions"] else "",
        f"motions ({motions})" if motions else "",
        f"filters: {r['filters']}" if r["filters"] else "",
    ]
    typer.echo("understood as  " + ("; ".join(u for u in understood if u) or "free text only"))
    for hit in result["results"]:
        typer.echo(f"  {hit['match'] or '':<8} {hit['id']:<44} {hit['summary']}")
    if not result["results"]:
        typer.echo("  no match")
    if "note" in result:
        typer.echo(result["note"])


@app.command()
def get(mechanism_id: str, root: RootOption = REPO_ROOT, as_json: JsonOption = False) -> None:
    """Print one mechanism's record (Markdown by default)."""
    from junkyard import api

    lib = api.Library(root)
    if as_json:
        result = lib.get_mechanism(mechanism_id)
        _print_json(result)
        if "error" in result:
            raise typer.Exit(1)
    else:
        text = lib.markdown(mechanism_id)
        if text is None:
            _fail(f"unknown mechanism {mechanism_id!r}")
        typer.echo(text)


@app.command()
def compare(ids: list[str], root: RootOption = REPO_ROOT, as_json: JsonOption = False) -> None:
    """Compare two or three mechanisms side by side."""
    from junkyard import api

    result = api.Library(root).compare_mechanisms(ids)
    if as_json or "error" in result:
        _print_json(result)
        return
    for row in result["rows"]:
        typer.echo(f"{row['property']:<28}" + "".join(f"{v!s:<32}" for v in row["values"]))


@app.command()
def vocab(kind: Annotated[str, typer.Argument(help="functions, families, motions, traits or scale_classes")] = "families",
          root: RootOption = REPO_ROOT, as_json: JsonOption = False) -> None:  # fmt: skip
    """List a controlled vocabulary."""
    from junkyard import api

    result = api.Library(root).list_vocabulary(kind)
    if as_json or "error" in result:
        _print_json(result)
        return
    for item in result["items"]:
        typer.echo(f"  {item['id']:<32} {item['label']}")


@app.command("search-motion")
def search_motion(
    path: Annotated[
        str | None,
        typer.Option(help="Path as JSON: '[[x, y], ...]', or @file.json. Open or closed."),
    ] = None,
    profile: Annotated[
        str | None,
        typer.Option(help="Output values over one cycle as JSON: '[v0, v1, ...]', or @file.json."),
    ] = None,
    input_motion: Annotated[str | None, typer.Option(help="Motion id of the input.")] = None,
    output_motion: Annotated[str | None, typer.Option(help="Motion id of the output.")] = None,
    like: Annotated[
        str | None, typer.Option(help="Mechanism id: find others whose motion has its shape.")
    ] = None,
    closed: Annotated[
        bool | None,
        typer.Option(
            "--closed/--open", help="Read the path as closed or open (default: from its ends)."
        ),
    ] = None,
    limit: Annotated[int, typer.Option(help="Number of results.")] = 10,
    root: RootOption = REPO_ROOT,
    as_json: JsonOption = False,
) -> None:
    """Find mechanisms whose traced path or output curve has a given shape."""
    import json

    from junkyard import api

    def read(value: str | None):
        if value is None:
            return None
        try:
            return json.loads(Path(value[1:]).read_text() if value.startswith("@") else value)
        except (OSError, ValueError) as exc:
            _fail(f"cannot read {value[:40]!r} as JSON: {exc}")

    result = api.Library(root).search_by_motion(
        read(path), read(profile), input_motion, output_motion, limit, closed, like
    )
    if as_json or "error" in result:
        _print_json(result)
        if "error" in result:
            raise typer.Exit(1)
        return
    flips = ("reversed", "mirrored", "inverted")
    for hit in result["results"]:
        note = ", ".join(f for f in flips if hit.get(f))
        typer.echo(
            f"  {'-' if hit['distance'] is None else format(hit['distance'], 'g'):<9} {hit['id']:<44} {hit['canonical_name']}"
            + (f"  ({note})" if note else "")
        )
    typer.echo(DISCLAIMER)


@app.command()
def mcp(root: RootOption = REPO_ROOT) -> None:
    """Serve the library to an AI agent over the Model Context Protocol (stdio)."""
    from junkyard.mcp_server import create_server

    create_server(root).run("stdio")


@app.command()
def benchmark(
    questions: Annotated[
        Path | None,
        typer.Option(help="Folder of the question files (default: benchmarks/)."),
    ] = None,
    out: Annotated[
        Path | None, typer.Option(help="Folder for the report (default: dist/).")
    ] = None,
    minimum: Annotated[
        float,
        typer.Option(
            help="Exit 1 if, in any question set, the share of answers in the first three is below this."
        ),
    ] = 0.0,
    motion_minimum: Annotated[
        float,
        typer.Option(
            help="Exit 1 if, for any change of a path or curve, the share of right answers in the first three is below this."
        ),
    ] = 0.0,
    motion: Annotated[bool, typer.Option(help="Run the motion benchmark too.")] = True,
    root: RootOption = REPO_ROOT,
) -> None:
    """Ask the need-to-mechanism questions, search sketched motions, and write the benchmark report."""
    from junkyard import api
    from junkyard.benchmark import run, write_report

    report = run(api.Library(root), questions or root / "benchmarks", motion=motion)
    folder = out or root / "dist"
    write_report(report, folder)
    failures = []
    for name, t in report["text"].items():
        s = t["summary"]
        typer.echo(
            f"{name}: {s['asked_count']} questions, first answer right {s['top1_percent']} %, "
            f"in the first three {s['top3_percent']} %, in the first ten {s['top10_percent']} %, "
            f"out of scope flagged {s['out_of_scope_flagged_percent']} %"
        )
        if s["top3_percent"] < 100 * minimum:
            failures.append(f"{name}: {s['top3_percent']} % in the first three")
    for test, s in report.get("motion", {}).items():
        typer.echo(f"motion {test}: first {s['top1_percent']} %, first three {s['top3_percent']} %")
        if s["top3_percent"] < 100 * motion_minimum:
            failures.append(f"motion {test}: {s['top3_percent']} % in the first three")
    typer.echo(f"report in {folder}")
    if failures:
        _fail("below the required share: " + "; ".join(failures))


@app.command("review-pack")
def review_pack(root: RootOption = REPO_ROOT) -> None:
    """Write docs/REVIEW_PACK.md and keep docs/review/human.csv in step with the catalog."""
    from junkyard import api
    from junkyard.review import write_pack

    typer.echo(f"wrote {write_pack(root, api.Library(root))} and docs/review/human.csv")


@app.command("apply-review")
def apply_review(root: RootOption = REPO_ROOT) -> None:
    """Apply the marks of docs/review/human.csv to the records (reviewed, rejected)."""
    from junkyard.review import apply_marks

    result = apply_marks(root)
    for problem in result["problems"]:
        typer.echo(problem, err=True)
    if result["problems"]:
        _fail(
            f"{len(result['problems'])} problem(s); nothing was changed, fix the file and run again"
        )
    for status, ids in result["changed"].items():
        if ids:
            typer.echo(f"{status}: {len(ids)}")
    typer.echo("done; run `junkyard build` to rebuild dist/ without the rejected mechanisms")


@app.command("leak-check")
def leak_check(root: RootOption = REPO_ROOT) -> None:
    """Fail if any file carries source information or a web address outside the allow-list (J3)."""
    from junkyard.leakcheck import check_tree

    leaks = check_tree(root)
    for leak in leaks:
        typer.echo(str(leak), err=True)
    if leaks:
        _fail(f"{len(leaks)} leak(s) found")
    typer.echo("no source information found")


@app.command()
def tokens(
    out: Annotated[
        Path | None, typer.Option(help="Write the stylesheet here instead of printing it.")
    ] = None,
) -> None:
    """Print the design tokens as CSS (the website's colour roles)."""
    from junkyard.render.tokens import stylesheet

    if out:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(stylesheet(), encoding="utf-8")
    else:
        typer.echo(stylesheet())


@app.command()
def schemas(check_only: Annotated[bool, typer.Option("--check", help="Exit 1 if schemas/ is out of date.")] = False,
            root: RootOption = REPO_ROOT) -> None:  # fmt: skip
    """Write the JSON Schemas generated from the record models."""
    from junkyard.models.export import stale_schemas, write_schemas

    directory = root / "schemas"
    if check_only:
        stale = stale_schemas(directory)
        if stale:
            _fail("schemas out of date: " + ", ".join(stale) + "; run `junkyard schemas`")
        typer.echo("schemas are up to date")
    else:
        for path in write_schemas(directory):
            typer.echo(f"wrote {path.relative_to(root)}")


def main() -> None:  # pragma: no cover
    try:
        app()
    except BrokenPipeError:
        sys.exit(0)


if __name__ == "__main__":  # pragma: no cover
    main()
