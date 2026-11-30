import argparse
import base64
import os
import subprocess
import sys
import time

from playwright.sync_api import sync_playwright

FFMPEG = os.environ.get("FFMPEG") or ("C:/Users/ssa41/bin/ffmpeg.exe" if os.path.exists("C:/Users/ssa41/bin/ffmpeg.exe") else "ffmpeg")
LOW = 0x00004000 if os.name == "nt" else 0
GPU = ["--use-angle=d3d11", "--enable-gpu", "--ignore-gpu-blocklist", "--enable-gpu-rasterization"]
COLOR = ["-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709", "-color_range", "tv"]


def args_():
    ap = argparse.ArgumentParser(description="seek(t) page -> frame-exact mp4 (no motion blur by default). Run through tools/web/one.py.")
    ap.add_argument("--url", required=True)
    ap.add_argument("--w", type=int, default=1920)
    ap.add_argument("--h", type=int, default=1080)
    ap.add_argument("--fps", type=int, default=60)
    ap.add_argument("--sub", type=int, default=1)
    ap.add_argument("--shutter", type=float, default=0.5)
    ap.add_argument("--dur", type=float, default=0.0)
    ap.add_argument("--from", dest="t0", type=float, default=0.0)
    ap.add_argument("--to", dest="t1", type=float, default=None)
    ap.add_argument("--out", required=True)
    ap.add_argument("--crf", default="14")
    ap.add_argument("--stills", default="")
    return ap.parse_args()


def page_url(url, w, h):
    if "w=" in url and "h=" in url:
        return url
    return url + ("&" if "?" in url else "?") + f"w={w}&h={h}"


def open_page(browser, a):
    page = browser.new_page(viewport={"width": a.w, "height": a.h}, device_scale_factor=1)
    page.goto(page_url(a.url, a.w, a.h), wait_until="networkidle")
    page.wait_for_function("window.__ready === true", timeout=60000)
    dur = page.evaluate("window.DUR || 0")
    return page, float(dur)


def stills(page, a):
    os.makedirs(a.out, exist_ok=True)
    for t in [float(x) for x in a.stills.split(",") if x.strip()]:
        page.evaluate("t => window.seek(t)", t)
        path = os.path.join(a.out, f"t{t:06.2f}.png")
        page.screenshot(path=path)
        print("still", path, flush=True)


def video(page, a, dur):
    sub = max(1, a.sub)
    if sub > 1:
        w = " ".join(["1"] * sub)
        vf = f"tmix=frames={sub}:weights={w},select=eq(mod(n\\,{sub})\\,{sub - 1}),setpts=N/{a.fps}/TB,"
    else:
        vf = f"setpts=N/{a.fps}/TB,"
    vf += "scale=flags=lanczos+accurate_rnd+full_chroma_int:out_color_matrix=bt709:out_range=tv,format=yuv420p"
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    ff = subprocess.Popen([FFMPEG, "-hide_banner", "-loglevel", "error", "-y", "-f", "image2pipe", "-framerate", str(a.fps * sub),
                           "-c:v", "png", "-i", "-", "-vf", vf, "-r", str(a.fps), "-c:v", "libx264", "-preset", "medium",
                           "-crf", str(a.crf), "-profile:v", "high", "-g", str(a.fps * 2)] + COLOR + ["-an", "-movflags", "+faststart", a.out],
                          stdin=subprocess.PIPE, creationflags=LOW)
    cdp = page.context.new_cdp_session(page)
    t1 = a.t1 if a.t1 is not None else dur
    f0, f1 = round(a.t0 * a.fps), round(t1 * a.fps)
    start = time.time()
    for f in range(f0, f1):
        for s in range(sub):
            t = f / a.fps + (((s + 0.5) / sub) * (a.shutter / a.fps) if sub > 1 else 0)
            t = min(dur - 1e-4, t)
            page.evaluate("t => window.seek(t)", t)
            shot = cdp.send("Page.captureScreenshot", {"format": "png", "optimizeForSpeed": True})
            ff.stdin.write(base64.b64decode(shot["data"]))
        if (f - f0) % 60 == 0:
            print(f"  frame {f}/{f1} {time.time() - start:.0f}s", flush=True)
    ff.stdin.close()
    if ff.wait() != 0:
        raise SystemExit("ffmpeg failed")
    print("done", a.out, f"{(f1 - f0) / a.fps:.2f}s", flush=True)


def main():
    a = args_()
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True, args=GPU)
        page, dur = open_page(browser, a)
        dur = a.dur or dur
        if not dur and not a.stills:
            raise SystemExit("page has no window.DUR; pass --dur")
        if a.stills:
            stills(page, a)
        else:
            video(page, a, dur)
        browser.close()


if __name__ == "__main__":
    main()
