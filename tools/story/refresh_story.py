import argparse
import pathlib
import re
import shutil
import sys
import urllib.request

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from build_story import PAGE  # noqa: E402


def read(src):
    if src.startswith("http"):
        with urllib.request.urlopen(src) as r:
            return r.read().decode("utf-8")
    return pathlib.Path(src).read_text(encoding="utf-8")


def refresh(src, out_dir):
    old = read(src)
    data = re.search(r'<script type="application/json" id="deck-data">(.*?)</script>', old, re.S)
    title = re.search(r"<title>(.*?)</title>", old, re.S)
    if not data or not title:
        raise SystemExit("이야기판 페이지가 아님(deck-data·title 없음): " + src)
    css = (HERE / "story.css").read_text(encoding="utf-8")
    js = (HERE / "story.js").read_text(encoding="utf-8")
    out = pathlib.Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    page = PAGE.format(title=title.group(1), css=css, js=js, data=data.group(1))
    (out / "index.html").write_text(page, encoding="utf-8")
    src_img = pathlib.Path(src).parent / "img" if not src.startswith("http") else None
    if src_img and src_img.is_dir() and src_img.resolve() != (out / "img").resolve():
        shutil.copytree(src_img, out / "img", dirs_exist_ok=True)
    return out / "index.html"


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="예전에 만든 판(index.html)의 원고는 그대로 두고 화면 코드(story.css·story.js)만 지금 것으로 바꿔 다시 만든다. 봉인 판도 열쇠 없이 된다.")
    ap.add_argument("src", help="예전 판 index.html 경로 또는 주소")
    ap.add_argument("out", help="새로 쓸 출력 폴더")
    a = ap.parse_args()
    print("refreshed ->", refresh(a.src, a.out))
