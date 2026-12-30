from pathlib import Path

from fury_bridge.cad_engine import generate_cad_model, inspect_stl


def test_phone_case_stl_is_valid_binary_with_expected_size(tmp_path: Path):
    result = generate_cad_model(
        {
            "kind": "phone_case",
            "name": "iphone_18_pro_max_case",
            "device": "iPhone 18 Pro Max",
            "length": 163.4,
            "width": 78.0,
            "thickness": 8.75,
            "pitch_mm": 1.2,
        },
        output_dir=tmp_path,
    )
    info = inspect_stl(result.stl_path)
    assert result.ok
    assert info["ok"]
    assert info["triangle_count"] > 1000
    assert info["bytes"] == 84 + info["triangle_count"] * 50
    bounds = info["bounds"]
    # Outer case is device size plus clearance and walls.
    assert 78.0 < bounds["size_x"] < 90.0
    assert 163.4 < bounds["size_y"] < 176.0
    assert bounds["size_z"] > 8.75
    assert Path(result.scad_path).read_text(encoding="utf-8").startswith("// Fury phone case")
    assert "163.4" in Path(result.scad_path).read_text(encoding="utf-8")
    assert Path(result.fusion_script_path).exists()
    assert Path(result.blender_script_path).exists()
    assert Path(result.stl_path).stat().st_size > 84


def test_box_enclosure_matches_requested_dimensions(tmp_path: Path):
    result = generate_cad_model(
        {
            "kind": "box_enclosure",
            "length": 40.0,
            "width": 30.0,
            "height": 16.0,
            "pitch_mm": 1.0,
        },
        output_dir=tmp_path,
    )
    bounds = result.bounds
    assert result.triangle_count > 100
    assert abs(bounds["size_x"] - 30.0) <= 1.1
    assert abs(bounds["size_y"] - 40.0) <= 1.1
    assert abs(bounds["size_z"] - 16.0) <= 1.1
