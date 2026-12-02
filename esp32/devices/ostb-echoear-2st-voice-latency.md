# EchoEar-2ST voice latency study

Tested on an OSTB EchoEar-2ST with ESP-IDF 6.0.3 and Muse SDK revision `5de5b3715b68d3d564e707cf33830e3fb42e6020`. The ESP32-S3 has 16 MiB flash and 8 MiB octal PSRAM. The device calls Muse directly over Wi-Fi. The Mac supplies a repeatable spoken prompt and observes USB events and room sound levels.

## What the clocks measure

The user-facing interval runs from the last syllable of the question to the first intelligible sound from the EchoEar. Call setup is a separate interval. The firmware reports when it **receives** Muse’s end-of-speech event, receives decodable reply audio, and completes the first write of audible samples to the codec. An early phone transcript cannot establish any of those speaker times.

The Mac played the same synthesized phrase and aligned its known level pattern to the room microphone. A local 3.58-second speech clip provided a control for the speaker path. The first local match occurred approximately 100 ms after decoding, with envelope correlation 0.64. Room levels alone can also match unrelated sounds. A late or low-confidence match cannot establish that the gadget spoke a particular word. No room recordings or transcripts were retained.

NIST’s mouth-to-ear method motivates using an external acoustic reference. A generated answer has different content from its question. The trials therefore align the question and speaker output separately. These envelope measurements have less identifying information than waveform cross-correlation. [NIST measurement method](https://www.nist.gov/publications/mission-critical-voice-qoe-mouth-ear-latency-measurement-methods)

## Physical limits and observed failure

- The device captures 320 mono samples at 16 kHz per 20 ms block and sends 40 ms appends of 24 kHz PCM16. Each second of mic audio takes 48,000 raw bytes or approximately 64,000 base64 bytes before protocol overhead. Both the upload and the continuous return stream must keep pace for an entire call.
- The board’s six I2S DMA descriptors each hold 240 sample frames. That represents about 90 ms at 16 kHz. The software reply queue holds at most four seconds. During the larger-window trial, the measured queue peaked at 120 ms. A minute-scale delay can accumulate upstream of this queue when the gadget consumes less than one second of media per second of wall time. [ESP-IDF I2S transport](https://docs.espressif.com/projects/esp-idf/en/v6.0.3/esp32s3/api-reference/peripherals/i2s.html)
- The original call-start record selected the wearable profile. A live trace showed Muse detecting speech and then returning `input_suppressed`. The EchoEar-specific standard-profile build retains the authenticated device identity and produced accepted turns. Other hardware testers independently reported the same A/B result. [Muse SDK issue 344](https://github.com/facebookincubator/muse-gadget-sdk/issues/344)
- The idle timer previously ignored speech-level microphone frames successfully sent while awaiting a server event. In a host regression a second call hung up at 45 seconds during continuous simulated speech. The fix counts an uploaded nonquiet frame as activity. Quiet input still expires, and the overall call time limit still applies. The threshold follows the Linux SDK’s minimum PCM RMS of 300. It measures energy rather than recognizing speech.
- The WebSocket sender now masks a frame in place and submits its header and payload together. A host test verifies exact framing and one logical TLS write across short, 16-bit-length and 64-bit-length frames. Actual TLS or TCP segmentation remains implementation-dependent.

## Controlled trials

| Configuration | Prompt end to end-of-speech event at board | Prompt end to first reply audio at board | Prompt end to first audible-level codec write |
| --- | ---: | ---: | ---: |
| Voice3, 16 KiB TCP windows, 36 dB mic | 13.09 s | 14.37 s | Unmeasured |
| Voice3, same transport, 18 dB mic | 13.70 s | 14.70 s | Unmeasured |
| Voice4, 65,535-byte windows and PSRAM network queues, 36 dB mic | 14.70 s | 15.93 s | 15.98 s |
| Voice5, software cryptography, 100% speaker volume | 15.65 s | 16.65 s | 16.71 s |

These are individual trials from one board and one network. The initial 0.85–1.33 s reply times began at the arrival of the server’s end-of-speech event. They excluded the largest delay. The user also reported delays of roughly 150 seconds. A later short-prompt trial reproduced a wait of that order before the first audible reply block reached the firmware. Attribution of that block to a particular sentence remains uncertain.

## How the bottleneck was isolated

In a 5.01-second interval the audio task captured 5.02 seconds of PCM and spent about 0.07 seconds writing the speaker. Up to 2.38 seconds of captured mic blocks in one such interval were rejected when the network uplink queue filled. The playback clock self-test measured about 16.16 kHz. The profiler recorded zero codec write errors and a longest write gap of 30 ms in the completed software-crypto test. Empty blocks during the post-speech tail include normal silence and are not an exact underrun count.

During a 5.34-second network interval, the session spent 2.40 seconds in its call pump, including 0.91 seconds sealing Noise frames and 1.19 seconds in TLS output. It spent another 1.42 seconds in TLS input, 1.07 seconds opening Noise frames, and 0.42 seconds dispatching received frames. These are wall times, and the child stages inside the pump must not be added to the pump again. In 58.09 seconds the device consumed only 31.28 seconds of return PCM. The speaker queue peaked near 100 ms in that interval.

The TCP window experiment tested the bandwidth-delay product while retaining explicit DMA headroom checks. Its fourfold increase alone did not recover real-time throughput. [RFC 7323](https://www.rfc-editor.org/rfc/rfc7323)

Ramjee and colleagues showed the trade-off between playout delay and late packets, including the value of adapting to delay spikes. WebRTC NetEq applies that principle with a periodic audio consumer and adaptive target delay. That approach is relevant to residual arrival jitter. Adding seconds of buffering would worsen an already growing media-clock deficit. Muse’s current ESP32 protocol carries ordered PCM over TLS/WebSocket, so RTP sequence-loss concealment cannot be applied unchanged. [Ramjee et al., IEEE INFOCOM](https://www.microsoft.com/en-us/research/publication/adaptive-playout-mechanisms-packetized-audio-applications-wide-area-networks/) · [WebRTC NetEq](https://webrtc.googlesource.com/src/+/refs/heads/main/modules/audio_coding/neteq/g3doc/index.md)

The hardware trial uses the SDK’s existing AES DMA and cached table-driven GHASH implementation. It retains authenticated TLS and Noise, checks its result against ESP-IDF at startup, bounds its internal staging memory, and wipes cached key-derived state on disconnect. The measured effect on this particular chip matters more than a generic AES benchmark. [McGrew and Viega, GCM performance](https://eprint.iacr.org/2004/193) · [Espressif speed optimization](https://docs.espressif.com/projects/esp-idf/en/stable/esp32s3/api-guides/performance/speed.html)

## Result on the connected board

The installed application is **1.0.0+g5de5b371.voice6**. The speaker is enabled at the user’s requested **100%** and the microphone gain is 36 dB. The update wrote and verified the active app slot and preserved pairing. The GCM cross-check against ESP-IDF passed on the board. Its cumulative counters reached 23,171 accelerated operations and zero fallbacks by the end of the longer test. Those counters include other authenticated connections since boot.

| Voice6 test at 100% | End-of-speech event received | First audible reply PCM received | First audible-level codec write | Candidate room onset |
| --- | ---: | ---: | ---: | ---: |
| Short prompt asking for “seven” | 3.31 s | 144.05 s | 144.12 s | 144.15 s, envelope correlation 0.61 |
| 11.96-second sky-and-sunset question asking for two short sentences | 6.20 s | 6.77 s | 6.84 s | 6.87 s, envelope correlation 0.74 |

All four times are relative to the acoustically aligned end of the Mac’s prompt. The short-prompt trial had an early service completion and a much later audible block. Timing alone cannot identify its words or prove that block belonged to the first completed response.

On the longer call, the board received reply audio about **570 ms** after the server endpoint event arrived, accepted the first audible-level block at the codec about **74 ms** later, and the room envelope matched about **30 ms** after the codec marker. The listener independently described the longer reply as smooth and subsequently reported further successful use of this revision. The device queued 942 audio frames and reported zero dropped frames, malformed audio, malformed event lines, oversized lines or codec write errors. The longest observed interval between writes preceding an audio block was 31 ms.

Acceleration improved the media clock. Over one 62.16-second interval, the board uploaded 54.36 seconds of mic audio and processed 52.88 seconds of return PCM. The software path had processed 31.28 seconds of return PCM in 58.09 seconds. Uplink includes intentional pauses while Muse speaks. Some mic blocks were still rejected on the accelerated short test. On the longer reply, with the microphone gated for playback, the queue briefly reached 2.46 seconds and playback was smooth. Changing the TCP window, gain, or volume alone did not produce that result.

## Repeating the comparison

1. Check the running app version, pairing, voice-session connectivity, saved volume and mic gain. Use a serial monitor that holds modem control lines stable.
2. Keep the Mac and EchoEar in the same positions. Use the same local TTS voice and rate, prompt waveform and Mac output level across trials. Record only timing and level summaries.
3. Before the call, arm the wired-only `>playout.measure` command. It reports the first successful audible-level codec write and a single 1.6-second envelope in 20 ms sample bins. The envelope contains no PCM samples or text. Compare it with the room level pattern and use listener confirmation when the match is weak.
4. Start a call, wait for admission, then play the fixed prompt. Match its acoustic end separately from the start of the reply. Check the server endpoint event, first received audible audio, first codec write and acoustic match. Hang up before starting the next independent trial.
5. Compare the session and audio timing budgets, the media clock versus elapsed call time, the high-water mark of the reply queue and the call-end counters. Treat a service completion without audible data as a separate observation.

Repeated calls and an extended conversation are necessary to characterize typical and tail latency. Two physical trials demonstrate both a smooth longer reply and a large outlier. They do not establish a few-millisecond cloud response or a reliable latency percentile.

### macOS acoustic bench

With the Mac and the paired EchoEar close together, start from an idle, connected home screen. The bench starts a live call, plays a local prompt through the Mac, and compares sound levels from the Mac microphone with the firmware’s speaker envelope. It requires microphone access, FFmpeg, Python 3.10 or later, and the Swift compiler. Run from the SDK’s `esp32/` directory.

```sh
bench=tools/muse/echoear_voice_bench
work=$(mktemp -d)
swiftc -O "$bench/mic-level.swift" -o "$work/mic-level" \
  -Xlinker -sectcreate -Xlinker __TEXT -Xlinker __info_plist -Xlinker "$bench/meter-info.plist"
say -r 158 -o "$work/prompt.aiff" 'Muse, I am testing a longer conversation on this little speaker. Please answer out loud in two short sentences. Why does the sky look blue during the day, and why does it sometimes turn orange at sunset?'
python3 "$bench/long-call.py" --port /dev/cu.usbmodem101 --meter "$work/mic-level" "$work/prompt.aiff"
```

Choose the USB port of the actual EchoEar. The measured long trial used 100% speaker volume and 36 dB mic gain.
