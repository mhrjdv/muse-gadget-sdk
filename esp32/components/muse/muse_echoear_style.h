#pragma once

/* Native Wi-Fi EchoEar UI. Dark slate surfaces keep the mascot and the one
 * primary action readable on the round panel. */
#if CONFIG_MUSE_BOARD_OSTB_ECHOEAR_2ST && CONFIG_MUSE_REALTIME_VOICE && !CONFIG_MUSE_GADGET_BLE_AUDIO
#define ECHOEAR_CALL_BUTTON 1
#else
#define ECHOEAR_CALL_BUTTON 0
#endif

enum {
    ECHO_INK = 0x0a1317, ECHO_SURFACE = 0x1c2b33, ECHO_PRESSED = 0x30414b,
    ECHO_RULE = 0x26353e, ECHO_TEXT = 0xf1f4f7, ECHO_MUTED = 0xb2bec7,
    ECHO_ACTION = 0x0457cb, ECHO_LINK = 0x80b9ff, ECHO_END = 0xb83444
};
