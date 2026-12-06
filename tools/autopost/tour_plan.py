import argparse
import json
import os
import sys
import time
from pathlib import Path

CHROME_ARGS = (["--use-angle=d3d11"] if os.name == "nt" else []) + ["--enable-gpu", "--ignore-gpu-blocklist"]
HIDE_DEFAULT = "[data-hf-cta],[data-hf-note]{display:none!important}"

SCAN = r"""
async (o) => {
  const vw = innerWidth, vh = innerHeight;
  const docH = document.documentElement.scrollHeight;
  const KNOWN_ROOTS = '.swiper,.swiper-container,.slick-slider,.splide,.flickity-enabled,.glide,.carousel,.keen-slider,.embla,[class*="slider" i],[class*="carousel" i],[class*="slideshow" i],[class*="hero-frame" i]';
  const KNOWN_SLIDES = '.swiper-slide,.slick-slide,.splide__slide,.flickity-cell,.glide__slide,.carousel-item,.keen-slider__slide,.embla__slide,[class*="slide" i]';
  const pageTop = (e) => e.getBoundingClientRect().top + scrollY;
  const vis = (e) => { const r = e.getBoundingClientRect(); const cs = getComputedStyle(e); return r.width > 2 && r.height > 2 && cs.display !== 'none' && cs.visibility !== 'hidden'; };
  const cssPath = (e) => {
    if (e.id && document.querySelectorAll('#' + CSS.escape(e.id)).length === 1) return '#' + CSS.escape(e.id);
    const parts = [];
    for (let n = e; n && n !== document.documentElement && parts.length < 7; n = n.parentElement) {
      if (n.id && document.querySelectorAll('#' + CSS.escape(n.id)).length === 1) { parts.unshift('#' + CSS.escape(n.id)); break; }
      let p = n.tagName.toLowerCase();
      const cls = [...n.classList].filter((c) => !/^(is-|on$|active|in$|rv|mo-|js-)/.test(c)).slice(0, 2);
      if (cls.length) p += '.' + cls.map((c) => CSS.escape(c)).join('.');
      const sib = n.parentElement ? [...n.parentElement.children].filter((x) => x.tagName === n.tagName && (!cls.length || cls.every((c) => x.classList.contains(c)))) : [];
      if (sib.length > 1) p += ':nth-of-type(' + ([...n.parentElement.children].filter((x) => x.tagName === n.tagName).indexOf(n) + 1) + ')';
      parts.unshift(p);
      const s = parts.join(' > ');
      if (document.querySelectorAll(s).length === 1) return s;
    }
    return parts.join(' > ');
  };
  const slidesOf = (root) => {
    let s = [...root.querySelectorAll(KNOWN_SLIDES)].filter((x) => x !== root && !x.matches('[class*="slider" i],[class*="slides" i]'));
    s = s.filter((x) => !s.some((y) => y !== x && y.contains(x)));
    if (s.length >= 2) return s;
    let best = [];
    const walk = (el, d) => {
      const kids = [...el.children].filter((k) => { const r = k.getBoundingClientRect(); return r.width > 40 && r.height > 40; });
      if (kids.length >= 2) {
        const w0 = kids[0].getBoundingClientRect().width;
        const sim = kids.filter((k) => Math.abs(k.getBoundingClientRect().width - w0) <= w0 * 0.15);
        if (sim.length > best.length) best = sim;
      }
      if (d < 4) for (const k of el.children) walk(k, d + 1);
    };
    walk(root, 0);
    return best;
  };
  const clipped = (root, slides) => {
    const r = root.getBoundingClientRect();
    const outside = slides.filter((s) => { const a = s.getBoundingClientRect(); return a.right > r.right + 4 || a.left < r.left - 4; }).length;
    const stacked = slides.length >= 2 && slides.every((s) => { const a = s.getBoundingClientRect(), b = slides[0].getBoundingClientRect(); return Math.abs(a.left - b.left) < 4 && Math.abs(a.top - b.top) < 4; });
    return { outside, stacked };
  };
  const cands = [];
  for (const root of document.querySelectorAll(KNOWN_ROOTS)) {
    if (!vis(root)) continue;
    const r = root.getBoundingClientRect();
    if (r.width < vw * 0.3 || r.height < 120) continue;
    const slides = slidesOf(root);
    if (slides.length < 2) continue;
    const c = clipped(root, slides);
    if (!c.outside && !c.stacked) continue;
    cands.push({ root, slides, top: pageTop(root), h: r.height, kind: c.stacked ? 'fade' : 'track' });
  }
  for (const root of document.querySelectorAll('body *')) {
    if (cands.some((c) => c.root === root)) continue;
    const cs = getComputedStyle(root);
    if (!/(hidden|clip)/.test(cs.overflowX)) continue;
    if (!vis(root) || root.closest('header,footer,nav')) continue;
    const r = root.getBoundingClientRect();
    if (r.width < vw * 0.3 || r.height < 120 || r.height > vh * 1.2) continue;
    const slides = slidesOf(root);
    if (slides.length < 2) continue;
    const lefts = new Set(slides.map((s) => Math.round(s.getBoundingClientRect().left)));
    if (lefts.size < slides.length) continue;
    const past = slides.filter((s) => { const a = s.getBoundingClientRect(); return a.left >= r.right - 4 || a.right > r.right + 24; }).length;
    if (!past) continue;
    cands.push({ root, slides, top: pageTop(root), h: r.height, kind: 'track' });
  }
  const carousels = cands.filter((c) => !cands.some((d) => d !== c && d.root.contains(c.root) && d.slides.length >= c.slides.length));
  const rails = [];
  for (const e of document.querySelectorAll('body *')) {
    const cs = getComputedStyle(e);
    if (!/(auto|scroll)/.test(cs.overflowX)) continue;
    if (e.scrollWidth <= e.clientWidth + 40 || !vis(e)) continue;
    const r = e.getBoundingClientRect();
    if (r.width < vw * 0.4 || r.height < 120) continue;
    if (carousels.some((c) => c.root.contains(e) || e.contains(c.root))) continue;
    rails.push({ el: e, top: pageTop(e), h: r.height, extra: e.scrollWidth - e.clientWidth });
  }
  const END_SEL = ['footer', '#footer', '[class*="footer" i]', '#visit', '[id*="visit" i]', '#contact', '[id*="contact" i]', '[class*="contact" i]', '[id*="inquiry" i]', '[class*="consult" i]', '[id*="location" i]'];
  let end = null;
  for (const s of END_SEL) {
    for (const e of document.querySelectorAll(s)) {
      if (!vis(e) || e.closest('header')) continue;
      const t = pageTop(e);
      if (t < docH * 0.5) continue;
      if (!end || t < end.top) end = { sel: cssPath(e), top: Math.round(t), by: s };
    }
  }
  return {
    vw, vh, docH,
    carousels: carousels.map((c) => {
      const common = [...c.slides[0].classList].filter((k) => !/^(is-|on$|active|in$|rv|mo-|js-|swiper-slide-|slick-(current|active|cloned))/.test(k) && c.slides.every((s) => s.classList.contains(k)));
      return { selector: cssPath(c.root), slides: c.slides.length, slide_sel: common.length ? '.' + CSS.escape(common[0]) : null, top: Math.round(c.top), h: Math.round(c.h), kind: c.kind };
    }),
    rails: rails.map((r) => ({ selector: cssPath(r.el), top: Math.round(r.top), h: Math.round(r.h), extra: r.extra })),
    end,
  };
}
"""


def main():
    ap = argparse.ArgumentParser(description="Scan a page and write a rec_smooth.py tour plan (one continuous glide, stop only where slides or rails need it)")
    ap.add_argument("url")
    ap.add_argument("--out", required=True)
    ap.add_argument("--name")
    ap.add_argument("--viewport", default="1920x1080")
    ap.add_argument("--dpr", type=float, default=1)
    ap.add_argument("--mobile", action="store_true")
    ap.add_argument("--fps", type=float)
    ap.add_argument("--speed", type=float, default=3)
    ap.add_argument("--px-s", type=float, help="glide speed in CSS px per video second (default 1.15 viewport heights)")
    ap.add_argument("--hide-css", default=HIDE_DEFAULT)
    ap.add_argument("--before", help="CSS selector the tour must end above (default: footer/contact found by the scan)")
    a = ap.parse_args()
    vw, vh = (int(v) for v in a.viewport.lower().split("x"))
    fps = a.fps or (30 if a.mobile else 60)
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True, args=CHROME_ARGS)
        try:
            ctx = browser.new_context(viewport={"width": vw, "height": vh}, device_scale_factor=a.dpr, is_mobile=a.mobile, has_touch=a.mobile, locale="ko-KR")
            page = ctx.new_page()
            page.goto(a.url, wait_until="load", timeout=60000)
            try:
                page.wait_for_load_state("networkidle", timeout=20000)
            except Exception:
                pass
            page.add_style_tag(content="html{scroll-behavior:auto!important}" + (a.hide_css or ""))
            h = page.evaluate("document.documentElement.scrollHeight")
            y = 0
            while y < h:
                page.evaluate("(y) => window.scrollTo(0, y)", y)
                time.sleep(0.15)
                y += int(vh * 0.7)
                h = page.evaluate("document.documentElement.scrollHeight")
            page.evaluate("() => window.scrollTo(0, 0)")
            time.sleep(0.8)
            scan = page.evaluate(SCAN, {})
        finally:
            browser.close()
    stops = []
    first = []
    for c in scan["carousels"]:
        st = {"selector": c["selector"], "align": "center", "watch": "slides", "every": 1.2 if c["kind"] == "fade" else 0.9, "settle": 0.3, "max_s": 8,
              "label": "slides@%d" % c["top"]}
        if c.get("slide_sel"):
            st["slides"] = c["slide_sel"]
        if c["top"] < vh * 0.5:
            hero = {"do": "slides", "selector": c["selector"], "min_s": 0.8, "max_s": 8, "settle": 0.35, "every": 1.6, "label": "hero"}
            if c.get("slide_sel"):
                hero["slides"] = c["slide_sel"]
            first.append(hero)
        else:
            stops.append(st)
    for r in scan["rails"]:
        stops.append({"selector": r["selector"], "align": "center", "watch": "hscroll", "px_s": round(vw * 0.45), "label": "rail@%d" % r["top"]})
    to = {"before": a.before} if a.before else ({"before": scan["end"]["sel"]} if scan.get("end") else "end")
    plan = {
        "name": a.name or Path(a.out).stem, "url": a.url, "viewport": [vw, vh], "dpr": a.dpr, "mobile": a.mobile, "fps": fps,
        "pointer": "touch" if a.mobile else "mouse", "speed": a.speed, "seed": 7, "phase_ms": 1000.0 / 120.0,
        "prescroll": True, "eager_images": True, "load_retries": 3, "hide_css": a.hide_css,
        "steps": [{"do": "warmup", "s": 1.0, "label": "boot"}, {"do": "mark", "name": "start"}] + first + [
            {"do": "tour", "to": to, "px_s": round(a.px_s or vh * 1.15), "ramp": 0.5, "end_hold": 0.6, "stops": stops}],
    }
    Path(a.out).write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"page {scan['vw']}x{scan['vh']} height {scan['docH']}px -> {a.out}")
    for c in scan["carousels"]:
        print(f"  slides  {c['kind']:5s} y={c['top']:6d} n={c['slides']:2d}  {c['selector']}")
    for r in scan["rails"]:
        print(f"  rail          y={r['top']:6d} +{r['extra']}px  {r['selector']}")
    print("  end:", scan.get("end") or "page bottom", "(override with --before)")
    print("  check the plan, add taps for features that need a click (calendar, tabs, options) as stop 'steps', then record with rec_smooth.py")


if __name__ == "__main__":
    sys.exit(main())
