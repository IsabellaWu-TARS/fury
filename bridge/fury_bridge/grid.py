"""Screen coordinate grid labeled A1–H8 for hands-free pointing."""

from __future__ import annotations

import re
from dataclasses import dataclass

COLS = "ABCDEFGH"
ROWS = range(1, 9)
CELL_RE = re.compile(r"\b([A-Ha-h])\s*([1-8])\b")


@dataclass(frozen=True)
class GridSpec:
    width: int = 1920
    height: int = 1080
    cols: int = 8
    rows: int = 8

    def cell_size(self) -> tuple[float, float]:
        return self.width / self.cols, self.height / self.rows


def parse_cell(label: str) -> tuple[int, int]:
    match = CELL_RE.fullmatch(label.strip())
    if not match:
        raise ValueError(f"invalid grid cell: {label}")
    col = COLS.index(match.group(1).upper())
    row = int(match.group(2)) - 1
    return col, row


def cell_center(label: str, spec: GridSpec | None = None) -> tuple[int, int]:
    spec = spec or GridSpec()
    col, row = parse_cell(label)
    cell_w, cell_h = spec.cell_size()
    x = int(col * cell_w + cell_w / 2)
    y = int(row * cell_h + cell_h / 2)
    return x, y


def cell_label(col: int, row: int) -> str:
    if not (0 <= col < 8 and 0 <= row < 8):
        raise ValueError("cell out of range")
    return f"{COLS[col]}{row + 1}"


def all_cells() -> list[str]:
    return [cell_label(c, r) for r in range(8) for c in range(8)]


def extract_cells(text: str) -> list[str]:
    return [f"{m.group(1).upper()}{m.group(2)}" for m in CELL_RE.finditer(text)]


def resolve_point(value: object, spec: GridSpec | None = None) -> tuple[int, int]:
    """Accept pixel ints or a grid label such as C4."""
    spec = spec or GridSpec()
    if isinstance(value, str) and CELL_RE.fullmatch(value.strip()):
        return cell_center(value, spec)
    if isinstance(value, (int, float)):
        return int(value), int(value)
    raise ValueError(f"cannot resolve point: {value!r}")


def resolve_xy(
    x: object, y: object | None = None, spec: GridSpec | None = None
) -> tuple[int, int]:
    spec = spec or GridSpec()
    if isinstance(x, str) and y is None:
        return cell_center(x, spec)
    if isinstance(x, str) and CELL_RE.fullmatch(str(x).strip()) and y in (None, ""):
        return cell_center(str(x), spec)
    if isinstance(x, str) and CELL_RE.fullmatch(x.strip()) and isinstance(y, str) and not y:
        return cell_center(x, spec)
    if isinstance(x, str) and CELL_RE.fullmatch(x.strip()):
        return cell_center(x, spec)
    return int(x), int(y)  # type: ignore[arg-type]
