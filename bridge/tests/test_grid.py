from fury_bridge.grid import GridSpec, all_cells, cell_center, extract_cells, parse_cell


def test_grid_has_64_labeled_cells():
    cells = all_cells()
    assert len(cells) == 64
    assert cells[0] == "A1"
    assert cells[-1] == "H8"
    assert "C4" in cells


def test_cell_centers_land_inside_the_screen():
    spec = GridSpec(1920, 1080)
    x, y = cell_center("A1", spec)
    assert 0 < x < 1920 / 8
    assert 0 < y < 1080 / 8
    cx, cy = cell_center("C4", spec)
    assert 480 < cx < 720
    assert 405 < cy < 540
    hx, hy = cell_center("H8", spec)
    assert hx > 1680
    assert hy > 945


def test_extract_cells_from_spoken_drag():
    assert extract_cells("Drag from C4 to E6") == ["C4", "E6"]
    assert parse_cell("d4") == (3, 3)
