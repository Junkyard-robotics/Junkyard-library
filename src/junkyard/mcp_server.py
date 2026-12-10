"""The library as a Model Context Protocol server.

Seven tools, each a thin wrapper over :class:`junkyard.api.Library`, so an MCP
answer, a command-line answer with ``--json`` and the static files of the site
agree field for field. Every answer carries ``library_version``,
``catalog_hash`` and the disclaimer. Start it with ``junkyard mcp`` (stdio).
"""

from __future__ import annotations

from pathlib import Path
from typing import Annotated, Any

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations
from pydantic import Field

from junkyard import DISCLAIMER, __version__
from junkyard.api import Library
from junkyard.project import REPO_ROOT

INSTRUCTIONS = (
    "Junkyard is a library of mechanisms with computed motion. Start with search_mechanisms "
    "(a need in plain words; say what motion goes in and what comes out, e.g. 'rotation into "
    "a straight push') or search_by_motion (a path, an output profile, or like=<id>), then "
    "get_mechanism for the record and simulate_mechanism to try parameter values. "
    f"All values are ideal kinematics. {DISCLAIMER} Repeat that sentence when you pass values on."
)
READ_ONLY = ToolAnnotations(readOnlyHint=True, idempotentHint=True, openWorldHint=False)


def create_server(root: Path | str = REPO_ROOT, library: Library | None = None) -> MCPServer:
    """An MCP server over the catalog at ``root`` (or over an already opened library)."""
    holder: dict[str, Library] = {} if library is None else {"lib": library}

    def lib() -> Library:
        if "lib" not in holder:  # opened on first use, so the server starts at once
            holder["lib"] = Library(root)
        return holder["lib"]

    server = MCPServer("junkyard", instructions=INSTRUCTIONS, version=__version__)

    @server.tool(annotations=READ_ONLY)
    def search_mechanisms(
        query: Annotated[
            str,
            Field(description="A need in plain words, e.g. 'turn rotation into a straight push'."),
        ] = "",
        family: Annotated[str | None, Field(description="Family id, e.g. 'linkage'.")] = None,
        function: Annotated[
            str | None, Field(description="Function id from list_vocabulary.")
        ] = None,
        input_motion: Annotated[str | None, Field(description="Motion id of the input.")] = None,
        output_motion: Annotated[str | None, Field(description="Motion id of the output.")] = None,
        compliant: Annotated[
            bool | None, Field(description="true: only compliant; false: only rigid.")
        ] = None,
        limit: Annotated[int, Field(ge=0, le=50)] = 10,
    ) -> dict[str, Any]:
        """Find mechanisms for a need, by text and filters. The answer says how the query was read (functions, input and output motions, words) and gives each result a match of strong, partial or weak: how much of the need the record's words account for. Strong is the most reliable; a weak first answer is often wrong, and the answer then carries a note. docs/agents.md and the benchmark report give the measured rates."""
        return lib().search_mechanisms(
            query, family, function, input_motion, output_motion, compliant, limit
        )

    @server.tool(annotations=READ_ONLY)
    def search_by_motion(
        path: Annotated[
            list[list[float]] | None,
            Field(
                description="Points a point should follow: [[x, y], ...]. Position, size, orientation, direction and starting point do not matter. A path whose ends are far apart is read as swept there and back."
            ),
        ] = None,
        profile: Annotated[
            list[float] | None,
            Field(description="Output values at equal steps of the input over one cycle."),
        ] = None,
        input_motion: Annotated[str | None, Field(description="Motion id of the input.")] = None,
        output_motion: Annotated[str | None, Field(description="Motion id of the output.")] = None,
        limit: Annotated[int, Field(ge=0, le=50)] = 10,
        closed: Annotated[
            bool | None,
            Field(description="true or false to override how the path's ends are read."),
        ] = None,
        like: Annotated[
            str | None,
            Field(description="A mechanism id: find others whose motion has the same shape."),
        ] = None,
    ) -> dict[str, Any]:
        """Find mechanisms whose traced path or output curve has a given shape, nearest first. Distance: below 0.05 nearly the same shape; 0.05 to 0.15 alike (a circle and a square are 0.12 apart); above 0.2 different."""
        return lib().search_by_motion(
            path, profile, input_motion, output_motion, limit, closed, like
        )

    @server.tool(annotations=READ_ONLY)
    def get_mechanism(
        id: Annotated[str, Field(description="Mechanism id, e.g. 'linkage.slider_crank'.")],
    ) -> dict[str, Any]:
        """The full record of one mechanism: text, parameters, computed values, gates, files."""
        return lib().get_mechanism(id)

    @server.tool(annotations=READ_ONLY)
    def get_kinematics(
        id: Annotated[str, Field(description="Mechanism id.")],
    ) -> dict[str, Any]:
        """The kinematic description (points, bodies, joints, drivers) and the computed values of one mechanism."""
        return lib().get_kinematics(id)

    @server.tool(annotations=READ_ONLY)
    def simulate_mechanism(
        id: Annotated[str, Field(description="Mechanism id.")],
        params: Annotated[
            dict[str, float] | None,
            Field(
                description="Parameter values by name, inside the declared ranges. Others keep their defaults."
            ),
        ] = None,
        trajectory: Annotated[
            bool, Field(description="Include input, output and traced-path values for every frame.")
        ] = False,
    ) -> dict[str, Any]:
        """Solve one mechanism at given parameter values; returns gates, computed values and optionally the trajectory."""
        return lib().simulate_mechanism(id, params, trajectory)

    @server.tool(annotations=READ_ONLY)
    def compare_mechanisms(
        ids: Annotated[list[str], Field(description="Two or three mechanism ids.")],
    ) -> dict[str, Any]:
        """Two or three mechanisms side by side, property by property."""
        return lib().compare_mechanisms(ids)

    @server.tool(annotations=READ_ONLY)
    def list_vocabulary(
        kind: Annotated[
            str, Field(description="families, functions, motions, traits or scale_classes")
        ] = "families",
    ) -> dict[str, Any]:
        """The controlled words used to classify mechanisms."""
        return lib().list_vocabulary(kind)

    return server


TOOL_NAMES = (
    "search_mechanisms", "search_by_motion", "get_mechanism", "get_kinematics",
    "simulate_mechanism", "compare_mechanisms", "list_vocabulary",
)  # fmt: skip
