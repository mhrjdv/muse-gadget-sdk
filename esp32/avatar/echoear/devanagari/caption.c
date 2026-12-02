#include "caption.h"
#include "muse_state.h"
#include <hb.h>
#include <hb-ot.h>
#include <string.h>
#include <stdatomic.h>
#include <stdio.h>
#include "layout.inc"

LV_FONT_DECLARE(muse_deva_16)
enum { SLOT_BASE = 0xe000, MAX_GLYPHS = MUSE_CAPTION_MAX };
typedef struct { uint16_t gid; int16_t advance, dx, dy; } placed_t;
static placed_t glyphs[MAX_GLYPHS];
static unsigned used;
static atomic_uint runs, missing;
void muse_deva_report(void)
{
    printf("@face.script runs=%u missing=%u\n", atomic_load(&runs), atomic_load(&missing));
}
static char display[4*MAX_GLYPHS+1];
static lv_font_t shaped;
static hb_font_t *hb_font;
static hb_buffer_t *buffer;

/* UTF-8 bytes of valid Devanagari U+0900..097F and its join controls.
 * A truncated tail is never read past the terminating NUL. */
static bool indic(const unsigned char *p)
{
    return (p[0] == 0xe0 && (p[1] == 0xa4 || p[1] == 0xa5) &&
            p[2] >= 0x80 && p[2] <= 0xbf) ||
           (p[0] == 0xe2 && p[1] == 0x80 && (p[2] == 0x8c || p[2] == 0x8d));
}

static bool describe(const lv_font_t *font, lv_font_glyph_dsc_t *out, uint32_t c, uint32_t next)
{
    (void)font; (void)next;
    if (c - SLOT_BASE >= used) return false;
    const placed_t *g = &glyphs[c - SLOT_BASE];
    /* Bitmaps and glyph IDs stay immutable throughout the draw. */
    if (!muse_deva_16.get_glyph_dsc(&muse_deva_16, out, SLOT_BASE + g->gid, 0)) return false;
    out->adv_w = g->advance;
    out->ofs_x += g->dx;
    out->ofs_y += g->dy;
    return true;
}

static int pixels(int value) { return value < 0 ? -((-value + 32) / 64) : (value + 32) / 64; }

const char *muse_deva_caption(const char *text, const lv_font_t **font)
{
    const unsigned char *p = (const unsigned char *)text;
    while (*p && !indic(p)) ++p;
    if (!*p) return text;
    if (!hb_font) {
        hb_blob_t *blob = hb_blob_create((const char *)layout_data,sizeof(layout_data),
                                         HB_MEMORY_MODE_READONLY,NULL,NULL);
        hb_face_t *face = hb_face_create(blob,0);
        hb_font = hb_font_create(face);
        hb_ot_font_set_funcs(hb_font);
        hb_font_set_scale(hb_font,16*64,16*64);
        hb_face_destroy(face);
        hb_blob_destroy(blob);
        buffer = hb_buffer_create();
    }
    shaped = muse_deva_16;
    shaped.get_glyph_dsc = describe;
    shaped.fallback = *font;
    char *dst = display;
    used = 0;
    p = (const unsigned char *)text;
    while (*p) {
        if (!indic(p)) {
            if (dst == display + sizeof(display)-1) break;
            *dst++ = (char)*p++;
            continue;
        }
        const unsigned char *start = p;
        do { p += 3; } while (indic(p));
        int len = (int)(p-start);
        hb_buffer_clear_contents(buffer);
        hb_buffer_set_script(buffer,HB_SCRIPT_DEVANAGARI);
        hb_buffer_set_direction(buffer,HB_DIRECTION_LTR);
        hb_buffer_add_utf8(buffer,(const char *)start,len,0,len);
        hb_shape(hb_font,buffer,NULL,0);
        unsigned count;
        const hb_glyph_info_t *info = hb_buffer_get_glyph_infos(buffer,&count);
        const hb_glyph_position_t *pos = hb_buffer_get_glyph_positions(buffer,NULL);
        if (!hb_buffer_allocation_successful(buffer) || count > MAX_GLYPHS-used ||
            3*count > (size_t)(display+sizeof(display)-1-dst)) break;
        atomic_fetch_add(&runs, 1);
        int pen=0;
        for (unsigned i=0;i<count;++i) {
            if (!info[i].codepoint) atomic_fetch_add(&missing, 1);
            unsigned code=SLOT_BASE+used;
            int next=pen+pos[i].x_advance;
            glyphs[used++] = (placed_t){info[i].codepoint, pixels(next)-pixels(pen),
                                       pixels(pen+pos[i].x_offset)-pixels(pen), pixels(pos[i].y_offset)};
            *dst++=(char)(0xe0|(code>>12));
            *dst++=(char)(0x80|((code>>6)&63));
            *dst++=(char)(0x80|(code&63));
            pen=next;
        }
    }
    *dst=0;
    *font=&shaped;
    return display;
}
