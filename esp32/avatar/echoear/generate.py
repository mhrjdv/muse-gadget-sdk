"""Bake the original SDK mascot into shared RGB565 display tiles (offline)."""

import os
import shlex
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image
from io import BytesIO
from resvg_py import svg_to_bytes

SIZE = 360
TILE = 8
HERE = Path(__file__).resolve().parent
MODES = ("idle", "blink", "listen", "thinking", "speak", "open", "happy", "error", "sleep")
# The same crop and pixel centers for every pose. Area outside the mascot is transparent.
y, x = np.mgrid[:SIZE, :SIZE]
coords = np.array([(y + 0.5) * 56 / SIZE + 5.5, (x + 0.5) * 56 / SIZE + 3.5])


def render(driver, mode):
    raw = subprocess.check_output([driver, mode])
    cx, cy, a, b, fx, fy, fa, fb, *limbs = np.frombuffer(raw[:80], dtype=np.float32).tolist()
    frame = np.frombuffer(raw[80:], dtype=np.uint8).reshape(64, 64, 5)
    part, marks = frame[:, :, 3], frame[:, :, 4]
    # Evaluate the upstream's continuous fields at the atlas resolution. Coordinates
    # are in its 64-unit design space; there is no enlarged 64-pixel colour buffer.
    yy, xx = coords + 0.5
    pitch = 56 / SIZE
    rgb = np.zeros((SIZE, SIZE, 3))
    alpha = np.zeros((SIZE, SIZE))

    def paint(coverage, color):
        nonlocal rgb, alpha
        rgb = np.asarray(color) * coverage[:, :, None] + rgb * (1 - coverage[:, :, None])
        alpha = coverage + alpha * (1 - coverage)

    def layer(field, nx, ny, face=False):
        dy, dx = np.gradient(field)
        edge = (1 - field) / np.maximum(0.00001, np.hypot(dx, dy))
        cover = np.clip(edge + 0.5, 0, 1)
        if face:
            light = 0.6 - 0.18 * nx - 0.25 * ny
            tones = ["d6b58f", "edcca5", "f6dfbd", "fff0d3"]
            stops = [0, 0.4, 0.65, 1]
        else:
            light = -0.40 * nx - 0.50 * ny + 0.76 * np.sqrt(np.maximum(0, 1 - nx**2 - ny**2))
            # Streaked fur in the upstream's light direction; fixed in character space.
            light += 0.022 * np.sin(xx * 13 + 1.3 * np.sin(yy * 1.6)) + 0.016 * np.cos(xx * 21 - yy * 2)
            tones = ["867262", "ae987e", "cfbc9f", "e6d7bd", "f8eedc"]
            stops = [-0.65, 0.02, 0.35, 0.68, 0.97]
        colors = np.array([tuple(bytes.fromhex(c)) for c in tones])
        shade = np.stack([np.interp(light, stops, colors[:, i]) for i in range(3)], axis=-1)
        ink = np.array([140, 117, 96]) if face else np.array([68, 54, 45])
        border = np.clip((edge - 0.3) / (1.1 if face else 1.6), 0, 1)[:, :, None]
        paint(cover, ink * (1 - border) + shade * border)

    def limb(index, rx, ry):
        lx, ly, angle = limbs[3 * index : 3 * index + 3]
        u = ((xx - lx) * np.cos(angle) + (yy - ly) * np.sin(angle)) / rx
        v = ((yy - ly) * np.cos(angle) - (xx - lx) * np.sin(angle)) / ry
        layer(u * u + v * v, u * 0.85, v * 0.82)

    limb(2, 4.4, 2.6)
    limb(3, 4.4, 2.6)
    v = (yy - cy) / b
    u = (xx - cx) / (a * (1 + 0.07 * np.clip(v, -1, 1)))
    power = np.where(v < 0, 2.7, 3.6)
    tuft = 0.014 * np.sin(xx * 5.8 + yy * 3.5) + 0.009 * np.sin(yy * 8.2 - xx * 2.7)
    layer(np.abs(u) ** power + np.abs(v) ** power + tuft, u * 0.95, v * 0.95)
    u = (xx - fx) / fa
    v = (yy - fy) / fb
    layer(u**4 + v**4, u, v, True)
    features = []

    def path(d, color, width):
        features.append(
            f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{width}" stroke-linecap="round" stroke-linejoin="round"/>'
        )

    def oval(x, y, rx, ry, color):
        features.append(f'<ellipse cx="{x}" cy="{y}" rx="{rx}" ry="{ry}" fill="{color}"/>')

    def bounds(mask):
        ys, xs = np.nonzero(mask)
        if not len(xs):
            return None
        return (
            (xs.min() + xs.max() + 1) / 2,
            (ys.min() + ys.max() + 1) / 2,
            (xs.max() - xs.min() + 1) / 2,
            (ys.max() - ys.min() + 1) / 2,
        )

    columns = np.arange(64)[None, :]
    for side in (columns < fx, columns >= fx):
        mask = side & (part == 4)
        cheek = bounds(mask & (marks == 6))
        if cheek:
            x0, y0, _, _ = cheek
            oval(x0, y0, 2.0, 1.15, "url(#blush)")
        eye = bounds(mask & ((marks == 1) | (marks == 2)))
        if eye:
            x0, y0, rx, ry = eye
            if mode in ("blink", "sleep", "happy"):
                bend = -1.6 if mode == "happy" else 1.35
                path(f"M{x0 - rx + 0.3} {y0} Q{x0} {y0 + bend} {x0 + rx - 0.3} {y0}", "#322822", 0.76)
            elif mode == "error":
                path(f"M{x0 - 1.3} {y0 - 1.2} l2.6 2.4 M{x0 + 1.3} {y0 - 1.2} l-2.6 2.4", "#392d27", 0.7)
            else:
                oval(x0, y0, rx * 0.94, ry * 0.98, "url(#iris)")
                glint = bounds(mask & (marks == 2))
                if glint:
                    oval(glint[0], glint[1], 0.47, 0.48, "#fff9eb")
        brow = bounds(mask & (marks == 5))
        if brow:
            x0, y0, rx, ry = brow
            path(
                f"M{x0 - rx + 0.2} {y0 + 0.15} Q{x0} {y0 - 0.40} {x0 + rx - 0.2} {y0 - 0.05}",
                "#7a6251",
                0.62,
            )
    mouth = bounds((part == 4) & ((marks == 3) | (marks == 4)))
    if mouth:
        x0, y0, rx, ry = mouth
        if mode in ("listen", "open", "happy"):
            oval(x0, y0, rx * 0.92, max(0.9, ry), "#493027")
            tongue = bounds((part == 4) & (marks == 4))
            if tongue:
                oval(tongue[0], tongue[1] + 0.10, max(0.55, tongue[2] * 0.72), 0.45, "#db8e8e")
        elif mode in ("thinking", "error", "speak"):
            path(
                f"M{x0 - rx + 0.2} {y0 + 0.30} Q{x0} {y0 + 0.45} {x0 + rx - 0.2} {y0 - 0.25}",
                "#52362d",
                0.72,
            )
        else:
            path(
                f"M{x0 - rx + 0.25} {y0 - 0.5} Q{x0} {y0 + 1.5} {x0 + rx - 0.25} {y0 - 0.5}",
                "#52362d",
                0.75,
            )
    # Original arm poses are in front of the hood / face, including the thinking paw.
    feature_svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="720" height="720" viewBox="4 6 56 56">'
        '<defs><radialGradient id="blush"><stop stop-color="#ee9c96"/><stop offset="1" stop-color="#f4a9a0" stop-opacity="0"/></radialGradient>'
        '<radialGradient id="iris" cx=".35" cy=".23" r=".8"><stop stop-color="#3a2b25"/><stop offset="1" stop-color="#170f0d"/></radialGradient></defs>'
        + "".join(features)
        + "</svg>"
    )
    ink = (
        Image.open(BytesIO(svg_to_bytes(svg_string=feature_svg)))
        .convert("RGBA")
        .resize((SIZE, SIZE), Image.Resampling.LANCZOS)
    )
    feature = np.asarray(ink)
    paint(feature[:, :, 3] / 255, feature[:, :, :3])
    limb(0, 2.9, 5.2)
    limb(1, 2.9, 5.2)
    # Convert premultiplied accumulation to RGBA for palette generation.
    rgb /= np.maximum(alpha, 1e-9)[:, :, None]
    return Image.fromarray(np.dstack((np.clip(rgb, 0, 255), alpha * 255)).astype("uint8"))


def main():
    modes = MODES
    sheet = Image.new("RGBA", (SIZE * len(modes), SIZE))
    with tempfile.TemporaryDirectory() as tmp:
        driver = Path(tmp) / "original-mascot"
        subprocess.run(
            [
                *shlex.split(os.environ.get("CC", "cc")),
                "-std=c11",
                "-O2",
                "-I",
                str(HERE.parents[1] / "components/muse"),
                str(HERE / "bake_original.c"),
                "-lm",
                "-o",
                str(driver),
            ],
            check=True,
        )
        for i, name in enumerate(modes):
            sheet.paste(render(driver, name), (i * SIZE, 0))
    # Give opaque gradients their own palette. Transparent padding dominates
    # this sheet by area and otherwise leaves very few colors for the shell.
    rgba = sheet.get_flattened_data()
    opaque = [c[:3] for c in rgba if c[3] >= 248]
    rim = [c[:3] for c in rgba if 8 < c[3] < 248]

    def color_map(colors, count):
        samples = Image.new("RGB", (len(colors), 1))
        samples.putdata(colors)
        quantized = samples.quantize(colors=count, dither=Image.Dither.NONE)
        table = quantized.getpalette()[: 3 * count]
        return dict(zip(colors, quantized.get_flattened_data())), list(
            zip(table[::3], table[1::3], table[2::3])
        )

    solid_idx, solids = color_map(opaque, 207)
    edge_idx, edges = color_map(rim, 6)
    palette = [0, 0, 0, 0]
    for rgb in solids:
        palette.extend((*rgb, 255))
    for rgb in edges:
        for a in range(8):
            palette.extend((*rgb, 16 + 32 * a))
    indexed = Image.new("L", sheet.size)
    indexed.putdata(
        [
            0
            if a <= 8
            else 1 + solid_idx[r, g, b]
            if a >= 248
            else 208 + edge_idx[r, g, b] * 8 + a // 32
            for r, g, b, a in rgba
        ]
    )
    tiles, lookup, maps = [], {}, []
    for i in range(len(modes)):
        indices = []
        for y in range(0, SIZE, TILE):
            for x in range(i * SIZE, (i + 1) * SIZE, TILE):
                tile = indexed.crop((x, y, x + TILE, y + TILE)).tobytes()
                if tile not in lookup:
                    lookup[tile] = len(tiles)
                    tiles.append(tile)
                indices.append(lookup[tile])
        maps.append(indices)

    def array(name, ctype, data):
        return (
            f"static const {ctype} {name}[] = {{\n"
            + "".join(
                "    " + ",".join(map(str, data[k : k + 24])) + ",\n" for k in range(0, len(data), 24)
            )
            + "};\n"
        )

    source = "/* Original Muse artwork copyright (c) Meta Platforms, Inc. and affiliates. */\n"
    source += "/* Generated by avatar/echoear/generate.py. */\n"
    source += "enum { " + ", ".join("FACE_" + m.upper() for m in modes) + " };\n"
    source += array("inks", "uint8_t", palette)
    source += array("tiles", "uint8_t", b"".join(tiles))
    source += array("poses", "uint16_t", sum(maps, []))
    (HERE / "atlas.inc").write_text(source)
    print(
        f"{len(modes)} expressions, {len(tiles)} unique tiles, {len(tiles) * 64 + sum(map(len, maps)) * 2 + len(palette)} flash bytes"
    )


if __name__ == "__main__":
    main()
