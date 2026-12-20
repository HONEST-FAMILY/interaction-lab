# 인스타 카드 도구 (2026-12-20)
포트폴리오 글 한 건을 인스타 카드 7~10장(첫 장과 마지막 장은 영상)으로 만든다. 규칙과 검수는 대시보드 라이브러리 'SNS 게시 - 포트폴리오'의 인스타그램 노트에 있다. 여기는 공개 저장소라 고객 그림, 화면, 이름을 넣지 않는다. 작업 폴더는 저장소 밖에 만든다.

준비: Python 3, pip install playwright pillow numpy, 크롬, ffmpeg(없으면 pip install imageio-ffmpeg).

| 명령 | 하는 일 |
|---|---|
| python insta.py new (폴더) | 틀 복사: config.js, cover.html, deck.html, final.html, caption.txt, kit |
| python insta.py cover (폴더) a b c | cover_a.html, cover_b.html, cover_c.html 을 나란히, 작게도(out/covers.jpg) |
| python insta.py still (폴더) | 모든 장 + 모아보기 out/sheet.jpg + 작게 out/small.jpg |
| python insta.py check (폴더) | 숫자 검사. 떨어진 것이 하나도 없어야 다음으로 간다 |
| python insta.py film (폴더) | 첫 장과 마지막 장 mp4 |
| python insta.py page (폴더) | 넘겨보는 index.html 과 올릴 묶음 upload/ |

크롬을 쓰는 명령(cover, still, check, film)은 공용 줄로 돌린다: python ../web/one.py python insta.py still (폴더)

## 파일
- config.js: 바탕색 셋, 글자색, 제목, 가격, 포함된 것. 가격표와 마지막 장 숫자는 여기 price 에서 저절로 나온다.
- cover.html: #hero 안에 주인공을 넣고, line() 의 두 점을 주인공의 실제 모서리에 맞추고, seek(t) 에 이 주인공만의 움직임을 하나 더한다.
- deck.html: 한 장이 1080 폭. 휴대폰 틀 .ph, PC 화면 틀 .pc, 그림자 .sh. 두 장에 걸치는 그림은 .c 밖에 둔다. 맨 끝 장(포함된 것)은 저절로 만들어진다.
- final.html: #hero 에 기뻐하는 주인공이나 완성 화면.
- kit.js: K.tag(가격표), K.string(줄), K.hold(들여다보기), K.blink(깜빡임), K.ease.

## 주인공 움직이기
그림 한 장으로도 살아 보이게 하는 법: 움직일 부분(눈, 뚜껑, 김, 바늘, 화면 속 숫자)을 따로 오려 투명 png 로 만들고, 원래 자리는 둘레 색으로 메운 뒤(cv2.inpaint), 오린 조각만 움직인다. 화면이 주인공이면 실제 화면을 상태별로 찍어 그 안의 숫자나 점이 움직이게 한다.

Pretendard 글꼴은 SIL Open Font License 1.1 로 함께 넣었다.
