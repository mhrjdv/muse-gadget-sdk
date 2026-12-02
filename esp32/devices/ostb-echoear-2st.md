<!--
Copyright (c) Meta Platforms, Inc. and affiliates.

Licensed under the Apache License, Version 2.0 (the "License");
you may not use this file except in compliance with the License.
You may obtain a copy of the License at

    http://www.apache.org/licenses/LICENSE-2.0

Unless required by applicable law or agreed to in writing, software
distributed under the License is distributed on an "AS IS" BASIS,
WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
See the License for the specific language governing permissions and
limitations under the License.
-->

# OSTB EchoEar-2ST (experimental)

This profile targets the measured **OSTB EchoEar-2ST** unit: ESP32-S3
revision 0.2, **16 MB quad flash in DIO mode**, and **8 MB octal PSRAM at
80 MHz**. It runs the round LVGL UI with touch controls and ES8311/ES7210
audio. The observed memory differs from the generic N32R8 box label; check
the actual hardware before using this profile. It does not claim compatibility
with all EchoEar variants or stock ESP-VoCat hardware.

References: [official product](https://docs.yishierniao.cn/details/ai/echoear-2st/product.html)
and [user guide](https://docs.yishierniao.cn/details/ai/echoear-2st/user_guide.html).
The [public ESP-VoCat source](https://github.com/78/xiaozhi-esp32/blob/0d576d3d4c049c6f55eaf879725dc23e516511b4/main/boards/espressif/esp-vocat/esp_vocat.cc)
supplies the 184-command ST77916 initialization table, whose functional
sequence matches the original device. Its generic GPIO map does not match
this unit. The table in
[`ostb_echoear_display_init.h`](../components/muse/boards/ostb_echoear_display_init.h)
retains the MIT notice of Shenzhen Xinzhi Future Technology Co., Ltd. and
Project Contributors; it is not Apache-licensed.

## Hardware map

Pins below are specific to the measured unit and the board driver
[`board_ostb_echoear_2st.c`](../components/muse/boards/board_ostb_echoear_2st.c).
I2C addresses are 7-bit.

| Function | Wiring / configuration |
|---|---|
| Display | 1.85-inch round ST77916 LCD, 360×360, QSPI at 40 MHz, RGB565 |
| Display bus | CS GPIO3, CLK GPIO8, D0/D1/D2/D3 GPIO4/5/6/7 |
| Display reset | GPIO9, active low |
| Backlight | GPIO41, noninverted PWM, 20 kHz |
| Shared I2C | SCL GPIO11, SDA GPIO12, 400 kHz device transfers |
| Touch | Address `0x15`; single-finger register-2 packets, polled by LVGL |
| Touch interrupt | GPIO42; not used by this driver |
| Speaker codec | ES8311 at `0x18` |
| Microphone ADC | ES7210 at `0x40`; MIC1/MIC2 stereo capture, mixed by Muse |
| Audio I2S | MCLK GPIO10, BCLK GPIO15, WS GPIO16, DOUT GPIO14, DIN GPIO13 |
| Speaker amplifier | GPIO18 |
| Console | Native USB Serial/JTAG, VID:PID `303A:1001` |
| Power | Physical bottom button; no verified software latch |

The touch decoder rejects multi-touch and out-of-range coordinates. Touch
release or loss releases push-to-talk. The overlay's GPIO0 setting is not a
physical talk-button mapping: this board's `poll_buttons`
returns no GPIO button events. Battery telemetry, IMU and SD wiring/support
are unverified and are not enabled by this port.

## Build

Activate **ESP-IDF v6.0.3** and run from `esp32/`:

```sh
tools/muse/board.sh build echoear
```

The alias `echoear` selects profile `ostb-echoear-2st`, target `esp32s3`, and
build directory `build-muse-ostb-echoear-2st`. It loads these files in order:

1. `sdkconfig.defaults`
2. `devices/sdkconfig.muse`
3. `devices/sdkconfig.muse-ostb-echoear-2st`

The equivalent manual build is:

```sh
idf.py -B build-muse-ostb-echoear-2st -DIDF_TARGET=esp32s3 \
  -DSDKCONFIG=build-muse-ostb-echoear-2st/sdkconfig \
  -DSDKCONFIG_DEFAULTS="sdkconfig.defaults;devices/sdkconfig.muse;devices/sdkconfig.muse-ostb-echoear-2st" build
```

The profile uses the 16 MB `partitions_muse.csv` layout. Follow the
[SDK setup instructions](../README.md#2-build) for local configuration before
pairing. Boards share `managed_components/` and `dependencies.lock`; do not
build different profiles concurrently.

The USB ID is shared by other Espressif boards and cannot identify an EchoEar
on its own. The Muse tools register `OSTB EchoEar-2ST` as alias `echoear` for
port selection and avatar setup. Identify the actual target before flashing;
when several native USB boards are attached, pass the intended port explicitly.

## Controls

- In Muse's setup flow, pick `MuseGadget-XXXXXX`. Enter any displayed pairing
  code on the phone. When the app asks for device confirmation, explicitly
  press the screen; confirmation goes through the existing input handler.
- Once paired, hold the screen microphone to record, then release it to send.
  Settings use the touch screen. There is no physical talk or menu button.
- Use the physical bottom button for power. There's no software power-off,
  so Settings has no Power off option.
- The GPIO button's five-second setup-reset gesture does not apply here.

## Recovery preparation

Keep a full original flash backup outside Git before replacing firmware.
These commands access hardware; the first enters the ROM loader and resets
the device. Replace `PORT` and use a private backup path:

```sh
BK=~/.local/share/muse-gadgets/backups && install -d -m 700 "$BK"   # flash backups: 0600 in a 0700 directory
(umask 077; python -m esptool --chip esp32s3 -p PORT --after no-reset read-flash 0 0x1000000 "$BK/echoear-original.bin")
python -m esptool --chip esp32s3 -p PORT --before no-reset --after no-reset verify-flash 0 "$BK/echoear-original.bin"
```

Keep the device in the loader between reading and verifying: do not power-cycle,
reset or boot the app, which could change NVS and invalidate the comparison.
Verify the backup against the unchanged device before flashing. A full flash
backup contains private device state; keep it and any checksums out of the
contribution. To restore the original layout, use the full backup at offset
zero rather than restoring only the app. For a Muse flash, use
`tools/muse/board.sh flash echoear PORT`, which writes the build's bootloader,
partition table and app at their generated offsets.

## Validation

The EchoEar build passed with ESP-IDF v6.0.1. Its binary is
`0x211000` bytes within a `0x400000`-byte app slot, leaving approximately 48%
free.

Repository checks passed with ESP-IDF v6.0.1: the EchoEar profile, the existing
AIPI full-UI board and the default ESP32-C5 build. All EchoEar overlay settings
were applied. The host suite passed 223 tests without skips; the desktop UI
simulator built with warnings treated as errors and passed its headless CTest.
The focused host test exercises touch packet bounds, press/release/lost-touch
callbacks, rapid taps, and pairing confirmation without recording.

The final port was tested on the measured unit: it pairs with
the Muse app (touch to confirm), touch lines up with the screen, recording
and playback work, it sleeps and wakes on touch, and it reconnects. The
home-network tunnel, image delivery and OTA are configured but weren't
checked on hardware.
The simplified two-microphone stereo capture path has no four-slot TDM or
acoustic echo cancellation integration. No battery, IMU, SD, or software
power-latch behavior is claimed.

## Tested realtime voice build

The voice6 profile adds native Wi-Fi calls on the OSTB EchoEar-2ST. On the awake home screen, tap the microphone once to open a call, speak while the mic ring is visible, and tap again to hang up. Holding from idle records a voice note.

To build this profile from `esp32/` with ESP-IDF v6.0.3, use a fresh build directory.

```sh
idf.py -B build-echoear-realtime -DIDF_TARGET=esp32s3 \
  '-DSDKCONFIG_DEFAULTS=sdkconfig.defaults;devices/sdkconfig.muse;devices/sdkconfig.muse-ostb-echoear-2st;devices/sdkconfig.muse-ostb-echoear-2st-realtime' build
```

The [voice6 archive](firmware/ostb-echoear-2st/echoear-2st-voice6.zip) contains the exact tested app, the bootloader and partition layout used with it, initial OTA data, ESP-IDF flash arguments, the component lockfile, and SHA-256 checksums. The app identifies itself as `1.0.0+g5de5b371.voice6`. See the recovery and hardware identification instructions above before installation. The [latency study](ostb-echoear-2st-voice-latency.md) documents the hardware trials, including the long-delay outlier.

### Call controls on voice7

Tap **Call** on the paired home face to start a Wi-Fi call. The same button shows **Hang up** during dialing and throughout the call. A hold from idle still records a voice note. The thin coral rim shows when the microphone is capturing.

![EchoEar home face with Call and active face with Hang up](ostb-echoear-call-controls.png)

The [voice7 firmware archive](firmware/ostb-echoear-2st/echoear-2st-voice7.zip) contains the app with these controls. It uses the voice6 realtime profile above. To preview the 360 px panel on a desktop, configure the UI simulator with `-DMUSE_SIM_ECHOEAR_VOICE=ON`. Set `paired=true`, `call=true` and `ring=true` in a scenario to show the active state.

### Original Muse on the native Wi-Fi call screen

The 360 × 360 EchoEar displays the original Muse films on a black background. Idle and listening use the supplied blinking, glancing portrait. Thinking shows the purple orb. An active working turn shows Muse typing on a laptop. Connecting uses the wave from the Mac app. Tapping the idle mascot cycles its confetti, cape and making reactions. Speaking uses the same portrait with a local, audio-level-driven mouth and gaze. Error and shutdown hold a still pose. The panel suspends home rendering in Settings and sleep.

The home puts a short activity label under Muse and uses that space for captions when text arrives. The portrait keeps its size and position. A 152 px meter below the three call controls shows input and playback levels during calls. The blue Call pill starts the native call. Each in-call control responds to a single tap. Moving a finger away cancels its action. During the call the left microphone toggles capture, the center handset hangs up and the right speaker toggles playback. A slashed microphone indicates mute. A small coral light shows when the call can accept microphone audio.

The neutral surfaces, slate secondary controls, single action blue and sentence case follow the [supplied Meta brand study](https://www.unfairly.ai/brand-guidelines/meta/). The position of the activity label follows [Muse’s own design description](https://muse.ai/blog/how-we-designed-muse). The local build uses Optimistic AI from the installed Mac app for its 14, 16 and 20 px English UI text, with the SDK font supplying symbols. Menus and Settings share the dark palette and typography.

![EchoEar simulator showing the original Muse and call controls](ostb-echoear-companion.png)

#### Reproduce the local media build

Use the three dark 480 × 480, 24 fps Muse MP4s as inputs. The converter takes the remaining reaction and wave movies from the signed Muse Mac app. The movie pack and the local font subsets stay out of Git. Run these commands from `esp32/` before building the native Wi-Fi realtime profile. The built-in portrait atlas remains available when no local pack exists.

```sh
uv run --with pillow --with numpy --with scipy python avatar/echoear/pack_motion.py \
  --idle /path/to/idle.mp4 --working /path/to/laptop.mp4 --thinking /path/to/orb.mp4
uv run --with fonttools --with brotli python avatar/echoear/pack_type.py
python3 tests/test_echoear_companion.py
python3 tests/test_muse_mic_ring.py
```

The home canvas stays at 192 × 192 before, during and after a caption. The three main films target 12 fps. The renderer picks a frame from elapsed time and copies changed 4 × 4 RGB565 tiles into a 72 KiB PSRAM buffer. The Mac computes the shared tile dictionary from the source pixels. The firmware expands the pack in PSRAM once and reuses it throughout the session. A frame can be selected directly without decoding video or replaying earlier frames. On USB, `face.motion?` reports the active track, cumulative decoded frames, failed decodes and cumulative decoder time in microseconds. `call.mic?` reports call, mute and capture state. Both return counters or flags. Hindi and Marathi captions use 16 px Noto Sans Devanagari with HarfBuzz OpenType shaping, alongside the English UI font for mixed text. The wired idle-only `face.test=hindi` and `face.test=marathi` commands exercise the same caption renderer. `face.script?` reports shaped runs and missing glyphs.

The native Wi-Fi build enables software echo cancellation and a 40 ms reference delay. At full speaker volume, three wired loopback measurements found a 943-sample delay at 16 kHz. The local mute clears queued uplink audio and preserves incoming playback. The SDK’s [voice8 archive](firmware/ostb-echoear-2st/echoear-2st-voice8.zip) remains the earlier illustrated design.

On this EchoEar, the voice12 renderer at 100% speaker volume produced 42 idle frames and 42 thinking frames in separate 3.5-second runs (11.9 fps each). Updating the RGB565 buffer averaged 1.9 ms for idle and 1.7 ms for thinking. The confetti test ran at its encoded 6 fps. The board reported zero frame errors. Fixed Hindi and Marathi replies exercised seven and six Devanagari runs respectively, with zero missing glyphs. These are on-device rendering measurements. The desktop regression compares the portrait pixel for pixel before and after a caption appears and exercises each call control at its center or edge, including a cancelled handset drag.

Voice13 polls touch on a 12 ms LVGL timer and moves the display task off the audio core. The owner confirmed two mute taps, two speaker taps and one hang-up on the physical board. USB confirmed the call ended. The short live scheduling comparison ended before its prompt, so it does not establish a sustained in-call frame-rate gain.

```sh
uv run --with pillow python tests/test_echoear_call_layout.py /path/to/muse_simulator
```

### Voice15 speaker playback

Native Wi-Fi calls use unity digital gain. Volume and mute follow the owner's saved settings. The optional extra gain tested in voice14 produced audible cracking on this unit and was removed. The display uses the audio-priority scheduling from voice12 and the call dock retains the single-tap controls.

A 100 ms startup and refill reserve absorbs uneven Wi-Fi delivery. At the boundary of missing audio, the speaker ramps into or out of silence over 2 ms. Continuous PCM passes through unchanged, and the echo canceller receives the samples written to the codec. End-of-call diagnostics count short playback gaps bracketed by audible PCM separately from the ends of phrases.

After installing voice15, the board reconnected with the saved speaker volume at 100%. A short native Wi-Fi call received 455 audio frames with zero drops, malformed audio frames, speech-bracketed gaps, empty-tail blocks or codec write errors. The longest interval between writes was 33 ms. These are board-side measurements for one reply.
