#!/usr/bin/env python3
"""Generate the Bitcoin Listings favicon set from the header mark (icon.svg).

The mark is the orange rounded square (#F7931A, rx=8 on a 32 viewBox) with a
dark B (#1A1200, font-size 18, baseline y=23, weight 800). This script
instantiates Noto Sans at weight 800 — the family this box resolves for the
SVG's ui-sans-serif / system-ui stack — and rasterises with PIL (zero AI).

Writes:
  favicon.ico      16, 32 and 48 px (PNG payloads, with alpha)
  icon.png         512 px (also copied as icon-512.png)
  icon-192.png     192 px, for the web manifest
  apple-icon.png   180 px RGB, no transparency
  favicon-32.png   32 px PNG, used to refresh public/favicon.png

Usage:
  python3 tools/generate_favicon.py --out /tmp/bls-favicon-out
"""
from __future__ import annotations

import argparse
import io
import struct
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ORANGE = (247, 147, 26, 255)  # #F7931A
INK = (26, 18, 0, 255)        # #1A1200
RX_RATIO = 8 / 32
FONT_RATIO = 18 / 32
BASELINE_RATIO = 23 / 32

NOTO_CANDIDATES = [
    Path("/usr/share/fonts/truetype/sand-box/google/Noto Sans/NotoSans-VariableFont_wdth,wght.ttf"),
    Path("/usr/share/fonts/truetype/noto/NotoSans-VariableFont_wdth,wght.ttf"),
]


def find_noto_variable() -> Path:
    for p in NOTO_CANDIDATES:
        if p.is_file():
            return p
    try:
        out = subprocess.check_output(
            ["fc-list", "Noto Sans:style=ExtraBold", "file"], text=True
        )
    except Exception as e:
        raise SystemExit(f"Noto Sans variable font not found: {e}")
    for line in out.splitlines():
        path = line.split(":")[0].strip()
        if path and Path(path).is_file():
            return Path(path)
    raise SystemExit("Noto Sans variable font not found on this box")


def instantiate_extrabold(var_path: Path, dest: Path) -> Path:
    from fontTools.ttLib import TTFont
    from fontTools.varLib.instancer import instantiateVariableFont

    font = TTFont(str(var_path))
    axes: dict[str, float] = {}
    fvar = font.get("fvar")
    if fvar is not None:
        names = {a.axisTag for a in fvar.axes}
        if "wght" in names:
            axes["wght"] = 800
        if "wdth" in names:
            axes["wdth"] = 100
    inst = instantiateVariableFont(font, axes)
    dest.parent.mkdir(parents=True, exist_ok=True)
    inst.save(str(dest))
    return dest


def _supersample(size: int) -> int:
    if size <= 48:
        return 16
    if size <= 192:
        return 8
    return 4


def render_mark(size: int, font_path: Path, *, opaque: bool) -> Image.Image:
    """Rasterise the mark. Opaque=True for the Apple icon (no transparency)."""
    s = size * _supersample(size)
    rx = RX_RATIO * s
    face = ImageFont.truetype(str(font_path), size=FONT_RATIO * s)
    # Draw the tile fully opaque, then downscale a coverage mask separately.
    # BOX averaging stays inside the ink/orange gamut (no Lanczos halos).
    img = Image.new("RGBA", (s, s), ORANGE)
    ImageDraw.Draw(img).text(
        (s / 2, BASELINE_RATIO * s), "B", font=face, fill=INK, anchor="ms"
    )
    mask = Image.new("L", (s, s), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, s - 1, s - 1], radius=rx, fill=255)
    img_s = img.resize((size, size), Image.Resampling.BOX)
    if opaque:
        return img_s.convert("RGB")
    m_s = mask.resize((size, size), Image.Resampling.BOX)
    img_s.putalpha(m_s)
    px = img_s.load()
    for y in range(size):
        for x in range(size):
            r, g, b, a = px[x, y]
            if a == 0:
                px[x, y] = (0, 0, 0, 0)
    return img_s


def save_ico(path: Path, images: list[Image.Image]) -> None:
    """Multi-size ICO with PNG payloads (alpha-capable, Vista+ / all browsers)."""
    count = len(images)
    offset = 6 + 16 * count
    entries: list[tuple[int, int, int, int]] = []
    payloads: list[bytes] = []
    for im in images:
        if im.mode != "RGBA":
            im = im.convert("RGBA")
        buf = io.BytesIO()
        im.save(buf, format="PNG")
        data = buf.getvalue()
        w, h = im.size
        entries.append((w, h, len(data), offset))
        payloads.append(data)
        offset += len(data)
    out = bytearray()
    out += struct.pack("<HHH", 0, 1, count)
    for w, h, nbytes, off in entries:
        out += struct.pack(
            "<BBBBHHII",
            w if w < 256 else 0,
            h if h < 256 else 0,
            0,
            0,
            1,
            32,
            nbytes,
            off,
        )
    for p in payloads:
        out += p
    path.write_bytes(bytes(out))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True, help="Directory to write the icon files into")
    args = ap.parse_args()
    out: Path = args.out
    out.mkdir(parents=True, exist_ok=True)

    var_font = find_noto_variable()
    static = Path("/tmp/bls-favicon-fonts/NotoSans-ExtraBold.ttf")
    instantiate_extrabold(var_font, static)
    print(f"font: {var_font} -> {static} (wght=800)", file=sys.stderr)

    ico16 = render_mark(16, static, opaque=False)
    ico32 = render_mark(32, static, opaque=False)
    ico48 = render_mark(48, static, opaque=False)
    icon192 = render_mark(192, static, opaque=False)
    icon512 = render_mark(512, static, opaque=False)
    apple180 = render_mark(180, static, opaque=True)

    save_ico(out / "favicon.ico", [ico16, ico32, ico48])
    icon512.save(out / "icon.png", format="PNG", optimize=True)
    icon512.save(out / "icon-512.png", format="PNG", optimize=True)
    icon192.save(out / "icon-192.png", format="PNG", optimize=True)
    apple180.save(out / "apple-icon.png", format="PNG", optimize=True)
    ico32.save(out / "favicon-32.png", format="PNG", optimize=True)

    from PIL import IcoImagePlugin

    with open(out / "favicon.ico", "rb") as fh:
        sizes = set(IcoImagePlugin.IcoFile(fh).sizes())
    print(f"ico sizes: {sorted(sizes)} bytes={(out / 'favicon.ico').stat().st_size}", file=sys.stderr)
    if sizes != {(16, 16), (32, 32), (48, 48)}:
        raise SystemExit(f"unexpected ico sizes: {sizes}")

    apple = Image.open(out / "apple-icon.png")
    if apple.mode not in ("RGB", "L") or apple.size != (180, 180):
        raise SystemExit(f"apple-icon {apple.mode} {apple.size}")
    if Image.open(out / "icon.png").size != (512, 512):
        raise SystemExit("icon.png is not 512")
    im = Image.open(out / "icon.png").convert("RGBA")
    tl, mid = im.getpixel((0, 0)), im.getpixel((256, 256))
    print(f"icon.png corner={tl} mid={mid}", file=sys.stderr)
    if tl[3] != 0:
        raise SystemExit(f"icon.png corner should be transparent, got {tl}")
    if mid[:3] != INK[:3]:
        raise SystemExit(f"icon.png mid should be ink, got {mid}")
    print("ok", file=sys.stderr)
    for p in sorted(out.iterdir()):
        print(f"{p.stat().st_size:8d}  {p.name}")


if __name__ == "__main__":
    main()
