/* EchoEar's native-resolution companion, using the same image strip interface
 * as the pixel avatar. Shared eight-pixel tiles live in flash. */
#include "muse_pixel.h"

#include <math.h>
#include <stddef.h>
#include <string.h>

#include "atlas.inc"

enum { ART_SIZE = 192, TILE_SIZE = 8, COLS = ART_SIZE / TILE_SIZE, MAP_MAX = 512 };
static uint16_t palette[sizeof(inks) / 4];
static uint8_t coord[MAP_MAX];
static int side, face = FACE_IDLE, previous = -1;
static bool repaint = true;
static uint32_t background = UINT32_MAX;

void muse_pixel_set_background(uint32_t rgb)
{
    if (background == rgb) return;
    background = rgb;
    for (size_t i = 0; i < sizeof(inks) / 4; ++i) {
        const uint8_t *p = inks + i * 4;
        unsigned alpha = p[3], inv = 255 - alpha;
        unsigned r = (p[0] * alpha + ((rgb >> 16) & 255) * inv + 127) / 255;
        unsigned g = (p[1] * alpha + ((rgb >> 8) & 255) * inv + 127) / 255;
        unsigned b = (p[2] * alpha + (rgb & 255) * inv + 127) / 255;
        palette[i] = (uint16_t)((r >> 3) << 11 | (g >> 2) << 5 | (b >> 3));
    }
    repaint = true;
}

uint32_t muse_pixel_accent(muse_mode_t mode)
{
    switch (mode) {
    case MUSE_MODE_LISTENING: return 0x9bd9bd;
    case MUSE_MODE_THINKING: return 0xe3c28e;
    case MUSE_MODE_SPEAKING: return 0xa4d4dc;
    case MUSE_MODE_ERROR: return 0xebaa9c;
    default: return 0xdce6dc;
    }
}

uint32_t muse_pixel_working_accent(void) { return muse_pixel_accent(MUSE_MODE_THINKING); }

void muse_pixel_render(const muse_pose_t *p)
{
    previous = face;
    switch (p->mode) {
    case MUSE_MODE_BOOT:
    case MUSE_MODE_OFF:       face = FACE_SLEEP; break;
    case MUSE_MODE_ERROR:     face = FACE_ERROR; break;
    case MUSE_MODE_THINKING:  face = FACE_THINKING; break;
    case MUSE_MODE_LISTENING: face = FACE_LISTEN; break;
    case MUSE_MODE_SPEAKING:
        /* Hysteresis keeps a steady syllable from fluttering between shapes. */
        face = p->level > (face == FACE_OPEN ? .27f : .44f) ? FACE_OPEN : FACE_SPEAK;
        break;
    default:
        face = p->happy > .12f ? FACE_HAPPY : fmodf(p->t, 5.2f) > 5.02f ? FACE_BLINK : FACE_IDLE;
        break;
    }
}

void muse_pixel_set_size(int px)
{
    side = px < 1 ? 1 : px > MAP_MAX ? MAP_MAX : px;
    for (int i = 0; i < side; ++i) coord[i] = (uint8_t)(i * ART_SIZE / side);
    repaint = true;
}

/* A changed expression redraws its changed tiles in one LVGL area, while
 * a resized or rethemed face redraws in full. Static poses do no scan. */
bool muse_echoear_damage(int *x0, int *y0, int *x1, int *y1)
{
    if (repaint || previous < 0) {
        repaint = false;
        previous = face;
        *x0 = *y0 = 0; *x1 = *y1 = side - 1;
        return true;
    }
    if (face == previous) return false;
    const uint16_t *a = poses + previous * COLS * COLS, *b = poses + face * COLS * COLS;
    int left = COLS, right = -1, top = COLS, bottom = -1;
    for (int y = 0; y < COLS; ++y) {
        for (int x = 0; x < COLS; ++x) {
            if (a[y*COLS+x] == b[y*COLS+x]) continue;
            if (x < left) left = x;
            if (x > right) right = x;
            if (y < top) top = y;
            bottom = y;
        }
    }
    previous = face;
    if (right < 0) return false;
    *x0 = left * side / COLS; *y0 = top * side / COLS;
    *x1 = ((right + 1) * side + COLS - 1) / COLS - 1;
    *y1 = ((bottom + 1) * side + COLS - 1) / COLS - 1;
    return true;
}

static inline uint16_t pixel(const uint16_t *map, int x, int y)
{
    uint16_t tile = map[(y / TILE_SIZE) * COLS + x / TILE_SIZE];
    return palette[tiles[tile * 64 + (y % TILE_SIZE) * TILE_SIZE + x % TILE_SIZE]];
}

uint16_t muse_pixel_cell_rgb565(int x, int y)
{
    if ((unsigned)x >= MUSE_PX_W || (unsigned)y >= MUSE_PX_H) return 0;
    return pixel(poses + face * COLS * COLS, x * ART_SIZE / MUSE_PX_W, y * ART_SIZE / MUSE_PX_H);
}

void muse_pixel_scale(uint16_t *dst, int stride, int x0, int x1, int y0, int y1)
{
    const uint16_t *map = poses + face * COLS * COLS;
    for (int y = y0; y <= y1; ++y, dst += stride) {
        if (side == ART_SIZE) {
            const uint16_t *row = map + (y / TILE_SIZE) * COLS;
            for (int x = x0; x <= x1;) {
                const uint8_t *tile = tiles + row[x / TILE_SIZE] * 64 + (y % TILE_SIZE) * TILE_SIZE;
                int end = (x / TILE_SIZE + 1) * TILE_SIZE;
                if (end > x1 + 1) end = x1 + 1;
                for (; x < end; ++x) dst[x-x0] = palette[tile[x % TILE_SIZE]];
            }
        } else {
            for (int x = x0; x <= x1; ++x) dst[x-x0] = pixel(map, coord[x], coord[y]);
        }
    }
}
