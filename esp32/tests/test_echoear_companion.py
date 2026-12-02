"""Verify the actual RGB565 companion and its advertised partial redraws."""

import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
DRIVER = r"""
#include <assert.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include "muse_pixel.h"
int main(void) {
    const int sizes[] = {64, 128, 152, 192, 213};
    const muse_pose_t poses[] = {
        {.mode=MUSE_MODE_IDLE}, {.mode=MUSE_MODE_LISTENING},
        {.mode=MUSE_MODE_THINKING}, {.mode=MUSE_MODE_SPEAKING,.level=.7f},
        {.mode=MUSE_MODE_SPEAKING,.level=.1f}, {.mode=MUSE_MODE_IDLE,.happy=1},
        {.mode=MUSE_MODE_ERROR}, {.mode=MUSE_MODE_OFF}, {.mode=MUSE_MODE_IDLE,.t=5.1f}
    };
    for (unsigned k=0;k<sizeof(sizes)/sizeof(sizes[0]);++k) {
        int n=sizes[k], x,y,r,b;
        uint16_t *full=calloc(n*n,sizeof(*full)), *screen=calloc(n*n,sizeof(*screen));
        assert(full && screen);
        muse_pixel_set_size(n);
        muse_pixel_set_background(0x101918);
        for (unsigned i=0;i<sizeof(poses)/sizeof(poses[0]);++i) {
            muse_pixel_render(&poses[i]);
            assert(muse_echoear_damage(&x,&y,&r,&b));
            assert(x>=0 && y>=0 && r<n && b<n);
            if (i) assert((r-x+1)*(b-y+1) < n*n/2);
            muse_pixel_scale(full,n,0,n-1,0,n-1);
            assert(memcmp(full,screen,n*n*2));
            muse_pixel_scale(screen+y*n+x,n,x,r,y,b);
            assert(!memcmp(full,screen,n*n*2));
            muse_pixel_render(&poses[i]);
            assert(!muse_echoear_damage(&x,&y,&r,&b));
        }
        muse_pixel_set_background(0xe0f0e0);
        assert(muse_echoear_damage(&x,&y,&r,&b) && x==0 && y==0 && r==n-1 && b==n-1);
        free(full); free(screen);
    }
}
"""


class EchoEarCompanion(unittest.TestCase):
    def test_expression_damage_matches_full_render(self):
        with tempfile.TemporaryDirectory() as tmp:
            driver = Path(tmp) / "test.c"
            driver.write_text(DRIVER)
            binary = Path(tmp) / "test"
            subprocess.run(
                [
                    *shlex.split(os.environ.get("CC", "cc")),
                    "-std=c11",
                    "-O2",
                    "-fsanitize=address,undefined",
                    "-Wall",
                    "-Wextra",
                    "-Werror",
                    "-I",
                    str(ROOT / "components/muse"),
                    str(driver),
                    str(ROOT / "avatar/echoear/companion.c"),
                    "-lm",
                    "-o",
                    str(binary),
                ],
                check=True,
            )
            subprocess.run([str(binary)], check=True)


if __name__ == "__main__":
    unittest.main()
