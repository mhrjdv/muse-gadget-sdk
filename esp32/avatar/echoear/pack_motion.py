"""Pack local original Muse movies for EchoEar. Source media stays on the Mac."""

import argparse
from scipy.spatial import cKDTree
from pathlib import Path
import subprocess
import zlib

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

SIDE = 192  # the actual home canvas on the 360-pixel EchoEar
FPS = 12
HERE = Path(__file__).resolve().parent


def samples(path, edge, fps):
    raw = subprocess.check_output(
        [
            "ffmpeg",
            "-v",
            "error",
            "-i",
            str(path),
            "-vf",
            f"fps={fps},scale={edge}:{edge}:flags=lanczos",
            "-an",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-",
        ]
    )
    return np.frombuffer(raw, np.uint8).reshape(-1, edge, edge, 3)


def on_black(pixels, light):
    # Only remove the light studio backdrop connected to the edge. Keep fur,
    # eye glints and enclosed white details. The supplied dark clips need no key.
    if light:
        a = pixels.astype(float)
        white = (a.min(2) > 207) & (a.max(2) - a.min(2) < 14)
        mask = Image.fromarray(
            np.pad(white.astype(np.uint8), 1, constant_values=1)
        ).copy()
        ImageDraw.floodfill(mask, (0, 0), 2)
        assert mask.getpixel((0, 0)) == 2
        alpha = Image.fromarray(
            ((np.array(mask)[1:-1, 1:-1] != 2) * 255).astype("uint8")
        )
        alpha = alpha.filter(ImageFilter.GaussianBlur(0.65))
        pic = Image.composite(
            Image.fromarray(pixels), Image.new("RGB", alpha.size), alpha
        )
    else:
        pic = Image.fromarray(pixels)
    # Feather the edge of a desk or cropped torso where the original shot ends.
    axis = np.arange(pic.width)
    edge = np.minimum(axis, axis[::-1])
    side = np.minimum(edge / (pic.width * 0.07), 1)
    base = np.minimum(axis[::-1] / (pic.width * 0.16), 1)
    weight = np.minimum(side[None, :], base[:, None])
    weight = weight * weight * (3 - 2 * weight)
    return Image.fromarray((np.asarray(pic) * weight[:, :, None]).astype("uint8"))


def mouth(frame, opening):
    # Find the original smile between the eyes on this particular front-facing shot.
    a = np.asarray(frame)
    h, w = a.shape[:2]
    roi = a[int(0.435 * h) : int(0.49 * h), int(0.32 * w) : int(0.70 * w)].max(2) < 110
    yy, xx = np.nonzero(roi)
    if len(xx) < 3 or np.ptp(xx) < 2 * np.ptp(yy) or np.ptp(xx) > 0.11 * w:
        raise ValueError("Could not locate the mouth in the supplied idle shot")
    cx = (xx.min() + xx.max()) / 2 + int(0.32 * w)
    cy = (yy.min() + yy.max()) / 2 + int(0.435 * h)
    if not opening:
        return frame
    result = frame.copy()
    pen = ImageDraw.Draw(result)
    rx, ry = (np.ptp(xx) + 1) * 0.50, (0.005 + opening * 0.009) * h
    pen.ellipse((cx - rx, cy - ry, cx + rx, cy + ry), fill=(48, 31, 26))
    if opening == 2:
        pen.ellipse(
            (cx - rx * 0.52, cy + ry * 0.12, cx + rx * 0.52, cy + ry * 0.74),
            fill=(170, 101, 95),
        )
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("idle", "working", "thinking"):
        p.add_argument("--" + name, type=Path, required=True)
    p.add_argument(
        "--resources",
        type=Path,
        default=Path("/Applications/Muse.app/Contents/Resources"),
    )
    p.add_argument("--output", type=Path, default=HERE / "motion_data.inc")
    p.add_argument("--preview", type=Path)
    args = p.parse_args()
    pictures, groups = [], []

    def append(name, images, rate):
        start = len(pictures)
        pictures.extend(
            np.asarray(img.resize((SIDE, SIDE), Image.Resampling.LANCZOS))
            for img in images
        )
        groups.append((name, start, len(pictures) - start, rate))

    idle_raw = samples(args.idle, SIDE * 2, FPS)
    for name, path, light, rate in (
        ("idle", args.idle, False, FPS),
        ("thinking", args.thinking, False, FPS),
        ("working", args.working, False, FPS),
        ("wave", args.resources / "HatchWave.mp4", True, 8),
        ("cape", args.resources / "HatchMilestoneCape.mp4", True, 6),
        ("confetti", args.resources / "HatchMilestoneConfetti.mp4", True, 6),
        ("making", args.resources / "HatchMaking.mp4", True, 8),
    ):
        seq = idle_raw if name == "idle" else samples(path, SIDE * 2, rate)
        append(name, (on_black(f, light) for f in seq), rate)
    fronts = [
        on_black(idle_raw[int(len(idle_raw) * phase)], False)
        for phase in (0, 0.16, 0.58, 0.85)
    ]
    append(
        "talk", (mouth(front, opening) for front in fronts for opening in range(3)), 0
    )
    # Each 4x4 RGB565 tile can be copied by the S3. Quantize on the Mac only.
    # Include every tile of the talking portrait so its expressive facial detail survives.
    rgb = np.array(pictures, dtype=np.uint16)
    packed = (
        ((rgb[:, :, :, 0] >> 3) << 11)
        | ((rgb[:, :, :, 1] >> 2) << 5)
        | (rgb[:, :, :, 2] >> 3)
    )
    grid = SIDE // 4
    blocks = (
        packed.reshape(-1, grid, 4, grid, 4).transpose(0, 1, 3, 2, 4).reshape(-1, 16)
    )
    unique, keys = np.unique(blocks, axis=0, return_inverse=True)
    keys = keys.reshape(-1, grid, grid)
    rng = np.random.default_rng(192)
    keep = np.unique(
        np.concatenate(
            (
                [0],
                keys[groups[-1][1] :].ravel(),
                rng.choice(len(unique), min(15000, len(unique)), replace=False),
            )
        )
    )
    assert (unique[0] == 0).all()
    colors = np.stack(
        (
            (unique >> 11) * (255 / 31),
            ((unique >> 5) & 63) * (255 / 63),
            (unique & 31) * (255 / 31),
        ),
        axis=-1,
    ).astype(np.float32)
    features = colors.reshape(len(unique), 48)
    for refinement in range(9):
        tree = cKDTree(features[keep], leafsize=24)
        distance, nearest = tree.query(features, k=1, eps=0.20, workers=6)
        nearest[keep] = np.arange(len(keep))
        mse = (distance[keys] ** 2).mean(axis=(1, 2)) / 48
        print(
            "Track PSNR",
            [
                (
                    name,
                    round(
                        10 * np.log10(255**2 / max(1e-9, mse[start : start + n].max())),
                        1,
                    ),
                )
                for name, start, n, _ in groups
            ],
            flush=True,
        )
        if mse.max() < 65 or refinement == 8:
            break
        # Very brief effects such as the confetti burst get little weight in
        # uniform sampling. Add their most visible errors at the source.
        fix = set()
        for bad in np.argsort(mse)[-5:]:
            index, weight = np.unique(keys[bad], return_counts=True)
            order = np.argsort(weight * distance[index] ** 2)
            fix.update(index[order[-200:]])
        keep = np.union1d(keep, list(fix))
    tiles = unique[keep]
    maps = nearest[keys].astype(np.uint16)
    # One occupied span per tile row; blank margins cost one word per row.
    words, offsets = [], [0]
    for frame in maps:
        for row in frame:
            used = np.flatnonzero(row)
            begin, end = (int(used[0]), int(used[-1]) + 1) if len(used) else (0, 0)
            words.append(begin * 256 + end - begin)
            words.extend(row[begin:end].tolist())
        offsets.append(len(words))
    size = tiles.nbytes + len(words) * 2 + len(offsets) * 4
    print("Tile bytes", size, flush=True)
    if size > 2200 * 1024:
        raise ValueError(f"{size} bytes exceeds the EchoEar media budget")
    error = np.mean((colors - colors[keep][nearest]) ** 2, axis=(1, 2))
    mse = np.mean(error[keys], axis=(1, 2))
    worst = 10 * np.log10(255**2 / max(1e-9, float(mse.max())))
    if worst < 30:
        raise ValueError(f"Too much tile distortion: worst frame {worst:.1f} dB")

    def array(name, ctype, data):
        return (
            f"static const {ctype} {name}[] = {{\n"
            + "".join(
                ",".join(map(str, data[i : i + 24])) + ",\n"
                for i in range(0, len(data), 24)
            )
            + "};"
        )

    source = [
        "/* Local artwork. Original Muse visuals copyright Meta Platforms, Inc. */",
        "enum { " + ", ".join("CLIP_" + g[0].upper() for g in groups) + " };",
        "static const struct { uint16_t first, count, fps; } clips[] = {",
    ]
    source += [f"    {{{start}, {count}, {rate}}}," for _, start, count, rate in groups]
    blob = zlib.compress(
        np.asarray(words, dtype="<u2").tobytes() + tiles.astype("<u2").tobytes(), 9
    )
    source += [
        "};",
        array("offsets", "uint32_t", offsets),
        f"enum {{ MAP_WORDS={len(words)}, TILE_WORDS={tiles.size} }};",
        array("packed_movie", "uint8_t", blob),
    ]
    tmp = args.output.with_suffix(".tmp")
    tmp.write_text("\n".join(source) + "\n")
    tmp.replace(args.output)
    if args.preview:
        from PIL import ImageFont

        preview = []
        for name, start, count, _ in groups:
            for ids in maps[start : start + count : max(1, count // 10)][:10]:
                cells = colors[keep][ids].reshape(grid, grid, 4, 4, 3)
                pic = Image.fromarray(
                    cells.transpose(0, 2, 1, 3, 4)
                    .reshape(SIDE, SIDE, 3)
                    .astype("uint8")
                )
                tile = Image.new("RGB", (224, 247))
                tile.paste(pic.resize((224, 224), Image.Resampling.LANCZOS))
                ImageDraw.Draw(tile).text(
                    (112, 229),
                    name.capitalize(),
                    fill="white",
                    anchor="mt",
                    font=ImageFont.load_default(size=14),
                )
                preview.append(tile)
        preview[0].save(
            args.preview, save_all=True, append_images=preview[1:], duration=150, loop=0
        )
    print(
        f"{len(groups)} tracks, {len(maps)} frames, {len(tiles)} tiles, {size:,} bytes in PSRAM, {len(blob):,} bytes in flash, worst RGB565 frame PSNR {worst:.1f} dB"
    )


if __name__ == "__main__":
    main()
