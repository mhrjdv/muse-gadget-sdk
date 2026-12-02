#pragma once
#include "lvgl.h"

/* On a fresh caption, shape runs of Devanagari and return the matching label
 * font. The two home caption labels share one visible reply on the UI thread. */
const char *muse_deva_caption(const char *text, const lv_font_t **font);

void muse_deva_report(void);
