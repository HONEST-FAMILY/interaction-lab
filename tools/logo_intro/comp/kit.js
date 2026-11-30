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
  const SMOOTH = {};
  let SPAN = 0;
  function smoothPath(name, sigma) {
    if (!SPAN) SPAN = boxOf(Object.keys(P)).w;
    const sg = sigma || SPAN / 1000;
    const key = name + '@' + sg;
    if (SMOOTH[key]) return SMOOTH[key];
    const path = new Path2D();
    for (const flat of P[name].polys) {
      const pts = [];
      for (let i = 0; i + 1 < flat.length; i += 2) pts.push([flat[i], flat[i + 1]]);
      const n = pts.length;
      if (n < 3) continue;
      const cum = [0];
      for (let i = 0; i < n; i++) { const a = pts[i], b = pts[(i + 1) % n]; cum.push(cum[i] + Math.hypot(b[0] - a[0], b[1] - a[1])); }
      const total = cum[n];
      const m = Math.max(8, Math.floor(total / (sg / 3)));
      const step = total / m;
      const rs = [];
      let j = 0;
      for (let k = 0; k < m; k++) {
        const at = step * k;
        while (j < n - 1 && cum[j + 1] < at) j++;
        const a = pts[j], b = pts[(j + 1) % n];
        const u = (at - cum[j]) / ((cum[j + 1] - cum[j]) || 1);
        rs.push([a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u]);
      }
      const r = Math.min(Math.floor((m - 1) / 2), Math.ceil(3 * sg / step));
      const w = [];
      let ws = 0;
      for (let q = -r; q <= r; q++) { const v = Math.exp(-0.5 * Math.pow(q * step / sg, 2)); w.push(v); ws += v; }
      for (let k = 0; k < m; k++) {
        let x = 0, y = 0;
        for (let q = -r; q <= r; q++) { const pt = rs[((k + q) % m + m) % m]; const v = w[q + r] / ws; x += pt[0] * v; y += pt[1] * v; }
        if (k === 0) path.moveTo(x, y); else path.lineTo(x, y);
      }
      path.closePath();
    }
    SMOOTH[key] = path;
    return path;
  }
  function fillSmooth(name, color, sigma) {
    ctx.fillStyle = color;
    ctx.fill(smoothPath(name, sigma), P[name].rule || 'evenodd');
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

  return { Q, W, H, V, cv, ctx, clamp, lerp, seg, ease, lg, land, P, PATH, camMat, applyMat, fillPart, fillSmooth, smoothPath, bg, boxOf, fitScale, start };
})();
