# 스토리 일러스트

이 폴더에 `이름.png`를 넣고 `./build.sh`를 실행하면 해당 장면의 자리표시 카드가 그림으로 바뀝니다.

## 그림 스타일

항상 모든 컷에는 여주인공을 다양한 패션으로 넣어 주는 걸 원칙으로 한다.
동급생 2와 같은 PC-9801 미연시 일러스트 스타일의 그림과 연출
가능하다면 일러스트마다 약간의 노출이 있는 편이 좋음, 단 캐릭터의 몸매는 지나치게 과하지 않고 건강한 느낌으로 그릴 것
남주인공은 뒷모습만 보이는 등, 다양한 방식으로 주로 얼굴을 가림2
여자 주인공 - 160 초반, 날씬하고 운동으로 다져진 전형적인 미소녀 얼굴 및 몸매, 쌍거풀, 입이 약간 큰 편, 긴 생머리, 10대 후반 ~ 20대 초반으로 젊고 귀엽게 묘사
남주 - 175, 중간 체격, 날씬한 근육질, 여자 주인공과 비슷한 헤어스타일, 조금 짧음

해상도를 고려해 너무 복잡하지 않게 가급적 단순한 색상과 선을 사용할 것 
미연시 느낌으로 배경과 전면에  캐릭터를 강조해서 그릴 것 

Retro 1980s–1990s Japanese anime and shojo manga illustration aesthetic.

Traditional hand-painted illustration using a delicate combination of watercolor, soft pastel, and colored pencils. Visible paper texture, subtle brush strokes, gentle pigment bleeding, and layered translucent colors.

Elegant and delicate pencil linework, soft flowing contours, expressive large sparkling eyes, fine eyelashes, naturally flowing voluminous hair, and charming romantic facial expressions.

Soft translucent skin with warm pink undertones, delicate blush, and subtle multi-layered pastel shading. Avoid harsh shadows and strong contrast.

A muted pastel color palette featuring warm ivory, dusty pink, pale yellow, powder blue, lavender, and soft turquoise.

Dreamy diffused lighting, nostalgic atmosphere, poetic emotional expression, and the warmth of traditional analog illustration.

Authentic hand-painted appearance, organic imperfections, textured watercolor washes, and subtle colored-pencil details.

A beautiful blend of classic Japanese theatrical anime aesthetics and romantic shojo manga illustration.

## 규격

- **화면 모드:** SCREEN 7입니다. 그림은 화면 위쪽 512 x 152 픽셀에 들어갑니다. 이 모드의 픽셀은 세로로 길쭉해서, 화면에서는 가로:세로 = 256:152(약 1.68:1)로 보입니다.
- **그릴 크기:** 비율 1.68:1의 고해상도 그림이 가장 좋습니다(예: **2048 x 1216**). 다른 비율이면 가운데를 기준으로 잘립니다. 16:9(2048 x 1152)는 좌우가 약 5% 잘리니 인물을 가장자리에 두지 않습니다.
- **색:** 장면마다 16색 팔레트가 따로 만들어지고, 픽셀마다 아무 색이나 쓸 수 있습니다. 그중 검정, 흰색, 노랑은 글상자용으로 고정이고, 나머지 12색은 그림에서 자동으로 고릅니다. 중간 색은 디더링(점 섞기)으로 표현됩니다. 큰 면을 단순한 색으로 칠하면 점이 덜 생겨 깔끔합니다.
- **대사창은 그리지 않습니다.** 화면 아래 60줄에 게임이 직접 대사창을 그립니다. 그림은 화면 전체를 배경과 인물로 채웁니다.

## 파일 목록

| 파일 | 장면 |
|---|---|
| `prologue.png` | 프롤로그 (첫 START) |
| `ch01.png` ~ `ch11.png` | 챕터 1~11을 깬 뒤의 막간 |
| `end1.png` | 엔딩: 시즌 마지막 날, 창고 |
| `end2.png` | 엔딩: 상자로 만든 하트 |
| `end3.png` | 엔딩: 반장님의 정규직 발표 |
| `end4.png` | 엔딩: 옥상에서 보는, 달이 뜬 도시의 야경 |

이름과 순서는 `story/script.txt`의 `@ill` 줄이 정합니다. 변환 결과를 미리 보려면 다음을 실행합니다.

```
tools/.venv/bin/python3 tools/story2c.py --preview preview.png
```
