(() => {
  const { W, H, V, lerp, lg, land, P, fillPart, bg, boxOf, fitScale, camMat, applyMat } = KIT;
  const DUR = 7.0;
  const C = { a: '#111111', b: '#F2F2F2' };
  const T_PULL = 0.3, PULL = 1.6, T_CUT = 3.2, ZOOM = 6;
  let NAMES = [], B = null, F = null, S = 1;

  function area(n) {
    const b = P[n].bbox;
    return (b[2] - b[0]) * (b[3] - b[1]);
  }

  function setup() {
    NAMES = Object.keys(P);
    B = boxOf(NAMES);
    S = fitScale(NAMES, V ? 0.72 : 0.42, V ? 0.32 : 0.5);
    F = boxOf(NAMES.slice().sort((x, y) => area(y) - area(x))[0]);
  }

  function logo(m, color) {
    applyMat(m);
    for (const n of NAMES) fillPart(n, color);
  }

  function draw(t) {
    if (t < T_CUT) {
      bg(C.a);
      const k = land(t, T_PULL, PULL);
      logo(camMat(lg(S * ZOOM, S, k), 0, lerp(F.cx, B.cx, k), lerp(F.cy, B.cy, k), W / 2, H / 2), C.b);
      return;
    }
    bg(C.b);
    const punch = 1 + 0.04 * (1 - land(t, T_CUT, 0.3));
    logo(camMat(S * punch, 0, B.cx, B.cy, W / 2, H / 2), C.a);
  }

  KIT.start({ dur: DUR, setup, draw });
})();
