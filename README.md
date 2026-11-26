# BALKOBAN

MSX2용 소코반 게임입니다. 물류센터 아르바이트생 두 명이 번갈아 상자를 밀며 12개 챕터, 124판을 풀어 갑니다. 챕터를 깰 때마다 두 사람의 이야기가 일러스트와 함께 이어집니다.

![타이틀](docs/screenshots/title.png)

## 특징

- **124판, 12챕터:** Jordi Domènech의 *First steps* 레벨에 튜토리얼 5판을 더해 난이도순으로 정리했습니다. 챕터의 일정 판수를 깨면 다음 챕터가 열리고, 챕터마다 패스워드가 나옵니다.
- **PAR:** 판마다 최적에 가까운 이동 수가 있고, 그 안에 깨면 PERFECT입니다.
- **두 주인공:** 남주와 수영이 판마다 번갈아 플레이합니다.
- **스토리:** 프롤로그, 챕터 사이 막간 11개, 엔딩. 화면은 SCREEN 7(512x212, 16색) 일러스트와 한글 대사창입니다. 타이틀의 **STORY MODE**에서 이야기만 처음부터 끝까지 볼 수 있습니다.
- **음악:** PSG 3채널 BGM 13곡. 타이틀의 **MUSIC TEST**에서 들을 수 있습니다.
- **편의 기능:** 무제한 되돌리기, 길게 눌러 다시 하기, 미끄러지는 이동 연출, 챕터별 바닥 색.

| 스테이지 선택 | 플레이 |
|---|---|
| ![스테이지 선택](docs/screenshots/select.png) | ![플레이](docs/screenshots/play.png) |

| 스토리 | STORY MODE |
|---|---|
| ![1장 첫 출근](docs/screenshots/ch01.png) | ![스토리 모드](docs/screenshots/storymode.png) |
| ![7장 엇갈림](docs/screenshots/ch07.png) | ![엔딩](docs/screenshots/end4.png) |

## 실행 환경

- **MSX2, VRAM 128KB.** 스토리 장면이 SCREEN 7을 씁니다. 일부 유럽 MSX2(VRAM 64KB)에서는 스토리 화면이 깨집니다.
- **1MB ASCII16 메가롬.** 에뮬레이터에서는 롬 타입을 `ASCII16`으로 지정합니다.

```
openmsx -machine MSX2 -cart out/balkoban.rom -romtype ASCII16
```

## 조작

| 동작 | 조이스틱 | 키보드 |
|---|---|---|
| 이동 | 방향 | 방향키 |
| 되돌리기 (누르고 있으면 연속) | A | Space, Return, BS |
| 일시정지 메뉴 | B | Esc, M |
| 다시 하기 | A+B를 길게 | F1 |
| 스토리: 다음 페이지 / 빨리 넘기기 | A | Space, Return |
| 스토리: 장면 건너뛰기 | B | Esc |

## 빌드

필요한 것:

- [MSXgl](https://github.com/aoineko-fr/MSXgl). 기본 위치는 `~/Hobby/MSXgl`이고, 다른 곳이면 `MSXGL` 환경 변수로 지정합니다.
- SDCC 4.x (macOS는 Homebrew), Node.js, Python 3
- 그래픽과 스토리 변환용 Python 가상환경(Pillow, numpy):

```
python3 -m venv tools/.venv
tools/.venv/bin/pip install pillow numpy
```

빌드하고 openMSX로 실행합니다.

```
./build.sh          # out/balkoban.rom
./build.sh run      # 빌드 후 openMSX 실행
```

`build.sh`는 레벨, 풀이, 음악, 그래픽, 스토리 데이터를 차례로 만든 뒤 MSXgl로 링크합니다. 가상환경이 없으면 그래픽과 스토리 변환을 건너뛰고, 커밋된 변환 결과로 빌드합니다.

## 프로젝트 구조

| 경로 | 내용 |
|---|---|
| `src/` | 게임 코드 (C, MSXgl). `story.c`는 스토리 엔진입니다. |
| `maps/` | 레벨 파일(SokobanYASC 형식)과 챕터 구성 `layout.txt` |
| `music/` | BGM 악보 (MML) |
| `story/script.txt` | 한글 대본. 장면, 화자, BGM, 일러스트 지정 |
| `story/ill/` | 일러스트 원본 PNG 자리. 원본은 git에 넣지 않고, 변환 결과(`src/ill/`)만 커밋합니다. 규격은 `story/ill/README.md` 참고 |
| `story/font/` | Galmuri11 글꼴 (대본에 쓰인 글자만 ROM에 들어감) |
| `tools/` | 변환기와 도구: `map2c.py`, `mml2c.py`, `gfx2msx.py`, `story2c.py`, 풀이기 `solve.py`, 난이도 분석 `analyze.py`, 레벨 편집기 `mapedit.py` |

ROM 배치(ASCII16, 16KB 세그먼트): 0-1 프로그램, 2 자동 풀이, 3 음악, 4 대본과 글꼴, 5-42 일러스트.

## 크레딧과 라이선스

| 항목 | 만든 사람 | 라이선스 |
|---|---|---|
| 게임 | HONUX | |
| 일러스트 | G.P. TEE | |
| 음악 | C. LAUDE | |
| 레벨 | Jordi Domènech 외 각 레벨 작가 ([블로그](https://sokoban-jd.blogspot.com)) | 비상업적 배포 허용. 레벨을 바꾸지 않고, 작가를 표기하고, 작가에게 알려야 합니다. |
| 타일 | DANI MACCARI "Sokoban - Free Tileset" | 표기 조건으로 개인·상업 사용 가능. 에셋 자체의 재배포는 금지 |
| 캐릭터 | [@route1rodent](https://route1rodent.itch.io/16x16-rpg-character-sprite-sheet) "16x16 RPG characters" | CC BY-SA 3.0 |
| 한글 글꼴 | Lee Minseo (quiple), [Galmuri](https://github.com/quiple/galmuri) | SIL OFL 1.1 (`story/font/OFL.txt`) |

레벨 라이선스 때문에 이 게임은 비상업적으로만 배포할 수 있습니다.
