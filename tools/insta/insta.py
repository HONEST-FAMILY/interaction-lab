# 인스타 카드 도구. 맥, 윈도우 같은 명령. 준비: pip install playwright pillow numpy, 크롬, ffmpeg
#   python insta.py new   (작업폴더)            틀을 복사한다
#   python insta.py cover (작업폴더) a b c       cover_a.html … 첫 장 후보를 정지 그림으로 찍어 나란히 + 작게
#   python insta.py still (작업폴더)            모든 장을 찍고 모아보기를 만든다
#   python insta.py check (작업폴더)            숫자 검사. 하나라도 떨어지면 판정자에게 넘기지 않는다
#   python insta.py film  (작업폴더)            첫 장과 마지막 장을 영상으로
#   python insta.py page  (작업폴더)            넘겨보는 페이지(index.html)와 올릴 파일 묶음(upload/)
import sys, os, re, json, shutil, subprocess, io
from pathlib import Path
from playwright.sync_api import sync_playwright
from PIL import Image
import numpy as np

HERE = Path(__file__).resolve().parent
W, H = 1080, 1350


def ffmpeg():
    for p in (os.environ.get("FFMPEG"), str(Path.home() / "work/issue-2639/bin/ffmpeg"), "C:/Users/ssa41/bin/ffmpeg.exe", shutil.which("ffmpeg")):
        if p and os.path.exists(p):
            return p
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError:
        raise SystemExit("ffmpeg 이 없다. pip install imageio-ffmpeg 하거나 FFMPEG 에 경로를 넣는다")


class Shot:
    def __init__(self, d):
        self.d, self.pw = Path(d).resolve(), sync_playwright().start()
        self.b = self.pw.chromium.launch(channel="chrome", args=["--allow-file-access-from-files", "--force-color-profile=srgb"])
        self.errors = []

    def open(self, name, w=W):
        pg = self.b.new_page(viewport={"width": w, "height": H})
        pg.on("pageerror", lambda e: self.errors.append(f"{name}: {e}"))
        pg.on("requestfailed", lambda r: self.errors.append(f"{name}: 못 읽은 파일 {r.url[-60:]}"))
        pg.goto((self.d / name).as_uri())
        pg.evaluate("Promise.all([document.fonts.ready,...[...document.images].map(i=>i.decode().catch(()=>0))])")
        pg.wait_for_timeout(150)
        return pg

    def close(self):
        self.b.close(); self.pw.stop()


def img(pg, **k):
    return Image.open(io.BytesIO(pg.screenshot(**k))).convert("RGB")


def row(ims, w, gap=8, bg=(244, 242, 238)):
    h = round(w * H / W); o = Image.new("RGB", (len(ims) * (w + gap) - gap, h), bg)
    for i, m in enumerate(ims):
        o.paste(m.resize((w, h), Image.LANCZOS), (i * (w + gap), 0))
    return o


def stack(rows, gap=16, bg=(244, 242, 238)):
    o = Image.new("RGB", (max(r.width for r in rows), sum(r.height + gap for r in rows) - gap), bg); y = 0
    for r in rows:
        o.paste(r, (0, y)); y += r.height + gap
    return o


def new(d):
    d = Path(d); d.mkdir(parents=True, exist_ok=True)
    if (d / "config.js").exists():
        raise SystemExit("이미 틀이 있다")
    shutil.copytree(HERE / "template", d, dirs_exist_ok=True); print("복사함", d)


def cover(d, names):
    s = Shot(d); ims = []
    for n in names:
        pg = s.open(f"cover_{n}.html"); ims.append(img(pg)); pg.close()
    s.close(); o = Path(d) / "out"; o.mkdir(exist_ok=True)
    stack([row(ims, 620), row(ims, 120)]).save(o / "covers.jpg", quality=92); print("out/covers.jpg", s.errors or "오류 없음")


def still(d):
    d = Path(d); o = d / "out"; o.mkdir(exist_ok=True); s = Shot(d); ims = []
    pg = s.open("cover.html"); ims.append(img(pg)); pg.close()
    pg = s.open("deck.html"); n = pg.evaluate("document.querySelectorAll('.c:not(.bg)').length"); pg.set_viewport_size({"width": n * W, "height": H}); pg.wait_for_timeout(200)
    ims += [img(pg, clip={"x": i * W, "y": 0, "width": W, "height": H}) for i in range(n)]; pg.close()
    pg = s.open("final.html"); pg.evaluate("seek(T-.05)"); ims.append(img(pg)); pg.close(); s.close()
    for f in o.glob("[0-9][0-9].jpg"):
        f.unlink()
    for i, m in enumerate(ims, 1):
        m.save(o / f"{i:02d}.jpg", quality=93)
    stack([row(ims[i:i + 4], 480) for i in range(0, len(ims), 4)]).save(o / "sheet.jpg", quality=90)
    row(ims, 120, 3).save(o / "small.jpg", quality=92)
    print(len(ims), "장", s.errors or "오류 없음")


MEASURE = r"""() => {
  const vis = e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 }
  const box = e => { const g = document.createRange(); g.selectNodeContents(e); const r = g.getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom].map(Math.round) }
  const deck = [...document.querySelectorAll('.c:not(.bg)')]
  const cards = deck.length ? deck.map((c, i) => [c, i * 1080]) : [[document.body, 0]]
  const pics = [...document.querySelectorAll('img')].filter(vis).map(i => { const r = i.getBoundingClientRect(); return { src: i.getAttribute('src'), box: [r.left, r.top, r.right, r.bottom].map(Math.round), up: +(i.offsetWidth / i.naturalWidth).toFixed(2) } })
  const holders = [...document.querySelectorAll('.ph,.pc')].map(e => { const r = e.getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom].map(Math.round) })
  return { text: document.body.innerText, pics, holders, cards: cards.map(([c, x]) => ({ x, heads: [...c.querySelectorAll('h1,h2')].filter(vis).map(e => ({ s: e.innerText, size: parseFloat(getComputedStyle(e).fontSize), box: box(e) })), paras: [...c.querySelectorAll('p')].filter(e => vis(e) && e.innerText.trim()).map(e => ({ s: e.innerText, size: parseFloat(getComputedStyle(e).fontSize), box: box(e) })), text: c.innerText })) }
}"""


def lum(c):
    v = [int(c[i:i + 2], 16) / 255 for i in (1, 3, 5)]; v = [x / 12.92 if x <= .03928 else ((x + .055) / 1.055) ** 2.4 for x in v]
    return .2126 * v[0] + .7152 * v[1] + .0722 * v[2]


def contrast(a, b):
    a, b = sorted((lum(a), lum(b)), reverse=True); return (a + .05) / (b + .05)


def check(d):
    d = Path(d); bad, ok = [], []
    def t(cond, good, why):
        (ok if cond else bad).append(good if cond else why)
    s = Shot(d); m = {}; frames = {}
    for n in ("cover", "deck", "final"):
        pg = s.open(n + ".html")
        if n == "final":
            pg.evaluate("seek(T-.05)")
        m[n] = pg.evaluate(MEASURE); C = pg.evaluate("window.C")
        if n != "deck":
            T = pg.evaluate("window.T"); g = {}
            for at in (0, .5, 1, T - 1 / 30, T - 2.5):
                pg.evaluate(f"seek({at})"); g[at] = np.asarray(img(pg).resize((270, 338)), dtype=float)
            frames[n] = (T, g)
            if n == "final":
                pg.evaluate("seek(0)"); m["ask0"] = pg.evaluate("[...document.querySelectorAll('[data-price] .r')].every(r=>Math.abs(r.firstChild.getBoundingClientRect().top-r.getBoundingClientRect().top)<2)")
                pg.evaluate("seek(T-2.5)"); m["shown"] = pg.evaluate("'₩'+[...document.querySelectorAll('[data-price] .r')].map(r=>{const h=r.getBoundingClientRect().height,i=Math.round(-parseFloat(getComputedStyle(r.firstChild).marginTop)/r.offsetHeight);return r.children[i]?.textContent}).join('')")
        pg.close()
    s.close()
    t(not s.errors, "오류와 못 읽은 파일 0", f"오류: {s.errors[:4]}")
    price = str(C["price"]); won = f"{C['price']:,}"; man = C["price"] // 10000
    title = " ".join(C["title"])
    t(not re.search(r"(^|\s)(이|그|저|이런)\s*(앱|홈페이지|사이트|쇼핑몰|플랫폼|시스템|프로그램)", title), "첫 장 제목에 무엇인지 이름이 있다", f"첫 장 제목이 무엇인지 말하지 않는다: {title}")
    t(re.search("얼마|가격|비용", title), "첫 장이 가격을 묻는다", "첫 장 제목에 가격 질문이 없다")
    before = m["cover"]["text"] + m["deck"]["text"]
    t(won not in before and not re.search(rf"(?<!\d){man}\s*만\s*원", before), "마지막 장 전에 가격이 없다", "마지막 장 전에 가격이 나온다")
    t(m["ask0"], "마지막 장은 물음표로 시작한다", "마지막 장 0초에 물음표가 아니다")
    t(m["shown"] == "₩" + price, "마지막 2.5초는 진짜 가격으로 멈춰 있다", f"마지막 가격이 다르다: {m['shown']}")
    alltext = before + m["final"]["text"] + (d / "caption.txt").read_text(encoding="utf-8")
    left = re.findall(r"\((?:무|누|포함|따로|적어|의뢰|막힌|본문|숫자|비교|사장|한두|오늘)[^)]*\)?|주인공 그림 자리|#\(", alltext)
    t(not left, "안 바꾼 자리 0", f"틀의 빈 자리가 남았다: {left[:4]}")
    names = [x for x in C.get("hide", []) if x and (x.lower() in alltext.lower() or any(x.lower() in p.name.lower() for p in d.rglob("*")))]
    t(not names, "가려야 할 이름 0", f"가려야 할 이름이 있다: {len(names)}개")
    for n in ("cover", "deck", "final"):
        size = {"cover": 96, "deck": 84, "final": 84}[n]
        for i, c in enumerate(m[n]["cards"]):
            k = {"cover": "첫 장", "final": "마지막 장"}.get(n, f"{i + 2}번 장"); L, R = c["x"] + 40, c["x"] + 1040
            t(c["heads"] and all(h["size"] >= size for h in c["heads"]), f"{k} 제목 크기", f"{k} 제목이 {size}보다 작거나 없다")
            t(all(p["size"] >= 34 for p in c["paras"]), f"{k} 본문 크기", f"{k} 본문이 34보다 작다")
            t(all(L <= x["box"][0] and x["box"][2] <= R and x["box"][3] <= 1325 for x in c["heads"] + c["paras"]), f"{k} 글자가 안 잘린다", f"{k} 글자가 가장자리에 닿거나 넘는다: {[x['s'][:14] for x in c['heads'] + c['paras'] if not (L <= x['box'][0] and x['box'][2] <= R and x['box'][3] <= 1325)]}")
            t(all(len(x["s"].strip().split("\n")) <= 2 for x in c["heads"]), f"{k} 제목 두 줄 이하", f"{k} 제목이 세 줄이다")
            hit = [x["s"][:14] for x in c["heads"] + c["paras"] for q in m[n]["holders"] if x["box"][0] < q[2] - 2 and x["box"][2] > q[0] + 2 and x["box"][1] < q[3] - 2 and x["box"][3] > q[1] + 2]
            t(not hit, f"{k} 글자가 화면 그림과 안 겹친다", f"{k} 글자가 화면 그림과 겹친다: {hit[:3]}")
    blur = [f"{p['src']} {p['up']}배" for n in ("cover", "deck", "final") for p in m[n]["pics"] if p["up"] > 1.25]
    t(not blur, "늘려서 흐려진 그림 0", f"원본보다 크게 늘린 그림: {blur[:4]}")
    n = len(m["deck"]["cards"]); inner = m["deck"]["cards"][:-1]
    empty = [i + 2 for i, c in enumerate(inner) if not any(p["box"][0] < c["x"] + W and p["box"][2] > c["x"] and (min(p["box"][2], c["x"] + W) - max(p["box"][0], c["x"])) * (min(p["box"][3], H) - max(p["box"][1], 0)) > W * H * .12 for p in m["deck"]["pics"])]
    t(not empty, "가운데 장마다 실제 그림이 크게 있다", f"그림이 없거나 작은 장: {empty}")
    t(5 <= n <= 8, f"모두 {n + 2}장", f"장 수가 {n + 2}장이다(7~10장)")
    for c in C["colors"]:
        t(contrast(c, C["ink"]) >= 7 and contrast(c, C["soft"]) >= 4.5, f"{c} 위 글자가 잘 읽힌다", f"{c} 위 글자 대비가 약하다")
    diff = lambda a, b: float(np.abs(a - b).mean())
    T, g = frames["cover"]
    t(5 <= T <= 10, "첫 장 길이", f"첫 장이 {T}초다"); t(diff(g[0], g[T - 1 / 30]) < 1.6, "첫 장이 끊기지 않고 돈다", f"첫 장 끝과 처음이 다르다 {diff(g[0], g[T - 1 / 30]):.2f}")
    t(max(diff(g[0], g[.5]), diff(g[0], g[1])) > .6, "첫 1초에 움직인다", "첫 1초에 움직임이 거의 없다")
    cap = (d / "caption.txt").read_text(encoding="utf-8"); tags = re.findall(r"#\S+", cap)
    t(1 <= len(tags) <= 5, f"태그 {len(tags)}개", f"태그가 {len(tags)}개다(5개까지)"); t("프로필 링크" in cap and "http" not in cap, "링크는 프로필로", "본문 링크는 눌리지 않는다. 프로필 링크로 적는다")
    t(won not in cap and not re.search(rf"(?<!\d){man}\s*만\s*원", cap), "올릴 글에 가격이 먼저 안 나온다", "올릴 글에 가격이 있다. 마지막 장에서만 보여준다")
    src = "".join(p.read_text(encoding="utf-8", errors="ignore") for p in d.glob("*") if p.suffix in (".html", ".css", ".js") and p.name != "index.html")
    ext = [u for u in re.findall(r"https?://[^\s\"'<)]+", src) if "w3.org" not in u]; t(not ext, "바깥 주소 0", f"바깥 주소: {ext[:3]}")
    print(f"통과 {len(ok)} / {len(ok) + len(bad)}"); [print("  떨어짐:", b) for b in bad]
    (d / "out").mkdir(exist_ok=True); (d / "out/check.json").write_text(json.dumps({"pass": ok, "fail": bad}, ensure_ascii=False, indent=1), encoding="utf-8")
    return not bad


def film(d, fps=30):
    d = Path(d); o = d / "out"; o.mkdir(exist_ok=True); s = Shot(d); last = len(list(o.glob("[0-9][0-9].jpg")))
    if not last:
        raise SystemExit("still 을 먼저 돌린다")
    for name, num in (("cover", 1), ("final", last)):
        pg = s.open(name + ".html"); T = pg.evaluate("window.T"); f = o / f"{num:02d}.mp4"
        p = subprocess.Popen([ffmpeg(), "-y", "-loglevel", "error", "-f", "image2pipe", "-framerate", str(fps), "-c:v", "mjpeg", "-i", "-", "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p", "-c:v", "libx264", "-preset", "medium", "-crf", "15", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-movflags", "+faststart", str(f)], stdin=subprocess.PIPE)
        for i in range(round(T * fps)):
            pg.evaluate(f"seek({i / fps})"); p.stdin.write(pg.screenshot(type="jpeg", quality=96))
        p.stdin.close()
        if p.wait():
            raise SystemExit("ffmpeg 실패")
        pg.close(); print(f.name, f"{T}초", f"{f.stat().st_size / 1e6:.1f}MB")
    s.close()


def page(d):
    d = Path(d); o = d / "out"; n = len(list(o.glob("[0-9][0-9].jpg"))); cap = (d / "caption.txt").read_text(encoding="utf-8").strip(); up = d / "upload"
    shutil.rmtree(up, ignore_errors=True); up.mkdir()
    for i in range(1, n + 1):
        f = o / f"{i:02d}.mp4"; f = f if f.exists() else o / f"{i:02d}.jpg"; shutil.copy(f, up)
    for i in (1, n):
        shutil.copy(o / f"{i:02d}.jpg", up / f"{i:02d}-poster.jpg")
    (up / "caption.txt").write_text(cap + "\n", encoding="utf-8")
    m = lambda i, b=True: f'<video src="upload/{i:02d}.mp4" poster="upload/{i:02d}-poster.jpg" muted loop playsinline preload="metadata"></video>' if b and i in (1, n) else f'<img src="upload/{i:02d}{"-poster" if i in (1, n) else ""}.jpg" alt="">'
    h = (HERE / "view.html").read_text(encoding="utf-8").replace("{{N}}", str(n)).replace("{{SLIDES}}", "".join(m(i) for i in range(1, n + 1))).replace("{{GRID}}", "".join(m(i, False) for i in range(1, n + 1))).replace("{{CAPTION}}", cap.replace("<", "&lt;"))
    (d / "index.html").write_text(h, encoding="utf-8"); print("index.html, upload/", n, "장")


if __name__ == "__main__":
    if len(sys.argv) < 3:
        raise SystemExit("python insta.py new|cover|still|check|film|page (작업폴더)")
    c, d = sys.argv[1:3]
    r = cover(d, sys.argv[3:]) if c == "cover" else {"new": new, "still": still, "check": check, "film": film, "page": page}[c](d)
    sys.exit(1 if r is False else 0)
