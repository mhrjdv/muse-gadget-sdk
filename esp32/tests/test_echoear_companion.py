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
    const int sizes[] = {64, 128, 152, 192, 213, 360};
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
            if (i == 4) assert((r-x+1)*(b-y+1) < n*n/4);  /* talking mouth only */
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

    @unittest.skipUnless(
        (ROOT / "avatar/echoear/motion_data.inc").exists(),
        "local Muse clips are optional",
    )
    def test_local_movies(self):
        source = r"""
#include <assert.h>
#include <stdlib.h>
#include "companion.c"
int main(void) {
    int x,y,r,b;
    uint16_t fresh[SIDE*SIDE], screen[SIDE*SIDE]={0};
    muse_pixel_set_size(SIDE);
    muse_pose_t p = {.mode=MUSE_MODE_IDLE};
    const int tracks[] = {CLIP_IDLE,CLIP_THINKING,CLIP_WORKING,CLIP_WAVE,CLIP_TALK};
    for (unsigned k=0;k<sizeof(tracks)/sizeof(*tracks);++k) {
        p.mode = k==0 ? MUSE_MODE_IDLE : k<3 ? MUSE_MODE_THINKING : k==3 ? MUSE_MODE_BOOT : MUSE_MODE_SPEAKING;
        p.working = k==2;
        int clip=tracks[k], count=clips[clip].count;
        float start=10.f*k;
        for (int i=0;i<count;++i) {
            p.t=start+(clip==CLIP_TALK ? (float)(i/3) : (float)i/clips[clip].fps)+.001f;
            p.level=(i%3)*.39f;
            muse_pixel_render(&p);
            assert(frame>=clips[clip].first && frame<clips[clip].first+count);
            if (muse_echoear_damage(&x,&y,&r,&b)) {
                assert(x>=0 && y>=0 && r<SIDE && b<SIDE);
                if (clip==CLIP_TALK && i%3) assert((r-x+1)*(b-y+1)<SIDE*SIDE/4);
                muse_pixel_scale(screen+y*SIDE+x,SIDE,x,r,y,b);
            }
            muse_pixel_scale(fresh,SIDE,0,SIDE-1,0,SIDE-1);
            assert(!memcmp(screen,fresh,sizeof(fresh)));
            muse_pixel_render(&p);
            assert(!muse_echoear_damage(&x,&y,&r,&b));
        }
    }
    /* Even the last frames of the local celebration movies must decode. */
    p.mode=MUSE_MODE_IDLE;
    int kinds[]={CLIP_CONFETTI,CLIP_CAPE,CLIP_MAKING};
    for (unsigned k=0;k<3;++k) {
        p.t+=10;p.happy=0;muse_pixel_render(&p);
        p.t+=.1f;p.happy=1;muse_pixel_render(&p);
        int c=kinds[k];
        assert(frame==clips[c].first);
        p.t+=(clips[c].count-.5f)/clips[c].fps;
        p.happy=0;muse_pixel_render(&p);
        assert(frame==clips[c].first+clips[c].count-1);
    }
}
"""
        with tempfile.TemporaryDirectory() as tmp:
            driver, exe = Path(tmp) / "movies.c", Path(tmp) / "movies"
            driver.write_text(source)
            subprocess.run(
                [
                    *shlex.split(os.environ.get("CC", "cc")),
                    "-std=c11",
                    "-O2",
                    "-fsanitize=address,undefined",
                    "-DMUSE_ECHOEAR_MOVIE=1",
                    "-I",
                    str(ROOT / "avatar/echoear"),
                    "-I",
                    str(ROOT / "components/muse"),
                    str(driver),
                    "-lz",
                    "-lm",
                    "-o",
                    str(exe),
                ],
                check=True,
            )
            subprocess.run([str(exe)], check=True)


if __name__ == "__main__":
    unittest.main()
