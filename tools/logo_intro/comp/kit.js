const KIT = (() => {
  const Q = new URLSearchParams(location.search);
  const W = +(Q.get('w') || 1920), H = +(Q.get('h') || 1080);
  const V = H > W;
  const cv = document.getElementById('c');
  cv.width = W; cv.height = H;
  const ctx = cv.getContext('2d');

  const clamp = (x, a, b) => Math.min(b, Math.max(a, x));
  const lerp = (a, b, x) => a + (b - a) * x;
  const seg = (t, a, b, e) => { const x = clamp((t - a) / (b - a), 0, 1); return e ? e(x) : x; };
  const ease = {
    oC: x => 1 - Math.pow(1 - x, 3),
    oQ: x => 1 - Math.pow(1 - x, 4),
    oQn: x => 1 - Math.pow(1 - x, 5),
    iC: x => x * x * x,
    iQ: x => x * x * x * x,
    ioC: x => (x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2),
    ioQ: x => (x < 0.5 ? 8 * x * x * x * x : 1 - Math.pow(-2 * x + 2, 4) / 2),
    oExpo: x => (x >= 1 ? 1 : (1 - Math.pow(2, -10 * x)) / (1 - Math.pow(2, -10))),
    iExpo: x => (x <= 0 ? 0 : Math.pow(2, 10 * x - 10)),
  };
  const lg = (a, b, x) => a * Math.pow(b / a, x);
  const land = (t, a, dur) => {
    if (t <= a) return 0;
    const x = (t - a) / dur;
    return x >= 1 ? 1 : (1 - Math.pow(2, -10 * x)) / (1 - Math.pow(2, -10));
  };

  const P = {};
  const PATH = {};

  function camMat(s, r, fx, fy, sx, sy) {
    const a = s * Math.cos(r), b = s * Math.sin(r), c = -b, d = a;
    return [a, b, c, d, sx - (a * fx + c * fy), sy - (b * fx + d * fy)];
  }
  const applyMat = m => ctx.setTransform(m[0], m[1], m[2], m[3], m[4], m[5]);

  function fillPart(name, color, rule) {
    ctx.fillStyle = color;
    ctx.fill(PATH[name], rule || P[name].rule || 'evenodd');
  }
  function bg(color) {
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.fillStyle = color;
    ctx.fillRect(0, 0, W, H);
  }
  function boxOf(names) {
    let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    for (const n of [].concat(names)) {
      const b = P[n].bbox;
      x0 = Math.min(x0, b[0]); y0 = Math.min(y0, b[1]); x1 = Math.max(x1, b[2]); y1 = Math.max(y1, b[3]);
    }
    return { x0, y0, x1, y1, w: x1 - x0, h: y1 - y0, cx: (x0 + x1) / 2, cy: (y0 + y1) / 2 };
  }
  function fitScale(names, wShare, hShare) {
    const b = boxOf(names);
    return Math.min(W * wShare / b.w, H * (hShare || wShare) / b.h);
  }

  function buildPaths() {
    for (const k of Object.keys(P)) {
      const p = new Path2D();
      for (const poly of P[k].polys) {
        p.moveTo(poly[0], poly[1]);
        for (let i = 2; i < poly.length; i += 2) p.lineTo(poly[i], poly[i + 1]);
        p.closePath();
      }
      PATH[k] = p;
    }
  }

  function start(brand) {
    fetch(Q.get('parts') || 'polys.json').then(r => r.json()).then(j => {
      Object.assign(P, j);
      buildPaths();
      if (brand.setup) brand.setup();
      const draw = t => {
        t = clamp(t, 0, brand.dur - 1e-4);
        ctx.setTransform(1, 0, 0, 1, 0, 0);
        brand.draw(t);
        if (Q.get('debug')) {
          ctx.setTransform(1, 0, 0, 1, 0, 0);
          ctx.fillStyle = 'rgba(0,0,0,.6)'; ctx.fillRect(0, 0, 150, 40);
          ctx.fillStyle = '#ff0'; ctx.font = '24px monospace'; ctx.fillText(t.toFixed(2) + 's', 10, 28);
        }
      };
      window.seek = draw;
      window.DUR = brand.dur;
      draw(+(Q.get('t') || 0));
      window.__ready = true;
      if (Q.get('play')) {
        const t0 = performance.now();
        const loop = () => { draw(((performance.now() - t0) / 1000) % brand.dur); requestAnimationFrame(loop); };
        loop();
      }
    });
  }

  return { Q, W, H, V, cv, ctx, clamp, lerp, seg, ease, lg, land, P, PATH, camMat, applyMat, fillPart, bg, boxOf, fitScale, start };
})();
