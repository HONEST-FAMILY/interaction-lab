import argparse
import functools
import http.server
import json
import os
import re
import shutil
import socketserver
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
FFMPEG = os.environ.get("FFMPEG") or ("C:/Users/ssa41/bin/ffmpeg.exe" if os.path.exists("C:/Users/ssa41/bin/ffmpeg.exe") else "ffmpeg")
FFPROBE = str(Path(FFMPEG).with_name(Path(FFMPEG).name.replace("ffmpeg", "ffprobe"))) if "ffmpeg" in Path(FFMPEG).name else "ffprobe"
LOW = 0x00004000 if os.name == "nt" else 0
COLOR = ["-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709", "-color_range", "tv"]
SR = 48000


def run(cmd, capture=False):
    r = subprocess.run([str(c) for c in cmd], capture_output=capture, text=capture, creationflags=LOW)
    if r.returncode != 0:
        raise SystemExit(f"failed: {' '.join(str(c) for c in cmd)[:300]}\n{(r.stderr or '')[-1500:] if capture else ''}")
    return r


def probe(path):
    r = run([FFPROBE, "-v", "error", "-show_entries", "format=duration,size:stream=codec_type,codec_name,width,height,r_frame_rate,sample_rate,channels",
             "-of", "json", path], capture=True)
    j = json.loads(r.stdout)
    v = next((s for s in j["streams"] if s["codec_type"] == "video"), None)
    au = next((s for s in j["streams"] if s["codec_type"] == "audio"), None)
    fps = 0.0
    if v and v.get("r_frame_rate"):
        n, d = v["r_frame_rate"].split("/")
        fps = float(n) / float(d or 1)
    return {"dur": float(j["format"]["duration"]), "size": int(j["format"]["size"]), "w": v and v["width"], "h": v and v["height"], "fps": fps,
            "audio": au is not None, "sr": au and int(au.get("sample_rate", 0))}


class Synth:
    def __init__(self, dur, seed):
        self.n = int(SR * dur)
        self.rng = np.random.default_rng(seed)
        self.L = np.zeros(self.n)
        self.R = np.zeros(self.n)

    def tt(self, d):
        return np.arange(int(d * SR)) / SR

    def add(self, sig, t0, gain=1.0, pan=0.0):
        i0 = int(round(t0 * SR))
        if i0 >= self.n:
            return
        if i0 < 0:
            sig = sig[-i0:]
            i0 = 0
        k = min(len(sig), self.n - i0)
        left, right = (sig[:k, 0], sig[:k, 1]) if sig.ndim == 2 else (sig[:k], sig[:k])
        self.L[i0:i0 + k] += left * np.cos((pan + 1) * np.pi / 4) * gain
        self.R[i0:i0 + k] += right * np.sin((pan + 1) * np.pi / 4) * gain

    def filt(self, x, kind, *cut, order=2):
        from scipy.signal import butter, lfilter
        w = [min(0.99, c / (SR / 2)) for c in cut]
        b, a = butter(order, w if len(w) > 1 else w[0], kind)
        return lfilter(b, a, x)

    def buk(self, d=0.9, f0=118, f1=52):
        t = self.tt(d)
        f = f1 + (f0 - f1) * np.exp(-t * 28)
        body = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 5.5)
        skin = self.filt(self.rng.standard_normal(len(t)), "low", 900) * np.exp(-t * 40) * 0.35
        return (body + skin) * np.minimum(1, t / 0.0015) * 0.9

    def ttak(self, d=0.22, f=1650):
        t = self.tt(d)
        n = self.filt(self.rng.standard_normal(len(t)), "band", f * 0.7, f * 1.6) * np.exp(-t * 70)
        ping = np.sin(2 * np.pi * f * 0.56 * t) * np.exp(-t * 55) * 0.5
        return (n * 1.4 + ping) * 0.55

    def jing(self, d=4.5, f=96):
        t = self.tt(d)
        sig = np.zeros_like(t)
        bend = 1 - 0.012 * (1 - np.exp(-t * 1.2))
        for k, a, dec in [(1.0, 1.0, 0.9), (1.47, 0.55, 1.4), (2.02, 0.4, 1.9), (2.63, 0.25, 2.6), (3.38, 0.16, 3.3), (4.12, 0.09, 4.2)]:
            sig += a * np.sin(2 * np.pi * np.cumsum(f * k * bend) / SR) * np.exp(-t * dec * 0.55)
        swell = np.minimum(1, t / 0.035) * (1 + 0.6 * np.exp(-((t - 0.25) / 0.2) ** 2))
        trem = 1 + 0.18 * np.sin(2 * np.pi * 4.2 * t) * np.minimum(1, t / 0.6)
        return self.filt(sig * swell * trem, "low", 2400) * 0.42

    def whoosh(self, d=0.6, lo=300, hi=4000, rise=True):
        t = self.tt(d)
        n = self.rng.standard_normal(len(t))
        env = np.sin(np.pi * np.clip(t / d, 0, 1)) ** 1.6
        out = np.zeros_like(t)
        steps = 12
        for i in range(steps):
            a, b = int(len(t) * i / steps), int(len(t) * (i + 1) / steps)
            x = i / (steps - 1)
            c = lo * (hi / lo) ** (x if rise else 1 - x)
            out[a:b] = self.filt(n, "band", c * 0.7, c * 1.4)[a:b]
        return out * env * 0.35

    def crackle(self, d, density=26):
        t = self.tt(d)
        sig = np.zeros_like(t)
        for p in self.rng.integers(0, max(1, len(t) - 2000), int(d * density)):
            k = self.rng.integers(60, 600)
            sig[p:p + k] += self.rng.standard_normal(k) * np.exp(-np.arange(k) / (k / 5)) * self.rng.uniform(0.2, 1.0)
        sig = self.filt(sig, "high", 1800)
        rumble = self.filt(self.rng.standard_normal(len(t)), "low", 220) * 0.25
        env = np.minimum(1, t / 0.4) * np.minimum(1, (d - t) / 0.6)
        return (sig * 0.22 + rumble) * env

    def tick(self, f=2400, d=0.05):
        t = self.tt(d)
        return np.sin(2 * np.pi * f * t) * np.exp(-t * 120) * 0.35

    def drone(self, d, f=55):
        t = self.tt(d)
        sig = np.sin(2 * np.pi * f * t) + 0.35 * np.sin(2 * np.pi * f * 1.5 * t) + 0.2 * np.sin(2 * np.pi * f * 2 * t)
        env = np.minimum(1, t / 1.2) * np.minimum(1, (d - t) / 1.0)
        return self.filt(sig, "low", 400) * env * 0.16

    def file(self, src, start=None, d=None, at=None, rate=1.0, rev=False, fade=0.05, norm=True):
        x = load_audio(str((self.base / src).resolve()))
        if rev:
            x = x[::-1]
        if rate != 1.0:
            from fractions import Fraction
            from scipy.signal import resample_poly
            r = Fraction(rate).limit_denominator(200)
            x = resample_poly(x, r.denominator, r.numerator, axis=0)
        level = np.abs(x).max(1)
        top = level.max() + 1e-12
        if start is None:
            i0 = max(0, int(np.argmax(level > top * 0.01)) - int(0.003 * SR))
        else:
            i0 = int(round(start * SR))
        x = x[i0:].copy()
        if at is not None:
            k = int(0.01 * SR)
            smooth = np.convolve(np.abs(x).max(1), np.ones(k) / k, "same")
            shift = int(np.argmax(smooth)) - int(round(at * SR))
            x = x[shift:] if shift > 0 else np.vstack([np.zeros((-shift, 2)), x])
            if shift > 0:
                m = min(len(x), int(0.005 * SR))
                x[:m] *= np.linspace(0, 1, m)[:, None]
        if d is not None and len(x) > int(d * SR):
            x = x[:int(d * SR)]
            m = min(len(x), int(fade * SR))
            if m:
                x[-m:] *= np.linspace(1, 0, m)[:, None] ** 1.5
        if norm:
            x = x / (np.abs(x).max() + 1e-12)
        return x

    def write(self, path, fade=0.8):
        env = np.ones(self.n)
        k = int(SR * fade)
        if k:
            env[-k:] = np.linspace(1, 0, k) ** 1.5
        mix = np.stack([self.L * env, self.R * env], 1)
        mix = mix / (np.max(np.abs(mix)) + 1e-9) * 0.89
        with wave.open(str(path), "wb") as w:
            w.setnchannels(2)
            w.setsampwidth(2)
            w.setframerate(SR)
            w.writeframes((mix * 32767).astype(np.int16).tobytes())


@functools.lru_cache(maxsize=None)
def load_audio(path):
    r = subprocess.run([FFMPEG, "-hide_banner", "-loglevel", "error", "-i", path, "-f", "f32le", "-ac", "2", "-ar", str(SR), "-"],
                       capture_output=True, creationflags=LOW)
    if r.returncode or not r.stdout:
        raise SystemExit(f"cannot read {path}: {r.stderr.decode(errors='replace')[-300:]}")
    return np.frombuffer(r.stdout, np.float32).reshape(-1, 2).astype(np.float64)


def loudnorm(src, dst, lufs, tp):
    flt = f"loudnorm=I={lufs}:TP={tp}:LRA=11"
    r = subprocess.run([FFMPEG, "-hide_banner", "-nostats", "-i", src, "-af", flt + ":print_format=json", "-f", "null", "-"],
                       capture_output=True, text=True, creationflags=LOW)
    m = re.findall(r"\{[^{}]+\}", r.stderr)
    if not m:
        raise SystemExit("loudnorm measure failed")
    j = json.loads(m[-1])
    flt2 = (f"{flt}:measured_I={j['input_i']}:measured_TP={j['input_tp']}:measured_LRA={j['input_lra']}"
            f":measured_thresh={j['input_thresh']}:offset={j['target_offset']}:linear=true")
    run([FFMPEG, "-hide_banner", "-loglevel", "error", "-y", "-i", src, "-af", flt2, "-ar", str(SR), "-ac", "2", dst])


def measure_loudness(path):
    r = subprocess.run([FFMPEG, "-hide_banner", "-nostats", "-i", path, "-af", "ebur128=peak=true", "-f", "null", "-"],
                       capture_output=True, text=True, creationflags=LOW)
    i = re.findall(r"I:\s+(-?[\d.]+) LUFS", r.stderr)
    p = re.findall(r"Peak:\s+(-?[\d.]+|-inf) dBFS", r.stderr)
    return (float(i[-1]) if i else None), (float(p[-1]) if p and p[-1] != "-inf" else None)


def cmd_new(a):
    dst = Path(a.dir)
    dst.mkdir(parents=True, exist_ok=True)
    for f in ("index.html", "kit.js"):
        shutil.copy2(HERE / "comp" / f, dst / f)
    src = HERE / "examples" / a.example if a.example else HERE / "comp"
    for f in ("brand.js", "sound.json", "groups.json"):
        if (src / f).exists() and not (dst / f).exists():
            shutil.copy2(src / f, dst / f)
    print("ready", dst, "files:", sorted(p.name for p in dst.iterdir()))


def cmd_serve(a):
    class H(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *x):
            pass

        def end_headers(self):
            self.send_header("Cache-Control", "no-store")
            super().end_headers()

    socketserver.ThreadingTCPServer.allow_reuse_address = True
    with socketserver.ThreadingTCPServer(("127.0.0.1", a.port), functools.partial(H, directory=str(Path(a.dir).resolve()))) as s:
        print(f"http://127.0.0.1:{a.port}/index.html  (16:9)  |  ?w=1080&h=1920 (9:16)  |  &play=1 &debug=1 &t=SECONDS", flush=True)
        s.serve_forever()


def cmd_sound(a):
    ev = json.loads(Path(a.events).read_text(encoding="utf-8"))
    s = Synth(float(ev["dur"]), int(ev.get("seed", 2305)))
    s.base = Path(a.events).resolve().parent
    for e in ev["events"]:
        fn = getattr(s, e["type"])
        kw = {k: v for k, v in e.items() if k not in ("type", "t", "gain", "pan")}
        s.add(fn(**kw), e["t"], e.get("gain", 1.0), e.get("pan", 0.0))
    raw = Path(a.out).with_suffix(".raw.wav")
    s.write(raw, float(ev.get("fade", 0.8)))
    loudnorm(str(raw), a.out, a.lufs, a.tp)
    i, p = measure_loudness(a.out)
    if i is not None and i < a.lufs - 0.5:
        print(f"peaks limited: {i} LUFS at {a.tp} dBFS before")
        raw_i, _ = measure_loudness(str(raw))
        lim = Path(a.out).with_suffix(".lim.wav")
        for extra in (1, 2.5, 4, 5.5, 7):
            run([FFMPEG, "-hide_banner", "-loglevel", "error", "-y", "-i", str(raw), "-af",
                 f"volume={a.lufs - raw_i + extra:.2f}dB,alimiter=limit={10 ** ((a.tp - 1) / 20):.4f}:attack=2:release=50:level=disabled",
                 "-ar", str(SR), "-ac", "2", str(lim)])
            loudnorm(str(lim), a.out, a.lufs, a.tp)
            i, p = measure_loudness(a.out)
            if i >= a.lufs - 0.5:
                break
        os.remove(lim)
    os.remove(raw)
    print(f"wrote {a.out} {ev['dur']}s  {i} LUFS  peak {p} dBFS")


def cmd_mux(a):
    v = probe(a.video)
    run([FFMPEG, "-hide_banner", "-loglevel", "error", "-y", "-i", a.video, "-i", a.audio, "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy",
         "-af", f"apad=whole_dur={v['dur']:.4f}", "-t", f"{v['dur']:.4f}", "-c:a", "aac", "-b:a", "192k", "-ar", str(SR), "-ac", "2",
         "-movflags", "+faststart", a.out])
    o = probe(a.out)
    print(f"wrote {a.out} {o['w']}x{o['h']} {o['fps']:g}fps {o['dur']:.2f}s audio={o['audio']} {o['size'] / 1e6:.2f}MB")


def parse_clip(spec):
    m = re.fullmatch(r"(.+?)(?:@([\d.]+))?(?:\+([\d.]+))?", spec)
    return m.group(1), float(m.group(2) or 0), (float(m.group(3)) if m.group(3) else None)


def cmd_join(a):
    W, H = (int(x) for x in a.size.lower().split("x"))
    ins, parts, n = [], [], 0
    for k, spec in enumerate(a.clips):
        path, t0, dur = parse_clip(spec)
        info = probe(path)
        dur = dur if dur is not None else info["dur"] - t0
        ins += ["-ss", f"{t0:.4f}", "-t", f"{dur:.4f}", "-i", path]
        v = (f"[{n}:v]fps={a.fps},scale={W}:{H}:force_original_aspect_ratio=decrease:flags=lanczos,pad={W}:{H}:(ow-iw)/2:(oh-ih)/2:color=black,"
             f"setsar=1,format=yuv420p,trim=duration={dur:.4f},setpts=PTS-STARTPTS[v{k}]")
        if info["audio"]:
            au = f"[{n}:a]aresample={SR},aformat=channel_layouts=stereo,apad=whole_dur={dur:.4f},atrim=duration={dur:.4f},asetpts=PTS-STARTPTS[a{k}]"
        else:
            au = f"anullsrc=channel_layout=stereo:sample_rate={SR},atrim=duration={dur:.4f}[a{k}]"
        parts += [v, au]
        n += 1
    cat = "".join(f"[v{k}][a{k}]" for k in range(n)) + f"concat=n={n}:v=1:a=1[vc][ac]"
    fc = ";".join(parts + [cat, "[vc]scale=flags=lanczos+accurate_rnd+full_chroma_int:out_color_matrix=bt709:out_range=tv,format=yuv420p[vo]"])
    run([FFMPEG, "-hide_banner", "-loglevel", "error", "-y"] + ins + ["-filter_complex", fc, "-map", "[vo]", "-map", "[ac]",
         "-c:v", "libx264", "-preset", "slow", "-crf", str(a.crf), "-profile:v", "high", "-g", str(int(a.fps * 2)), "-r", str(a.fps)] + COLOR +
        ["-c:a", "aac", "-b:a", "192k", "-ar", str(SR), "-ac", "2", "-movflags", "+faststart", a.out])
    o = probe(a.out)
    print(f"wrote {a.out} {o['w']}x{o['h']} {o['fps']:g}fps {o['dur']:.2f}s audio={o['audio']} {o['size'] / 1e6:.2f}MB")


def frame_motion(path, w=640):
    info = probe(path)
    h = max(2, round(w * info["h"] / info["w"] / 2) * 2)
    pr = subprocess.Popen([FFMPEG, "-v", "error", "-i", path, "-vf", f"scale={w}:{h}:flags=area,format=gray", "-f", "rawvideo", "-"],
                          stdout=subprocess.PIPE, creationflags=LOW)
    size = w * h
    prev = None
    first = None
    mean, share = [], []
    while True:
        buf = pr.stdout.read(size)
        if len(buf) < size:
            break
        cur = np.frombuffer(buf, np.uint8).astype(np.int16).reshape(h, w)
        if first is None:
            first = cur
        if prev is not None:
            dd = np.abs(cur - prev)
            mean.append(float(dd.mean()))
            share.append(float((dd > 12).mean()))
        prev = cur
    pr.wait()
    return np.array(mean), np.array(share), first, info


def color_counts(path, every, info):
    w = 240
    h = max(2, round(w * info["h"] / info["w"] / 2) * 2)
    raw = subprocess.run([FFMPEG, "-v", "error", "-i", path, "-vf", f"fps=1/{every},scale={w}:{h}:flags=area,format=rgb24", "-f", "rawvideo", "-"],
                         capture_output=True, creationflags=LOW).stdout
    n = len(raw) // (w * h * 3)
    fr = np.frombuffer(raw[: n * w * h * 3], np.uint8).reshape(n, h * w, 3).astype(np.int32)
    out = []
    for i in range(n):
        q = (fr[i] // 16) * 16 + 8
        keys, cnt = np.unique(q, axis=0, return_counts=True)
        order = np.argsort(-cnt)
        reps = []
        for j in order:
            if cnt[j] / len(q) < 0.004:
                break
            c = keys[j]
            for r in reps:
                if np.abs(r[0] - c).sum() <= 56:
                    r[1] += cnt[j]
                    break
            else:
                reps.append([c, cnt[j]])
        out.append((round(i * every, 2), len(reps)))
    return out


def cmd_check(a):
    d, ch, first, info = frame_motion(a.video)
    fps = info["fps"] or 60
    still = ch < 0.0002
    hold = 0
    for x in still[::-1]:
        if not x:
            break
        hold += 1
    hold_s = hold / fps
    cuts = [round((i + 1) / fps, 3) for i in range(len(d))
            if d[i] > 6 and d[i] > 3 * max(d[i - 1] if i > 0 else 0, d[i + 1] if i + 1 < len(d) else 0, 0.3)]
    stalls = [round((i + 1) / fps, 3) for i in range(1, len(d) - 1) if ch[i] < 0.0002 and ch[i - 1] > 0.01 and ch[i + 1] > 0.01]
    hist = np.bincount(first.astype(np.uint8).ravel(), minlength=256)
    dom = int(hist.argmax())
    first_fg = float((np.abs(first - dom) > 24).mean())
    lufs, peak = measure_loudness(a.video) if info["audio"] else (None, None)
    colors = color_counts(a.video, a.every, info)
    many = [t for t, c in colors if c > 3]
    lo, hi = (float(x) for x in a.len.split("-"))
    gates = [
        (f"length {lo:g}~{hi:g}s", lo <= info["dur"] <= hi, f"{info['dur']:.2f}s"),
        ("audio track", info["audio"], ""),
        (f"loudness {a.lufs}±1.5 LUFS", lufs is not None and abs(lufs - a.lufs) <= 1.5, f"{lufs}"),
        ("peak <= -1 dBFS", peak is not None and peak <= -1.0, f"{peak}"),
        (f"logo still at end >= {a.min_hold}s", hold_s >= a.min_hold, f"{hold_s:.2f}s"),
        ("no stalled frame inside motion", not stalls, f"{stalls[:8]}"),
        ("first frame not blank", first_fg >= 0.02, f"{first_fg:.1%} of frame differs from background"),
    ]
    print(f"{a.video}: {info['w']}x{info['h']} {fps:g}fps {info['dur']:.2f}s {info['size'] / 1e6:.2f}MB")
    ok = True
    for name, good, val in gates:
        ok &= bool(good)
        print(f"  [{'PASS' if good else 'FAIL'}] {name}  {val}")
    print(f"  hard cuts ({len(cuts)}): {cuts}")
    print(f"  colors per frame (every {a.every}s): max {max(c for _, c in colors) if colors else 0}; frames with more than 3 colors: {many}")
    print("RESULT", "PASS" if ok else "FAIL")
    if a.json:
        Path(a.json).write_text(json.dumps({"gates": [(n, bool(g), v) for n, g, v in gates], "cuts": cuts, "colors": colors, "hold_s": hold_s,
                                            "pass": ok}, ensure_ascii=False, indent=1), encoding="utf-8")
    sys.exit(0 if ok else 1)


def cmd_sheet(a):
    from PIL import Image, ImageDraw
    info = probe(a.video)
    times = [round(x, 3) for x in np.arange(0, info["dur"] - 1e-3, a.every)]
    cw = a.cell
    ch = round(cw * info["h"] / info["w"])
    rows = (len(times) + a.cols - 1) // a.cols
    gap = 10
    sw, sh = cw + gap, ch + 22 + gap
    sheet = Image.new("RGB", (a.cols * sw + gap, rows * sh + gap), (128, 132, 138))
    dr = ImageDraw.Draw(sheet)
    with tempfile.TemporaryDirectory() as tmp:
        for k, t in enumerate(times):
            p = Path(tmp) / f"{k:04d}.png"
            x, y = gap + (k % a.cols) * sw, gap + (k // a.cols) * sh
            subprocess.run([FFMPEG, "-v", "error", "-y", "-ss", f"{t:.3f}", "-i", a.video, "-frames:v", "1", "-vf", f"scale={cw}:{ch}", str(p)],
                           creationflags=LOW)
            if p.exists():
                with Image.open(p) as im:
                    sheet.paste(im.convert("RGB"), (x, y))
            dr.rectangle([x - 1, y - 1, x + cw, y + ch], outline=(20, 20, 20))
            dr.text((x + 4, y + ch + 5), f"{t:.2f}s", fill=(255, 255, 255))
    sheet.save(a.out, quality=88)
    print("wrote", a.out, sheet.size, len(times), "frames")


def main():
    ap = argparse.ArgumentParser(description="logo art intro helpers (see README.md)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("new")
    p.add_argument("dir")
    p.add_argument("--example", default="")
    p = sub.add_parser("serve")
    p.add_argument("dir")
    p.add_argument("--port", type=int, default=8305)
    p = sub.add_parser("sound")
    p.add_argument("events")
    p.add_argument("out")
    p.add_argument("--lufs", type=float, default=-14.0)
    p.add_argument("--tp", type=float, default=-1.5)
    p = sub.add_parser("mux")
    p.add_argument("--video", required=True)
    p.add_argument("--audio", required=True)
    p.add_argument("--out", required=True)
    p = sub.add_parser("join")
    p.add_argument("clips", nargs="+")
    p.add_argument("--size", required=True)
    p.add_argument("--fps", type=float, default=30)
    p.add_argument("--crf", type=int, default=18)
    p.add_argument("--out", required=True)
    p = sub.add_parser("check")
    p.add_argument("video")
    p.add_argument("--min-hold", type=float, default=1.0)
    p.add_argument("--len", default="6-15")
    p.add_argument("--lufs", type=float, default=-14.0)
    p.add_argument("--every", type=float, default=0.25)
    p.add_argument("--json", default="")
    p = sub.add_parser("sheet")
    p.add_argument("video")
    p.add_argument("--out", required=True)
    p.add_argument("--every", type=float, default=0.4)
    p.add_argument("--cols", type=int, default=6)
    p.add_argument("--cell", type=int, default=320)
    a = ap.parse_args()
    {"new": cmd_new, "serve": cmd_serve, "sound": cmd_sound, "mux": cmd_mux, "join": cmd_join, "check": cmd_check, "sheet": cmd_sheet}[a.cmd](a)


if __name__ == "__main__":
    main()
