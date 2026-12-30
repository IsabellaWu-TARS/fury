#!/usr/bin/env python3
"""Convert the Fury mascot into brand/fury-icon.png and the Tauri icon set."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageFilter

ROOT = Path(__file__).resolve().parents[1]
SOURCE_CANDIDATES = [
    ROOT / "brand" / "fury-icon-source.jpg",
    Path(
        "/home/ubuntu/.cursor/projects/agent/uploads/"
        "efc780a7625b0a504a5a4435df1201bdab55b339fa04ebe3999945dbad1a87cd_97d6.jpg"
    ),
]
BRAND = ROOT / "brand" / "fury-icon.png"
ICONS = ROOT / "src-tauri" / "icons"
PUBLIC = ROOT / "src" / "assets"


def is_outer_black(rgb: tuple[int, int, int], thresh: int = 18) -> bool:
    return rgb[0] <= thresh and rgb[1] <= thresh and rgb[2] <= thresh


def content_bbox(im: Image.Image) -> tuple[int, int, int, int]:
    px = im.convert("RGB")
    w, h = px.size
    minx, miny, maxx, maxy = w, h, 0, 0
    for y in range(h):
        for x in range(w):
            if not is_outer_black(px.getpixel((x, y))):
                minx = min(minx, x)
                miny = min(miny, y)
                maxx = max(maxx, x)
                maxy = max(maxy, y)
    if maxx < minx:
        return (0, 0, w, h)
    return (minx, miny, maxx + 1, maxy + 1)


def square_crop(im: Image.Image, bbox: tuple[int, int, int, int], pad: int = 8) -> Image.Image:
    minx, miny, maxx, maxy = bbox
    minx = max(0, minx - pad)
    miny = max(0, miny - pad)
    maxx = min(im.width, maxx + pad)
    maxy = min(im.height, maxy + pad)
    cropped = im.crop((minx, miny, maxx, maxy))
    side = max(cropped.width, cropped.height)
    canvas = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    ox = (side - cropped.width) // 2
    oy = (side - cropped.height) // 2
    canvas.paste(cropped.convert("RGBA"), (ox, oy))
    return canvas


def knock_out_outer_black(im: Image.Image) -> Image.Image:
    """Make the canvas outside the rounded-square icon transparent."""
    rgba = im.convert("RGBA")
    w, h = rgba.size
    pixels = rgba.load()
    visited = [[False] * w for _ in range(h)]
    stack = [(0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)]
    while stack:
        x, y = stack.pop()
        if x < 0 or y < 0 or x >= w or y >= h or visited[y][x]:
            continue
        visited[y][x] = True
        r, g, b, a = pixels[x, y]
        if a == 0 or is_outer_black((r, g, b), thresh=22):
            pixels[x, y] = (0, 0, 0, 0)
            stack.extend(((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)))
    return rgba


def fit_icon(im: Image.Image, size: int = 1024, inset: float = 0.04) -> Image.Image:
    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    inner = int(size * (1 - inset * 2))
    scaled = im.resize((inner, inner), Image.Resampling.LANCZOS)
    offset = (size - inner) // 2
    canvas.paste(scaled, (offset, offset), scaled)
    return canvas


def save_png(im: Image.Image, path: Path, size: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    out = im.resize((size, size), Image.Resampling.LANCZOS)
    out.save(path, format="PNG", optimize=True)


def tray_icon(master: Image.Image, size: int = 32) -> Image.Image:
    """Tighter crop of the dragon face so the tray icon stays readable."""
    w, h = master.size
    face = master.crop((int(w * 0.18), int(h * 0.12), int(w * 0.82), int(h * 0.78)))
    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    fitted = face.resize((size, size), Image.Resampling.LANCZOS)
    # Soft circular mask for menu-bar / tray use.
    mask = Image.new("L", (size, size), 0)
    from PIL import ImageDraw

    draw = ImageDraw.Draw(mask)
    draw.ellipse((1, 1, size - 2, size - 2), fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(radius=0.4))
    canvas.paste(fitted, (0, 0), fitted)
    canvas.putalpha(mask)
    return canvas


def write_ico(master: Image.Image, path: Path) -> None:
    sizes = [16, 24, 32, 48, 64, 128, 256]
    work = path.parent / ".ico-src"
    work.mkdir(parents=True, exist_ok=True)
    pngs: list[str] = []
    for size in sizes:
        png = work / f"icon_{size}.png"
        save_png(master, png, size)
        pngs.append(str(png))
    icotool = shutil.which("icotool")
    if icotool:
        subprocess.check_call([icotool, "-c", "-o", str(path), *pngs])
    else:
        images = [Image.open(p).convert("RGBA") for p in pngs]
        images[-1].save(
            path,
            format="ICO",
            sizes=[(s, s) for s in sizes],
            append_images=images[:-1],
        )
    shutil.rmtree(work, ignore_errors=True)


def write_icns(master: Image.Image, dest: Path, work: Path) -> None:
    work.mkdir(parents=True, exist_ok=True)
    pngs = []
    for size in (16, 32, 48, 128, 256, 512, 1024):
        p = work / f"icon_{size}x{size}.png"
        save_png(master, p, size)
        pngs.append(str(p))
    png2icns = shutil.which("png2icns")
    if png2icns:
        subprocess.check_call([png2icns, str(dest), *pngs])
        return
    # Fallback: icnsutils png2icns naming, else copy largest PNG as last resort.
    raise SystemExit("png2icns is required to write icon.icns")


def main() -> int:
    source = next((p for p in SOURCE_CANDIDATES if p.exists()), None)
    if source is None:
        print("No mascot source image found", file=sys.stderr)
        return 1

    raw = Image.open(source).convert("RGBA")
    cropped = square_crop(raw, content_bbox(raw))
    knocked = knock_out_outer_black(cropped)
    master = fit_icon(knocked, 1024, inset=0.02)

    BRAND.parent.mkdir(parents=True, exist_ok=True)
    master.save(BRAND, format="PNG", optimize=True)

    PUBLIC.mkdir(parents=True, exist_ok=True)
    master.save(PUBLIC / "fury-icon.png", format="PNG", optimize=True)
    save_png(master, PUBLIC / "fury-icon-128.png", 128)

    ICONS.mkdir(parents=True, exist_ok=True)
    save_png(master, ICONS / "32x32.png", 32)
    save_png(master, ICONS / "64x64.png", 64)
    save_png(master, ICONS / "128x128.png", 128)
    save_png(master, ICONS / "128x128@2x.png", 256)
    save_png(master, ICONS / "icon.png", 512)
    save_png(master, ICONS / "Square30x30Logo.png", 30)
    save_png(master, ICONS / "Square44x44Logo.png", 44)
    save_png(master, ICONS / "Square71x71Logo.png", 71)
    save_png(master, ICONS / "Square89x89Logo.png", 89)
    save_png(master, ICONS / "Square107x107Logo.png", 107)
    save_png(master, ICONS / "Square142x142Logo.png", 142)
    save_png(master, ICONS / "Square150x150Logo.png", 150)
    save_png(master, ICONS / "Square284x284Logo.png", 284)
    save_png(master, ICONS / "Square310x310Logo.png", 310)
    save_png(master, ICONS / "StoreLogo.png", 50)

    tray = tray_icon(master, 32)
    tray.save(ICONS / "tray.png", format="PNG", optimize=True)
    tray_2x = tray_icon(master, 64)
    tray_2x.save(ICONS / "tray@2x.png", format="PNG", optimize=True)
    tray.save(PUBLIC / "tray.png", format="PNG", optimize=True)

    write_ico(master, ICONS / "icon.ico")
    write_icns(master, ICONS / "icon.icns", ROOT / "src-tauri" / "icons" / ".icns-src")
    shutil.rmtree(ROOT / "src-tauri" / "icons" / ".icns-src", ignore_errors=True)

    print(f"Wrote {BRAND} ({master.size[0]}x{master.size[1]})")
    print(f"Wrote Tauri icons in {ICONS}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
