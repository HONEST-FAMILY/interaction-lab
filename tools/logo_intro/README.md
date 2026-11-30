# 로고 아트 인트로 도구 (포트폴리오 유튜브 영상 · 인스타 릴스 맨 앞)

대시보드 라이브러리 **'SNS 게시 - 포트폴리오'** 의 '로고 아트 인트로' 노트가 쓰는 도구다.
고객 로고를 부품으로 나눠, 그 로고의 구조에서 나온 움직임 하나로 10~12초를 보여 주고 완성된 로고로 멈춘다(소리 포함).
움직임 규칙은 Studio Dumbar 의 로고 모션을 재서 정리한 `GRAMMAR.md` 를 따른다.
처음 만든 곳: 대시보드 이슈 #2305 (맥적). 본보기 = `examples/maekjeok/` (장면표 `BEATS.md`).

- 헤드리스 크롬을 띄우는 명령(`verify`, `render.py`)은 전부 공용 줄로: `python C:/project/interaction-lab/tools/web/one.py <명령…>`
  (설치된 크롬 `channel="chrome"` + `--use-angle=d3d11 --enable-gpu --ignore-gpu-blocklist`, 도구 안에 들어 있다)
- 한글이 섞인 출력은 `python -X utf8 -I` 로 돌린다(`-I` 만 쓰면 콘솔 글자가 깨진다).
- **로고 원본과 뽑은 부품(`items.json`, `polys.json`, 확인 그림)은 고객 자료다. 이 저장소(공개)에 넣지 않는다.** 작업 폴더는 저장소 밖에 둔다.
- 아래 명령의 `$L` = `C:/project/interaction-lab/tools/logo_intro`, `$ONE` = `python C:/project/interaction-lab/tools/web/one.py`

## 순서 한눈에

| 단계 | 명령 | 결과 |
|---|---|---|
| 0. 로고 원본 | 아래 '재료 찾는 순서' | SVG · AI · PDF (없으면 가로 1000px 이상 PNG) |
| 1. 부품 뽑기 | `logo_parts.py extract` | `items.json` + 번호 붙은 확인 그림 |
| 2. 원본과 같은지 | `logo_parts.py verify` (공용 줄) | PASS = 원본과 어긋남 1% 이하, 색 차 30 이하 |
| 3. 부품 묶기 | `groups.json` → `logo_parts.py group` (그림 로고는 이어서 `refit`) | `polys.json` + `polys_parts.png` |
| 4. 작업 폴더 | `intro.py new` | `index.html` `kit.js` `brand.js` `sound.json` |
| 5. 움직임 짜기 | `brand.js` 고치며 `intro.py serve` 로 보기 | 가로 · 세로 둘 다 |
| 6. 굽기 | `render.py` (공용 줄) | 1920×1080 · 1080×1920, 60fps, 소리 없음 |
| 7. 소리 | `intro.py sound` → `intro.py mux` | -14 LUFS, 최고 -1.5 dBFS |
| 8. 점검 | `intro.py check` + `intro.py sheet` | 합격선 전부 PASS + 모아보기 한 장 |
| 9. 붙이기 | `intro.py join` | 유튜브 영상 맨 앞 / 릴스 맨 앞 |

## 0. 재료 찾는 순서

1. 대시보드 그 고객 프로젝트와 시안 이슈의 첨부(고객이 준 로고 파일, 소개자료 PDF).
2. 시안 · 홈페이지 작업 폴더와 저장소(`public/` 의 로고 svg, 로고가 든 PDF).
3. 고객 홈페이지 소스의 svg(머리글 로고, favicon svg).
4. 위에 없고 큰 그림만 있으면 PNG(가로 1000px 이상, 배경이 한 색). 작거나 흐린 그림, 사진 위 로고는 쓰지 않는다.
5. 그래도 없으면 만들지 않는다. 로고를 새로 그리거나 흐린 그림을 따라 그리지 않는다. 보고에 `필요한 것: (브랜드) 로고 원본 파일(SVG, AI, PDF 또는 가로 1000px 이상 PNG)`.

글자 로고가 따로 있으면(한글 · 한자 · 영문 워드마크, 마크만 있는 파일) 전부 같이 넣는다. 부품을 따로 움직일 수 있다.

## 1. 부품 뽑기

```
python -X utf8 -I $L/logo_parts.py extract 작업/parts 로고.svg 글자.svg --names main,word
```

- 받는 파일: `.svg .ai .pdf`(벡터), `.png .jpg .jpeg .webp`(그림 → 색을 나눠 윤곽을 딴다, `--colors 6`).
- 그림 로고: 조각 색은 원본 그림에서 그 조각 안쪽 픽셀의 가운데값으로 잡는다. 비슷한 색(분홍과 빨강, 노랑과 주황)이 한 색으로 합쳐지면 `--colors` 를 늘린다(무지개처럼 비슷한 색이 7가지 넘게 섞인 로고 = 12). 글자 테두리를 따라 생긴 2px 짜리 옅은 조각은 안티에일리어싱이라 묶을 때 빼고, 부품은 색 대신 번호로 고른다. `verify` 를 통과해도 색이 맞는지는 부품마다 따로 본다(그림 로고에서 보라가 회색 쪽으로 틀어진 채 통과한 적이 있다). 작은 그림(폭 1000px 미만)에서 딴 윤곽은 짧은 직선 마디라, 부품 하나를 화면 가득 당기면 모서리가 보인다 → 그 장면만 `fillSmooth`, 끝 로고는 `fillPart` 그대로.
- svg 의 CSS class 색, `var(--x, 기본색)`, 크기 없는 svg(100%), 글자(text)는 알아서 풀어 읽는다. 선(stroke)은 두께대로 면으로 바꾼다.
- 경고가 나오면 그대로 보고 판단한다: `embedded bitmap ignored`(svg 안 그림은 버림), `gradient fill flattened`(그라디언트를 한 색으로), `semi-transparent pieces`(반투명 조각, 화면에는 불투명으로 칠함).
- 한 덩어리 path 로 합쳐진 로고는 `--split` 으로 섬마다 나눈다.
- `items_(이름).png` = 조각마다 번호를 단 확인 그림, 조각이 많으면 `items_(이름)_grid1.png …` 로 96개씩.

## 2. 원본과 같은지

```
$ONE python -X utf8 -I $L/logo_parts.py verify 작업/parts
```

원본을 크롬에 그린 것과 뽑은 부품을 그린 것을 겹쳐 본다. 가장자리 2px 밖으로 어긋난 곳이 1% 이하, 평균 색 차 30 이하면 PASS.
`verify_(이름).png` 에서 빨강 = 빠진 곳, 파랑 = 더 생긴 곳. FAIL 이면 움직임을 짜지 않는다(로고가 틀린 영상이 된다).

## 3. 부품 묶기

`items_(이름).png` 의 번호를 보고 움직일 단위로 묶는 `groups.json` 을 쓴다.

```
{
  "roof":   "main:92",
  "flame":  ["main:90"],
  "left":   ["main:19-39", "main:11-17"],
  "word_a": {"src": "word", "cx": [250, 415]},
  "badge":  {"src": "main", "cx": [300, 520], "cy": [150, 320], "not": ["main:7"]}
}
```

- `"소스:번호"`, `"소스:시작-끝"`, 또는 `{"src", "ids", "cx", "cy", "within", "fill", "not"}`(가운데 좌표 범위 · 색 · 뺄 조각으로 고르기).
- 한 조각이 두 부품에 들어가면 경고가 나온다.

```
python -X utf8 -I $L/logo_parts.py group 작업/parts 작업/parts/groups.json --out 작업/comp/polys.json
```

`polys_parts.png` 로 부품마다 다른 색이 칠해졌는지 눈으로 본다.

그림(PNG) 로고면 묶은 바로 뒤에 윤곽을 원본 가장자리에 다시 맞춘다.

```
python -X utf8 -I $L/logo_parts.py refit 작업/parts 작업/comp/polys.json
```

- 색을 나눠 딴 윤곽은 원본 가장자리보다 평균 0.2~0.5원본px 안쪽이다. 굵은 글자는 티가 안 나지만, 가는 손글씨는 30% 가늘어 보이고(잉크 양 65%), 원본에서 맞닿은 곳(맞잡은 손 같은 이음새)은 흰 틈으로 떨어진다. `verify` 는 2px 밖만 보므로 이걸 못 잡는다.
- `refit` 은 원본 그림을 같은 격자로 키운 뒤, 부품마다 그 부품 색이 50% 덮인 선을 새 윤곽으로 삼는다. 두 부품이 2원본px 안으로 가까운 곳만 40% 선을 쓴다. 그래서 원본에서 반쯤 덮여 이어진 이음새는 잇고, 확실히 떨어진 곳은 그대로 둔다.
- 결과 줄: 부품마다 넓이 변화와 가장자리가 움직인 거리 / `after` 빠진 곳 0%, 겹침 0.98 안팎 / 가까운 쌍마다 흰 틈 전→후. 옛 윤곽은 `polys.before-refit.json` 으로 남는다. `polys_refit.png` = 위가 전, 아래가 후(빨강 빠진 곳, 파랑 더 생긴 곳).
- 벡터 로고(SVG·AI·PDF)는 하지 않는다. 이미 원본 그대로다.

## 4~5. 움직임 짜기

```
python -X utf8 -I $L/intro.py new 작업/comp                     # 빈 틀(크게 당겨 빠지기 → 반전 컷 → 로고 정지, 7초)
python -X utf8 -I $L/intro.py serve 작업/comp --port 8305       # 다른 창에서 띄워 둔다(끝나면 끈다)
```

- 보기: `http://127.0.0.1:8305/index.html`(가로 16:9) · `?w=1080&h=1920`(세로 9:16) · `&play=1` 재생 · `&t=3.2` 그 시각 · `&debug=1` 시각 표시 · `&parts=다른.json` 다른 부품 파일.
- `brand.js` 하나에 브랜드 몫을 쓴다. 마지막 줄은 `KIT.start({ dur, setup, draw })`. `draw(t)` 는 **t 초의 한 장을 처음부터 다시 그린다**(앞 장면 상태를 들고 다니지 않는다 → 어느 시각이든 바로 그려져야 프레임 단위로 굽힌다).
- `KIT` 이 주는 것: `W H V`(화면 크기, 세로면 V), `ctx`, `P[이름].bbox/.polys`, `fillPart(이름, 색)`, `fillSmooth(이름, 색, 굵기)`(윤곽을 매끈하게 다듬어 칠함 — 그림 로고 부품을 화면 가득 당겨 찍을 때. 굵기 기본 = 로고 폭의 1/1000, 넓이 차이 0.1% 이하), `bg(색)`, `boxOf(이름들)`, `fitScale(이름들, 폭비, 높이비)`, `camMat(배율, 회전, 초점x, 초점y, 화면x, 화면y)` + `applyMat(m)`, `seg(t, 시작, 끝, 곡선)`, `land(t, 시작, 길이)`(지수 감속 착지), `lg(a, b, x)`(배율 보간), `ease.oC oQ oQn iC iQ ioC ioQ oExpo iExpo`.
- `--example maekjeok` 을 붙이면 맥적 본보기가 복사된다. **맥적 장면을 틀로 베끼지 않는다.** 로고마다 구조가 달라서 조작도 달라야 한다(GRAMMAR.md 9조). 빈 틀도 그대로 내보내지 않는다.
- 짜는 순서: ① 이 로고에만 있는 구조 하나를 고른다(획, 윤곽선, 모듈, 반복 단위, 위아래 관계 같은 것) ② 그 구조로 하는 조작 하나 + 보조 하나~둘 ③ 큰 박자 1.5~3초로 구간을 나눈다 ④ 끝 1.5초는 완성 로고가 완전히 멈춘다 ⑤ 가로와 세로를 따로 맞춘다(`V`).

## 6. 굽기

```
$ONE python -X utf8 -I $L/render.py --url http://127.0.0.1:8305/index.html --w 1920 --h 1080 --out 작업/out/intro_16x9_silent.mp4
$ONE python -X utf8 -I $L/render.py --url http://127.0.0.1:8305/index.html --w 1080 --h 1920 --out 작업/out/intro_9x16_silent.mp4
```

- 한 프레임씩 `seek(t)` 해서 찍는다(60fps, 모션 블러 없음, BT.709, faststart). 11.6초짜리 하나에 30초쯤.
- `--stills 2.0,5.9,11.5 --out 작업/stills` = 그 시각 그림만.

## 7. 소리

`sound.json` 에 소리 사건을 적는다. 시각은 화면 사건(착지, 컷, 반전)에 맞춘다.

```
{"dur": 11.6, "events": [
  {"type": "buk", "t": 0.0, "gain": 1.0},
  {"type": "whoosh", "t": 0.35, "d": 1.25, "lo": 250, "hi": 3200, "rise": false, "gain": 0.75},
  {"type": "jing", "t": 9.5, "d": 2.1, "gain": 1.0}
]}
```

| type | 소리 | 값 |
|---|---|---|
| `buk` | 북(낮은 쿵) | `d` 길이, `f0 → f1` 음 높이 |
| `ttak` | 딱(나무 딱따기) | `d`, `f` |
| `jing` | 징(길게 울림) | `d`, `f` |
| `whoosh` | 바람 | `d`, `lo hi` 대역, `rise` 올라가는지 |
| `crackle` | 타닥(불) | `d`, `density` |
| `tick` | 틱(작은 점) | `f`, `d` |
| `drone` | 낮은 깔림 | `d`, `f` |
| `file` | 녹음 파일(wav·mp3) | `src` sound.json 기준 경로, `start` 시작 초(빼면 앞 무음만 자름), `d` 길이·`fade` 끝 줄임, `at` 가장 큰 곳을 t+at 초에, `rate` 음 높이(1.1225 = 한 음 위, 길이도 같이 바뀜), `rev` 거꾸로, `norm` 최고점 1로(기본 켬) |

모든 사건에 `gain`(크기), `pan`(-1 왼쪽 ~ 1 오른쪽). `seed` 를 바꾸면 잡음 결이 바뀐다(기본 2305).

녹음 파일을 쓸 때:
- 녹음 타격은 봉우리가 뾰족해서 -14 LUFS 에 못 미치면 `sound` 가 봉우리만 눌러(limiter) 맞춘다. 합성 소리만 쓴 sound.json 은 예전과 같은 파일이 나온다.
- 영상 맨 처음(0~0.02초)에 큰 타격을 두면 mp4 로 담을 때 최고점이 튄다(+2 dBFS 실측). 첫 타격은 `t: 0.02`.
- 소리 파일은 이 저장소에 넣지 않는다. 믹스킷 효과음은 도구·틀에 넣어 다시 나눠 주는 것이 약관으로 금지다. 작업 폴더에 받아 쓴다.

```
python -X utf8 -I $L/intro.py sound 작업/comp/sound.json 작업/out/intro_audio.wav
python -X utf8 -I $L/intro.py mux --video 작업/out/intro_16x9_silent.mp4 --audio 작업/out/intro_audio.wav --out 작업/out/intro_16x9.mp4
python -X utf8 -I $L/intro.py mux --video 작업/out/intro_9x16_silent.mp4 --audio 작업/out/intro_audio.wav --out 작업/out/intro_9x16.mp4
```

## 8. 점검 — 합격선

```
python -X utf8 -I $L/intro.py check 작업/out/intro_16x9.mp4
python -X utf8 -I $L/intro.py check 작업/out/intro_9x16.mp4
python -X utf8 -I $L/intro.py sheet 작업/out/intro_16x9.mp4 --out 작업/out/sheet_16x9.jpg
```

기계 합격선(전부 PASS 여야 한다): 길이 6~15초 · 소리 있음 · -14±1.5 LUFS · 최고 -1 dBFS 이하 · 끝에 로고 완전 정지 1초 이상 · 움직이는 중에 한 프레임만 멈추는 곳 없음 · 첫 프레임이 빈 화면이 아님.
참고로 찍히는 것: 하드컷 시각, 0.25초마다 화면 색 수(4색 넘는 프레임이 움직이는 동안만인지 본다).

눈 합격선: 모아보기 한 장(`sheet`)을 보고 `GRAMMAR.md` 맨 끝 '다시 하는 조건' 이 하나도 없어야 한다. 보조 작업자에게 맡겨 본다.

## 9. 유튜브 · 인스타에 붙이기

```
python -X utf8 -I $L/intro.py join 작업/out/intro_16x9.mp4 "hero.mp4@0+8.4" --size 1920x1080 --fps 60 --out 작업/out/youtube_open.mp4
python -X utf8 -I $L/intro.py join 작업/out/intro_9x16.mp4 reel.mp4 --size 1080x1920 --fps 30 --out 작업/out/reel_intro.mp4
python -X utf8 -I $L/intro.py check 작업/out/reel_intro.mp4 --len 10-60 --min-hold 0
```

- `파일@시작초+길이초` 로 일부만 붙인다. 화면비가 다르면 가운데 맞추고 남는 곳은 검정. 소리 없는 파일은 무음으로 채운다.
- 이어 붙인 파일은 `--len 10-60 --min-hold 0` 으로 본다(길이 · 끝 정지 기준은 인트로 하나에만 맞춘 것).
- **유튜브**: `intro_16x9.mp4` 를 대본 자료화면 묶음 맨 앞(`00-logo-intro.mp4`)에 넣는다. 영상 0:00 부터 인트로, 말 없이 인트로 소리만, 끝나면 바로 인트로 구간 화면. `youtube_open.mp4` 는 편집자에게 보여 줄 '붙인 모습' 본보기다. 대본 페이지 도구(`tools/autopost/examples/2009/build_eps.py`)의 자료화면 칸은 mp4 도 받는다(페이지에서 재생, 묶음에 들어감, 포스터 = 같은 이름 .jpg 또는 끝 0.5초 전 장면).
- **인스타 릴스**: `reel_intro.mp4` 를 그대로 올린다(인트로 → 바로 인터랙션). 표지 = `reel.jpg`.
- 블로그 · 네이버 글 맨 위 영상(`hero.mp4`), 블로그 목록 썸네일(`thumb.mp4`), 유튜브 썸네일, 홈페이지 포트폴리오 썸네일에는 붙이지 않는다.

## 파일

| 파일 | 하는 일 |
|---|---|
| `logo_parts.py` | 로고 → 부품(`extract`), 원본 대조(`verify`), 묶기(`group`) |
| `comp/index.html`, `comp/kit.js` | 캔버스 틀과 공용 함수(`seek(t)`, `DUR`, `__ready`) |
| `comp/brand.js`, `comp/sound.json` | 빈 틀(어느 로고든 돌아간다) |
| `render.py` | `seek(t)` 페이지 → 프레임 단위 mp4 |
| `intro.py` | `new` `serve` `sound` `mux` `join` `check` `sheet` |
| `GRAMMAR.md` | 움직임 규칙 12조와 다시 하는 조건 |
| `examples/maekjeok/` | 맥적 본보기(`brand.js`, `sound.json`, `groups.json`, `BEATS.md`). 로고 파일은 없다(고객 자료). |

맥적 부품 뽑기 명령(로고 파일은 회사 자료에서): `logo_parts.py extract mk logo_main.svg word_hanja.svg word_hangul.svg japsang_front.svg japsang_set.svg --names main,hanja,hangul,front,set` → `group mk examples/maekjeok/groups.json`.
