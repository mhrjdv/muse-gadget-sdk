"""Prepare an optional, local Optimistic AI text subset from the installed Muse app."""

from pathlib import Path
import subprocess
import tempfile

from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

source = Path("/Applications/Muse.app/Contents/Resources/Fonts/OptimisticAIVF.ttf")
output = Path(__file__).resolve().parent / "local_type"
output.mkdir(exist_ok=True)
with tempfile.TemporaryDirectory() as temp:
    for px in (14, 16, 20):
        font = TTFont(source)
        axes = {a.axisTag: a.defaultValue for a in font["fvar"].axes}
        axes.update(wght=500 if px == 20 else 450, opsz=px)
        font = instantiateVariableFont(font, axes)
        font.flavor = None
        static = Path(temp) / "optimistic.ttf"
        font.save(static)
        name = f"muse_optimistic_{px}.c"
        subprocess.run(
            [
                "npx",
                "--yes",
                "lv_font_conv@1.5.3",
                "--font",
                str(static),
                "--size",
                str(px),
                "--bpp",
                "4",
                "-r",
                "0x20-0x7E,0x2026",
                "--format",
                "lvgl",
                "--lv-include",
                "lvgl.h",
                "--lv-fallback",
                f"lv_font_montserrat_{px}",
                "--no-compress",
                "-o",
                str(Path(temp) / name),
            ],
            check=True,
        )
        (output / name).write_bytes((Path(temp) / name).read_bytes())
