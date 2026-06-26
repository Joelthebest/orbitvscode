"""Pure geometry helpers for laying out standard orthographic drawing views.

This module has no Creo/CREOSON dependency so it can be unit-tested without a
running Creo session.  A "standard" engineering drawing of a part is built
from a base (general) view plus orthographic projections and an isometric:

    third-angle projection (ANSI / default in North America)

        TOP
         |
    -- FRONT -- RIGHT            ISO (upper-right)

The base FRONT view is a *general* view placed at an absolute point on the
sheet.  TOP and RIGHT are *projection* views whose points are offsets relative
to the FRONT view (top above, right to the right -> third angle).  The
isometric is a separate general view placed in the upper-right of the sheet.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional


@dataclass
class ViewPlacement:
    """A single view to add to a drawing."""

    name: str
    kind: str  # "general" or "projection"
    # general -> saved model orientation name; projection -> parent view name
    orientation_or_parent: str
    point: dict  # {"x":.., "y":.., "z":0.0}; absolute for general, relative for projection
    scale: Optional[float] = None


def point(x: float, y: float) -> dict:
    """Build a CREOSON 2-D drawing point (z is always 0)."""
    return {"x": float(x), "y": float(y), "z": 0.0}


def standard_view_layout(
    base_x: float = 4.0,
    base_y: float = 3.0,
    spacing: float = 4.0,
    front_orientation: str = "FRONT",
    include_top: bool = True,
    include_right: bool = True,
    include_iso: bool = True,
    iso_orientation: str = "Default Orientation",
    scale: Optional[float] = None,
) -> List[ViewPlacement]:
    """Return the placements for a third-angle standard-view drawing.

    Coordinates are in the drawing's units (inches or millimetres depending on
    the template), so ``base_x``/``base_y``/``spacing`` may need adjusting for
    the sheet size in use.
    """
    views: List[ViewPlacement] = [
        ViewPlacement("FRONT", "general", front_orientation, point(base_x, base_y), scale)
    ]
    if include_top:
        # Above the front view -> third-angle top.
        views.append(ViewPlacement("TOP", "projection", "FRONT", point(0.0, spacing)))
    if include_right:
        # To the right of the front view -> third-angle right.
        views.append(ViewPlacement("RIGHT", "projection", "FRONT", point(spacing, 0.0)))
    if include_iso:
        views.append(
            ViewPlacement(
                "ISO",
                "general",
                iso_orientation,
                point(base_x + spacing, base_y + spacing),
                scale,
            )
        )
    return views
