"""Run with an EchoEar voice simulator path. Checks the actual 360-pixel UI."""

import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from PIL import Image, ImageChops


def main(sim):
    def draw(directory, name, caption, level):
        scenario = directory / (name + ".scn")
        shot = directory / (name + ".ppm")
        scenario.write_text(
            "paired=true\nwifi=connected\nlink=online\nbattery=78\ncall=true\nface=speaking\n"
            + f"level={level}\nadvance=1200\ncaption={caption}\nadvance=300\ndump=script\n"
        )
        result = subprocess.run(
            [
                sim,
                "--headless",
                "--scenario",
                scenario,
                "--run-ms",
                "1",
                "--screenshot",
                shot,
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            check=True,
            env={**os.environ, "SDL_VIDEODRIVER": "dummy"},
        )
        match = re.search(rb"@face.script runs=(\d+) missing=(\d+)", result.stdout)
        assert match and int(match[2]) == 0
        return Image.open(shot).convert("RGB"), int(match[1])

    with tempfile.TemporaryDirectory() as temp:
        d = Path(temp)
        empty, _ = draw(d, "empty", "", 0.7)
        english, _ = draw(d, "english", "Good evening.", 0.7)
        hindi, count = draw(d, "hindi", "क्षितिज पर सूर्य दिख रहा है।", 0.7)
        assert count > 0
        marathi, count = draw(d, "marathi", "नमस्कार! मराठीमध्ये बाळ म्हणते.", 0.7)
        assert count > 0
        hero = (78, 39, 282, 219)
        band = (48, 219, 312, 279)
        for image in [english, hindi, marathi]:
            assert not ImageChops.difference(
                empty.crop(hero), image.crop(hero)
            ).getbbox()
        assert ImageChops.difference(hindi.crop(band), marathi.crop(band)).getbbox()
        quiet, _ = draw(d, "quiet", "", 0)
        loud, _ = draw(d, "loud", "", 1)
        changed = ImageChops.difference(
            quiet.crop((0, 326, 360, 360)), loud.crop((0, 326, 360, 360))
        ).getbbox()
        assert changed and changed[0] >= 88 and changed[2] <= 272 and changed[3] < 24
        buttons = d / "controls.scn"
        # Tap centers and edges, then drag off the handset before its actual tap.
        actions = [
            "tap=115,303",
            "tap=90,296",
            "tap=245,303",
            "tap=267,295",
            "stroke=180,302;184,285;212,266;212,250;up",
            "tap=180,303",
        ]
        buttons.write_text(
            "paired=true\nwifi=connected\nlink=online\ncall=true\nface=listening\nadvance=1500\ndump=controls\n"
            + "".join(a + "\nadvance=120\ndump=controls\n" for a in actions)
        )
        result = subprocess.run(
            [sim, "--headless", "--scenario", buttons, "--run-ms", "1"],
            env={**os.environ, "SDL_VIDEODRIVER": "dummy"},
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            check=True,
        )
        flags = re.findall(
            rb"@controls call=(\d) mic_muted=(\d) speaker=(\d)", result.stdout
        )
        assert [tuple(map(int, row)) for row in flags] == [
            (1, 0, 1),
            (1, 1, 1),
            (1, 0, 1),
            (1, 0, 0),
            (1, 0, 1),
            (1, 0, 1),
            (0, 0, 1),
        ]
        print(
            "Fixed portrait, Hindi and Marathi glyph coverage, and under-dock voice meter passed."
        )


if __name__ == "__main__":
    main(sys.argv[1])
