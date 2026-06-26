"""MCP server exposing Creo Parametric drawing tools.

Run with ``creo-mcp`` (console script) or ``python -m creo_mcp``.  The server
speaks MCP over stdio so it can be launched directly by Claude Desktop, Claude
Code, or any other MCP client.
"""

from __future__ import annotations

import functools
import json
from typing import List, Optional

from mcp.server.fastmcp import FastMCP

from . import connection, layout
from .connection import CreosonError, call

mcp = FastMCP("creo")


def creo_tool(func):
    """Wrap a tool so Creo/CREOSON failures are returned as readable text.

    Returning a clear ``Error: ...`` string (rather than raising) lets the
    assistant read the problem and recover — e.g. start CREOSON, open the part,
    or pick a valid view orientation — instead of seeing an opaque traceback.
    """

    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        try:
            return func(*args, **kwargs)
        except CreosonError as exc:
            return f"Error: {exc}"
        except ConnectionError as exc:
            return f"Error: cannot reach CREOSON ({exc})."
        except Exception as exc:  # pragma: no cover - defensive catch-all
            return f"Unexpected error: {type(exc).__name__}: {exc}"

    return wrapper


def _pretty(value) -> str:
    return json.dumps(value, indent=2, default=str)


# --------------------------------------------------------------------------- #
# Connection / session
# --------------------------------------------------------------------------- #


@mcp.tool()
@creo_tool
def check_creo_connection() -> str:
    """Check that CREOSON is reachable and report whether Creo is running.

    Call this first when something is not working. A successful result means
    the MCP server can talk to CREOSON; ``creo_running`` tells you whether a
    Creo Parametric session is currently attached.
    """
    client = connection.get_client()
    running = client.is_creo_running()
    return (
        f"Connected to CREOSON at {client.server} (session {client.sessionId}). "
        f"Creo running: {running}."
    )


@mcp.tool()
@creo_tool
def reconnect() -> str:
    """Force a fresh CREOSON connection (use after restarting Creo/CREOSON)."""
    connection.reset_client()
    client = connection.get_client(force_reconnect=True)
    return f"Reconnected to CREOSON (session {client.sessionId})."


# --------------------------------------------------------------------------- #
# Workspace / files
# --------------------------------------------------------------------------- #


@mcp.tool()
@creo_tool
def set_working_directory(path: str) -> str:
    """Set Creo's working directory.

    This is the folder Creo opens files from and saves exports to, so set it to
    where your parts live before opening models or exporting drawings.
    """
    new_dir = call("creo_cd", path)
    return f"Working directory set to: {new_dir}"


@mcp.tool()
@creo_tool
def get_working_directory() -> str:
    """Return Creo's current working directory."""
    return f"Working directory: {call('creo_pwd')}"


@mcp.tool()
@creo_tool
def list_files(pattern: str = "*.prt") -> str:
    """List files in Creo's working directory matching a pattern.

    Examples: ``*.prt`` (parts), ``*.asm`` (assemblies), ``*.drw`` (drawings),
    ``*.drw`` / ``*.frm`` (drawing templates/formats), ``*`` (everything).
    """
    files = call("creo_list_files", pattern) or []
    if not files:
        return f"No files matching '{pattern}' in {call('creo_pwd')}."
    listing = "\n".join(f"  - {name}" for name in files)
    return f"{len(files)} file(s) matching '{pattern}':\n{listing}"


@mcp.tool()
@creo_tool
def open_model(
    file_name: str,
    dirname: Optional[str] = None,
    new_window: bool = False,
) -> str:
    """Open a part (.prt), assembly (.asm) or drawing (.drw) in Creo.

    ``dirname`` defaults to Creo's working directory. The opened model becomes
    the active model, which most other tools act on by default.
    """
    result = call("file_open", file_name, dirname=dirname, new_window=new_window)
    return f"Opened {file_name}.\n{_pretty(result)}"


@mcp.tool()
@creo_tool
def get_active_model() -> str:
    """Return the model that is currently active in Creo (or note none)."""
    active = call("file_get_active")
    if not active:
        return "No model is currently active in Creo."
    return f"Active model:\n{_pretty(active)}"


@mcp.tool()
@creo_tool
def save_model(file_name: Optional[str] = None) -> str:
    """Save a model to disk. Defaults to the active model.

    Saving a part also persists any drawing parameters set on it; save the
    drawing (e.g. ``part.drw``) to persist the drawing itself.
    """
    call("file_save", file_name)
    return f"Saved {file_name or 'active model'}."


# --------------------------------------------------------------------------- #
# Saved orientations (needed to pick valid view orientations)
# --------------------------------------------------------------------------- #


@mcp.tool()
@creo_tool
def list_saved_views(file_name: Optional[str] = None) -> str:
    """List the saved view orientations available in a model.

    Use this to discover valid orientation names (e.g. FRONT, TOP, RIGHT,
    "Default Orientation") before adding general views or creating a standard
    drawing. Defaults to the active model.
    """
    views = call("view_list", file_=file_name)
    if not views:
        return "No saved views found on the model."
    return f"Saved views:\n{_pretty(views)}"


# --------------------------------------------------------------------------- #
# Drawings
# --------------------------------------------------------------------------- #


@mcp.tool()
@creo_tool
def create_drawing(
    template: str,
    model: Optional[str] = None,
    drawing_name: Optional[str] = None,
    scale: float = 1.0,
    display: bool = True,
) -> str:
    """Create a new, empty drawing for a part from a drawing template.

    ``template`` is the name of a Creo drawing template/format (a ``.drw`` file
    on Creo's drawing-template search path), e.g. ``a_drawing`` or a company
    title-block template. ``model`` defaults to the active model; ``drawing_name``
    defaults to a name derived from the model. Add views afterwards with
    ``add_general_view`` / ``add_projection_view``, or use
    ``create_part_drawing`` to do it all in one step.
    """
    name = call(
        "drawing_create",
        template,
        model=model,
        drawing=drawing_name,
        scale=scale,
        display=display,
        activate=True,
    )
    return f"Created drawing '{name}' from template '{template}'."


@mcp.tool()
@creo_tool
def add_general_view(
    orientation: str,
    x: float,
    y: float,
    scale: Optional[float] = None,
    view_name: Optional[str] = None,
    sheet: Optional[int] = None,
    drawing: Optional[str] = None,
) -> str:
    """Add a general (base) view to a drawing at an absolute sheet point.

    ``orientation`` must be a saved view name in the model (see
    ``list_saved_views``), e.g. FRONT or "Default Orientation" for an isometric.
    ``x``/``y`` are in the drawing's units. Defaults act on the active drawing
    and its current sheet.
    """
    call(
        "drawing_create_gen_view",
        orientation,
        layout.point(x, y),
        drawing=drawing,
        view=view_name,
        sheet=sheet,
        scale=scale,
    )
    return f"Added general view '{view_name or orientation}' at ({x}, {y})."


@mcp.tool()
@creo_tool
def add_projection_view(
    parent_view: str,
    x: float,
    y: float,
    view_name: Optional[str] = None,
    drawing: Optional[str] = None,
) -> str:
    """Add a projection view derived from an existing parent view.

    ``x``/``y`` are offsets *relative to the parent view*. Specify only one of
    them (the other 0) to get a clean orthographic projection: positive ``y``
    projects above (top), positive ``x`` projects to the right.
    """
    call(
        "drawing_create_proj_view",
        parent_view,
        layout.point(x, y),
        drawing=drawing,
        view=view_name,
    )
    target = "above" if y and not x else "right of" if x and not y else "from"
    return f"Added projection view '{view_name or 'auto'}' {target} '{parent_view}'."


@mcp.tool()
@creo_tool
def create_part_drawing(
    template: str,
    model: Optional[str] = None,
    drawing_name: Optional[str] = None,
    sheet_scale: float = 1.0,
    front_orientation: str = "FRONT",
    include_top: bool = True,
    include_right: bool = True,
    include_iso: bool = True,
    iso_orientation: str = "Default Orientation",
    base_x: float = 4.0,
    base_y: float = 3.0,
    spacing: float = 4.0,
) -> str:
    """Create a complete part drawing with standard views in one step.

    This is the high-level entry point. It creates a drawing from ``template``
    for ``model`` (default: the active model), then lays out third-angle
    standard views: a FRONT base view plus optional TOP and RIGHT projections
    and an isometric.

    The orientation names must exist as saved views in the model — call
    ``list_saved_views`` first if unsure. ``base_x``/``base_y``/``spacing`` are
    in the drawing's units and may need tuning for the sheet size; if views
    overlap or fall off the sheet, increase ``spacing`` or adjust the base point.
    Returns a summary plus the resulting view list.
    """
    name = call(
        "drawing_create",
        template,
        model=model,
        drawing=drawing_name,
        scale=sheet_scale,
        display=True,
        activate=True,
    )

    placements = layout.standard_view_layout(
        base_x=base_x,
        base_y=base_y,
        spacing=spacing,
        front_orientation=front_orientation,
        include_top=include_top,
        include_right=include_right,
        include_iso=include_iso,
        iso_orientation=iso_orientation,
    )

    added: List[str] = []
    warnings: List[str] = []
    for view in placements:
        try:
            if view.kind == "general":
                call(
                    "drawing_create_gen_view",
                    view.orientation_or_parent,
                    view.point,
                    drawing=name,
                    view=view.name,
                    scale=view.scale,
                )
            else:
                call(
                    "drawing_create_proj_view",
                    view.orientation_or_parent,
                    view.point,
                    drawing=name,
                    view=view.name,
                )
            added.append(view.name)
        except CreosonError as exc:
            warnings.append(f"{view.name}: {exc}")

    try:
        call("drawing_regenerate", name)
    except CreosonError as exc:
        warnings.append(f"regenerate: {exc}")

    lines = [f"Created drawing '{name}' from template '{template}'."]
    lines.append(f"Added views: {', '.join(added) if added else '(none)'}.")
    if warnings:
        lines.append("Warnings:")
        lines.extend(f"  - {w}" for w in warnings)
        lines.append(
            "Tip: if a view failed, check the orientation name with "
            "list_saved_views, or increase 'spacing' if placement was rejected."
        )
    return "\n".join(lines)


@mcp.tool()
@creo_tool
def list_drawing_views(drawing: Optional[str] = None) -> str:
    """List the views on a drawing. Defaults to the active drawing."""
    views = call("drawing_list_views", drawing=drawing) or []
    if not views:
        return "No views found on the drawing."
    listing = "\n".join(f"  - {v}" for v in views)
    return f"{len(views)} view(s):\n{listing}"


@mcp.tool()
@creo_tool
def set_view_scale(
    scale: float,
    view: Optional[str] = None,
    drawing: Optional[str] = None,
) -> str:
    """Set the scale of one or more drawing views.

    ``view`` accepts wildcards (e.g. ``*``); omit it to scale every view.
    """
    result = call("drawing_scale_view", scale, view=view, drawing=drawing)
    return f"Set scale {scale} on view(s).\n{_pretty(result)}"


@mcp.tool()
@creo_tool
def add_sheet(drawing: Optional[str] = None) -> str:
    """Add a new sheet to the end of a drawing. Defaults to the active drawing."""
    call("drawing_add_sheet", drawing=drawing)
    count = call("drawing_get_num_sheets", drawing=drawing)
    return f"Added a sheet. Drawing now has {count} sheet(s)."


@mcp.tool()
@creo_tool
def regenerate_drawing(drawing: Optional[str] = None) -> str:
    """Regenerate a drawing so views reflect the latest model geometry."""
    call("drawing_regenerate", drawing)
    return f"Regenerated {drawing or 'active drawing'}."


# --------------------------------------------------------------------------- #
# Parameters (title-block fields, etc.)
# --------------------------------------------------------------------------- #


@mcp.tool()
@creo_tool
def set_parameter(
    name: str,
    value: str,
    value_type: str = "STRING",
    file_name: Optional[str] = None,
) -> str:
    """Set a model parameter, e.g. to fill a title block.

    ``value_type`` is one of STRING, DOUBLE, INTEGER, BOOL, NOTE. Defaults to
    the active model. Drawing title blocks usually read parameters from the
    *part* (e.g. DESCRIPTION, MATERIAL), so set them on the part, then
    regenerate the drawing.
    """
    typed_value: object = value
    if value_type == "DOUBLE":
        typed_value = float(value)
    elif value_type == "INTEGER":
        typed_value = int(value)
    elif value_type == "BOOL":
        typed_value = str(value).strip().lower() in {"1", "true", "yes", "y"}
    call("parameter_set", name, value=typed_value, file_=file_name, type_=value_type)
    return f"Set parameter {name} = {value} ({value_type})."


@mcp.tool()
@creo_tool
def list_parameters(file_name: Optional[str] = None) -> str:
    """List parameters and their values for a model. Defaults to the active model."""
    params = call("parameter_list", file_=file_name)
    if not params:
        return "No parameters found."
    return _pretty(params)


# --------------------------------------------------------------------------- #
# Export
# --------------------------------------------------------------------------- #


@mcp.tool()
@creo_tool
def export_pdf(
    file_name: Optional[str] = None,
    output_name: Optional[str] = None,
    dirname: Optional[str] = None,
) -> str:
    """Export a drawing (or model) to PDF.

    Defaults to the active model, the model name for the output file, and
    Creo's working directory for the destination. For multi-sheet drawings all
    sheets are exported.
    """
    result = call(
        "interface_export_pdf",
        file_=file_name,
        filename=output_name,
        dirname=dirname,
        use_drawing_settings=True,
    )
    return f"Exported PDF.\n{_pretty(result)}"


def main() -> None:
    """Console-script / module entry point: run the MCP server over stdio."""
    mcp.run()


if __name__ == "__main__":
    main()
