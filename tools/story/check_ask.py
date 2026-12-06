import asyncio
import functools
import http.server
import json
import pathlib
import re
import shutil
import socket
import sys
import tempfile
import threading

from playwright.async_api import async_playwright

ARGS = ["--use-angle=d3d11", "--enable-gpu", "--ignore-gpu-blocklist"]

FAKE = """
(() => {
  const st = window.setTimeout.bind(window), ct = window.clearTimeout.bind(window);
  const log = [];
  window.__ttsLog = log;
  const tts = {
    speaking: false, pending: false, paused: false, q: [], cur: null,
    getVoices() { return []; },
    speak(u) { this.q.push(u); this.pending = true; this.run(); },
    run() {
      if (this.cur || !this.q.length) { this.pending = this.q.length > 0; return; }
      const u = this.cur = this.q.shift();
      this.pending = this.q.length > 0;
      this.speaking = true;
      log.push({ at: location.hash, text: u.text, t: Math.round(performance.now()) });
      st(() => { if (this.cur === u && u.onstart) u.onstart({}); }, 1);
      u.__t = st(() => { if (this.cur !== u) return; this.cur = null; this.speaking = false; if (u.onend) u.onend({}); this.run(); }, 260 + u.text.length * 9);
    },
    cancel() {
      const u = this.cur, rest = this.q;
      if (u) { ct(u.__t); log.push({ cut: u.text, t: Math.round(performance.now()) }); }
      this.q = []; this.cur = null; this.speaking = false; this.pending = false;
      [u].concat(rest).forEach(x => { if (x && x.onerror) st(() => x.onerror({ error: x === u ? 'interrupted' : 'canceled' }), 0); });
    },
    pause() { this.paused = true; }, resume() { this.paused = false; },
    addEventListener() {}, removeEventListener() {}
  };
  Object.defineProperty(window, 'speechSynthesis', { configurable: true, get: () => tts });

  const PLANS = {
    normal: [[250, 'r', [['수수료는', false]]], [550, 'r', [['수수료는 왜 10퍼센트인지', false]]], [850, 'r', [['수수료는 왜 10퍼센트인지 궁금해요', true]]], [950, 'end']],
    second: [[250, 'r', [['정산은 언제', false]]], [600, 'r', [['정산은 언제 받아요', true]]], [700, 'end']],
    dup: [[250, 'r', [['배송비는', true]]], [500, 'r', [['배송비는', true], ['배송비는 누가 내요', true]]], [650, 'end']],
    noend: [[250, 'r', [['환불은 누가', false]]], [500, 'r', [['환불은 누가 정해요', false]]]],
    nospeech: [[400, 'e', 'no-speech'], [420, 'end']],
    denied: [[120, 'e', 'not-allowed'], [140, 'end']],
    slow: [[5000, 'r', [['느린 말', false]]]]
  };
  window.__sr = { plan: 'normal', log: [] };
  function results(list) {
    const rs = list.map(([t, f]) => { const r = [{ transcript: t, confidence: f ? 0.9 : 0 }]; r.isFinal = f; r.item = i => r[i]; return r; });
    rs.item = i => rs[i];
    return rs;
  }
  class FakeSR {
    constructor() { this.lang = ''; this.continuous = true; this.interimResults = false; this.timers = []; this.last = null; this.ended = false; }
    fire(type, ev) { ev = ev || {}; ev.type = type; const h = this['on' + type]; if (h) h.call(this, ev); }
    start() {
      window.__sr.log.push({ k: 'start', lang: this.lang, continuous: this.continuous, interim: this.interimResults, plan: window.__sr.plan });
      st(() => this.fire('start'), 30);
      (PLANS[window.__sr.plan] || []).forEach(s => this.timers.push(st(() => {
        if (this.ended) return;
        if (s[1] === 'r') { this.last = s[2]; this.fire('result', { results: results(s[2]), resultIndex: 0 }); }
        else if (s[1] === 'e') this.fire('error', { error: s[2] });
        else this.end();
      }, s[0])));
    }
    end() { if (this.ended) return; this.ended = true; this.timers.forEach(ct); window.__sr.log.push({ k: 'end' }); this.fire('end'); }
    stop() {
      window.__sr.log.push({ k: 'stop' });
      if (this.ended) return;
      st(() => { if (this.last) this.fire('result', { results: results(this.last.map(([t]) => [t, true])), resultIndex: 0 }); this.end(); }, 80);
    }
    abort() { window.__sr.log.push({ k: 'abort' }); if (this.ended) return; st(() => { this.fire('error', { error: 'aborted' }); this.end(); }, 20); }
    addEventListener() {} removeEventListener() {}
  }
  const none = false;
  Object.defineProperty(window, 'SpeechRecognition', { configurable: true, writable: true, value: none ? undefined : FakeSR });
  Object.defineProperty(window, 'webkitSpeechRecognition', { configurable: true, writable: true, value: none ? undefined : FakeSR });
})();
"""

LAYOUT = """
() => {
  const r = el => { if (!el) return null; const b = el.getBoundingClientRect(); return { l: Math.round(b.left), t: Math.round(b.top), r: Math.round(b.right), b: Math.round(b.bottom), w: Math.round(b.width), h: Math.round(b.height) }; };
  const app = document.getElementById('app'), nav = document.querySelector('.nav'), fab = document.getElementById('micfab'), panel = document.getElementById('micpanel');
  const vis = el => el && getComputedStyle(el).display !== 'none' && !el.hidden;
  return { app: r(app), nav: r(nav), fab: vis(fab) ? r(fab) : null, panel: vis(panel) ? r(panel) : null, docWide: document.documentElement.scrollWidth > innerWidth,
           panelOverflow: vis(panel) ? [...panel.querySelectorAll('*')].filter(e => e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).overflow === 'visible').length : 0 };
}
"""


POCKET = """
() => {
  const r = el => { const b = el.getBoundingClientRect(); return [Math.round(b.top), Math.round(b.bottom)]; };
  const q = document.querySelector('.pk-q'), mic = document.querySelector('.pk-mic'), open = document.querySelector('.pocket .pk-open:not(.pk-mic)');
  const vis = !!q && !q.hidden;
  const hit = (a, b) => a[0] < b[1] && b[0] < a[1];
  return { panelHidden: document.getElementById('micpanel').hidden, slot: vis, head: vis ? q.querySelector('b').textContent : '', buttons: vis ? q.querySelectorAll('button').length : -1,
           overlap: vis && [mic, open, document.querySelector('.pk-state'), document.querySelector('.pk-where')].some(e => hit(r(q), r(e))), inView: vis && r(q)[0] >= 0 && r(open)[1] <= innerHeight, rects: vis ? [r(q), r(mic), r(open)] : null };
}
"""

BUTTONS = "[...document.querySelectorAll('.pocket .pk-open')].map(b => { const r = b.getBoundingClientRect(); return [Math.round(r.left), Math.round(r.top), Math.round(r.width), Math.round(r.height)]; })"


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def stage(src, root, origin):
    src = pathlib.Path(src)
    page = src / "index.html" if src.is_dir() else src
    html = page.read_text(encoding="utf-8")
    m = re.search(r'<script type="application/json" id="deck-data">(.*?)</script>', html, re.S)
    if not m:
        raise SystemExit("이야기판 페이지가 아님: " + str(page))
    deck = json.loads(m.group(1).replace("<\\/", "</"))
    if not deck.get("board"):
        raise SystemExit("질문 기능이 없는 판(--board 없이 만든 판)이라 말로 질문 점검을 할 수 없음")
    if deck.get("sealed"):
        raise SystemExit("봉인 판은 열쇠가 있어야 점검할 수 있음 — 같은 화면 코드로 만든 다른 판으로 점검")
    data = m.group(1)
    data = re.sub(r'("board":\s*\{[^{}]*"api":\s*")[^"]*(")', lambda x: x.group(1) + origin + "/api" + x.group(2), data)
    out = root / "board"
    out.mkdir(parents=True, exist_ok=True)
    (out / "index.html").write_text(html[:m.start(1)] + data + html[m.end(1):], encoding="utf-8")
    if (page.parent / "img").is_dir():
        shutil.copytree(page.parent / "img", out / "img", dirs_exist_ok=True)
    cards = []
    for ch in deck["chapters"]:
        for k, c in enumerate(ch["cards"]):
            cards.append(c.get("id"))
    return deck, cards


class Mock:
    def __init__(self):
        self.questions, self.posts, self.deletes, self.next = [], [], [], 1

    def board(self):
        return {"me": {"id": 4, "name": "점검"}, "questions": self.questions, "handoff": None, "issue": {"id": 1, "url": "https://example.invalid/issues/1"}}

    async def handle(self, route, request):
        path = request.url.split("/api", 1)[1].split("?")[0]
        method = request.method
        if method == "POST" and path.endswith("/questions"):
            d = json.loads(request.post_data or "{}")
            self.posts.append(d)
            self.questions.append({"id": self.next, "card_ref": d["card_ref"], "card_label": d.get("card_label"), "card_title": d.get("card_title"),
                                   "body": d["body"].strip(), "status": "draft", "mine": True, "asked_by": {"id": 4, "name": "점검"}})
            self.next += 1
        elif method == "DELETE" and "/questions/" in path:
            qid = int(path.rsplit("/", 1)[1])
            self.deletes.append(qid)
            self.questions = [q for q in self.questions if q["id"] != qid]
        elif method not in ("GET", "POST"):
            await route.fulfill(status=405, body="")
            return
        await route.fulfill(status=200, content_type="application/json", body=json.dumps({"success": True, "data": self.board()}, ensure_ascii=False))


async def spoken_now(page):
    return await page.evaluate("speechSynthesis.cur ? speechSynthesis.cur.text : null")


async def log_len(page):
    return await page.evaluate("window.__ttsLog.length")


async def wait_for(page, js, ms=8000):
    for _ in range(ms // 100):
        if await page.evaluate(js):
            return True
        await page.wait_for_timeout(100)
    return False


async def open_listening(ctx, url, at):
    page = await ctx.new_page()
    errors = []
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    await page.goto(url + "#p=" + str(at))
    await page.wait_for_selector(".card")
    await page.wait_for_timeout(300)
    await page.click("#listen")
    return page, errors


async def mid_sentence(page, min_spoken=2):
    base = await log_len(page)
    await wait_for(page, f"window.__ttsLog.filter(e => e.text).length >= {base + min_spoken} && !!speechSynthesis.cur", 12000)
    return await spoken_now(page)


def after(log, start):
    return [e.get("text") for e in log[start:] if e.get("text")]


def cut_after(log, start):
    return next((e["cut"] for e in log[start:] if e.get("cut")), None)


def resumed_after(log, start):
    k = next((i for i in range(start, len(log)) if log[i].get("cut")), None)
    return [e.get("text") for e in log[k + 1:] if e.get("text")] if k is not None else []


async def ask(page, plan, mock, wait_post=True):
    n0 = len(mock.posts)
    await page.evaluate(f"window.__sr.plan = '{plan}'")
    await page.click("#micfab")
    if wait_post:
        for _ in range(80):
            if len(mock.posts) > n0:
                break
            await page.wait_for_timeout(100)
    return mock.posts[n0] if len(mock.posts) > n0 else None


async def main():
    src, out_json = sys.argv[1], pathlib.Path(sys.argv[2])
    w, h = [int(v) for v in (sys.argv[3] if len(sys.argv) > 3 else "416x525").split("x")]
    sizes = [tuple(int(v) for v in s.split("x")) for s in (sys.argv[4] if len(sys.argv) > 4 else f"{w}x{h}").split(",")]
    shots = out_json.with_name(out_json.stem + "_shots")
    shots.mkdir(parents=True, exist_ok=True)
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="storyask-"))
    port = free_port()
    origin = f"http://127.0.0.1:{port}"
    deck, ids = stage(src, tmp, origin)
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", port), functools.partial(Quiet, directory=str(tmp)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = origin + "/board/index.html"
    R = {"cards": len(ids), "checks": {}, "errors": []}

    def ok(name, cond, info=None):
        R["checks"][name] = {"ok": bool(cond), "info": info}

    async with async_playwright() as p:
        browser = await p.chromium.launch(channel="chrome", headless=True, args=ARGS)

        mock = Mock()
        ctx = await browser.new_context(viewport={"width": w, "height": h}, device_scale_factor=2, has_touch=w < 700)
        await ctx.add_init_script(FAKE)
        await ctx.add_cookies([{"name": "token", "value": "check", "url": origin}])
        await ctx.route(origin + "/api/**", mock.handle)

        page, errors = await open_listening(ctx, url, 3)
        await page.wait_for_timeout(200)
        await page.screenshot(path=str(shots / "1_listening_fab.png"))
        await wait_for(page, "window.__ttsLog.some(e => e.text) && !!speechSynthesis.cur && location.hash === '#p=3'", 8000)
        ref_now = await page.evaluate("(() => { const m = /p=(\\d+)/.exec(location.hash); return +m[1]; })()")
        mark = await log_len(page)
        post = await ask(page, "normal", mock)
        await page.wait_for_timeout(150)
        await page.screenshot(path=str(shots / "2_saved_panel.png"))
        sr0 = await page.evaluate("window.__sr.log[0]")
        state = await page.evaluate("document.getElementById('micpanel').className")
        badge = await page.evaluate("(document.querySelector('#micfab .dot')||{}).textContent || ''")
        await page.wait_for_timeout(2500)
        log = await page.evaluate("window.__ttsLog")
        resumed = resumed_after(log, mark)
        said = cut_after(log, mark)
        ok("1 말한 질문이 지금 장에 그대로 남음", post and post["body"] == "수수료는 왜 10퍼센트인지 궁금해요" and post["card_ref"] == ids[ref_now - 1], {"post": post, "page": ref_now, "expect_ref": ids[ref_now - 1]})
        ok("1 받아쓰기 설정 ko-KR·한 번 말하기·중간 글자", sr0 and sr0["lang"] == "ko-KR" and sr0["continuous"] is False and sr0["interim"] is True, sr0)
        ok("1 남긴 뒤 '질문 남겼어요' → 끊긴 문장부터 다시", resumed[:2] == ["질문 남겼어요.", said], {"said": said, "resumed": resumed[:3]})
        ok("1 단추에 모아 둔 질문 수", badge == "1" and "is-saved" in state, {"badge": badge, "panel": state})

        mark = await log_len(page)
        await wait_for(page, "!!speechSynthesis.cur", 3000)
        if await page.evaluate("!!document.querySelector('#micpanel:not([hidden]) [data-mp=undo]')"):
            await page.click("#micpanel [data-mp=undo]")
        await page.wait_for_timeout(400)
        badge2 = await page.evaluate("(document.querySelector('#micfab .dot')||{}).textContent || ''")
        ok("2 방금 남긴 질문 지우기", mock.deletes == [1] and badge2 == "", {"deletes": mock.deletes, "badge": badge2})
        await page.wait_for_timeout(1700)

        hash0 = await page.evaluate("location.hash")
        await wait_for(page, f"location.hash !== '{hash0}'", 15000)
        turned_to = await page.evaluate("+/p=(\\d+)/.exec(location.hash)[1]")
        await page.wait_for_timeout(300)
        n0 = len(mock.posts)
        await page.evaluate("window.__sr.plan = 'second'")
        await page.click("#micfab")
        await page.wait_for_timeout(150)
        where = await page.evaluate("(document.querySelector('#micpanel .mp-where') || {}).textContent || ''")
        for _ in range(80):
            if len(mock.posts) > n0:
                break
            await page.wait_for_timeout(100)
        post = mock.posts[n0] if len(mock.posts) > n0 else None
        ok("3 장이 막 넘어간 직후(4초 안)에 누르면 방금 들은 앞 장에 남김·'방금 다 들은' 표시", post and post["card_ref"] == ids[turned_to - 2] and "방금 다 들은" in where, {"turned_to": turned_to, "post_ref": post and post["card_ref"], "expect": ids[turned_to - 2], "where": where})
        await page.wait_for_timeout(1500)

        shown = await page.evaluate("[document.getElementById('micpanel').className, document.getElementById('micpanel').hidden]")
        starts = await page.evaluate("window.__sr.log.filter(e => e.k === 'start').length")
        t0 = await page.evaluate("performance.now()")
        post = await ask(page, "dup", mock)
        quick = await page.evaluate(f"window.__sr.log.filter(e => e.k === 'start').length > {starts}")
        ok("4 '남겼어요' 창이 떠 있어도 단추 한 번에 다음 질문 시작", "is-saved" in shown[0] and not shown[1] and quick, {"panel_before": shown})
        ok("4 안드로이드식 겹친 결과도 한 문장으로", post and post["body"] == "배송비는 누가 내요", post)
        await page.wait_for_timeout(1200)

        await mid_sentence(page, 1)
        n0 = len(mock.posts)
        await page.evaluate("window.__sr.plan = 'noend'")
        await page.click("#micfab")
        await page.wait_for_timeout(700)
        await page.screenshot(path=str(shots / "3_listening_panel.png"))
        rec = await page.evaluate("[document.getElementById('micfab').className, document.getElementById('micfab').getAttribute('aria-label')]")
        await page.click("#micfab")
        for _ in range(40):
            if len(mock.posts) > n0:
                break
            await page.wait_for_timeout(100)
        after_rec = await page.evaluate("document.getElementById('micfab').className")
        ok("5 저절로 안 끝나는 브라우저: 빨간 단추(다 말했어요)로 끝내고 남김", "rec" in rec[0] and "다 말했어요" in rec[1] and "rec" not in after_rec and len(mock.posts) > n0 and mock.posts[-1]["body"] == "환불은 누가 정해요", {"rec": rec, "after": after_rec, "post": mock.posts[-1] if len(mock.posts) > n0 else None})
        await page.wait_for_timeout(1500)

        await mid_sentence(page, 1)
        n0 = len(mock.posts)
        await page.evaluate("window.__sr.plan = 'noend'")
        await page.click("#micfab")
        for _ in range(60):
            if len(mock.posts) > n0:
                break
            await page.wait_for_timeout(100)
        stops = await page.evaluate("window.__sr.log.filter(e => e.k === 'stop').length")
        ok("6 말이 멈추고 2.6초 지나면 저절로 끝내고 남김", len(mock.posts) > n0 and stops >= 2, {"posts": len(mock.posts) - n0, "stops": stops})
        await page.wait_for_timeout(1500)

        await mid_sentence(page, 1)
        mark = await log_len(page)
        n0 = len(mock.posts)
        await ask(page, "nospeech", mock, wait_post=False)
        await page.wait_for_timeout(900)
        fail = await page.evaluate("[document.getElementById('micpanel').className, document.querySelector('#micpanel .mp-top b').textContent, (document.querySelector('#micpanel .mp-main')||{}).textContent]")
        await page.screenshot(path=str(shots / "4_fail_panel.png"))
        await page.wait_for_timeout(1500)
        log = await page.evaluate("window.__ttsLog")
        resumed, said = resumed_after(log, mark), cut_after(log, mark)
        ok("7못 들었을 때: 안 남기고 '못 알아들었어요' 말한 뒤 이어 읽기", len(mock.posts) == n0 and fail[1] == "못 알아들었어요" and resumed[:2] == ["못 알아들었어요.", said], {"panel": fail, "resumed": resumed[:3]})
        if await page.evaluate("!document.getElementById('micpanel').hidden"):
            await page.click("#micpanel [data-mp=close]")

        await mid_sentence(page, 1)
        mark = await log_len(page)
        n0 = len(mock.posts)
        await ask(page, "slow", mock, wait_post=False)
        await page.wait_for_timeout(400)
        quiet = len(resumed_after(await page.evaluate("window.__ttsLog"), mark))
        await page.click("#micpanel [data-mp=cancel]")
        await page.wait_for_timeout(1500)
        log = await page.evaluate("window.__ttsLog")
        resumed, said = resumed_after(log, mark), cut_after(log, mark)
        hidden = await page.evaluate("document.getElementById('micpanel').hidden")
        ok("8 듣는 동안 읽기 멈춤, 취소하면 안 남기고 끊긴 문장부터", quiet == 0 and len(mock.posts) == n0 and hidden and resumed[:1] == [said], {"quiet": quiet, "resumed": resumed[:2]})

        await mid_sentence(page, 1)
        mark = await log_len(page)
        n0 = len(mock.posts)
        await ask(page, "denied", mock, wait_post=False)
        await page.wait_for_timeout(500)
        fail = await page.evaluate("[document.querySelector('#micpanel .mp-top b').textContent, (document.querySelector('#micpanel .mp-main')||{}).textContent]")
        await page.click("#micpanel [data-mp=type]")
        await page.wait_for_timeout(300)
        sheet = await page.evaluate("[!document.getElementById('qsheet').hidden, (document.querySelector('#qsheet .qs-note.warn')||{}).textContent || '', document.activeElement && document.activeElement.id]")
        mark2 = await log_len(page)
        await page.wait_for_timeout(1200)
        quiet = len(after(await page.evaluate("window.__ttsLog"), mark2))
        await page.fill("#qtext", "글로 남기는 질문")
        await page.click("#qsave")
        await page.wait_for_timeout(1500)
        resumed = after(await page.evaluate("window.__ttsLog"), mark2)
        ok("9 마이크 막힘: '글로 남기기' → 글 칸 열림·그동안 안 읽음 → 남기면 이어 읽기",
           fail[0] == "마이크를 쓸 수 없어요" and fail[1] == "글로 남기기" and sheet[0] and "마이크" in sheet[1] and sheet[2] == "qtext" and quiet == 0
           and len(mock.posts) == n0 + 1 and mock.posts[-1]["body"] == "글로 남기는 질문" and len(resumed) > 0,
           {"fail": fail, "sheet": sheet, "quiet": quiet, "resumed": resumed[:2]})

        n0 = len(mock.posts)
        await mid_sentence(page, 1)
        await ask(page, "slow", mock, wait_post=False)
        await page.wait_for_timeout(300)
        await page.click("#listen")
        await page.wait_for_timeout(600)
        st = await page.evaluate("[document.getElementById('app').classList.contains('is-listening'), document.getElementById('micpanel').hidden, window.__sr.log.slice(-2).map(e => e.k)]")
        ok("10 듣는 중 '그만' → 받아쓰기도 끝, 안 남김", (not st[0]) and st[1] and len(mock.posts) == n0 and "abort" in st[2], st)
        R["errors"] += errors
        await page.close()

        drafts = len(mock.questions)
        page, errors = await open_listening(ctx, url, len(ids))
        await wait_for(page, "!document.getElementById('app').classList.contains('is-listening')", 30000)
        log = after(await page.evaluate("window.__ttsLog"), 0)
        ok("11 끝 장에서 모아 둔 질문 수를 알려 줌", any(f"모아 둔 질문이 {drafts}개 있어요." == t for t in log), {"drafts": drafts, "last": log[-3:]})
        R["errors"] += errors
        await page.close()

        if w < 700:
            page, errors = await open_listening(ctx, url, 4)
            await page.wait_for_timeout(600)
            await page.evaluate("window.__sr.plan = 'slow'")
            await page.click("#micfab")
            await page.wait_for_timeout(200)
            await page.evaluate("document.getElementById('pocketbtn').click()")
            await page.wait_for_timeout(200)
            moved = await page.evaluate("[document.getElementById('micpanel').hidden, !document.querySelector('.pk-q').hidden, (document.querySelector('.pk-q b') || {}).textContent || '']")
            await page.keyboard.press("Escape")
            await page.wait_for_timeout(300)
            still0 = await page.evaluate(BUTTONS)
            await page.screenshot(path=str(shots / "5_pocket.png"))
            n0 = len(mock.posts)
            await page.evaluate("window.__sr.plan = 'normal'")
            box = await page.locator(".pk-mic").bounding_box()
            await page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
            base = await page.evaluate("window.__sr.log.length")
            await page.mouse.down()
            await page.wait_for_timeout(300)
            await page.mouse.up()
            await page.wait_for_timeout(300)
            short = await page.evaluate(f"window.__sr.log.length - {base}")
            await page.mouse.down()
            await page.wait_for_timeout(400)
            early = await page.evaluate(f"window.__sr.log.length - {base}")
            await page.wait_for_timeout(700)
            armed = await page.evaluate(f"[document.querySelector('.pk-mic').classList.contains('armed'), getComputedStyle(document.querySelector('.pk-mic .pk-r')).display !== 'none', window.__sr.log.length - {base}]")
            await page.mouse.up()
            for _ in range(40):
                if len(mock.posts) > n0:
                    break
                await page.wait_for_timeout(100)
            await page.wait_for_timeout(150)
            await page.screenshot(path=str(shots / "6_pocket_saved.png"))
            pk = await page.evaluate("!document.querySelector('.pocket').hidden")
            slot = await page.evaluate(POCKET)
            still1 = await page.evaluate(BUTTONS)
            ubox = await page.locator(".pocket .pk-open:not(.pk-mic)").bounding_box()
            await page.mouse.move(ubox["x"] + ubox["width"] / 2, ubox["y"] + ubox["height"] / 2)
            await page.mouse.down()
            await page.wait_for_timeout(300)
            await page.mouse.up()
            await page.wait_for_timeout(200)
            still_locked = await page.evaluate("!document.querySelector('.pocket').hidden")
            await page.mouse.down()
            await page.wait_for_timeout(1100)
            unlocked = await page.evaluate("[document.querySelector('.pocket').hidden, document.querySelector('.pk-q').hidden]")
            await page.mouse.up()
            ok("12 잠금 화면: 짧게는 안 되고, 0.9초 누르면 '손을 떼면 말하기 시작' → 떼야 시작·남긴 뒤에도 잠금 유지",
               short == 0 and early == 0 and armed[0] and armed[1] and armed[2] == 0 and len(mock.posts) > n0 and pk,
               {"short_press_starts": short, "early_starts": early, "armed": armed, "pocket": pk})
            ok("12 잠금 화면: 상태는 잠금 화면 안에(단추 없음·안 겹침·단추 안 움직임)·잠그면 떠 있던 창도 안으로",
               moved[0] and moved[1] and moved[2] == "말씀하세요" and slot["panelHidden"] and slot["slot"] and slot["head"] == "질문 남겼어요" and slot["buttons"] == 0 and not slot["overlap"] and slot["inView"] and still0 == still1,
               {"moved": moved, "slot": slot, "buttons_before": still0, "buttons_after": still1})
            ok("12 잠금 풀기: 짧게 누르면 그대로, 0.9초 누르면 풀림", still_locked and unlocked[0] and unlocked[1], {"short_still_locked": still_locked, "unlocked_and_slot_hidden": unlocked})
            R["errors"] += errors
            await page.close()
        await ctx.close()

        gmock = Mock()
        gctx = await browser.new_context(viewport={"width": w, "height": h}, device_scale_factor=1, has_touch=w < 700)
        await gctx.add_init_script(FAKE)
        await gctx.route(origin + "/api/**", gmock.handle)
        page, errors = await open_listening(gctx, url, 3)
        await mid_sentence(page, 1)
        await ask(page, "normal", gmock, wait_post=False)
        await page.wait_for_timeout(1400)
        g = await page.evaluate("[document.getElementById('micpanel').className, document.querySelector('#micpanel .mp-top b').textContent, Object.keys(localStorage).filter(k => k.indexOf('storyq:') === 0).map(k => JSON.parse(localStorage.getItem(k)).length)]")
        ok("13 로그인 안 한 브라우저: 이 기기에 모아 둠", len(gmock.posts) == 0 and g[1] == "이 기기에 모아 뒀어요" and g[2] == [1], g)
        R["errors"] += errors
        await page.close()
        await gctx.close()

        nctx = await browser.new_context(viewport={"width": w, "height": h}, device_scale_factor=1, has_touch=w < 700)
        await nctx.add_init_script(FAKE.replace("const none = false;", "const none = true;"))
        await nctx.add_cookies([{"name": "token", "value": "check", "url": origin}])
        nmock = Mock()
        await nctx.route(origin + "/api/**", nmock.handle)
        page, errors = await open_listening(nctx, url, 3)
        await mid_sentence(page, 1)
        mark0 = await log_len(page)
        has = await page.evaluate("[!!document.getElementById('micfab') && getComputedStyle(document.getElementById('micfab')).display !== 'none', typeof window.webkitSpeechRecognition]")
        await page.click("#micfab")
        await page.wait_for_timeout(300)
        sheet = await page.evaluate("[!document.getElementById('qsheet').hidden, (document.querySelector('#qsheet .qs-note.warn')||{}).textContent || '']")
        await page.screenshot(path=str(shots / "7_no_recognition_sheet.png"))
        mark = await log_len(page)
        await page.wait_for_timeout(1000)
        quiet = len(after(await page.evaluate("window.__ttsLog"), mark))
        await page.click("#qsheet [data-close]")
        await page.wait_for_timeout(1300)
        log = await page.evaluate("window.__ttsLog")
        resumed, said = after(log, mark), cut_after(log, mark0)
        ok("14 받아쓰기 없는 브라우저: 단추는 있고 누르면 글 칸 + 키보드 마이크 안내, 닫으면 이어 읽기", has[0] and has[1] == "undefined" and sheet[0] and "키보드의 마이크" in sheet[1] and quiet == 0 and resumed[:1] == [said], {"has": has, "sheet": sheet, "quiet": quiet, "resumed": resumed[:2]})
        R["errors"] += errors
        await page.close()
        await nctx.close()

        lay = {}
        for (sw, sh) in sizes:
            lctx = await browser.new_context(viewport={"width": sw, "height": sh}, device_scale_factor=1, has_touch=sw < 700)
            await lctx.add_init_script(FAKE)
            await lctx.add_cookies([{"name": "token", "value": "check", "url": origin}])
            await lctx.route(origin + "/api/**", Mock().handle)
            page, errors = await open_listening(lctx, url, 3)
            await page.wait_for_timeout(400)
            a = await page.evaluate(LAYOUT)
            await page.screenshot(path=str(shots / f"8_fab_{sw}x{sh}.png"))
            await page.evaluate("window.__sr.plan = 'noend'")
            await page.click("#micfab")
            await page.wait_for_timeout(700)
            b = await page.evaluate(LAYOUT)
            await page.screenshot(path=str(shots / f"9_panel_{sw}x{sh}.png"))
            fab, nav, app, panel = a["fab"], a["nav"], a["app"], b["panel"]
            good = bool(fab and panel and b["fab"] and fab["b"] <= nav["t"] - 4 and fab["r"] <= app["r"] - 8 and fab["l"] >= app["l"] and panel["l"] >= app["l"] and panel["r"] <= app["r"] and panel["b"] <= b["fab"]["t"] - 4 and panel["t"] >= app["t"] + 40 and not a["docWide"] and not b["docWide"] and b["panelOverflow"] == 0)
            lay[f"{sw}x{sh}"] = {"ok": good, "fab": fab, "nav": nav, "panel": panel, "fab_rec": b["fab"], "cls": await page.evaluate("[document.getElementById('app').className, document.getElementById('micfab').className, document.getElementById('micpanel').className]")}
            R["errors"] += errors
            await lctx.close()
        ok("15 크기별 자리: 단추는 아래 단추 줄 위·판 안, 받아쓰기 창도 판 안", all(v["ok"] for v in lay.values()), lay)

        await browser.close()
    srv.shutdown()
    shutil.rmtree(tmp, ignore_errors=True)
    bad = [k for k, v in R["checks"].items() if not v["ok"]]
    R["failed"] = bad
    out_json.write_text(json.dumps(R, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"cards {R['cards']} checks {len(R['checks'])} failed {len(bad)} errors {R['errors'][:3]} -> {out_json} (그림 {shots})")
    for k in bad:
        print("  ✗", k, json.dumps(R["checks"][k]["info"], ensure_ascii=False)[:400])


if __name__ == "__main__":
    asyncio.run(main())
