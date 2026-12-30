export const COLS = ["A", "B", "C", "D", "E", "F", "G", "H"] as const;
export const ROWS = [1, 2, 3, 4, 5, 6, 7, 8] as const;

export type GridSpec = {
  width: number;
  height: number;
  cols: number;
  rows: number;
};

export const DEFAULT_GRID: GridSpec = { width: 1920, height: 1080, cols: 8, rows: 8 };

const CELL_RE = /^([A-Ha-h])\s*([1-8])$/;

export function parseCell(label: string): { col: number; row: number } {
  const match = CELL_RE.exec(label.trim());
  if (!match) throw new Error(`invalid grid cell: ${label}`);
  return { col: COLS.indexOf(match[1].toUpperCase() as (typeof COLS)[number]), row: Number(match[2]) - 1 };
}

export function cellLabel(col: number, row: number): string {
  if (col < 0 || col > 7 || row < 0 || row > 7) throw new Error("cell out of range");
  return `${COLS[col]}${row + 1}`;
}

export function allCells(): string[] {
  const cells: string[] = [];
  for (const row of ROWS) {
    for (const col of COLS) cells.push(`${col}${row}`);
  }
  return cells;
}

export function cellCenter(label: string, spec: GridSpec = DEFAULT_GRID): { x: number; y: number } {
  const { col, row } = parseCell(label);
  const cellW = spec.width / spec.cols;
  const cellH = spec.height / spec.rows;
  return {
    x: Math.round(col * cellW + cellW / 2),
    y: Math.round(row * cellH + cellH / 2),
  };
}

export function extractCells(text: string): string[] {
  const found: string[] = [];
  const re = /\b([A-Ha-h])\s*([1-8])\b/g;
  let match: RegExpExecArray | null;
  while ((match = re.exec(text))) {
    found.push(`${match[1].toUpperCase()}${match[2]}`);
  }
  return found;
}
