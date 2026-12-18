# 복합화력발전소 3D 공정 시뮬레이터

2-on-1 복합화력(가스터빈 2 + HRSG 2 + 스팀터빈 1, 해수 냉각식)을 Blender로 모델링하고
Three.js 웹에서 60초(1,800 프레임) 공정 시퀀스로 보여주는 웹서비스.

## 실행
```
yarn             # three.js 를 web/vendor 로 복사 (최초 1회, npm install 도 가능)
yarn dev         # http://localhost:5173 (사용 중이면 5174, 5175… 로 자동 변경)
```

URL 옵션: `?t=34` (34초 지점), `&pause`, `&cut=0` (단면 끄기), `&ground=1` (지하 투시), `&capture` (CSS 전환 효과 끄기 – 녹화용)

## 구성
| 경로 | 내용 |
|---|---|
| `blender/build_ccpp.py` | 절차적 모델링 스크립트. Blender에서 실행하면 씬 `CCPP` 재생성 + GLB/JSON 내보내기 |
| `blender/ccpp.blend` | CCPP 씬만 저장된 Blender 파일 |
| `web/assets/ccpp.glb` | 3D 모델 (Blender export) |
| `web/assets/ccpp_data.json` | 배관 흐름 경로 55개, 설비 라벨, HUD 콜아웃 앵커(Empty `CALLOUT_*`) |
| `web/js/config.js` | **타임라인(초 단위 이벤트), 단계 설명, 카메라 샷, HUD 수치 범위, 흐름 색상** |
| `web/js/main.js` | 렌더링, 파티클 흐름, 카메라 투어, HUD 갱신 |

## 모델 수정 흐름
1. `blender/build_ccpp.py` 수정 → Blender에서 실행 (`exec(open(PATH).read())`)
2. GLB/JSON 이 자동으로 `web/assets` 에 갱신됨 → 브라우저 새로고침

Blender 객체의 사용자 속성 `eq`(설비 키), `role`(rotor/shell/pipe/flame/…)이 웹 동작을 결정합니다.

## 시퀀스 (60초)
| 구간 | 단계 | 주요 수치 |
|---|---|---|
| 0–10s | 기동 준비 · 해수 취수 | 진공 0 → -0.096 MPa, 드럼 수위 -150 → 0 mm |
| 10–25s | GT #1·#2 점화 · 가속 | 0 → 3,600 RPM, TIT → 1,450℃, EGT → 610℃, 0 → 500 MW |
| 25–40s | HRSG 증기 · 헤더 합류 | 주증기 25℃/1 bar → 580℃/150 bar |
| 40–50s | ST 가동 · 복수기 열교환 | ST 0 → 250 MW, 해수 18.0 → 26.5℃ |
| 50–60s | 정상 운전 · 순환 완성 | ±0.2% 미세 변동, 효율 60.2% |

수치는 설명용 예시 값입니다.
