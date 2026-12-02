/* Local Muse motion pack. Called on the LVGL thread, including strip reads.
 * Each frame is independent. Missed deadlines jump to the current pose. */
#include "motion_data.inc"

#ifdef ESP_PLATFORM
#include "esp_attr.h"
#include "esp_timer.h"
#include "esp_heap_caps.h"
#include "miniz.h"
#include <stdatomic.h>
#include <stdio.h>
static atomic_uint decoded, failed, decode_us, current_track;

void muse_echoear_motion_report(void)
{
    printf("@face.motion clip=%u decoded=%u failed=%u decode_us=%u\n",
           atomic_load(&current_track), atomic_load(&decoded), atomic_load(&failed), atomic_load(&decode_us));
}
#else
#define EXT_RAM_BSS_ATTR
#include <zlib.h>
#endif

enum { SIDE = 192, TILE = 4, GRID = SIDE/TILE, MAX_SIDE = 512 };
static EXT_RAM_BSS_ATTR uint16_t pixels[SIDE * SIDE];
static EXT_RAM_BSS_ATTR uint16_t last_tiles[GRID * GRID];
static uint16_t coord[MAX_SIDE], backdrop;
static int side = SIDE, frame = -1, last_clip = -1, reaction = -1;
static int left, top, right, bottom;
static bool repaint = true;
static float clip_since, last_happy;

/* Expand the shared art once, outside any microphone callback. Keep the
 * decompressor off the small LVGL task stack. All subsequent frames are copies. */
static EXT_RAM_BSS_ATTR uint16_t art[MAP_WORDS + TILE_WORDS];
static bool art_ready;
static bool prepare_art(void)
{
    if (art_ready) return true;
#ifdef ESP_PLATFORM
    tinfl_decompressor *z = heap_caps_malloc(sizeof(*z), MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT);
    if (!z) return false;
    tinfl_init(z);
    size_t in = sizeof(packed_movie), out = sizeof(art);
    tinfl_status status = tinfl_decompress(z, packed_movie, &in, (uint8_t *)art, (uint8_t *)art, &out,
        TINFL_FLAG_PARSE_ZLIB_HEADER | TINFL_FLAG_USING_NON_WRAPPING_OUTPUT_BUF);
    heap_caps_free(z);
    art_ready = status == TINFL_STATUS_DONE && out == sizeof(art) && in == sizeof(packed_movie);
#else
    uLongf out = sizeof(art);
    art_ready = uncompress((Bytef *)art, &out, packed_movie, sizeof(packed_movie)) == Z_OK && out == sizeof(art);
#endif
    return art_ready;
}

static bool unpack(int n)
{
    const uint16_t *p = art + offsets[n], *end = art + offsets[n+1];
    for (int y = 0; y < GRID; ++y) {
        if (p == end) return false;
        unsigned span = *p++, first = span >> 8, count = span & 255;
        if (first + count > GRID || (size_t)(end - p) < count) return false;
        int row_left = GRID, row_right = -1;
        for (int x = 0; x < GRID; ++x) {
            unsigned id = (unsigned)x - first < count ? *p++ : 0;
            if (last_tiles[y*GRID+x] == id) continue;
            if (id >= TILE_WORDS/(TILE*TILE)) return false;
            last_tiles[y*GRID+x] = id;
            const uint16_t *src = art + MAP_WORDS + id*TILE*TILE;
            uint16_t *dst = pixels + (y*SIDE+x)*TILE;
            for (int i = 0; i < TILE; ++i)
                memcpy(dst+i*SIDE, src+i*TILE, TILE*sizeof(*src));
            if (row_left > x) row_left = x;
            row_right = x;
        }
        if (row_right >= 0) {
            if (row_left*TILE < left) left = row_left*TILE;
            if ((row_right+1)*TILE-1 > right) right = (row_right+1)*TILE-1;
            if (y*TILE < top) top = y*TILE;
            if ((y+1)*TILE-1 > bottom) bottom = (y+1)*TILE-1;
        }
    }
    return p == end;
}

void muse_pixel_render(const muse_pose_t *p)
{
    int clip = CLIP_IDLE;
    switch (p->mode) {
    case MUSE_MODE_BOOT: clip = CLIP_WAVE; break;
    case MUSE_MODE_THINKING: clip = p->working > 0 ? CLIP_WORKING : CLIP_THINKING; break;
    case MUSE_MODE_SPEAKING: clip = CLIP_TALK; break;
    case MUSE_MODE_IDLE:
        if (p->happy > last_happy + .08f) {
            static const int celebrations[] = {CLIP_CONFETTI, CLIP_CAPE, CLIP_MAKING};
            reaction = (reaction + 1) % 3;
            clip_since = p->t;
            last_clip = celebrations[reaction];
        }
        if (last_clip == CLIP_CONFETTI || last_clip == CLIP_CAPE || last_clip == CLIP_MAKING) {
            if ((p->t - clip_since) * clips[last_clip].fps < clips[last_clip].count) clip = last_clip;
        }
        break;
    default: break;
    }
    last_happy = p->happy;
    if (clip != last_clip) { last_clip = clip; clip_since = p->t; }
    float age = fmaxf(0, p->t - clip_since);
    int n = (int)fmodf(age * clips[clip].fps, clips[clip].count);
    if (clip == CLIP_TALK) {
        static const uint8_t gaze[] = {0, 1, 0, 2, 0, 3};
        int opening = p->level > .48f ? 2 : p->level > .20f ? 1 : 0;
        n = 3 * gaze[(int)fmodf(age * 1.2f, sizeof(gaze))] + opening;
    }
    if (p->mode == MUSE_MODE_ERROR) n = 0;
    if (p->mode == MUSE_MODE_OFF) n = clips[CLIP_IDLE].count / 2;
    int next = clips[clip].first + n;
    if (next == frame) return;
#ifdef ESP_PLATFORM
    int64_t start = esp_timer_get_time();
#endif
    if (prepare_art() && unpack(next)) {
        frame = next;
#ifdef ESP_PLATFORM
        atomic_store(&current_track, (unsigned)clip);
        atomic_fetch_add(&decoded, 1);
        atomic_fetch_add(&decode_us, (unsigned)(esp_timer_get_time() - start));
#endif
    }
#ifdef ESP_PLATFORM
    else atomic_fetch_add(&failed, 1);
#endif
}

void muse_pixel_set_background(uint32_t rgb)
{
    uint16_t color = (uint16_t)(((rgb >> 16) & 248) << 8 | ((rgb >> 8) & 252) << 3 | (rgb & 255) >> 3);
    if (color != backdrop) { backdrop = color; repaint = true; }
}

void muse_pixel_set_size(int px)
{
    side = px < 1 ? 1 : px > MAX_SIDE ? MAX_SIDE : px;
    for (int i = 0; i < side; ++i) coord[i] = i * SIDE / side;
    repaint = true;
}

bool muse_echoear_damage(int *x0, int *y0, int *x1, int *y1)
{
    if (!repaint && right < left) return false;
    if (repaint) { left = top = 0; right = bottom = SIDE - 1; }
    *x0 = left * side / SIDE; *y0 = top * side / SIDE;
    *x1 = ((right + 1) * side + SIDE - 1) / SIDE - 1;
    *y1 = ((bottom + 1) * side + SIDE - 1) / SIDE - 1;
    left = top = SIDE; right = bottom = -1; repaint = false;
    return true;
}

uint16_t muse_pixel_cell_rgb565(int x, int y)
{
    if ((unsigned)x >= MUSE_PX_W || (unsigned)y >= MUSE_PX_H) return 0;
    uint16_t c = pixels[(y*SIDE/MUSE_PX_H)*SIDE + x*SIDE/MUSE_PX_W];
    return c ? c : backdrop;
}

void muse_pixel_scale(uint16_t *dst, int stride, int x0, int x1, int y0, int y1)
{
    for (int y = y0; y <= y1; ++y, dst += stride) {
        const uint16_t *row = pixels + coord[y] * SIDE;
        if (side == SIDE && !backdrop) memcpy(dst, row+x0, (size_t)(x1-x0+1)*sizeof(*row));
        else for (int x = x0; x <= x1; ++x) {
            uint16_t c = row[coord[x]];
            dst[x-x0] = c ? c : backdrop;
        }
    }
}
