"""Millimeter-accurate parametric CAD with a pure-Python mesh/CSG engine.

Heavy CAD packages are optional. Fury always writes a valid binary STL plus
OpenSCAD, Fusion 360, and Blender scripts. If OpenSCAD, CadQuery, or Blender
CLI are installed, they can refine the same spec.
"""

from __future__ import annotations

import math
import os
import shutil
import struct
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable


DEFAULT_PITCH_MM = 0.8


@dataclass
class Mesh:
    triangles: list[tuple[tuple[float, float, float], tuple[float, float, float], tuple[float, float, float]]] = field(
        default_factory=list
    )

    def bounds(self) -> dict[str, float]:
        if not self.triangles:
            return {"min_x": 0, "min_y": 0, "min_z": 0, "max_x": 0, "max_y": 0, "max_z": 0}
        xs: list[float] = []
        ys: list[float] = []
        zs: list[float] = []
        for tri in self.triangles:
            for x, y, z in tri:
                xs.append(x)
                ys.append(y)
                zs.append(z)
        return {
            "min_x": min(xs),
            "min_y": min(ys),
            "min_z": min(zs),
            "max_x": max(xs),
            "max_y": max(ys),
            "max_z": max(zs),
            "size_x": max(xs) - min(xs),
            "size_y": max(ys) - min(ys),
            "size_z": max(zs) - min(zs),
        }


@dataclass
class CadResult:
    ok: bool
    kind: str
    stl_path: str
    scad_path: str
    fusion_script_path: str
    blender_script_path: str
    triangle_count: int
    bounds: dict[str, float]
    spec: dict[str, Any]
    engine: str
    notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "kind": self.kind,
            "stl_path": self.stl_path,
            "scad_path": self.scad_path,
            "fusion_script_path": self.fusion_script_path,
            "blender_script_path": self.blender_script_path,
            "triangle_count": self.triangle_count,
            "bounds": self.bounds,
            "spec": self.spec,
            "engine": self.engine,
            "notes": self.notes,
        }


class VoxelSolid:
    """Axis-aligned voxel occupancy grid used for boolean CAD."""

    def __init__(
        self,
        min_corner: tuple[float, float, float],
        max_corner: tuple[float, float, float],
        pitch: float = DEFAULT_PITCH_MM,
    ) -> None:
        self.pitch = float(pitch)
        self.origin = min_corner
        self.nx = max(1, int(math.ceil((max_corner[0] - min_corner[0]) / self.pitch)))
        self.ny = max(1, int(math.ceil((max_corner[1] - min_corner[1]) / self.pitch)))
        self.nz = max(1, int(math.ceil((max_corner[2] - min_corner[2]) / self.pitch)))
        self.occ = bytearray(self.nx * self.ny * self.nz)

    def _index(self, i: int, j: int, k: int) -> int:
        return (k * self.ny + j) * self.nx + i

    def occupied(self, i: int, j: int, k: int) -> bool:
        if i < 0 or j < 0 or k < 0 or i >= self.nx or j >= self.ny or k >= self.nz:
            return False
        return self.occ[self._index(i, j, k)] == 1

    def _center(self, i: int, j: int, k: int) -> tuple[float, float, float]:
        ox, oy, oz = self.origin
        p = self.pitch
        return (ox + (i + 0.5) * p, oy + (j + 0.5) * p, oz + (k + 0.5) * p)

    def fill_rounded_box(
        self,
        xmin: float,
        ymin: float,
        zmin: float,
        xmax: float,
        ymax: float,
        zmax: float,
        radius: float,
        *,
        value: int = 1,
        radius_z: float | None = None,
    ) -> None:
        radius = max(0.0, min(radius, (xmax - xmin) / 2, (ymax - ymin) / 2))
        rz = 0.0 if radius_z is None else max(0.0, min(radius_z, (zmax - zmin) / 2))
        for k in range(self.nz):
            for j in range(self.ny):
                for i in range(self.nx):
                    x, y, z = self._center(i, j, k)
                    if _inside_rounded_box(
                        x, y, z, xmin, ymin, zmin, xmax, ymax, zmax, radius, rz
                    ):
                        self.occ[self._index(i, j, k)] = value

    def fill_box(
        self,
        xmin: float,
        ymin: float,
        zmin: float,
        xmax: float,
        ymax: float,
        zmax: float,
        *,
        value: int = 1,
    ) -> None:
        self.fill_rounded_box(xmin, ymin, zmin, xmax, ymax, zmax, 0.0, value=value)

    def to_mesh(self) -> Mesh:
        mesh = Mesh()
        p = self.pitch
        ox, oy, oz = self.origin
        faces = (
            ((-1, 0, 0), ((0, 0, 0), (0, 1, 0), (0, 1, 1), (0, 0, 1))),
            ((1, 0, 0), ((1, 0, 0), (1, 0, 1), (1, 1, 1), (1, 1, 0))),
            ((0, -1, 0), ((0, 0, 0), (0, 0, 1), (1, 0, 1), (1, 0, 0))),
            ((0, 1, 0), ((0, 1, 0), (1, 1, 0), (1, 1, 1), (0, 1, 1))),
            ((0, 0, -1), ((0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0))),
            ((0, 0, 1), ((0, 0, 1), (0, 1, 1), (1, 1, 1), (1, 0, 1))),
        )
        for k in range(self.nz):
            for j in range(self.ny):
                for i in range(self.nx):
                    if not self.occupied(i, j, k):
                        continue
                    x0 = ox + i * p
                    y0 = oy + j * p
                    z0 = oz + k * p
                    for (di, dj, dk), corners in faces:
                        if self.occupied(i + di, j + dj, k + dk):
                            continue
                        verts = [
                            (x0 + cx * p, y0 + cy * p, z0 + cz * p) for cx, cy, cz in corners
                        ]
                        mesh.triangles.append((verts[0], verts[1], verts[2]))
                        mesh.triangles.append((verts[0], verts[2], verts[3]))
        return mesh


def generate_cad_model(spec: dict[str, Any], output_dir: str | Path | None = None) -> CadResult:
    spec = dict(spec or {})
    kind = str(spec.get("kind") or spec.get("type") or "phone_case")
    out = Path(output_dir or spec.get("output_dir") or _default_output_dir())
    out.mkdir(parents=True, exist_ok=True)
    stem = _safe_stem(str(spec.get("name") or kind))
    pitch = float(spec.get("pitch_mm") or DEFAULT_PITCH_MM)

    if kind in {"phone_case", "case"}:
        mesh, normalized = build_phone_case(spec, pitch=pitch)
    elif kind in {"box_enclosure", "box", "enclosure"}:
        mesh, normalized = build_box_enclosure(spec, pitch=pitch)
    elif kind in {"openscad", "scad"}:
        return _run_custom_script(spec, out, stem, engine="openscad")
    elif kind in {"blender"}:
        return _run_custom_script(spec, out, stem, engine="blender")
    elif kind in {"fusion", "fusion360"}:
        return _run_custom_script(spec, out, stem, engine="fusion")
    else:
        raise ValueError(f"unsupported CAD kind: {kind}")

    stl_path = out / f"{stem}.stl"
    scad_path = out / f"{stem}.scad"
    fusion_path = out / f"{stem}_fusion.py"
    blender_path = out / f"{stem}_blender.py"
    write_binary_stl(stl_path, mesh, name=stem)
    scad_path.write_text(render_openscad(normalized), encoding="utf-8")
    fusion_path.write_text(render_fusion_script(normalized, stl_path), encoding="utf-8")
    blender_path.write_text(render_blender_script(normalized, stl_path), encoding="utf-8")

    engine = "python-csg"
    notes = "Generated with the built-in parametric CSG engine."
    refined = _optional_refine(normalized, scad_path, stl_path)
    if refined:
        engine = refined
        notes = f"Refined with {refined}."
        mesh_info = inspect_stl(stl_path)
    else:
        mesh_info = inspect_stl(stl_path)

    return CadResult(
        ok=mesh_info["ok"],
        kind=normalized["kind"],
        stl_path=str(stl_path),
        scad_path=str(scad_path),
        fusion_script_path=str(fusion_path),
        blender_script_path=str(blender_path),
        triangle_count=int(mesh_info["triangle_count"]),
        bounds=mesh_info["bounds"],
        spec=normalized,
        engine=engine,
        notes=notes,
    )


def build_phone_case(spec: dict[str, Any], pitch: float = DEFAULT_PITCH_MM) -> tuple[Mesh, dict[str, Any]]:
    length = float(spec.get("length") or spec.get("device_length") or 163.4)
    width = float(spec.get("width") or spec.get("device_width") or 78.0)
    thickness = float(spec.get("thickness") or spec.get("device_thickness") or 8.75)
    camera_bump = float(spec.get("camera_bump") or spec.get("camera_bump_extra") or 4.74)
    corner_radius = float(spec.get("corner_radius") or 12.0)
    wall = float(spec.get("wall_thickness") or spec.get("wall") or 1.8)
    clearance = float(spec.get("clearance") or 0.45)
    lip = float(spec.get("bezel_lip") or spec.get("lip") or 1.3)
    lip_height = float(spec.get("lip_height") or 1.4)

    inner_l = length + 2 * clearance
    inner_w = width + 2 * clearance
    inner_h = thickness + camera_bump * 0.35
    outer_l = inner_l + 2 * wall
    outer_w = inner_w + 2 * wall
    outer_h = wall + inner_h + lip_height
    outer_r = min(corner_radius + wall, outer_l / 2 - 0.2, outer_w / 2 - 0.2)

    camera = dict(spec.get("camera_cutout") or {})
    cam_w = float(camera.get("width") or min(38.0, width * 0.48))
    cam_h = float(camera.get("height") or min(42.0, length * 0.26))
    cam_r = float(camera.get("radius") or 8.0)
    cam_margin = float(camera.get("margin") or 6.5)

    button_w = float(spec.get("button_width") or 12.0)
    button_h = float(spec.get("button_height") or 3.2)
    port_w = float(spec.get("port_width") or 12.5)
    port_h = float(spec.get("port_height") or 4.2)

    pad = pitch * 2
    solid = VoxelSolid((-pad, -pad, -pad), (outer_w + pad, outer_l + pad, outer_h + pad), pitch=pitch)
    solid.fill_rounded_box(0, 0, 0, outer_w, outer_l, outer_h, outer_r, value=1, radius_z=0.6)

    # Hollow the interior, leaving the back wall and a front bezel lip.
    cavity_z0 = wall
    cavity_z1 = outer_h + pitch
    inset = wall
    solid.fill_rounded_box(
        inset,
        inset,
        cavity_z0,
        outer_w - inset,
        outer_l - inset,
        cavity_z1,
        max(0.4, outer_r - wall),
        value=0,
        radius_z=0.0,
    )
    # Front lip: keep a thin rim by carving a slightly smaller front opening.
    lip_inset = wall + lip
    solid.fill_rounded_box(
        lip_inset,
        lip_inset,
        outer_h - lip_height,
        outer_w - lip_inset,
        outer_l - lip_inset,
        outer_h + pitch,
        max(0.4, outer_r - lip_inset),
        value=0,
        radius_z=0.0,
    )

    # Camera bump cutout through the back plate, near the top-left of the device.
    cam_x0 = wall + cam_margin
    cam_y0 = outer_l - wall - cam_margin - cam_h
    solid.fill_rounded_box(
        cam_x0,
        cam_y0,
        -pitch,
        cam_x0 + cam_w,
        cam_y0 + cam_h,
        wall + pitch,
        cam_r,
        value=0,
        radius_z=0.0,
    )

    # Side button cutouts.
    btn_z0 = wall + inner_h * 0.42
    btn_z1 = btn_z0 + button_h
    # Left volume / action buttons.
    solid.fill_box(-pitch, outer_l * 0.62, btn_z0, wall + pitch, outer_l * 0.62 + button_w, btn_z1, value=0)
    solid.fill_box(
        -pitch,
        outer_l * 0.62 - button_w - 3.0,
        btn_z0,
        wall + pitch,
        outer_l * 0.62 - 3.0,
        btn_z1,
        value=0,
    )
    # Right power button.
    solid.fill_box(
        outer_w - wall - pitch,
        outer_l * 0.58,
        btn_z0,
        outer_w + pitch,
        outer_l * 0.58 + button_w,
        btn_z1,
        value=0,
    )

    # Bottom USB-C / speaker port.
    port_x0 = (outer_w - port_w) / 2
    port_z0 = wall + max(1.2, inner_h * 0.28)
    solid.fill_box(port_x0, -pitch, port_z0, port_x0 + port_w, wall + pitch, port_z0 + port_h, value=0)

    mesh = solid.to_mesh()
    normalized = {
        "kind": "phone_case",
        "name": spec.get("name") or "phone_case",
        "device": spec.get("device") or "custom",
        "length": length,
        "width": width,
        "thickness": thickness,
        "camera_bump": camera_bump,
        "corner_radius": corner_radius,
        "wall_thickness": wall,
        "clearance": clearance,
        "bezel_lip": lip,
        "lip_height": lip_height,
        "outer_length": outer_l,
        "outer_width": outer_w,
        "outer_height": outer_h,
        "camera_cutout": {"width": cam_w, "height": cam_h, "radius": cam_r, "margin": cam_margin},
        "filament_color": spec.get("filament_color") or spec.get("color") or "black",
        "pitch_mm": pitch,
    }
    return mesh, normalized


def build_box_enclosure(spec: dict[str, Any], pitch: float = DEFAULT_PITCH_MM) -> tuple[Mesh, dict[str, Any]]:
    length = float(spec.get("length") or 60.0)
    width = float(spec.get("width") or 40.0)
    height = float(spec.get("height") or 20.0)
    wall = float(spec.get("wall_thickness") or spec.get("wall") or 2.0)
    radius = float(spec.get("corner_radius") or 3.0)
    pad = pitch * 2
    solid = VoxelSolid((-pad, -pad, -pad), (width + pad, length + pad, height + pad), pitch=pitch)
    solid.fill_rounded_box(0, 0, 0, width, length, height, radius, value=1, radius_z=0.4)
    solid.fill_rounded_box(
        wall,
        wall,
        wall,
        width - wall,
        length - wall,
        height + pitch,
        max(0.2, radius - wall),
        value=0,
        radius_z=0.0,
    )
    mesh = solid.to_mesh()
    normalized = {
        "kind": "box_enclosure",
        "name": spec.get("name") or "box_enclosure",
        "length": length,
        "width": width,
        "height": height,
        "wall_thickness": wall,
        "corner_radius": radius,
        "pitch_mm": pitch,
    }
    return mesh, normalized


def write_binary_stl(path: str | Path, mesh: Mesh, name: str = "fury") -> None:
    path = Path(path)
    header = f"Fury parametric CAD {name}".encode("ascii", "replace")[:80]
    header = header + b"\0" * (80 - len(header))
    with path.open("wb") as handle:
        handle.write(header)
        handle.write(struct.pack("<I", len(mesh.triangles)))
        for v1, v2, v3 in mesh.triangles:
            normal = _normal(v1, v2, v3)
            handle.write(struct.pack("<3f", *normal))
            handle.write(struct.pack("<3f", *v1))
            handle.write(struct.pack("<3f", *v2))
            handle.write(struct.pack("<3f", *v3))
            handle.write(struct.pack("<H", 0))


def inspect_stl(path: str | Path) -> dict[str, Any]:
    path = Path(path)
    data = path.read_bytes()
    if len(data) < 84:
        return {"ok": False, "triangle_count": 0, "bounds": {}, "error": "STL too small"}
    count = struct.unpack_from("<I", data, 80)[0]
    expected = 84 + count * 50
    if count <= 0 or len(data) != expected:
        return {
            "ok": False,
            "triangle_count": count,
            "bounds": {},
            "error": f"invalid binary STL size {len(data)} for {count} triangles",
        }
    xs: list[float] = []
    ys: list[float] = []
    zs: list[float] = []
    offset = 84
    for _ in range(count):
        vals = struct.unpack_from("<12fH", data, offset)
        for i in range(3, 12, 3):
            xs.append(vals[i])
            ys.append(vals[i + 1])
            zs.append(vals[i + 2])
        offset += 50
    bounds = {
        "min_x": min(xs),
        "min_y": min(ys),
        "min_z": min(zs),
        "max_x": max(xs),
        "max_y": max(ys),
        "max_z": max(zs),
        "size_x": max(xs) - min(xs),
        "size_y": max(ys) - min(ys),
        "size_z": max(zs) - min(zs),
    }
    return {
        "ok": True,
        "triangle_count": count,
        "bounds": bounds,
        "bytes": len(data),
        "path": str(path),
    }


def render_openscad(spec: dict[str, Any]) -> str:
    if spec.get("kind") == "box_enclosure":
        return f"""// Fury box enclosure
length = {spec['length']};
width = {spec['width']};
height = {spec['height']};
wall = {spec['wall_thickness']};
radius = {spec['corner_radius']};
module rounded_box(l, w, h, r) {{
  hull() {{
    for (x = [r, w-r], y = [r, l-r])
      translate([x, y, 0]) cylinder(h=h, r=r, $fn=48);
  }}
}}
difference() {{
  rounded_box(length, width, height, radius);
  translate([wall, wall, wall])
    rounded_box(length-2*wall, width-2*wall, height, max(0.4, radius-wall));
}}
"""
    cam = spec.get("camera_cutout") or {}
    return f"""// Fury phone case for {spec.get('device', 'device')}
length = {spec['length']};
width = {spec['width']};
thickness = {spec['thickness']};
wall = {spec['wall_thickness']};
clearance = {spec['clearance']};
lip = {spec['bezel_lip']};
lip_h = {spec['lip_height']};
radius = {spec['corner_radius']};
cam_w = {cam.get('width', 38)};
cam_h = {cam.get('height', 42)};
cam_r = {cam.get('radius', 8)};
outer_l = length + 2*clearance + 2*wall;
outer_w = width + 2*clearance + 2*wall;
outer_h = thickness + wall + lip_h + 1.6;
module rounded_box(l, w, h, r) {{
  hull() {{
    for (x = [r, w-r], y = [r, l-r])
      translate([x, y, 0]) cylinder(h=h, r=r, $fn=64);
  }}
}}
difference() {{
  rounded_box(outer_l, outer_w, outer_h, radius+wall);
  translate([wall, wall, wall])
    rounded_box(length+2*clearance, width+2*clearance, outer_h, radius);
  translate([wall+lip, wall+lip, outer_h-lip_h])
    rounded_box(length+2*clearance-2*lip, width+2*clearance-2*lip, lip_h+1, max(0.6, radius-lip));
  translate([wall+6.5, outer_l-wall-6.5-cam_h, -0.1])
    rounded_box(cam_h, cam_w, wall+0.4, cam_r);
  translate([-0.1, outer_l*0.62, wall+3.2]) cube([wall+0.4, 12, 3.2]);
  translate([-0.1, outer_l*0.62-15, wall+3.2]) cube([wall+0.4, 12, 3.2]);
  translate([outer_w-wall-0.2, outer_l*0.58, wall+3.2]) cube([wall+0.4, 12, 3.2]);
  translate([(outer_w-12.5)/2, -0.1, wall+2.4]) cube([12.5, wall+0.4, 4.2]);
}}
"""


def render_fusion_script(spec: dict[str, Any], stl_path: Path) -> str:
    return f'''# Fusion 360 Python API script generated by Fury
# Device: {spec.get("device", spec.get("kind"))}
# Import the millimeter STL, or rebuild from the parameters below.
import adsk.core, adsk.fusion, traceback

PARAMS = {spec!r}
STL_PATH = r"{stl_path}"

def run(context):
    app = adsk.core.Application.get()
    ui = app.userInterface
    try:
        doc = app.documents.add(adsk.core.DocumentTypes.FusionDesignDocumentType)
        design = adsk.fusion.Design.cast(app.activeProduct)
        root = design.rootComponent
        # Prefer importing the watertight STL Fury already generated.
        import_mgr = app.importManager
        opts = import_mgr.createSTLImportOptions(STL_PATH)
        opts.isValidating = False
        import_mgr.importToTarget(opts, root)
        ui.messageBox("Fury imported " + STL_PATH)
    except Exception:
        ui.messageBox("Fury Fusion script failed:\\n" + traceback.format_exc())
'''


def render_blender_script(spec: dict[str, Any], stl_path: Path) -> str:
    return f'''# Blender Python script generated by Fury
import bpy
SPEC = {spec!r}
STL_PATH = r"{stl_path}"

bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.delete(use_global=False)
bpy.ops.wm.stl_import(filepath=STL_PATH)
bpy.ops.object.shade_smooth()
print("Fury imported", STL_PATH, "spec", SPEC.get("kind"))
'''


def _inside_rounded_box(
    x: float,
    y: float,
    z: float,
    xmin: float,
    ymin: float,
    zmin: float,
    xmax: float,
    ymax: float,
    zmax: float,
    radius: float,
    radius_z: float = 0.0,
) -> bool:
    if x < xmin or x > xmax or y < ymin or y > ymax or z < zmin or z > zmax:
        return False
    if radius <= 0 and radius_z <= 0:
        return True
    cx = min(max(x, xmin + radius), xmax - radius) if radius > 0 else x
    cy = min(max(y, ymin + radius), ymax - radius) if radius > 0 else y
    cz = min(max(z, zmin + radius_z), zmax - radius_z) if radius_z > 0 else z
    dx, dy, dz = x - cx, y - cy, z - cz
    limit = max(radius, radius_z)
    if radius > 0 and radius_z > 0:
        return dx * dx + dy * dy + dz * dz <= limit * limit + 1e-9
    if radius > 0:
        return dx * dx + dy * dy <= radius * radius + 1e-9
    return dz * dz <= radius_z * radius_z + 1e-9


def _normal(
    v1: tuple[float, float, float],
    v2: tuple[float, float, float],
    v3: tuple[float, float, float],
) -> tuple[float, float, float]:
    ax, ay, az = v2[0] - v1[0], v2[1] - v1[1], v2[2] - v1[2]
    bx, by, bz = v3[0] - v1[0], v3[1] - v1[1], v3[2] - v1[2]
    nx, ny, nz = ay * bz - az * by, az * bx - ax * bz, ax * by - ay * bx
    length = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
    return (nx / length, ny / length, nz / length)


def _safe_stem(name: str) -> str:
    cleaned = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in name.strip())
    return cleaned or "fury_model"


def _default_output_dir() -> Path:
    env = os.environ.get("FURY_OUTPUT_DIR")
    if env:
        return Path(env)
    home = Path.home() / "Fury" / "models"
    return home


def _optional_refine(spec: dict[str, Any], scad_path: Path, stl_path: Path) -> str | None:
    if os.environ.get("FURY_CAD_REFINE") != "1":
        return None
    openscad = shutil.which("openscad")
    if openscad:
        try:
            subprocess.run(
                [openscad, "-o", str(stl_path), str(scad_path)],
                check=True,
                capture_output=True,
                timeout=60,
            )
            return "openscad"
        except Exception:
            return None
    return None


def _run_custom_script(spec: dict[str, Any], out: Path, stem: str, engine: str) -> CadResult:
    script = str(spec.get("script") or "")
    if not script.strip():
        raise ValueError(f"{engine} execution requires a script")
    suffix = {"openscad": ".scad", "blender": ".py", "fusion": ".py"}[engine]
    script_path = out / f"{stem}{suffix}"
    script_path.write_text(script, encoding="utf-8")
    stl_path = out / f"{stem}.stl"
    notes = f"Wrote {engine} script."
    ran = False
    if engine == "openscad" and shutil.which("openscad"):
        subprocess.run(["openscad", "-o", str(stl_path), str(script_path)], check=True, timeout=90)
        ran = True
    elif engine == "blender" and shutil.which("blender"):
        subprocess.run(
            ["blender", "--background", "--python", str(script_path)],
            check=True,
            timeout=120,
        )
        ran = True
    if not stl_path.exists():
        # Fall back to a tiny valid placeholder so callers still get an STL path.
        mesh, _ = build_box_enclosure({"length": 10, "width": 10, "height": 10, "pitch_mm": 2.0})
        write_binary_stl(stl_path, mesh, name=stem)
        notes += " CAD CLI was not available; wrote a fallback mesh."
    info = inspect_stl(stl_path)
    return CadResult(
        ok=info["ok"],
        kind=engine,
        stl_path=str(stl_path),
        scad_path=str(script_path if engine == "openscad" else out / f"{stem}.scad"),
        fusion_script_path=str(script_path if engine == "fusion" else out / f"{stem}_fusion.py"),
        blender_script_path=str(script_path if engine == "blender" else out / f"{stem}_blender.py"),
        triangle_count=int(info["triangle_count"]),
        bounds=info["bounds"],
        spec=spec,
        engine=engine if ran else "script-only",
        notes=notes,
    )


def iter_triangles(mesh: Mesh) -> Iterable[tuple]:
    return mesh.triangles
