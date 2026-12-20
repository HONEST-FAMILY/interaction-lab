// 가격표, 줄, 숫자 돌리기, 부드러운 움직임. 외부 주소 0개.
(() => {
  const C = window.C, TAU = Math.PI * 2, root = document.documentElement.style
  root.setProperty('--ink', C.ink); root.setProperty('--soft', C.soft)
  const digits = String(C.price), commaAfter = i => { const left = digits.length - 1 - i; return left > 0 && left % 3 === 0 }
  const K = window.K = { TAU, digits }
  K.ease = x => { x = Math.max(0, Math.min(1, x)); return x * x * x * (x * (6 * x - 15) + 10) }
  K.out = x => { x = Math.max(0, Math.min(1, x)); return 1 - Math.pow(1 - x, 3.4) }
  K.blink = (t, at) => 1 - .93 * Math.max(0, 1 - Math.abs(t - at) / .1)
  // 사이 시간 동안 1, 앞뒤는 0. 들여다보기, 기울이기에 쓴다
  K.hold = (t, a, b, c, d) => K.ease((t - a) / (b - a)) - K.ease((t - c) / (d - c))
  const shape = (w, h, r, hole) => {
    const m = h / 2, n = w * .15, x = hole.x, R = hole.r
    return `M${n} 0H${w - r}a${r} ${r} 0 0 1 ${r} ${r}V${h - r}a${r} ${r} 0 0 1-${r} ${r}H${n}a${r * 1.1} ${r * 1.1} 0 0 1-${r * .86}-${r * .4}L${r * .34} ${m + r * .84}a${r * 1.3} ${r * 1.3} 0 0 1 0-${r * 1.68}L${n - r * .86} ${r * .4}A${r * 1.1} ${r * 1.1} 0 0 1 ${n} 0ZM${x} ${m - R}a${R} ${R} 0 1 0 0 ${R * 2} ${R} ${R} 0 0 0 0-${R * 2}Z`
  }
  // 가격표. mode 'ask' = 물음표, 'reel' = 물음표에서 진짜 가격으로
  K.tag = (el, o) => {
    const { w, h, mode, top, foot } = o, s = h / 254, hx = w * .102, r = 18 * s, chars = digits.length
    const size = Math.min(78 * s, (w * .74) / (chars * .62 + Math.floor((chars - 1) / 3) * .27 + .78))
    el.style.width = w + 'px'; el.style.height = h + 'px'; el.style.transformOrigin = `${hx}px ${h / 2}px`; el.classList.add('a', 'sh')
    const body = [...digits].map((d, i) => (mode === 'ask' ? '<span class=ch data-q>?</span>' : '<span class=r><i></i></span>') + (commaAfter(i) ? ',' : '')).join('')
    el.innerHTML = `<svg class=a width=${w} height=${h}><path fill="${C.paper}" fill-rule=evenodd d="${shape(w, h, r, { x: hx, r: 15 * s })}"/><circle cx=${hx} cy=${h / 2} r=${19 * s} stroke="${C.tagRed}" stroke-width=${7 * s} fill=none /></svg>
      <div class=t style="left:${w * .17}px;width:${w * .8}px;top:${h * .125}px;font-size:${27 * s}px;font-weight:700;color:${C.tagRed}">${top || '어니스트패밀리 가격정찰제'}</div>
      <div class=t data-price style="left:${w * .17}px;width:${w * .8}px;top:${h * .5 - size * .6 - 2 * s}px;font-size:${size}px;line-height:1.2;font-weight:800"><span style="margin-right:.02em">₩</span>${body}</div>
      <div class=t style="left:${w * .17}px;width:${w * .8}px;top:${h * .735}px;font-size:${27 * s}px;font-weight:600">${foot}</div>`
    const qs = [...el.querySelectorAll('[data-q]')], rs = [...el.querySelectorAll('.r')]
    rs.forEach((b, i) => { const seq = ['?'], n = 12 + i % 3; for (let k = 0; k < n; k++) seq.push((k * 7 + i * 3) % 10); seq.push(digits[i]); b.innerHTML = `<i>${seq.join('</i><i>')}</i>`; b.n = seq.length - 1 })
    return {
      hop(t, at) { qs.forEach((q, i) => { const u = (t - at - i * .09) / .42; q.style.transform = `translateY(${u > 0 && u < 1 ? -size * .17 * Math.sin(Math.PI * u) : 0}px)` }) },
      roll(t, at) { const N = rs.length - 1; rs.forEach((b, i) => { const st = at + (N - i) * .07, du = 1.15 + (N - i) * .17 + (i === 0 ? .35 : 0); b.firstChild.style.marginTop = `${-1.2 * b.n * K.out((t - st) / du)}em` }) },
      end: at => at + (rs.length - 1) * .07 + 1.5 + (rs.length - 1) * .17
    }
  }
  // 줄 세 가닥: 뒤로 가는 두 가닥과 구멍 앞에 걸친 한 가닥
  K.string = (back, front, color = C.paper, width = 6) => {
    for (const s of [back, front]) { s.setAttribute('width', 1080); s.setAttribute('height', 1350); s.setAttribute('fill', 'none'); s.setAttribute('stroke', color); s.setAttribute('stroke-width', width); s.setAttribute('stroke-linecap', 'round') }
    back.innerHTML = '<path/><path/>'; front.innerHTML = '<path/>'
    return (A, B, hole, k = 1) => {
      const d = (P, bend) => `M${P}C${P[0] + (hole[0] - P[0]) * .15 - bend} ${P[1] + (hole[1] - P[1]) * .34} ${hole[0] + bend * .3} ${hole[1] - Math.abs(hole[1] - P[1]) * .4} ${hole}`
      back.children[0].setAttribute('d', d(A, 34 * k)); back.children[1].setAttribute('d', d(B, -14 * k))
      front.children[0].setAttribute('d', `M${hole[0] + 13 * k} ${hole[1] - 46 * k}C${hole[0] + 6 * k} ${hole[1] - 28 * k} ${hole[0] + 2 * k} ${hole[1] - 12 * k} ${hole}`)
    }
  }
})()
