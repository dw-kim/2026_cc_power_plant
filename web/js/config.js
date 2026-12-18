// Scenario, HUD data and visual styles for the CCPP simulator.
// Positions are written in Blender coordinates (x east, y north, z up) and converted with B().
export const B = (x, y, z) => [x, z, -y];

// 60 s @ 30 fps = 1,800 frames.  progress p = seconds / 60
export const TOTAL_SEC = 60;
export const FPS = 30;
const s = (sec) => sec / TOTAL_SEC;

// ---------------------------------------------------------------- timeline --
// Each event ramps 0 -> 1 (smoothstep) between [start, end] in seconds.
const EV_SEC = {
  // stage 1 · 0~10 s : start-up preparation & sea water intake
  cwp:        [0.0, 2.0],
  cw_cold:    [0.5, 5.0],
  cw_tube:    [3.0, 6.5],
  cw_warm:    [5.0, 9.0],     // discharge flow (still cold until cw_heat)
  vacuum:     [1.0, 9.5],
  drum_level: [1.0, 9.5],
  // stage 2 · 10~25 s : GT #1, #2 ignition & acceleration
  air:        [10.0, 13.0],
  gt_spin:    [10.0, 18.0],
  fuel:       [11.5, 13.5],
  flame:      [12.5, 18.0],   // TIT
  exhaust:    [13.5, 21.0],
  egt:        [13.0, 22.0],
  elec_gt:    [15.0, 24.5],
  // stage 3 · 25~40 s : HRSG steam generation & header merge
  hrsg_heat:  [25.0, 35.0],
  hrsg_water: [25.0, 30.0],
  steam:      [29.0, 38.5],
  steam_cond: [26.0, 39.5],   // main steam temperature / pressure
  // stage 4 · 40~50 s : ST start-up & condenser heat exchange
  st_spin:    [40.0, 46.0],
  steam_st:   [40.0, 43.0],
  elec_st:    [42.0, 49.0],
  condense:   [41.5, 46.0],
  hotwell:    [42.0, 50.0],
  cw_heat:    [42.0, 48.5],   // sea water outlet 18.0 -> 26.5 ℃, purple/orange colours
  plume:      [44.0, 50.0],
  // stage 5 · 50~60 s : steady operation & loop completion
  condensate: [50.5, 53.5],
  feedwater:  [52.5, 57.0],
  eff_lit:    [50.0, 51.0],
  steady:     [50.0, 50.5],
};
export const EVENTS = Object.fromEntries(Object.entries(EV_SEC).map(([k, [a, b]]) => [k, [s(a), s(b)]]));

export const PHASES = [
  { id: 1, name: 'STAGE 1', title: '기동 준비 및 해수 취수', range: [s(0), s(10)], color: '#3d8bff' },
  { id: 2, name: 'STAGE 2', title: 'GT #1·#2 점화 및 가속', range: [s(10), s(25)], color: '#ff8a3d' },
  { id: 3, name: 'STAGE 3', title: 'HRSG 증기 생성 및 헤더 합류', range: [s(25), s(40)], color: '#ff5d73' },
  { id: 4, name: 'STAGE 4', title: 'ST 가동 및 복수기 열교환', range: [s(40), s(50)], color: '#b36bff' },
  { id: 5, name: 'STAGE 5', title: '정상 운전 및 순환 완성', range: [s(50), s(60)], color: '#2fd4a7' },
];

// status badge (top-left)
export const STATUS = [
  { from: 0, text: 'STANDBY', color: '#8a9bb0' },
  { from: s(10), text: 'GT IGNITION', color: '#ff8a3d' },
  { from: s(25), text: 'HRSG STEAMING', color: '#ff5d73' },
  { from: s(49), text: 'FULL LOAD', color: '#2fd4a7' },
];

// camera shots: [position, target] (Blender coords)
const CAM_RAW = {
  establish: [B(110, -250, 140), B(-50, -10, 0)],
  intake:    [B(-66, -105, 26), B(-100, -64, -3)],
  split:     [B(-62, -36.8, 3), B(-41, -21, -3)],
  outfall:   [B(62, -118, 32), B(25, -72, -2)],
  gt:        [B(-72, 8, 14), B(-82, 25, 4.5)],
  combustor: [B(-70, 14.5, 10.5), B(-79, 25, 4.8)],
  gen:       [B(-128, -12, 32), B(-104, 40, 4)],
  hrsgIn:    [B(-36, -18, 30), B(-50, 25, 10)],
  hrsg:      [B(10, -42, 50), B(-30, 30, 12)],
  header:    [B(-12, -42, 52), B(-50, 22, 25)],
  st:        [B(-37, -35, 20.5), B(-50, -21, 13)],
  condenser: [B(-43.7, -52, 4), B(-44, -21, -2)],
  pit:       [B(-13, -19, 5), B(-25, -33, -8)],
  feed:      [B(8, -14, 18), B(-15, 14, 1)],
  final:     [B(150, -215, 160), B(-50, 0, 0)],
  lng:       [B(355, -195, 90), B(250, -50, 6)],
};
// Close-up shots are pulled back along their view line (auto camera felt too close):
// distance x CAM_ZOOM, but at least CAM_MIN m. Wide shots (>= CAM_WIDE m) are left as they are.
const CAM_ZOOM = 1.5, CAM_MIN = 50, CAM_WIDE = 150;
const CAM = Object.fromEntries(Object.entries(CAM_RAW).map(([k, [p, t]]) => {
  const d = Math.hypot(...p.map((v, i) => v - t[i]));
  const f = d >= CAM_WIDE ? 1 : Math.max(d * CAM_ZOOM, CAM_MIN) / d;
  return [k, [p.map((v, i) => t[i] + (v - t[i]) * f), t]];
}));

export const STEPS = [
  // stage 1
  { at: s(0), phase: 1, title: '발전소 전경', shot: 'Establishing Shot', cam: CAM.establish,
    desc: '해안 취수구 → 발전 본관(가스터빈·HRSG·스팀터빈) → 복수기·방수로로 이어지는 2-on-1 복합화력발전소입니다. 가스터빈 2기와 HRSG 2기가 증기를 모아 스팀터빈 1기를 돌립니다.' },
  { at: s(2), phase: 1, title: '해수 취수 (CWP · 스크린)', shot: 'Intake Structure', cam: CAM.intake,
    desc: '기동 준비 단계. 취수구의 회전 스크린이 이물질을 거르고, 순환수펌프(CWP)가 차가운 해수(18.0℃)를 지하 매설관으로 밀어 보냅니다.' },
  { at: s(5), phase: 1, title: '복수기 해수 채움 · 진공 형성', shot: 'Split View', cam: CAM.split,
    desc: '해수가 복수기 티타늄 튜브를 채우고 반대편 수실로 빠져나갑니다. 동시에 진공을 만들어 복수기 압력이 0.000 → -0.096 MPa로 떨어지고, HRSG 드럼에는 급수가 채워집니다 (-150 → 0 mm).' },
  { at: s(7.5), phase: 1, title: '방수로로 배출', shot: 'Outfall', cam: CAM.outfall,
    desc: '복수기를 지난 해수가 방수로를 통해 취수구 반대 방향 바다로 나갑니다. 아직 열부하가 없어 온도는 그대로입니다 (개방 루프 · Open Loop).' },
  // stage 2
  { at: s(10), phase: 2, title: '공기 흡입 · 압축', shot: 'GTG #1·#2', cam: CAM.gt,
    desc: '지붕 위 필터하우스로 외기를 빨아들이고, 가스터빈이 0 → 3,600 RPM으로 가속하며 다단 압축기가 공기를 압축합니다.' },
  { at: s(13), phase: 2, title: '점화 · 연소 (TIT 1,450℃)', shot: 'Combustor Close-up', cam: CAM.combustor,
    desc: '압축공기에 연료가스를 분사해 점화합니다. 연소기 캔이 오렌지/레드로 발광하고 터빈 입구 온도(TIT)가 25 → 1,450℃로 올라갑니다.' },
  { at: s(17.5), phase: 2, title: 'GT 회전 → 발전기 #1·#2', shot: 'Generator', cam: CAM.gen,
    desc: '고온가스가 터빈을 돌리고 같은 축의 발전기 #1·#2가 전력을 생산합니다. GT 출력 0 → 500 MW (250 MW × 2).' },
  { at: s(21), phase: 2, title: '배기가스 → HRSG 진입', shot: 'Exhaust Duct', cam: CAM.hrsgIn,
    desc: '터빈을 지난 배기가스(EGT 610℃)가 확산 덕트를 거쳐 HRSG 내부로 들어갑니다.' },
  // stage 3
  { at: s(25), phase: 3, title: 'HRSG 증기 생성', shot: 'HRSG Cutaway', cam: CAM.hrsg,
    desc: '배기가스가 과열기 → 증발기 → 절탄기 → 저압부 튜브를 지나며 물을 끓입니다. 튜브 색이 파랑 → 하양으로 달아오르고, 식은 가스는 연돌로 나갑니다.' },
  { at: s(32), phase: 3, title: '주증기 모관 합류 (150 bar)', shot: 'Main Steam Header', cam: CAM.header,
    desc: 'HRSG #1·#2의 증기가 주증기 모관에서 하나로 합쳐집니다. 주증기 25℃/1 bar → 580℃/150 bar. 스팀터빈은 아직 승압 대기 중(0 MW)입니다.' },
  // stage 4
  { at: s(40), phase: 4, title: 'ST 가동 → 발전기 #3', shot: 'STG (2F)', cam: CAM.st,
    desc: '2층 운전층의 스팀터빈에 증기가 들어가 0 → 3,600 RPM으로 회전하고, 3번째 발전기가 0 → 250 MW를 생산합니다. 전체 출력 500 → 750 MW (전부하).' },
  { at: s(43), phase: 4, title: '복수기 응축', shot: 'Condenser Cutaway', cam: CAM.condenser,
    desc: '힘이 빠진 하얀 배기증기가 LP 터빈 하부로 쏟아져 내려 해수관 표면에 닿으며 물방울로 응축되고, 바닥 핫웰에 고입니다.' },
  { at: s(46), phase: 4, title: '복수기 열교환 (ΔT +8.5℃)', shot: 'Split View', cam: CAM.split,
    desc: '튜브 속 해수가 증기의 열을 흡수해 파랑 → 보라로 변합니다. 입구 18.0℃ → 출구 26.5℃. 해수와 발전용 순수는 튜브 벽을 사이에 두고 절대 섞이지 않습니다.' },
  { at: s(48.5), phase: 4, title: '온배수 방류', shot: 'Outfall', cam: CAM.outfall,
    desc: '데워진 온배수(보라/주황)가 방수로를 따라 바다로 방류되어 확산됩니다.' },
  // stage 5
  { at: s(50), phase: 5, title: '응축수 회수 CEP → BFP', shot: 'Condenser Pit', cam: CAM.pit,
    desc: '정상 운전 도달. 핫웰의 응축수를 복수펌프(CEP)가 뽑아 올리고, 급수펌프(BFP)가 고압으로 가압합니다. 종합 열효율 60.2% 점등.' },
  { at: s(53), phase: 5, title: '급수 → HRSG 하단 입구', shot: 'Feedwater Tracking', cam: CAM.feed,
    desc: '가압된 급수가 HRSG #1·#2 하단 입구로 다시 들어갑니다 (폐쇄 루프 · Closed Loop).' },
  { at: s(57), phase: 5, title: '완전한 순환 고리', shot: 'Zoom Out', cam: CAM.final,
    desc: '처음 출발했던 물이 다시 HRSG로 들어가 증기가 되는 순환 고리가 완성되었습니다. 가스터빈 2기 + 스팀터빈 1기 = 750 MW, 효율 60.2%.' },
];

// Scenario targets: model node names outlined while each step is on screen (index-aligned with STEPS).
// '#' = any digit (GT#_CANS -> GT1_CANS, GT2_CANS), '*' = anything.
export const STEP_FOCUS = [
  [],                                                                        // ① 발전소 전경
  ['INTAKE_STRUCT', 'TRAVELING_SCREEN', 'CWP', 'CW_SUPPLY*'],                // ② 해수 취수
  ['CND_SHELL', 'CND_FRONT', 'CND_TUBES', 'CND_WB_*'],                       // ③ 복수기 해수 채움 · 진공
  ['CW_DISCHARGE', 'OUTFALL_STRUCT'],                                        // ④ 방수로 배출
  ['GT#_AIRFILTER', 'GT#_CASING', 'GT#_ROTOR'],                              // ⑤ 공기 흡입 · 압축
  ['GT#_CANS', 'FUEL_LINE#', 'FUEL_HEADER', 'FUEL_SKID'],                    // ⑥ 점화 · 연소 (flames themselves stay un-outlined so their colour reads)
  ['GEN1', 'GEN1_AUX', 'GEN2', 'GEN2_AUX', 'BUS1', 'BUS2'],                  // ⑦ GT 회전 → 발전기 #1·#2
  ['HRSG#_INLETDUCT'],                                                       // ⑧ 배기가스 → HRSG
  ['HRSG#_SH', 'HRSG#_EV', 'HRSG#_EC', 'HRSG#_LP', 'HRSG#_DRUMS'],           // ⑨ HRSG 증기 생성
  ['MAIN_STEAM_HEADER', 'SH_OUTLET#', 'DRUM_TO_SH#'],                        // ⑩ 주증기 모관 합류
  ['ST_CASING', 'ST_ROTOR', 'ST_INLET', 'ST_STOPVALVE', 'GEN3'],             // ⑪ ST 가동 → 발전기 #3
  ['CND_SHELL', 'ST_LPHOOD', 'CND_HOTWELL'],                                 // ⑫ 복수기 응축
  ['CND_TUBES', 'CND_WB_*'],                                                 // ⑬ 복수기 열교환
  ['CW_DISCHARGE', 'OUTFALL_STRUCT'],                                        // ⑭ 온배수 방류
  ['CEP', 'BFP', 'CONDENSATE_*'],                                            // ⑮ 응축수 회수 CEP → BFP
  ['FEEDWATER_*'],                                                           // ⑯ 급수 → HRSG
  [],                                                                        // ⑰ 완전한 순환 고리
];

export const PRESETS = [
  { name: '전경', cam: CAM.establish },
  { name: '취수구', cam: CAM.intake },
  { name: '가스터빈', cam: CAM.gt },
  { name: 'HRSG', cam: CAM.hrsg },
  { name: '주증기 모관', cam: CAM.header },
  { name: '스팀터빈', cam: CAM.st },
  { name: '복수기', cam: CAM.condenser },
  { name: '방수로', cam: CAM.outfall },
  { name: 'LNG 기지', cam: CAM.lng },
];

// ------------------------------------------------------------ HUD values ---
// value = from + (to - from) * ev(event)   (+ ±0.2 % noise during steady state)
export const VALUES = {
  gtRpm:  { ev: 'gt_spin',    from: 0,    to: 3600 },
  tit:    { ev: 'flame',      from: 25,   to: 1450 },
  egt:    { ev: 'egt',        from: 25,   to: 610 },
  gtMW:   { ev: 'elec_gt',    from: 0,    to: 500 },
  drum:   { ev: 'drum_level', from: -150, to: 0 },
  msT:    { ev: 'steam_cond', from: 25,   to: 580 },
  msP:    { ev: 'steam_cond', from: 1,    to: 150 },
  stRpm:  { ev: 'st_spin',    from: 0,    to: 3600 },
  stMW:   { ev: 'elec_st',    from: 0,    to: 250 },
  vac:    { ev: 'vacuum',     from: 0,    to: -0.096 },
  swIn:   { ev: null,         from: 18.0, to: 18.0 },
  swOut:  { ev: 'cw_heat',    from: 18.0, to: 26.5 },
};
export const MAX_OUTPUT = 750;    // MW
export const EFF_GT = 40.1;       // % with GTs only
export const EFF_CC = 60.2;       // % combined cycle

// ---------------------------------------------------------- flow visuals ---
// colors: gradient stops along the path [t, hex]; speed m/s; spacing m between particles
// heat: event that blends from `cold` colour to the gradient (sea water warming up)
export const FLOW_STYLES = {
  air:        { colors: [[0, '#cfefff'], [1, '#ffffff']], size: 0.32, speed: 12, spacing: 1.3 },
  fuel:       { colors: [[0, '#ffe14a'], [1, '#ffb020']], size: 0.22, speed: 9, spacing: 0.9 },
  exhaust:    { colors: [[0, '#ff4a12'], [0.3, '#ff9a3a'], [0.75, '#bfa58a'], [1, '#8f969c']], size: 0.55, speed: 15, spacing: 2, fadeEnd: 0.12, clipY: 47.5 },
  hrsg_water: { colors: [[0, '#6fd0ff'], [1, '#ffffff']], size: 0.26, speed: 6, spacing: 0.9 },
  steam:      { colors: [[0, '#ffffff'], [0.35, '#ff8080'], [1, '#ff4d5e']], size: 0.38, speed: 14, spacing: 1.1 },
  steam_st:   { colors: [[0, '#ff4d5e'], [0.6, '#ffc0c0'], [1, '#ffffff']], size: 0.36, speed: 10, spacing: 0.8 },
  elec:       { colors: [[0, '#fff36b'], [1, '#a8ff5a']], size: 0.2, speed: 40, spacing: 2.4 },
  cw_cold:    { colors: [[0, '#0a3a8c'], [1, '#1a6bff']], size: 0.48, speed: 8, spacing: 1.5 },
  cw_tube:    { colors: [[0, '#1a6bff'], [0.2, '#1a6bff'], [0.85, '#8a3fd0'], [1, '#8a3fd0']], size: 0.16, speed: 6, spacing: 1, heat: 'cw_heat', cold: '#1a6bff' },
  cw_warm:    { colors: [[0, '#8a3fd0'], [0.6, '#c06aa0'], [1, '#ff9a5a']], size: 0.48, speed: 8, spacing: 1.5, heat: 'cw_heat', cold: '#1a6bff' },
  plume:      { colors: [[0, '#ff9a5a'], [1, '#8a5ad0']], size: 0.45, speed: 3, spacing: 2.4, fadeEnd: 0.4 },
  condensate: { colors: [[0, '#9be8ff'], [1, '#6fd0ff']], size: 0.26, speed: 4, spacing: 0.7 },
  feedwater:  { colors: [[0, '#4aa3ff'], [1, '#2f7bff']], size: 0.28, speed: 9, spacing: 0.9 },
};

export const LEGEND = [
  ['air', '공기'], ['fuel', '연료가스'], ['exhaust', '배기가스'], ['steam', '증기'],
  ['elec', '전력'], ['cw_cold', '해수 18℃'], ['cw_warm', '온배수 26.5℃'],
  ['condensate', '응축수 / 급수'],
];

// ------------------------------------------------- 3D callouts (HUD tags) ---
// anchors come from Blender empties CALLOUT_* (ccpp_data.json -> callouts)
export const CALLOUTS = {
  TIT:    { label: 'TIT', value: (v) => `${fmt(v.tit, 0)}°C`, tone: 'hot', ev: 'flame', near: 75 },
  HEADER: { label: 'HEADER PRESSURE', value: (v) => `${fmt(v.msP, 0)} bar`, tone: 'steam', ev: 'steam_cond', near: 120 },
  CW_IN:  { label: 'IN', value: (v) => `${fmt(v.swIn, 1)}°C`, tone: 'cold', ev: 'cw_tube', near: 75 },
  CW_OUT: { label: 'OUT', value: (v) => `${fmt(v.swOut, 1)}°C`, tone: 'warm', ev: 'cw_tube', near: 75 },
};
export function fmt(x, d) { return Number(x).toLocaleString('en-US', { minimumFractionDigits: d, maximumFractionDigits: d }); }

// ------------------------------------------------------- equipment info ----
export const INFO = {
  GT:      { title: '가스터빈 #N (GTG)', body: '압축기 → 연소기 → 터빈으로 구성. 공기를 압축해 연료와 함께 연소시키고, 고온가스로 터빈을 돌려 발전기를 구동합니다. 케이싱 1/4을 절개해 회전 블레이드를 볼 수 있습니다.' },
  GEN:     { title: '발전기 #N', body: '가스터빈과 같은 축으로 연결되어 회전 에너지를 전기로 바꿉니다. 생산된 전력은 상분리모선(IPB)을 통해 주변압기로 갑니다.' },
  GEN3:    { title: '발전기 #3 (스팀터빈용)', body: '스팀터빈과 직결된 발전기. 배기가스 열을 회수해 만든 증기로 추가 전력을 생산합니다 — 복합화력의 핵심.' },
  AIR:     { title: '공기 필터하우스 #N', body: '대기 공기를 흡입하며 먼지·염분을 걸러 압축기 블레이드를 보호합니다.' },
  HRSG:    { title: 'HRSG #N (배열회수보일러)', body: '가스터빈 배기가스(약 610℃)의 열을 회수해 증기를 만드는 보일러. 과열기·증발기·절탄기·저압부 튜브 다발과 드럼으로 구성됩니다.' },
  DRUM:    { title: '증기 드럼 #N', body: '증발기에서 끓은 물-증기 혼합물을 분리합니다. 기동 시 수위를 -150 mm에서 정상 수위(0 mm)까지 채웁니다. 빨강: 고압(HP), 주황: 저압(LP).' },
  STACK:   { title: '연돌 #N', body: '열을 회수하고 약 90℃로 식은 배기가스를 대기로 배출합니다.' },
  MSH:     { title: '주증기 모관 (Main Steam Header)', body: 'HRSG #1, #2에서 나온 고온·고압 증기(580℃, 150 bar)를 하나로 합쳐 스팀터빈으로 보냅니다.' },
  ST:      { title: '스팀터빈 (STG)', body: '2층 운전층에 설치. 고압(HP/IP)부와 저압(LP) 복류부로 구성되며 크로스오버관으로 연결됩니다.' },
  CND:     { title: '복수기 (Condenser)', body: '지하 피트에 놓인 대형 박스. 터빈 배기증기를 해수 냉각 튜브로 응축시켜 물로 되돌리고, 진공(-0.096 MPa)을 만들어 터빈 효율을 높입니다.' },
  CND_TUBES: { title: '복수기 냉각수 튜브', body: '수천 개의 티타늄 튜브 안으로 해수가 흐릅니다. 튜브 밖 증기와는 벽을 사이에 두고 열만 교환합니다 (파랑 → 보라).' },
  CND_WB:  { title: '복수기 수실 (Waterbox)', body: '파랑: 해수 입구 수실(18.0℃), 보라: 데워진 해수 출구 수실(26.5℃).' },
  HOTWELL: { title: '핫웰 (Hotwell)', body: '복수기 바닥에 응축수가 고이는 곳. 이 물은 발전용 순수로 다시 보일러로 순환합니다.' },
  CEP:     { title: '복수펌프 (CEP)', body: 'Condensate Extraction Pump. 핫웰의 응축수를 뽑아 올려 급수 계통으로 보냅니다.' },
  BFP:     { title: '급수펌프 (BFP)', body: 'Boiler Feed Pump. 급수를 고압으로 가압해 HRSG 하단 입구로 보냅니다.' },
  INTAKE:  { title: '취수구 (Intake Structure)', body: '바다에서 냉각용 해수를 끌어들이는 콘크리트 구조물.' },
  SCREEN:  { title: '회전 스크린 (Traveling Screen)', body: '해수 속 해초·쓰레기 등 이물질을 걸러 펌프와 복수기 튜브를 보호합니다.' },
  CWP:     { title: '순환수펌프 (CWP)', body: 'Circulating Water Pump. 대용량 수직 펌프로 해수를 복수기까지 밀어 보냅니다.' },
  CW_PIPE: { title: '순환수 공급관 (지하 매설)', body: '취수구에서 복수기 입구 수실까지 차가운 해수를 보내는 대구경 관로.' },
  CW_OUT_PIPE: { title: '순환수 배수관 (지하 매설)', body: '복수기를 통과해 데워진 해수를 방수로로 보내는 관로.' },
  OUTFALL: { title: '방수로 (Outfall)', body: '온배수(ΔT +8.5℃)를 취수구 반대편 바다로 방류합니다. 취수구로 재유입되지 않도록 멀리 배치합니다.' },
  TR:      { title: '주변압기 #N', body: '발전기 전압(약 20kV)을 송전 전압(345kV 등)으로 승압합니다.' },
  FUEL:    { title: '연료가스 공급설비', body: 'LNG 기지에서 기화된 천연가스를 받아 필터 분리기로 거르고, 계량·감압한 뒤 도로 위 파이프 브리지와 주 파이프랙을 따라 가스터빈 #1·#2 연소기로 공급합니다.' },
  TANK:    { title: '순수 저장탱크', body: '보충수로 사용하는 탈염 순수(Demineralized Water) 저장 탱크.' },
  WTP:     { title: '수처리동 (Water Treatment)', body: '해수·용수를 여과하고 이온교환으로 탈염해 발전용 순수(Pure Water)를 만드는 설비. 보일러 보충수로 쓰입니다.' },
  RACK:    { title: '파이프랙 (Pipe Rack)', body: '보조 증기, 소화수, 용수, 연료, 케이블 트레이 등 여러 배관을 한데 받치는 철골 구조물.' },
  ADMIN:   { title: '중앙제어실 / 본관', body: '발전소 전체를 감시·제어하는 건물.' },
  gt_hall: { title: '가스터빈동 (A구역)', body: 'GTG #1, #2가 병렬 2열로 배치된 건물.' },
  st_hall: { title: '스팀터빈동 (B구역)', body: '2층 운전층에 STG, 지하 피트에 복수기가 있는 2층 구조 건물.' },
  tower:   { title: '송전탑', body: '승압된 전력을 계통으로 송전합니다.' },
  LNG_TANK:   { title: 'LNG 저장탱크 #N', body: '-162℃ 액화천연가스를 저장하는 완전방호식(Full Containment) 탱크. 9% 니켈강 내조와 콘크리트 외조 사이를 단열재로 채우고, 지붕의 펌프 칼럼으로 LNG를 퍼 올립니다.' },
  LNG_SPHERE: { title: '구형 저장탱크 (Spherical Holder)', body: '압력을 받는 가스를 저장하는 구형 탱크. 8개의 기둥과 X 브레이싱이 하중을 받칩니다. 증발가스(BOG)·가압가스 완충용.' },
  LNG_VAP:    { title: 'LNG 기화기 (ORV)', body: 'Open Rack Vaporizer. 패널 위로 해수를 흘려 -162℃ LNG를 기체로 데웁니다. 기화된 천연가스는 노란 송출관으로 발전소 연료가스 설비에 공급됩니다.' },
  LNG_BOG:    { title: 'BOG 처리설비', body: '탱크에서 자연 증발하는 가스(Boil-off Gas)를 모아 압축·재액화하는 녹아웃 드럼과 재응축기 군.' },
  LNG_RACK:   { title: 'LNG 파이프랙', body: '하역부두 → 저장탱크(하역 배관, 보온), 탱크 → 기화기, 기화기 → 발전소(송출 가스) 배관을 받치는 철골 랙.' },
  LNG_JETTY:  { title: 'LNG 하역부두 (Jetty)', body: '해상 트레슬로 연결된 하역 플랫폼. 로딩암 4기가 운반선 매니폴드와 연결되어 LNG를 받고, 증발가스는 운반선으로 되돌립니다. 양쪽 돌핀에 선박을 계류합니다.' },
  LNG_SHIP:   { title: 'LNG 운반선 (Moss형)', body: '구형 독립 화물창 4개를 갖춘 LNG 운반선. 부두에 접안해 로딩암으로 화물을 하역합니다.' },
};
