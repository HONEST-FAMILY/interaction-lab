import argparse
import json
import math
import os
import re
import sys
from pathlib import Path

import fitz
import numpy as np

VECTOR_EXT = {".svg", ".ai", ".pdf"}
RASTER_EXT = {".png", ".jpg", ".jpeg", ".webp"}
PALETTE = ["#D60909", "#1F6FEB", "#00A86B", "#F59744", "#9B30FF", "#E91E63", "#795548", "#607D8B", "#FF9800", "#3F51B5", "#009688", "#8BC34A"]


def hex_of(c):
    if c is None:
        return None
    if len(c) == 1:
        c = (c[0], c[0], c[0])
    elif len(c) == 4:
        k = c[3]
        c = ((1 - c[0]) * (1 - k), (1 - c[1]) * (1 - k), (1 - c[2]) * (1 - k))
    return "#%02X%02X%02X" % tuple(max(0, min(255, round(v * 255))) for v in c[:3])


def strip_css_comments(s):
    return re.sub(r"/\*.*?\*/", "", s, flags=re.S)


def parse_css(svg):
    rules = []
    order = 0
    for block in re.findall(r"<style[^>]*>(.*?)</style>", svg, flags=re.S | re.I):
        block = block.replace("<![CDATA[", "").replace("]]>", "")
        for sel_txt, decl in re.findall(r"([^{}]+)\{([^}]*)\}", strip_css_comments(block)):
            decl = decl.strip().rstrip(";")
            if not decl:
                continue
            for sel in sel_txt.split(","):
                sel = sel.strip()
                m = re.fullmatch(r"([a-zA-Z][\w-]*)?((?:[.#][\w-]+)*)", sel)
                if not m or not sel:
                    continue
                tag = m.group(1)
                classes = re.findall(r"\.([\w-]+)", m.group(2))
                ids = re.findall(r"#([\w-]+)", m.group(2))
                spec = (len(ids), len(classes), 1 if tag else 0)
                rules.append((spec, order, tag, set(classes), set(ids), decl))
                order += 1
    rules.sort(key=lambda r: (r[0], r[1]))
    return rules


def inline_css(svg):
    rules = parse_css(svg)
    if not rules:
        return svg, 0
    hits = 0

    def repl(m):
        nonlocal hits
        tag, attrs, close = m.group(1), m.group(2) or "", m.group(3)
        if tag.lower() in ("style", "svg"):
            return m.group(0)
        cm = re.search(r'\sclass\s*=\s*"([^"]*)"', attrs) or re.search(r"\sclass\s*=\s*'([^']*)'", attrs)
        im = re.search(r'\sid\s*=\s*"([^"]*)"', attrs) or re.search(r"\sid\s*=\s*'([^']*)'", attrs)
        classes = set(cm.group(1).split()) if cm else set()
        eid = im.group(1) if im else None
        decls = []
        for spec, order, rtag, rclasses, rids, decl in rules:
            if rtag and rtag != tag:
                continue
            if rclasses and not rclasses <= classes:
                continue
            if rids and eid not in rids:
                continue
            decls.append(decl)
        if not decls:
            return m.group(0)
        hits += 1
        sm = re.search(r'\sstyle\s*=\s*"([^"]*)"', attrs)
        if sm:
            merged = ";".join(decls) + ";" + sm.group(1)
            attrs = attrs[:sm.start()] + f' style="{merged}"' + attrs[sm.end():]
        else:
            attrs = attrs + f' style="{";".join(decls)}"'
        return f"<{tag}{attrs}{close}>"

    out = re.sub(r"<([a-zA-Z][\w:.-]*)(\s[^<>]*?)?(/?)>", repl, svg)
    out = re.sub(r"<style[^>]*>.*?</style>", "", out, flags=re.S | re.I)
    return out, hits


def fix_svg_size(svg):
    m = re.search(r"<svg\b[^>]*>", svg)
    if not m:
        return svg, False
    tag = m.group(0)
    vb = re.search(r'viewBox\s*=\s*"([^"]+)"', tag)
    if not vb:
        return svg, False
    nums = [float(v) for v in re.split(r"[\s,]+", vb.group(1).strip()) if v]
    if len(nums) != 4:
        return svg, False
    w = re.search(r'\swidth\s*=\s*"([^"]*)"', tag)
    h = re.search(r'\sheight\s*=\s*"([^"]*)"', tag)
    bad = lambda x: x is None or "%" in x.group(1) or not re.match(r"^\s*[\d.]+\s*(px)?\s*$", x.group(1))
    if not (bad(w) or bad(h)):
        return svg, False
    new = re.sub(r'\s(width|height)\s*=\s*"[^"]*"', "", tag)
    new = new[:-1].rstrip("/") + f' width="{nums[2]}" height="{nums[3]}"' + (" />" if tag.endswith("/>") else ">")
    return svg[:m.start()] + new + svg[m.end():], True


def split_islands(polys):
    from shapely.geometry import Polygon, Point

    shapes = []
    for q in polys:
        try:
            shapes.append(Polygon(q).buffer(0) if len(q) >= 3 else None)
        except Exception:
            shapes.append(None)
    n = len(polys)
    depth = [0] * n
    parent = [-1] * n
    for i in range(n):
        probe = Point(polys[i][0])
        best, best_area = -1, float("inf")
        for j in range(n):
            if i == j or shapes[j] is None:
                continue
            if shapes[j].area > (shapes[i].area if shapes[i] is not None else 0) and shapes[j].contains(probe):
                depth[i] += 1
                if shapes[j].area < best_area:
                    best, best_area = j, shapes[j].area
        parent[i] = best
    groups = {}
    for i in range(n):
        if depth[i] % 2 == 0:
            groups.setdefault(i, [i])
    for i in range(n):
        if depth[i] % 2 == 1:
            root = parent[i] if parent[i] in groups else None
            if root is None:
                groups.setdefault(i, [i])
            else:
                groups[root].append(i)
    return [[polys[k] for k in members] for members in groups.values()]


def open_vector(path, page_no):
    ext = path.suffix.lower()
    notes = []
    if ext == ".svg":
        raw = path.read_text(encoding="utf-8", errors="replace")
        raw, resized = fix_svg_size(raw)
        raw, nvar = re.subn(r"var\(\s*--[\w-]+\s*,\s*([^()]+?)\s*\)", r"\1", raw)
        if nvar:
            notes.append(f"css var() replaced by its fallback color in {nvar} places")
        if resized:
            notes.append("svg width/height missing or in %: used the viewBox size")
        svg, hits = inline_css(raw)
        if hits:
            notes.append(f"css rules inlined into {hits} elements")
        doc = fitz.open(stream=svg.encode("utf-8"), filetype="svg")
        if re.search(r"<text[\s>]", svg):
            outlined = doc[0].get_svg_image(text_as_path=True)
            doc = fitz.open(stream=outlined.encode("utf-8"), filetype="svg")
            notes.append("live text converted to outlines")
        if re.search(r"<(image)[\s>]", svg):
            notes.append("WARNING: embedded bitmap ignored")
        if re.search(r"Gradient", svg):
            notes.append("WARNING: gradient fill flattened to one color")
        return doc, 0, notes
    doc = fitz.open(str(path), filetype="pdf")
    return doc, page_no, notes


def flatten_cubic(p0, p1, p2, p3, tol, out):
    def flat(a, b, c, d):
        ux = 3 * b[0] - 2 * a[0] - d[0]
        uy = 3 * b[1] - 2 * a[1] - d[1]
        vx = 3 * c[0] - a[0] - 2 * d[0]
        vy = 3 * c[1] - a[1] - 2 * d[1]
        return max(ux * ux, vx * vx) + max(uy * uy, vy * vy) <= 16 * tol * tol

    def rec(a, b, c, d, depth):
        if depth > 14 or flat(a, b, c, d):
            out.append(d)
            return
        mid = lambda u, v: ((u[0] + v[0]) / 2, (u[1] + v[1]) / 2)
        ab, bc, cd = mid(a, b), mid(b, c), mid(c, d)
        abc, bcd = mid(ab, bc), mid(bc, cd)
        m = mid(abc, bcd)
        rec(a, ab, abc, m, depth + 1)
        rec(m, bcd, cd, d, depth + 1)

    rec(p0, p1, p2, p3, 0)


def pt(p):
    return (float(p.x), float(p.y))


def subpaths_of(items, tol, min_pts=3):
    subs = []
    cur = None
    last = None
    for it in items:
        op = it[0]
        if op == "re":
            r = it[1]
            box = [(r.x0, r.y0), (r.x1, r.y0), (r.x1, r.y1), (r.x0, r.y1)]
            if len(it) > 2 and it[2] == -1:
                box.reverse()
            subs.append(box)
            cur = last = None
            continue
        if op == "qu":
            q = it[1]
            subs.append([pt(q.ul), pt(q.ur), pt(q.lr), pt(q.ll)])
            cur = last = None
            continue
        a = pt(it[1])
        if cur is None or last is None or abs(a[0] - last[0]) > 1e-4 or abs(a[1] - last[1]) > 1e-4:
            cur = [a]
            subs.append(cur)
        if op == "l":
            b = pt(it[2])
            cur.append(b)
            last = b
        elif op == "c":
            flatten_cubic(a, pt(it[2]), pt(it[3]), pt(it[4]), tol, cur)
            last = cur[-1]
    clean = []
    for s in subs:
        if len(s) > 1 and abs(s[0][0] - s[-1][0]) < 1e-6 and abs(s[0][1] - s[-1][1]) < 1e-6:
            s = s[:-1]
        if len(s) >= min_pts:
            clean.append(s)
    return clean


def area(poly):
    a = 0.0
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        a += x1 * y2 - x2 * y1
    return a / 2


def stroke_to_polys(subs, width, closed_flags, cap, join):
    from shapely.geometry import LineString, LinearRing, Polygon, MultiPolygon
    from shapely.ops import unary_union

    cap_style = {0: 2, 1: 1, 2: 3}.get(cap, 2)
    join_style = {0: 2, 1: 1, 2: 3}.get(join, 2)
    geoms = []
    for s, closed in zip(subs, closed_flags):
        if len(s) < 2:
            continue
        line = LinearRing(s) if closed and len(s) >= 3 else LineString(s)
        geoms.append(line.buffer(width / 2, cap_style=cap_style, join_style=join_style, mitre_limit=4))
    if not geoms:
        return []
    g = unary_union(geoms)
    polys = []
    for p in (g.geoms if isinstance(g, MultiPolygon) else [g]):
        if not isinstance(p, Polygon) or p.is_empty:
            continue
        polys.append(list(p.exterior.coords)[:-1])
        for hole in p.interiors:
            polys.append(list(hole.coords)[:-1])
    return polys


def vector_items(path, page_no, tol_ratio):
    doc, page_no, notes = open_vector(path, page_no)
    page = doc[page_no]
    pw, ph = page.rect.width, page.rect.height
    span = max(pw, ph)
    tol = span * tol_ratio
    items = []
    skipped = []
    for d in page.get_drawings():
        typ = d.get("type") or ""
        lines = subpaths_of(d["items"], tol, min_pts=2)
        subs = [q for q in lines if len(q) >= 3]
        if not lines:
            continue
        if "f" in typ and subs and d.get("fill") is not None and (d.get("fill_opacity") is None or d.get("fill_opacity") > 0.01):
            r = d["rect"]
            fill = hex_of(d["fill"])
            covers = (r.width * r.height) / max(1e-9, pw * ph)
            if covers > 0.9 and len(subs) == 1 and len(subs[0]) <= 5:
                skipped.append(f"background {fill} {covers:.0%}")
            else:
                items.append({"kind": "fill", "fill": fill, "rule": "evenodd" if d.get("even_odd") else "nonzero", "polys": subs,
                              "opacity": d.get("fill_opacity")})
        if "s" in typ and d.get("color") is not None and (d.get("width") or 0) > 0:
            closed = [bool(d.get("closePath"))] * len(lines)
            polys = stroke_to_polys(lines, float(d.get("width") or 1), closed, (d.get("lineCap") or (0,))[0], int(d.get("lineJoin") or 0))
            if polys:
                items.append({"kind": "stroke", "fill": hex_of(d["color"]), "rule": "evenodd", "polys": polys, "stroke_width": d.get("width")})
    view = [0.0, 0.0, pw, ph]
    semi = sum(1 for it in items if it.get("opacity") is not None and it["opacity"] < 0.99)
    if semi:
        notes.append(f"WARNING: {semi} semi-transparent pieces (opacity is kept in items.json, the comp fills solid colors)")
    return items, view, notes + [f"skipped {s}" for s in skipped]


def own_color(rgb, lab, c):
    import cv2

    x, y, w, h = cv2.boundingRect(c)
    m = np.zeros((h, w), np.uint8)
    cv2.drawContours(m, [c - [x, y]], -1, 255, -1)
    sub, part = rgb[y:y + h, x:x + w], lab[y:y + h, x:x + w]
    inner = cv2.erode(m, np.ones((5, 5), np.uint8)) > 0
    for sel in (inner & part, (m > 0) & part):
        if sel.sum() >= 20:
            return "#%02X%02X%02X" % tuple(int(v) for v in np.median(sub[sel], axis=0))
    return None


def raster_items(path, max_colors, min_share):
    import cv2
    from PIL import Image

    im = Image.open(path).convert("RGBA")
    bgc = Image.new("RGBA", im.size, (255, 255, 255, 255))
    bgc.alpha_composite(im)
    rgb = np.asarray(bgc.convert("RGB"))
    scale = max(1.0, 3000 / max(rgb.shape[:2]))
    if scale > 1:
        rgb = cv2.resize(rgb, (round(rgb.shape[1] * scale), round(rgb.shape[0] * scale)), interpolation=cv2.INTER_CUBIC)
    h, w = rgb.shape[:2]
    data = rgb.reshape(-1, 3).astype(np.float32)
    sample = data[np.random.default_rng(7).choice(len(data), min(len(data), 200000), replace=False)]
    crit = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 30, 0.5)
    _, _, centers = cv2.kmeans(sample, max_colors, None, crit, 4, cv2.KMEANS_PP_CENTERS)
    dist = ((data[:, None, :] - centers[None, :, :]) ** 2).sum(-1)
    labels = dist.argmin(1).reshape(h, w)
    border = np.concatenate([labels[0], labels[-1], labels[:, 0], labels[:, -1]])
    bg = np.bincount(border, minlength=len(centers)).argmax()
    items = []
    notes = [f"raster traced at {w}x{h} (scale {scale:.2f}); edges are approximations, avoid extreme close-ups"]
    for k in range(len(centers)):
        if k == bg:
            continue
        mask = (labels == k).astype(np.uint8) * 255
        if mask.mean() / 255 < min_share:
            continue
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
        cnts, hier = cv2.findContours(mask, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
        if hier is None:
            continue
        hier = hier[0]
        lab = labels == k
        fill = "#%02X%02X%02X" % tuple(int(v) for v in centers[k])
        for i, c in enumerate(cnts):
            if hier[i][3] != -1 or cv2.contourArea(c) < 40:
                continue
            polys = [cv2.approxPolyDP(c, 0.6, True).reshape(-1, 2).tolist()]
            j = hier[i][2]
            while j != -1:
                if cv2.contourArea(cnts[j]) >= 20:
                    polys.append(cv2.approxPolyDP(cnts[j], 0.6, True).reshape(-1, 2).tolist())
                j = hier[j][0]
            items.append({"kind": "raster", "fill": own_color(rgb, lab, c) or fill, "rule": "evenodd",
                          "polys": [[(float(x), float(y)) for x, y in p] for p in polys]})
    return items, [0.0, 0.0, float(w), float(h)], notes


def bbox_of(polys):
    xs = [p[0] for poly in polys for p in poly]
    ys = [p[1] for poly in polys for p in poly]
    return [min(xs), min(ys), max(xs), max(ys)]


def decimals_for(span):
    return 2 if span >= 200 else 3 if span >= 20 else 4


def svg_doc(view, body, pad_ratio=0.04, bg="#ECEFF1"):
    x0, y0, x1, y1 = view
    pad = max(x1 - x0, y1 - y0) * pad_ratio
    vb = f"{x0 - pad} {y0 - pad} {x1 - x0 + 2 * pad} {y1 - y0 + 2 * pad}"
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{vb}" width="{x1 - x0 + 2 * pad}" height="{y1 - y0 + 2 * pad}">'
            f'<rect x="{x0 - pad}" y="{y0 - pad}" width="{x1 - x0 + 2 * pad}" height="{y1 - y0 + 2 * pad}" fill="{bg}"/>' + body + "</svg>")


def path_d(polys, dec=3):
    f = lambda v: f"{v:.{dec}f}"
    return "".join("M" + " L".join(f"{f(x)} {f(y)}" for x, y in poly) + "Z" for poly in polys)


def render_svg(svg, out_png, width_px):
    doc = fitz.open(stream=svg.encode("utf-8"), filetype="svg")
    page = doc[0]
    zoom = width_px / page.rect.width
    pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False)
    pix.save(str(out_png))
    return pix.width, pix.height


def overview(items, view, out_png, label_key):
    x0, y0, x1, y1 = view
    span = max(x1 - x0, y1 - y0)
    fs = span / 55
    body = []
    for it in items:
        body.append(f'<path d="{path_d(it["polys"])}" fill="{it["fill"]}" fill-rule="{it["rule"]}"/>')
    for it in items:
        b = it["bbox"]
        cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
        body.append(f'<rect x="{b[0]}" y="{b[1]}" width="{b[2] - b[0]}" height="{b[3] - b[1]}" fill="none" stroke="#00BCD4" stroke-width="{span / 1200}"/>')
        for paint in (f'fill="#FFF" stroke="#FFF" stroke-width="{fs / 5}"', 'fill="#000"'):
            body.append(f'<text x="{cx}" y="{cy + fs * 0.35}" font-family="Helvetica" font-size="{fs}" text-anchor="middle" {paint}>{it[label_key]}</text>')
    return render_svg(svg_doc(view, "".join(body)), out_png, 2200)


def grid(entries, out_png, cols=8, cell=260):
    rows = max(1, math.ceil(len(entries) / cols))
    W, H = cols * cell, rows * (cell + 34)
    body = [f'<rect x="0" y="0" width="{W}" height="{H}" fill="#FFFFFF"/>']
    for n, (label, it, color) in enumerate(entries):
        b = it["bbox"]
        w, h = max(1e-6, b[2] - b[0]), max(1e-6, b[3] - b[1])
        s = min((cell - 30) / w, (cell - 30) / h)
        cx0 = (n % cols) * cell
        cy0 = (n // cols) * (cell + 34)
        ox = cx0 + (cell - w * s) / 2 - b[0] * s
        oy = cy0 + (cell - h * s) / 2 - b[1] * s
        body.append(f'<rect x="{cx0 + 4}" y="{cy0 + 4}" width="{cell - 8}" height="{cell + 26}" fill="#F4F6F8"/>')
        body.append(f'<g transform="matrix({s},0,0,{s},{ox},{oy})"><path d="{path_d(it["polys"])}" fill="{color}" fill-rule="{it["rule"]}"/></g>')
        body.append(f'<text x="{cx0 + 10}" y="{cy0 + cell + 20}" font-family="Helvetica" font-size="15" fill="#111">{label}</text>')
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}">' + "".join(body) + "</svg>"
    return render_svg(svg, out_png, W)


def cmd_extract(a):
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    names = a.names.split(",") if a.names else []
    all_items = []
    sources = {}
    views = []
    for n, src in enumerate(a.src):
        p = Path(src)
        name = names[n] if n < len(names) else (p.stem if len(a.src) > 1 else "main")
        ext = p.suffix.lower()
        if ext in VECTOR_EXT:
            items, view, notes = vector_items(p, a.page, a.tol)
            kind = "vector"
        elif ext in RASTER_EXT:
            items, view, notes = raster_items(p, a.colors, a.min_share)
            kind = "raster"
        else:
            raise SystemExit(f"unsupported file type {ext}: use svg, ai, pdf, png, jpg (eps: save as pdf or svg first)")
        if a.split:
            split = []
            for it in items:
                if len(it["polys"]) > 1:
                    split += [dict(it, polys=isl) for isl in split_islands(it["polys"])]
                else:
                    split.append(it)
            if len(split) != len(items):
                notes.append(f"split into islands: {len(items)} -> {len(split)} items")
            items = split
        span = max(view[2] - view[0], view[3] - view[1])
        dec = decimals_for(span)
        i = 0
        for it in items:
            polys = [[(round(x, dec), round(y, dec)) for x, y in poly] for poly in it["polys"]]
            min_area = (span * 1.7e-4) ** 2 if kind == "vector" else 0.0
            polys = [q for q in polys if abs(area(q)) >= min_area]
            if not polys:
                continue
            it["polys"] = polys
            it["id"] = f"{name}:{i}"
            i += 1
            it["src"] = name
            it["bbox"] = [round(v, dec) for v in bbox_of(polys)]
            it["points"] = sum(len(q) for q in polys)
            all_items.append(it)
        sources[name] = {"file": str(p), "kind": kind, "view": [round(v, dec) for v in view], "notes": notes}
        views.append((name, view))
        print(f"{name}: {kind} {len([x for x in all_items if x['src'] == name])} items, view {[round(v, 1) for v in view]}")
        for note in notes:
            print(f"  - {note}")
    data = {"sources": sources, "items": [{k: v for k, v in it.items() if k != "polys"} | {"polys": [[c for xy in q for c in xy] for q in it["polys"]]} for it in all_items]}
    (out / "items.json").write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")
    for name, view in views:
        its = [it for it in all_items if it["src"] == name]
        for it in its:
            it["label"] = it["id"].split(":", 1)[1]
        if its:
            w, h = overview(its, view, out / f"items_{name}.png", "label")
            print(f"  overview: {out / f'items_{name}.png'} {w}x{h}")
        for page_no in range(0, len(its), 96):
            chunk = its[page_no:page_no + 96]
            entries = [(f'{it["id"]} {it["fill"]} {it["kind"][0]}', it, "#111111") for it in chunk]
            gp = out / f"items_{name}_grid{page_no // 96 + 1}.png"
            grid(entries, gp)
            print(f"  grid: {gp}")
    print(f"wrote {out / 'items.json'} ({len(all_items)} items)")


def parse_ids(spec, by_src):
    picked = []
    for tok in spec:
        src, _, rest = tok.partition(":")
        if src not in by_src:
            raise SystemExit(f"unknown source '{src}' in '{tok}'")
        if "-" in rest:
            a, b = rest.split("-", 1)
            rng = range(int(a), int(b) + 1)
        else:
            rng = [int(rest)]
        for i in rng:
            key = f"{src}:{i}"
            if key not in by_src[src]:
                raise SystemExit(f"no item {key}")
            picked.append(by_src[src][key])
    return picked


def as_list(x):
    return [x] if isinstance(x, str) else x


def select(spec, items, by_src):
    if isinstance(spec, (list, str)):
        return parse_ids(as_list(spec), by_src)
    pool = items
    if "src" in spec:
        pool = [it for it in pool if it["src"] == spec["src"]]
    if "ids" in spec:
        pool = parse_ids(as_list(spec["ids"]), by_src)
    cx = spec.get("cx")
    cy = spec.get("cy")
    within = spec.get("within")
    fills = spec.get("fill")
    if isinstance(fills, str):
        fills = [fills]
    out = []
    for it in pool:
        b = it["bbox"]
        x, y = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
        if cx and not (cx[0] <= x <= cx[1]):
            continue
        if cy and not (cy[0] <= y <= cy[1]):
            continue
        if within and not (b[0] >= within[0] and b[1] >= within[1] and b[2] <= within[2] and b[3] <= within[3]):
            continue
        if fills and it["fill"].upper() not in [f.upper() for f in fills]:
            continue
        out.append(it)
    if "not" in spec:
        drop = {it["id"] for it in parse_ids(as_list(spec["not"]), by_src)}
        out = [it for it in out if it["id"] not in drop]
    return out


def cmd_group(a):
    out_dir = Path(a.dir)
    data = json.loads((out_dir / "items.json").read_text(encoding="utf-8"))
    items = data["items"]
    for it in items:
        flat = it["polys"]
        it["polys"] = [[(q[i], q[i + 1]) for i in range(0, len(q), 2)] for q in flat]
    by_src = {}
    for it in items:
        by_src.setdefault(it["src"], {})[it["id"]] = it
    groups = json.loads(Path(a.groups).read_text(encoding="utf-8"))
    parts_spec = groups.get("parts", groups)
    used = {}
    result = {}
    entries = []
    for n, (name, spec) in enumerate(parts_spec.items()):
        picked = select(spec, items, by_src)
        if not picked:
            raise SystemExit(f"part '{name}' selected nothing")
        for it in picked:
            used.setdefault(it["id"], []).append(name)
        polys = [q for it in picked for q in it["polys"]]
        rules = {it["rule"] for it in picked}
        fills = sorted({it["fill"] for it in picked})
        rule = rules.pop() if len(rules) == 1 else "evenodd"
        if groups.get("rule"):
            rule = groups["rule"]
        span = max(abs(v) for q in polys for xy in q for v in xy) or 1
        dec = decimals_for(span)
        result[name] = {"polys": [[round(c, dec) for xy in q for c in xy] for q in polys], "bbox": [round(v, dec) for v in bbox_of(polys)],
                        "rule": rule, "fill": max(picked, key=lambda it: (it["bbox"][2] - it["bbox"][0]) * (it["bbox"][3] - it["bbox"][1]))["fill"],
                        "items": [it["id"] for it in picked]}
        if len(fills) > 1:
            result[name]["fills"] = fills
        entries.append((name, {"polys": polys, "bbox": bbox_of(polys), "rule": rule}, PALETTE[n % len(PALETTE)]))
        print(f"{name:18s} items {len(picked):3d} points {sum(len(q) for q in polys):6d} bbox {[round(v, 1) for v in result[name]['bbox']]} fill {','.join(fills)}")
    dup = {k: v for k, v in used.items() if len(v) > 1}
    if dup:
        print("WARNING: items used in more than one part:", json.dumps(dup, ensure_ascii=False))
    out = Path(a.out) if a.out else out_dir / "polys.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({k: {kk: vv for kk, vv in v.items() if kk != "items"} for k, v in result.items()}, separators=(",", ":")), encoding="utf-8")
    gp = out.with_name(out.stem + "_parts.png")
    grid(entries, gp, cols=6, cell=300)
    print(f"wrote {out} ({out.stat().st_size} bytes), preview {gp}")


def mask_of(img, key):
    a = np.asarray(img.convert("RGB")).astype(np.int16)
    return a, np.abs(a - np.array(key, dtype=np.int16)).sum(axis=2) > 60


def cmd_verify(a):
    import base64
    import io
    from PIL import Image
    from playwright.sync_api import sync_playwright

    key = (255, 0, 255)
    bad = 0
    with sync_playwright() as pw:
        b = pw.chromium.launch(channel="chrome", headless=True, args=["--use-angle=d3d11", "--enable-gpu", "--ignore-gpu-blocklist"])
        pg = b.new_page(viewport={"width": a.width, "height": a.width}, device_scale_factor=1)
        for d in a.dirs:
            out = Path(d)
            data = json.loads((out / "items.json").read_text(encoding="utf-8"))
            for name, src in data["sources"].items():
                x0, y0, x1, y1 = src["view"]
                vw, vh = x1 - x0, y1 - y0
                W = a.width
                H = max(1, round(W * vh / vw))
                its = [it for it in data["items"] if it["src"] == name]
                body = "".join(
                    f'<path d="{path_d([[(q[i], q[i + 1]) for i in range(0, len(q), 2)] for q in it["polys"]])}" fill="{it["fill"]}" fill-opacity="{it.get("opacity") if it.get("opacity") is not None else 1}" fill-rule="{it["rule"]}"/>'
                    for it in its)
                ours = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{x0} {y0} {vw} {vh}" width="{W}" height="{H}" preserveAspectRatio="none">'
                        f'{body}</svg>')
                f = Path(src["file"])
                if src["kind"] == "raster":
                    truth = "data:image/png;base64," + base64.b64encode(f.read_bytes()).decode()
                elif f.suffix.lower() == ".svg":
                    raw, _ = fix_svg_size(f.read_text(encoding="utf-8", errors="replace"))
                    truth = "data:image/svg+xml;base64," + base64.b64encode(raw.encode("utf-8")).decode()
                else:
                    doc = fitz.open(str(f), filetype="pdf")
                    pix = doc[a.page].get_pixmap(matrix=fitz.Matrix(W / doc[a.page].rect.width, W / doc[a.page].rect.width), alpha=True)
                    truth = "data:image/png;base64," + base64.b64encode(pix.tobytes("png")).decode()
                html = ('<html><body style="margin:0;background:rgb(255,0,255)">'
                        f'<img id="t" src="{truth}" style="display:block;width:{W}px;height:{H}px">'
                        f'<img id="o" src="data:image/svg+xml;base64,{base64.b64encode(ours.encode("utf-8")).decode()}" style="display:block;width:{W}px;height:{H}px">'
                        '</body></html>')
                pg.set_viewport_size({"width": W, "height": H * 2})
                pg.set_content(html)
                pg.wait_for_function("[...document.images].every(i => i.complete && i.naturalWidth > 0)", timeout=30000)
                shot = Image.open(io.BytesIO(pg.screenshot(full_page=True)))
                top = shot.crop((0, 0, W, H))
                bot = shot.crop((0, H, W, 2 * H))
                ta, tm = mask_of(top, key)
                oa, om = mask_of(bot, key)
                union = (tm | om).sum()
                iou = float((tm & om).sum() / union) if union else 1.0
                import cv2
                k = np.ones((5, 5), np.uint8)
                near_o = cv2.dilate(om.astype(np.uint8), k) > 0
                near_t = cv2.dilate(tm.astype(np.uint8), k) > 0
                missing = tm & ~near_o
                extra = om & ~near_t
                off = float((missing.sum() + extra.sum()) / union) if union else 0.0
                both = tm & om
                cdiff = float(np.abs(ta[both] - oa[both]).mean()) if both.any() else 0.0
                diff = np.zeros((H, W, 3), np.uint8) + 255
                diff[missing] = (220, 30, 30)
                diff[extra] = (30, 90, 230)
                diff[both] = (200, 200, 200)
                sheet = Image.new("RGB", (W * 3 + 20, H), (255, 255, 255))
                sheet.paste(top.convert("RGB"), (0, 0))
                sheet.paste(bot.convert("RGB"), (W + 10, 0))
                sheet.paste(Image.fromarray(diff), (2 * W + 20, 0))
                vp = out / f"verify_{name}.png"
                sheet.save(vp)
                ok = off <= a.max_off and cdiff <= a.max_color
                bad += 0 if ok else 1
                print(f"[{'PASS' if ok else 'FAIL'}] {out.name}/{name}: shape off {off:.2%} beyond 2px edges (max {a.max_off:.0%}), overlap {iou:.3f},"
                      f" color diff {cdiff:.1f} (max {a.max_color})  red=missing in ours, blue=extra in ours -> {vp}")
        b.close()
    sys.exit(1 if bad else 0)


def main():
    ap = argparse.ArgumentParser(description="logo file -> numbered pieces -> named parts (polys.json) for the logo intro comp")
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("extract")
    e.add_argument("out")
    e.add_argument("src", nargs="+")
    e.add_argument("--names", default="")
    e.add_argument("--page", type=int, default=0)
    e.add_argument("--tol", type=float, default=5e-5)
    e.add_argument("--colors", type=int, default=6)
    e.add_argument("--min-share", type=float, default=0.002)
    e.add_argument("--split", action="store_true")
    v = sub.add_parser("verify")
    v.add_argument("dirs", nargs="+")
    v.add_argument("--width", type=int, default=1000)
    v.add_argument("--page", type=int, default=0)
    v.add_argument("--max-off", type=float, default=0.01)
    v.add_argument("--max-color", type=float, default=30.0)
    g = sub.add_parser("group")
    g.add_argument("dir")
    g.add_argument("groups")
    g.add_argument("--out", default="")
    a = ap.parse_args()
    {"extract": cmd_extract, "group": cmd_group, "verify": cmd_verify}[a.cmd](a)


if __name__ == "__main__":
    main()
