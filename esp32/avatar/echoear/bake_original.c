/* Host-only offline export of the original SDK mascot. The original renderer
 * supplies all poses, fur/face masks, palette roles and facial marks. */
#include <string.h>
static float geometry[20];
#define MUSE_PIXEL_POSE_OBSERVER(j, hands, feet_) do { \
    float v[] = {(j).cx,(j).cy,(j).a,(j).b,(j).fx,(j).fy,(j).fa,(j).fb, \
                 (hands)[0].x,(hands)[0].y,(hands)[0].angle,(hands)[1].x,(hands)[1].y,(hands)[1].angle, \
                 (feet_)[0].x,(feet_)[0].y,(feet_)[0].angle,(feet_)[1].x,(feet_)[1].y,(feet_)[1].angle}; \
    memcpy(geometry,v,sizeof(geometry)); \
} while (0)
#include "../muse_pixel.c"

#include <stdio.h>

int main(int argc, char **argv)
{
    if (argc != 2) return 2;
    const char *name = argv[1];
    muse_pose_t pose = {.mode = MUSE_MODE_IDLE, .mode_t = 1, .t = 1};
    if (!strcmp(name, "listen")) pose.mode = MUSE_MODE_LISTENING;
    if (!strcmp(name, "thinking")) pose.mode = MUSE_MODE_THINKING;
    if (!strcmp(name, "error")) pose.mode = MUSE_MODE_ERROR;
    if (!strcmp(name, "sleep")) pose.mode = MUSE_MODE_OFF;
    if (!strcmp(name, "happy")) pose.happy = 0.85f;
    if (!strcmp(name, "speak") || !strcmp(name, "open")) {
        pose.mode = MUSE_MODE_SPEAKING;
        pose.level = .46f;
    }
    muse_pixel_set_background(0);
    /* Use a common neutral body for the blink and the two mouth shapes.
     * The expression stamps themselves are the originals, including their glints. */
    muse_pixel_render(&pose);
    if (!strcmp(name, "blink") || pose.mode == MUSE_MODE_SPEAKING) {
        int min_x = W, max_x = -1, min_y = H, max_y = -1;
        for (int y=0; y<H; ++y) for (int x=0; x<W; ++x) {
            int i=y*W+x;
            if (s_mask[i] != M_FACE) continue;
            if (s_fb[i] == C_IRIS || s_fb[i] == C_SHINE) {
                if (x<min_x) min_x=x;
                if (x>max_x) max_x=x;
                if (y<min_y) min_y=y;
                if (y>max_y) max_y=y;
                if (!strcmp(name,"blink")) s_fb[i]=C_SKIN;
            }
            if (pose.mode == MUSE_MODE_SPEAKING && (s_fb[i]==C_MOUTH || s_fb[i]==C_TONGUE)) s_fb[i]=C_SKIN;
        }
        if (max_x>=min_x) {
            int cx=(min_x+max_x+1)/2, cy=(min_y+max_y+1)/2;
            if (!strcmp(name,"blink")) {
                draw_eye(cx-5,cy,0,EYES_NORMAL,0,0);
                draw_eye(cx+5,cy,0,EYES_NORMAL,0,0);
            } else {
                draw_mouth(cx,cy+3,MOUTH_TALK,!strcmp(name,"open") ? .45f : .08f);
            }
        }
    }
    uint8_t data[W*H*5];
    for (int i=0;i<W*H;++i) {
        uint8_t c=s_fb[i];
        uint16_t rgb=s_pal[c];
        data[5*i+0]=(uint8_t)(((rgb>>11)*255+15)/31);
        data[5*i+1]=(uint8_t)((((rgb>>5)&63)*255+31)/63);
        data[5*i+2]=(uint8_t)(((rgb&31)*255+15)/31);
        data[5*i+3]=s_mask[i];
        data[5*i+4]=c==C_IRIS ? 1 : c==C_SHINE ? 2 : c==C_MOUTH ? 3 : c==C_TONGUE ? 4 :
                    c==C_BROW ? 5 : (c==C_BLUSH || c==C_BLUSHD) ? 6 : 0;
    }
    if (fwrite(geometry,sizeof(float),20,stdout)!=20) return 1;
    return fwrite(data,1,sizeof(data),stdout)==sizeof(data) ? 0 : 1;
}
