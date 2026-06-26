"""Tests for the pure view-layout geometry (no Creo session required)."""

from creo_mcp.layout import point, standard_view_layout


def test_point_is_2d_with_zero_z():
    assert point(1, 2) == {"x": 1.0, "y": 2.0, "z": 0.0}


def test_default_layout_has_four_views():
    views = standard_view_layout()
    names = [v.name for v in views]
    assert names == ["FRONT", "TOP", "RIGHT", "ISO"]


def test_front_is_general_at_base_point():
    front = standard_view_layout(base_x=5.0, base_y=2.0)[0]
    assert front.kind == "general"
    assert front.orientation_or_parent == "FRONT"
    assert front.point == {"x": 5.0, "y": 2.0, "z": 0.0}


def test_third_angle_projection_offsets():
    views = {v.name: v for v in standard_view_layout(spacing=6.0)}
    # TOP is projected above the front view (positive y, x == 0).
    assert views["TOP"].kind == "projection"
    assert views["TOP"].orientation_or_parent == "FRONT"
    assert views["TOP"].point == {"x": 0.0, "y": 6.0, "z": 0.0}
    # RIGHT is projected to the right (positive x, y == 0).
    assert views["RIGHT"].point == {"x": 6.0, "y": 0.0, "z": 0.0}


def test_iso_uses_iso_orientation_and_is_general():
    iso = {v.name: v for v in standard_view_layout()}["ISO"]
    assert iso.kind == "general"
    assert iso.orientation_or_parent == "Default Orientation"


def test_views_can_be_disabled():
    views = standard_view_layout(include_top=False, include_iso=False)
    assert [v.name for v in views] == ["FRONT", "RIGHT"]


def test_custom_front_orientation():
    front = standard_view_layout(front_orientation="BACK")[0]
    assert front.orientation_or_parent == "BACK"
