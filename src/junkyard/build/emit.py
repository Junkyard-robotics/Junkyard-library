"""Write ``dist/``: everything people, the website and agents read.

Every file is derived from the same build results, written with stable
ordering and no timestamps, so two builds of the same catalog are identical
byte for byte (invariant J5).
"""

from __future__ import annotations

import hashlib
import html
import re
import sqlite3
from pathlib import Path

from junkyard import DISCLAIMER, SCHEMA_VERSION, __version__, expr
from junkyard.build.mechanism import MechanismBuild, dumps
from junkyard.catalog import README_SECTIONS, Catalog
from junkyard.project import REPO_URL
from junkyard.render import gltf, png, svg

API = "api/v1"


def _check_symbols(entry) -> dict:
    """Names used in check formulas that are not parameters, with their formula and default value.

    Without them a reader of the record alone could not evaluate the checks.
    """
    word = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
    names: dict[str, object] = dict(entry.record.defaults())
    values = {}
    for name, formula in entry.description.derived.items():
        try:
            names[name] = values[name] = expr.number(formula, names)
        except expr.ExprError:
            continue
    derived = entry.description.derived
    wanted: list[str] = []
    queue = [n for c in entry.record.checks for n in word.findall(str(c.formula))]
    while queue:
        name = queue.pop()
        if name in values and name not in wanted:
            wanted.append(name)
            queue.extend(word.findall(str(derived[name])))
    return {
        name: {"formula": str(derived[name]), "value": round(float(values[name]), 6)}
        for name in derived
        if name in wanted
    }


def record_document(build: MechanismBuild, catalog: Catalog) -> dict:
    """The full agent-facing record of one mechanism (without envelope fields)."""
    entry = build.entry
    record = entry.record.model_dump(mode="json", exclude={"checks"})
    result = build.default.result
    mid = entry.id
    doc = {
        **record,
        "family_label": catalog.vocab.families[record["family"]].label,
        "function_labels": {f: catalog.vocab.functions[f].label for f in record["functions"]},
        "readme": {section: entry.readme.get(section, "") for section in README_SECTIONS},
        "checks": [c.model_dump(mode="json") for c in entry.record.checks],
        "check_symbols": _check_symbols(entry),
        "computed": result.computed,
        "motion_signature": result.signature,
        "gates": build.gate_summary(),
        "variants": [
            {"name": v.name, "params": v.params, "motion": f"motion/{mid}/{v.name}.json"}
            for v in build.variants
            if v.published
        ],
        "assets": {
            "plate_svg": f"plates/{mid}.svg",
            "animated_svg": f"plates/{mid}.animated.svg",
            "model_glb": f"models/{mid}.glb",
            "thumbnail_png": f"thumbs/{mid}.png",
            "motion": f"motion/{mid}/default.json",
        },
        "links": {
            "html": f"mechanisms/{mid}/",
            "json": f"{API}/mechanisms/{mid}.json",
            "markdown": f"md/{mid}.md",
        },
    }
    return doc


def summary_document(doc: dict) -> dict:
    """The short form used in ``catalog.json`` and in search results."""
    computed = doc["computed"]
    primary = computed.get("primary_output")
    headline = None
    if primary:
        out = computed["outputs"][primary]
        headline = {
            "output": primary,
            "unit": out["unit"],
            "min": out["min"],
            "max": out["max"],
            "stroke": out["stroke"],
        }
    keys = (
        "id", "canonical_name", "aliases", "family", "subfamily", "functions", "input_motion", "output_motion",
        "dof", "compliant", "solver", "summary", "traits", "scale_classes", "hero_params", "review_status",
        "updated_at", "variant_of",
    )  # fmt: skip
    return {k: doc[k] for k in keys} | {
        "params": [
            {"name": p["name"], "unit": p["unit"], "default": p["default"], "range": p["range"]}
            for p in doc["params"]
        ],
        "headline": headline,
        "motion_signature": doc["motion_signature"],
        "assets": doc["assets"],
        "links": doc["links"],
    }


def _fmt(value) -> str:
    if value is None:
        return "unknown"
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, float):
        return f"{value:.6g}"
    return str(value)


def markdown_twin(doc: dict, envelope: dict) -> str:
    """Plain Markdown for agents and people who prefer text."""
    mid = doc["id"]
    lines = [
        f"# {doc['canonical_name']}",
        "",
        f"`{mid}` · family: {doc['family_label']} · solver: {doc['solver']} · review: {doc['review_status']}",
        "",
        f"> {doc['summary']}",
        "",
        f"*{DISCLAIMER}*",
        "",
    ]
    aliases = [a for lang in ("en", "fr", "de") for a in doc["aliases"][lang]]
    if aliases:
        lines += [f"**Also called:** {', '.join(aliases)}", ""]
    lines += [
        "## At a glance",
        "",
        "| | |",
        "|---|---|",
        f"| Does | {', '.join(doc['function_labels'].values())} |",
        f"| Input motion | {doc['input_motion']} |",
        f"| Output motion | {doc['output_motion']} |",
        f"| Degrees of freedom | {doc['dof']} |",
        f"| Compliant | {doc['compliant']} |",
    ]
    for key, label in (("backlash", "Backlash"), ("backdrivable", "Backdrivable"), ("self_locking", "Self-locking"),
                       ("actuator_count", "Actuators"), ("part_count", "Parts"), ("monolithic", "Monolithic")):  # fmt: skip
        lines.append(f"| {label} | {_fmt(doc['traits'][key])} |")
    lines += [
        "",
        "## Parameters",
        "",
        "| Name | Unit | Default | Range | Meaning |",
        "|---|---|---|---|---|",
    ]
    for p in doc["params"]:
        lines.append(
            f"| `{p['name']}` | {p['unit']} | {_fmt(p['default'])} | {_fmt(p['range'][0])} to {_fmt(p['range'][1])} | {p['description']} |"
        )
    computed = doc["computed"]
    lines += ["", "## Computed motion (at default parameters)", ""]
    cycle = computed["cycle"]
    lines.append(
        f"- Input `{cycle['input']}`: {_fmt(cycle['from'])} to {_fmt(cycle['to'])} {cycle['unit']} ({cycle['mode'].replace('_', ' ')}), {cycle['frames']} frames."
    )
    lines.append(f"- Mobility from the joints: {computed['mobility']}.")
    for name, out in computed["outputs"].items():
        text = f"- Output `{name}`: {_fmt(out['min'])} to {_fmt(out['max'])} {out['unit']} (stroke {_fmt(out['stroke'])} {out['unit']})"
        if "velocity_ratio" in out:
            vr = out["velocity_ratio"]
            text += f"; speed ratio {_fmt(vr['min'])} to {_fmt(vr['max'])} {vr['unit']}"
        lines.append(text + ".")
    if "quick_return_ratio" in computed:
        lines.append(f"- Quick-return ratio: {_fmt(computed['quick_return_ratio'])}.")
    if (
        "transmission_angle_deg" in computed
        and computed["transmission_angle_deg"]["min"] is not None
    ):
        ta = computed["transmission_angle_deg"]
        lines.append(f"- Transmission angle: {_fmt(ta['min'])} to {_fmt(ta['max'])} deg.")
    if "four_bar" in computed:
        lines.append(f"- Grashof class: {computed['four_bar']['class'].replace('_', ' ')}.")
    for name, r in computed.get("ratios", {}).items():
        lines.append(f"- Speed of `{name}` per unit input speed: {r['exact']} (exact).")
    for cam in computed.get("cams", []):
        lift = (
            f"swing {_fmt(cam['max_lift_deg'])} deg"
            if "max_lift_deg" in cam
            else f"lift {_fmt(cam['max_lift_mm'])} mm"
        )
        lines.append(
            f"- Cam: {lift}, largest pressure angle {_fmt(cam['pressure_angle_max_deg'])} deg."
        )
    for g in computed.get("genevas", []):
        lines.append(
            f"- Geneva: {g['slots']} slots, {_fmt(g['step_deg'])} deg per step, moving {_fmt(100 * g['motion_fraction'])}% of the cycle."
        )
    for h in computed.get("flexures", {}).get("hinges", []):
        lines.append(
            f"- Flexure `{h['joint']}` ({h['model']}): stiffness {_fmt(h['stiffness_nmm_per_rad'])} N·mm/rad, "
            f"range ±{_fmt(h['max_angle_deg'])} deg at the strain limit, peak strain {_fmt(h['peak_strain_percent'])}%."
        )
    for name, t in computed.get("traces", {}).items():
        lines.append(
            f"- Traced path `{name}`: {_fmt(t['width_mm'])} × {_fmt(t['height_mm'])} mm, length {_fmt(t['length_mm'])} mm, {'closed' if t['closed'] else 'open'}."
        )
    lines.append("")
    for section in README_SECTIONS:
        lines += [f"## {section}", "", doc["readme"][section], ""]
    if doc["alternatives"]:
        lines += ["## Compared with", ""]
        for alt in doc["alternatives"]:
            lines.append(
                f"- [`{alt['target']}`]({alt['target']}.md): prefer it when {alt['prefer_when']} Trade-off: {alt['trade_off']}"
            )
        lines.append("")
    lines += [
        "## Use with an agent",
        "",
        "```sh",
        f"junkyard get {mid} --json",
        f"junkyard simulate {mid} --json   # add --set name=value to change parameters",
        "```",
        "",
        "## Files",
        "",
        f"- Record: `{doc['links']['json']}`",
        f"- Motion data: `{doc['assets']['motion']}`",
        f"- Animated plate: `{doc['assets']['animated_svg']}`",
        f"- 3D model: `{doc['assets']['model_glb']}`",
        "",
        "---",
        f"Junkyard {envelope['library_version']} · catalog `{envelope['catalog_hash'][:19]}…` · data CC BY 4.0",
        "",
    ]
    return "\n".join(lines)


def catalog_hash(documents: list[dict]) -> str:
    return "sha256:" + hashlib.sha256(dumps(documents).encode()).hexdigest()


def _write(path: Path, content: str | bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(content, str):
        path.write_text(content, encoding="utf-8")
    else:
        path.write_bytes(content)


def vocabulary_document(catalog: Catalog) -> dict:
    v = catalog.vocab
    return {
        "functions": [f.model_dump(mode="json") for f in v.functions.values()],
        "families": [f.model_dump(mode="json") for f in v.families.values()],
        "motions": [m.model_dump(mode="json") for m in v.motions.values()],
        "traits": [t.model_dump(mode="json") for t in v.traits.values()],
        "scale_classes": [s.model_dump(mode="json") for s in v.scale_classes.values()],
    }


def emit(
    builds: list[MechanismBuild], catalog: Catalog, out: Path, rejected: list[str] | None = None
) -> dict:
    """Write dist/ and return the build report."""
    ready = sorted((b for b in builds if b.ready), key=lambda b: b.id)
    documents = [record_document(b, catalog) for b in ready]
    envelope = {
        "library_version": __version__,
        "schema_version": SCHEMA_VERSION,
        "catalog_hash": catalog_hash(documents),
        "disclaimer": DISCLAIMER,
    }

    for build, doc in zip(ready, documents, strict=True):
        mid = build.id
        _write(out / API / "mechanisms" / f"{mid}.json", dumps(envelope | doc))
        _write(out / "md" / f"{mid}.md", markdown_twin(doc, envelope))
        for variant in build.variants:
            if variant.published:
                _write(out / "motion" / mid / f"{variant.name}.json", dumps(variant.motion))
        motion = build.default.motion
        _write(out / "plates" / f"{mid}.svg", svg.plate_svg(motion))
        _write(out / "plates" / f"{mid}.animated.svg", svg.plate_svg(motion, animated=True))
        _write(out / "models" / f"{mid}.glb", gltf.glb(motion))
        _write(out / "thumbs" / f"{mid}.png", png.thumbnail(motion))

    summaries = [summary_document(d) for d in documents]
    families = []
    for family in catalog.vocab.families.values():
        members = [s for s in summaries if s["family"] == family.id]
        families.append(
            {
                "id": family.id,
                "label": family.label,
                "description": family.description,
                "target_count": family.target_count,
                "ready_count": len(members),
                "compliant_count": sum(1 for s in members if s["compliant"] != "none"),
            }
        )
    catalog_doc = envelope | {
        "repository": REPO_URL,
        "counts": {
            "ready": len(summaries),
            "compliant": sum(1 for s in summaries if s["compliant"] != "none"),
            "reviewed": sum(1 for s in summaries if s["review_status"] == "reviewed"),
            "families_with_mechanisms": sum(1 for f in families if f["ready_count"]),
        },
        "families": families,
        "mechanisms": summaries,
    }
    _write(out / "catalog.json", dumps(catalog_doc))
    _write(out / API / "vocabulary.json", dumps(envelope | vocabulary_document(catalog)))
    _write(out / "llms.txt", llms_index(catalog_doc))
    _write(
        out / "llms-full.txt",
        llms_full(catalog_doc, [markdown_twin(d, envelope) for d in documents]),
    )
    write_sqlite(out / "catalog.sqlite", documents, envelope)

    report = envelope | {
        "counts": {"total": len(builds), "ready": len(ready), "failed": len(builds) - len(ready)},
        "mechanisms": [
            {
                "id": b.id,
                "ready": b.ready,
                "variants_solved": len(b.variants),
                "gates": b.gate_summary(),
                "failures": b.failures(),
            }
            for b in sorted(builds, key=lambda b: b.id)
        ],
    }
    if rejected:
        report["rejected_by_review"] = sorted(rejected)
    _write(out / "build-report.json", dumps(report))
    for name, page in contact_sheets(catalog_doc, report).items():
        _write(out / "contact-sheets" / name, page)
    return report


def llms_index(catalog_doc: dict) -> str:
    """``llms.txt``: a map of the library for language models."""
    counts = catalog_doc["counts"]
    lines = [
        "# Junkyard mechanism library",
        "",
        f"> An open library of {counts['ready']} mechanisms. Each entry has a description, parameters, "
        "its motion computed by a kinematics solver, and data an agent can query. "
        f"{DISCLAIMER}",
        "",
        "Every mechanism has three views of the same record: a page (`mechanisms/<id>/`), "
        "JSON (`api/v1/mechanisms/<id>.json`) and Markdown (`md/<id>.md`). "
        "`catalog.json` lists all of them with their key numbers; `api/v1/vocabulary.json` lists the "
        "functions, families and motions used to classify them.",
        "",
        "## Whole library",
        "",
        "- [Catalog](catalog.json): every mechanism with family, function, motions and headline numbers",
        "- [Vocabulary](api/v1/vocabulary.json): functions, families, motions, traits",
        "- [Everything as one Markdown file](llms-full.txt)",
        "",
    ]
    for family in catalog_doc["families"]:
        members = [m for m in catalog_doc["mechanisms"] if m["family"] == family["id"]]
        if not members:
            continue
        lines += [f"## {family['label']}", ""]
        for m in members:
            lines.append(f"- [{m['canonical_name']}]({m['links']['markdown']}): {m['summary']}")
        lines.append("")
    return "\n".join(lines)


def llms_full(catalog_doc: dict, twins: list[str]) -> str:
    head = f"# Junkyard mechanism library: all {catalog_doc['counts']['ready']} mechanisms\n\n{DISCLAIMER}\n\n"
    return head + "\n\n---\n\n".join(twins)


def write_sqlite(path: Path, documents: list[dict], envelope: dict) -> None:
    """``catalog.sqlite``: the catalog as tables, with full-text search (FTS5)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.unlink()
    con = sqlite3.connect(path)
    try:
        con.executescript(
            """
            PRAGMA journal_mode = OFF;
            CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
            CREATE TABLE mechanisms (
              id TEXT PRIMARY KEY, canonical_name TEXT NOT NULL, family TEXT NOT NULL, subfamily TEXT,
              input_motion TEXT NOT NULL, output_motion TEXT NOT NULL, dof INTEGER NOT NULL,
              compliant TEXT NOT NULL, solver TEXT NOT NULL, summary TEXT NOT NULL, record_json TEXT NOT NULL);
            CREATE TABLE mechanism_functions (mechanism_id TEXT NOT NULL, function_id TEXT NOT NULL);
            CREATE TABLE mechanism_aliases (mechanism_id TEXT NOT NULL, lang TEXT NOT NULL, alias TEXT NOT NULL);
            CREATE VIRTUAL TABLE mechanisms_fts USING fts5(id UNINDEXED, name, aliases, summary, body);
            """
        )
        con.executemany("INSERT INTO meta VALUES (?, ?)", sorted(envelope.items()))
        for d in documents:
            con.execute(
                "INSERT INTO mechanisms VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (d["id"], d["canonical_name"], d["family"], d["subfamily"], d["input_motion"], d["output_motion"],
                 d["dof"], d["compliant"], d["solver"], d["summary"], dumps(d)),
            )  # fmt: skip
            con.executemany(
                "INSERT INTO mechanism_functions VALUES (?, ?)",
                [(d["id"], f) for f in d["functions"]],
            )
            aliases = [
                (d["id"], lang, a) for lang in ("en", "fr", "de") for a in d["aliases"][lang]
            ]
            con.executemany("INSERT INTO mechanism_aliases VALUES (?, ?, ?)", aliases)
            con.execute(
                "INSERT INTO mechanisms_fts VALUES (?,?,?,?,?)",
                (
                    d["id"],
                    d["canonical_name"],
                    " ; ".join(a for _, _, a in aliases),
                    d["summary"],
                    "\n".join(d["readme"].values()),
                ),
            )
        con.commit()
        con.execute("VACUUM")
    finally:
        con.close()


def contact_sheets(catalog_doc: dict, report: dict, per_page: int = 30) -> dict[str, str]:
    """HTML pages of animated thumbnails for fast human review, 30 per page, per family."""
    pages: dict[str, str] = {}
    index_rows = []
    style = (
        "body{font:14px/1.4 system-ui,sans-serif;margin:24px;background:#f7f5f0;color:#22262b}"
        "@media(prefers-color-scheme:dark){body{background:#16181c;color:#e7e9ec}a{color:#5aa7ff}}"
        ".grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:14px}"
        "figure{margin:0}img{width:100%;aspect-ratio:1;display:block}figcaption{padding:6px 2px}"
        "code{font-size:12px;opacity:.75}.note{opacity:.75;max-width:70ch}"
    )
    for family in catalog_doc["families"]:
        members = [m for m in catalog_doc["mechanisms"] if m["family"] == family["id"]]
        for page, start in enumerate(range(0, len(members), per_page), 1):
            name = f"{family['id']}-{page}.html"
            cards = "".join(
                f'<figure><a href="../{html.escape(m["links"]["html"])}"><img loading="lazy" src="../{html.escape(m["assets"]["animated_svg"])}" '
                f'alt="{html.escape(m["canonical_name"])}"></a><figcaption><b>{html.escape(m["canonical_name"])}</b><br>'
                f"<code>{html.escape(m['id'])}</code></figcaption></figure>"
                for m in members[start : start + per_page]
            )
            pages[name] = (
                f'<!doctype html><meta charset="utf-8"><title>{html.escape(family["label"])} · contact sheet {page}</title>'
                f"<style>{style}</style><h1>{html.escape(family['label'])} · sheet {page}</h1>"
                f'<p class="note">{html.escape(DISCLAIMER)} Animations are generated from the motion data of this build '
                f"({html.escape(report['catalog_hash'][:19])}…). Checklist per mechanism: motion correct, name correct, text accurate, "
                f'animation design acceptable.</p><div class="grid">{cards}</div>'
            )
            index_rows.append(
                f'<li><a href="{name}">{html.escape(family["label"])} · sheet {page}</a> ({len(members[start : start + per_page])})</li>'
            )
    failed = [m for m in report["mechanisms"] if not m["ready"]]
    failed_html = "".join(
        f"<li><code>{html.escape(m['id'])}</code>: "
        + html.escape("; ".join(f"{f['gate']}: {f['detail']}" for f in m["failures"][:3]))
        + "</li>"
        for m in failed
    )
    pages["index.html"] = (
        f'<!doctype html><meta charset="utf-8"><title>Contact sheets</title><style>{style}</style><h1>Contact sheets</h1>'
        f'<p class="note">{report["counts"]["ready"]} ready of {report["counts"]["total"]} mechanisms.</p><ul>{"".join(index_rows)}</ul>'
        + (f"<h2>Not published (gate failures)</h2><ul>{failed_html}</ul>" if failed else "")
    )
    return pages
