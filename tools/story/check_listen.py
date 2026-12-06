import asyncio
import json
import pathlib
import re
import sys

from playwright.async_api import async_playwright

ARGS = ["--use-angle=d3d11", "--enable-gpu", "--ignore-gpu-blocklist"]
LEFTOVER = re.compile(r"[()（）\[\]{}<>“”\"‘’'`·•→←↔⇒~∼〜=+×*#@$^&|\\/_…—–―:;①-⑳ㄱ-ㅎ]|[一-鿿]")

FAKE = """
(() => {
  const log = [];
  window.__ttsLog = log;
  const st = window.setTimeout.bind(window);
  window.setTimeout = (fn, ms, ...a) => st(fn, ms > 100 ? ms / 25 : ms, ...a);
  const fake = {
    speaking: false, pending: false, paused: false, q: [], cur: null,
    getVoices() { return []; },
    speak(u) { this.q.push(u); this.pending = true; this.run(); },
    run() {
      if (this.cur || !this.q.length) { this.pending = this.q.length > 0; return; }
      const u = this.cur = this.q.shift();
      this.pending = this.q.length > 0;
      this.speaking = true;
      log.push({ at: location.hash, text: u.text, rate: u.rate, lang: u.lang });
      st(() => { if (this.cur === u && u.onstart) u.onstart({}); }, 1);
      st(() => { if (this.cur !== u) return; this.cur = null; this.speaking = false; if (u.onend) u.onend({}); this.run(); }, 6);
    },
    cancel() {
      const u = this.cur, rest = this.q;
      this.q = []; this.cur = null; this.speaking = false; this.pending = false;
      [u].concat(rest).forEach(x => { if (x && x.onerror) st(() => x.onerror({ error: x === u ? 'interrupted' : 'canceled' }), 0); });
    },
    pause() { this.paused = true; }, resume() { this.paused = false; },
    addEventListener() {}, removeEventListener() {}
  };
  Object.defineProperty(window, 'speechSynthesis', { configurable: true, get: () => fake });
})();
"""


async def main():
    target = sys.argv[1]
    out_txt = pathlib.Path(sys.argv[2])
    size = [int(v) for v in (sys.argv[3] if len(sys.argv) > 3 else "416x525").split("x")]
    p0 = pathlib.Path(target)
    url = target if target.startswith("http") else ((p0 / "index.html").resolve().as_uri() if p0.is_dir() else p0.resolve().as_uri())
    async with async_playwright() as p:
        browser = await p.chromium.launch(channel="chrome", headless=True, args=ARGS)
        ctx = await browser.new_context(viewport={"width": size[0], "height": size[1]}, device_scale_factor=1, has_touch=size[0] < 700)
        await ctx.add_init_script(FAKE)
        page = await ctx.new_page()
        errors = []
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: errors.append(str(e)))
        await page.goto(url.split("#")[0] + "#p=1")
        await page.wait_for_selector(".card")
        n = await page.evaluate("JSON.parse(document.getElementById('deck-data').textContent).chapters.reduce((a,c)=>a+c.cards.length,0)")
        has_btn = await page.evaluate("!!document.getElementById('listen')")
        if not has_btn:
            print("listen button missing")
            await browser.close()
            sys.exit(1)
        await page.click("#listen")
        layout = await page.evaluate("""() => {
          const nav = document.querySelector('.nav'), st = document.getElementById('stage');
          const over = [...nav.children].filter(b => getComputedStyle(b).display !== 'none').map(b => [b.id || b.className, Math.round(b.getBoundingClientRect().width), b.scrollWidth > b.clientWidth + 1]);
          const top = document.querySelector('.toprow');
          return {nav: over, topWide: top.scrollWidth > top.clientWidth + 1, docWide: document.documentElement.scrollWidth > innerWidth};
        }""")
        last, still = -1, 0
        for _ in range(1200):
            await page.wait_for_timeout(250)
            on = await page.evaluate("document.getElementById('app').classList.contains('is-listening')")
            cnt = await page.evaluate("window.__ttsLog.length")
            if not on:
                break
            still = still + 1 if cnt == last else 0
            last = cnt
            if still > 40:
                break
        log = await page.evaluate("window.__ttsLog")
        ended = not await page.evaluate("document.getElementById('app').classList.contains('is-listening')")
        await browser.close()
    by = {}
    for e in log:
        m = re.search(r"p=(\d+)", e["at"] or "")
        by.setdefault(int(m.group(1)) if m else 0, []).append(e["text"])
    lines, bad = [], []
    for k in sorted(by):
        lines.append(f"## {k}")
        for t in by[k]:
            lines.append(t)
            if LEFTOVER.search(t):
                bad.append((k, t))
    out_txt.write_text("\n".join(lines), encoding="utf-8")
    missing = [i for i in range(1, n + 1) if i not in by]
    longest = max((len(e["text"]) for e in log), default=0)
    print(f"cards {n} spoken {len(by)} missing {missing[:12]} utterances {len(log)} longest {longest} ended {ended} leftover {len(bad)} errors {errors[:3]} layout {json.dumps(layout, ensure_ascii=False)}")
    for k, t in bad[:20]:
        print(f"  #{k}: {t}")


if __name__ == "__main__":
    asyncio.run(main())
