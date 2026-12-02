"""Run the EchoEar realtime voice acoustic trial on a Mac and report timing and level summaries."""

import argparse, array, bisect, json, math, re, statistics, subprocess, sys, threading, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from mg_confirm import Console

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("prompt", type=Path, help="A local audio file to play through the Mac speakers")
parser.add_argument("--port", required=True, help="EchoEar USB serial port")
parser.add_argument("--meter", type=Path, required=True, help="Compiled macOS mic-level executable")
args = parser.parse_args()
if not args.prompt.is_file() or not args.meter.is_file():
    parser.error("The prompt and compiled meter must both exist.")
now = time.monotonic
start = now()


def report(s):
    print(f"+{now() - start:.2f}s {s}", flush=True)


p = Console(args.port)


def audio_ref(path):
    pcm = array.array("h")
    pcm.frombytes(
        subprocess.check_output(
            [
                "ffmpeg",
                "-loglevel",
                "error",
                "-i",
                str(path),
                "-ac",
                "1",
                "-ar",
                "16000",
                "-f",
                "s16le",
                "pipe:1",
            ]
        )
    )
    return [
        10 * math.log10(max(1, sum(x * x for x in pcm[i : i + 320]) / 320) / 32768**2)
        for i in range(0, len(pcm) - 319, 320)
    ]


def match(ref, lo, hi):
    obs = list(levels)
    ts = [t for t, _ in obs]
    if not ts or ts[-1] < lo + len(ref) * 0.02:
        return (None, 0)
    shape = [max(-52, x) for x in ref]
    avg = statistics.mean(shape)
    shape = [x - avg for x in shape]
    best = (None, -1)
    cand = lo
    while cand < hi and cand + len(ref) * 0.02 <= ts[-1]:
        vals = [obs[min(len(obs) - 1, bisect.bisect_left(ts, cand + i * 0.02))][1] for i in range(len(ref))]
        avg = statistics.mean(vals)
        vals = [x - avg for x in vals]
        corr = sum(x * y for x, y in zip(shape, vals)) / max(
            1e-6, (sum(x * x for x in shape) * sum(x * x for x in vals)) ** 0.5
        )
        if corr > best[1]:
            best = (cand, corr)
        cand += 0.02
    return best


prompt_file = args.prompt
prompt_ref = audio_ref(prompt_file)
meter = subprocess.Popen(
    [str(args.meter.resolve()), str(240 + math.ceil(len(prompt_ref) * 0.02))],
    stdout=subprocess.PIPE,
    stderr=subprocess.DEVNULL,
    text=True,
)
levels = []


def collect():
    for line in meter.stdout:
        try:
            t, db = map(float, line.split())
        except ValueError:
            continue
        levels.append((t, db))


threading.Thread(target=collect, daemon=True).start()
events = {}
envelope = []
last_status = None


def setevent(key):
    if key not in events:
        events[key] = now()
        report(key)


def read(seconds, stop=None):
    global envelope, last_status
    until = now() + seconds
    while now() < until:
        for b in p.read_lines(0.02):
            if re.fullmatch(rb"@version [A-Za-z0-9.+_-]{1,64}", b):
                setevent("firmware answered")
            if b"link.fast_gcm:" in b and b"self-test" in b:
                report(
                    "Hardware GCM self-test "
                    + (
                        "passed"
                        if b"passed" in b or b" ok" in b
                        else "reported; verify activation separately"
                    )
                )
            if b"Failed to allocate memory" in b:
                report("Memory allocation error reported.")
            if b"muse_call: response done" in b:
                result = next(
                    (v for v in ("completed", "cancelled", "failed", "incomplete") if v.encode() in b),
                    "unspecified",
                )
                report("Service response status: " + result)
            if b"playback filtered:" in b:
                m = re.search(rb"alternate=(\d+) retired=(\d+)", b)
                if m:
                    report(f"Alternate audio frames ignored {int(m[1])}; retired {int(m[2])}")
            if b"@status " in b:
                try:
                    d = json.loads(b.split(b"@status ", 1)[1])["device"]
                    st = (
                        d["wifi"]["state"] == "connected",
                        d["hatch"]["state"] == "Connected",
                        int(d["mic_gain"]),
                        int(d["volume"]),
                    )
                    if st != last_status:
                        report(f"Wi-Fi, Muse, mic dB, volume: {st}")
                        last_status = st
                except (KeyError, ValueError, TypeError):
                    pass
            if b"@playout levels " in b:
                m = re.search(rb"@playout levels ([0-9a-f]{160})", b)
                if m:
                    envelope = [x - 84 for x in bytes.fromhex(m[1].decode())]
                    setevent("envelope available")
            for key, needle in [
                ("armed", b"@playout armed"),
                ("call requested", b"muse_call: calling:"),
                ("live", b" live after "),
                ("voiced upload", b"first voiced microphone upload"),
                ("endpoint", b"server detected end of speech"),
                ("suppression", b"server suppressed microphone input"),
                ("reply received", b"muse_call: reply audio:"),
                ("codec write", b"@playout start"),
                ("reply done", b"muse_call: response done"),
                ("ended", b" audio frames played,"),
            ]:
                if needle in b:
                    setevent(key)
            for pat, label in [
                (
                    rb"authenticated GCM operations: accelerated=(\d+) fallback=(\d+)",
                    "GCM accelerated, fallback",
                ),
                (
                    rb"wall=(\d+) pump=(\d+) seal=(\d+) tls_tx=(\d+) tls_rx=(\d+) open=(\d+) dispatch=(\d+) dma_free=(\d+)",
                    "session wall,pump,seal,tls_tx,tls_rx,open,dispatch ms; DMA largest B",
                ),
                (
                    rb"wall=(\d+) read=(\d+) write=(\d+) capture=(\d+) rejected=(\d+)",
                    "audio wall,read,write,capture,rejected ms",
                ),
                (
                    rb"live_ms=(\d+) mic_ms=(\d+) pcm_ms=(\d+) rx_kib=(\d+) queue_peak_ms=(\d+)",
                    "live_ms,mic_ms,pcm_ms,rx_KiB,peak_queue_ms",
                ),
                (
                    rb"after ([\d.]+)s; (\d+) audio frames played, (\d+) dropped, (\d+) bad audio, (\d+) bad lines, (\d+) long lines skipped",
                    "call_s,frames,dropped,bad_audio,bad_json,oversize",
                ),
                (rb"speech-bracketed gaps=(\d+) max_gap_ms=(\d+)", "speech gaps, longest gap ms"),
                (
                    rb"longest_write_gap_ms=(\d+) empty_in_tail=(\d+) write_errors=(\d+)",
                    "max_write_gap_ms,empty_tail,write_errors",
                ),
                (rb"mic uplink: (\d+) appends, (\d+) above quiet floor", "mic_all,audible"),
                (rb"self-test: capture (\d+) Hz, playback (\d+) Hz", "input_clock_hz,output_clock_hz"),
            ]:
                m = re.search(pat, b)
                if m:
                    report(label + " = " + ",".join(v.decode() for v in m.groups()))
        if stop and stop in events:
            return True
    return False


try:
    limit = now() + 32
    while now() < limit and not ("firmware answered" in events and last_status and last_status[:2] == (True, True)):
        p.send(b"\n>version\n>status\n")
        read(1.5)
    if "firmware answered" not in events or not last_status or last_status[:2] != (True, True):
        raise RuntimeError("The firmware and its Wi-Fi voice session must be online.")
    # USB can answer before Core Audio has delivered its first callback.
    meter_deadline = now() + 8
    while not levels and meter.poll() is None and now() < meter_deadline:
        read(0.1)
    if not levels or abs(now() - levels[-1][0]) >= 2:
        raise RuntimeError("No synchronized room levels. Check macOS microphone permission.")
    p.send(b"\n>wake\n>page=face\n>playout.measure\n")
    if not read(4, "armed"):
        raise RuntimeError("Speaker measurement did not arm")
    read(0.5)
    events.clear()
    p.send(b"\n>key=talk,100\n")
    if not read(20, "live"):
        raise RuntimeError("Test call did not go live")
    read(0.8)
    prompt_at = now()
    player = subprocess.Popen(["/usr/bin/afplay", str(prompt_file)])
    report("Playing fixed prompt.")
    while player.poll() is None:
        read(0.05)
    end = now()
    report("Mac prompt playback finished.")
    read(1.5)
    t, r = match(prompt_ref, prompt_at - 0.20, prompt_at + 1)
    voice_end = (
        t + (max(i for i, x in enumerate(prompt_ref) if x > -45) + 1) * 0.02 if t and r >= 0.50 else end
    )
    report(
        f"Prompt envelope correlation {r:.2f}; end reference {'acoustic' if t and r >= 0.5 else 'player completion'}."
    )
    limit = voice_end + 155
    while now() < limit and "ended" not in events:
        read(0.3)
        if "reply done" in events and envelope and now() > events["reply done"] + 4:
            break
    for key in ("endpoint", "reply received", "codec write"):
        if key in events:
            report(f"Prompt end to {key}: {events[key] - voice_end:.3f} s")
    if envelope and "codec write" in events:
        marker = events["codec write"]
        t, r = match(envelope, marker - 0.25, min(now() - len(envelope) * 0.02, marker + 1.5))
        if t is not None:
            report(
                f"Local envelope: peak {max(envelope)} dBFS; near-write room correlation {r:.3f}, candidate lag {t - marker:.3f} s."
            )
            if r >= 0.60:
                report(
                    f"Candidate acoustic reply onset {t - voice_end:.3f} s after prompt (confirm against listener)."
                )
            else:
                report("Acoustic onset could not be confidently identified.")
    if "ended" not in events:
        p.send(b"\n>key=talk,100\n")
        read(25, "ended")
    read(2)
finally:
    p.close()
    if meter.poll() is None:
        meter.terminate()
    meter.wait(timeout=3)
