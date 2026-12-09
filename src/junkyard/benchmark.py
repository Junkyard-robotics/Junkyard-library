"""Need-to-mechanism benchmark: does a need written in plain words find the right mechanism?

Each question has a need and the ids that answer it. A question counts as
answered when one of those ids is among the first results of
``search_mechanisms``. Questions whose expected mechanisms are not in the
catalog yet are skipped and counted, so the file can run ahead of the library.
The report is a measure of the search, not of any mechanism.
"""

from __future__ import annotations

import json
from pathlib import Path

import yaml

from junkyard.api import Library


def run(library: Library, questions_file: Path) -> dict:
    questions = yaml.safe_load(Path(questions_file).read_text(encoding="utf-8"))["questions"]
    rows = []
    for n, q in enumerate(questions, 1):
        expected = [library.catalog.resolve_id(i) or i for i in q["expect"]]
        known = [i for i in expected if i in library.documents]
        if not known:
            rows.append({"n": n, "need": q["need"], "expect": expected, "skipped": True})
            continue
        found = [r["id"] for r in library.search_mechanisms(q["need"], limit=10)["results"]]
        rank = next((k for k, mid in enumerate(found, 1) if mid in known), None)
        rows.append(
            {
                "n": n,
                "need": q["need"],
                "expect": expected,
                "skipped": False,
                "rank": rank,
                "first_three": found[:3],
            }
        )
    asked = [r for r in rows if not r["skipped"]]

    def share(limit: int) -> float:
        hits = sum(1 for r in asked if r["rank"] is not None and r["rank"] <= limit)
        return round(100 * hits / len(asked), 1) if asked else 0.0

    return library.envelope | {
        "summary": {
            "question_count": len(rows),
            "asked_count": len(asked),
            "skipped_count": len(rows) - len(asked),
            "top1_percent": share(1),
            "top3_percent": share(3),
            "top10_percent": share(10),
        },
        "questions": rows,
    }


def write_report(report: dict, folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "benchmark-report.json").write_text(
        json.dumps(report, indent=1, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    s = report["summary"]
    lines = [
        "# Need-to-mechanism benchmark",
        "",
        f"{report['disclaimer']} This report measures the text search only.",
        "",
        f"- Questions: {s['question_count']} ({s['asked_count']} asked, {s['skipped_count']} skipped because the expected mechanism is not built yet)",
        f"- Expected mechanism is the first answer: {s['top1_percent']} %",
        f"- In the first three: {s['top3_percent']} %",
        f"- In the first ten: {s['top10_percent']} %",
        f"- Catalog: `{report['catalog_hash']}`",
        "",
        "## Questions not answered in the first three",
        "",
        "| # | Need | Expected | First three answers |",
        "|---|---|---|---|",
    ]
    for r in report["questions"]:
        if not r["skipped"] and (r["rank"] is None or r["rank"] > 3):
            lines.append(
                f"| {r['n']} | {r['need']} | {', '.join(r['expect'])} | {', '.join(r['first_three']) or 'none'} |"
            )
    (folder / "benchmark-report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
