(() => {
  const { W, H, V, ctx, lerp, seg, lg, land, P, PATH, camMat, applyMat, fillPart, bg } = KIT;
  const { oC, oQ, oQn, iC, ioC, ioQ } = KIT.ease;
  const DUR = 11.6;
  const C = { red: '#D60909', sun: '#F59744', earth: '#745C4F', stone: '#333333', paper: '#F4E4B1', celadon: '#8AA593' };

  let RX = null, RT = null, RB = null;
  const ROOF = { x0: 232.13, x1: 612.43, cx: 422.28, top: 218.1 };

  function buildRoofEdges() {
    const polys = P.roof_outer.polys;
    const n = 700;
    RX = new Float64Array(n); RT = new Float64Array(n); RB = new Float64Array(n);
    for (let i = 0; i < n; i++) {
      const x = lerp(ROOF.x0 + 0.05, ROOF.x1 - 0.05, i / (n - 1));
      let ymin = Infinity, ymax = -Infinity;
      for (const poly of polys) {
        const m = poly.length / 2;
        for (let j = 0; j < m; j++) {
          const ax = poly[2 * j], ay = poly[2 * j + 1];
          const bx = poly[(2 * j + 2) % poly.length], by = poly[(2 * j + 3) % poly.length];
          if ((ax <= x && bx > x) || (bx <= x && ax > x)) {
            const y = ay + (by - ay) * (x - ax) / (bx - ax);
            if (y < ymin) ymin = y;
            if (y > ymax) ymax = y;
          }
        }
      }
      RX[i] = x; RT[i] = ymin; RB[i] = ymax;
    }
    let f0 = 0;
    while (f0 < n && !isFinite(RT[f0])) f0++;
    for (let i = 0; i < f0; i++) { RT[i] = RT[f0]; RB[i] = RB[f0]; }
    for (let i = 1; i < n; i++) { if (!isFinite(RT[i])) { RT[i] = RT[i - 1]; RB[i] = RB[i - 1]; } }
  }

  function roofAt(arr, x) {
    const n = RX.length;
    if (x <= RX[0]) return arr[0];
    if (x >= RX[n - 1]) return arr[n - 1];
    const f = (x - RX[0]) / (RX[n - 1] - RX[0]) * (n - 1);
    const i = Math.floor(f), u = f - i;
    return arr[i] * (1 - u) + arr[i + 1] * u;
  }

  const L = {};
  function layout() {
    const cM = [334.3, 298.2], cJ = [505.4, 300.5];
    if (!V) {
      L.s1 = 0.66 * W / 319;
      L.oM = [cM[0] - 419.9, cM[1] - 299.3];
      L.oJ = [cJ[0] - 419.9, cJ[1] - 299.3];
    } else {
      L.s1 = 0.62 * W / 150;
      L.oM = [0, -66];
      L.oJ = [0, 66];
    }
    L.cM = cM; L.cJ = cJ;
    L.focal = [364.5 - cM[0] + L.oM[0], 319.2 - cM[1] + L.oM[1]];
    L.sb = V ? 1.45 * W / 380.3 : 0.92 * W / 380.3;
    L.D = V ? 0.15 * H : 0.2 * H;
    L.ypk0 = V ? 0.40 * H : 0.33 * H;
    L.sL = V ? 0.84 * W / 380.3 : 0.56 * W / 380.3;
    L.logoC = [422.28, 293];
    L.logoScr = [W / 2, V ? H * 0.47 : H * 0.5];
  }

  function s1(t) {
    bg(C.red);
    const p0 = seg(t, 0, 0.35);
    const p = seg(t, 0.35, 1.7, oQn);
    const settle = seg(t, 1.7, 2.3);
    const sStart = V ? 42 : 41;
    const sMid = sStart * lerp(1, 0.94, p0);
    const s = lg(sMid, L.s1, p) * lerp(1, 1.018, settle);
    const r = lerp(lerp(-0.21, -0.19, p0), 0, p);
    const fScr = [lerp(W / 2, W / 2 + L.focal[0] * L.s1, p), lerp(H / 2, H / 2 + L.focal[1] * L.s1, p)];
    const m = camMat(s, r, L.focal[0], L.focal[1], fScr[0], fScr[1]);
    applyMat(m);
    ctx.save(); ctx.translate(L.oM[0] - L.cM[0], L.oM[1] - L.cM[1]); fillPart('hanja_maek', C.paper); ctx.restore();
    applyMat(m);
    ctx.save(); ctx.translate(L.oJ[0] - L.cJ[0], L.oJ[1] - L.cJ[1]); fillPart('hanja_jeok', C.paper); ctx.restore();
  }

  const BAND_COLORS = [C.stone, C.paper, C.red, C.sun, C.stone, C.paper, C.red, C.sun, C.stone];
  const NB = BAND_COLORS.length;
  const T2 = 2.25, STEP = 0.25, STEP_E = 0.2;
  const TC0 = T2 + (NB - 1) * STEP + 0.2, TC1 = TC0 + 0.55;
  const CW = 0.42, CST = 0.012;
  function stepCount(t) {
    let n = 0;
    for (let j = 0; j < NB; j++) n += seg(t, T2 + j * STEP, T2 + j * STEP + STEP_E, oQ);
    return n;
  }
  function bandEdgeY(k, t) {
    const n = stepCount(t);
    const nk = Math.max(0, n - k);
    return H + 6 - L.D * nk;
  }
  function bandCurve(yPeak, t, k, waveAmp) {
    const pts = [];
    const sb = L.sb;
    const step = 4;
    for (let i = 0; i < RX.length; i += step) {
      const X = W / 2 + (RX[i] - ROOF.cx) * sb;
      let Y = yPeak + (RT[i] - ROOF.top) * sb;
      if (waveAmp) Y += waveAmp * Math.sin(2 * Math.PI * (X / (W * 0.62)) - 2 * Math.PI * 0.9 * t + k * 0.9);
      pts.push(X, Y);
    }
    return pts;
  }
  function s2(t) {
    const cov = t >= TC0 - 0.05;
    if (!cov) s1(Math.min(t, 2.3)); else bg(C.paper);
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    const q = seg(t, TC0, TC1, ioC);
    const waveA = (V ? 0.006 * H : 0.009 * H) * (1 - seg(t, TC0, TC0 + 0.35, oC)) * seg(t, T2, T2 + 0.4);
    for (let k = 0; k < NB; k++) {
      const n = stepCount(t);
      if (n - k <= 0.0001) continue;
      let yk = bandEdgeY(k, t);
      if (q > 0) {
        const qk = seg(t, TC0 + k * CST, TC0 + k * CST + CW, ioQ);
        yk = lerp(yk, L.ypk0, qk);
      }
      const top = bandCurve(yk, t, k, waveA);
      ctx.beginPath();
      const ext = seg(t, TC0 + k * CST, TC0 + k * CST + CW, ioC);
      const xl = lerp(-60, top[0], ext), xr = lerp(W + 60, top[top.length - 2], ext);
      ctx.moveTo(xl, top[1]);
      for (let i = 0; i < top.length; i += 2) ctx.lineTo(top[i], top[i + 1]);
      ctx.lineTo(xr, top[top.length - 1]);
      if (q <= 0) {
        ctx.lineTo(xr, H + 80);
        ctx.lineTo(xl, H + 80);
      } else {
        const thk = seg(t, TC0 + k * CST, TC0 + k * CST + CW, ioC);
        const sb = L.sb;
        const big = H * 2.2;
        const bot = [];
        for (let i = 0, j = 0; i < RX.length; i += 4, j += 2) {
          const th = (RB[i] - RT[i]) * sb;
          bot.push(top[j], top[j + 1] + lerp(big, th, thk));
        }
        ctx.lineTo(xr, top[top.length - 1] + lerp(big, (RB[RX.length - 1] - RT[RX.length - 1]) * sb, thk));
        for (let i = bot.length - 2; i >= 0; i -= 2) ctx.lineTo(bot[i], bot[i + 1]);
        ctx.lineTo(xl, top[1] + lerp(big, (RB[0] - RT[0]) * sb, thk));
      }
      ctx.closePath();
      ctx.fillStyle = BAND_COLORS[k];
      ctx.fill();
    }
  }

  const T3 = TC1;
  const T3E = 7.0;
  function camS3(t) {
    const p = seg(t, T3, T3E, ioC);
    const s = lg(L.sb, L.sL, p);
    const peakFinal = [L.logoScr[0] + (ROOF.cx - L.logoC[0]) * L.sL, L.logoScr[1] + (ROOF.top - L.logoC[1]) * L.sL];
    const sx = lerp(W / 2, peakFinal[0], p), sy = lerp(L.ypk0, peakFinal[1], p);
    return camMat(s, 0, ROOF.cx, ROOF.top, sx, sy);
  }
  const FIG = {
    figR_tower: { b: [579.56, 255.85, 608.97, 307.43], x0: 452, hops: [5.5, 5.75, 6.0], pop: 5.28 },
    figR_beast: { b: [538.36, 275.96, 572.68, 306.54], x0: 452, hops: [6.0, 6.25, 6.5], pop: 5.78 },
    figL_tower: { b: [237.28, 255.85, 266.7, 307.43], x0: 392.5, hops: [5.625, 5.875, 6.125], pop: 5.4 },
    figL_beast: { b: [273.57, 275.96, 307.89, 306.54], x0: 392.5, hops: [6.125, 6.375, 6.625], pop: 5.9 },
  };
  const HOP = 0.22;
  function figState(name, t) {
    const f = FIG[name];
    const cxF = (f.b[0] + f.b[2]) / 2, byF = f.b[3];
    const off = byF - roofAt(RT, cxF);
    const xs = [f.x0];
    for (let i = 1; i <= f.hops.length; i++) xs.push(lerp(f.x0, cxF, i / f.hops.length));
    let x = xs[0], y = roofAt(RT, x) + off, sx = 1, sy = 1;
    for (let i = 0; i < f.hops.length; i++) {
      const a = f.hops[i];
      if (t >= a) {
        const p = seg(t, a, a + HOP, ioC);
        const xa = xs[i], xb = xs[i + 1];
        x = lerp(xa, xb, p);
        const ya = roofAt(RT, xa) + off, yb = roofAt(RT, xb) + off;
        y = lerp(ya, yb, p) - 16 * Math.sin(Math.PI * p);
        if (t < a + HOP) { sy = 1 + 0.12 * Math.sin(Math.PI * p); sx = 1 - 0.07 * Math.sin(Math.PI * p); }
      }
    }
    const lastLand = f.hops.map(a => a + HOP).filter(a => t >= a).pop();
    if (lastLand !== undefined) {
      const sp = land(t, lastLand, 0.18);
      const sq = (1 - sp) * 0.22;
      sy *= 1 - sq; sx *= 1 + sq * 0.6;
    }
    const pop = land(t, f.pop, 0.2);
    return { dx: x - cxF, dy: y - byF, cx: cxF, by: byF, sx: sx * pop, sy: sy * pop, vis: t >= f.pop };
  }
  function drawFig(name, t, color, m) {
    const st = figState(name, t);
    if (!st.vis || st.sy <= 0.001) return;
    applyMat(m);
    ctx.translate(st.cx + st.dx, st.by + st.dy);
    ctx.scale(st.sx, st.sy);
    ctx.translate(-st.cx, -st.by);
    fillPart(name, color);
  }
  function drawRoofGroup(t, m, col, opts) {
    applyMat(m);
    fillPart('roof_outer', col.roof);
    const pi = opts.inner;
    if (pi > 0) {
      ctx.save();
      const half = (ROOF.x1 - ROOF.x0) / 2 * pi + 1;
      ctx.beginPath(); ctx.rect(ROOF.cx - half, 150, half * 2, 250); ctx.clip();
      fillPart('roof_inner', col.roof);
      ctx.restore();
    }
    const fd = opts.finial;
    if (fd !== null) {
      applyMat(m);
      ctx.translate(0, fd);
      fillPart('finial', col.roof);
    }
    for (const n of ['figR_tower', 'figR_beast', 'figL_tower', 'figL_beast']) drawFig(n, t, col.fig, m);
  }
  function finialDrop(t) {
    if (t < 4.98) return null;
    const sp = land(t, 4.98, 0.22);
    return -70 * (1 - sp);
  }
  function s3(t) {
    bg(C.paper);
    const m = camS3(t);
    drawRoofGroup(t, m, { roof: C.stone, fig: C.stone }, { inner: seg(t, 6.75, 7.15, oC), finial: finialDrop(t) });
    return m;
  }

  const T4 = 7.3;
  const FL = { cx: 422.28, by: 309.07, cy: 287.6 };
  const ECHO = [C.sun, C.red, C.sun, C.red, C.sun, C.stone];
  const TE0 = 7.72, TEI = 0.12, KE = 3.3;
  const TFLIP = 9.5;
  function flameScale(t) { return land(t, T4, 0.25); }
  function drawFlame(m, color, t) {
    const sy = flameScale(t);
    if (sy <= 0.001) return;
    applyMat(m);
    ctx.translate(FL.cx, FL.by);
    ctx.scale(lerp(0.6, 1, Math.min(1, sy)), sy);
    ctx.translate(-FL.cx, -FL.by);
    fillPart('flame', color);
  }
  function s4(t) {
    const m = s3(t);
    for (let j = 0; j < ECHO.length; j++) {
      const tj = TE0 + j * TEI;
      if (t < tj) continue;
      const g = Math.exp(KE * (t - tj)) - 1;
      const sc = 1 + g;
      applyMat(m);
      ctx.translate(FL.cx, FL.cy);
      ctx.scale(sc, sc);
      ctx.translate(-FL.cx, -FL.cy);
      fillPart('flame', ECHO[j]);
      if (j === ECHO.length - 1) {
        ctx.lineJoin = 'round';
        ctx.lineWidth = 16 * seg(t, tj, tj + 0.6, iC);
        if (ctx.lineWidth > 0.01) { ctx.strokeStyle = ECHO[j]; ctx.stroke(PATH.flame); }
      }
    }
    drawFlame(m, C.red, t);
  }

  function camL(t) {
    const punch = 1 + 0.035 * (1 - land(t, TFLIP, 0.25));
    return camMat(L.sL * punch, 0, L.logoC[0], L.logoC[1], L.logoScr[0], L.logoScr[1]);
  }
  function s5(t) {
    bg(C.stone);
    const m = camL(t);
    drawRoofGroup(t, m, { roof: C.paper, fig: C.paper }, { inner: 1, finial: 0 });
    drawFlame(m, C.red, t);
    const wordIn = (name, a) => {
      const p = seg(t, a, a + 0.42, oQn);
      if (p <= 0) return;
      const b = P[name].bbox;
      applyMat(m);
      ctx.save();
      ctx.beginPath(); ctx.rect(b[0] - 20, b[1] - 6, b[2] - b[0] + 40, b[3] - b[1] + 12); ctx.clip();
      ctx.translate(0, (1 - p) * (b[3] - b[1] + 10));
      fillPart(name, C.paper);
      ctx.restore();
    };
    wordIn('mak_small', 9.62);
    wordIn('jeok_small', 9.70);
    for (const [name, a, cx] of [['swirlL', 9.95, 298.9], ['swirlR', 9.95, 545.7]]) {
      const sp = land(t, a, 0.2);
      if (sp <= 0) continue;
      applyMat(m);
      ctx.translate(cx, 392.6); ctx.scale(sp, sp); ctx.translate(-cx, -392.6);
      fillPart(name, C.paper);
    }
    const tl = P.tagline.bbox;
    const reveal = seg(t, 9.98, 10.42, oC);
    if (reveal > 0) {
      applyMat(m);
      ctx.save();
      ctx.beginPath(); ctx.rect(tl[0] - 2, tl[1] - 3, (tl[2] - tl[0] + 4) * reveal, tl[3] - tl[1] + 6); ctx.clip();
      fillPart('tagline', C.paper);
      ctx.restore();
    }
  }

  function draw(t) {
    if (t < T2) s1(t);
    else if (t < T3) s2(t);
    else if (t < T4) s3(t);
    else if (t < TFLIP) s4(t);
    else s5(t);
  }

  KIT.start({ dur: DUR, setup() { buildRoofEdges(); layout(); }, draw });
})();
