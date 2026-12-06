// 화면 자동 점검 (디자인 v2 최종 점검에서 만든 것)
//
// 하는 일: 화면 없는(headless) 브라우저를 띄워, 사람 대신 클릭·입력하며
//          "바뀌면 안 되는 동작"(docs/디자인v2_작업지시.md 2장·5장) 48개를 확인하고 화면 사진을 남긴다.
//          + 로그인 L1(11단계)에서 로그인·회원가입·♡·내 책장 점검을 새로 추가 (기존 48개는 그대로)
//          + 구글 로그인 L2, 추가 질문·로딩 L3 점검을 새로 추가 (L3 기존 점검 변경은 "L3 1단계 허락(11/25)" 주석이 붙은 줄만)
//          + L3.2(12/04): 추가 질문 화면을 없애 그 화면 점검 19개를 지우고, "문장만 → 바로 결과" 점검으로 바꿈 ("L3.2 허락분" 주석)
// 새 패키지 없이 Node 기본 기능(fetch, WebSocket, child_process)만 쓴다. (Node 22 이상)
// 브라우저 조종: CDP(Chrome DevTools Protocol, 크롬 개발자 도구가 브라우저와 대화하는 방법)
//
// 준비
//   1) 백엔드가 켜져 있고 [샘플] 데이터가 들어 있어야 한다   (backend 폴더: docker compose up -d)
//   2) 실제 모드 개발 서버가 켜져 있어야 한다                 (frontend 폴더: npm run dev → http://localhost:5173)
//   3) Edge 또는 Chrome 이 설치되어 있어야 한다 (못 찾으면 UI_CHECK_BROWSER 에 실행 파일 경로를 넣는다)
// 실행
//   npm run ui-check
// 결과
//   화면에 PASS/FAIL 목록, frontend/ui-check-output/ 에 results.json 과 화면 사진(png)
//   하나라도 실패하면 종료 코드 1
//
// 주의
//   - 카드 3장, 설문 결과 3권 같은 기대값은 [샘플] 데이터 기준이다. 실제 데이터를 넣으면 고쳐야 한다.
//     (L5 보완 허락분(11/27): 화면에서 추천 점수를 숨겨서 "점수 0.90 · 0.82 · 0.58" 기대값을 이 줄에서 뺌)
//     (L3 1단계 허락(11/25): 장르 "종교" 점검이 설문 점검으로 바뀌어 이 설명 줄도 고침)
//     (L5 허락분(11/26): 설문 언어권·형식 거르기가 없어져 "일본문학 → 결과 없음 · 한국문학 → 1권" 기대값을 바꿈.
//      설문 결과 없음 화면은 응답을 빈 목록으로 바꿔치기해서 확인한다. 바꾼 줄에는 "L5 허락분" 주석)
//   - 백엔드와 .env 는 건드리지 않는다.
//     "서버 연결 실패"는 백엔드를 끄는 대신 브라우저를 오프라인으로 바꿔 확인하고,
//     가짜(mock) 모드는 .env 를 바꾸지 않고 환경변수로 임시 개발 서버(기본 5175 포트)를 띄워 확인한 뒤 끈다.
//
// 바꿀 수 있는 값 (환경변수, 없으면 기본값)
//   UI_CHECK_URL        실제 모드 개발 서버 주소  (기본 http://localhost:5173/)
//   UI_CHECK_MOCK_PORT  임시 mock 개발 서버 포트  (기본 5175)
//   UI_CHECK_BROWSER    브라우저 실행 파일 경로    (기본: 자동으로 찾음)
//   UI_CHECK_CDP_PORT   브라우저 조종용 포트       (기본 9333)
import { execSync, spawn } from 'node:child_process'
import { existsSync, mkdirSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const FRONTEND = resolve(dirname(fileURLToPath(import.meta.url)), '..') // 이 파일 기준으로 frontend 폴더
const OUT = join(FRONTEND, 'ui-check-output')
const REAL = process.env.UI_CHECK_URL ?? 'http://localhost:5173/'
const MOCK_PORT = Number(process.env.UI_CHECK_MOCK_PORT ?? 5175)
const MOCK = `http://localhost:${MOCK_PORT}/`
// D4 4단계: PM 원문 (12/04 16:20 "AI 윤리 안내 문구"). 화면 코드의 상수(constants/notices.ts)를 가져오지 않고 따로 적음
//   → 화면 쪽 문구가 한 글자라도 바뀌면 점검이 FAIL
const PM_AI_NOTE =
  '마포중앙도서관의 저이용 장서를 중심으로, 입력하신 취향에 맞는 책을 AI로 추천합니다. 취향 적합도를 우선하고 예측 수요를 보조적으로 고려하며 추천 결과가 실제 독서 만족도나 미래 대출량을 보장하지는 않습니다.'
const PM_FOOTER_NOTE =
  '읽어볼래는 청년취업사관학교 새싹 1차 교육 프로젝트로 제작된 서비스이며, 마포중앙도서관의 공식 서비스가 아닙니다. 대출 가능 여부는 조회 시점에 따라 달라질 수 있으며, 실제 대출 및 예약은 해당 도서관에서 확인해 주세요.'
const MAPO_HOME = 'https://mplib.mapo.go.kr/mcl/index.do' // 마포중앙도서관 공식 홈페이지 (L10 과 같은 주소)
/** 꼬리말 가운데 줄 전체 글자 = PM 문장 + 링크 글자(HomepageLink: "○○ 홈페이지" + " ↗" + 낭독기용 " (새 탭에서 열림)") */
const PM_FOOTER_LINE = `${PM_FOOTER_NOTE} 마포중앙도서관 홈페이지 ↗ (새 탭에서 열림)`
const FOOTER_FIRST = '© 읽어볼래 · 취향으로 발견하는 도서 추천'
const FOOTER_FONT = "본 서비스에는 ㈜여기어때컴퍼니가 제공한 '여기어때 잘난체 2'이 적용되어 있습니다."
const CDP_PORT = Number(process.env.UI_CHECK_CDP_PORT ?? 9333)
const isWindows = process.platform === 'win32'

const results = []
const ok = (name, pass, detail = '') => {
  results.push({ name, pass, detail })
  console.log(`${pass ? 'PASS' : 'FAIL'} | ${name}${detail ? ' | ' + detail : ''}`)
}
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))

/** Edge / Chrome 실행 파일 찾기 (운영체제별 흔한 위치) */
function findBrowser() {
  if (process.env.UI_CHECK_BROWSER) return process.env.UI_CHECK_BROWSER
  const pf = process.env.PROGRAMFILES ?? 'C:\\Program Files'
  const pf86 = process.env['PROGRAMFILES(X86)'] ?? 'C:\\Program Files (x86)'
  const local = process.env.LOCALAPPDATA ?? ''
  const candidates = isWindows
    ? [
        join(pf86, 'Microsoft', 'Edge', 'Application', 'msedge.exe'),
        join(pf, 'Microsoft', 'Edge', 'Application', 'msedge.exe'),
        join(pf, 'Google', 'Chrome', 'Application', 'chrome.exe'),
        join(pf86, 'Google', 'Chrome', 'Application', 'chrome.exe'),
        join(local, 'Google', 'Chrome', 'Application', 'chrome.exe'),
      ]
    : process.platform === 'darwin'
      ? [
          '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
          '/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge',
        ]
      : ['/usr/bin/google-chrome', '/usr/bin/chromium', '/usr/bin/chromium-browser', '/usr/bin/microsoft-edge']
  return candidates.find((p) => p && existsSync(p)) ?? null
}

/** 주소가 응답하는지 (개발 서버가 켜져 있는지) */
async function reachable(url) {
  try {
    return (await fetch(url)).ok
  } catch {
    return false
  }
}

/** 프로그램과 그 하위 프로그램까지 끄기 */
function stop(child) {
  if (!child?.pid) return
  try {
    if (isWindows) execSync(`taskkill /PID ${child.pid} /T /F`, { stdio: 'ignore' })
    else process.kill(-child.pid, 'SIGTERM') // detached 로 띄운 프로세스 그룹 전체
  } catch {
    /* 이미 꺼짐 */
  }
}

// ---------- 준비 확인 ----------
const browserPath = findBrowser()
if (!browserPath) {
  console.error('Edge 또는 Chrome 을 찾지 못했어요. UI_CHECK_BROWSER 에 브라우저 실행 파일 경로를 넣어 주세요.')
  process.exit(1)
}
if (!(await reachable(REAL))) {
  console.error(`${REAL} 에 접속할 수 없어요. frontend 폴더에서 npm run dev 를 먼저 실행해 주세요.`)
  process.exit(1)
}
if (await reachable(MOCK)) {
  console.error(`${MOCK_PORT} 포트를 다른 프로그램이 쓰고 있어요. UI_CHECK_MOCK_PORT 로 다른 포트를 지정해 주세요.`)
  process.exit(1)
}
mkdirSync(OUT, { recursive: true })
const profileDir = mkdtempSync(join(tmpdir(), 'readable-ui-check-')) // 임시 브라우저 프로필 (끝나면 지움)

// ---------- mock 모드 임시 개발 서버 (.env 는 그대로, 환경변수로만 mock) ----------
const vite = spawn(`npx vite --port ${MOCK_PORT} --strictPort`, {
  cwd: FRONTEND,
  shell: true,
  detached: !isWindows,
  env: { ...process.env, VITE_API_MODE: 'mock' },
  stdio: 'ignore',
})
// ---------- 화면 없는 브라우저 ----------
const browser = spawn(
  browserPath,
  [
    '--headless=new',
    `--remote-debugging-port=${CDP_PORT}`,
    `--user-data-dir=${profileDir}`,
    '--no-first-run',
    '--disable-gpu',
    '--window-size=1280,900',
    'about:blank',
  ],
  { detached: !isWindows, stdio: 'ignore' },
)

// ---------- CDP 연결 도우미 ----------
let ws
let nextId = 1
const pending = new Map()
const eventHandlers = [] // 브라우저가 먼저 보내는 알림(예: 응답 가로채기)을 받을 함수들
async function connect() {
  for (let i = 0; i < 75 && !ws; i++) {
    try {
      const list = await (await fetch(`http://127.0.0.1:${CDP_PORT}/json/list`)).json()
      const page = list.find((t) => t.type === 'page')
      if (page) ws = new WebSocket(page.webSocketDebuggerUrl)
    } catch {
      /* 아직 안 켜짐 */
    }
    if (!ws) await sleep(200)
  }
  if (!ws) throw new Error('브라우저에 연결하지 못했어요')
  await new Promise((r) => ws.addEventListener('open', r))
  ws.addEventListener('message', (e) => {
    const m = JSON.parse(e.data)
    if (m.id && pending.has(m.id)) {
      pending.get(m.id)(m)
      pending.delete(m.id)
    } else if (m.method) {
      eventHandlers.forEach((h) => h(m))
    }
  })
}
const send = (method, params = {}) =>
  new Promise((done) => {
    const id = nextId++
    pending.set(id, done)
    ws.send(JSON.stringify({ id, method, params }))
  })
/** 화면 안에서 JavaScript 를 실행하고 값을 받아 온다 */
async function ev(expr) {
  const r = await send('Runtime.evaluate', { expression: expr, awaitPromise: true, returnByValue: true })
  if (r.result?.exceptionDetails) throw new Error(r.result.exceptionDetails.exception?.description ?? 'eval error')
  return r.result?.result?.value
}
/** 조건이 참이 될 때까지 기다리기 (최대 timeout ms) */
async function waitFor(expr, timeout = 8000) {
  const t0 = Date.now()
  while (Date.now() - t0 < timeout) {
    if (await ev(expr)) return true
    await sleep(100)
  }
  return false
}
async function go(url) {
  await send('Page.navigate', { url })
  await sleep(300)
  await waitFor(`!!document.querySelector('main')`)
}
async function shot(name) {
  const r = await send('Page.captureScreenshot', { format: 'png', captureBeyondViewport: true })
  writeFileSync(join(OUT, name + '.png'), Buffer.from(r.result.data, 'base64'))
}
async function viewport(width, height = 900) {
  await send('Emulation.setDeviceMetricsOverride', { width, height, deviceScaleFactor: 1, mobile: width < 600 })
  await sleep(200)
}
/** React 입력칸에 값 넣기: 기본 setter 로 값을 바꾸고 input/change 이벤트를 보낸다 */
const setValue = (sel, v) =>
  ev(`(() => { const el = document.querySelector(${JSON.stringify(sel)});
  const proto = el.tagName === 'SELECT' ? HTMLSelectElement.prototype : HTMLTextAreaElement.prototype;
  Object.getOwnPropertyDescriptor(proto, 'value').set.call(el, ${JSON.stringify(v)});
  el.dispatchEvent(new Event(el.tagName === 'SELECT' ? 'change' : 'input', { bubbles: true })); return true })()`)
const clickText = (sel, text) =>
  ev(`(() => { const el = [...document.querySelectorAll(${JSON.stringify(sel)})].find(e => e.textContent.includes(${JSON.stringify(text)})); if (!el) return false; el.click(); return true })()`)
const texts = (sel) => ev(`[...document.querySelectorAll(${JSON.stringify(sel)})].map(e => e.textContent.trim())`)
/** L11.5 허락분(12/06, 표 A1~A6): 서재의 [상세 보기] · [빼기] 글자 버튼이 이름(aria-label)만 있는 버튼으로 바뀌어,
 *  글자(textContent) 대신 "버튼 이름이 ○○로 끝나는 첫 버튼"을 누른다 (누르는 뜻 · 순서는 그대로: 첫 줄의 버튼)
 *  '상세 보기' → "<제목> 상세 보기" 버튼, '내 서재에서 빼기' → "<제목> 내 서재에서 빼기"(×) 버튼 */
const clickShelfButton = (suffix) =>
  ev(`(() => { const b = [...document.querySelectorAll('.shelf-row button')].find(e => (e.getAttribute('aria-label') ?? '').endsWith(${JSON.stringify(suffix)})); if (!b) return false; b.click(); return true })()`)
/**
 * D1 4단계: 브라우저가 계산한 "접근 가능한 이름"(화면 낭독기가 실제로 읽는 이름)으로 버튼 찾기
 *   textContent 는 aria-hidden(♡) · 숨김 글자를 가리지 않고 다 붙여서, 낭독기가 읽는 이름과 다를 수 있다.
 *   CDP Accessibility.getFullAXTree = 크롬이 화면 낭독기에 넘겨주는 접근성 나무 그대로 → 이름 · 눌림 상태(pressed)를 받는다
 */
async function axButtons(includes) {
  await send('Accessibility.enable')
  const r = await send('Accessibility.getFullAXTree')
  await send('Accessibility.disable')
  return (r.result?.nodes ?? [])
    .filter((n) => !n.ignored && n.role?.value === 'button' && (n.name?.value ?? '').includes(includes))
    .map((n) => ({ name: n.name.value, pressed: String(n.properties?.find((p) => p.name === 'pressed')?.value?.value ?? '') }))
}
const noHScroll = async (label, w) => {
  const sw = await ev(`document.documentElement.scrollWidth`)
  ok(`${label}: 가로 스크롤 없음 (${w}px)`, sw <= w, `scrollWidth=${sw}`)
}
// L3 1단계 허락(11/25): 6단계에서 장르 드롭다운이 없어져 genre 인자와 #genre 넣기를 뺌 (장르 점검은 설문 점검으로 바꿈)
// L3.2 허락분(12/04, 표 A1): 추가 질문 화면이 없어짐 → pass 인자(question · failed · none)를 없애고
//   "문장 넣고 책 추천받기 → 추가 질문 화면 없이 바로 결과 화면"만 기대한다 (예전 'none' 과 같은 뜻)
//   결과 화면(.results-intro)은 로딩 · 오류 때도 있으므로, 오류 점검(오프라인 · mock_fail)도 그대로 이어서 본다
//   기대한 화면이 아니면(추가 질문 화면이 나오거나 아무것도 안 나옴) 그 자리에서 FAIL 한 줄을 남긴다 (모두 통과하면 점검 수는 그대로)
async function search(query) {
  await setValue('#query', query)
  await ev(`document.querySelector('.searchbox button.primary').click(), true`)
  const seen = `document.querySelector('.clarify') ? 'clarify' : document.querySelector('.results-intro') ? 'results' : ''`
  await waitFor(`!!(${seen})`, 9000)
  const got = await ev(seen)
  if (got !== 'results') {
    ok(`검색 도우미: "${query.slice(0, 20)}" 뒤에 추가 질문 없이 결과 화면이 나와야 함`, false, `실제: ${got || '아무것도 안 나옴'}`)
  }
}
const hasRetry = `[...document.querySelectorAll('.status-error button')].some(b => b.textContent === '다시 시도')`
/** L3: 선택 칩(추가 질문·설문의 체크박스) 하나 누르기
 *  L5 허락분(11/26): 장르 칩에 "1순위" 표시가 붙어서, 칩 전체 글자 대신 선택지 글자(input 바로 다음 span)로 찾는다 (찾는 뜻은 그대로) */
const CHIP_LABEL = `(c) => (c.querySelector('input + span') ?? c).textContent.trim()`
const pickChip = (label) =>
  ev(`(() => { const label = ${CHIP_LABEL}; const c = [...document.querySelectorAll('.choice-chip')].find(x => label(x) === ${JSON.stringify(label)}); if (!c) return false; c.querySelector('input').click(); return true })()`)
// ----- L6-2 취향 모달 도우미 (2단계에서 만들고 3단계에서 여기로 옮김: 설문 화면 도우미 surveyChecked · genreRanks · submitSurvey 대신) -----
//   모달은 지금 탭의 칩만 그린다 → 탭을 넘나드는 "고른 것 전체"는 모달 아래 요약(.pref-summary-list)으로 본다
const MODAL = 'dialog.pref-modal'
const modalOpen = `!!document.querySelector('${MODAL}')?.open`
const modalClosed = `!document.querySelector('${MODAL}')`
/** 검색 상자 안 "취향 선택" / "취향 수정 (n)" 글자 */
const prefsButton = () => ev(`document.querySelector('.searchbox .prefs-open')?.textContent ?? null`)
/** 검색 상자 "취향 선택"으로 모달 열기 (열리면 true) */
async function openPrefs() {
  await ev(`document.querySelector('.searchbox .prefs-open').click(), true`)
  return waitFor(modalOpen)
}
/** 머리말 "취향으로 찾기"로 모달 열기 (다른 화면이면 홈으로 온 뒤 열림)
 *  D1 허락분(12/02, 표 #3): 머리말 "취향으로 찾기"가 메뉴 탭 "나의 취향"으로 옮겨져 누르는 곳만 바꿈 (같은 동작)
 *  D3 허락분(12/03, 표 A8): 탭 "나의 취향"이 없어져 → 탭 "책 찾기"로 홈에 온 뒤 검색 상자 "취향 선택/수정" (다른 화면이면 홈으로 온 뒤 연다는 뜻 그대로) */
async function openPrefsFromHeader() {
  await clickText('.site-tab', '책 찾기')
  await waitFor(`!!document.querySelector('.searchbox .prefs-open')`)
  return openPrefs()
}
const modalTabs = () =>
  ev(`[...document.querySelectorAll('${MODAL} [role=tab]')].map(t => ({ name: t.querySelector('.pref-tab-name').textContent, count: t.querySelector('.pref-tab-count')?.textContent.trim() ?? '', selected: t.getAttribute('aria-selected'), tabIndex: t.tabIndex }))`)
const activeTab = () => ev(`document.querySelector('${MODAL} [role=tab][aria-selected=true] .pref-tab-name')?.textContent ?? null`)
const focusedTab = () => ev(`document.activeElement?.getAttribute('role') === 'tab' ? document.activeElement.querySelector('.pref-tab-name').textContent : null`)
const clickTab = (name) =>
  ev(`(() => { const t = [...document.querySelectorAll('${MODAL} [role=tab]')].find(x => x.querySelector('.pref-tab-name').textContent === ${JSON.stringify(name)}); if (!t) return false; t.click(); return true })()`)
/** 지금 탭의 칩 글자 / 고른 칩 글자 / 장르 순위 [[장르, "1순위"], …] */
const modalChips = () => ev(`[...document.querySelectorAll('${MODAL} .choice-chip')].map(c => c.querySelector('input + span').textContent)`)
const modalChecked = () =>
  ev(`[...document.querySelectorAll('${MODAL} .choice-chip')].filter(c => c.querySelector('input').checked).map(c => c.querySelector('input + span').textContent)`)
const modalRanks = () =>
  ev(`[...document.querySelectorAll('${MODAL} .choice-chip')].filter(c => c.querySelector('.choice-rank')).map(c => [c.querySelector('input + span').textContent, c.querySelector('.choice-rank').textContent]).sort((a, b) => a[1].localeCompare(b[1]))`)
/** 지금 탭 아래 4번째 안내 [글자, role] */
const modalLimit = () => ev(`(() => { const p = document.querySelector('${MODAL} .pref-limit'); return p ? [p.textContent, p.getAttribute('role')] : null })()`)
/** 모달 아래: 적용 버튼 글자 · 선택 초기화 막힘 · "n개 골랐어요" · 요약(탭 전체, 장르는 "1순위 · ○○") */
const modalFooter = () =>
  ev(`(() => { const b = [...document.querySelectorAll('${MODAL} .pref-modal-footer button')]; return { apply: b.find(x => x.textContent.startsWith('취향 적용하기'))?.textContent ?? null, reset: b.find(x => x.textContent === '선택 초기화')?.disabled ?? null, count: document.querySelector('${MODAL} .pref-summary-count')?.textContent ?? null, summary: [...document.querySelectorAll('${MODAL} .pref-summary-list li')].map(l => l.textContent) } })()`)
const modalSummary = async () => (await modalFooter()).summary
const moreButton = () => ev(`(() => { const b = document.querySelector('${MODAL} .pref-more'); return b ? [b.textContent, b.getAttribute('aria-expanded')] : null })()`)
/** "취향 적용하기" → 닫힐 때까지 (닫히면 true) */
async function applyPrefs() {
  await clickText(`${MODAL} .pref-modal-footer button`, '취향 적용하기')
  return waitFor(modalClosed)
}
/** 탭 이름 → 칩 글자들을 차례로 누름 (L8: "더보기"가 없어져 펼치는 단계 없음) */
async function pickInTab(tab, labels) {
  await clickTab(tab)
  for (const label of labels) await pickChip(label)
}
/** 검색 상자 안 적용한 취향 태그 글자 (장르는 "1순위 · ○○") */
const homeTags = () => ev(`[...document.querySelectorAll('.searchbox .pref-tag > span:first-child')].map(s => s.textContent)`)
/** 검색 상자 "책 추천받기" (꺼져 있으면 false) */
const submitSearch = () => ev(`(() => { const b = document.querySelector('.searchbox button.primary'); if (!b || b.disabled) return false; b.click(); return true })()`)
/** 모달 바깥(어두운 배경)을 진짜 마우스로 누르기 (화면 왼쪽 끝) */
async function clickBackdrop() {
  for (const type of ['mousePressed', 'mouseReleased']) await send('Input.dispatchMouseEvent', { type, x: 5, y: 400, button: 'left', clickCount: 1 })
  await sleep(100)
}

try {
  await connect()
  await send('Page.enable')
  await send('Runtime.enable')
  await send('Network.enable')
  await viewport(1280)

  // ===== 실제 백엔드 (real) =====
  await go(REAL)
  ok('real 모드: 노란 안내 띠 없음 (있으면 개발 서버가 mock 모드)', !(await ev(`!!document.querySelector('.mode-banner')`)))
  const headerButtons = await texts('.site-header button')
  // 로그인 L1 9단계: 기대값만 새 헤더(로그인 전)로 바꿈 (사용자 허락 11/25). 구글 버튼 등 동작하지 않는 버튼이 없는지도 계속 확인
  // L3 1단계 허락(11/25): 헤더에 "취향으로 찾기"가 생겨 기대 목록에 추가 (동작하지 않는 버튼이 없는지 확인하는 뜻은 그대로)
  // D1 허락분(12/02, 표 #1): 시안 v12 헤더 — 로고 글자(낭독기용) · "취향으로 찾기"는 탭으로 · "♡ 내 책장" → "내 서재" (뜻은 그대로)
  // D3 허락분(12/03, 표 A1): 탭이 머리말 안으로 들어오고 오른쪽 "책 찾기 · 내 서재"는 없어짐 → 로고 · 탭 2개 · 로그인 · 회원가입 (헤더 버튼 순서 확인 뜻 그대로)
  ok('헤더(로그인 전): 로고 + 탭 책 찾기 · 나만의 도서관 + 로그인 · 회원가입', JSON.stringify(headerButtons) === JSON.stringify(['읽어볼래', '책 찾기', '나만의 도서관', '로그인', '회원가입']), JSON.stringify(headerButtons))
  // D2 허락분(12/03, 김경): 꼬리말이 두 줄(출처 표기 추가)이 되어 꼬리말 전체 글자 → 첫 줄(p)만 비교 (기대 문장은 그대로)
  ok('푸터 문구', (await texts('.site-footer p'))[0] === '© 읽어볼래 · 취향으로 발견하는 도서 추천')
  // ----- D1 (디자인 시안 v12) 2단계에서 새로 추가: 메뉴 탭 · 로고 · 푸터 · 파비콘 (위의 기존 점검은 허락분 말고 그대로) -----
  // D3 허락분(12/03, 표 A3): 탭 4개 · 머리말 밖 → 탭 2개 · 머리말 "안" (nav 이름 · 버튼 · aria-current 확인 뜻 그대로, "나의 취향" haspopup 은 탭과 함께 없어짐)
  ok(
    '[D3] 메뉴 탭 2개(책 찾기 · 나만의 도서관)는 머리말 안 nav "주요 메뉴", 책 찾기에 aria-current',
    await ev(`(() => { const nav = document.querySelector('nav.site-tabs'); const t = [...document.querySelectorAll('.site-tab')]; return !!nav && !!nav.closest('.site-header') && nav.getAttribute('aria-label') === '주요 메뉴'
      && JSON.stringify(t.map(b => b.textContent)) === JSON.stringify(['책 찾기', '나만의 도서관'])
      && t.every(b => b.tagName === 'BUTTON' && b.type === 'button') && t[0].getAttribute('aria-current') === 'page' && !t[1].hasAttribute('aria-current') })()`),
    JSON.stringify(await texts('.site-tab')),
  )
  // ----- D3 2단계 새 점검: 머리말 한 줄 (로고 · 탭 · 회원 메뉴) -----
  ok(
    '[D3] 1280px: 로고(왼) · 탭(가운데) · 회원 메뉴(오른)가 한 줄, 탭은 머리말 가운데, 머리말 밖 탭 줄 없음, 회원 메뉴 nav 이름 "회원 메뉴"',
    await ev(`(() => { const r = (s) => document.querySelector(s).getBoundingClientRect(); const h = r('.site-header-inner'), l = r('.site-header .brand'), t = r('.site-header .site-tabs'), n = r('.site-header .site-nav')
      const mid = (x) => (x.top + x.bottom) / 2; const oneRow = Math.abs(mid(l) - mid(t)) < 4 && Math.abs(mid(t) - mid(n)) < 4
      const centered = Math.abs((t.left + t.right) / 2 - (h.left + h.right) / 2) < 2
      return oneRow && centered && l.right <= t.left && t.right <= n.left && document.querySelectorAll('nav.site-tabs').length === 1
        && document.querySelector('.site-header .site-nav').getAttribute('aria-label') === '회원 메뉴' })()`),
  )
  ok(
    '[D3] 로그인 전: 탭 "나만의 도서관"에 권수 배지 없음 · 회원 메뉴에 "책 찾기" · "내 서재" 버튼 없음',
    await ev(`!document.querySelector('.site-tab .site-count') && JSON.stringify([...document.querySelectorAll('.site-nav button')].map(b => b.textContent)) === JSON.stringify(['로그인', '회원가입'])`),
  )
  // D4 허락분(12/04, 표 B1 — 뜻 변경, 김경 결정): PM 이 꼬리말에 운영 주체 안내 + 마포중앙도서관 링크를 넣으라고 해서 12/02 결정을 바꿈
  //   머리말 · 탭: 지금 그대로 링크 · "마포" 없음 / 꼬리말: 링크는 정확히 1개 = 공식 홈페이지 · 전화 · 주소 없음 · "공식 서비스가 아닙니다" 문장 있음
  //   (원래 목적 "도서관 공식 사이트로 오해하지 않게"는 새 문장이 직접 밝힘)
  ok(
    '[D1] 로고 = "읽어볼래?" 이미지(꾸밈 alt="") + 낭독기 글자, 마포 로고 · 주소 없음 · 머리말엔 도서관 링크 없음 (D4: 꼬리말 링크는 공식 홈페이지 1개 + "공식 서비스가 아닙니다")',
    await ev(`(() => { const img = document.querySelector('.site-header .brand img'); const chrome = [...document.querySelectorAll('.site-header, .site-tabs')]
      const foot = document.querySelector('.site-footer'), links = [...foot.querySelectorAll('a')]
      return !!img && img.getAttribute('src') === '/readable_logo.svg' && img.getAttribute('alt') === '' && img.complete && img.naturalWidth > 0 // D2 허락분(12/03): 새 로고 SVG 경로 · SVG 는 고정 픽셀 폭이 없어 "불러와짐(폭 > 0)"만
        && document.querySelector('.site-header .brand').getAttribute('aria-label') === '읽어볼래 처음 화면으로'
        && document.querySelectorAll('.site-header img').length === 1 && ![...document.images].some(i => /mapo|마포/i.test(i.alt + i.src))
        && chrome.every(el => el.querySelectorAll('a').length === 0) && !chrome.some(el => /mapo|마포|전화|성산로/i.test(el.textContent))
        && links.length === 1 && links[0].getAttribute('href') === ${JSON.stringify(MAPO_HOME)} && !/전화|성산로/.test(foot.textContent)
        && foot.textContent.includes('마포중앙도서관의 공식 서비스가 아닙니다') })()`),
  )
  ok(
    '[D1] 파비콘 = 시안의 파란 책 아이콘 PNG (Vite 기본 로고 favicon.svg 없음)',
    await ev(`(() => { const h = [...document.querySelectorAll('link[rel~=icon], link[rel=apple-touch-icon]')].map(l => l.getAttribute('href')); return h.includes('/favicon-32.png') && h.includes('/apple-touch-icon.png') && !h.some(x => x.endsWith('.svg')) })()`),
  )
  // ----- D2 (PM 요청 12/03) 2단계 새 점검: 새 로고 · 새 아이콘 · 소개 한 줄 · 폰트 출처 -----
  /** img 가 실제로 불러와졌는지 + 화면 높이(반올림 px) */
  const imgInfo = (sel) =>
    ev(`(() => { const i = document.querySelector(${JSON.stringify(sel)}); if (!i) return null; return { src: i.getAttribute('src'), alt: i.getAttribute('alt'), hidden: i.getAttribute('aria-hidden'), loaded: i.complete && i.naturalWidth > 0, h: Math.round(i.getBoundingClientRect().height) } })()`)
  const logo1280 = await imgInfo('.site-header .brand img')
  ok(
    '[D2] 1280px: 헤더 로고 = /readable_logo.svg (꾸밈 alt="", 불러와짐), 높이 43px 그대로',
    !!logo1280 && logo1280.src === '/readable_logo.svg' && logo1280.alt === '' && logo1280.loaded && logo1280.h === 43,
    JSON.stringify(logo1280),
  )
  const icon1280 = await imgInfo('.home-hero .home-emblem')
  ok(
    '[D2] 1280px: 홈 제목 위 아이콘 = /readable_icon.svg 그림 파일 (alt="" · aria-hidden, 불러와짐), 높이 58px 그대로, 옛 코드 그림(svg) 없음',
    !!icon1280 && icon1280.src === '/readable_icon.svg' && icon1280.alt === '' && icon1280.hidden === 'true' && icon1280.loaded && icon1280.h === 58 &&
      !(await ev(`!!document.querySelector('.home-hero svg.home-emblem')`)),
    JSON.stringify(icon1280),
  )
  ok(
    '[D2] 홈 소개: 첫 줄 "잠들어 있던 책에 새로운 독자를 연결하다." 그대로 · 두 번째 줄("책 제목을 몰라도 괜찮아요… 최대 5권") 없음',
    await ev(`(() => { const hero = document.querySelector('.home-hero'); const s = [...hero.querySelectorAll('.home-slogan')]
      return s.length === 1 && s[0].textContent === '잠들어 있던 책에 새로운 독자를 연결하다.' && !hero.querySelector('.home-desc') && !/책 제목을 몰라도|최대 5권/.test(hero.textContent) })()`),
  )
  // D4 허락분(12/04, 표 A6): 꼬리말이 3줄(가운데 운영 주체 안내 추가)이 되어 → 출처 줄은 "마지막 줄"로, 3줄 전체를 글자 그대로 비교 (출처 문장 확인 뜻 그대로)
  ok(
    '[D2] 꼬리말 마지막 줄 = 폰트 출처 표기 문장 (PM 요청) · D4: 3줄 = 첫 줄 · 운영 주체 안내(PM 원문) + 링크 · 출처',
    JSON.stringify(await texts('.site-footer p')) === JSON.stringify([FOOTER_FIRST, PM_FOOTER_LINE, FOOTER_FONT]),
    JSON.stringify(await texts('.site-footer p')),
  )
  // D3 허락분(12/03, 표 B1 · A4): 탭 "추천도서"와 "아직 추천받은 책이 없어요…" 안내가 없어져 그 점검 2개(안내 · 안내 사라짐)를 지움
  // D1 3단계 새 점검: 시안 홈 — 제목 · 예시 칩 묶음은 1개이고 검색 상자 "위" (김경 확인 12/02: 지우지 않고 자리만 옮김)
  // D3 허락분(12/03, 표 A5): PM 그림대로 칩이 검색 상자 "아래" → 화면 위치 · 읽는 순서 비교 방향만 뒤집음 (제목 · 묶음 1개 · 칩 3개 · 칩이 form 밖 확인은 그대로 + form 밖)
  ok(
    '[D3] 홈: 제목 "어떤 책을 읽어볼래?" · 예시 칩 묶음 1개(3개)가 검색 상자 아래 (화면 위치 · 읽는 순서 둘 다, form 밖)',
    await ev(`(() => { const g = document.querySelectorAll('.example-chips'); const form = document.querySelector('.search-form')
      return document.querySelector('.home-title')?.textContent === '어떤 책을 읽어볼래?' && g.length === 1 && g[0].querySelectorAll('button.chip').length === 3
        && form.getBoundingClientRect().bottom <= g[0].getBoundingClientRect().top && !!(form.compareDocumentPosition(g[0]) & Node.DOCUMENT_POSITION_FOLLOWING) && !form.contains(g[0]) })()`),
  )
  // L3 1단계 허락(11/25): "장르 선택지 11개" → 장르 드롭다운이 없어지고 그 자리에 설문 버튼 (11/25 회의: 장르는 설문으로)
  // L6-2 허락분(11/30, 표 #1): 옛 설문 버튼 → 검색 상자 안 "취향 선택" (취향을 고르는 입구가 있는지 확인하는 뜻은 그대로)
  ok(
    '장르 드롭다운 없음 + 검색 상자 안 "취향 선택"(type=button, aria-haspopup=dialog), 옛 "검색어 대신 취향을…" 버튼 없음',
    await ev(`!document.querySelector('#genre') && !document.querySelector('.search-options') && ![...document.querySelectorAll('button')].some(b => b.textContent.includes('검색어 대신 취향을')) && (() => { const b = document.querySelector('.searchbox .prefs-open'); return !!b && b.textContent === '취향 선택' && b.type === 'button' && b.getAttribute('aria-haspopup') === 'dialog' })()`),
  )
  ok('입력칸 최대 500자', (await ev(`document.querySelector('#query').maxLength`)) === 500)
  ok('빈 문장 → 버튼 비활성', await ev(`document.querySelector('.searchbox button.primary').disabled`))
  await setValue('#query', '   ')
  ok('공백만 → 버튼 비활성', await ev(`document.querySelector('.searchbox button.primary').disabled`))
  await clickText('.chip', '잔잔하고')
  ok('예시 칩 → 입력칸에 채워짐 + 커서 이동', await ev(`document.querySelector('#query').value === '잔잔하고 따뜻한 분위기의 이야기' && document.activeElement.id === 'query'`))
  ok('예시 칩은 검색을 시작하지 않음', await ev(`!!document.querySelector('.home-hero')`))
  ok('3단계 안내 03 = 도서관에서 확인하기', (await texts('.home-step strong'))[2] === '도서관에서 확인하기')
  await shot('01_search_1280')

  // L5 보완 허락분(11/27): 서버가 보낸 책 순서를 기억해 두고 카드 순서와 비교한다
  //   요청을 멈추지 않고(가로채기 없음) 다 받은 응답을 옆에서 읽기만 한다 → 뒤 점검(오프라인 등)에 영향 없음
  const serverOrders = []
  const recommendPosts = new Set()
  const keepServerOrder = async (m) => {
    if (m.method === 'Network.requestWillBeSent' && m.params.request.method === 'POST' && m.params.request.url.endsWith('/api/recommend')) {
      recommendPosts.add(m.params.requestId)
    } else if (m.method === 'Network.loadingFinished' && recommendPosts.has(m.params.requestId)) {
      const body = (await send('Network.getResponseBody', { requestId: m.params.requestId })).result
      if (!body) return
      const data = JSON.parse(body.base64Encoded ? Buffer.from(body.body, 'base64').toString('utf8') : body.body)
      serverOrders.push((data.books ?? []).map((b) => b.title.trim()))
    }
  }
  eventHandlers.push(keepServerOrder)
  await search('  모험  ') // L3.2 허락분(12/04, 표 A1): 추가 질문 없이 바로 결과 (답 없이 → 결과는 전과 같음)
  ok('"모험" 검색 → 카드 표시', await waitFor(`document.querySelectorAll('.card').length > 0`))
  for (let i = 0; i < 30 && serverOrders.length === 0; i++) await sleep(100) // 응답 읽기가 끝날 때까지 잠깐
  eventHandlers.splice(eventHandlers.indexOf(keepServerOrder), 1)
  const metas = await texts('.card-meta')
  // L5 보완 허락분(11/27): 옛 점검 "[샘플] 카드 3장, 점수 0.90 · 0.82 · 0.58" → 점수 글자 없음 + 카드 순서 = 서버 순서 (PM: 화면에 점수 숨김)
  ok('[샘플] 카드 3장, "추천 점수" 글자 없음 · "소장 도서관 n곳"은 그대로', metas.length === 3 && metas.every((m) => !m.includes('추천 점수') && /^소장 도서관 \d+곳$/.test(m)), JSON.stringify(metas))
  const cardTitles = await texts('.card-title')
  const serverOrder = serverOrders.at(-1) ?? []
  ok('[L5 보완] 카드 순서 = 서버가 보낸 순서 (화면에서 다시 정렬하지 않음)', serverOrder.length === 3 && JSON.stringify(cardTitles) === JSON.stringify(serverOrder), JSON.stringify({ cardTitles, serverOrder }))
  // L5 보완 새 점검: 결과 화면 어디에도 "0.xx" 모양 점수 숫자가 없음 (글자 "추천 점수"를 빼고 숫자만 남는 실수도 잡음)
  const scoreLike = await ev(`document.body.innerText.match(/(^|[^\\d.])0\\.\\d{2}(?!\\d)/g) ?? []`)
  ok('[L5 보완] 결과 화면 어디에도 0.xx 모양 점수 숫자 없음', scoreLike.length === 0, JSON.stringify(scoreLike))
  ok('검색 문장 앞뒤 공백 제거되어 표시', (await texts('.results-query strong'))[0] === '모험')
  ok('"자세히 보기"는 버튼이 아님 (카드 안에 버튼 없음)', await ev(`document.querySelectorAll('.card button').length === 0 && !!document.querySelector('.card .card-more')`))
  await shot('02_results_1280')
  // D1 새 점검(탭 순회)은 D3 허락분(12/03, 표 A6 · B2)으로 아래 "← 다시 검색" 뒤로 옮김 ("추천도서"로 결과에 돌아오는 부분은 탭과 함께 지움)
  const tabNow = `(document.querySelector('.site-tab[aria-current=page]')?.textContent ?? null)` // 괄호: && 와 ?? 를 섞으면 문법 오류라서
  const resultsTab = await ev(tabNow)
  // D1 3단계 새 점검: "현재 검색 조건" 칸 (김경 결정 12/02) — 1280px 에서는 카드 오른쪽, 처음 요청 · 버튼이 칸 안에, 같은 줄이 두 번 나오지 않음
  ok(
    '[D1] 1280px: "현재 검색 조건" 칸(aside)이 카드 오른쪽 · 안에 "처음 요청: “모험”" + "다른 문장으로 검색", 요약 줄은 칸 안에만',
    await ev(`(() => { const a = document.querySelector('aside.results-conditions'); const card = document.querySelector('.card').getBoundingClientRect(); const r = a?.getBoundingClientRect()
      return !!a && document.getElementById(a.getAttribute('aria-labelledby'))?.textContent.trim() === '현재 검색 조건' && r.left >= card.right
        && a.querySelector('.results-query')?.textContent === '처음 요청: “모험”' && [...a.querySelectorAll('button')].some(b => b.textContent.includes('다른 문장으로 검색'))
        && document.querySelectorAll('.results-query').length === a.querySelectorAll('.results-query').length && !document.querySelector('.results-intro button') })()`),
  )

  const firstReason = (await texts('.card-reason'))[0]
  await ev(`document.querySelector('.card').click(), true`)
  ok('카드 → 상세 화면', await waitFor(`!!document.querySelector('.detail-title')`))
  ok('상세: 추천 이유 상자 = 카드의 이유', (await texts('.detail-reason p'))[0] === firstReason)
  // D1 4단계 새 점검: 시안처럼 ♡ 버튼이 추천 이유 상자 "아래" (화면 위치 · 읽는 순서 둘 다)
  ok(
    '[D1] 상세: ♡ 버튼이 "이 책을 추천한 이유" 상자 아래',
    await ev(`(() => { const r = document.querySelector('.detail-reason'), s = document.querySelector('.detail-save')
      return !!r && !!s && r.getBoundingClientRect().bottom <= s.getBoundingClientRect().top && !!(r.compareDocumentPosition(s) & Node.DOCUMENT_POSITION_FOLLOWING) })()`),
  )
  ok('상세: 저자 · 출판사 · ISBN 줄', /ISBN \d{13}/.test((await texts('.detail-meta'))[0] ?? ''))
  const links = await ev(`[...document.querySelectorAll('.holding-list a')].map(a => ({ href: a.href, target: a.target, rel: a.rel }))`)
  ok('상세: 도서관 링크는 https + 새 탭 + noopener noreferrer', links.length > 0 && links.every((l) => l.href.startsWith('https://') && l.target === '_blank' && l.rel === 'noopener noreferrer'), JSON.stringify(links))
  await shot('03_detail_1280')
  await clickText('.link-button', '결과로 돌아가기')
  ok('"← 결과로 돌아가기" → 결과 화면', await waitFor(`document.querySelectorAll('.card').length === 3`))
  await clickText('.link-button', '다시 검색')
  ok('"← 다시 검색" → 검색 화면, 문장 유지', await waitFor(`document.querySelector('#query')?.value === '모험'`))
  // D3 허락분(12/03, 표 A6): 결과 화면은 탭 표시 없음 (김경 결정 ④) → "나만의 도서관" = 내 서재 + aria-current → "책 찾기" = 홈 (문장 유지) + aria-current
  await clickText('.site-tab', '나만의 도서관')
  const libraryOk = await waitFor(`document.querySelector('h1')?.textContent === '내 서재' && ${tabNow} === '나만의 도서관'`)
  await clickText('.site-tab', '책 찾기')
  ok(
    '[D3] 탭: 결과 화면은 탭 표시 없음 → "나만의 도서관" = 내 서재(표시) → "책 찾기" = 홈(표시, 문장 "모험" 유지)',
    resultsTab === null && libraryOk && (await waitFor(`document.querySelector('#query')?.value === '모험' && ${tabNow} === '책 찾기'`)),
    String(resultsTab),
  )

  // L3 1단계 허락(11/25): 장르 "종교" 대신 설문으로 결과 없음
  // L5 허락분(11/26): 설문이 더는 거르지 않아 [샘플] 데이터로는 결과 없음이 안 나옴 → 이 한 번의 추천 응답만 빈 목록으로 바꿔치기 (백엔드는 그대로)
  //   (개발 서버 StrictMode 로 요청이 두 번 갈 수 있어서, 켜 둔 동안의 추천 POST 는 모두 빈 목록으로)
  const emptyRecommend = async (m) => {
    if (m.method !== 'Fetch.requestPaused') return
    const { requestId, request, responseHeaders } = m.params
    if (request.method !== 'POST') return send('Fetch.continueRequest', { requestId })
    await send('Fetch.fulfillRequest', { requestId, responseCode: 200, responseHeaders, body: Buffer.from('{"books":[]}', 'utf8').toString('base64') })
  }
  // L6-2 허락분(11/30, 표 #2): 설문 화면 → 머리말 "취향으로 찾기" 모달에서 SF 적용 → "책 추천받기"
  //   (검색 상자에 "모험"이 남아 있어 문장 + 취향 요청 → 추가 질문 없이 결과. 결과 없음 화면을 보는 뜻은 그대로)
  await openPrefsFromHeader()
  await pickChip('판타지·SF') // L8 허락분(11/30): 옛 장르 "SF" → 장르 버튼 "판타지·SF" (값만, 아래도 같음)
  await applyPrefs()
  eventHandlers.push(emptyRecommend)
  await send('Fetch.enable', { patterns: [{ urlPattern: '*/api/recommend', requestStage: 'Response' }] })
  await submitSearch()
  ok('[샘플] 취향 모달 "판타지·SF" 적용 → 책 추천받기 → (응답을 빈 목록으로 바꿔) 결과 없음 화면', await waitFor(`!!document.querySelector('.status-empty')`)) // L5 허락분(11/26) · L6-2 허락분(11/30)
  await send('Fetch.disable')
  eventHandlers.splice(eventHandlers.indexOf(emptyRecommend), 1)
  ok('결과 없음 문구', (await texts('.status-empty .status-title'))[0] === '조건에 맞는 숨은 책을 찾지 못했어요')
  await shot('04_empty_1280')
  // L3 1단계 허락(11/25): "장르 상관없이 다시 찾기" 대신 "취향 다시 고르기" → 조건을 바꾸면 다시 나온다는 같은 뜻
  // L5 허락분(11/26): 일본문학 → 한국문학(1권) 대신 SF → 로맨스(바꿔치기 없이 [샘플] 3권)
  // L6-2 허락분(11/30, 표 #3): 설문 화면 대신 홈 + 취향 모달 (고른 것 유지 → 로맨스로 바꾸면 다시 나온다는 뜻은 그대로)
  await clickText('.status-empty button', '취향 다시 고르기')
  const keptSf =
    (await waitFor(modalOpen)) && (await ev(`!!document.querySelector('.home-hero')`)) && JSON.stringify(await modalSummary()) === JSON.stringify(['1순위 · 판타지·SF'])
  await pickChip('판타지·SF')
  await pickChip('로맨스')
  await applyPrefs()
  await submitSearch()
  ok('"취향 다시 고르기" → 홈 + 취향 모달(고른 것 유지 "1순위 · 판타지·SF") → 로맨스로 바꿔 적용 · 추천받기 → 카드 3장', keptSf && (await waitFor(`document.querySelectorAll('.card').length === 3`))) // L5 허락분(11/26) · L6-2 허락분(11/30)
  await clickText('.site-tab', '책 찾기') // D3 허락분(12/03, 표 A7): 머리말 오른쪽 "책 찾기" 버튼 → 탭 "책 찾기" (같은 동작)
  // L6-2 허락분(11/30, 표 #4): 문장 "모험"과 함께 적용한 태그 "1순위 · 로맨스"도 그대로
  ok(
    '탭 "책 찾기" → 검색 화면, 문장 "모험" + 태그 "1순위 · 로맨스" 유지',
    (await waitFor(`document.querySelector('#query')?.value === '모험'`)) && JSON.stringify(await homeTags()) === JSON.stringify(['1순위 · 로맨스']),
    JSON.stringify(await homeTags()),
  ) // L3 1단계 허락(11/25): 장르 칸 확인만 뺌
  // L6-2: 아래 점검들은 "문장만" 검색이라, 적용한 취향을 비우려고 새로고침 (점검 아님, 1단계 계획. L3.2 부터 문장만도 바로 결과)
  await go(REAL)

  // 서버 연결 실패: 백엔드는 끄지 않고 브라우저만 오프라인으로
  const net = (offline) => send('Network.emulateNetworkConditions', { offline, latency: 0, downloadThroughput: -1, uploadThroughput: -1 })
  await net(true)
  await search('모험') // L3.2 허락분(12/04, 표 A1): 오프라인 → (판단 요청 없이) 결과 화면의 연결 실패 안내
  ok('연결 끊김 → "서버에 연결할 수 없어요"', await waitFor(`document.querySelector('.status-error .status-title')?.textContent === '서버에 연결할 수 없어요'`))
  ok('오류 상자 role="alert" + "다시 시도" 버튼', await ev(`document.querySelector('.status-error').getAttribute('role') === 'alert' && ${hasRetry}`))
  await shot('05_error_network_1280')
  await net(false)
  await clickText('.status-error button', '다시 시도')
  ok('연결 복구 후 "다시 시도" → 카드', await waitFor(`document.querySelectorAll('.card').length === 3`))

  // ===== 휴대폰 폭 375px (real) =====
  await viewport(375, 812)
  await go(REAL)
  await noHScroll('검색', 375)
  ok('375px: 검색 아이콘 숨김', (await ev(`getComputedStyle(document.querySelector('.searchbox-icon')).display`)) === 'none')
  ok('375px: 버튼이 입력칸 아래 (빈 줄 없음)', await ev(`(() => { const t = document.querySelector('#query').getBoundingClientRect(), b = document.querySelector('.searchbox button.primary').getBoundingClientRect(), box = document.querySelector('.searchbox').getBoundingClientRect(); return b.top >= t.bottom - 1 && t.top - box.top < 20 })()`))
  await shot('06_search_375')
  // D3 허락분(12/03, 표 A12): 탭 4개 한 줄 → 김경 결정 ③ 2줄 배치 (1줄 = 로고 + 회원 메뉴, 2줄 = 탭 2개 반반). 로고 32px 확인은 그대로
  ok(
    '[D3] 375px: 1줄 = 로고(왼) + 회원 메뉴(오른), 2줄 = 탭 2개가 같은 줄 · 로고 아래 · 화면 안, 로고는 32px 높이',
    await ev(`(() => { const t = [...document.querySelectorAll('.site-tab')].map(b => b.getBoundingClientRect()); const l = document.querySelector('.site-header .brand').getBoundingClientRect(); const n = document.querySelector('.site-header .site-nav').getBoundingClientRect()
      return t.length === 2 && Math.abs(t[0].top - t[1].top) < 1 && t.every(r => r.top >= Math.max(l.bottom, n.bottom) - 0.5 && r.left >= -0.5 && r.right <= 375.5)
        && Math.abs((l.top + l.bottom) / 2 - (n.top + n.bottom) / 2) < 4 && l.right <= n.left && Math.round(document.querySelector('.brand img').getBoundingClientRect().height) === 32 })()`),
  )
  // D3 3단계 새 점검 (375px): 예시 칩 묶음도 검색 상자 아래, 칩 3개 모두 화면 안 · 검색 상자와 겹치지 않음
  ok(
    '[D3] 375px: 예시 칩 묶음이 검색 상자 아래 · 칩 3개 모두 화면 안',
    await ev(`(() => { const f = document.querySelector('.search-form').getBoundingClientRect(); const c = [...document.querySelectorAll('.example-chips button.chip')].map(b => b.getBoundingClientRect())
      return c.length === 3 && c.every(r => r.top >= f.bottom - 0.5 && r.left >= -0.5 && r.right <= 375.5) })()`),
  )
  // D2 2단계 새 점검 (375px): 새 아이콘 높이 46px 그대로 · 헤더 로고와 메뉴가 겹치지 않고 화면 안
  //   (550px 이하에서는 원래 메뉴가 로고 "아래 줄"로 내려가는 디자인 → 옆/아래 어느 쪽이든 두 상자가 겹치지만 않으면 됨)
  // D3 허락분(12/03, 표 A13): 머리말 상자가 로고 · 탭 · 회원 메뉴 셋이 되어 → 세 상자가 서로 겹치지 않고 모두 화면 안 (폭은 인자로, 기본 375)
  const icon375 = await imgInfo('.home-hero .home-emblem')
  ok('[D2] 375px: 홈 아이콘 높이 46px 그대로 (불러와짐)', !!icon375 && icon375.loaded && icon375.h === 46, JSON.stringify(icon375))
  const headerFit = (width = 375) =>
    ev(`(() => { const box = (s) => { const r = document.querySelector(s).getBoundingClientRect(); return [r.left, r.right, r.top, r.bottom] }
      const b = { logo: box('.site-header .brand'), tabs: box('.site-header .site-tabs'), nav: box('.site-header .site-nav') }
      const apart = (p, q) => p[1] <= q[0] + 0.5 || q[1] <= p[0] + 0.5 || p[3] <= q[2] + 0.5 || q[3] <= p[2] + 0.5
      const inside = (p) => p[0] >= -0.5 && p[1] <= ${width} + 0.5
      const ok = apart(b.logo, b.tabs) && apart(b.logo, b.nav) && apart(b.tabs, b.nav) && Object.values(b).every(inside) && document.documentElement.scrollWidth <= ${width}
      return JSON.stringify({ ...Object.fromEntries(Object.entries(b).map(([k, v]) => [k, v.map(Math.round)])), ok }) })()`)
  const fitOut = await headerFit()
  ok('[D2] 375px (로그인 전): 헤더 로고 · 탭 · 회원 메뉴가 겹치지 않고 모두 화면 안', JSON.parse(fitOut).ok, fitOut)
  await search('모험') // L3.2 허락분(12/04, 표 A1): 추가 질문 없이 바로 결과
  await waitFor(`document.querySelectorAll('.card').length === 3`)
  await noHScroll('결과', 375)
  ok(
    '[D1] 375px: 제목 → "현재 검색 조건" 칸 → 카드 순서로 위에서 아래 (화면 순서 = 읽는 순서)',
    await ev(`(() => { const t = document.querySelector('.results-intro').getBoundingClientRect(), a = document.querySelector('.results-conditions').getBoundingClientRect(), c = document.querySelector('.card').getBoundingClientRect()
      return t.bottom <= a.top + 1 && a.bottom <= c.top + 1 && a.right <= 375 })()`),
  )
  await shot('07_results_375')
  await ev(`document.querySelector('.card').click(), true`)
  await waitFor(`!!document.querySelector('.detail-title')`)
  await noHScroll('상세', 375)
  ok('375px: 상세 표지가 정보 위에', await ev(`document.querySelector('.detail-cover').getBoundingClientRect().bottom <= document.querySelector('.detail-title').getBoundingClientRect().top`))
  await shot('08_detail_375')
  await go(REAL)
  await search('https://example.com/a-very-long-url-without-any-spaces-' + 'x'.repeat(120)) // L3.2 허락분(12/04, 표 A1): 추가 질문 없이 바로 결과
  await waitFor(`!!document.querySelector('.results-query')`)
  await noHScroll('긴 URL 검색 문장', 375)
  await shot('09_long_url_375')

  // ===== 가짜 데이터 (mock) =====
  await viewport(1280)
  for (let i = 0; i < 60 && !(await reachable(MOCK)); i++) await sleep(300)
  await go(MOCK + '?mock_delay=3000')
  ok('mock 모드: 노란 안내 띠가 머리말 위에', await ev(`(() => { const b = document.querySelector('.mode-banner'); return !!b && b.getBoundingClientRect().bottom <= document.querySelector('.site-header').getBoundingClientRect().top + 1 })()`))
  await search('모험') // L3.2 허락분(12/04, 표 A1): 추가 질문 없이 바로 결과
  ok('?mock_delay: 로딩 화면 (스피너 + 카드 스켈레톤 5개)', await waitFor(`!!document.querySelector('.status-loading .spinner') && document.querySelectorAll('.skeleton-card').length === 5`))
  ok('로딩 role="status" aria-live="polite"', await ev(`(() => { const s = document.querySelector('.status-loading'); return s.getAttribute('role') === 'status' && s.getAttribute('aria-live') === 'polite' })()`))
  await shot('10_loading_1280')
  await send('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-reduced-motion', value: 'reduce' }] })
  ok('움직임 줄이기: 스피너·스켈레톤 멈춤', await ev(`getComputedStyle(document.querySelector('.spinner')).animationName === 'none' && getComputedStyle(document.querySelector('.skeleton')).animationName === 'none'`))
  await send('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-reduced-motion', value: 'no-preference' }] })
  await waitFor(`document.querySelectorAll('.card').length > 0`, 6000)
  await ev(`document.querySelector('.card').click(), true`)
  ok('?mock_delay: 상세 로딩 스켈레톤', await waitFor(`!!document.querySelector('.skeleton-detail')`))
  await shot('11_detail_loading_1280')
  await waitFor(`!!document.querySelector('.detail-title')`, 6000)
  const holdings = await texts('.holding-list li')
  ok('mock: http 홈페이지 → "(홈페이지 링크 없음)"', holdings.some((t) => t.includes('(홈페이지 링크 없음)')), JSON.stringify(holdings))

  // L6 새 점검 (김경 요청 11/29, 결정기록 L6 ④): 홈페이지 · 주소가 빈 글자("")인 도서관 = 실데이터 마포중앙도서관과 같은 모양
  //   mock 의 [샘플] 사아도서관(SAMPLE004)이 「바다로 간 고양이」를 소장 → 상세에서 링크(a) 없이 이름 + "(홈페이지 링크 없음)"
  await go(MOCK)
  await search('모험')
  await waitFor(`document.querySelectorAll('.card').length > 0`)
  // L9 새 점검: mock 의 [샘플] 책은 해시태그가 빈 목록 → 카드에 해시태그 줄을 그리지 않음 (줄 자리 · "#" 글자 없음)
  const mockTags = await ev(`({ cards: document.querySelectorAll('.card').length, rows: document.querySelectorAll('.card-tags').length, hash: [...document.querySelectorAll('.card')].some(c => c.textContent.includes('#')) })`)
  ok('[L9] mock: [샘플] 책은 해시태그가 빈 목록 → 카드에 해시태그 줄 없음', mockTags.cards > 0 && mockTags.rows === 0 && !mockTags.hash, JSON.stringify(mockTags))
  await ev(`[...document.querySelectorAll('.card')].find(c => c.textContent.includes('[샘플] 바다로 간 고양이'))?.click(), true`)
  await waitFor(`document.querySelectorAll('.holding-list li').length > 0`)
  const emptyHome = await ev(`(() => { const li = [...document.querySelectorAll('.holding-list li')].find(l => l.textContent.includes('[샘플] 사아도서관')); return li ? { text: li.textContent.trim(), links: li.querySelectorAll('a').length, emptyHref: document.querySelectorAll('.holding-list a[href=""]').length } : null })()`)
  ok(
    '[L6] mock: 홈페이지가 빈 글자인 도서관 → 링크(a) 없이 "[샘플] 사아도서관 … (홈페이지 링크 없음)", 빈 href 링크 없음',
    !!emptyHome && emptyHome.links === 0 && emptyHome.emptyHref === 0 && emptyHome.text.includes('(홈페이지 링크 없음)'),
    JSON.stringify(emptyHome),
  )

  await go(MOCK + '?mock_fail=validation')
  await search('모험') // L3.2 허락분(12/04, 표 A1): 추가 질문 없이 바로 결과
  ok('?mock_fail=validation → "입력한 내용을 확인해 주세요"', await waitFor(`document.querySelector('.status-error .status-title')?.textContent === '입력한 내용을 확인해 주세요'`))
  ok('입력 오류에는 "다시 시도" 없음', !(await ev(hasRetry)))
  await shot('12_error_validation_1280')

  await go(MOCK + '?mock_fail=not_found')
  await search('모험') // L3.2 허락분(12/04, 표 A1): 추가 질문 없이 바로 결과
  await waitFor(`document.querySelectorAll('.card').length > 0`)
  await ev(`document.querySelector('.card').click(), true`)
  const notFound = await waitFor(`document.querySelector('.status-error .status-title')?.textContent === '책 정보를 찾을 수 없어요'`)
  ok('?mock_fail=not_found → "책 정보를 찾을 수 없어요", 다시 시도 없음', notFound && !(await ev(hasRetry)))

  await go(MOCK + '?mock_fail=server')
  await search('모험') // L3.2 허락분(12/04, 표 A1): 서버 오류 → (판단 요청 없이) 결과 화면의 오류 안내
  const serverErr = await waitFor(`document.querySelector('.status-error .status-title')?.textContent === '일시적인 오류가 생겼어요'`)
  ok('?mock_fail=server → "일시적인 오류가 생겼어요" + 다시 시도', serverErr && (await ev(hasRetry)))
  ok('오류 화면에 서버 내부 내용 없음 (Error, Traceback, 500, stack)', await ev(`!/Error|Traceback|500|stack/i.test(document.querySelector('.status-error').textContent)`))

  // ----- L3 3단계에서 새로 추가 (위의 기존 점검은 그대로): 시간 초과 (?mock_fail=timeout, 추천 요청만) -----
  const TIMEOUT_TITLE = '시간이 너무 오래 걸렸어요'
  const isTimeoutShown = `document.querySelector('.status-error .status-title')?.textContent === ${JSON.stringify(TIMEOUT_TITLE)}`
  await go(MOCK + '?mock_fail=timeout')
  await search('모험') // (L3 3단계 점검) 시간 초과는 추천에만 · L3.2 허락분(표 A1): 바로 결과
  ok(
    '[L3] ?mock_fail=timeout → "시간이 너무 오래 걸렸어요" + 설명 + 다시 시도 (role=alert)',
    (await waitFor(isTimeoutShown)) &&
      (await ev(`document.querySelector('.status-error .status-desc')?.textContent === '책을 찾는 데 시간이 너무 오래 걸렸어요. 다시 시도해 주세요.' && document.querySelector('.status-error').getAttribute('role') === 'alert' && ${hasRetry}`)),
  )
  ok('[L3] 시간 초과 화면에 내부 내용 없음 (Error, timeout, ECONNABORTED, 10000)', await ev(`!/Error|timeout|ECONNABORTED|10000/i.test(document.querySelector('.status-error').textContent)`))
  await clickText('.status-error button', '다시 시도')
  const retriedLoading = await waitFor(`!!document.querySelector('.status-loading')`, 3000)
  ok(
    '[L3] 시간 초과에서 다시 시도 → 다시 요청(로딩) 후 같은 안내, 검색 문장 "모험" 그대로',
    retriedLoading && (await waitFor(isTimeoutShown)) && (await texts('.results-query strong'))[0] === '모험',
  )
  await shot('14_error_timeout_1280')

  // ----- L3 4단계에서 새로 추가 (위의 기존 점검은 그대로): 로딩 보완 -----
  //   질문이 나오지 않는 문장으로 확인 (5단계에서 추가 질문 화면이 생겨도 바로 결과 로딩으로 감. L3.2 부터는 모든 문장이 바로 결과)
  const NO_QUESTION_QUERY = '마음이 편안해지는 성장 소설'
  const LOADING_GUIDE = '말씀해 주신 취향에 맞는 책을 살펴보고 있어요. 추천할 책을 찾으면 바로 보여드릴게요.'
  const LOADING_SLOW = '조금 더 시간이 걸리고 있어요. 결과가 준비되면 바로 보여드릴게요.'
  const slowShown = `[...document.querySelectorAll('.status-loading[role=status] .loading-slow')].some(p => p.textContent === ${JSON.stringify(LOADING_SLOW)})`
  await go(MOCK + '?mock_delay=7000')
  await search(NO_QUESTION_QUERY) // (L3 4단계 점검) 질문 없이 바로 결과 로딩 (L3.2: 이제 모든 문장이 그렇다)
  const loadingStart = Date.now()
  await waitFor(`!!document.querySelector('.status-loading .loading-bar')`)
  ok(
    '[L3] 추천 로딩: 스피너·스켈레톤 5개 그대로 + 움직이는 로딩바(aria-hidden, 진행률 숫자 없음)',
    await ev(`(() => { const bar = document.querySelector('.status-loading .loading-bar'); return !!document.querySelector('.status-loading .spinner') && document.querySelectorAll('.skeleton-card').length === 5
      && bar.getAttribute('aria-hidden') === 'true' && !document.querySelector('[role=progressbar], [aria-valuenow]') && !/%/.test(document.querySelector('.status-loading').textContent)
      && getComputedStyle(document.querySelector('.loading-bar-fill')).animationName === 'loading-slide' })()`),
  )
  ok(
    '[L3] 추천 로딩: 안내 문장이 role="status" aria-live="polite" 상자 안에',
    await ev(`(() => { const s = document.querySelector('.status-loading'); return s.getAttribute('role') === 'status' && s.getAttribute('aria-live') === 'polite' && s.querySelector('.loading-desc')?.textContent === ${JSON.stringify(LOADING_GUIDE)} })()`),
  )
  ok('[L3] 5초 전에는 지연 안내 없음', !(await ev(slowShown)))
  await send('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-reduced-motion', value: 'reduce' }] })
  ok('[L3] 움직임 줄이기: 로딩바도 멈춤', (await ev(`getComputedStyle(document.querySelector('.loading-bar-fill')).animationName`)) === 'none')
  await send('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-reduced-motion', value: 'no-preference' }] })
  await sleep(Math.max(0, 5600 - (Date.now() - loadingStart)))
  ok(
    '[L3] 5초가 지나면 지연 안내 (같은 role="status" 상자 안, 오류 상자 아님)',
    (await ev(slowShown)) && !(await ev(`!!document.querySelector('.status-error, [role=alert]')`)),
  )
  await shot('15_loading_slow_1280')
  ok(
    '[L3] 7초 뒤 결과가 오면 로딩·지연 안내가 사라지고 카드',
    (await waitFor(`document.querySelectorAll('.card').length > 0`, 6000)) && !(await ev(`!!document.querySelector('.status-loading')`)),
  )
  // 다시 시도하면 5초를 처음부터 다시 잰다 (6초 뒤 시간 초과 → 다시 시도 → 바로는 지연 안내 없음)
  await go(MOCK + '?mock_delay=6000&mock_fail=timeout')
  await search(NO_QUESTION_QUERY) // (L3 4단계 점검) 질문 없이 바로 결과 로딩 (L3.2: 이제 모든 문장이 그렇다)
  await waitFor(isTimeoutShown, 9000)
  await clickText('.status-error button', '다시 시도')
  await waitFor(`!!document.querySelector('.status-loading')`, 3000)
  await sleep(1000)
  ok('[L3] 다시 시도하면 지연 안내는 처음부터 (1초 뒤에는 없음)', (await ev(`!!document.querySelector('.status-loading')`)) && !(await ev(slowShown)))

  // 검색 버튼을 빠르게 두 번 눌러도 결과 화면은 한 번만 열림 (실제 백엔드, 보내는 요청 수를 셈)
  //   "결과 화면이 한 번만 열림" = 결과 화면이 보내는 요청 수가 한 번 눌렀을 때와 같음
  //   개발 서버는 React StrictMode 때문에 결과 화면의 요청이 일부러 두 번 갈 수 있어서(첫 응답은 버림),
  //   "1번"이 아니라 "한 번 눌렀을 때와 같은 수"로 비교한다
  //   ⚠️ 이 점검은 검색 화면의 중복 방지 코드(SearchPage.tsx)를 시험하지 못한다.
  //      첫 클릭에서 React 가 바로 결과 화면으로 바꿔 두 번째 클릭이 닿을 버튼이 없기 때문 (중복 방지 코드를 빼고 돌려도 통과함, 11/26 확인).
  //      "요청 중 두 번 누르기"를 진짜로 잡는 점검은 같은 화면에 머무는 5단계 "다음" · 6단계 "이 취향으로 추천 보기"에서 만든다
  const sentPosts = []
  const countPosts = (m) => {
    if (m.method === 'Network.requestWillBeSent' && m.params.request.method === 'POST' && /\/api\/(recommend|preferences\/clarify)$/.test(m.params.request.url)) sentPosts.push(m.params.request.url)
  }
  async function countSearchPosts(clicks) {
    await go(REAL)
    await setValue('#query', NO_QUESTION_QUERY)
    sentPosts.length = 0
    eventHandlers.push(countPosts)
    await ev(`(() => { const b = document.querySelector('.searchbox button.primary'); for (let i = 0; i < ${clicks}; i++) b.click(); return true })()`)
    await waitFor(`document.querySelectorAll('.card').length > 0`)
    await sleep(500)
    eventHandlers.splice(eventHandlers.indexOf(countPosts), 1)
    return [...sentPosts]
  }
  const oneClick = await countSearchPosts(1)
  const twoClicks = await countSearchPosts(2)
  ok(
    '[L3] 검색 버튼을 두 번 눌러도 결과 화면은 한 번만 열림 (real, 요청 수가 한 번 누를 때와 같음)',
    oneClick.length > 0 && twoClicks.length === oneClick.length,
    `1번: ${oneClick.length}개, 2번: ${twoClicks.length}개`,
  )

  // ----- L3 5단계 추가 질문 화면 점검 → L3.2 허락분(12/04, 표 B1~B19): 추가 질문 화면이 없어져 화면 점검 19개를 지움 (김경 허락, PM P0) -----
  //   지운 점검: 질문 1 · 질문 화면(초점 · fieldset · 체크박스 · 직접 입력) · 빈 "다음" · 질문 2 · 질문 2에서 이전 · 다시 다음 · 앞 답 바꾸기 ·
  //     질문 2번 → 결과 요약 · 소재 1번만 · "잘 모르겠어요" 두 번 · "지금 바로 추천받기" · 첫 질문에서 이전 · 판단 실패 안내 · 판단 실패 다시 시도 ·
  //     "질문 없이 추천받기" · 키보드만으로 · 375px 가로 스크롤 · (real) 선택지 표시 글자 · (real) "다음" 두 번 눌러도 판단 1번
  //   (사진 16_results_with_answers_1280 · 17_clarify_375 도 함께 없어짐. 되돌릴 때는 태그 v15.0-design-d4 의 이 묶음)
  //   "추가로 고른 취향" 요약 줄은 아래 [L3][구글 복귀] 상세에서 간 저장 값(추가 질문 답 포함) 점검이 계속 확인한다
  const FUNNY = '재미있는 책 추천해 줘' // 예전에는 추가 질문(스토리 → 소재)이 2번 나오던 모호한 문장
  const answersLine = () => ev(`document.querySelector('.results-answers')?.textContent ?? null`)
  /** 키보드 한 번 누르기 (CDP 로 진짜 키 입력). Enter 의 글자는 코드 번호로 만든다 */
  //   L6-2 2단계: 취향 모달 점검에 쓰는 방향키 · Home · End · Esc 추가 (기존 키는 그대로)
  const KEYS = {
    Tab: ['Tab', 9, null], Space: [' ', 32, ' '], Enter: ['Enter', 13, String.fromCharCode(13)],
    ArrowRight: ['ArrowRight', 39, null], ArrowLeft: ['ArrowLeft', 37, null], Home: ['Home', 36, null], End: ['End', 35, null], Escape: ['Escape', 27, null],
  }
  async function press(name) {
    const [key, code, text] = KEYS[name]
    await send('Input.dispatchKeyEvent', { type: 'keyDown', key, code: name, windowsVirtualKeyCode: code, ...(text ? { text } : {}) })
    await send('Input.dispatchKeyEvent', { type: 'keyUp', key, code: name, windowsVirtualKeyCode: code })
    await sleep(60)
  }
  /** L3.2: 결과(카드)가 나올 때까지 지켜보며, 그 사이 추가 질문 화면(.clarify)이 한 번이라도 보였는지 */
  async function watchUntilCards() {
    let sawClarifyScreen = false
    for (const t0 = Date.now(); Date.now() - t0 < 8000; ) {
      if (await ev(`!!document.querySelector('.clarify')`)) sawClarifyScreen = true
      if (await ev(`document.querySelectorAll('.card').length > 0`)) break
      await sleep(50)
    }
    return { sawClarifyScreen, cards: await ev(`document.querySelectorAll('.card').length`) }
  }

  // L3.2 허락분(12/04, 표 A2): 옛 점검 "[L3] '마음이 편안해지는 성장 소설' → 질문 없이 바로 결과 (0번, 요약 줄 없음)"
  //   → 예전에 질문이 2번 나오던 문장으로도 질문 화면 없이 바로 결과 (질문 0번 · 요약 줄 없음이라는 뜻은 그대로)
  await go(MOCK)
  await setValue('#query', FUNNY)
  await ev(`document.querySelector('.searchbox button.primary').click(), true`)
  const a2 = await watchUntilCards()
  ok(
    '[L3.2] (mock) 문장만("재미있는 책 추천해 줘" — 예전엔 질문 2번) 버튼 → 추가 질문 화면 없이 바로 결과, "처음 요청" 그대로 · "추가로 고른 취향" 줄 없음',
    !a2.sawClarifyScreen && a2.cards > 0 && (await texts('.results-query strong'))[0] === FUNNY && (await answersLine()) === null,
    JSON.stringify({ ...a2, answers: await answersLine() }),
  )

  // L3.2 새 점검 3: (mock) 문장만 + Enter(L3.1) → 버튼과 같이 추가 질문 화면 없이 결과
  await go(MOCK)
  await setValue('#query', FUNNY)
  await ev(`(() => { const q = document.querySelector('#query'); q.focus(); q.setSelectionRange(q.value.length, q.value.length); return true })()`)
  await press('Enter')
  const n3 = await watchUntilCards()
  ok(
    '[L3.2] (mock) 문장만 + Enter → 추가 질문 화면 없이 결과 (보낸 문장 그대로)',
    !n3.sawClarifyScreen && n3.cards > 0 && (await texts('.results-query strong'))[0] === FUNNY,
    JSON.stringify(n3),
  )

  // ----- L3 6단계 설문 점검 → L6-2 허락분(11/30, 1단계 표 #5~#25): 같은 것을 확인하는 취향 모달 점검으로 바꿈 (21개 → 21개) -----
  //   설문 화면(SurveyPage)은 L6-2 3단계에서 없어짐 → 검색 상자 "취향 선택" · 머리말 "취향으로 찾기"의 모달에서 확인. 줄마다 표 번호
  const preferencesLine = () => ev(`document.querySelector('.results-preferences')?.textContent ?? null`)
  const focusIsPrefsButton = `document.activeElement === document.querySelector('.searchbox .prefs-open')`

  await go(MOCK)
  await openPrefs()
  // #5 (옛: 홈 설문 버튼 → 설문 화면 제목 · 설명, 헤더 aria-current)
  // D1 허락분(12/02, 표 #3): 머리말 "취향으로 찾기" → 메뉴 탭 "나의 취향" (aria-haspopup=dialog · aria-current 없음 확인은 그대로)
  // D3 허락분(12/03, 표 A9): 탭 "나의 취향"이 없어져 → 모달을 여는 검색 상자 "취향 선택"의 aria-haspopup=dialog · aria-current 없음 (모달 본문 확인 그대로)
  ok(
    '[L6-2] 검색 상자 "취향 선택" → 취향 모달(<dialog>, :modal): 제목 · 설명은 설문 문구 그대로, "취향 선택"은 aria-haspopup=dialog',
    await ev(`(() => { const d = document.querySelector('${MODAL}'); const h = document.querySelector('.searchbox .prefs-open'); return !!d && d.tagName === 'DIALOG' && d.matches(':modal') && d.querySelector('h2').textContent === '어떤 책을 찾고 있나요?' && d.querySelector('.pref-modal-desc').textContent === '끌리는 것을 골라 주세요. 여러 개 골라도 돼요.' && h?.getAttribute('aria-haspopup') === 'dialog' && !h.hasAttribute('aria-current') })()`),
  )
  // #6 (옛: 3묶음 fieldset/legend, 체크박스 14·9·16)
  // L8 허락분(11/30): 탭 "장르 · 스토리 · 소재", 체크박스 7 · 11 · 12개, "더보기" 없음 (결정기록 L8 ⑩)
  const chipCounts = []
  for (const tab of ['장르', '스토리', '소재']) {
    await clickTab(tab)
    chipCounts.push(await ev(`document.querySelectorAll('${MODAL} .choice-chip input[type=checkbox]').length`))
  }
  ok(
    '[L6-2] 탭 3개(role=tab) "장르 · 스토리 · 소재", 체크박스 7 · 11 · 12개 (L8: "더보기" 없이 모두 보임)',
    JSON.stringify((await modalTabs()).map((t) => t.name)) === JSON.stringify(['장르', '스토리', '소재']) &&
      JSON.stringify(chipCounts) === JSON.stringify([7, 11, 12]) && (await moreButton()) === null,
    JSON.stringify(chipCounts),
  )
  // #7 (L6 새 점검: 분위기 · 주제 칩은 서버 ID 가 아니라 표시 글자, 설문 v3 원본 순서)
  // L8 허락분(11/30): 스토리 11 · 소재 12 버튼 글자 · CSV 순서 (backend/app/preferences.py 와 같은 글자)
  // L8.1 허락분(12/04, U1): 스토리 둘째 글자 "사랑·연애" → "만남·연애·이별" (PM 표시명 변경, ID SB02 그대로)
  const STORIES_11 = ['성장·인생', '만남·연애·이별', '관계·갈등', '사건·범죄', '판타지·모험', '경험·실화', '따뜻하고 편안한 분위기', '즐겁고 설레는 분위기', '슬프고 감성적인 분위기', '긴장감 있고 어두운 분위기', '비판적 이야기']
  const MATERIALS_12 = ['사랑·연애', '가족·인간관계', '자아·심리', '일상·취미·생활', '추리·범죄 소재', '판타지·초자연적 존재', '과학·미래사회', '사회문제·가치관', '역사·시대적 배경', '공간·생활 배경', '인물·직업', '기타 관심 소재']
  const topicLabels = await modalChips() // 소재 탭
  await clickTab('스토리')
  const moodLabels = await modalChips()
  ok(
    '[L6] 스토리 11개 · 소재 12개: 버튼 ID 가 아니라 표시 글자 · CSV 순서 — L6-2: 모달 탭 안 (L8 허락분)',
    JSON.stringify(moodLabels) === JSON.stringify(STORIES_11) && JSON.stringify(topicLabels) === JSON.stringify(MATERIALS_12),
    JSON.stringify([moodLabels, topicLabels]),
  )
  // ----- L8.1 새 점검(12/04): 스토리 SB02 표시명 "만남·연애·이별", 소재 MB01 "사랑·연애" 그대로 (mock, 고르지 않고 글자만) -----
  const countOf = (list, text) => list.filter((x) => x === text).length
  ok(
    '[L8.1] 취향 창 스토리 탭 둘째 버튼 "만남·연애·이별"(옛 "사랑·연애" 없음) · 소재 탭 첫 버튼 "사랑·연애" 그대로("만남·연애·이별" 없음)',
    moodLabels[1] === '만남·연애·이별' && countOf(moodLabels, '만남·연애·이별') === 1 && countOf(moodLabels, '사랑·연애') === 0 &&
      topicLabels[0] === '사랑·연애' && countOf(topicLabels, '사랑·연애') === 1 && countOf(topicLabels, '만남·연애·이별') === 0,
    JSON.stringify([moodLabels.slice(0, 3), topicLabels.slice(0, 3)]),
  )
  await shot('L8_1_story_tab_1280') // 스토리 탭 (지금 열린 탭)
  // #8 (L5: 장르 14개가 서버와 글자 하나까지 같은 순서)
  // L8 허락분(11/30): 장르 버튼 7개
  const GENRES_7 = ['로맨스', '추리·스릴러', '판타지·SF', '역사·시대물', '일반 문학', '에세이', '기타 문학 형식']
  await clickTab('장르')
  const genreLabels = await modalChips()
  ok('[L5] 장르 7개: 서버와 같은 글자 · 같은 순서 — L6-2: 모달 "장르" 탭 (L8 허락분)', JSON.stringify(genreLabels) === JSON.stringify(GENRES_7), JSON.stringify(genreLabels))
  // #9 (옛: 0개 → 추천 보기 · 초기화 막힘 + "하나 이상 골라 주세요.") → 모달 0개 + 홈은 문장 · 취향 둘 다 없으면 막힘
  const footer0 = await modalFooter()
  await press('Escape')
  await waitFor(modalClosed)
  await setValue('#query', '')
  ok(
    '[L6-2] 아무것도 안 고름 → 모달 "0개 골랐어요" · "취향 적용하기 (0)" · 선택 초기화 막힘, 홈은 문장 · 취향 둘 다 없으면 "책 추천받기" 막힘',
    footer0.count === '0개 골랐어요' && footer0.apply === '취향 적용하기 (0)' && footer0.reset === true && footer0.summary.length === 0 &&
      (await ev(`document.querySelector('.searchbox button.primary').disabled`)),
    JSON.stringify(footer0),
  )
  // #10 (L6: 장르 없이 분위기 · 주제만 → 됨) — L8 허락분: 스토리 · 소재 버튼으로
  await openPrefs()
  await pickInTab('스토리', ['따뜻하고 편안한 분위기'])
  await pickInTab('소재', ['가족·인간관계'])
  const footer2 = await modalFooter()
  await applyPrefs()
  ok(
    '[L6] 장르 없이 스토리 · 소재만 2개 → "2개 골랐어요", 적용하면 홈 "취향 수정 (2)" + 문장 없이도 "책 추천받기" 켜짐',
    footer2.count === '2개 골랐어요' && footer2.apply === '취향 적용하기 (2)' && (await prefsButton()) === '취향 수정 (2)' &&
      (await ev(`document.querySelector('#query').value === '' && !document.querySelector('.searchbox button.primary').disabled`)),
    JSON.stringify([footer2, await prefsButton()]),
  )
  // 비우고 시작 (점검 아님): 모달에서 선택 초기화 → 0개 적용
  await openPrefs()
  await clickText(`${MODAL} .pref-modal-footer button`, '선택 초기화')
  await applyPrefs()

  // #11~#13 (L6: 분위기 · 주제도 3개까지, 4번째는 안 골라지고 그 탭 아래 안내)
  // L8 허락분(11/30): 스토리 · 소재 버튼 글자, 안내 "스토리는 · 소재는 3개까지" (서버 422 문구와 같은 말)
  await openPrefs()
  await pickInTab('스토리', ['따뜻하고 편안한 분위기', '즐겁고 설레는 분위기', '슬프고 감성적인 분위기'])
  await pickChip('긴장감 있고 어두운 분위기')
  ok(
    '[L6] 4번째 스토리를 누르면 안 골라지고 "스토리는 3개까지 고를 수 있어요" (role=status), 3개는 그대로 — L6-2: 모달 탭',
    JSON.stringify(await modalChecked()) === JSON.stringify(['따뜻하고 편안한 분위기', '즐겁고 설레는 분위기', '슬프고 감성적인 분위기']) &&
      JSON.stringify(await modalLimit()) === JSON.stringify(['스토리는 3개까지 고를 수 있어요', 'status']),
    JSON.stringify([await modalChecked(), await modalLimit()]),
  )
  await pickInTab('소재', ['사랑·연애', '가족·인간관계', '과학·미래사회'])
  await pickChip('기타 관심 소재')
  const topicLimit = await modalLimit()
  const topicChecked = await modalChecked()
  await clickTab('스토리')
  const moodLimitAfter = await modalLimit()
  ok(
    '[L6] 4번째 소재를 누르면 안 골라지고 "소재는 3개까지 고를 수 있어요", 스토리 안내는 사라짐, "6개 골랐어요" — L6-2: 모달 탭',
    JSON.stringify(topicLimit) === JSON.stringify(['소재는 3개까지 고를 수 있어요', 'status']) && !topicChecked.includes('기타 관심 소재') &&
      moodLimitAfter?.[0] === '' && (await modalFooter()).count === '6개 골랐어요',
    JSON.stringify([topicLimit, topicChecked, moodLimitAfter]),
  )
  await pickChip('슬프고 감성적인 분위기') // 하나 빼면
  await pickChip('긴장감 있고 어두운 분위기') // 다시 고를 수 있음
  ok('[L6] 스토리 하나를 빼면 다시 고를 수 있음 — L6-2: 모달 탭', (await modalChecked()).includes('긴장감 있고 어두운 분위기') && (await modalLimit())?.[0] === '')
  // #14 · #15 (L3: 2개 고름 / 선택 초기화)
  await clickText(`${MODAL} .pref-modal-footer button`, '선택 초기화')
  await pickInTab('장르', ['로맨스', '판타지·SF'])
  const footer2b = await modalFooter()
  ok(
    '[L3] 2개 고름 → "2개 골랐어요", "취향 적용하기 (2)", 선택 초기화 켜짐, 탭에 "2개 고름" — L6-2: 모달',
    footer2b.count === '2개 골랐어요' && footer2b.apply === '취향 적용하기 (2)' && footer2b.reset === false && (await modalTabs())[0].count === '2개 고름',
    JSON.stringify(footer2b),
  )
  await clickText(`${MODAL} .pref-modal-footer button`, '선택 초기화')
  ok(
    '[L3] "선택 초기화" → 0개, 체크 모두 해제 — L6-2: 모달',
    JSON.stringify(await modalChecked()) === '[]' && (await modalFooter()).count === '0개 골랐어요' && (await modalFooter()).summary.length === 0,
  )

  // #16~#19 (L5: 장르 순위 · 3개 제한 · 빼면 당겨짐) — L8 허락분: 문학 비평·작법 → 기타 문학 형식, SF → 판타지·SF
  //   (누르는 순서가 화면 순서와 다르다는 뜻은 그대로: 추리·스릴러(2번째) → 로맨스(1번째) → 기타 문학 형식(7번째))
  for (const label of ['추리·스릴러', '로맨스', '기타 문학 형식']) await pickChip(label)
  ok(
    '[L5] 장르 3개: 누른 순서대로 "1순위 / 2순위 / 3순위" 표시 (화면 순서가 아니라 누른 순서) — L6-2: 모달',
    JSON.stringify(await modalRanks()) === JSON.stringify([['추리·스릴러', '1순위'], ['로맨스', '2순위'], ['기타 문학 형식', '3순위']]) && (await modalLimit())?.[0] === '',
    JSON.stringify(await modalRanks()),
  )
  await shot('22_prefs_genres3_1280')
  await pickChip('판타지·SF')
  ok(
    '[L5] 4번째 장르를 누르면 안 골라지고 "장르는 3개까지 고를 수 있어요" (role=status), 순위는 그대로 — L6-2: 모달',
    !(await modalChecked()).includes('판타지·SF') && JSON.stringify(await modalLimit()) === JSON.stringify(['장르는 3개까지 고를 수 있어요', 'status']) &&
      JSON.stringify(await modalRanks()) === JSON.stringify([['추리·스릴러', '1순위'], ['로맨스', '2순위'], ['기타 문학 형식', '3순위']]),
    JSON.stringify(await modalLimit()),
  )
  await shot('23_prefs_genre_limit_1280')
  await pickChip('추리·스릴러')
  ok(
    '[L5] 1순위를 빼면 뒤 순위가 당겨짐 (로맨스 1순위 · 기타 문학 형식 2순위), 제한 안내 사라짐 — L6-2: 모달',
    JSON.stringify(await modalRanks()) === JSON.stringify([['로맨스', '1순위'], ['기타 문학 형식', '2순위']]) && (await modalLimit())?.[0] === '',
    JSON.stringify(await modalRanks()),
  )
  await pickChip('판타지·SF')
  ok('[L5] 뺀 뒤에는 다시 고를 수 있고 맨 뒤 순위 (판타지·SF 3순위) — L6-2: 모달', JSON.stringify(await modalRanks()) === JSON.stringify([['로맨스', '1순위'], ['기타 문학 형식', '2순위'], ['판타지·SF', '3순위']]))
  await press('Escape') // 적용하지 않고 닫음
  await waitFor(modalClosed)

  // #20 (L3: 다른 화면에 갔다 와도 고른 것 유지) → 적용 → 다른 화면 → 머리말 "취향으로 찾기" → 홈 + 모달, 그대로
  await openPrefs()
  await pickChip('로맨스')
  await pickChip('판타지·SF')
  await applyPrefs()
  await clickText('.site-tab', '나만의 도서관') // D1 허락분(12/02, 표 #4): "내 책장" → "내 서재". D3 허락분(12/03, 표 A10): 탭 "나만의 도서관"
  await waitFor(`!document.querySelector('.home-hero')`)
  await openPrefsFromHeader()
  ok(
    // D1 허락분(12/02, 표 #3 · #4): 이름만 "내 서재" · 탭 "나의 취향" (확인하는 동작은 그대로)
    // D3 허락분(12/03, 표 A10): 여는 길만 탭 "책 찾기" → "취향 선택" (확인하는 동작은 그대로)
    '[L3] 다른 화면에 갔다 와도 고른 것 유지 (앱이 켜져 있는 동안) — L6-2: 내 서재에서 탭 "책 찾기" → "취향 수정" → 모달, 적용한 것 그대로',
    (await ev(`!!document.querySelector('.home-hero')`)) && JSON.stringify(await modalSummary()) === JSON.stringify(['1순위 · 로맨스', '2순위 · 판타지·SF']),
    JSON.stringify(await modalSummary()),
  )
  // #21 (L3: 새로고침하면 사라짐)
  await go(MOCK) // 새로고침
  const tagsAfterReload = await homeTags()
  const buttonAfterReload = await prefsButton()
  await openPrefsFromHeader()
  ok(
    '[L3] 새로고침하면 고른 것이 사라짐 (저장하지 않음) — L6-2: 태그 없음 · "취향 선택" · 모달 0개',
    tagsAfterReload.length === 0 && buttonAfterReload === '취향 선택' && (await modalFooter()).count === '0개 골랐어요',
    JSON.stringify([tagsAfterReload, buttonAfterReload]),
  )
  // #22 (L3: 설문 → 결과, 추가 질문 없음) → 취향만 적용 → "책 추천받기" → 질문 없이 결과
  // L8 허락분(11/30): 성장·가족 → 일반 문학, 따뜻하고 위로되는 → 스토리 버튼 (요약에는 "스토리 · " 붙음, 결정기록 L8 ②)
  await pickInTab('장르', ['일반 문학', '로맨스'])
  await pickInTab('스토리', ['따뜻하고 편안한 분위기'])
  await applyPrefs()
  await submitSearch()
  ok(
    '[L3] 취향만 → 결과 (추가 질문 없음): "고른 취향: 일반 문학, 로맨스, 스토리 · 따뜻하고 편안한 분위기"(장르는 순위 순) + "취향 다시 고르기", [샘플] 3권 — L6-2: 모달 적용 → 책 추천받기',
    (await waitFor(`document.querySelectorAll('.card').length === 3`)) &&
      (await preferencesLine()) === '고른 취향: 일반 문학, 로맨스, 스토리 · 따뜻하고 편안한 분위기' &&
      (await ev(`[...document.querySelectorAll('.results-conditions button')].some(b => b.textContent === '취향 다시 고르기') && !document.querySelector('.results-answers') && !document.querySelector('.clarify')`)),
    String(await preferencesLine()),
  ) // D1 허락분(12/02, 표 #6): 버튼이 제목 옆(.results-intro) → "현재 검색 조건" 칸(.results-conditions)으로 옮겨 찾는 곳만 바꿈
  await shot('18_results_prefs_1280')
  // #23 (L3: 결과의 "취향 다시 고르기" → 고른 것 그대로, 장르 순위도)
  await clickText('.results-conditions button', '취향 다시 고르기') // D1 허락분(12/02, 표 #6)
  ok(
    '[L3] 결과의 "취향 다시 고르기" → 고른 것 그대로 (장르 순위도) — L6-2: 홈 + 취향 모달',
    (await waitFor(modalOpen)) && (await ev(`!!document.querySelector('.home-hero')`)) &&
      JSON.stringify(await modalSummary()) === JSON.stringify(['1순위 · 일반 문학', '2순위 · 로맨스', '스토리 · 따뜻하고 편안한 분위기']) &&
      JSON.stringify(await modalRanks()) === JSON.stringify([['일반 문학', '1순위'], ['로맨스', '2순위']]),
    JSON.stringify(await modalSummary()),
  )
  // L6-2 3단계 새 점검: 연 버튼(결과 화면)이 사라졌으니 닫히면 검색 상자 "취향 선택"으로 포커스
  await press('Escape')
  ok(
    '[L6-2] "취향 다시 고르기"로 연 모달을 닫으면 포커스는 검색 상자 "취향 수정 (3)"으로 (연 버튼은 결과 화면과 함께 사라짐)',
    (await waitFor(modalClosed)) && (await ev(focusIsPrefsButton)) && (await prefsButton()) === '취향 수정 (3)',
    String(await ev(`document.activeElement?.textContent ?? null`)),
  )

  // #24 (L3: 키보드만으로) → Enter 로 모달 · 방향키 탭 · Space 고르기 · Tab … "취향 적용하기" Enter · 포커스 복귀 · "책 추천받기" Enter
  await go(MOCK)
  await ev(`document.querySelector('.searchbox .prefs-open').focus(), true`)
  await press('Enter')
  const kbOpened = (await waitFor(modalOpen)) && (await focusedTab()) === '장르' // L8 허락분: 탭 이름
  await press('ArrowRight')
  await press('ArrowLeft')
  const kbTabBack = (await focusedTab()) === '장르'
  await press('Tab') // 고른 탭 다음 = 첫 칩
  await press('Space')
  const kbChecked = JSON.stringify(await modalChecked()) === JSON.stringify(['로맨스'])
  for (let i = 0; i < 40 && !(await ev(`document.activeElement?.textContent?.startsWith('취향 적용하기') ?? false`)); i++) await press('Tab')
  await press('Enter')
  const kbApplied = (await waitFor(modalClosed)) && (await ev(focusIsPrefsButton)) && (await prefsButton()) === '취향 수정 (1)'
  for (let i = 0; i < 10 && !(await ev(`document.activeElement === document.querySelector('.searchbox button.primary')`)); i++) await press('Tab')
  await press('Enter')
  ok(
    '[L3] 키보드만으로 — L6-2: Enter 로 모달 · ←/→ 탭 · Space 고르기 · Tab … "취향 적용하기" Enter → "취향 수정 (1)"로 포커스 → "책 추천받기" Enter → 결과',
    kbOpened && kbTabBack && kbChecked && kbApplied && (await waitFor(`document.querySelectorAll('.card').length > 0`)) && (await preferencesLine()) === '고른 취향: 로맨스',
    JSON.stringify([kbOpened, kbTabBack, kbChecked, kbApplied, await preferencesLine()]),
  )

  // #25 (L3: 설문 화면 375px 가로 스크롤 없음) → 머리말 "취향으로 찾기"로 연 모달 375px
  await viewport(375, 812)
  await go(MOCK)
  await openPrefsFromHeader()
  await noHScroll('[L6-2] 취향 모달 + 탭 "책 찾기" → "취향 선택"', 375) // D1 허락분(12/02, 표 #3): 여는 곳 이름만. D3 허락분(12/03, 표 A10): 여는 길 이름만
  await shot('19_prefs_modal_header_375')
  await press('Escape')
  await waitFor(modalClosed)
  await viewport(1280)

  // ----- L6-2 4단계 새 점검: 세 가지 방식 (문장만 / 취향만 / 문장 + 취향) — mock 화면 · 가짜 API (작업지시서 0-1 · 0-3) -----
  //   추가 질문 화면이 잠깐이라도 나왔는지는 화면 변화를 지켜보는 MutationObserver 로 기록한다 (window.__sawClarify)
  const watchClarify = () =>
    ev(`(() => { window.__sawClarify = false; window.__clarifyWatch?.disconnect(); window.__clarifyWatch = new MutationObserver(() => { if (document.querySelector('.clarify')) window.__sawClarify = true }); window.__clarifyWatch.observe(document.body, { childList: true, subtree: true }); return true })()`)
  const sawClarify = () => ev(`window.__sawClarify === true || !!document.querySelector('.clarify')`)
  const queryLine = () => ev(`[...document.querySelectorAll('.results-query')].find(p => p.textContent.startsWith('처음 요청'))?.textContent ?? null`)

  await go(MOCK)
  await setValue('#query', FUNNY)
  await watchClarify()
  await submitSearch()
  // L3.2 허락분(12/04, 표 A3): 옛 점검 "문장만 → 추가 질문 화면 (지금과 같음)" → 문장만도 추가 질문 없이 결과
  //   (취향만 · 문장 + 취향 점검과 같은 방식: MutationObserver 로 추가 질문 화면이 잠깐이라도 나왔는지 기록)
  const queryOnlyShown = await waitFor(`document.querySelectorAll('.card').length > 0`)
  ok(
    '[L6-2] 문장만(모호한 "재미있는 책 추천해 줘") → 추가 질문 없이 결과: "처음 요청" 한 줄, "고른 취향" 줄 없음',
    queryOnlyShown && !(await sawClarify()) && (await queryLine()) === `처음 요청: “${FUNNY}”` && (await preferencesLine()) === null,
    JSON.stringify([await sawClarify(), await queryLine(), await preferencesLine()]),
  )

  // L8 허락분(11/30): SF → 판타지·SF, 밝고 유쾌한 → 스토리 "즐겁고 설레는 분위기" (요약 · 태그는 "스토리 · " 붙음)
  await go(MOCK)
  await openPrefs()
  await pickInTab('장르', ['판타지·SF'])
  await pickInTab('스토리', ['즐겁고 설레는 분위기'])
  await applyPrefs()
  await watchClarify()
  await submitSearch()
  const prefsOnlyShown = await waitFor(`document.querySelectorAll('.card').length > 0`)
  ok(
    '[L6-2] 취향만 → 추가 질문 없이 결과: "고른 취향: 판타지·SF, 스토리 · 즐겁고 설레는 분위기" 한 줄, "처음 요청" 줄 없음',
    prefsOnlyShown && !(await sawClarify()) && (await preferencesLine()) === '고른 취향: 판타지·SF, 스토리 · 즐겁고 설레는 분위기' && (await queryLine()) === null,
    JSON.stringify([await sawClarify(), await preferencesLine(), await queryLine()]),
  )
  await clickText('.link-button', '다시 검색')
  await waitFor(`!!document.querySelector('#query')`)
  const homeAfterPrefsOnly = [await ev(`document.querySelector('#query').value`), await homeTags()]
  await setValue('#query', FUNNY) // 문장만이면 추가 질문이 나오는 모호한 문장
  await watchClarify()
  await submitSearch()
  const bothShown = await waitFor(`document.querySelectorAll('.card').length > 0`)
  ok(
    '[L6-2] 문장(모호해도) + 취향 → 추가 질문 없이 결과: "처음 요청: “재미있는 책 추천해 줘”" + "고른 취향: 판타지·SF, 스토리 · 즐겁고 설레는 분위기" 두 줄 + "취향 다시 고르기"',
    JSON.stringify(homeAfterPrefsOnly) === JSON.stringify(['', ['1순위 · 판타지·SF', '스토리 · 즐겁고 설레는 분위기']]) && // 취향만 보낸 뒤 돌아오면 문장 빈 칸 · 태그 그대로 (결정기록 L6-2 ⑧)
      bothShown && !(await sawClarify()) && (await queryLine()) === `처음 요청: “${FUNNY}”` && (await preferencesLine()) === '고른 취향: 판타지·SF, 스토리 · 즐겁고 설레는 분위기' &&
      (await ev(`[...document.querySelectorAll('.results-conditions button')].some(b => b.textContent === '취향 다시 고르기')`)),
    JSON.stringify([homeAfterPrefsOnly, await sawClarify(), await queryLine(), await preferencesLine()]),
  ) // D1 허락분(12/02, 표 #6): 버튼 찾는 곳 .results-intro → .results-conditions
  await shot('46_results_query_prefs_1280')

  // ----- L6-2 3단계 새 점검: 검색 상자 태그 · × · 버튼 켜짐 · 머리말에서 연 모달의 포커스 -----
  // L8 허락분(11/30): SF → 판타지·SF, 밝고 유쾌한 → "스토리 · 즐겁고 설레는 분위기"
  await go(MOCK)
  await openPrefs()
  await pickInTab('장르', ['추리·스릴러', '로맨스', '판타지·SF'])
  await pickInTab('스토리', ['즐겁고 설레는 분위기'])
  await applyPrefs()
  ok(
    '[L6-2] 적용하면 검색 상자 안 태그: "1순위 · 추리·스릴러" · "2순위 · 로맨스" · "3순위 · 판타지·SF" · "스토리 · 즐겁고 설레는 분위기", × 는 "○○ 삭제"로 읽힘',
    JSON.stringify(await homeTags()) === JSON.stringify(['1순위 · 추리·스릴러', '2순위 · 로맨스', '3순위 · 판타지·SF', '스토리 · 즐겁고 설레는 분위기']) &&
      (await ev(`document.querySelector('.searchbox .pref-tag-remove')?.getAttribute('aria-label') === '1순위 · 추리·스릴러 삭제' && document.querySelector('.searchbox .pref-tags')?.getAttribute('aria-label') === '적용한 취향'`)),
    JSON.stringify(await homeTags()),
  )
  await shot('45_search_tags_1280')
  await ev(`document.querySelector('.searchbox .pref-tag-remove').click(), true`)
  const tagsAfterRemove = await homeTags()
  const focusAfterRemove = await ev(focusIsPrefsButton)
  await openPrefs()
  const ranksAfterRemove = await modalRanks()
  await press('Escape')
  await waitFor(modalClosed)
  ok(
    '[L6-2] 1순위 태그 × → 뒤 순위가 당겨짐("1순위 · 로맨스" · "2순위 · 판타지·SF"), "취향 수정 (3)", 포커스는 "취향 수정"으로, 모달에도 같은 순위',
    JSON.stringify(tagsAfterRemove) === JSON.stringify(['1순위 · 로맨스', '2순위 · 판타지·SF', '스토리 · 즐겁고 설레는 분위기']) && focusAfterRemove && (await prefsButton()) === '취향 수정 (3)' &&
      JSON.stringify(ranksAfterRemove) === JSON.stringify([['로맨스', '1순위'], ['판타지·SF', '2순위']]),
    JSON.stringify([tagsAfterRemove, focusAfterRemove, ranksAfterRemove]),
  )
  await setValue('#query', '   ')
  const enabledWithPrefs = await ev(`!document.querySelector('.searchbox button.primary').disabled`)
  for (let i = 0; i < 5 && (await homeTags()).length > 0; i++) await ev(`document.querySelector('.searchbox .pref-tag-remove').click(), true`)
  ok(
    '[L6-2] 문장이 공백뿐이어도 취향이 있으면 "책 추천받기" 켜짐 → 태그를 모두 지우면 꺼짐 · 태그 줄 없음 · "취향 선택"',
    enabledWithPrefs && (await ev(`document.querySelector('.searchbox button.primary').disabled && !document.querySelector('.searchbox .pref-tags')`)) && (await prefsButton()) === '취향 선택',
  )
  // D3 허락분(12/03, 표 B3): "다른 화면(내 서재)에서 탭 '나의 취향'으로 연 모달 → 닫으면 포커스는 그 탭" 점검은 탭과 함께 지움
  //   (검색 상자 "취향 선택"으로 연 모달의 포커스 복귀 · 결과 "취향 다시 고르기"의 포커스 복귀 점검은 따로 남아 있음)

  // ----- L6-2 2단계 새 점검 (위의 기존 점검은 그대로): 취향 모달 (검색 상자 안 "취향 선택") -----
  //   mock 화면. 모달 안 칩은 .choice-chip 이라 pickChip 을 그대로 쓴다. 도우미(MODAL · openPrefs …)는 3단계에서 파일 위쪽으로 옮김

  await go(MOCK)
  await setValue('#query', '비 오는 날 읽을 책')
  ok(
    '[L6-2] 검색 상자 안: 입력칸 아래 줄 왼쪽 "취향 선택"(type=button, aria-haspopup=dialog) · 오른쪽 "책 추천받기"',
    await ev(`(() => { const box = document.querySelector('.searchbox').getBoundingClientRect(), t = document.querySelector('#query').getBoundingClientRect();
      const p = document.querySelector('.searchbox .prefs-open'), s = document.querySelector('.searchbox button.primary'); if (!p || !s) return false;
      const pr = p.getBoundingClientRect(), sr = s.getBoundingClientRect();
      return p.textContent === '취향 선택' && p.type === 'button' && p.getAttribute('aria-haspopup') === 'dialog' && s.type === 'submit' &&
        pr.top >= t.bottom - 1 && sr.top >= t.bottom - 1 && pr.right <= sr.left && pr.left >= box.left && sr.right <= box.right && pr.bottom <= box.bottom })()`),
  )
  const opened = await openPrefs()
  ok(
    '[L6-2] "취향 선택" → 모달(:modal) 열림: 제목 · 설명 그대로, 첫 탭 "장르"에 포커스, 뒤 화면 스크롤 막힘',
    opened &&
      (await ev(`(() => { const d = document.querySelector('${MODAL}'); return d.matches(':modal') && d.querySelector('h2').textContent === '어떤 책을 찾고 있나요?' && d.querySelector('.pref-modal-desc').textContent === '끌리는 것을 골라 주세요. 여러 개 골라도 돼요.' && document.getElementById(d.getAttribute('aria-labelledby')) === d.querySelector('h2') && getComputedStyle(document.body).overflow === 'hidden' })()`)) &&
      (await focusedTab()) === '장르',
  )
  await shot('40_prefs_modal_genres_1280')
  const tabs0 = await modalTabs()
  // L8 허락분(11/30): 탭 이름 · 장르 칩 수 (14 → 7)
  ok(
    '[L6-2] 탭 3개(role=tab) "장르 · 스토리 · 소재": 첫 탭만 선택 · Tab 키로 들어감, 패널이 그 탭을 가리킴, 장르 칩 7개',
    JSON.stringify(tabs0.map((t) => [t.name, t.selected, t.tabIndex])) === JSON.stringify([['장르', 'true', 0], ['스토리', 'false', -1], ['소재', 'false', -1]]) &&
      (await ev(`document.querySelector('${MODAL} [role=tabpanel]').getAttribute('aria-labelledby') === document.querySelector('${MODAL} [role=tab][aria-selected=true]').id`)) &&
      (await modalChips()).length === 7,
    JSON.stringify(tabs0),
  )
  await press('ArrowRight')
  const afterRight = [await activeTab(), await focusedTab(), (await modalChips()).length]
  await press('End')
  const afterEnd = [await activeTab(), await focusedTab()]
  await press('Home')
  const afterHome = [await activeTab(), await focusedTab()]
  await press('ArrowLeft')
  const afterLeft = [await activeTab(), await focusedTab()]
  ok(
    '[L6-2] 탭 방향키: → 스토리(칩 11개) · End 소재 · Home 장르 · 첫 탭에서 ← 는 마지막 탭 (포커스도 같이)',
    JSON.stringify([afterRight, afterEnd, afterHome, afterLeft]) ===
      JSON.stringify([['스토리', '스토리', 11], ['소재', '소재'], ['장르', '장르'], ['소재', '소재']]),
    JSON.stringify([afterRight, afterEnd, afterHome, afterLeft]),
  )
  // L8 허락분(11/30, 결정기록 L8 ⑩): 옛 "관심 주제: 처음 12개 + 더보기 → 16개" → "소재: 12개가 처음부터 모두 보이고 더보기 · 접기 버튼 없음"
  //   (숨은 선택지 없이 모두 고를 수 있는지 확인하는 뜻은 그대로)
  const topicsAll = [await modalChips(), await moreButton(), await ev(`[...document.querySelectorAll('${MODAL} button')].some(b => b.textContent === '더보기' || b.textContent === '접기')`)]
  ok(
    '[L6-2] 소재: 처음부터 12개 모두 보임(끝 "기타 관심 소재"), "더보기" · "접기" 버튼 없음 (L8 허락분)',
    topicsAll[0].length === 12 && topicsAll[0][11] === '기타 관심 소재' && topicsAll[1] === null && topicsAll[2] === false,
    JSON.stringify([topicsAll[0].length, topicsAll[1], topicsAll[2]]),
  )
  await shot('41_prefs_modal_topics_1280')

  // 4번째 막힘: 세 탭 모두 (설문 화면과 같은 안내 문구, role=status) — L8 허락분: 버튼 글자 · 안내 "소재는 · 스토리는"
  for (const label of ['사랑·연애', '가족·인간관계', '과학·미래사회']) await pickChip(label)
  await pickChip('기타 관심 소재')
  ok(
    '[L6-2] 소재 4번째는 안 골라지고 "소재는 3개까지 고를 수 있어요"(role=status), 탭 개수 3',
    JSON.stringify(await modalChecked()) === JSON.stringify(['사랑·연애', '가족·인간관계', '과학·미래사회']) &&
      JSON.stringify(await modalLimit()) === JSON.stringify(['소재는 3개까지 고를 수 있어요', 'status']) &&
      (await modalTabs())[2].count === '3개 고름',
    JSON.stringify([await modalChecked(), await modalLimit()]),
  )
  await clickTab('스토리')
  for (const label of ['따뜻하고 편안한 분위기', '즐겁고 설레는 분위기', '슬프고 감성적인 분위기']) await pickChip(label)
  await pickChip('긴장감 있고 어두운 분위기')
  ok(
    '[L6-2] 스토리 4번째는 안 골라지고 "스토리는 3개까지 고를 수 있어요"(role=status)',
    JSON.stringify(await modalChecked()) === JSON.stringify(['따뜻하고 편안한 분위기', '즐겁고 설레는 분위기', '슬프고 감성적인 분위기']) &&
      JSON.stringify(await modalLimit()) === JSON.stringify(['스토리는 3개까지 고를 수 있어요', 'status']),
    JSON.stringify([await modalChecked(), await modalLimit()]),
  )
  await shot('42_prefs_modal_moods_limit_1280')
  await clickTab('장르')
  for (const label of ['추리·스릴러', '로맨스', '기타 문학 형식']) await pickChip(label)
  const ranks3 = await modalRanks()
  await pickChip('판타지·SF')
  ok(
    '[L6-2] 장르: 누른 순서대로 1·2·3순위, 4번째(판타지·SF)는 안 골라지고 "장르는 3개까지 고를 수 있어요", 순위 그대로',
    JSON.stringify(ranks3) === JSON.stringify([['추리·스릴러', '1순위'], ['로맨스', '2순위'], ['기타 문학 형식', '3순위']]) &&
      !(await modalChecked()).includes('판타지·SF') && JSON.stringify(await modalLimit()) === JSON.stringify(['장르는 3개까지 고를 수 있어요', 'status']) &&
      JSON.stringify(await modalRanks()) === JSON.stringify(ranks3),
    JSON.stringify([ranks3, await modalLimit()]),
  )
  await pickChip('추리·스릴러')
  const footer8 = await modalFooter()
  // L8: 요약은 검색 상자 태그와 같은 글자 (스토리 · 소재에 질문 이름, 결정기록 L8 ②)
  ok(
    '[L6-2] 1순위를 빼면 당겨짐(로맨스 1 · 기타 문학 형식 2), 요약 "8개 골랐어요" + "1순위 · 로맨스" … "스토리 · …" "소재 · …", "취향 적용하기 (8)"',
    JSON.stringify(await modalRanks()) === JSON.stringify([['로맨스', '1순위'], ['기타 문학 형식', '2순위']]) &&
      footer8.count === '8개 골랐어요' && footer8.apply === '취향 적용하기 (8)' && footer8.reset === false &&
      JSON.stringify(footer8.summary) ===
        JSON.stringify(['1순위 · 로맨스', '2순위 · 기타 문학 형식', '스토리 · 따뜻하고 편안한 분위기', '스토리 · 즐겁고 설레는 분위기', '스토리 · 슬프고 감성적인 분위기', '소재 · 사랑·연애', '소재 · 가족·인간관계', '소재 · 과학·미래사회']),
    JSON.stringify(footer8),
  )

  // 취소: × · Esc · 바깥 클릭 = 적용 안 함, 연 버튼으로 포커스 복귀
  await ev(`document.querySelector('${MODAL} .pref-modal-close').click(), true`)
  const closedByX = (await waitFor(modalClosed)) && (await prefsButton()) === '취향 선택' && (await ev(focusIsPrefsButton))
  await openPrefs()
  const reopened0 = await modalFooter()
  ok(
    '[L6-2] × → 닫힘, 포커스는 "취향 선택"으로, 적용 안 됨 → 다시 열면 0개("취향 적용하기 (0)", 선택 초기화 막힘)',
    closedByX && reopened0.count === '0개 골랐어요' && reopened0.apply === '취향 적용하기 (0)' && reopened0.reset === true && reopened0.summary.length === 0,
    JSON.stringify([closedByX, reopened0]),
  )
  await pickChip('로맨스')
  await press('Escape')
  ok(
    '[L6-2] Esc → 닫힘(적용 안 됨, "취향 선택" 그대로), 포커스 복귀',
    (await waitFor(modalClosed)) && (await prefsButton()) === '취향 선택' && (await ev(focusIsPrefsButton)),
    String(await prefsButton()),
  )
  await openPrefs()
  await pickChip('판타지·SF')
  await clickBackdrop()
  ok(
    '[L6-2] 바깥(어두운 배경) 클릭 → 닫힘(적용 안 됨)',
    (await waitFor(modalClosed)) && (await prefsButton()) === '취향 선택',
    String(await prefsButton()),
  )

  // 적용: 고른 값이 남고, 다시 열면 그대로 (장르 순위 · 고른 소재), 입력한 문장도 그대로
  // L8 허락분(11/30): SF → 판타지·SF, 따뜻하고 위로되는 → 따뜻하고 편안한 분위기, 마법과 상상의 세계(더보기 쪽) → 판타지·초자연적 존재
  await openPrefs()
  await pickChip('판타지·SF')
  await pickChip('로맨스')
  await clickTab('스토리')
  await pickChip('따뜻하고 편안한 분위기')
  await clickTab('소재')
  await pickChip('판타지·초자연적 존재')
  await clickText(`${MODAL} .pref-modal-footer button`, '취향 적용하기')
  ok(
    '[L6-2] "취향 적용하기 (4)" → 닫힘, 버튼 "취향 수정 (4)", 포커스 복귀, 입력한 문장 그대로',
    (await waitFor(modalClosed)) && (await prefsButton()) === '취향 수정 (4)' && (await ev(focusIsPrefsButton)) &&
      (await ev(`document.querySelector('#query').value`)) === '비 오는 날 읽을 책',
    String(await prefsButton()),
  )
  await openPrefs()
  const reFirst = [await activeTab(), await focusedTab()]
  const reTabs = (await modalTabs()).map((t) => [t.name, t.count])
  const reRanks = await modalRanks()
  await clickTab('소재')
  const reTopics = [await modalChecked(), await moreButton()]
  // L8 허락분(11/30, 결정기록 L8 ⑩): 옛 "고른 extra 가 있어 더보기가 펼쳐진 채" → "고른 소재가 그대로 체크, 더보기 버튼 없음"
  ok(
    '[L6-2] 다시 열면 적용한 것 그대로: 첫 탭부터, 탭 개수 2 · 1 · 1, 판타지·SF 1순위 · 로맨스 2순위, 고른 소재 그대로 (더보기 없음)',
    JSON.stringify(reFirst) === JSON.stringify(['장르', '장르']) &&
      JSON.stringify(reTabs) === JSON.stringify([['장르', '2개 고름'], ['스토리', '1개 고름'], ['소재', '1개 고름']]) &&
      JSON.stringify(reRanks) === JSON.stringify([['판타지·SF', '1순위'], ['로맨스', '2순위']]) &&
      JSON.stringify(reTopics) === JSON.stringify([['판타지·초자연적 존재'], null]),
    JSON.stringify([reFirst, reTabs, reRanks, reTopics]),
  )
  await clickText(`${MODAL} .pref-modal-footer button`, '선택 초기화')
  const afterReset = await modalFooter()
  await press('Escape')
  ok(
    '[L6-2] 모달 안 "선택 초기화" → 0개, 그다음 Esc(취소) → 적용한 4개 그대로 "취향 수정 (4)"',
    afterReset.count === '0개 골랐어요' && afterReset.apply === '취향 적용하기 (0)' && (await waitFor(modalClosed)) && (await prefsButton()) === '취향 수정 (4)',
    JSON.stringify([afterReset, await prefsButton()]),
  )

  // 좁은 화면: 아래에서 올라오는 모양
  await viewport(375, 812)
  await go(MOCK)
  await openPrefs()
  await noHScroll('[L6-2] 취향 모달', 375)
  ok(
    '[L6-2] 375px: 모달이 화면 아래에 붙고 가로 꽉 참 (아래에서 올라오는 모양)',
    await ev(`(() => { const r = document.querySelector('${MODAL}').getBoundingClientRect(); return Math.abs(r.bottom - innerHeight) <= 1 && r.left <= 0.5 && Math.abs(r.right - innerWidth) <= 1 })()`),
    JSON.stringify(await ev(`(() => { const r = document.querySelector('${MODAL}').getBoundingClientRect(); return [r.left, r.right, r.bottom, innerWidth, innerHeight] })()`)),
  )
  await shot('43_prefs_modal_375')
  // L8 5단계: 탭 3개를 375px 로 사진만 (점검 아님, 작업지시서 5단계 "스크린샷(탭 3개, 375px)")
  await clickTab('스토리')
  await shot('48_prefs_modal_story_375')
  await shot('L8_1_story_tab_375') // L8.1: 새 표시명 사진 (점검 아님)
  await clickTab('소재')
  await shot('49_prefs_modal_material_375')
  await press('Escape')
  await waitFor(modalClosed)
  await shot('44_search_prefs_button_375')
  await viewport(1280)

  // 실제 백엔드: 설문 → 서버가 받아서 추천 (L5 허락분(11/26): 한국문학 + 소설 → 1권 대신, 장르 2개 + 분위기 → 거르지 않아 [샘플] 3권
  //   = 서버가 새 genres 칸을 422 없이 받는지 확인. 옛 regions 를 보내면 422 인지는 아래 [L5] 점검)
  // L6-2 허락분(11/30, 표 #26 · #27): 설문 화면 대신 머리말 "취향으로 찾기" 모달에서 적용 → "책 추천받기" (문장 없음 = 취향만, 기대값 그대로)
  // L8 허락분(11/30): 모험 → 역사·시대물(GB04), 성장·가족 → 일반 문학(GB05), 따뜻하고 위로되는 → 따뜻하고 편안한 분위기(SB07)
  await go(REAL)
  await openPrefsFromHeader()
  await pickInTab('장르', ['역사·시대물', '일반 문학'])
  await pickInTab('스토리', ['따뜻하고 편안한 분위기']) // L6 허락분(11/29, 결정기록 L6 ⑯-2): 따뜻하고 잔잔한 → 따뜻하고 위로되는
  await applyPrefs()
  // L6 새 점검: 설문이 보내는 요청 본문 (문장 없음, 분위기는 ID) — 화면이 보낸 것을 옆에서 읽기만 함
  const surveyBodies = []
  const readSurveyBody = (m) => {
    if (m.method === 'Network.requestWillBeSent' && m.params.request.method === 'POST' && m.params.request.url.endsWith('/api/recommend')) surveyBodies.push(m.params.request.postData ?? '')
  }
  eventHandlers.push(readSurveyBody)
  await submitSearch()
  ok(
    '[L3] (real) 취향(L6-2: 모달) 역사·시대물 · 일반 문학 + 따뜻하고 편안한 분위기 → 서버 200, [샘플] 3권 + "고른 취향: 역사·시대물, 일반 문학, 스토리 · 따뜻하고 편안한 분위기"',
    (await waitFor(`document.querySelectorAll('.card').length === 3`)) && (await preferencesLine()) === '고른 취향: 역사·시대물, 일반 문학, 스토리 · 따뜻하고 편안한 분위기',
    JSON.stringify(await texts('.card-title')),
  )
  eventHandlers.splice(eventHandlers.indexOf(readSurveyBody), 1)
  const sentBody = (() => { try { return JSON.parse(surveyBodies[0] ?? 'null') } catch { return null } })()
  ok(
    '[L6] (real) 취향만 요청(L6-2: 모달 → 책 추천받기): query 칸 없음("취향 선택: …" 문장 안 만듦), L8: 모두 버튼 ID (장르는 순위 순 ["GB04","GB05"], 스토리 ["SB07"])',
    !!sentBody && !('query' in sentBody) && JSON.stringify(sentBody.preferences) === JSON.stringify({ genres: ['GB04', 'GB05'], moods: ['SB07'], topics: [] }) &&
      !JSON.stringify(sentBody).includes('취향 선택'),
    String(surveyBodies[0]),
  )
  // L6-2 4단계 새 점검: (real) 문장 + 취향 → 요청 본문에 둘 다, 추가 질문 판단 요청 0번, 결과 위 두 줄 (화면이 보낸 것을 옆에서 읽기만 함)
  await clickText('.link-button', '다시 검색')
  await waitFor(`!!document.querySelector('#query')`)
  await setValue('#query', '  비 오는 날 읽을 책  ')
  const bothBodies = []
  const clarifyCalls = []
  const readBoth = (m) => {
    if (m.method !== 'Network.requestWillBeSent' || m.params.request.method !== 'POST') return
    const url = m.params.request.url
    if (url.endsWith('/api/recommend')) bothBodies.push(m.params.request.postData ?? '')
    if (url.endsWith('/api/preferences/clarify')) clarifyCalls.push(url)
  }
  eventHandlers.push(readBoth)
  await submitSearch()
  const realBothShown = await waitFor(`document.querySelectorAll('.card').length > 0`)
  await sleep(300)
  eventHandlers.splice(eventHandlers.indexOf(readBoth), 1)
  const bothBody = (() => { try { return JSON.parse(bothBodies[0] ?? 'null') } catch { return null } })()
  ok(
    '[L6-2] (real) 문장 + 취향 → 요청 본문에 query(앞뒤 공백 뺌) · preferences(분위기 ID) 둘 다, 추가 질문 판단 요청 0번, 서버 200, 결과 위 두 줄',
    realBothShown && clarifyCalls.length === 0 && bothBody?.query === '비 오는 날 읽을 책' &&
      JSON.stringify(bothBody?.preferences) === JSON.stringify({ genres: ['GB04', 'GB05'], moods: ['SB07'], topics: [] }) &&
      (await queryLine()) === '처음 요청: “비 오는 날 읽을 책”' && (await preferencesLine()) === '고른 취향: 역사·시대물, 일반 문학, 스토리 · 따뜻하고 편안한 분위기',
    JSON.stringify([bothBodies[0], clarifyCalls.length, await queryLine()]),
  )
  // L5 새 점검 → L6 허락분(11/29, 결정기록 L6 ⑯-3): 예전 "장르 없음 → 422"는 옛 분위기 글자 때문에 422 였음 (이유가 바뀐 통과)
  //   → 새 규칙으로 나눠 확인: 장르 없음 + 새 ID → 200 / 옛 글자 → 422 / 문장 · 취향 둘 다 없음 → 422
  // L8 허락분(11/30): 값만 버튼 ID 로 (장르 4개 · 장르 없이 스토리 ID · 스토리 4개 · 장르 3개), 순서 · 기대 상태는 그대로
  const realStatuses = await ev(`Promise.all([
    { query: '취향 선택', preferences: { regions: ['한국문학'] } },
    { query: '취향 선택', preferences: { genres: ['GB01', 'GB03', 'GB04', 'GB02'] } },
    { preferences: { genres: [], moods: ['SB07'] } },
    { preferences: { moods: ['위로와 공감'] } },
    { preferences: {} },
    { preferences: { moods: ['SB01', 'SB02', 'SB03', 'SB04'] } },
    { query: '취향 선택', preferences: { genres: ['GB07', 'GB01', 'GB03'] } },
  ].map(b => fetch('/api/recommend', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(b) }).then(r => r.status)))`)
  ok(
    '[L6] (real) 서버: 옛 regions · 장르 4개 → 422, 장르 없이 스토리 ID → 200, 옛 분위기 글자 · 문장도 취향도 없음 · 스토리 4개 → 422, 장르 3개 → 200',
    JSON.stringify(realStatuses) === JSON.stringify([422, 422, 200, 422, 422, 422, 200]),
    JSON.stringify(realStatuses),
  )
  // ----- L8 5단계 새 점검: 옛 값(L5~L7) → 422 (작업지시서 0-2 "옛 값은 이제 422") — 실제 서버 -----
  const oldValueStatuses = await ev(`Promise.all([
    { preferences: { genres: ['로맨스'] } },
    { preferences: { genres: ['SF', '모험'] } },
    { preferences: { moods: ['warm_comforting'] } },
    { preferences: { topics: ['family'] } },
    { query: '책', answers: [{ question_id: 'mood', choices: ['warm_comforting'], text: null, skipped: false }] },
    { preferences: { moods: ['MB01'] } },
    { preferences: { topics: ['SB02'] } },
    { preferences: { genres: ['GB01'], moods: ['SB02'], topics: ['MB01'] } },
  ].map(b => fetch('/api/recommend', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(b) }).then(r => r.status)))`)
  ok(
    '[L8] (real) 옛 값 → 422: 14장르 이름 2가지 · 옛 분위기 ID · 옛 주제 ID · 옛 추가 질문 답 ID, 질문을 바꾼 버튼(소재 ID 를 스토리에 · 스토리 ID 를 소재에) → 422, 새 버튼 ID → 200',
    JSON.stringify(oldValueStatuses) === JSON.stringify([422, 422, 422, 422, 422, 422, 422, 200]),
    JSON.stringify(oldValueStatuses),
  )
  // ----- L8 5단계 새 점검: 질문 2 · 3 의 "사랑·연애" 구분 (결정기록 L8 ②) — 실제 서버, 화면 글자 · 보낸 ID 모두 -----
  await go(REAL)
  await openPrefsFromHeader()
  // L8.1 허락분(12/04, U2): 스토리 쪽만 새 글자 "만남·연애·이별" (보내는 ID SB02 · MB01 검사는 그대로)
  await pickInTab('스토리', ['만남·연애·이별'])
  await pickInTab('소재', ['사랑·연애'])
  const loveSummary = await modalSummary()
  await applyPrefs()
  const loveTags = await homeTags()
  const loveBodies = []
  const readLove = (m) => {
    if (m.method === 'Network.requestWillBeSent' && m.params.request.method === 'POST' && m.params.request.url.endsWith('/api/recommend')) loveBodies.push(m.params.request.postData ?? '')
  }
  eventHandlers.push(readLove)
  await submitSearch()
  const loveShown = await waitFor(`document.querySelectorAll('.card').length === 3`)
  eventHandlers.splice(eventHandlers.indexOf(readLove), 1)
  const loveBody = (() => { try { return JSON.parse(loveBodies[0] ?? 'null') } catch { return null } })()
  ok(
    '[L8] (real) 스토리 "만남·연애·이별" + 소재 "사랑·연애" → 모달 요약 · 검색 상자 태그 "스토리 · 만남·연애·이별" / "소재 · 사랑·연애", 결과 위 같은 구분, 요청은 moods ["SB02"] · topics ["MB01"] (서버 200)',
    JSON.stringify(loveSummary) === JSON.stringify(['스토리 · 만남·연애·이별', '소재 · 사랑·연애']) &&
      JSON.stringify(loveTags) === JSON.stringify(['스토리 · 만남·연애·이별', '소재 · 사랑·연애']) &&
      loveShown && (await preferencesLine()) === '고른 취향: 스토리 · 만남·연애·이별, 소재 · 사랑·연애' &&
      JSON.stringify(loveBody?.preferences) === JSON.stringify({ genres: [], moods: ['SB02'], topics: ['MB01'] }),
    JSON.stringify([loveSummary, loveTags, await preferencesLine(), loveBodies[0]]),
  )
  await shot('47_love_romance_two_questions_1280')

  // ----- L8.1 새 점검(12/04): 두 글자가 한 화면에 한 번씩만 · 결과 "고른 취향"에 새 이름 · 보내는 값은 ID SB02 그대로 -----
  const onceEach = (list) =>
    list.filter((t) => t.includes('만남·연애·이별')).length === 1 && list.filter((t) => t.includes('사랑·연애')).length === 1
  await go(MOCK)
  await openPrefsFromHeader()
  await pickInTab('스토리', ['만남·연애·이별'])
  await pickInTab('소재', ['사랑·연애'])
  const l81Summary = await modalSummary()
  await applyPrefs()
  const l81Tags = await homeTags()
  await submitSearch()
  const l81Shown = await waitFor(`document.querySelectorAll('.card').length === 3`)
  const l81Line = await preferencesLine()
  ok(
    '[L8.1] (mock) 스토리 "만남·연애·이별" + 소재 "사랑·연애" → 모달 요약 · 검색 상자 태그에 두 글자가 한 번씩만, 결과 "고른 취향: 스토리 · 만남·연애·이별, 소재 · 사랑·연애"',
    onceEach(l81Summary) && onceEach(l81Tags) && l81Shown && l81Line === '고른 취향: 스토리 · 만남·연애·이별, 소재 · 사랑·연애',
    JSON.stringify([l81Summary, l81Tags, l81Line]),
  )
  await go(REAL)
  await openPrefsFromHeader()
  await pickInTab('스토리', ['만남·연애·이별'])
  await applyPrefs()
  const sb02Bodies = []
  const readSb02 = (m) => {
    if (m.method === 'Network.requestWillBeSent' && m.params.request.method === 'POST' && m.params.request.url.endsWith('/api/recommend')) sb02Bodies.push(m.params.request.postData ?? '')
  }
  eventHandlers.push(readSb02)
  await submitSearch()
  const sb02Shown = await waitFor(`document.querySelectorAll('.card').length === 3`)
  eventHandlers.splice(eventHandlers.indexOf(readSb02), 1)
  const sb02Body = (() => { try { return JSON.parse(sb02Bodies[0] ?? 'null') } catch { return null } })()
  ok(
    '[L8.1] (real) 스토리 "만남·연애·이별"만 골라 보냄 → 요청 moods ["SB02"] (ID 그대로, 글자 아님) · 서버 200 · 결과 "고른 취향: 스토리 · 만남·연애·이별"',
    sb02Shown && JSON.stringify(sb02Body?.preferences) === JSON.stringify({ genres: [], moods: ['SB02'], topics: [] }) &&
      (await preferencesLine()) === '고른 취향: 스토리 · 만남·연애·이별',
    JSON.stringify([sb02Bodies[0], await preferencesLine()]),
  )

  // 설문 "이 취향으로 추천 보기"를 두 번 눌러도 결과 화면은 한 번만 열림 (실제 백엔드, 추천 요청 수를 셈)
  //   검색 버튼 점검과 같은 방식: 개발 서버는 StrictMode 로 결과 화면 요청이 두 번 갈 수 있어 "한 번 누를 때와 같은 수"로 비교
  //   ⚠️ 이 점검도 설문 화면의 중복 방지 코드(SurveyPage.tsx)를 시험하지 못한다: 첫 클릭에서 바로 결과 화면으로 바뀌어
  //      두 번째 클릭이 닿을 버튼이 없기 때문 (중복 방지 코드를 빼고 돌려도 통과함, 11/26 6단계 확인)
  // L6-2 허락분(11/30, 표 #28): 설문 화면이 없어져 "취향만 적용 → 검색 상자 '책 추천받기' 두 번"으로 (같은 한계: 첫 클릭에 화면이 바뀜)
  const surveyPosts = []
  const countSurveyPosts = (m) => {
    if (m.method === 'Network.requestWillBeSent' && m.params.request.method === 'POST' && m.params.request.url.endsWith('/api/recommend')) surveyPosts.push(m.params.request.url)
  }
  async function countSurveyClicks(clicks) {
    await go(REAL)
    await openPrefsFromHeader()
    await pickChip('로맨스') // L5 허락분(11/26): 한국문학 → 로맨스
    await applyPrefs()
    surveyPosts.length = 0
    eventHandlers.push(countSurveyPosts)
    await ev(`(() => { const b = document.querySelector('.searchbox button.primary'); for (let i = 0; i < ${clicks}; i++) b.click(); return true })()`)
    await waitFor(`document.querySelectorAll('.card').length > 0`)
    await sleep(500)
    eventHandlers.splice(eventHandlers.indexOf(countSurveyPosts), 1)
    return surveyPosts.length
  }
  const surveyOne = await countSurveyClicks(1)
  const surveyTwo = await countSurveyClicks(2)
  ok(
    '[L3] 취향만(L6-2: 모달 적용) "책 추천받기"를 두 번 눌러도 결과 화면은 한 번만 열림 (real, 요청 수가 한 번 누를 때와 같음)',
    surveyOne > 0 && surveyTwo === surveyOne,
    `1번: ${surveyOne}개, 2번: ${surveyTwo}개`,
  )

  // ===== L3.1: 검색창 Enter = 책 추천받기 · Shift+Enter = 줄바꿈 (real, 새로 추가. 위의 기존 점검은 그대로) =====
  //   요청 수: 위 검색 버튼 점검과 같은 방식 (POST /api/recommend · /api/preferences/clarify 를 셈)
  //   "요청 1번" = 버튼을 한 번 눌렀을 때와 같은 수 (개발 서버 StrictMode 로 화면 요청이 두 번 갈 수 있어서)
  //   키는 CDP 진짜 키 입력(Input.dispatchKeyEvent), 한글 조합은 CDP Input.imeSetComposition 으로 흉내
  const L31_BASE = '마음이 편안해지는 성장 소' // + 조합 글자 '설' = NO_QUESTION_QUERY (질문 없이 바로 결과)
  const l31Bodies = []
  const countL31 = (m) => {
    if (m.method === 'Network.requestWillBeSent' && m.params.request.method === 'POST' && /\/api\/(recommend|preferences\/clarify)$/.test(m.params.request.url)) l31Bodies.push(m.params.request.postData ?? '')
  }
  /** 검색창에서 Enter 한 번 (modifiers: 1=Alt 2=Ctrl 4=Cmd 8=Shift, keyCode: 브라우저에 넘길 키 번호) */
  async function l31Enter({ modifiers = 0, keyCode = 13 } = {}) {
    const k = { key: 'Enter', code: 'Enter', windowsVirtualKeyCode: keyCode, modifiers }
    await send('Input.dispatchKeyEvent', { type: 'keyDown', ...k, text: '\r' })
    await send('Input.dispatchKeyEvent', { type: 'keyUp', ...k })
  }
  /** 홈 → 문장 넣고 입력칸에 초점 → act() → 보낸 요청 본문들 (results=true 면 결과 화면까지 기다림, 아니면 1.5초 지켜봄) */
  async function l31Try(text, act, results) {
    await go(REAL)
    await waitFor(`!!document.querySelector('#query')`)
    await setValue('#query', text)
    // 입력칸 keydown 엿듣기: CDP 흉내가 브라우저에서 isComposing · keyCode 를 실제로 어떻게 만드는지 기록
    await ev(`(() => { window.__l31Keys = []; const q = document.querySelector('#query'); q.focus(); q.setSelectionRange(q.value.length, q.value.length);
      q.addEventListener('keydown', (e) => { if (e.key === 'Enter') window.__l31Keys.push({ isComposing: e.isComposing, keyCode: e.keyCode }) }, true); return true })()`)
    l31Bodies.length = 0
    eventHandlers.push(countL31)
    await act()
    const keys = await ev(`JSON.stringify(window.__l31Keys ?? null)`)
    if (results) await waitFor(`document.querySelectorAll('.card').length > 0`)
    else await sleep(1500)
    await sleep(500)
    eventHandlers.splice(eventHandlers.indexOf(countL31), 1)
    return { bodies: [...l31Bodies], keys, value: await ev(`document.querySelector('#query')?.value ?? null`) }
  }
  const sentQuery = (bodies) => { try { return JSON.parse(bodies[0]).query ?? null } catch { return null } }
  const stillHome = `!!document.querySelector('#query') && !document.querySelector('.clarify-question, .results-intro')`

  // 기준: 버튼을 한 번 눌렀을 때의 요청 수
  const l31Click = await l31Try(NO_QUESTION_QUERY, () => submitSearch(), true)
  const l31One = await l31Try(NO_QUESTION_QUERY, () => l31Enter(), true)
  ok(
    '[L3.1] (real) 검색창 Enter → "책 추천받기"와 같은 제출: 요청 수가 버튼 한 번과 같음 · 보낸 문장 그대로 · 결과 화면',
    l31Click.bodies.length > 0 && l31One.bodies.length === l31Click.bodies.length && sentQuery(l31One.bodies) === NO_QUESTION_QUERY &&
      (await ev(`!!document.querySelector('.results-intro')`)),
    `버튼: ${l31Click.bodies.length}개, Enter: ${l31One.bodies.length}개, 문장: ${sentQuery(l31One.bodies)}`,
  )
  const l31Shift = await l31Try(NO_QUESTION_QUERY, () => l31Enter({ modifiers: 8 }), false)
  ok(
    '[L3.1] (real) Shift+Enter → 요청 0번 · 입력칸 값 끝에 줄바꿈 · 검색 화면 그대로',
    l31Shift.bodies.length === 0 && l31Shift.value === NO_QUESTION_QUERY + '\n' && (await ev(stillHome)),
    JSON.stringify([l31Shift.bodies.length, l31Shift.value]),
  )
  const l31Empty = await l31Try('', () => l31Enter(), false)
  const l31Blank = await l31Try('   ', () => l31Enter(), false)
  ok(
    '[L3.1] (real) 빈 입력 · 공백뿐에서 Enter → 요청 0번 (버튼이 꺼진 것과 같음) · 줄바꿈도 안 들어감 · 검색 화면 그대로',
    l31Empty.bodies.length === 0 && l31Empty.value === '' && l31Blank.bodies.length === 0 && l31Blank.value === '   ' && (await ev(stillHome)),
    JSON.stringify([l31Empty.bodies.length, l31Empty.value, l31Blank.bodies.length, l31Blank.value]),
  )
  const l31Mods = []
  for (const modifiers of [2, 1, 4]) l31Mods.push((await l31Try(NO_QUESTION_QUERY, () => l31Enter({ modifiers }), false)).bodies.length)
  ok(
    '[L3.1] (real) Ctrl+Enter · Alt+Enter · Cmd+Enter → 요청 0번 · 검색 화면 그대로 (김경 결정 12/04)',
    l31Mods.every((n) => n === 0) && (await ev(stillHome)),
    `Ctrl/Alt/Cmd: ${JSON.stringify(l31Mods)}`,
  )
  // 한글 조합 중 Enter: '설'을 조합하는 중(밑줄 상태)에 Enter → 제출하면 안 됨
  const l31Composing = await l31Try(L31_BASE, async () => {
    await send('Input.imeSetComposition', { text: '설', selectionStart: 1, selectionEnd: 1 })
    await l31Enter()
  }, false)
  ok(
    '[L3.1] (real) 한글 조합 중 Enter (CDP Input.imeSetComposition) → 요청 0번 · 검색 화면 그대로',
    l31Composing.bodies.length === 0 && (await ev(stillHome)),
    `요청: ${l31Composing.bodies.length}개, 브라우저가 받은 Enter: ${l31Composing.keys}`,
  )
  // 일부 브라우저(Safari 등)는 조합 중 키를 keyCode 229 로 보낸다 → 조합 없이 keyCode 229 Enter 만 보내도 제출하면 안 됨
  const l31Ime229 = await l31Try(NO_QUESTION_QUERY, () => l31Enter({ keyCode: 229 }), false)
  ok(
    '[L3.1] (real) keyCode 229 인 Enter (Safari 식 조합 키) → 요청 0번 · 검색 화면 그대로',
    l31Ime229.bodies.length === 0 && (await ev(stillHome)),
    `요청: ${l31Ime229.bodies.length}개, 브라우저가 받은 Enter: ${l31Ime229.keys}`,
  )
  // 조합을 끝낸 뒤(Input.insertText = 조합 글자 확정) Enter → 1번, 마지막 글자 '설'이 빠지지 않음
  const l31Committed = await l31Try(L31_BASE, async () => {
    await send('Input.imeSetComposition', { text: '설', selectionStart: 1, selectionEnd: 1 })
    await send('Input.insertText', { text: '설' })
    await l31Enter()
  }, true)
  ok(
    '[L3.1] (real) 조합을 끝낸 뒤 Enter → 요청 수가 버튼 한 번과 같음 · 보낸 문장에 마지막 글자 "설"까지 있음',
    l31Committed.bodies.length === l31Click.bodies.length && sentQuery(l31Committed.bodies) === NO_QUESTION_QUERY,
    `요청: ${l31Committed.bodies.length}개, 문장: ${sentQuery(l31Committed.bodies)}, 브라우저가 받은 Enter: ${l31Committed.keys}`,
  )
  // 빨리 두 번: 같은 순간(화면이 다시 그려지기 전)에 Enter keydown 두 번 → 요청 수는 한 번과 같음
  //   CDP 키는 한 번씩 브라우저를 오가 그사이 화면이 바뀔 수 있어서, 화면 안에서 같은 순간에 두 번 보낸다
  const l31Double = await l31Try(NO_QUESTION_QUERY, () =>
    ev(`(() => { const q = document.querySelector('#query'); for (let i = 0; i < 2; i++) q.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true, cancelable: true })); return true })()`), true)
  ok(
    '[L3.1] (real) Enter 를 같은 순간에 두 번 → 요청 수가 버튼 한 번과 같음 (보내는 중 잠금 그대로)',
    l31Double.bodies.length === l31Click.bodies.length,
    `버튼 한 번: ${l31Click.bodies.length}개, Enter 두 번: ${l31Double.bodies.length}개`,
  )
  // 안내 문구: 검색 상자 바로 아래 · 입력칸 aria-describedby 로 연결 (화면 낭독기가 입력칸에서 함께 읽음)
  const L31_HINT = 'Enter로 추천받기 · Shift+Enter 줄바꿈'
  const l31HintOk = (w) => `(() => { const h = document.querySelector('#query-hint'), box = document.querySelector('.searchbox').getBoundingClientRect(), r = h?.getBoundingClientRect();
    return !!h && h.textContent.trim() === ${JSON.stringify(L31_HINT)} && document.querySelector('#query').getAttribute('aria-describedby') === 'query-hint'
      && !!h.closest('form.search-form') && r.top >= box.bottom - 1 && r.left >= 0 && r.right <= ${w} && h.scrollWidth <= h.clientWidth })()`
  await go(REAL)
  await waitFor(`!!document.querySelector('#query')`)
  ok(`[L3.1] 검색 상자 바로 아래 안내 "${L31_HINT}" · 입력칸 aria-describedby="query-hint" (1280px)`, await ev(l31HintOk(1280)))
  await shot('l31_enter_hint_1280')
  await viewport(375)
  await go(REAL)
  await waitFor(`!!document.querySelector('#query')`)
  ok('[L3.1] 375px: 안내 문구가 화면 밖으로 넘치지 않음 (검색 상자 아래, 잘림 없음)', await ev(l31HintOk(375)))
  await noHScroll('[L3.1] 안내 문구가 있는 홈', 375)
  await shot('l31_enter_hint_375')
  await viewport(1280)

  // ===== L3.2: 문장만 → 추가 질문 판단 요청 0번 · 바로 결과 (real, 새로 추가) =====
  //   화면이 보내는 POST 를 옆에서 읽기만 한다 (백엔드 clarify API 는 그대로 남아 있음 — 화면이 부르지 않는지만 본다)
  //   예전에 질문이 2번 나오던 모호한 문장(FUNNY)으로 확인. 개발 서버 StrictMode 로 추천 요청이 두 번 갈 수 있어 "모두" 같은 모양인지 본다
  async function l32Try(act) {
    const posts = []
    const watch = (m) => {
      if (m.method === 'Network.requestWillBeSent' && m.params.request.method === 'POST' && /\/api\/(recommend|preferences\/clarify)$/.test(m.params.request.url)) {
        posts.push({ url: m.params.request.url, body: m.params.request.postData ?? '' })
      }
    }
    await go(REAL)
    await waitFor(`!!document.querySelector('#query')`)
    await setValue('#query', FUNNY)
    eventHandlers.push(watch)
    await act()
    const cards = await waitFor(`document.querySelectorAll('.card').length > 0`)
    await sleep(500)
    eventHandlers.splice(eventHandlers.indexOf(watch), 1)
    const clarifyCount = posts.filter((p) => p.url.endsWith('/api/preferences/clarify')).length
    const bodies = posts.filter((p) => p.url.endsWith('/api/recommend')).map((p) => { try { return JSON.parse(p.body) } catch { return null } })
    const queryOnly = bodies.length > 0 && bodies.every((b) => b && b.query === FUNNY && !('answers' in b))
    return { cards, clarifyCount, queryOnly, results: await ev(`!!document.querySelector('.results-intro') && !document.querySelector('.clarify')`), first: bodies[0] }
  }
  const l32Click = await l32Try(() => submitSearch())
  ok(
    '[L3.2] (real) 문장만 "책 추천받기" → 추가 질문 판단 요청(/api/preferences/clarify) 0번 · 추천 요청 본문에 query 만(answers 없음) · 결과 화면',
    l32Click.cards && l32Click.clarifyCount === 0 && l32Click.queryOnly && l32Click.results,
    JSON.stringify(l32Click),
  )
  const l32Enter = await l32Try(async () => {
    await ev(`(() => { const q = document.querySelector('#query'); q.focus(); q.setSelectionRange(q.value.length, q.value.length); return true })()`)
    await l31Enter()
  })
  ok(
    '[L3.2] (real) 문장만 + Enter → 버튼과 같음: 추가 질문 판단 요청 0번 · query 만 · 결과 화면',
    l32Enter.cards && l32Enter.clarifyCount === 0 && l32Enter.queryOnly && l32Enter.results,
    JSON.stringify(l32Enter),
  )

  // ===== 추천 이유가 빈 글자 / 공백뿐일 때 (real, 응답만 바꿔치기 — 백엔드는 그대로) =====
  // 브라우저가 받은 /api/recommend 응답에서 1번 책 reason 을 "", 2번 책을 "   " 로 바꿔 화면에 넘긴다
  await send('Fetch.enable', { patterns: [{ urlPattern: '*/api/recommend', requestStage: 'Response' }] })
  // L9: 이름을 붙여 이 구역 끝에서 뺌 (아래 L9 해시태그 바꿔치기와 겹치지 않게. 점검 내용은 그대로)
  const blankReasons = async (m) => {
    if (m.method !== 'Fetch.requestPaused') return
    const { requestId, request, responseHeaders } = m.params
    if (request.method !== 'POST') {
      await send('Fetch.continueRequest', { requestId }) // CORS 사전 요청(OPTIONS) 등은 그대로 통과
      return
    }
    const body = (await send('Fetch.getResponseBody', { requestId })).result
    const data = JSON.parse(body.base64Encoded ? Buffer.from(body.body, 'base64').toString('utf8') : body.body)
    if (data.books?.[0]) data.books[0].reason = ''
    if (data.books?.[1]) data.books[1].reason = '   '
    await send('Fetch.fulfillRequest', {
      requestId,
      responseCode: 200,
      responseHeaders,
      body: Buffer.from(JSON.stringify(data), 'utf8').toString('base64'),
    })
  }
  eventHandlers.push(blankReasons)
  await go(REAL)
  await search('모험') // L3.2 허락분(12/04, 표 A1): 추가 질문 없이 바로 결과
  await waitFor(`document.querySelectorAll('.card').length === 3`)
  const reasonLines = await ev(`[...document.querySelectorAll('.card')].map(c => !!c.querySelector('.card-reason'))`)
  ok('이유가 빈 글자·공백뿐이면 카드에 이유 줄 없음 (나머지 카드는 있음)', JSON.stringify(reasonLines) === JSON.stringify([false, false, true]), JSON.stringify(reasonLines))
  await shot('13_empty_reason_results_1280')
  for (const [i, label] of [[0, '빈 글자'], [1, '공백뿐']]) {
    await ev(`document.querySelectorAll('.card')[${i}].click(), true`)
    await waitFor(`!!document.querySelector('.detail-title')`)
    ok(`이유가 ${label}이면 상세에 "이 책을 추천한 이유" 상자 없음`, !(await ev(`!!document.querySelector('.detail-reason')`)))
    await clickText('.link-button', '결과로 돌아가기')
    await waitFor(`document.querySelectorAll('.card').length === 3`)
  }
  await send('Fetch.disable')
  eventHandlers.splice(eventHandlers.indexOf(blankReasons), 1)

  // ===== L9: 카드 해시태그 (real, 응답만 바꿔치기 — 백엔드 · DB 는 그대로) =====
  // [샘플] 책은 서버가 빈 목록을 주므로, 브라우저가 받은 /api/recommend 응답의 hashtags 칸만 바꿔 화면에 넘긴다
  //   1번 책: 5개 (화면은 앞 3개만) / 2번 책: 빈 목록 (줄 없음) / 3번 책: HTML 모양 글자 1개 (글자 그대로 보여야 함)
  const L9_TAGS = [['#본격 추리', '#성장', '#사랑', '#치유', '#SF'], [], ['#<b>굵게</b>']]
  const fakeHashtags = async (m) => {
    if (m.method !== 'Fetch.requestPaused') return
    const { requestId, request, responseHeaders } = m.params
    if (request.method !== 'POST') return send('Fetch.continueRequest', { requestId })
    const body = (await send('Fetch.getResponseBody', { requestId })).result
    const data = JSON.parse(body.base64Encoded ? Buffer.from(body.body, 'base64').toString('utf8') : body.body)
    ;(data.books ?? []).forEach((b, i) => (b.hashtags = L9_TAGS[i] ?? []))
    await send('Fetch.fulfillRequest', { requestId, responseCode: 200, responseHeaders, body: Buffer.from(JSON.stringify(data), 'utf8').toString('base64') })
  }
  eventHandlers.push(fakeHashtags)
  await send('Fetch.enable', { patterns: [{ urlPattern: '*/api/recommend', requestStage: 'Response' }] })
  const cardTags = () => ev(`[...document.querySelectorAll('.card')].map(c => [...c.querySelectorAll('.card-tags .card-tag')].map(t => t.textContent))`)
  await go(REAL)
  await search('모험')
  await waitFor(`document.querySelectorAll('.card').length === 3`)
  const shown = await cardTags()
  ok('[L9] 카드에 해시태그 줄: 서버가 준 순서 그대로 보임', JSON.stringify(shown[0]) === JSON.stringify(['#본격 추리', '#성장', '#사랑']), JSON.stringify(shown))
  ok('[L9] 해시태그는 카드마다 최대 3개 (5개를 받아도 3개)', shown.length === 3 && shown.every((t) => t.length <= 3), JSON.stringify(shown.map((t) => t.length)))
  ok('[L9] 해시태그가 빈 목록인 카드는 해시태그 줄 자체가 없음', await ev(`!document.querySelectorAll('.card')[1].querySelector('.card-tags') && !!document.querySelectorAll('.card')[0].querySelector('.card-tags')`))
  ok(
    '[L9] 해시태그 글자는 HTML 로 해석되지 않음 (글자 그대로, 카드 안에 b 요소 · 버튼 · 링크 없음)',
    JSON.stringify(shown[2]) === JSON.stringify(['#<b>굵게</b>']) && (await ev(`document.querySelectorAll('.card b, .card button, .card a').length === 0`)),
    JSON.stringify(shown[2]),
  )
  await shot('L9_hashtags_1280')
  await ev(`document.querySelector('.card').click(), true`)
  await waitFor(`!!document.querySelector('.detail-title')`)
  ok('[L9] 상세 화면에는 해시태그 없음 (결과 카드에만)', await ev(`!document.querySelector('.card-tags') && !document.querySelector('main').innerText.includes('#본격 추리')`))
  await viewport(375, 812)
  await go(REAL)
  await search('모험')
  await waitFor(`document.querySelectorAll('.card').length === 3`)
  await noHScroll('[L9] 해시태그가 있는 결과', 375)
  ok(
    '[L9] 375px: 해시태그가 카드 밖으로 넘치지 않음',
    await ev(`[...document.querySelectorAll('.card')].every(c => { const box = c.getBoundingClientRect(); return [...c.querySelectorAll('.card-tag')].every(t => { const r = t.getBoundingClientRect(); return r.left >= box.left - 0.5 && r.right <= box.right + 0.5 }) })`),
  )
  await shot('L9_hashtags_375')
  await viewport(1280, 900)
  await send('Fetch.disable')
  eventHandlers.splice(eventHandlers.indexOf(fakeHashtags), 1)

  // ===== L9.1: 책 표지 (real, 응답만 바꿔치기 — 백엔드 · DB 는 그대로, 인터넷 없이) =====
  // [샘플] 책은 서버가 cover_url null 을 주므로, 브라우저가 받은 응답의 cover_url 칸만 가짜 주소로 바꾼다
  //   카드 1번: 불러오기 성공 주소 / 2번: 불러오기 실패 주소(404) / 3번: null / 상세: 성공 주소
  // 표지 서버로 가는 요청도 가로채서 성공 주소는 가짜 그림(SVG), 실패 주소는 404 로 바로 답한다 (실제 서버에 가지 않음)
  const COVER_OK = 'https://image.aladin.co.kr/ui-check/fake-cover-ok.svg'
  const COVER_BROKEN = 'https://bookthumb-phinf.pstatic.net/ui-check/fake-cover-broken.jpg'
  const L91_COVERS = [COVER_OK, COVER_BROKEN, null]
  const FAKE_COVER_SVG =
    '<svg xmlns="http://www.w3.org/2000/svg" width="150" height="220" viewBox="0 0 150 220">' +
    '<rect width="150" height="220" fill="#2f6047"/><rect x="12" y="12" width="126" height="196" fill="none" stroke="#f4efe2" stroke-width="2"/>' +
    '<text x="75" y="115" fill="#f4efe2" font-size="18" text-anchor="middle" font-family="sans-serif">FAKE COVER</text></svg>'
  const fakeCovers = async (m) => {
    if (m.method !== 'Fetch.requestPaused') return
    const { requestId, request, responseHeaders } = m.params
    if (request.url === COVER_OK) {
      return send('Fetch.fulfillRequest', { requestId, responseCode: 200, responseHeaders: [{ name: 'Content-Type', value: 'image/svg+xml' }], body: Buffer.from(FAKE_COVER_SVG, 'utf8').toString('base64') })
    }
    if (request.url === COVER_BROKEN) return send('Fetch.fulfillRequest', { requestId, responseCode: 404, body: '' })
    if (!responseHeaders || (request.method !== 'POST' && request.method !== 'GET')) return send('Fetch.continueRequest', { requestId })
    const body = (await send('Fetch.getResponseBody', { requestId })).result
    const data = JSON.parse(body.base64Encoded ? Buffer.from(body.body, 'base64').toString('utf8') : body.body)
    if (Array.isArray(data.books)) data.books.forEach((b, i) => (b.cover_url = L91_COVERS[i] ?? null)) // 추천 응답
    else if (data.isbn13) data.cover_url = COVER_OK // 상세 응답
    await send('Fetch.fulfillRequest', { requestId, responseCode: 200, responseHeaders, body: Buffer.from(JSON.stringify(data), 'utf8').toString('base64') })
  }
  eventHandlers.push(fakeCovers)
  await send('Fetch.enable', {
    patterns: [
      { urlPattern: '*/api/recommend', requestStage: 'Response' },
      { urlPattern: '*/api/books/*', requestStage: 'Response' },
      { urlPattern: 'https://image.aladin.co.kr/ui-check/*', requestStage: 'Request' },
      { urlPattern: 'https://bookthumb-phinf.pstatic.net/ui-check/*', requestStage: 'Request' },
    ],
  })
  /** 카드 표지 상태: 이미지 속성 · 기본 표지(▤) · 상자 크기 */
  const cardCovers = () =>
    ev(`[...document.querySelectorAll('.card')].map(c => { const box = c.querySelector('.card-cover'); const img = box.querySelector('img'); const r = box.getBoundingClientRect()
      return { img: img ? { src: img.getAttribute('src'), loading: img.getAttribute('loading'), referrer: img.getAttribute('referrerpolicy'), alt: img.getAttribute('alt'), loaded: img.complete && img.naturalWidth > 0 } : null,
        fallback: box.textContent.includes('▤') && box.getAttribute('aria-hidden') === 'true', w: Math.round(r.width), h: Math.round(r.height),
        title: c.querySelector('.card-title').textContent } })`)
  /** 이미지가 표지 상자 안에 꽉 차 있는지 (밖으로 넘치지 않음) */
  const imgFitsBox = (boxSel) =>
    ev(`[...document.querySelectorAll(${JSON.stringify(boxSel)})].filter(b => b.querySelector('img')).every(b => { const o = b.getBoundingClientRect(), r = b.querySelector('img').getBoundingClientRect()
      return r.left >= o.left - 0.5 && r.right <= o.right + 0.5 && r.top >= o.top - 0.5 && r.bottom <= o.bottom + 0.5 })`)
  const coverCards = async () => {
    await go(REAL)
    await search('모험')
    await waitFor(`document.querySelectorAll('.card').length === 3`)
    await ev(`document.querySelectorAll('.card').forEach(c => c.scrollIntoView()), window.scrollTo(0, 0), true`) // lazy 이미지도 불러오게
    await waitFor(`(() => { const i = document.querySelectorAll('.card')[0].querySelector('img'); return !!i && i.complete && i.naturalWidth > 0 && !document.querySelectorAll('.card')[1].querySelector('img') })()`)
    return cardCovers()
  }
  let covers = await coverCards()
  const [cOk, cBroken, cNull] = covers
  ok(
    '[L9.1] 표지 주소가 있으면 <img> (lazy · no-referrer · alt="<제목> 표지"), 그림이 실제로 보임',
    !!cOk.img && cOk.img.src === COVER_OK && cOk.img.loading === 'lazy' && cOk.img.referrer === 'no-referrer' && cOk.img.alt === `${cOk.title} 표지` && cOk.img.loaded,
    JSON.stringify(cOk.img),
  )
  ok('[L9.1] 표지 불러오기 실패(onError)면 기본 표지(▤) 그대로', !cBroken.img && cBroken.fallback, JSON.stringify(cBroken))
  ok('[L9.1] 표지 주소가 null 이면 기본 표지(▤) 그대로', !cNull.img && cNull.fallback, JSON.stringify(cNull))
  // 크기는 화면에서 잰 값 = CSS 크기 + 테두리 1px 양쪽 (75×109 → 77×111)
  ok(
    '[L9.1] 표지가 있어도 카드 표지 상자 크기는 기본 표지와 같음 (CSS 75×109, 테두리 포함 77×111)',
    covers.every((c) => c.w === 77 && c.h === 111) && (await imgFitsBox('.card-cover')),
    JSON.stringify(covers.map((c) => [c.w, c.h])),
  )
  await shot('L9.1_cover_1280')
  await ev(`document.querySelector('.card').click(), true`)
  await waitFor(`(() => { const i = document.querySelector('.detail-cover img'); return !!i && i.complete && i.naturalWidth > 0 })()`)
  const detailCover = await ev(`(() => { const box = document.querySelector('.detail-cover'); const img = box.querySelector('img'); const r = box.getBoundingClientRect()
    return { alt: img?.getAttribute('alt'), loading: img?.getAttribute('loading'), referrer: img?.getAttribute('referrerpolicy'), title: document.querySelector('.detail-title').textContent,
      noFallbackText: !box.textContent.includes('표지 이미지 없음'), w: Math.round(r.width), h: Math.round(r.height) } })()`)
  ok(
    '[L9.1] 상세: 표지 <img> (lazy · no-referrer · alt), 상자 크기 그대로 (그리드 칸 184 × CSS 272 + 테두리 = 274)',
    detailCover.alt === `${detailCover.title} 표지` && detailCover.loading === 'lazy' && detailCover.referrer === 'no-referrer' && detailCover.noFallbackText && detailCover.w === 184 && detailCover.h === 274 && (await imgFitsBox('.detail-cover')),
    JSON.stringify(detailCover),
  )
  await shot('L9.1_cover_detail_1280')
  await viewport(375, 812)
  covers = await coverCards()
  await noHScroll('[L9.1] 표지가 있는 결과', 375)
  ok(
    '[L9.1] 375px: 카드 표지 상자 크기 그대로 (CSS 50×79, 테두리 포함 52×81), 이미지가 상자 밖으로 넘치지 않음',
    covers.every((c) => c.w === 52 && c.h === 81) && !!covers[0].img && (await imgFitsBox('.card-cover')),
    JSON.stringify(covers.map((c) => [c.w, c.h])),
  )
  await shot('L9.1_cover_375')
  await ev(`document.querySelector('.card').click(), true`)
  await waitFor(`(() => { const i = document.querySelector('.detail-cover img'); return !!i && i.complete && i.naturalWidth > 0 })()`)
  await noHScroll('[L9.1] 표지가 있는 상세', 375)
  const detail375 = await ev(`(() => { const r = document.querySelector('.detail-cover').getBoundingClientRect(); return [Math.round(r.width), Math.round(r.height)] })()`)
  ok('[L9.1] 375px: 상세 표지 상자 크기 그대로 (CSS 150×220, 테두리 포함 152×222)', detail375[0] === 152 && detail375[1] === 222 && (await imgFitsBox('.detail-cover')), JSON.stringify(detail375))
  await shot('L9.1_cover_detail_375')
  await viewport(1280, 900)
  await send('Fetch.disable')
  eventHandlers.splice(eventHandlers.indexOf(fakeCovers), 1)

  // ===== L9.3: 추천 이유 카드 1문장 · 상세 문장 · 숨김 (real, 응답만 바꿔치기 — 백엔드 · DB 는 그대로) =====
  // [샘플] 책은 reason_detail 이 null 이라, 브라우저가 받은 응답의 reason · reason_detail 칸만 실데이터 모양으로 바꾼다
  //   1번: 상세 2문장 중 가장 긴 조합 (L9.4 R07: 카드 47자 · 상세 79자) / 2번: 근거 없음(둘 다 "" → 숨김) / 3번: HTML 모양 글자 (글자 그대로 보여야 함)
  const L93_REASONS = [
    ['선택하신 기타 문학 형식 장르에서 다시 만나는 인물들의 이야기를 담은 책을 골랐어요.',
      '선택하신 기타 문학 형식 장르에서 다시 만나는 인물들의 이야기를 담은 책을 골랐어요. 세계의 종말 또는 그 이후를 소재로 하는 책이기도 해요.'],
    ['', ''],
    ['<b>굵게</b> 작품이라 추천했어요.', '<i>기울임</i> 작품이에요. <img src=x onerror=alert(1)> 책이기도 해요.'],
  ]
  const fakeReasons = async (m) => {
    if (m.method !== 'Fetch.requestPaused') return
    const { requestId, request, responseHeaders } = m.params
    if (request.method !== 'POST') return send('Fetch.continueRequest', { requestId })
    const body = (await send('Fetch.getResponseBody', { requestId })).result
    const data = JSON.parse(body.base64Encoded ? Buffer.from(body.body, 'base64').toString('utf8') : body.body)
    ;(data.books ?? []).forEach((b, i) => { if (L93_REASONS[i]) [b.reason, b.reason_detail] = L93_REASONS[i] })
    await send('Fetch.fulfillRequest', { requestId, responseCode: 200, responseHeaders, body: Buffer.from(JSON.stringify(data), 'utf8').toString('base64') })
  }
  eventHandlers.push(fakeReasons)
  await send('Fetch.enable', { patterns: [{ urlPattern: '*/api/recommend', requestStage: 'Response' }] })
  /** 결과 카드마다 이유 줄 글자 (줄이 없으면 null) */
  const cardReasons = () => ev(`[...document.querySelectorAll('.card')].map(c => c.querySelector('.card-reason')?.textContent ?? null)`)
  /** i 번째 카드를 눌러 상세로 → 이유 상자 글자(없으면 null) · 상자 안 HTML 요소 수 → 결과로 돌아옴 */
  const detailReasonOf = async (i) => {
    await ev(`document.querySelectorAll('.card')[${i}].click(), true`)
    await waitFor(`!!document.querySelector('.detail-title')`)
    const got = await ev(`(() => { const box = document.querySelector('.detail-reason'); return box ? { text: box.querySelector('p').textContent, tags: box.querySelectorAll('p *').length } : null })()`)
    return got
  }
  const backToResults = async () => {
    await clickText('.link-button', '결과로 돌아가기')
    await waitFor(`document.querySelectorAll('.card').length === 3`)
  }
  await go(REAL)
  await search('모험')
  await waitFor(`document.querySelectorAll('.card').length === 3`)
  const l93Cards = await cardReasons()
  ok('[L9.3] 카드에는 이유 1문장만 (상세의 둘째 문장은 카드에 없음)', l93Cards[0] === L93_REASONS[0][0] && !(await ev(`document.querySelector('.card').textContent.includes('책이기도 해요')`)), JSON.stringify(l93Cards[0]))
  ok('[L9.3] 근거가 없으면(이유 "") 카드에 이유 줄 없음 (나머지 카드는 있음)', l93Cards[1] === null && l93Cards[0] !== null && l93Cards[2] !== null, JSON.stringify(l93Cards))
  ok(
    '[L9.3] 카드 이유의 HTML 모양 글자는 글자 그대로 (b 요소 없음)',
    l93Cards[2] === L93_REASONS[2][0] && (await ev(`document.querySelectorAll('.card-reason *').length === 0`)),
    JSON.stringify(l93Cards[2]),
  )
  await shot('L9.3_reason_1280')
  const detail0 = await detailReasonOf(0)
  ok('[L9.3] 상세 "이 책을 추천한 이유" = reason_detail (1~2문장)', detail0?.text === L93_REASONS[0][1], JSON.stringify(detail0))
  await shot('L9.3_reason_detail_1280')
  await backToResults()
  const detail1 = await detailReasonOf(1)
  ok('[L9.3] 근거가 없으면 상세에 "이 책을 추천한 이유" 상자 없음', detail1 === null, JSON.stringify(detail1))
  await backToResults()
  const detail2 = await detailReasonOf(2)
  ok(
    '[L9.3] 상세 이유의 HTML 모양 글자도 글자 그대로 (i · img 요소 없음)',
    detail2?.text === L93_REASONS[2][1] && detail2.tags === 0 && !(await ev(`!!document.querySelector('main img[src="x"]')`)),
    JSON.stringify(detail2),
  )
  await viewport(375, 812)
  await go(REAL)
  await search('모험')
  await waitFor(`document.querySelectorAll('.card').length === 3`)
  await noHScroll('[L9.3] 긴 이유가 있는 결과', 375)
  ok(
    '[L9.3] 375px: 가장 긴 카드 이유도 카드 밖으로 넘치지 않음',
    await ev(`[...document.querySelectorAll('.card')].every(c => { const box = c.getBoundingClientRect(); const r = c.querySelector('.card-reason')?.getBoundingClientRect(); return !r || (r.left >= box.left - 0.5 && r.right <= box.right + 0.5) })`),
  )
  await shot('L9.3_reason_375')
  await detailReasonOf(0)
  await noHScroll('[L9.3] 긴 상세 이유', 375)
  await shot('L9.3_reason_detail_375')
  await viewport(1280, 900)
  await send('Fetch.disable')
  eventHandlers.splice(eventHandlers.indexOf(fakeReasons), 1)
  // mock 모드: [샘플] 책은 reason_detail 이 null → 상세는 카드 이유 그대로 (지금과 같음)
  await go(MOCK)
  await search('모험')
  await waitFor(`document.querySelectorAll('.card').length > 0`)
  const mockCardReason = (await texts('.card-reason'))[0]
  await ev(`document.querySelector('.card').click(), true`)
  await waitFor(`!!document.querySelector('.detail-title')`)
  ok(
    '[L9.3] mock: [샘플] 이유 그대로, 상세 이유 = 카드 이유 (reason_detail null)',
    mockCardReason?.startsWith("[샘플] '모험' 요청에 대한 임시 추천입니다") && (await texts('.detail-reason p'))[0] === mockCardReason,
    JSON.stringify(mockCardReason),
  )

  // ===== L10: 대출 상태 (새로 추가. 위의 기존 점검은 그대로) =====
  //   mock: [샘플] 책마다 고정한 가짜 상태 + ?mock_loan=slow · unknown · stale · fail 로 대출 조회만 바꿔 봄
  //   real: [샘플] 책은 정보나루를 부르지 않아 "상태 확인 불가" + 응답만 바꿔치기해서 4가지 · 실패 확인 (백엔드 · DB 는 그대로)
  // D4 허락분(12/04, 표 A1 · A2): 카드 아래 대출 안내(L10_NOTE) · 링크 → 그 자리는 AI 추천 안내, 대출 안내 · 링크는 꼬리말 (PM 원문, 맨 위 PM_* 상수)
  const L10_HOME = MAPO_HOME
  /** 카드마다 {제목, 대출 줄 글자, data-status} */
  const loanCards = () =>
    ev(`[...document.querySelectorAll('.card')].map(c => { const l = c.querySelector('.card-loan'); return { title: c.querySelector('.card-title').textContent, loan: l?.textContent ?? null, status: l?.dataset.status ?? null } })`)
  const loanDone = `document.querySelectorAll('.card').length > 0 && [...document.querySelectorAll('.card-loan')].length === document.querySelectorAll('.card').length && [...document.querySelectorAll('.card-loan')].every(e => e.dataset.status !== 'loading')`
  /** 주소로 가서 '모험' 검색 → 카드 3장 → 대출 줄이 다 정해질 때까지 */
  async function loanSearch(url) {
    await go(url)
    await search('모험')
    await waitFor(`document.querySelectorAll('.card').length === 3`)
    return waitFor(loanDone, 9000)
  }
  const byTitle = (cards, part) => cards.find((c) => c.title.includes(part))

  // --- mock 기본: [샘플] 3권 = 대출 가능 · 대출 불가 · 소장 확인 필요 ---
  ok('[L10] mock: 결과 카드 뒤에 대출 줄이 정해짐', await loanSearch(MOCK))
  const l10Mock = await loanCards()
  ok(
    '[L10] mock: 대출 가능 / 대출 불가 / 소장 확인 필요 + 조회 시각(한국 시간)',
    byTitle(l10Mock, '바다로 간 고양이')?.loan === '대출 가능 (조회 기준) · 12월 2일 10:05' && byTitle(l10Mock, '바다로 간 고양이')?.status === 'available' &&
      byTitle(l10Mock, '처음 만나는 우주')?.loan === '대출 불가 (조회 기준) · 12월 2일 10:05' && byTitle(l10Mock, '처음 만나는 우주')?.status === 'unavailable' &&
      byTitle(l10Mock, '조선의 하루')?.loan === '소장 확인 필요' && byTitle(l10Mock, '조선의 하루')?.status === 'check_holding',
    JSON.stringify(l10Mock),
  )
  ok('[L10] 기존 "소장 도서관 n곳" 글자는 그대로', (await texts('.card-meta')).every((m) => /^소장 도서관 \d+곳$/.test(m)))
  // D4 허락분(12/04, 표 A1): 카드 아래 안내 = AI 추천 안내 한 번 (PM 원문 그대로) · 대출 안내 문장은 꼬리말 가운데 줄 (옛 .loan-note 없음)
  // D4 허락분(12/04, 표 A2): 링크 확인(주소 · 새 탭 · rel · 카드 밖)은 그대로, 위치만 꼬리말로
  const l10Note = await ev(`(() => { const p = [...document.querySelectorAll('main .ai-note')]; const a = [...document.querySelectorAll('.site-footer a')]
    return { count: p.length, text: p[0]?.textContent ?? '', foot: document.querySelector('.site-footer-notice')?.textContent ?? '', old: !!document.querySelector('.loan-note'),
      links: a.length, href: a[0]?.getAttribute('href'), target: a[0]?.target, rel: a[0]?.rel, linkText: a[0]?.textContent ?? '', inCard: !!document.querySelector('.card .ai-note, .card a') } })()`)
  ok(
    '[L10] 카드 아래 안내 문구 한 번 (PM 문구 그대로) — D4: AI 추천 안내 · 대출 안내는 꼬리말',
    l10Note.count === 1 && l10Note.text === PM_AI_NOTE && l10Note.foot.startsWith(PM_FOOTER_NOTE) && !l10Note.old,
    JSON.stringify(l10Note),
  )
  ok(
    '[L10] 도서관 홈페이지 링크: 마포중앙도서관 공식 주소 · 새 탭 · noopener noreferrer · 카드(버튼) 밖 — D4: 꼬리말에 1개',
    l10Note.links === 1 && l10Note.href === L10_HOME && l10Note.target === '_blank' && l10Note.rel === 'noopener noreferrer' && l10Note.linkText.includes('마포중앙도서관 홈페이지') && !l10Note.inCard,
    JSON.stringify(l10Note),
  )
  ok('[L10] 카드 안에는 여전히 버튼 · 링크 없음', await ev(`document.querySelectorAll('.card button, .card a').length === 0`))
  ok('[L10] 화면에 "실시간" 글자 없음', !(await ev(`document.body.innerText.includes('실시간')`)))
  const l10Score = await ev(`document.body.innerText.match(/(^|[^\\d.])0\\.\\d{2}(?!\\d)/g) ?? []`)
  ok('[L10] 조회 시각이 생겨도 0.xx 모양 숫자 없음', l10Score.length === 0, JSON.stringify(l10Score))
  const l10Colors = await ev(`[...document.querySelectorAll('.card-loan')].map(e => [e.dataset.status, getComputedStyle(e).color])`)
  const isReddish = (rgb) => { const [r, g, b] = rgb.match(/\d+/g).map(Number); return r > 150 && r > g + 50 && r > b + 50 }
  // D1 허락분(12/02, 표 #7): 강조색이 파랑으로 바뀌어 "대출 가능" 초록 값만 시안 배지 색(#0f7a4b)으로 바꿈. 나머지 규칙(그 색은 대출 가능만 · 빨강 없음)은 그대로
  //   (1단계 계획에서는 3단계였지만, 2단계에서 --accent 가 파랑이 되며 함께 바뀌어야 해서 2단계로 당김)
  const L10_GREEN = 'rgb(15, 122, 75)'
  ok(
    '[L10] 색: "대출 가능"만 녹색 강조, 빨간색 없음',
    l10Colors.every(([, c]) => !isReddish(c)) && l10Colors.find(([s]) => s === 'available')?.[1] === L10_GREEN && l10Colors.filter(([s]) => s !== 'available').every(([, c]) => c !== L10_GREEN),
    JSON.stringify(l10Colors),
  )
  await shot('L10_loan_mock_1280')

  // --- 조회 중: 카드는 그대로 보이고 대출 줄만 "확인 중" ---
  await go(MOCK + '?mock_loan=slow')
  await search('모험')
  await waitFor(`document.querySelectorAll('.card').length === 3`)
  const l10Loading = await loanCards()
  ok(
    '[L10] 조회 중: 카드 3장은 이미 보이고 대출 줄은 "대출 상태 확인 중…"',
    l10Loading.length === 3 && l10Loading.every((c) => c.loan === '대출 상태 확인 중…' && c.status === 'loading'),
    JSON.stringify(l10Loading),
  )
  await shot('L10_loan_loading_1280')
  ok('[L10] 조회가 끝나면 상태로 바뀜', await waitFor(loanDone, 9000))

  // --- 결과 없음 · 이전 조회 ---
  await loanSearch(MOCK + '?mock_loan=unknown')
  const l10Unknown = await loanCards()
  ok('[L10] 결과 없음 → 모든 카드 "상태 확인 불가" (시각 없음)', l10Unknown.every((c) => c.loan === '상태 확인 불가' && c.status === 'unknown'), JSON.stringify(l10Unknown))
  await loanSearch(MOCK + '?mock_loan=stale')
  const l10Stale = await loanCards()
  ok('[L10] 이전 성공 값 → "… · 12월 1일 09:30 (이전 조회)"', l10Stale.every((c) => c.loan === '대출 가능 (조회 기준) · 12월 1일 09:30 (이전 조회)'), JSON.stringify(l10Stale))

  // --- 조회 실패: 결과 화면은 정상, "대출 불가"로 보이지 않음 ---
  await loanSearch(MOCK + '?mock_loan=fail')
  const l10Fail = await loanCards()
  ok(
    '[L10] 대출 조회 실패 → 결과 카드 3장 그대로 · 오류 화면 없음 · 모두 "상태 확인 불가"',
    l10Fail.length === 3 && !(await ev(`!!document.querySelector('.status-error')`)) && l10Fail.every((c) => c.loan === '상태 확인 불가' && c.status === 'unknown'),
    JSON.stringify(l10Fail),
  )
  ok('[L10] 대출 조회 실패를 "대출 불가"로 보이지 않음', !(await ev(`document.body.innerText.includes('대출 불가')`)))
  await shot('L10_loan_fail_1280')

  // --- 375px ---
  await viewport(375, 812)
  await loanSearch(MOCK)
  await noHScroll('[L10] 대출 줄 · 안내 문구가 있는 결과', 375)
  // D4 허락분(12/04, 표 A3): 안내 문구 선택자 .loan-note → main .ai-note (화면 안 확인 그대로)
  ok(
    '[L10] 375px: 대출 줄은 카드 안, 안내 문구는 화면 안',
    await ev(`[...document.querySelectorAll('.card')].every(c => { const box = c.getBoundingClientRect(); const r = c.querySelector('.card-loan').getBoundingClientRect(); return r.left >= box.left - 0.5 && r.right <= box.right + 0.5 }) && document.querySelector('main .ai-note').getBoundingClientRect().right <= 375`),
  )
  await shot('L10_loan_375')
  await viewport(1280, 900)

  // --- real: [샘플] 책 = 정보나루를 부르지 않음 → "상태 확인 불가", 키 · 정보나루 주소가 응답 · 화면에 없음 ---
  const l10Bodies = []
  const l10Reqs = new Set()
  const keepAvailability = async (m) => {
    if (m.method === 'Network.requestWillBeSent' && m.params.request.url.includes('/api/availability')) {
      l10Reqs.add(m.params.requestId)
    } else if (m.method === 'Network.loadingFinished' && l10Reqs.has(m.params.requestId)) {
      const body = (await send('Network.getResponseBody', { requestId: m.params.requestId })).result
      if (body) l10Bodies.push(body.base64Encoded ? Buffer.from(body.body, 'base64').toString('utf8') : body.body)
    }
  }
  eventHandlers.push(keepAvailability)
  ok('[L10] real: 결과 카드 뒤에 대출 줄이 정해짐', await loanSearch(REAL))
  for (let i = 0; i < 30 && l10Bodies.length === 0; i++) await sleep(100)
  eventHandlers.splice(eventHandlers.indexOf(keepAvailability), 1)
  const l10Real = await loanCards()
  ok('[L10] real: [샘플] 책은 모두 "상태 확인 불가"', l10Real.length === 3 && l10Real.every((c) => c.loan === '상태 확인 불가'), JSON.stringify(l10Real))
  ok(
    '[L10] real: 대출 조회 응답 · 화면에 키 · 정보나루 주소 없음 (authKey · data4library)',
    l10Bodies.length > 0 && l10Bodies.every((b) => !/authKey|data4library/i.test(b)) && !(await ev(`/authKey|data4library/i.test(document.documentElement.outerHTML)`)),
    JSON.stringify(l10Bodies.map((b) => b.slice(0, 120))),
  )

  // --- real: 응답만 바꿔치기 → http 쪽이 4가지 · 이전 조회 · 실패를 그대로 그림 ---
  let l10Mode = 'states'
  const l10SentIsbns = []
  const fakeAvailability = async (m) => {
    if (m.method !== 'Fetch.requestPaused') return
    const { requestId, request } = m.params
    const isbns = (new URL(request.url).searchParams.get('isbn13') ?? '').split(',')
    l10SentIsbns.push(isbns)
    if (l10Mode === 'fail') return send('Fetch.fulfillRequest', { requestId, responseCode: 500, responseHeaders: [{ name: 'Content-Type', value: 'text/plain' }], body: Buffer.from('Internal Server Error').toString('base64') })
    const fakes = [
      { status: 'available', checked_at: '2026-12-02T01:05:00Z', stale: false },
      { status: 'unavailable', checked_at: '2026-12-01T14:59:00Z', stale: true },
      { status: 'check_holding', checked_at: '2026-12-02T01:05:00Z', stale: false },
    ]
    const items = isbns.map((isbn13, i) => ({ isbn13, ...(fakes[i] ?? { status: 'unknown', checked_at: null, stale: false }) }))
    await send('Fetch.fulfillRequest', { requestId, responseCode: 200, responseHeaders: [{ name: 'Content-Type', value: 'application/json' }], body: Buffer.from(JSON.stringify({ items }), 'utf8').toString('base64') })
  }
  eventHandlers.push(fakeAvailability)
  await send('Fetch.enable', { patterns: [{ urlPattern: '*/api/availability*', requestStage: 'Request' }] })
  await loanSearch(REAL)
  const l10States = await loanCards()
  ok(
    '[L10] real(응답 바꿔치기): 카드 순서대로 대출 가능 · 대출 불가(이전 조회, 한국 시간 12월 1일 23:59) · 소장 확인 필요',
    l10States[0]?.loan === '대출 가능 (조회 기준) · 12월 2일 10:05' &&
      l10States[1]?.loan === '대출 불가 (조회 기준) · 12월 1일 23:59 (이전 조회)' &&
      l10States[2]?.loan === '소장 확인 필요',
    JSON.stringify(l10States),
  )
  ok('[L10] real: 화면은 결과 카드 3권의 ISBN 을 한 번에(쉼표) 보냄', l10SentIsbns.at(-1)?.length === 3 && l10SentIsbns.at(-1).every((i) => /^\d{13}$/.test(i)), JSON.stringify(l10SentIsbns.at(-1)))
  l10Mode = 'fail'
  await loanSearch(REAL)
  const l10RealFail = await loanCards()
  ok(
    '[L10] real: 대출 조회 500 → 결과 화면 정상, 모두 "상태 확인 불가", "대출 불가" 글자 없음',
    l10RealFail.length === 3 && !(await ev(`!!document.querySelector('.status-error')`)) && l10RealFail.every((c) => c.loan === '상태 확인 불가') && !(await ev(`document.body.innerText.includes('대출 불가')`)),
    JSON.stringify(l10RealFail),
  )
  await send('Fetch.disable')
  eventHandlers.splice(eventHandlers.indexOf(fakeAvailability), 1)

  // ===== L11.1: 같은 취향으로 다른 책 보기 (새로 추가. 위의 기존 점검은 그대로) =====
  //   mock 후보가 [샘플] 3권뿐이라 개발 서버 전용 ?mock_more=few(후보 12권) · many(25권) · expired(기억 없음)로 확인 (api/mockOptions.ts)
  //   real: [샘플] 3권이면 버튼 없음 + 응답만 바꿔치기해서 "기억 없음(404)" 안내 (백엔드 · DB 는 그대로)
  const MORE_BTN = '.results-more-button'
  const MORE_DONE = '이번 취향으로 찾을 수 있는 책을 모두 보여 드렸어요.'
  const MORE_EXPIRED = '처음부터 다시 검색해 주세요.'
  const cardTitlesNow = `[...document.querySelectorAll('.card .card-title')].map(e => e.textContent).join('|')`
  /** 지금 결과 화면: 카드 제목 · 순위 번호 · "n번째 추천" · 버튼 글자 · 아래 안내 */
  const roundView = () =>
    ev(`({
      titles: [...document.querySelectorAll('.card .card-title')].map(e => e.textContent),
      ranks: [...document.querySelectorAll('.card .card-rank')].map(e => e.textContent.replace(/\\D/g, '')).join(','),
      round: document.querySelector('.results-round')?.textContent ?? null,
      button: document.querySelector('${MORE_BTN}')?.textContent ?? null,
      more: document.querySelector('.results-more')?.textContent ?? null,
      moreButtons: [...document.querySelectorAll('.results-more button')].map(b => b.textContent),
    })`)
  /** "같은 취향으로 다른 책 보기"를 누르고 카드가 바뀔 때까지 */
  async function pressMore() {
    const before = await ev(cardTitlesNow)
    await ev(`document.querySelector('${MORE_BTN}').click(), true`)
    return waitFor(`${cardTitlesNow} !== ${JSON.stringify(before)} && !document.querySelector('${MORE_BTN}')?.disabled`, 9000)
  }
  /** 주소로 가서 '모험' 검색 → 카드 n장 */
  async function moreSearch(url, cards) {
    await go(url)
    await search('모험')
    return waitFor(`document.querySelectorAll('.card').length === ${cards}`)
  }
  const distinct = (list) => new Set(list).size === list.length

  // --- mock 기본([샘플] 3권): 1번째는 지금 그대로 (버튼 · 안내 · "n번째" 없음) ---
  await moreSearch(MOCK, 3)
  ok('[L11.1] mock 기본([샘플] 3권 = 다 보여 줌): 다른 책 보기 버튼 · 안내 · "n번째 추천" 없음', await ev(`!document.querySelector('.results-more') && !document.querySelector('.results-round')`))

  // --- 후보 12권: 5 · 5 · 2 · 끝 ---
  ok('[L11.1] mock_more=few: 첫 추천 5권', await moreSearch(MOCK + '?mock_more=few', 5))
  const r1 = await roundView()
  ok('[L11.1] 카드 아래 "같은 취향으로 다른 책 보기 (남은 3번)" · 1번째는 "n번째 추천" 없음', r1.button === '같은 취향으로 다른 책 보기 (남은 3번)' && r1.round === null, JSON.stringify(r1))
  // D4 허락분(12/04, 표 A4): 카드 아래 안내가 AI 추천 안내(.ai-note)로 바뀜 → 선택자만 (순서 확인 그대로)
  ok('[L11.1] 버튼은 카드 목록 · 대출 안내 아래 (카드 안이 아님)', await ev(`(() => { const b = document.querySelector('${MORE_BTN}'); const note = document.querySelector('main .ai-note'); return !b.closest('.card') && (note.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING) !== 0 })()`))
  await ev(`window.scrollTo(0, document.body.scrollHeight), true`)
  ok('[L11.1] 누르면 새 5권으로 바뀜', await pressMore())
  const r2 = await roundView()
  ok(
    '[L11.1] 2번째: 앞 5권과 겹치지 않는 5권 · 순위 번호는 다시 1~5 · "2번째 추천" · 버튼 "(남은 2번)"',
    r2.titles.length === 5 && r2.titles.every((t) => !r1.titles.includes(t)) && r2.ranks === '1,2,3,4,5' && r2.round === '2번째 추천' && r2.button === '같은 취향으로 다른 책 보기 (남은 2번)',
    JSON.stringify(r2),
  )
  ok('[L11.1] 바뀌면 맨 위로 + "2번째 추천"에 포커스 (키보드 · 낭독기가 새 목록 처음부터)', await waitFor(`window.scrollY === 0 && document.activeElement?.classList.contains('results-round')`))
  ok('[L11.1] 대출 줄은 새 5권으로 다시 조회됨', await waitFor(loanDone, 9000))
  await shot('L11_1_more_round2_1280')

  // --- 상세에 갔다 와도 지금 회차 그대로 ---
  await ev(`document.querySelectorAll('.card')[0].click(), true`)
  await waitFor(`[...document.querySelectorAll('.link-button')].some(b => b.textContent.includes('결과로 돌아가기'))`)
  ok('[L11.1] 2번째 회차 책도 상세가 열림', await waitFor(`document.querySelector('.detail-title')?.textContent === ${JSON.stringify(r2.titles[0])}`))
  await clickText('.link-button', '결과로 돌아가기')
  await waitFor(`document.querySelectorAll('.card').length === 5`)
  const r2back = await roundView()
  ok(
    '[L11.1] 상세 → "결과로 돌아가기" → 같은 2번째 회차 5권 · "2번째 추천" · "(남은 2번)" 그대로 (처음으로 돌아가지 않음)',
    JSON.stringify(r2back.titles) === JSON.stringify(r2.titles) && r2back.round === '2번째 추천' && r2back.button === r2.button,
    JSON.stringify(r2back),
  )

  ok('[L11.1] 한 번 더 누르면 남은 2권', await pressMore())
  const r3 = await roundView()
  const r123 = [...r1.titles, ...r2.titles, ...r3.titles]
  ok(
    '[L11.1] 3번째: 2권 · "3번째 추천" · 버튼 숨김 · "모두 보여 드렸어요" + "다른 취향으로 검색"',
    r3.titles.length === 2 && r3.round === '3번째 추천' && r3.button === null && r3.more?.includes(MORE_DONE) && JSON.stringify(r3.moreButtons) === JSON.stringify(['다른 취향으로 검색']),
    JSON.stringify(r3),
  )
  ok('[L11.1] 세 번 합쳐 12권 모두 다르고 빠진 책 없음', r123.length === 12 && distinct(r123), JSON.stringify(r123))
  ok('[L11.1] 끝 안내는 오류 화면이 아님 (role=status, 오류 상자 없음)', await ev(`document.querySelector('.results-more')?.getAttribute('role') === 'status' && !document.querySelector('.status-error, [role=alert]')`))
  await shot('L11_1_more_done_1280')
  await viewport(375, 812)
  await noHScroll('[L11.1] "모두 보여 드렸어요" 안내가 있는 결과', 375)
  ok('[L11.1] 375px: 안내 · 버튼이 화면 안', await ev(`[...document.querySelectorAll('.results-more, .results-more button')].every(e => { const r = e.getBoundingClientRect(); return r.left >= -0.5 && r.right <= 375.5 })`))
  await shot('L11_1_more_done_375')
  await viewport(1280, 900)
  await clickText('.results-more button', '다른 취향으로 검색')
  ok('[L11.1] 문장으로 찾았으면 "다른 취향으로 검색" → 검색 화면 (문장 유지)', await waitFor(`document.querySelector('#query')?.value === '모험'`))

  // --- 후보 25권: 3번 다 쓰면 버튼 숨김 (후보가 남아 있어도) ---
  await moreSearch(MOCK + '?mock_more=many', 5)
  const many = [...(await roundView()).titles]
  const manyButtons = []
  for (let i = 0; i < 3; i++) {
    await pressMore()
    const v = await roundView()
    many.push(...v.titles)
    manyButtons.push(v.button)
  }
  const r4 = await roundView()
  ok(
    '[L11.1] mock_more=many: 남은 3번 → 2번 → 1번 → 버튼 숨김, 4번째 추천에서 "모두 보여 드렸어요"',
    JSON.stringify(manyButtons) === JSON.stringify(['같은 취향으로 다른 책 보기 (남은 2번)', '같은 취향으로 다른 책 보기 (남은 1번)', null]) && r4.round === '4번째 추천' && r4.titles.length === 5 && r4.more?.includes(MORE_DONE),
    JSON.stringify({ manyButtons, r4 }),
  )
  ok('[L11.1] 네 번 합쳐 20권 모두 다름', many.length === 20 && distinct(many), JSON.stringify(many))

  // --- 기억 없음: 오류 화면이 아니라 "처음부터 다시 검색해 주세요" (카드는 그대로) ---
  await moreSearch(MOCK + '?mock_more=expired', 5)
  const expiredBefore = await ev(cardTitlesNow)
  await ev(`document.querySelector('${MORE_BTN}').click(), true`)
  ok('[L11.1] 기억 없음(404) → "처음부터 다시 검색해 주세요" 안내', await waitFor(`document.querySelector('.results-more')?.textContent.includes(${JSON.stringify(MORE_EXPIRED)})`))
  ok(
    '[L11.1] 기억 없음: 카드 5권 그대로 · 오류 화면(.status-error) 없음 · 버튼 숨김 · role=status',
    (await ev(cardTitlesNow)) === expiredBefore && (await ev(`!document.querySelector('.status-error') && !document.querySelector('${MORE_BTN}') && document.querySelector('.results-more').getAttribute('role') === 'status'`)),
  )
  await shot('L11_1_more_expired_1280')
  await clickText('.results-more button', '다시 검색')
  ok('[L11.1] 기억 없음 안내의 "다시 검색" → 검색 화면 (문장 유지)', await waitFor(`document.querySelector('#query')?.value === '모험'`))

  // --- real: [샘플] 3권 → 버튼 없음 (서버가 search_id 를 주지 않음 / 옛 서버면 칸이 없음 — 둘 다 버튼 없음) ---
  await moreSearch(REAL, 3)
  ok('[L11.1] real: [샘플] 3권이면 다른 책 보기 버튼 · 안내 없음', await ev(`!document.querySelector('.results-more') && !document.querySelector('.results-round')`))

  // --- real(응답 바꿔치기): search_id 를 붙여 주고, 다시 보기는 서버 404 → 안내 (http 쪽이 404 를 기억 없음으로 받는지) ---
  const fakeMore = async (m) => {
    if (m.method !== 'Fetch.requestPaused') return
    const { requestId, request, responseHeaders } = m.params
    if (request.url.endsWith('/api/recommend/more')) {
      const sent = JSON.parse(request.postData ?? '{}')
      fakeMore.sent = sent
      return send('Fetch.fulfillRequest', { requestId, responseCode: 404, responseHeaders: [{ name: 'Content-Type', value: 'application/json' }], body: Buffer.from(JSON.stringify({ detail: MORE_EXPIRED }), 'utf8').toString('base64') })
    }
    if (request.method !== 'POST' || !m.params.responseStatusCode) return send('Fetch.continueRequest', { requestId })
    const body = (await send('Fetch.getResponseBody', { requestId })).result
    const data = JSON.parse(body.base64Encoded ? Buffer.from(body.body, 'base64').toString('utf8') : body.body)
    data.search_id = 'A'.repeat(43)
    data.rounds_left = 3
    await send('Fetch.fulfillRequest', { requestId, responseCode: 200, responseHeaders, body: Buffer.from(JSON.stringify(data), 'utf8').toString('base64') })
  }
  eventHandlers.push(fakeMore)
  await send('Fetch.enable', { patterns: [{ urlPattern: '*/api/recommend', requestStage: 'Response' }, { urlPattern: '*/api/recommend/more', requestStage: 'Request' }] })
  await moreSearch(REAL, 3)
  ok('[L11.1] real(바꿔치기): search_id 가 오면 버튼 "(남은 3번)"', (await roundView()).button === '같은 취향으로 다른 책 보기 (남은 3번)')
  await ev(`document.querySelector('${MORE_BTN}').click(), true`)
  ok('[L11.1] real(바꿔치기): 서버 404 → 오류 화면이 아니라 "처음부터 다시 검색해 주세요"', await waitFor(`document.querySelector('.results-more')?.textContent.includes(${JSON.stringify(MORE_EXPIRED)}) && !document.querySelector('.status-error')`))
  ok('[L11.1] real(바꿔치기): 화면은 search_id 하나만 보냄 (본 책 목록 등 다른 칸 없음)', JSON.stringify(fakeMore.sent) === JSON.stringify({ search_id: 'A'.repeat(43) }), JSON.stringify(fakeMore.sent))
  ok('[L11.1] search_id 는 주소 · sessionStorage · localStorage 에 없음', !(await ev(`location.href.includes('AAAAAAAAAA') || JSON.stringify({ ...sessionStorage }).includes('AAAAAAAAAA') || JSON.stringify({ ...localStorage }).includes('AAAAAAAAAA')`)))
  await send('Fetch.disable')
  eventHandlers.splice(eventHandlers.indexOf(fakeMore), 1)

  // =====================================================================
  // 로그인 L1 (11단계에서 새로 추가. 위의 기존 48개는 그대로)
  //   - 가짜(mock) 서버에서 확인한다: 페이지를 다시 열면 가짜 계정·책장이 사라지므로 실제 DB에 아무것도 쌓이지 않음
  //   - 실제(real) 백엔드에서는 DB에 쓰지 않는 것만 확인 (없는 아이디 로그인 실패, 로그인 전 ♡ 안내)
  //   - 샘플 계정: sample01 / sample1234 (api/mock.ts)
  // =====================================================================
  /** input 칸에 값 넣기 (위의 setValue 는 textarea·select 용) */
  const setInput = (sel, v) =>
    ev(`(() => { const el = document.querySelector(${JSON.stringify(sel)});
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(el, ${JSON.stringify(v)});
    el.dispatchEvent(new Event('input', { bubbles: true })); el.dispatchEvent(new FocusEvent('focusout', { bubbles: true })); return true })()`)
  const headerIs = (list) => `JSON.stringify([...document.querySelectorAll('.site-header button')].map(e => e.textContent.trim())) === ${JSON.stringify(JSON.stringify(list))}`
  // L3 1단계 허락(11/25): 헤더에 "취향으로 찾기"
  // D1 허락분(12/02, 표 #1 · #2): 시안 v12 헤더 — 로고 글자 "읽어볼래" · "취향으로 찾기"는 탭으로 · "♡ 내 책장 (n권)" → "내 서재 n권"(숫자 알약 + 낭독기용 "권")
  // D3 허락분(12/03, 표 A2): 탭이 머리말 안으로 · "내 서재 n권" 알약 → 탭 "나만의 도서관 n권" 배지 (권수 · 순서 확인 그대로)
  const LOGGED_OUT = ['읽어볼래', '책 찾기', '나만의 도서관', '로그인', '회원가입']
  const loggedIn = (count, name = '[샘플] 독자님') => ['읽어볼래', '책 찾기', `나만의 도서관 ${count}권`, name, '로그아웃']
  async function mockLogin(id = 'sample01', pw = 'sample1234') {
    await clickText('.site-header button', '로그인')
    await waitFor(`!!document.querySelector('#login-id')`)
    await setInput('#login-id', id)
    await setInput('#login-password', pw)
    await ev(`document.querySelector('.auth-submit').click(), true`)
  }

  await viewport(1280)
  await go(MOCK)

  // ----- 로그인 화면 -----
  await clickText('.site-header button', '로그인')
  ok('[로그인] 헤더 "로그인" → 로그인 화면, 아이디 칸에 커서, 구글 버튼 없음', await waitFor(`document.querySelector('h1')?.textContent === '로그인' && document.activeElement?.id === 'login-id'`) && !(await ev(`/구글|Google/.test(document.querySelector('main').textContent)`)))
  // D1 4단계 새 점검: 로그인 카드 위 로고는 꾸밈 그림(alt="") · 화면 이름은 제목 "로그인" 그대로 · 아이디/비밀번호 이름표는 보이는 글자로 남음
  ok(
    '[D1] 로그인 카드: 위에 "읽어볼래?" 로고(꾸밈 alt="") · 이름표 "아이디" · "비밀번호"는 화면에 보임',
    await ev(`(() => { const img = document.querySelector('.auth-card .auth-logo'); const labels = [...document.querySelectorAll('.auth-card label[for]')].filter(l => l.offsetHeight > 0).map(l => l.textContent)
      return !!img && img.getAttribute('alt') === '' && img.getAttribute('src') === '/readable_logo.svg' && labels.includes('아이디') && labels.includes('비밀번호') })()`),
  )
  // D2 2단계 새 점검: 로그인 카드 새 로고가 실제로 불러와지고 높이 40px 그대로
  const authLogo1280 = await imgInfo('.auth-card .auth-logo')
  ok('[D2] 1280px 로그인 카드: 새 로고 불러와짐, 높이 40px 그대로', !!authLogo1280 && authLogo1280.loaded && authLogo1280.h === 40, JSON.stringify(authLogo1280))
  await setInput('#login-id', 'sample01')
  await setInput('#login-password', 'wrong-pass')
  await ev(`document.querySelector('.auth-submit').click(), true`)
  const wrongPw = await waitFor(`document.querySelector('.auth-error[role=alert]')?.textContent === '아이디 또는 비밀번호가 틀렸어요'`)
  await setInput('#login-id', 'nobody99')
  await setInput('#login-password', 'wrong-pass')
  await ev(`document.querySelector('.auth-submit').click(), true`)
  await sleep(600)
  ok('[로그인] 틀린 비밀번호·없는 아이디 → 같은 문장(role=alert), 비밀번호 칸 비움', wrongPw && (await ev(`document.querySelector('.auth-error')?.textContent === '아이디 또는 비밀번호가 틀렸어요' && document.querySelector('#login-password').value === ''`)))
  await shot('20_login_error_1280')
  await setInput('#login-id', 'sample01')
  await setInput('#login-password', 'sample1234')
  await ev(`document.querySelector('.auth-submit').click(), true`)
  ok('[로그인] 성공 → 들어오기 전 화면(검색) + 헤더 "내 서재 0권 · 로그아웃"', await waitFor(`!!document.querySelector('#query') && ${headerIs(loggedIn(0))}`), JSON.stringify(await texts('.site-header button'))) // L3 1단계 허락(11/25): 헤더에 "취향으로 찾기"(6단계) · "○○님"이 버튼(7단계). D1 허락분(12/02, 표 #2): 새 헤더 목록
  ok('[로그인] 헤더에 "○○님"', (await texts('.site-user'))[0] === '[샘플] 독자님')
  // ----- L3 7단계에서 새로 추가 (위의 기존 점검은 그대로): "○○님" 버튼 → 내 정보 -----
  await clickText('.site-header button', '[샘플] 독자님')
  ok(
    '[L3] 헤더 "○○님"은 버튼 → 내 정보: 닉네임 · "아이디 로그인 · 아이디 sample01" · 계정 안내, "○○님"에 aria-current',
    (await waitFor(`document.querySelector('.myinfo h1')?.textContent === '내 정보'`)) &&
      (await ev(`document.querySelector('.myinfo-nickname')?.textContent === '[샘플] 독자' && document.querySelector('.myinfo-method')?.textContent === '아이디 로그인 · 아이디 sample01'
        && document.querySelector('.myinfo-notice')?.textContent === '아이디 계정과 구글 계정은 서로 다른 계정이에요. 내 서재도 따로예요.'
        && document.querySelector('button.site-user')?.getAttribute('aria-current') === 'page' && !/password|비밀번호|session/i.test(document.querySelector('.myinfo-list').textContent + document.querySelector('.myinfo-notice').textContent)`)),
    // L7 허락분(11/30): "비밀번호" 단어 검사 범위를 화면 전체 → 정보 목록 · 안내로 좁힘 (L7 에서 "비밀번호 변경" 칸이 생김).
    //   원래 뜻 "비밀 값이 화면에 없음"은 아래 [L7] 정보 노출 점검이 대신 확인 (비밀번호 칸 type=password · 입력한 비밀번호가 화면 글자에 없음)
    // D1 허락분(12/02, 표 #5): 계정 안내 문장의 "내 책장" → "내 서재"
  )
  await clickText('.myinfo button', '로그아웃')
  ok(
    '[L3] 내 정보에서 로그아웃 → 로그인 전 헤더 + "내 정보를 보려면 로그인이 필요해요"',
    (await waitFor(headerIs(LOGGED_OUT))) && (await waitFor(`document.querySelector('.myinfo .login-required')?.textContent.includes('내 정보를 보려면 로그인이 필요해요')`)),
  )
  await clickText('.myinfo .login-required button', '로그인')
  await waitFor(`!!document.querySelector('#login-id')`)
  await setInput('#login-id', 'sample01')
  await setInput('#login-password', 'sample1234')
  await ev(`document.querySelector('.auth-submit').click(), true`)
  ok('[L3] 로그인 안 한 내 정보 → 로그인 → 성공하면 내 정보로', await waitFor(`document.querySelector('.myinfo-method')?.textContent === '아이디 로그인 · 아이디 sample01'`))
  await clickText('.site-tab', '책 찾기') // D3 허락분(12/03, 표 A7): 머리말 오른쪽 "책 찾기" 버튼 → 탭 "책 찾기" (같은 동작)
  await waitFor(`!!document.querySelector('#query')`)
  await clickText('.site-header button', '로그아웃')
  ok('[로그인] 로그아웃 → 로그인 전 헤더', await waitFor(headerIs(LOGGED_OUT)))

  // ----- 잠금 (5번 실패) -----
  await clickText('.site-header button', '로그인')
  await waitFor(`!!document.querySelector('#login-id')`)
  for (let i = 0; i < 5; i++) {
    await setInput('#login-id', 'sample01')
    await setInput('#login-password', 'wrong-pass')
    await ev(`document.querySelector('.auth-submit').click(), true`)
    await waitFor(`document.querySelector('#login-password').value === '' && !document.querySelector('.auth-submit').textContent.includes('중')`)
  }
  await setInput('#login-id', 'sample01')
  await setInput('#login-password', 'sample1234')
  await ev(`document.querySelector('.auth-submit').click(), true`)
  ok('[로그인] 5번 실패 → 맞는 비밀번호도 "10분 뒤에 다시 시도" 안내', await waitFor(`document.querySelector('.auth-error')?.textContent === '로그인 시도가 너무 많아요. 10분 뒤에 다시 시도해 주세요.'`))

  // ===== L7 회원정보 수정 · 탈퇴 (mock, 새로 추가. 위의 기존 점검은 그대로) =====
  //   페이지를 다시 열면 가짜 계정이 처음으로 돌아오므로 sample01 로 끝까지 (탈퇴까지) 해도 다음 점검에 영향 없음
  const userButtonIs = (name) => `[...document.querySelectorAll('.site-header button')].some(b => b.textContent === ${JSON.stringify(name + '님')})`
  const myinfoText = `document.querySelector('.myinfo')?.textContent ?? ''`
  await go(MOCK)
  await mockLogin()
  await waitFor(userButtonIs('[샘플] 독자'))
  await clickText('.site-header button', '[샘플] 독자님')
  await waitFor(`!!document.querySelector('.myinfo-nickname-form')`)
  ok(
    '[L7] 내 정보(아이디 회원): 닉네임 변경(지금 닉네임이 채워짐) → 비밀번호 변경 → 회원 탈퇴(되돌릴 수 없다는 경고) 순서, 비밀번호 칸 4개 모두 type=password',
    await ev(`(() => {
      const titles = [...document.querySelectorAll('.myinfo form h2')].map(h => h.textContent)
      const types = ['#myinfo-current-password', '#myinfo-new-password', '#myinfo-new-password-confirm', '#myinfo-withdraw-input'].map(s => document.querySelector(s)?.type)
      return JSON.stringify(titles) === JSON.stringify(['닉네임 변경', '비밀번호 변경', '회원 탈퇴'])
        && document.querySelector('#myinfo-nickname-input').value === '[샘플] 독자'
        && types.every(t => t === 'password')
        && document.querySelector('.myinfo-warning')?.textContent === '탈퇴하면 계정과 내 서재, 추천 반응, 저장한 취향이 모두 지워지고 되돌릴 수 없어요.'
    })()`),
  ) // D1 허락분(12/02, 표 #5): 탈퇴 경고 문장의 "내 책장" → "내 서재"
  //   L11.4 허락분(12/03): 탈퇴하면 함께 지워지는 "추천 반응, 저장한 취향"을 문장에 더함 (비교 방식은 그대로, 결정기록 L11.4 ⑥)
  ok('[L7] 탈퇴 확인(비밀번호)을 입력하기 전에는 "회원 탈퇴" 버튼이 막힘', await ev(`document.querySelector('button.myinfo-withdraw')?.disabled === true`))

  // ----- 닉네임 -----
  const submitIn = (form) => ev(`document.querySelector('${form} button[type=submit]').click(), true`)
  // L7.1 허락분(12/03): [회원 탈퇴]를 누르면 확인 창이 먼저 뜬다 → 창의 [탈퇴하기]를 누르는 한 단계 (기존 탈퇴 점검 4곳에 끼워 넣음, 점검 뜻은 그대로)
  const withdrawDialogOpen = `!!document.querySelector('dialog.withdraw-confirm')?.open`
  const confirmWithdraw = async () => {
    await waitFor(withdrawDialogOpen)
    await ev(`document.querySelector('.withdraw-confirm-ok')?.click(), true`) // 창이 없으면 멈추지 않고 넘어감 (뒤 점검이 FAIL 로 알려 줌)
  }
  await setInput('#myinfo-nickname-input', '책')
  await submitIn('.myinfo-nickname-form')
  ok(
    '[L7] 닉네임 1자 → 칸 오류(가입과 같은 문장) + 커서, 헤더 그대로',
    (await waitFor(`document.querySelector('#myinfo-nickname-input-error')?.textContent === '2~20자로 입력해 주세요 (줄바꿈·보이지 않는 문자는 쓸 수 없어요)' && document.activeElement?.id === 'myinfo-nickname-input'`)) &&
      (await ev(userButtonIs('[샘플] 독자'))),
  )
  await setInput('#myinfo-nickname-input', '<b>굵게</b>')
  await submitIn('.myinfo-nickname-form')
  ok(
    '[L7] XSS: 닉네임 "<b>굵게</b>" → 태그가 아니라 글자 그대로 (내 정보 · 헤더에 <b> 요소 없음)',
    (await waitFor(`document.querySelector('.myinfo-nickname')?.textContent === '<b>굵게</b>'`)) &&
      (await ev(`!document.querySelector('.myinfo-nickname b') && !document.querySelector('.site-header b') && ${userButtonIs('<b>굵게</b>')}`)),
  )
  await setInput('#myinfo-nickname-input', '  책 읽는 밤 ')
  await submitIn('.myinfo-nickname-form')
  ok(
    '[L7] 닉네임 저장(앞뒤 공백 뺌) → 헤더 "책 읽는 밤님" · 내 정보 닉네임 바로 반영 + "닉네임을 바꿨어요"(role=status)',
    await waitFor(`document.querySelector('.myinfo-nickname')?.textContent === '책 읽는 밤' && ${userButtonIs('책 읽는 밤')} && document.querySelector('.myinfo-done[role=status]')?.textContent === '닉네임을 바꿨어요'`),
  )

  // ----- 비밀번호 -----
  const setPasswords = async (current, next, confirm) => {
    await setInput('#myinfo-current-password', current)
    await setInput('#myinfo-new-password', next)
    await setInput('#myinfo-new-password-confirm', confirm)
  }
  await setPasswords('sample1234', 'new-pass-77', 'new-pass-78')
  await submitIn('.myinfo-password-form')
  ok('[L7] 새 비밀번호 확인이 다르면 칸 오류 "비밀번호가 서로 달라요" + 그 칸으로 커서', await waitFor(`document.querySelector('#myinfo-new-password-confirm-error')?.textContent === '비밀번호가 서로 달라요' && document.activeElement?.id === 'myinfo-new-password-confirm'`))
  await setPasswords('sample1234', 'sample1234', 'sample1234')
  await submitIn('.myinfo-password-form')
  ok('[L7] 새 비밀번호가 지금과 같으면 칸 오류 "지금 비밀번호와 다른 비밀번호를 입력해 주세요"', await waitFor(`document.querySelector('#myinfo-new-password-error')?.textContent === '지금 비밀번호와 다른 비밀번호를 입력해 주세요'`))
  await setPasswords('wrong-pass-1', 'new-pass-77', 'new-pass-77')
  await submitIn('.myinfo-password-form')
  ok(
    '[L7] 현재 비밀번호 틀림 → "현재 비밀번호가 틀렸어요"(role=alert) + 현재 비밀번호 칸 비움 · 커서, 로그아웃되지 않음',
    (await waitFor(`document.querySelector('.myinfo-password-form .auth-error[role=alert]')?.textContent === '현재 비밀번호가 틀렸어요' && document.querySelector('#myinfo-current-password').value === '' && document.activeElement?.id === 'myinfo-current-password'`)) &&
      (await ev(userButtonIs('책 읽는 밤'))),
  )
  ok(
    '[L7] 정보 노출: 입력한 비밀번호(맞는 것 · 틀린 것 · 새 것)가 내 정보 화면 글자 어디에도 없음',
    await ev(`!['sample1234', 'wrong-pass-1', 'new-pass-77', 'new-pass-78'].some(p => (${myinfoText}).includes(p))`),
  )
  await setInput('#myinfo-current-password', 'sample1234')
  await submitIn('.myinfo-password-form')
  ok(
    '[L7] 비밀번호 변경 성공 → "비밀번호를 바꿨어요. 다른 기기에서는 모두 로그아웃됐어요." + 칸 3개 비움, 로그인 유지',
    (await waitFor(`document.querySelector('.myinfo-password-form .myinfo-done[role=status]')?.textContent === '비밀번호를 바꿨어요. 다른 기기에서는 모두 로그아웃됐어요.'`)) &&
      (await ev(`['#myinfo-current-password', '#myinfo-new-password', '#myinfo-new-password-confirm'].every(s => document.querySelector(s).value === '') && ${userButtonIs('책 읽는 밤')}`)),
  )
  await shot('50_myinfo_l7_1280')
  await clickText('.myinfo button', '로그아웃')
  await waitFor(headerIs(LOGGED_OUT))
  await mockLogin('sample01', 'sample1234')
  const oldPasswordFails = await waitFor(`document.querySelector('.auth-error')?.textContent === '아이디 또는 비밀번호가 틀렸어요'`)
  await setInput('#login-id', 'sample01')
  await setInput('#login-password', 'new-pass-77')
  await ev(`document.querySelector('.auth-submit').click(), true`)
  ok('[L7] 바꾼 뒤 옛 비밀번호로는 로그인 실패, 새 비밀번호로 로그인 성공 (닉네임도 "책 읽는 밤")', oldPasswordFails && (await waitFor(userButtonIs('책 읽는 밤'))))

  // ----- 탈퇴 -----
  await clickText('.site-header button', '책 읽는 밤님')
  await waitFor(`!!document.querySelector('#myinfo-withdraw-input')`)
  await setInput('#myinfo-withdraw-input', 'wrong-pass-2')
  const withdrawEnabled = await ev(`document.querySelector('button.myinfo-withdraw').disabled === false`)
  await submitIn('.myinfo-withdraw-form')
  await confirmWithdraw() // L7.1 허락분(12/03, 표 #1)
  ok(
    '[L7] 탈퇴: 비밀번호를 넣으면 버튼이 켜지고, 틀리면 "현재 비밀번호가 틀렸어요" + 칸 비움 · 버튼 다시 막힘, 계정 그대로',
    withdrawEnabled &&
      (await waitFor(`document.querySelector('.myinfo-withdraw-form .auth-error[role=alert]')?.textContent === '현재 비밀번호가 틀렸어요' && document.querySelector('#myinfo-withdraw-input').value === '' && document.querySelector('button.myinfo-withdraw').disabled`)) &&
      (await ev(userButtonIs('책 읽는 밤'))),
  )
  await setInput('#myinfo-withdraw-input', 'new-pass-77')
  await submitIn('.myinfo-withdraw-form')
  await confirmWithdraw() // L7.1 허락분(12/03, 표 #2)
  ok(
    '[L7] 탈퇴 성공 → 홈(검색창) + "탈퇴했어요. 그동안 읽어볼래를 이용해 주셔서 고마워요."(role=status) + 로그인 전 헤더',
    (await waitFor(`!!document.querySelector('#query') && document.querySelector('.app-notice[role=status]')?.textContent === '탈퇴했어요. 그동안 읽어볼래를 이용해 주셔서 고마워요.'`)) &&
      (await waitFor(headerIs(LOGGED_OUT))),
  )
  await shot('51_withdrawn_1280')
  await mockLogin('sample01', 'new-pass-77')
  ok('[L7] 탈퇴한 계정으로 로그인 → "아이디 또는 비밀번호가 틀렸어요" (탈퇴했는지도 알려 주지 않음)', await waitFor(`document.querySelector('.auth-error')?.textContent === '아이디 또는 비밀번호가 틀렸어요'`))

  // ----- 375px -----
  await go(MOCK)
  await viewport(375, 812)
  await mockLogin()
  await waitFor(userButtonIs('[샘플] 독자'))
  await clickText('.site-header button', '[샘플] 독자님')
  await waitFor(`!!document.querySelector('.myinfo-withdraw-form')`)
  await noHScroll('[L7] 내 정보 (닉네임 · 비밀번호 · 탈퇴)', 375)
  await shot('52_myinfo_l7_375')
  await viewport(1280)

  // ===== L7.1 탈퇴 확인 창 (mock, 새로 추가. 위의 L7 점검은 [탈퇴하기] 한 줄만 끼움) =====
  //   mock 에는 진짜 네트워크 요청이 없어서 요청 수는 real 에서 직접 센다 (아래 [L7.1][real]).
  //   여기서는 "틀린 비밀번호로 창을 닫으면 오류 문장이 안 뜬다 · 계정 그대로" 로 요청이 없었음을 간접 확인
  const withdrawDialogGone = `!document.querySelector('dialog.withdraw-confirm')`
  async function openMyInfoForWithdraw(url = MOCK) {
    await go(url) // 페이지를 다시 열면 가짜 계정이 처음으로 돌아옴 (위에서 sample01 을 탈퇴시켰어도)
    await mockLogin()
    await waitFor(userButtonIs('[샘플] 독자'), 15000)
    await clickText('.site-header button', '[샘플] 독자님')
    await waitFor(`!!document.querySelector('#myinfo-withdraw-input')`)
  }
  /** 화면 낭독기가 받는 창(dialog)의 이름 · 설명 (크롬 접근성 나무 그대로) */
  async function axDialogs() {
    await send('Accessibility.enable')
    const r = await send('Accessibility.getFullAXTree')
    await send('Accessibility.disable')
    return (r.result?.nodes ?? [])
      .filter((n) => !n.ignored && n.role?.value === 'dialog')
      .map((n) => ({ name: n.name?.value ?? '', description: n.description?.value ?? '' }))
  }
  /** 진짜 마우스로 누르기 (CDP. 사람이 누른 것과 같아서 브라우저가 "사용자가 움직였다"로 봄) */
  async function realClick(sel) {
    const p = await ev(`(() => { const r = document.querySelector(${JSON.stringify(sel)})?.getBoundingClientRect(); return r ? { x: r.x + r.width / 2, y: r.y + r.height / 2 } : null })()`)
    if (!p) return // 없으면 누르지 않음 (뒤 점검이 FAIL 로 알려 줌)
    for (const type of ['mousePressed', 'mouseReleased']) await send('Input.dispatchMouseEvent', { type, x: p.x, y: p.y, button: 'left', clickCount: 1 })
    await sleep(60)
  }
  const WITHDRAW_TEXT = '탈퇴하면 계정과 내 서재, 추천 반응, 저장한 취향이 모두 지워지고 되돌릴 수 없어요.'

  await openMyInfoForWithdraw()
  await setInput('#myinfo-withdraw-input', 'wrong-pass-9') // 틀린 비밀번호: 요청이 갔다면 오류 문장이 뜬다
  await submitIn('.myinfo-withdraw-form')
  ok(
    '[L7.1] [회원 탈퇴] → 바로 보내지 않고 확인 창: 제목 "정말 탈퇴하시겠어요?" · 본문(되돌릴 수 없음) · 버튼 [취소] [탈퇴하기] · 처음 포커스 [취소]',
    (await waitFor(withdrawDialogOpen)) &&
      (await ev(`(() => { const d = document.querySelector('dialog.withdraw-confirm')
        return document.getElementById(d.getAttribute('aria-labelledby'))?.textContent === '정말 탈퇴하시겠어요?'
          && document.getElementById(d.getAttribute('aria-describedby'))?.textContent === ${JSON.stringify(WITHDRAW_TEXT)}
          && JSON.stringify([...d.querySelectorAll('.withdraw-confirm-buttons button')].map(b => b.textContent)) === '["취소","탈퇴하기"]'
          && document.activeElement === d.querySelector('.withdraw-confirm-cancel')
          && document.body.classList.contains('modal-open') })()`)),
  )
  const dialogsAx = await axDialogs()
  ok(
    '[L7.1] 낭독기: 창 이름 = "정말 탈퇴하시겠어요?" · 설명 = 본문 (aria-labelledby · aria-describedby)',
    dialogsAx.length === 1 && dialogsAx[0].name === '정말 탈퇴하시겠어요?' && dialogsAx[0].description === WITHDRAW_TEXT,
    JSON.stringify(dialogsAx),
  )
  await shot('53_withdraw_confirm_1280')

  // 닫는 4가지: 창만 닫힘 · 입력값 그대로 · 포커스 [회원 탈퇴] · 오류 문장 없음(요청 없음) · 로그인 그대로
  const closeWays = {
    '[취소]': () => ev(`document.querySelector('.withdraw-confirm-cancel')?.click(), true`),
    Esc: () => press('Escape'),
    '×': () => ev(`document.querySelector('.withdraw-confirm-close')?.click(), true`),
    '바깥 클릭': () => clickBackdrop(),
  }
  for (const [how, doClose] of Object.entries(closeWays)) {
    if (!(await ev(withdrawDialogOpen))) {
      await submitIn('.myinfo-withdraw-form')
      await waitFor(withdrawDialogOpen)
    }
    await doClose()
    const closed = await waitFor(`${withdrawDialogGone} && document.activeElement === document.querySelector('button.myinfo-withdraw')`)
    await sleep(800) // 가짜 응답 시간(400ms)보다 넉넉히: 요청이 갔다면 이 사이에 오류 문장이 뜬다
    ok(
      `[L7.1] ${how} → 창만 닫힘 · 입력값 그대로 · 포커스는 [회원 탈퇴] · 오류 문장 없음(요청 안 감) · 로그인 그대로`,
      closed &&
        (await ev(`document.querySelector('#myinfo-withdraw-input').value === 'wrong-pass-9' && !document.querySelector('.myinfo-withdraw-form .auth-error')
          && !document.body.classList.contains('modal-open') && ${userButtonIs('[샘플] 독자')}`)),
    )
  }

  // [탈퇴하기]에서만 보냄: 틀린 비밀번호 → 창 닫히고 L7 그대로(안내 · 칸 비움) + 포커스는 입력 칸
  await submitIn('.myinfo-withdraw-form')
  await waitFor(withdrawDialogOpen)
  await ev(`document.querySelector('.withdraw-confirm-ok')?.click(), true`)
  ok(
    '[L7.1] [탈퇴하기] → 틀린 비밀번호: 창 닫히고 "현재 비밀번호가 틀렸어요" + 칸 비움 + 포커스는 입력 칸, 로그인 그대로',
    await waitFor(`${withdrawDialogGone} && document.querySelector('.myinfo-withdraw-form .auth-error[role=alert]')?.textContent === '현재 비밀번호가 틀렸어요'
      && document.querySelector('#myinfo-withdraw-input').value === '' && document.activeElement?.id === 'myinfo-withdraw-input' && ${userButtonIs('[샘플] 독자')}`),
  )

  // 보내는 동안 잠금 (가짜 응답 2초): [탈퇴하기] "탈퇴하는 중…" · [취소] · × 막힘 · Esc 두 번에도 창 그대로
  await openMyInfoForWithdraw(MOCK + '?mock_delay=2000')
  await setInput('#myinfo-withdraw-input', 'wrong-pass-9')
  await submitIn('.myinfo-withdraw-form')
  await waitFor(withdrawDialogOpen)
  await realClick('.withdraw-confirm-ok')
  const lockedWhileSending = await waitFor(`(() => { const ok = document.querySelector('.withdraw-confirm-ok')
    return ok?.disabled && ok.textContent === '탈퇴하는 중…' && document.querySelector('.withdraw-confirm-cancel').disabled && document.querySelector('.withdraw-confirm-close').disabled })()`, 1500)
  await press('Escape')
  await press('Escape')
  const stillOpen = await ev(withdrawDialogOpen)
  ok('[L7.1] 보내는 동안: [탈퇴하기] "탈퇴하는 중…"으로 막힘 · [취소] · × 막힘 · Esc 를 두 번 눌러도 창 그대로', lockedWhileSending && stillOpen === true)
  ok(
    '[L7.1] 보낸 뒤 결과(틀린 비밀번호)가 오면 창 닫히고 안내',
    await waitFor(`${withdrawDialogGone} && document.querySelector('.myinfo-withdraw-form .auth-error[role=alert]')?.textContent === '현재 비밀번호가 틀렸어요'`, 6000),
  )

  // 375px: 가운데 창 · 넘침 없음 · 버튼 한 줄 반반
  await openMyInfoForWithdraw()
  await viewport(375, 812)
  await setInput('#myinfo-withdraw-input', 'wrong-pass-9')
  await submitIn('.myinfo-withdraw-form')
  await waitFor(withdrawDialogOpen)
  await noHScroll('[L7.1] 탈퇴 확인 창', 375)
  ok(
    '[L7.1] 375px: 창이 화면 안(양옆 여백) · [취소] [탈퇴하기] 한 줄에 같은 폭',
    await ev(`(() => { const d = document.querySelector('dialog.withdraw-confirm')?.getBoundingClientRect()
      const [c, o] = [...document.querySelectorAll('.withdraw-confirm-buttons button')].map(b => b.getBoundingClientRect())
      if (!d || !c || !o) return false
      return d.left >= 8 && d.right <= 375 - 8 && Math.abs(c.top - o.top) < 1 && Math.abs(c.width - o.width) < 2 })()`),
    await ev(`JSON.stringify(document.querySelector('dialog.withdraw-confirm')?.getBoundingClientRect() ?? '창 없음')`),
  )
  await shot('54_withdraw_confirm_375')
  await press('Escape')
  await waitFor(withdrawDialogGone)
  await viewport(1280)

  // ----- 회원가입 -----
  await go(MOCK)
  await clickText('.site-header button', '회원가입')
  await waitFor(`document.querySelector('h1')?.textContent === '회원가입'`)
  await ev(`document.querySelector('.auth-submit').click(), true`)
  ok('[회원가입] 빈 채로 가입하기 → 칸마다 오류 5개 + 첫 칸에 커서 + aria-invalid', await waitFor(`document.querySelectorAll('.field-error').length === 5 && document.activeElement?.id === 'signup-login-id' && document.activeElement.getAttribute('aria-invalid') === 'true'`))
  ok('[회원가입] 개인정보 안내 문구 (이메일·전화번호는 받지 않음)', (await texts('.auth-notice'))[0]?.includes('이메일과 전화번호는 받지 않아요.'))
  // L11.2 4단계 새 점검: 추천 반응도 저장하므로 안내에 "추천 반응"이 들어가야 사실과 같음 (결정기록 L11.2 ⑦)
  // L11.4 허락분(12/03): 저장한 취향도 저장하므로 문장에 "저장한 취향"을 더함 (비교 방식은 그대로, 결정기록 L11.4 ⑥)
  ok(
    '[L11.2] 회원가입 개인정보 안내 = "읽어볼래는 아이디, 닉네임, 암호화된 비밀번호, 내 서재 목록, 추천 반응, 저장한 취향만 저장해요. 이메일과 전화번호는 받지 않아요."',
    (await texts('.auth-notice'))[0] === '읽어볼래는 아이디, 닉네임, 암호화된 비밀번호, 내 서재 목록, 추천 반응, 저장한 취향만 저장해요. 이메일과 전화번호는 받지 않아요.',
    (await texts('.auth-notice'))[0],
  )
  await shot('21_signup_errors_1280')
  await setInput('#signup-login-id', 'Reader01')
  ok('[회원가입] 대문자 아이디 → 규칙 오류', (await texts('#signup-login-id-error'))[0] === '영어 소문자와 숫자로 4~20자를 입력해 주세요')
  await setInput('#signup-login-id', 'sample01')
  await setInput('#signup-nickname', '책벌레')
  await setInput('#signup-password', 'abcd1234')
  await setInput('#signup-confirm', 'abcd1235')
  ok('[회원가입] 비밀번호 확인이 다르면 오류', (await texts('#signup-confirm-error'))[0] === '비밀번호가 서로 달라요')
  await setInput('#signup-confirm', 'abcd1234')
  await ev(`document.querySelector('.checkbox-line input').click(), true`)
  await ev(`document.querySelector('.auth-submit').click(), true`)
  ok('[회원가입] 이미 있는 아이디 → 아이디 칸에 "이미 사용 중인 아이디예요"', await waitFor(`document.querySelector('#signup-login-id-error')?.textContent === '이미 사용 중인 아이디예요'`))
  await setInput('#signup-login-id', 'reader01')
  await ev(`document.querySelector('.auth-submit').click(), true`)
  ok('[회원가입] 성공 → 바로 로그인 (헤더 "책벌레님")', await waitFor(`(document.querySelector('.site-user')?.textContent ?? '') === '책벌레님'`))

  // ----- ♡ 버튼 · 이어서 담기 -----
  await go(MOCK)
  await search('모험') // L3.2 허락분(12/04, 표 A1): 추가 질문 없이 바로 결과
  await waitFor(`document.querySelectorAll('.card').length === 3`)
  // D1 허락분(12/02, 표 #2 · #4 · #5): 이 아래 ♡ · 책장 점검은 화면 글자 "내 책장" → "내 서재", 헤더 목록 → loggedIn(n) 만 바꿈 (확인하는 동작 · 개수는 그대로)
  ok('[♡] 결과 카드마다 "♡ 내 서재에 담기" (aria-pressed=false), 카드 버튼과 형제', await ev(`(() => { const b = [...document.querySelectorAll('.card-save')]; return b.length === 3 && b.every(x => x.textContent === '♡ 내 서재에 담기' && x.getAttribute('aria-pressed') === 'false' && x.parentElement.tagName === 'LI' && x.previousElementSibling.classList.contains('card')) && document.querySelectorAll('.card button').length === 0 })()`))
  // D1 4단계 새 점검 (김경 요청 12/02): 하트만 보이는 ♡ 에도 화면 낭독기 이름이 남아 있는지 — 브라우저가 계산한 이름 그대로 확인
  //   ♡ 모양은 aria-hidden 이라 이름에 안 들어가야 하고(→ "♡ 내 서재에 담기"가 아니라 "내 서재에 담기"), 눌림 상태도 같이 읽혀야 함
  const axLoggedOut = await axButtons('내 서재에 담')
  ok(
    '[D1] 1280px: 하트만 보이는 카드 ♡ 3개의 낭독기 이름 = "내 서재에 담기" (눌림 아님), ♡ 기호는 이름에 없음',
    axLoggedOut.length === 3 && axLoggedOut.every((b) => b.name === '내 서재에 담기' && b.pressed === 'false'),
    JSON.stringify(axLoggedOut),
  )
  await ev(`document.querySelectorAll('.card-save')[0].click(), true`)
  ok('[♡] 로그인 전 ♡ → "내 서재에 담으려면 로그인이 필요해요" (결과 화면 그대로)', await waitFor(`document.querySelector('.login-required')?.textContent.includes('내 서재에 담으려면 로그인이 필요해요') && document.querySelectorAll('.card').length === 3`))
  await clickText('.login-required button', '로그인')
  await waitFor(`!!document.querySelector('#login-id')`)
  await setInput('#login-id', 'sample01')
  await setInput('#login-password', 'sample1234')
  await ev(`document.querySelector('.auth-submit').click(), true`)
  ok('[♡] 로그인 성공 → 결과로 돌아와 그 책을 이어서 담음 (♥ 담김 · 헤더 1권 · 안내)', await waitFor(`document.querySelectorAll('.card-save')[0]?.textContent === '♥ 내 서재에 담김' && document.querySelectorAll('.card-save')[0].getAttribute('aria-pressed') === 'true' && ${headerIs(loggedIn(1))} && !!document.querySelector('.app-notice[role=status]')`)) // L3 1단계 허락(11/25): 헤더에 "취향으로 찾기"(6단계) · "○○님"이 버튼(7단계)
  await shot('22_results_saved_1280')
  const axSaved = await axButtons('내 서재에 담')
  ok(
    '[D1] 1280px: 담은 카드 ♥ 의 낭독기 이름 = "내 서재에 담김" (눌림), 나머지 2개는 "내 서재에 담기"',
    JSON.stringify(axSaved) === JSON.stringify([{ name: '내 서재에 담김', pressed: 'true' }, { name: '내 서재에 담기', pressed: 'false' }, { name: '내 서재에 담기', pressed: 'false' }]),
    JSON.stringify(axSaved),
  )
  await ev(`document.querySelectorAll('.card-save')[1].click(), true`)
  await waitFor(`document.querySelectorAll('.card-save')[1]?.textContent === '♥ 내 서재에 담김'`)
  await ev(`document.querySelectorAll('.card-save')[1].click(), true`)
  ok('[♡] 다시 누르면 빠짐 (헤더 1권)', await waitFor(`document.querySelectorAll('.card-save')[1]?.textContent === '♡ 내 서재에 담기' && ${headerIs(loggedIn(1))}`)) // L3 1단계 허락(11/25): 헤더에 "취향으로 찾기"(6단계) · "○○님"이 버튼(7단계)
  await ev(`document.querySelectorAll('.card')[1].click(), true`)
  await waitFor(`!!document.querySelector('.detail-title')`)
  await ev(`document.querySelector('.detail-save').click(), true`)
  ok('[♡] 상세 ♡ → 담김, 헤더 2권', await waitFor(`document.querySelector('.detail-save')?.textContent === '♥ 내 서재에 담김' && ${headerIs(loggedIn(2))}`)) // L3 1단계 허락(11/25): 헤더에 "취향으로 찾기"(6단계) · "○○님"이 버튼(7단계)
  const axDetail = await axButtons('내 서재에 담')
  ok('[D1] 상세 ♡(이유 상자 아래로 옮김)의 낭독기 이름 = "내 서재에 담김" (눌림)', JSON.stringify(axDetail) === JSON.stringify([{ name: '내 서재에 담김', pressed: 'true' }]), JSON.stringify(axDetail))
  // ----- D3 2단계 새 점검: 탭 "나만의 도서관" 배지 · 로그인 후 머리말 한 줄 -----
  //   크롬은 숨김 글자 "권" 앞에 띄어쓰기를 넣어 "나만의 도서관 2 권"으로 넘긴다 (읽는 소리는 같음) → 띄어쓰기를 빼고 비교
  const axTab = await axButtons('나만의 도서관')
  ok(
    '[D3] 로그인 후 탭 배지: 화면 숫자 "2" + 숨김 글자 "권", 낭독기 이름 = "나만의 도서관 2권"(띄어쓰기 무시), 상세 화면은 탭 표시(aria-current) 없음',
    axTab.length === 1 && axTab[0].name.replace(/\s+/g, '') === '나만의도서관2권' &&
      (await ev(`(() => { const c = document.querySelector('.site-tab .site-count'); return !!c && c.firstChild?.nodeValue === '2' && c.querySelector('.visually-hidden')?.textContent === '권'
        && !document.querySelector('.site-tab[aria-current]') })()`)),
    JSON.stringify(axTab),
  )
  const fitIn1280 = await headerFit(1280)
  ok(
    '[D3] 1280px (로그인 후): 로고 · 탭 · 회원 메뉴(○○님 · 로그아웃)가 겹치지 않고 한 줄 · 화면 안, 회원 메뉴에 "책 찾기" · "내 서재" 없음',
    JSON.parse(fitIn1280).ok &&
      (await ev(`(() => { const r = (s) => document.querySelector(s).getBoundingClientRect(); const m = (x) => (x.top + x.bottom) / 2
        return Math.abs(m(r('.site-header .brand')) - m(r('.site-header .site-nav'))) < 4 && Math.abs(m(r('.site-header .site-tabs')) - m(r('.site-header .site-nav'))) < 4
          && JSON.stringify([...document.querySelectorAll('.site-nav button')].map(b => b.textContent)) === JSON.stringify(['[샘플] 독자님', '로그아웃']) })()`)),
    fitIn1280,
  )

  // ----- 내 서재 (D1: 예전 "내 책장") -----
  await clickText('.site-header button', '나만의 도서관') // D3 허락분(12/03, 표 A11): 머리말 "내 서재" → 탭 "나만의 도서관"
  ok('[책장] 목록 2권 (최근에 담은 순)', await waitFor(`document.querySelectorAll('.shelf-row').length === 2`) && (await texts('.shelf-title'))[1] === '[샘플] 바다로 간 고양이', JSON.stringify(await texts('.shelf-title')))
  // L11.5 새로: mock 모드에서도 서재 배지가 가짜 대출 조회로 정해짐 (짧은 글자 4가지 중 하나, 결과 카드의 "(조회 기준)" 없음)
  const SHELF_BADGES = ['대출 가능', '대출 불가', '소장 확인 필요', '상태 확인 불가']
  ok(
    '[L11.5] mock: 서재 배지가 대출 조회 뒤 정해짐 (대출 가능 · 대출 불가 · 소장 확인 필요 · 상태 확인 불가 중 하나)',
    await waitFor(`(() => { const t = [...document.querySelectorAll('.shelf-row .shelf-loan')].map(e => e.textContent); return t.length === 2 && t.every(x => ${JSON.stringify(SHELF_BADGES)}.includes(x)) })()`),
    JSON.stringify(await texts('.shelf-row .shelf-loan')),
  )
  await clickShelfButton('상세 보기') // L11.5 허락분(12/06, 표 A1): 글자 버튼 → 이름 "<제목> 상세 보기" 버튼
  await waitFor(`!!document.querySelector('.detail-title')`)
  ok('[책장] 상세 보기 → "← 내 서재로 돌아가기", 추천 이유 상자 없음', (await texts('.page-top .link-button'))[0] === '← 내 서재로 돌아가기' && !(await ev(`!!document.querySelector('.detail-reason')`)))
  await clickText('.link-button', '내 서재로 돌아가기')
  await waitFor(`document.querySelectorAll('.shelf-row').length === 2`)
  await clickShelfButton('내 서재에서 빼기') // L11.5 허락분(12/06, 표 A2): [빼기] 글자 버튼 → × (이름 "<제목> 내 서재에서 빼기")
  ok('[책장] 빼기 → "내 서재에서 뺄까요?" (커서는 취소)', await waitFor(`document.querySelector('.shelf-confirm')?.textContent.includes('내 서재에서 뺄까요?') && document.activeElement?.textContent === '취소'`))
  await shot('23_shelf_confirm_1280')
  await clickText('.shelf-confirm button', '취소')
  const keptAfterCancel = await waitFor(`!document.querySelector('.shelf-confirm') && document.querySelectorAll('.shelf-row').length === 2`)
  await clickShelfButton('내 서재에서 빼기') // L11.5 허락분(12/06, 표 A3): A2 와 같음
  await waitFor(`!!document.querySelector('.shelf-confirm')`)
  await ev(`document.querySelector('.shelf-confirm-yes').click(), true`)
  ok('[책장] 취소하면 그대로, 빼기 확인하면 1권 + 헤더 1권', keptAfterCancel && (await waitFor(`document.querySelectorAll('.shelf-row').length === 1 && ${headerIs(loggedIn(1))}`))) // L3 1단계 허락(11/25): 헤더에 "취향으로 찾기"(6단계) · "○○님"이 버튼(7단계)
  await clickText('.site-header button', '로그아웃')
  ok('[책장] 로그아웃 → 내 서재는 "로그인이 필요해요" 안내', await waitFor(`document.querySelector('.login-required')?.textContent.includes('내 서재를 보려면 로그인이 필요해요')`))

  // ----- 휴대폰 폭 -----
  await viewport(375)
  await go(MOCK)
  await noHScroll('[로그인] 로그인 전 헤더', 375)
  await mockLogin()
  await waitFor(`!!document.querySelector('.site-user')`)
  await search('모험') // L3.2 허락분(12/04, 표 A1): 추가 질문 없이 바로 결과
  await waitFor(`document.querySelectorAll('.card').length === 3`)
  await noHScroll('[로그인] 로그인 후 헤더 + 결과 카드 ♡', 375)
  const fitIn = await headerFit()
  ok('[D2] 375px (로그인 후): 헤더 로고 · 탭 · 회원 메뉴(○○님 · 로그아웃 포함)가 겹치지 않고 모두 화면 안', JSON.parse(fitIn).ok, fitIn) // D3 허락분(12/03, 표 A13): 상자 셋
  ok('[♡] 375px: 카드 ♡는 하트만 보이고(글자는 낭독기용), 제목과 겹치지 않음', await ev(`(() => { const b = document.querySelector('.card-save').getBoundingClientRect(); const r = document.createRange(); r.selectNodeContents(document.querySelector('.card-title')); return b.width < 50 && document.querySelector('.card-save').textContent === '♡ 내 서재에 담기' && [...r.getClientRects()].every(x => x.right <= b.left + 1 || x.top >= b.bottom - 1) })()`))
  await shot('24_results_logged_in_375')
  const ax375 = await axButtons('내 서재에 담')
  ok(
    '[D1] 375px: 하트만 보이는 ♡ 3개에도 낭독기 이름이 남음 ("내 서재에 담기" = 눌림 아님 / "내 서재에 담김" = 눌림)',
    ax375.length === 3 && ax375.every((b) => (b.name === '내 서재에 담기' && b.pressed === 'false') || (b.name === '내 서재에 담김' && b.pressed === 'true')),
    JSON.stringify(ax375),
  )
  await clickText('.site-header button', '로그아웃')
  await waitFor(headerIs(LOGGED_OUT))
  await clickText('.site-header button', '회원가입')
  await waitFor(`document.querySelector('h1')?.textContent === '회원가입'`)
  await noHScroll('[회원가입] 화면', 375)
  // D2 2단계 새 점검: 375px 회원가입 · 로그인 카드 로고 (높이 40px 그대로, 카드 밖으로 넘치지 않음) + 사진
  const authFits = `(() => { const i = document.querySelector('.auth-card .auth-logo').getBoundingClientRect(); const c = document.querySelector('.auth-card').getBoundingClientRect(); return Math.round(i.height) === 40 && i.left >= c.left && i.right <= c.right })()`
  ok('[D2] 375px 회원가입 카드: 새 로고 높이 40px, 카드 안', await ev(authFits))
  // D4 허락분(12/04, 표 A7): 회원가입 화면에 머리말이 없어짐 → 화면 안 "이미 계정이 있으신가요? 로그인" 버튼으로 (로그인 화면으로 가는 뜻 그대로)
  await clickText('.auth-switch button', '로그인')
  await waitFor(`document.querySelector('h1')?.textContent === '로그인'`)
  await noHScroll('[D2] 로그인 화면 (새 로고)', 375)
  ok('[D2] 375px 로그인 카드: 새 로고 높이 40px, 카드 안', await ev(authFits))
  await shot('D2_login_375')
  await viewport(1280)

  // ----- 로그인 확인이 실패해도 검색은 그대로 -----
  await go(MOCK + '?mock_fail=server')
  ok('[로그인] ?mock_fail=server: 로그인 확인 실패 → 로그인 전 헤더, 검색 화면 그대로', await waitFor(`!!document.querySelector('#query') && ${headerIs(LOGGED_OUT)}`))

  // =====================================================================
  // L11.2 추천 반응 버튼 (3단계에서 새로 추가. 위의 기존 점검은 그대로)
  //   - 가짜(mock): 페이지를 다시 열면 가짜 반응이 모두 사라지므로 점검끼리 영향 없음
  //   - 실제(real): 반응 · 로그인 확인 응답을 브라우저 안에서 가짜로 바꿔치기 → 서버 DB 에는 아무것도 쓰지 않음
  // =====================================================================
  const REACTION_NAMES = ['별로예요', '보통이에요', '좋아요']
  const pressedNow = `JSON.stringify([...document.querySelectorAll('.reaction-button')].map(b => b.getAttribute('aria-pressed')))`
  /** 별로예요 · 보통이에요 · 좋아요 순서의 눌림 상태가 이것과 같은지 */
  const pressedIs = (list) => `(${pressedNow} === ${JSON.stringify(JSON.stringify(list))})`
  const NONE = ['false', 'false', 'false']
  /** 반응 버튼 3개가 있고 모두 누를 수 있음 (불러오기 · 보내기가 끝남) */
  const reactionsReady = `(document.querySelectorAll('.reaction-button').length === 3 && [...document.querySelectorAll('.reaction-button')].every(b => !b.disabled))`
  const pressReaction = (label) =>
    ev(`(() => { const b = [...document.querySelectorAll('.reaction-button')].find(x => x.title === ${JSON.stringify(label)}); if (!b) return false; b.click(); return true })()`)
  const axReactions = async () => (await axButtons('')).filter((b) => REACTION_NAMES.includes(b.name))
  /** 주소를 열고 (회원이면 로그인한 뒤) '모험' 검색 → index 번째 카드의 상세 */
  async function reactionDetail(url, { login = false, index = 0, width = 1280 } = {}) {
    await viewport(width, width < 600 ? 812 : 900)
    await go(url)
    if (login) {
      await mockLogin()
      await waitFor(userButtonIs('[샘플] 독자'))
    }
    await search('모험')
    await waitFor(`document.querySelectorAll('.card').length === 3`)
    await ev(`document.querySelectorAll('.card')[${index}].click(), true`)
    await waitFor(`!!document.querySelector('.detail-title')`)
    return waitFor(reactionsReady)
  }

  // ----- 비회원 -----
  await reactionDetail(MOCK)
  ok(
    '[L11.2] 비회원 상세(1280): ♡ 바로 옆 한 줄(.detail-actions)에 반응 버튼 3개 (별로예요 → 보통이에요 → 좋아요), 모두 눌림 아님, 묶음 이름 "이 책 평가", 아이콘은 낭독기에서 숨김',
    await ev(`(() => {
      const row = document.querySelector('.detail-actions'), save = row?.querySelector('.detail-save'), group = row?.querySelector('.reaction-group[role=group]')
      const buttons = [...document.querySelectorAll('.reaction-button')]
      if (!save || !group || buttons.length !== 3) return false
      const s = save.getBoundingClientRect(), g = group.getBoundingClientRect()
      const sameRow = Math.abs((s.top + s.bottom) / 2 - (g.top + g.bottom) / 2) <= 4 && s.right <= g.left
      return sameRow && group.getAttribute('aria-label') === '이 책 평가'
        && JSON.stringify(buttons.map(b => b.title)) === '["별로예요","보통이에요","좋아요"]'
        && buttons.every(b => b.getAttribute('aria-pressed') === 'false' && b.querySelector('svg')?.getAttribute('aria-hidden') === 'true')
    })()`),
  )
  const axGuest = await axReactions()
  ok(
    '[L11.2] 낭독기 이름: "별로예요" · "보통이에요" · "좋아요" (모두 눌림 아님)',
    JSON.stringify(axGuest) === JSON.stringify(REACTION_NAMES.map((name) => ({ name, pressed: 'false' }))),
    JSON.stringify(axGuest),
  )
  await shot('60_reaction_guest_1280')
  await pressReaction('좋아요')
  ok(
    '[L11.2] 비회원이 좋아요 → "반응을 남기려면 로그인이 필요해요" 안내만 (눌림 없음 · 상세 그대로)',
    (await waitFor(`document.querySelector('.login-required')?.textContent.includes('반응을 남기려면 로그인이 필요해요')`)) &&
      (await ev(`${pressedIs(NONE)} && !!document.querySelector('.detail-title')`)),
  )
  await ev(`document.querySelector('.detail-save').click(), true`)
  ok(
    '[L11.2] 그 상태에서 ♡ → 안내 상자는 ♡ 것 하나만 (두 상자가 겹쳐 보이지 않음)',
    await waitFor(`document.querySelectorAll('.login-required').length === 1 && document.querySelector('.login-required').textContent.includes('내 서재에 담으려면 로그인이 필요해요')`),
  )
  await ev(`document.querySelector('.login-required button.link-button')?.click(), true`) // 닫기
  await pressReaction('좋아요')
  await waitFor(`document.querySelector('.login-required')?.textContent.includes('반응을 남기려면')`)
  await clickText('.login-required button', '로그인')
  await waitFor(`!!document.querySelector('#login-id')`)
  await setInput('#login-id', 'sample01')
  await setInput('#login-password', 'sample1234')
  await ev(`document.querySelector('.auth-submit').click(), true`)
  ok(
    '[L11.2] 안내에서 로그인 → 상세로 돌아옴, 자동으로 저장하지 않음 (모두 눌림 아님 · 알림 없음)',
    (await waitFor(`!!document.querySelector('.detail-title') && ${userButtonIs('[샘플] 독자')} && ${reactionsReady}`)) &&
      (await ev(`${pressedIs(NONE)} && !document.querySelector('.app-notice')`)),
  )

  // ----- 회원: 저장 · 바꿈 · 취소 · 다시 열면 불러오기 -----
  await pressReaction('좋아요')
  ok('[L11.2] 회원이 좋아요 → 좋아요만 눌림', await waitFor(`${reactionsReady} && ${pressedIs(['false', 'false', 'true'])}`))
  const axLiked = await axReactions()
  ok(
    '[L11.2] 낭독기: "좋아요"만 눌림으로 읽힘',
    JSON.stringify(axLiked) === JSON.stringify([{ name: '별로예요', pressed: 'false' }, { name: '보통이에요', pressed: 'false' }, { name: '좋아요', pressed: 'true' }]),
    JSON.stringify(axLiked),
  )
  await shot('61_reaction_liked_1280')
  await pressReaction('별로예요')
  ok('[L11.2] 다른 버튼(별로예요) → 바꿈: 별로예요만 눌림', await waitFor(`${reactionsReady} && ${pressedIs(['true', 'false', 'false'])}`))
  await pressReaction('별로예요')
  ok('[L11.2] 같은 버튼을 다시 → 취소: 모두 눌림 아님', await waitFor(`${reactionsReady} && ${pressedIs(NONE)}`))
  await pressReaction('보통이에요')
  await waitFor(`${reactionsReady} && ${pressedIs(['false', 'true', 'false'])}`)
  await clickText('.link-button', '결과로 돌아가기')
  await waitFor(`document.querySelectorAll('.card').length === 3`)
  await ev(`document.querySelectorAll('.card')[0].click(), true`)
  ok('[L11.2] 결과로 갔다가 같은 책 상세를 다시 열면 내 반응(보통이에요)을 불러옴', await waitFor(`!!document.querySelector('.detail-title') && ${reactionsReady} && ${pressedIs(['false', 'true', 'false'])}`))
  await ev(`document.querySelector('.detail-save').click(), true`)
  ok(
    '[L11.2] 반응과 ♡ 는 따로: ♡ → 담김, 반응은 그대로',
    await waitFor(`document.querySelector('.detail-save')?.textContent === '♥ 내 서재에 담김' && ${pressedIs(['false', 'true', 'false'])}`),
  )
  await clickText('.site-header button', '나만의 도서관') // D3 허락분(12/03, 표 A11): 머리말 "내 서재" → 탭 "나만의 도서관"
  await waitFor(`document.querySelectorAll('.shelf-row').length === 1`)
  await clickShelfButton('상세 보기') // L11.5 허락분(12/06, 표 A4)
  ok('[L11.2] 내 서재에서 연 상세에도 같은 반응 버튼 · 내 반응(보통이에요)', await waitFor(`!!document.querySelector('.detail-title') && ${reactionsReady} && ${pressedIs(['false', 'true', 'false'])}`))
  await clickText('.site-header button', '로그아웃')
  ok('[L11.2] 상세에서 로그아웃 → 반응 표시가 사라짐 (모두 눌림 아님)', await waitFor(`${headerIs(LOGGED_OUT)} && ${reactionsReady} && ${pressedIs(NONE)}`))

  // ----- 실패 · 보내는 중 · 불러오기 실패 -----
  await reactionDetail(MOCK + '?mock_feedback=fail', { login: true })
  await pressReaction('좋아요')
  ok(
    '[L11.2] 저장 실패(?mock_feedback=fail) → 눌린 모양 없음(원래대로) + "반응을 저장하지 못했어요. 잠시 후 다시 시도해 주세요."(role=alert)',
    (await waitFor(`document.querySelector('.app-notice[role=alert]')?.textContent === '반응을 저장하지 못했어요. 잠시 후 다시 시도해 주세요.'`)) &&
      (await waitFor(`${reactionsReady} && ${pressedIs(NONE)}`)),
  )
  await shot('62_reaction_failed_1280')
  await ev(`document.querySelector('.detail-save').click(), true`)
  ok(
    '[L11.2] 반응이 실패해도 상세 · ♡ 는 그대로 (책 소개 · 소장 도서관 보임, ♡ → 담김)',
    (await waitFor(`document.querySelector('.detail-save')?.textContent === '♥ 내 서재에 담김'`)) &&
      (await ev(`!!document.querySelector('.detail-title') && document.querySelectorAll('.detail-box').length === 2`)),
  )

  await reactionDetail(MOCK + '?mock_feedback=slow', { login: true })
  await pressReaction('좋아요')
  ok(
    '[L11.2] 보내는 동안(?mock_feedback=slow): 버튼 3개 모두 잠김 + 아직 눌림 아님 (성공 전에는 성공처럼 보이지 않음)',
    await waitFor(`[...document.querySelectorAll('.reaction-button')].every(b => b.disabled) && ${pressedIs(NONE)}`, 1500),
  )
  await pressReaction('별로예요') // 잠긴 동안 누름 → 무시돼야 함
  ok('[L11.2] 잠긴 동안 다른 버튼을 눌러도 무시 → 끝나면 좋아요만 눌림', await waitFor(`${reactionsReady} && ${pressedIs(['false', 'false', 'true'])}`, 6000))

  await reactionDetail(MOCK + '?mock_feedback=load_fail', { login: true })
  ok(
    '[L11.2] 내 반응 불러오기 실패(?mock_feedback=load_fail) → 조용히 "고른 것 없음" (알림 없음 · 상세 그대로)',
    await ev(`${pressedIs(NONE)} && !document.querySelector('.app-notice') && !!document.querySelector('.detail-title')`),
  )
  await pressReaction('좋아요')
  ok('[L11.2] 불러오기가 실패해도 누르면 저장됨 (좋아요만 눌림)', await waitFor(`${reactionsReady} && ${pressedIs(['false', 'false', 'true'])}`))

  // ----- 375px -----
  await reactionDetail(MOCK, { login: true, width: 375 })
  await pressReaction('좋아요')
  await waitFor(`${reactionsReady} && ${pressedIs(['false', 'false', 'true'])}`)
  await noHScroll('[L11.2] 상세 (♡ + 반응 버튼)', 375)
  ok(
    '[L11.2] 375px: 반응 버튼 3개가 화면 안 · ♡ 와 겹치지 않음 · 버튼끼리도 겹치지 않음 · 누를 크기(40px)',
    await ev(`(() => {
      const s = document.querySelector('.detail-save').getBoundingClientRect()
      const bs = [...document.querySelectorAll('.reaction-button')].map(b => b.getBoundingClientRect())
      const apart = (a, b) => a.right <= b.left + 0.5 || b.right <= a.left + 0.5 || a.bottom <= b.top + 0.5 || b.bottom <= a.top + 0.5
      return bs.length === 3 && bs.every(b => b.left >= 0 && b.right <= 375 && b.width >= 40 && b.height >= 40 && apart(b, s))
        && apart(bs[0], bs[1]) && apart(bs[1], bs[2]) && apart(bs[0], bs[2])
    })()`),
  )
  await shot('63_reaction_375')
  await viewport(1280)

  // ----- 실제(real) 화면: 보내는 요청 모양 (응답은 브라우저 안에서 가짜로 → DB 에 쓰지 않음) -----
  //   로그인 확인(/api/auth/me)도 가짜 회원으로 바꿔치기 → 진짜 계정을 만들지 않음
  const feedbackCalls = []
  const JSON_HEADERS = [{ name: 'Content-Type', value: 'application/json' }]
  const fakeFeedback = async (m) => {
    if (m.method !== 'Fetch.requestPaused') return
    const { requestId, request } = m.params
    const path = new URL(request.url).pathname
    const reply = (code, data) =>
      send('Fetch.fulfillRequest', { requestId, responseCode: code, responseHeaders: JSON_HEADERS, body: Buffer.from(data === null ? '' : JSON.stringify(data), 'utf8').toString('base64') })
    if (path === '/api/auth/me') return reply(200, { user: { login_id: 'uicheck01', nickname: '점검회원' } })
    if (path === '/api/bookshelf' && request.method === 'GET') return reply(200, { books: [] })
    if (path.startsWith('/api/feedback/')) {
      const isbn13 = decodeURIComponent(path.slice('/api/feedback/'.length))
      feedbackCalls.push({ method: request.method, isbn13, body: request.postData ?? null })
      if (request.method === 'GET') return reply(200, { isbn13, reaction: null, displayed_rank: null })
      if (request.method === 'PUT') {
        const body = JSON.parse(request.postData ?? '{}')
        return reply(200, { isbn13, reaction: body.reaction, displayed_rank: body.displayed_rank })
      }
      if (request.method === 'DELETE') return reply(204, null)
    }
    return send('Fetch.continueRequest', { requestId })
  }
  eventHandlers.push(fakeFeedback)
  await send('Fetch.enable', { patterns: [{ urlPattern: '*/api/auth/me' }, { urlPattern: '*/api/bookshelf' }, { urlPattern: '*/api/feedback/*' }] })
  await go(REAL)
  await waitFor(userButtonIs('점검회원'))
  await search('모험')
  const realCards = await waitFor(`document.querySelectorAll('.card').length >= 2`, 15000)
  await ev(`document.querySelectorAll('.card')[1].click(), true`)
  await waitFor(`!!document.querySelector('.detail-title') && ${reactionsReady}`, 10000)
  const realIsbn = ((await texts('.detail-meta'))[0] ?? '').match(/ISBN (\d{13})/)?.[1]
  await pressReaction('좋아요')
  await waitFor(`${reactionsReady} && ${pressedIs(['false', 'false', 'true'])}`)
  await pressReaction('좋아요')
  await waitFor(`${reactionsReady} && ${pressedIs(NONE)}`)
  const sent = feedbackCalls.filter((c) => c.method !== 'GET')
  ok(
    '[L11.2][real] 결과 2번째 카드의 상세: 불러오기 GET → 좋아요 PUT {"reaction":"positive","displayed_rank":2} → 다시 누르면 DELETE (모두 그 책 번호)',
    realCards && !!realIsbn &&
      feedbackCalls.some((c) => c.method === 'GET' && c.isbn13 === realIsbn) &&
      sent.length === 2 &&
      sent[0].method === 'PUT' && sent[0].isbn13 === realIsbn && JSON.stringify(JSON.parse(sent[0].body)) === '{"reaction":"positive","displayed_rank":2}' &&
      sent[1].method === 'DELETE' && sent[1].isbn13 === realIsbn,
    JSON.stringify({ realIsbn, feedbackCalls }),
  )
  await send('Fetch.disable')
  eventHandlers.splice(eventHandlers.indexOf(fakeFeedback), 1)

  // =====================================================================
  // L11.3 최근 본 책 — 2단계: 저장 규칙 + 기록 (새로 추가. 위의 기존 점검은 그대로)
  //   - 브라우저 localStorage 의 'readable_recent_books' 값을 직접 읽어 확인 (화면 버튼 · 팝업은 3단계)
  //   - 가짜(mock) 개발 서버와 실제 개발 서버는 포트가 달라 저장소도 따로 → 서로 영향 없음
  //   - 시작할 때마다 저장 값을 지우고 시작 (앞 점검에서 본 책이 쌓여 있으므로)
  // =====================================================================
  const RECENT_KEY = 'readable_recent_books'
  const recentRaw = () => ev(`localStorage.getItem(${JSON.stringify(RECENT_KEY)})`)
  /** 저장된 책 번호 목록 (최근순). 값이 없으면 [] , JSON 이 아니면 null */
  const recentIsbns = async () => {
    const raw = await recentRaw()
    if (raw === null) return []
    try {
      return JSON.parse(raw).items.map((b) => b.isbn13)
    } catch {
      return null
    }
  }
  const setRecent = (value) => ev(`localStorage.setItem(${JSON.stringify(RECENT_KEY)}, ${JSON.stringify(typeof value === 'string' ? value : JSON.stringify(value))}), true`)
  const clearRecent = () => ev(`localStorage.removeItem(${JSON.stringify(RECENT_KEY)}), true`)
  const detailIsbn = async () => ((await texts('.detail-meta'))[0] ?? '').match(/ISBN (\d{13})/)?.[1] ?? null
  /** 결과 화면에서 index 번째 카드의 상세를 열고, 책 정보가 뜰 때까지 기다림 → 그 책 번호
   *  기록은 화면을 그린 "직후"(useEffect)라서, recorded 면 그 책이 목록 맨 앞에 저장될 때까지도 기다린다 (저장소를 막은 점검은 false) */
  async function openCard(index, { recorded = true } = {}) {
    await waitFor(`document.querySelectorAll('.card').length === 3`)
    await ev(`document.querySelectorAll('.card')[${index}].click(), true`)
    await waitFor(`!!document.querySelector('.detail-title')`)
    const isbn = await detailIsbn()
    if (recorded) await waitFor(`JSON.parse(localStorage.getItem(${JSON.stringify(RECENT_KEY)}) ?? '{"items":[]}').items[0]?.isbn13 === ${JSON.stringify(isbn)}`, 3000)
    return isbn
  }
  const backToCards = async () => {
    await clickText('.link-button', '결과로 돌아가기')
    await waitFor(`document.querySelectorAll('.card').length === 3`)
  }
  /** 가짜 책 n권 (최근순: 9780000000005 → …001), 모두 규칙에 맞는 값 */
  const fakeRecent = (n) =>
    Array.from({ length: n }, (_, i) => ({ isbn13: `978000000000${n - i}`, title: `[점검] 가짜 책 ${n - i}`, cover_url: null, viewed_at: 1_700_000_000_000 + (n - i) * 1000 }))

  // ----- 기록 · 중복 · 5권 자르기 (mock, 비회원) -----
  await viewport(1280)
  await go(MOCK)
  await clearRecent()
  await search('모험')
  const recentA = await openCard(0)
  const firstSaved = await recentRaw()
  const detailTitle = (await texts('.detail-title'))[0]
  let firstOk = false
  try {
    const v = JSON.parse(firstSaved)
    firstOk = JSON.stringify(Object.keys(v).sort()) === '["items","v"]' && v.v === 1 && v.items.length === 1
      && JSON.stringify(Object.keys(v.items[0]).sort()) === '["cover_url","isbn13","title","viewed_at"]'
      && v.items[0].isbn13 === recentA && v.items[0].title === detailTitle && Math.abs(Date.now() - v.items[0].viewed_at) < 60_000
  } catch {
    /* firstOk = false */
  }
  ok('[L11.3] 결과 → 상세: 책 정보를 받으면 {v:1, items:[{isbn13 · title · cover_url · viewed_at}]} 4칸만 저장 (제목은 상세 제목 그대로)', firstOk, String(firstSaved))
  ok('[L11.3] 저장 값에 검색 문장 · 아이디 · 닉네임이 없음', !/모험|sample01|독자|login_id|nickname|query/.test(firstSaved ?? ''), String(firstSaved))
  await backToCards()
  const recentB = await openCard(1)
  ok('[L11.3] 다른 책 상세 → 맨 앞에 추가 (최근순 2권)', JSON.stringify(await recentIsbns()) === JSON.stringify([recentB, recentA]))
  await backToCards()
  await openCard(0)
  ok('[L11.3] 이미 본 책을 다시 → 중복 없이 맨 앞으로 (여전히 2권)', JSON.stringify(await recentIsbns()) === JSON.stringify([recentA, recentB]))
  await setRecent({ v: 1, items: fakeRecent(5) })
  await backToCards()
  await openCard(0)
  ok(
    '[L11.3] 5권이 차 있을 때 새 책 → 6권째가 되며 가장 오래된 것이 빠짐 (5권 유지)',
    JSON.stringify(await recentIsbns()) === JSON.stringify([recentA, '9780000000005', '9780000000004', '9780000000003', '9780000000002']),
    JSON.stringify(await recentIsbns()),
  )

  // ----- 이상한 저장 값 → 통째로 버림 + 화면 오류 없음 -----
  const validItem = { isbn13: '9780000000009', title: '[점검] 정상 책', cover_url: null, viewed_at: 1_700_000_000_000 }
  const BAD_RECENT = [
    ['모양 깨짐(JSON 아님)', '{"v":1,"items":['],
    ['14자리 ISBN', { v: 1, items: [{ ...validItem, isbn13: '97800000000091' }] }],
    ['javascript: 표지', { v: 1, items: [{ ...validItem, cover_url: 'javascript:alert(1)' }] }],
    ['아주 긴 제목(201자)', { v: 1, items: [{ ...validItem, title: '가'.repeat(201) }] }],
    ['6권', { v: 1, items: fakeRecent(6) }],
    ['다른 칸(query)이 끼어 있음', { v: 1, items: [{ ...validItem, query: '모험' }] }],
    ['같은 책 두 번', { v: 1, items: [validItem, { ...validItem, viewed_at: 1_700_000_000_001 }] }],
    ['모르는 버전(v:2)', { v: 2, items: [validItem] }],
  ]
  for (const [name, value] of BAD_RECENT) {
    await setRecent(value)
    await backToCards()
    await openCard(0)
    ok(
      `[L11.3] 이상한 저장 값(${name}) → 통째로 버리고 지금 본 책 1권만, 상세는 정상 (오류 화면 없음)`,
      JSON.stringify(await recentIsbns()) === JSON.stringify([recentA]) && (await ev(`!document.querySelector('.status-error') && !!document.querySelector('.detail-title')`)),
      String(await recentRaw()),
    )
  }

  // ----- 없는 책(404)은 기록하지 않음 -----
  await go(MOCK + '?mock_fail=not_found')
  await clearRecent()
  await search('모험')
  await waitFor(`document.querySelectorAll('.card').length === 3`)
  await ev(`document.querySelectorAll('.card')[0].click(), true`)
  ok('[L11.3] 상세가 404(?mock_fail=not_found) → 기록하지 않음', (await waitFor(`!!document.querySelector('.status-error')`)) && (await recentRaw()) === null)

  // ----- 비회원 목록은 로그인해도 그대로 · 내 서재 → 상세도 기록 · 로그아웃하면 지움 -----
  await go(MOCK)
  await clearRecent()
  await search('모험')
  await openCard(1)
  await mockLogin()
  await waitFor(userButtonIs('[샘플] 독자'))
  ok('[L11.3] 비회원 때 본 목록은 로그인해도 그대로 (1권)', JSON.stringify(await recentIsbns()) === JSON.stringify([recentB]))
  await waitFor(`!!document.querySelector('.detail-save')`)
  await ev(`document.querySelector('.detail-save').click(), true`)
  await waitFor(`document.querySelector('.detail-save')?.textContent === '♥ 내 서재에 담김'`)
  await clearRecent()
  await clickText('.site-header button', '나만의 도서관') // D3 허락분(12/03, 표 A11): 머리말 "내 서재" → 탭 "나만의 도서관"
  await waitFor(`document.querySelectorAll('.shelf-row').length === 1`)
  await clickShelfButton('상세 보기') // L11.5 허락분(12/06, 표 A5)
  await waitFor(`!!document.querySelector('.detail-title')`)
  ok('[L11.3] 내 서재 → 상세도 기록', JSON.stringify(await recentIsbns()) === JSON.stringify([recentB]))
  await clickText('.site-header button', '로그아웃')
  ok('[L11.3] 로그아웃 성공 → 최근 본 책 지움', (await waitFor(headerIs(LOGGED_OUT))) && (await recentRaw()) === null)

  // ----- 탈퇴하면 지움 -----
  //   로그아웃해도 화면은 상세 그대로 → 여기서 로그인하면 그 상세로 돌아와 다시 열림 → 다시 기록됨 (1권)
  await mockLogin()
  await waitFor(`${userButtonIs('[샘플] 독자')} && !!document.querySelector('.detail-title')`)
  const beforeWithdraw = (await recentIsbns())?.length ?? 0
  await clickText('.site-header button', '[샘플] 독자님')
  await waitFor(`!!document.querySelector('#myinfo-withdraw-input')`)
  await setInput('#myinfo-withdraw-input', 'sample1234')
  await submitIn('.myinfo-withdraw-form')
  await confirmWithdraw() // L7.1 허락분(12/03, 표 #3)
  ok(
    '[L11.3] 탈퇴 성공 → 최근 본 책 지움',
    beforeWithdraw >= 1 && (await waitFor(`document.querySelector('.app-notice[role=status]')?.textContent?.startsWith('탈퇴했어요')`)) && (await recentRaw()) === null,
    `탈퇴 전 ${beforeWithdraw}권`,
  )

  // ----- localStorage 를 못 쓰는 브라우저 흉내 (읽기 · 쓰기 · 지우기 모두 오류) -----
  await go(MOCK)
  await ev(`(() => {
    window.__recentErrors = []
    addEventListener('error', (e) => window.__recentErrors.push(String(e.message)))
    addEventListener('unhandledrejection', (e) => window.__recentErrors.push(String(e.reason)))
    const blocked = () => { throw new DOMException('blocked', 'SecurityError') }
    Storage.prototype.getItem = blocked
    Storage.prototype.setItem = blocked
    Storage.prototype.removeItem = blocked
    return true
  })()`)
  await search('모험')
  await openCard(0, { recorded: false })
  await mockLogin()
  await waitFor(userButtonIs('[샘플] 독자'))
  await clickText('.site-header button', '로그아웃')
  ok(
    '[L11.3] localStorage 가 막혀도 결과 → 상세 → 로그인 → 로그아웃 정상 (오류 화면 · 화면 오류 없음)',
    (await waitFor(headerIs(LOGGED_OUT))) && (await ev(`!!document.querySelector('.detail-title') && !document.querySelector('.status-error') && window.__recentErrors.length === 0`)),
    String(await ev(`JSON.stringify(window.__recentErrors)`)),
  )

  // ----- 세션이 저절로 끝남(401) → 지움 (real, 김경 결정 12/03) -----
  //   로그인 확인 · 내 서재 목록 · 내 반응은 가짜 회원으로 바꿔치기, 담기(POST)는 401 로 바꿔치기 → DB 에 쓰지 않음
  //   (반응 불러오기를 바꿔치기하지 않으면 진짜 서버가 401 → 상세가 뜨자마자 지워져서 "401 전 1권"을 확인할 수 없음)
  const fakeExpired = async (m) => {
    if (m.method !== 'Fetch.requestPaused') return
    const { requestId, request } = m.params
    const path = new URL(request.url).pathname
    const reply = (code, data) =>
      send('Fetch.fulfillRequest', { requestId, responseCode: code, responseHeaders: JSON_HEADERS, body: Buffer.from(JSON.stringify(data), 'utf8').toString('base64') })
    if (path === '/api/auth/me') return reply(200, { user: { login_id: 'uicheck01', nickname: '점검회원' } })
    if (path === '/api/bookshelf' && request.method === 'GET') return reply(200, { books: [] })
    if (path === '/api/bookshelf' && request.method === 'POST') return reply(401, { detail: '로그인이 필요해요' })
    if (path.startsWith('/api/feedback/') && request.method === 'GET') {
      return reply(200, { isbn13: decodeURIComponent(path.slice('/api/feedback/'.length)), reaction: null, displayed_rank: null })
    }
    return send('Fetch.continueRequest', { requestId })
  }
  eventHandlers.push(fakeExpired)
  await send('Fetch.enable', { patterns: [{ urlPattern: '*/api/auth/me' }, { urlPattern: '*/api/bookshelf' }, { urlPattern: '*/api/feedback/*' }] })
  await go(REAL)
  await clearRecent()
  await waitFor(userButtonIs('점검회원'))
  await search('모험')
  await waitFor(`document.querySelectorAll('.card').length >= 1`, 15000)
  await ev(`document.querySelectorAll('.card')[0].click(), true`)
  await waitFor(`!!document.querySelector('.detail-title')`, 10000)
  // 기록은 화면을 그린 "직후"(useEffect)에 되므로 저장될 때까지 기다린다
  await waitFor(`JSON.parse(localStorage.getItem(${JSON.stringify(RECENT_KEY)}) ?? '{"items":[]}').items.length === 1`)
  const realRecent = (await recentIsbns())?.length ?? 0
  await ev(`document.querySelector('.detail-save').click(), true`)
  ok(
    '[L11.3][real] 회원으로 본 책 1권 → 담기에서 401(세션 끝남) → 로그인 안내 + 최근 본 책 지움',
    realRecent === 1 && (await waitFor(`!!document.querySelector('.login-required')`)) && (await recentRaw()) === null,
    `401 전 ${realRecent}권`,
  )
  await send('Fetch.disable')
  eventHandlers.splice(eventHandlers.indexOf(fakeExpired), 1)

  // =====================================================================
  // L11.3 최근 본 책 — 3단계: 둥근 버튼 + 목록 팝업 (새로 추가. 위의 기존 점검은 그대로)
  //   화면의 목록은 앱을 처음 열 때 읽으므로, 저장 값을 지운 뒤에는 페이지를 다시 연다
  // =====================================================================
  const fabSel = `document.querySelector('.recent-fab')`
  const fabLabel = () => ev(`${fabSel}?.getAttribute('aria-label') ?? null`)
  const badgeText = () => ev(`document.querySelector('.recent-badge')?.textContent ?? null`)
  const recentOpen = `!!document.querySelector('dialog.recent-modal[open]')`
  const recentClosed = `!document.querySelector('dialog.recent-modal')`
  const recentTitles = () => ev(`[...document.querySelectorAll('.recent-item .recent-title')].map(e => e.textContent)`)
  const openRecent = async () => {
    await ev(`${fabSel}.click(), true`)
    return waitFor(recentOpen)
  }
  const clickRecentItem = (i) => ev(`document.querySelectorAll('.recent-item')[${i}].click(), true`)
  /** 페이지 끝까지 내린 뒤, 둥근 버튼과 겹치는 버튼 · 링크 · 대출 안내 · 꼬리말 글자 목록 (없으면 '[]') */
  const fabOverlaps = () =>
    ev(`(() => {
      scrollTo({ top: document.documentElement.scrollHeight, behavior: 'instant' })
      const f = document.querySelector('.recent-fab').getBoundingClientRect()
      const hit = (r) => r.width > 0 && r.height > 0 && !(r.right <= f.left || f.right <= r.left || r.bottom <= f.top || f.bottom <= r.top)
      // D4 허락분(12/04, 표 A5): 카드 아래 안내 선택자 .loan-note → .ai-note (홈 AI 안내도 함께 걸림. 꼬리말 링크는 아래 꼬리말 글자 확인에 들어감)
      const els = [...document.querySelectorAll('main button, main a, .ai-note, .site-header button')]
      const bad = els.filter(e => hit(e.getBoundingClientRect())).map(e => e.className || e.tagName)
      const range = document.createRange()
      // D2 허락분(12/03): 꼬리말이 두 줄이 되어 첫 줄만 → 모든 줄(p)을 확인
      for (const p of document.querySelectorAll('.site-footer p')) {
        range.selectNodeContents(p)
        if ([...range.getClientRects()].some(hit)) { bad.push('꼬리말 글자'); break }
      }
      return JSON.stringify(bad)
    })()`)

  // ----- 0권 -----
  await viewport(1280)
  await go(MOCK)
  await clearRecent()
  await go(MOCK)
  await waitFor(`!!${fabSel}`)
  ok(
    '[L11.3] 0권: 오른쪽 아래 고정 둥근 버튼이 보임 · 배지 없음 · 이름 "최근 본 책 없음" · aria-haspopup=dialog',
    await ev(`(() => { const b = ${fabSel}; if (!b) return false; const r = b.getBoundingClientRect(); const w = document.documentElement.clientWidth, h = document.documentElement.clientHeight
      return getComputedStyle(b).position === 'fixed' && w - r.right <= 24 && h - r.bottom <= 24 && r.width >= 44 && r.height >= 44
        && !document.querySelector('.recent-badge') && b.getAttribute('aria-label') === '최근 본 책 없음' && b.getAttribute('aria-haspopup') === 'dialog' })()`),
    await ev(`(() => { const b = ${fabSel}; if (!b) return '버튼 없음'; const r = b.getBoundingClientRect(); return JSON.stringify({ r, w: document.documentElement.clientWidth, h: document.documentElement.clientHeight, label: b.getAttribute('aria-label'), badge: !!document.querySelector('.recent-badge') }) })()`),
  )
  ok(
    '[L11.3] 둥근 버튼은 Tab 으로 갈 수 있는 진짜 버튼 · 순서는 본문 뒤 · 꼬리말 앞',
    await ev(`(() => { const b = ${fabSel}; const main = document.querySelector('main'); const foot = document.querySelector('.site-footer')
      return b.tagName === 'BUTTON' && b.tabIndex === 0 && !b.disabled
        && (main.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING) !== 0 && (b.compareDocumentPosition(foot) & Node.DOCUMENT_POSITION_FOLLOWING) !== 0 })()`),
  )
  await openRecent()
  ok(
    '[L11.3] 0권 팝업: "최근 본 책이 없어요" · 전체 삭제 없음 · 이름 "최근 본 책" · 포커스는 ×',
    await ev(`document.querySelector('.recent-empty')?.textContent === '최근 본 책이 없어요' && !document.querySelector('.recent-clear')
      && document.getElementById(document.querySelector('dialog.recent-modal').getAttribute('aria-labelledby'))?.textContent === '최근 본 책'
      && document.activeElement?.getAttribute('aria-label') === '최근 본 책 닫기'`),
  )
  await press('Escape')
  ok('[L11.3] Esc → 팝업 닫힘 + 포커스는 둥근 버튼으로', await waitFor(`${recentClosed} && document.activeElement === ${fabSel}`))

  // ----- 3권 → 배지 · 최근순 목록 -----
  await search('모험')
  const seen = []
  for (const i of [0, 1, 2]) {
    await openCard(i)
    seen.push((await texts('.detail-title'))[0])
    await backToCards()
  }
  ok('[L11.3] 3권 본 뒤: 배지 "3" · 이름 "최근 본 책 3권"', (await badgeText()) === '3' && (await fabLabel()) === '최근 본 책 3권', `${await badgeText()} / ${await fabLabel()}`)
  await openRecent()
  ok(
    '[L11.3] 팝업 목록: 최근순(마지막에 본 책이 맨 위) · 제목 그대로 · 첫 항목에 포커스',
    JSON.stringify(await recentTitles()) === JSON.stringify([seen[2], seen[1], seen[0]]) && (await ev(`document.activeElement === document.querySelector('.recent-item')`)),
    JSON.stringify(await recentTitles()),
  )
  ok(
    '[L11.3] 표지 주소가 없으면 기본 표지 (이미지 없음) · 항목 이름 "<제목> 상세 보기"',
    await ev(`document.querySelectorAll('.recent-item .recent-cover').length === 3 && !document.querySelector('.recent-item img')
      && document.querySelector('.recent-item').getAttribute('aria-label') === ${JSON.stringify(seen[2] + ' 상세 보기')}`),
  )
  await shot('64_recent_popup_1280')
  await ev(`document.querySelector('.recent-modal-close').click(), true`)
  ok('[L11.3] × → 팝업 닫힘 + 포커스는 둥근 버튼으로', await waitFor(`${recentClosed} && document.activeElement === ${fabSel}`))
  await openRecent()
  await clickBackdrop()
  ok('[L11.3] 바깥(어두운 배경) 클릭 → 팝업 닫힘', await waitFor(recentClosed))

  // ----- 항목 → 상세 · 이전 화면으로 돌아가기 -----
  await openRecent()
  await clickRecentItem(2) // 가장 오래된 책 (seen[0])
  ok(
    '[L11.3] 항목 → 팝업 닫히고 그 책 상세 · "← 이전 화면으로 돌아가기" · 경로 "처음 / 이전 화면 / 도서 상세" · 추천 이유 상자 없음',
    (await waitFor(`${recentClosed} && document.querySelector('.detail-title')?.textContent === ${JSON.stringify(seen[0])}`)) &&
      (await ev(`document.querySelector('.page-top .link-button')?.textContent === '← 이전 화면으로 돌아가기' && !document.querySelector('.detail-reason')
        && JSON.stringify([...document.querySelectorAll('.breadcrumb li')].map(li => li.textContent)) === ${JSON.stringify(JSON.stringify(['처음', '이전 화면', '도서 상세']))}`)),
  )
  ok('[L11.3] 연 책이 목록 맨 앞으로 (3권 그대로)', JSON.stringify((await recentIsbns())?.length) === '3' && (await badgeText()) === '3')
  await openRecent()
  ok('[L11.3] 팝업을 다시 열면 바뀐 순서', (await recentTitles())[0] === seen[0], JSON.stringify(await recentTitles()))
  await clickRecentItem(1) // 최근 본 상세에서 또 다른 책
  await waitFor(`document.querySelector('.detail-title')?.textContent === ${JSON.stringify(seen[2])}`)
  await clickText('.page-top .link-button', '이전 화면으로 돌아가기')
  ok(
    '[L11.3] 최근 본 상세 → 또 최근 본 상세 → 돌아가기 = 처음 팝업을 연 결과 화면 (상세끼리 쌓이지 않음)',
    await waitFor(`document.querySelectorAll('.card').length === 3 && !document.querySelector('.detail-title')`),
  )

  // ----- 전체 삭제 (한 번 더 묻기) -----
  await openRecent()
  await ev(`document.querySelector('.recent-clear').click(), true`)
  ok(
    '[L11.3] "전체 삭제" → 같은 자리에 "최근 본 책을 모두 지울까요?" + 취소 · 모두 지우기, 아직 지우지 않음, 포커스는 취소',
    (await waitFor(`document.querySelector('.recent-confirm')?.textContent === '최근 본 책을 모두 지울까요?' && document.activeElement?.textContent === '취소'`)) &&
      (await ev(`document.querySelectorAll('.recent-item').length === 3 && !!document.querySelector('.recent-clear-confirm')`)) &&
      (await recentIsbns())?.length === 3,
  )
  await clickText('.recent-confirm-buttons button', '취소')
  ok(
    '[L11.3] 취소 → 묻기 사라짐 · 목록 그대로 · 포커스는 "전체 삭제"',
    (await waitFor(`!document.querySelector('.recent-confirm') && document.activeElement?.classList.contains('recent-clear')`)) && (await recentIsbns())?.length === 3,
  )
  await ev(`document.querySelector('.recent-clear').click(), true`)
  await waitFor(`!!document.querySelector('.recent-clear-confirm')`)
  await ev(`document.querySelector('.recent-clear-confirm').click(), true`)
  ok(
    '[L11.3] 모두 지우기 → 빈 상태 · 저장 값 없음 · 배지 없음 · 이름 "최근 본 책 없음" · 포커스는 ×',
    (await waitFor(`document.querySelector('.recent-empty')?.textContent === '최근 본 책이 없어요' && document.activeElement?.getAttribute('aria-label') === '최근 본 책 닫기'`)) &&
      (await recentRaw()) === null && (await badgeText()) === null && (await fabLabel()) === '최근 본 책 없음',
  )
  await press('Escape')
  await waitFor(recentClosed)

  // ----- 표지를 못 불러오면 기본 표지 · 다른 탭에서 바뀌면 권수도 -----
  await setRecent({ v: 1, items: [{ isbn13: '9790000000001', title: '[점검] 표지 실패', cover_url: 'https://127.0.0.1:9/none.png', viewed_at: 1_700_000_000_000 }] })
  await openRecent()
  ok('[L11.3] 표지 주소가 있지만 못 불러오면 → 기본 표지 (깨진 그림 없음)', await waitFor(`document.querySelectorAll('.recent-item').length === 1 && !document.querySelector('.recent-item img')`))
  await press('Escape')
  await waitFor(recentClosed)
  await setRecent({ v: 1, items: fakeRecent(2) })
  await ev(`window.dispatchEvent(new StorageEvent('storage', { key: ${JSON.stringify(RECENT_KEY)} })), true`)
  ok('[L11.3] 다른 탭이 목록을 바꾸면(storage 이벤트) 배지도 바로 "2"', await waitFor(`document.querySelector('.recent-badge')?.textContent === '2'`))

  // ----- 겹침 (페이지 끝) · 375px -----
  await go(MOCK)
  await search('모험')
  await waitFor(`document.querySelectorAll('.card').length === 3 && !!document.querySelector('main .ai-note')`) // D4 허락분(12/04, 표 A5): 선택자만
  ok('[L11.3] 1280 결과 화면 끝: 둥근 버튼이 ♡ · 버튼 · 링크 · 대출 안내 · 꼬리말 글자를 가리지 않음', (await fabOverlaps()) === '[]', await fabOverlaps())
  await openCard(0)
  ok('[L11.3] 1280 상세 화면 끝: 둥근 버튼이 아무것도 가리지 않음', (await fabOverlaps()) === '[]', await fabOverlaps())
  await viewport(375, 812)
  ok('[L11.3] 375 상세 화면 끝: 둥근 버튼이 아무것도 가리지 않음', (await fabOverlaps()) === '[]', await fabOverlaps())
  await backToCards()
  await waitFor(`!!document.querySelector('main .ai-note')`) // D4 허락분(12/04, 표 A5): 선택자만
  ok('[L11.3] 375 결과 화면 끝: 둥근 버튼이 ♡ · 버튼 · 링크 · 대출 안내 · 꼬리말 글자를 가리지 않음', (await fabOverlaps()) === '[]', await fabOverlaps())
  ok('[L11.3] 375: 둥근 버튼은 화면 안 · 누를 크기(44px 이상)', await ev(`(() => { const r = ${fabSel}.getBoundingClientRect(); return r.left >= 0 && r.right <= 375 && r.width >= 44 && r.height >= 44 })()`))
  await noHScroll('[L11.3] 결과 + 둥근 버튼', 375)
  await shot('65_recent_fab_375')
  await openRecent()
  await noHScroll('[L11.3] 최근 본 책 팝업', 375)
  ok(
    '[L11.3] 375 팝업: 화면 폭 안 · 항목 제목이 상자 밖으로 나가지 않음',
    await ev(`(() => { const d = document.querySelector('dialog.recent-modal').getBoundingClientRect()
      return d.left >= 0 && d.right <= 375 && [...document.querySelectorAll('.recent-item')].every(b => { const r = b.getBoundingClientRect(); return r.left >= d.left && r.right <= d.right }) })()`),
  )
  await shot('66_recent_popup_375')
  await press('Escape')
  await viewport(1280)

  // ----- localStorage 를 처음부터 못 쓰는 브라우저 → 둥근 버튼 없음, 나머지는 정상 -----
  const blockScript = await send('Page.addScriptToEvaluateOnNewDocument', {
    source: `(() => { const b = () => { throw new DOMException('blocked', 'SecurityError') }; Storage.prototype.getItem = b; Storage.prototype.setItem = b; Storage.prototype.removeItem = b })()`,
  })
  await go(MOCK)
  await search('모험')
  await openCard(0, { recorded: false })
  ok(
    '[L11.3] localStorage 를 못 쓰면 둥근 버튼이 없음 (기능만 조용히 꺼짐), 결과 → 상세는 정상',
    await ev(`!document.querySelector('.recent-fab') && !!document.querySelector('.detail-title') && !document.querySelector('.status-error')`),
  )
  await send('Page.removeScriptToEvaluateOnNewDocument', { identifier: blockScript.result?.identifier })

  // ----- 실제(real) 화면에도 버튼이 있음 -----
  await go(REAL)
  ok('[L11.3][real] 실제 모드에도 둥근 버튼이 보임', await waitFor(`!!document.querySelector('.recent-fab')`))

  // =====================================================================
  // L11.4 내 취향 저장 — 3단계: 취향 모달의 "내 취향" 줄 (새로 추가. 위의 기존 점검은 그대로)
  //   - 가짜(mock)에서 확인: 페이지를 다시 열면 가짜 회원 · 저장한 취향이 사라지므로 실제 DB 에 아무것도 쌓이지 않음
  //   - 실제(real)는 응답만 바꿔치기해서 401 만 확인 (DB 에 쓰지 않음)
  // =====================================================================
  const SAVED = `${MODAL} .pref-saved`
  /** "내 취향" 줄의 상태 줄 · 안내 · 버튼 꺼짐 · 비회원 안내 · 묻는 문장 */
  const savedView = () =>
    ev(`(() => { const q = (s) => document.querySelector(${JSON.stringify(SAVED)} + ' ' + s)
      return { state: q('.pref-saved-state')?.textContent ?? null, msg: q('.pref-saved-message')?.textContent ?? null,
        msgError: q('.pref-saved-message')?.classList.contains('error') ?? null,
        save: q('.pref-saved-save')?.disabled ?? null, load: q('.pref-saved-load')?.disabled ?? null, del: q('.pref-saved-delete')?.disabled ?? null,
        guest: q('.pref-saved-guest')?.textContent ?? null, question: q('.pref-saved-question')?.textContent ?? null } })()`)
  /** 줄 안의 버튼 누르기 (없거나 꺼져 있으면 false) */
  const savedClick = (cls) => ev(`(() => { const b = document.querySelector(${JSON.stringify(`${SAVED} ${cls}`)}); if (!b || b.disabled) return false; b.click(); return true })()`)
  /** 확인 · 보내기가 끝날 때까지 (aria-busy=false) */
  const savedIdle = () => waitFor(`document.querySelector(${JSON.stringify(SAVED)})?.getAttribute('aria-busy') === 'false'`, 9000)
  const confirmClick = (text) => clickText(`${SAVED} .pref-saved-confirm button`, text)
  const focusedLabel = () => ev(`document.activeElement?.getAttribute('aria-label') ?? document.activeElement?.textContent ?? null`)
  const closePrefs = async () => {
    await ev(`document.querySelector('${MODAL} .pref-modal-close').click(), true`)
    return waitFor(modalClosed)
  }
  const queryValue = () => ev(`document.querySelector('#query')?.value ?? null`)
  const SAVED_DATE = /^\d{1,2}월 \d{1,2}일에 저장했어요$/
  const LOADED = "저장한 취향을 불러왔어요. '취향 적용하기'를 눌러야 적용돼요."
  // L8.1 허락분(12/04, U3): 스토리 쪽만 새 글자 (아래 고르기 · 점검 이름 · "취소" 기대값도 같음)
  const FULL_TASTE = ['1순위 · 판타지·SF', '2순위 · 로맨스', '스토리 · 만남·연애·이별', '소재 · 사랑·연애']

  // ----- 비회원 -----
  await viewport(1280)
  await go(MOCK)
  await openPrefs()
  const guestView = await savedView()
  ok(
    '[L11.4] 비회원: 모달 요약 아래 줄에 버튼 없이 "로그인하면 취향을 저장할 수 있어요" 한 줄, 맨 아래 "선택 초기화 · 취향 적용하기 (0)" 그대로',
    guestView.guest === '로그인하면 취향을 저장할 수 있어요' && guestView.save === null && guestView.load === null &&
      (await ev(`(() => { const s = document.querySelector(${JSON.stringify(SAVED)}); return s.previousElementSibling.classList.contains('pref-modal-body') && s.nextElementSibling.classList.contains('pref-modal-footer') })()`)) &&
      JSON.stringify(await modalFooter()) === JSON.stringify({ apply: '취향 적용하기 (0)', reset: true, count: '0개 골랐어요', summary: [] }),
    JSON.stringify(guestView),
  )
  await pickInTab('장르', ['로맨스'])
  await applyPrefs()
  ok(
    '[L11.4] 비회원: 취향 적용 · 추천은 지금처럼 (태그 "1순위 · 로맨스" → 결과 3권)',
    JSON.stringify(await homeTags()) === JSON.stringify(['1순위 · 로맨스']) && (await submitSearch()) && (await waitFor(`document.querySelectorAll('.card').length === 3`, 9000)),
  )

  // ----- 회원: 저장 · 불러오기 · 지우기 -----
  await go(MOCK)
  await mockLogin()
  await waitFor(headerIs(loggedIn(0)))
  await waitFor(`!!document.querySelector('#query')`)
  await setValue('#query', '바다 모험')
  await openPrefs()
  await savedIdle()
  const emptyView = await savedView()
  const axNames = (await axButtons('저장한 취향')).map((b) => b.name).sort()
  ok(
    '[L11.4] 회원 · 저장한 것 없음: "저장한 취향이 없어요", 0개라 "내 취향 저장" 꺼짐, 불러오기 · 지우기 꺼짐, 낭독기 이름 "저장한 취향 불러오기 · 지우기"',
    emptyView.state === '저장한 취향이 없어요' && emptyView.save === true && emptyView.load === true && emptyView.del === true &&
      JSON.stringify(axNames) === JSON.stringify(['저장한 취향 불러오기', '저장한 취향 지우기']),
    JSON.stringify({ emptyView, axNames }),
  )
  await pickInTab('장르', ['판타지·SF', '로맨스'])
  await pickInTab('스토리', ['만남·연애·이별']) // L8.1 허락분(12/04, U3)
  await pickInTab('소재', ['사랑·연애'])
  await savedClick('.pref-saved-save')
  await savedIdle()
  const savedNow = await savedView()
  ok(
    '[L11.4] 4개 고르고 "내 취향 저장" → "취향을 저장했어요." + "○월 ○일에 저장했어요", 불러오기 · 지우기 켜짐, 포커스는 "내 취향 저장"으로',
    savedNow.msg === '취향을 저장했어요.' && SAVED_DATE.test(savedNow.state) && savedNow.load === false && savedNow.del === false && (await focusedLabel()) === '내 취향 저장',
    JSON.stringify(savedNow),
  )
  await shot('67_taste_saved_1280')
  await closePrefs()
  const tagsAfterSave = await homeTags()
  await openPrefs()
  await savedIdle()
  ok(
    '[L11.4] 저장은 적용이 아님: × 로 닫으면 검색 상자 태그 없음 · 다시 열면 고른 것 0개 + 서버에서 다시 확인한 "○월 ○일에 저장했어요"',
    JSON.stringify(tagsAfterSave) === '[]' && (await modalFooter()).count === '0개 골랐어요' && SAVED_DATE.test((await savedView()).state),
  )
  await savedClick('.pref-saved-load')
  const loaded = await savedView()
  ok(
    '[L11.4] 0개에서 "불러오기" → 묻지 않고 모달 선택만 바뀜 (장르 순위 그대로 · 스토리 "만남·연애·이별" · 소재 "사랑·연애" 따로) + 안내, 아직 태그 없음 · 검색 문장 그대로',
    loaded.question === null && loaded.msg === LOADED && JSON.stringify(await modalSummary()) === JSON.stringify(FULL_TASTE) &&
      (await modalFooter()).apply === '취향 적용하기 (4)' && JSON.stringify(await homeTags()) === '[]' && (await queryValue()) === '바다 모험',
    JSON.stringify({ loaded, summary: await modalSummary(), query: await queryValue() }),
  )
  await applyPrefs()
  ok(
    '[L11.4] 불러온 뒤 "취향 적용하기" → 검색 상자 태그 4개, 검색 문장 "바다 모험"은 그대로 (불러오기는 검색 문장을 건드리지 않음)',
    JSON.stringify(await homeTags()) === JSON.stringify(FULL_TASTE) && (await queryValue()) === '바다 모험',
    JSON.stringify({ tags: await homeTags(), query: await queryValue() }),
  )

  // ----- 지금 고른 것과 부딪힐 때 (결정기록 L11.4 ④) -----
  await openPrefs()
  await savedIdle()
  await savedClick('.pref-saved-load')
  const sameView = await savedView()
  ok('[L11.4] 지금 고른 것이 저장한 것과 같으면 묻지 않고 불러옴', sameView.question === null && sameView.msg === LOADED, JSON.stringify(sameView))
  await pickInTab('장르', ['로맨스', '에세이']) // 로맨스 빼고 에세이 넣기 → [판타지·SF, 에세이]
  await savedClick('.pref-saved-load')
  await sleep(100)
  ok(
    '[L11.4] 지금 고른 것이 다르면 "지금 고른 것을 저장한 취향으로 바꿀까요?" + 포커스는 "취소"',
    (await savedView()).question === '지금 고른 것을 저장한 취향으로 바꿀까요?' && (await focusedLabel()) === '취소',
  )
  await confirmClick('취소')
  await sleep(100)
  ok(
    '[L11.4] "취소" → 고른 것 그대로 ([판타지·SF, 에세이] + 스토리 · 소재), 포커스는 "불러오기"로',
    JSON.stringify(await modalSummary()) === JSON.stringify(['1순위 · 판타지·SF', '2순위 · 에세이', '스토리 · 만남·연애·이별', '소재 · 사랑·연애']) && // L8.1 허락분(U3)
      (await savedView()).question === null && (await focusedLabel()) === '저장한 취향 불러오기',
    JSON.stringify(await modalSummary()),
  )
  await savedClick('.pref-saved-load')
  await confirmClick('바꾸기')
  ok('[L11.4] "바꾸기" → 저장한 취향으로 (순위 포함) + 불러왔다는 안내', JSON.stringify(await modalSummary()) === JSON.stringify(FULL_TASTE) && (await savedView()).msg === LOADED)

  // ----- 덮어쓰기 -----
  await ev(`[...document.querySelectorAll('${MODAL} .pref-modal-footer button')].find(b => b.textContent === '선택 초기화').click(), true`)
  await pickInTab('장르', ['에세이'])
  await savedClick('.pref-saved-save')
  await savedIdle()
  await closePrefs()
  await openPrefs()
  await savedIdle()
  await savedClick('.pref-saved-load')
  await confirmClick('바꾸기') // 지금 고른 것(적용된 4개)이 저장한 것과 달라서 묻는다
  ok('[L11.4] 다시 저장하면 통째로 덮어씀 → 불러오면 "1순위 · 에세이" 1개만', JSON.stringify(await modalSummary()) === JSON.stringify(['1순위 · 에세이']))

  // ----- 지우기 (한 번 더 묻기) -----
  await savedClick('.pref-saved-delete')
  await sleep(100)
  const deleteAsk = await savedView()
  const deleteFocus = await focusedLabel()
  await confirmClick('취소')
  await sleep(100)
  ok(
    '[L11.4] "지우기" → "저장한 취향을 지울까요?" + 포커스 "취소", 취소하면 그대로 (지우기 켜짐 · 포커스 "지우기")',
    deleteAsk.question === '저장한 취향을 지울까요?' && deleteFocus === '취소' && (await savedView()).del === false && (await focusedLabel()) === '저장한 취향 지우기',
    JSON.stringify({ deleteAsk, deleteFocus }),
  )
  await savedClick('.pref-saved-delete')
  await confirmClick('지우기')
  await savedIdle()
  await sleep(100)
  const deleted = await savedView()
  ok(
    '[L11.4] 확인 "지우기" → "저장한 취향을 지웠어요." · "저장한 취향이 없어요" · 불러오기 · 지우기 꺼짐, 모달 선택은 그대로, 포커스는 안내 문장',
    deleted.msg === '저장한 취향을 지웠어요.' && deleted.state === '저장한 취향이 없어요' && deleted.load === true && deleted.del === true &&
      JSON.stringify(await modalSummary()) === JSON.stringify(['1순위 · 에세이']) && (await ev(`document.activeElement?.classList.contains('pref-saved-message')`)),
    JSON.stringify(deleted),
  )
  await closePrefs()
  await openPrefs()
  await savedIdle()
  ok('[L11.4] 지운 뒤 다시 열어도 "저장한 취향이 없어요" (서버에서도 지워짐)', (await savedView()).state === '저장한 취향이 없어요')
  ok(
    '[L11.4] 저장한 취향은 브라우저 저장소(localStorage · sessionStorage)에 남지 않음',
    !(await ev(`/GB0|SB0|MB0/.test(JSON.stringify({ ...localStorage, ...sessionStorage }))`)),
  )
  await closePrefs()
  await clickText('.site-header button', '로그아웃')
  await waitFor(headerIs(LOGGED_OUT))
  await openPrefs()
  ok('[L11.4] 로그아웃 → 모달은 비회원 안내 한 줄 (앞 회원의 저장 상태가 남지 않음)', (await savedView()).guest === '로그인하면 취향을 저장할 수 있어요')
  await closePrefs()

  // ----- 실패 · 느림 · 없는 버튼 (?mock_taste) -----
  /** 주소로 가서 로그인 → 모달 열기 (확인이 끝날 때까지는 기다리지 않음) */
  async function tasteStart(query) {
    await go(MOCK + query)
    await mockLogin()
    await waitFor(headerIs(loggedIn(0)))
    await waitFor(`!!document.querySelector('#query')`)
    await openPrefs()
  }
  await tasteStart('?mock_taste=fail')
  await savedIdle()
  await pickInTab('장르', ['로맨스'])
  await savedClick('.pref-saved-save')
  await savedIdle()
  const failView = await savedView()
  ok(
    '[L11.4] 저장 실패 → "취향을 저장하지 못했어요. 잠시 후 다시 시도해 주세요." (오류 모양) + 상태 줄 그대로 "저장한 취향이 없어요" (성공처럼 보이지 않음), 다시 누를 수 있음',
    failView.msg === '취향을 저장하지 못했어요. 잠시 후 다시 시도해 주세요.' && failView.msgError === true && failView.state === '저장한 취향이 없어요' &&
      failView.save === false && failView.load === true,
    JSON.stringify(failView),
  )
  await tasteStart('?mock_taste=load_fail')
  await savedIdle()
  await pickInTab('장르', ['로맨스'])
  const loadFailView = await savedView()
  ok(
    '[L11.4] 열 때 확인 실패 → "저장한 취향을 확인하지 못했어요." · 불러오기 · 지우기 꺼짐, 저장은 켜짐 (모달의 나머지는 그대로)',
    loadFailView.msg === '저장한 취향을 확인하지 못했어요.' && loadFailView.load === true && loadFailView.del === true && loadFailView.save === false &&
      (await modalFooter()).apply === '취향 적용하기 (1)',
    JSON.stringify(loadFailView),
  )
  await tasteStart('?mock_taste=slow')
  const slowOpening = await savedView()
  await savedIdle()
  await pickInTab('장르', ['로맨스'])
  await savedClick('.pref-saved-save')
  await sleep(300)
  const slowSending = await ev(`(() => { const s = document.querySelector(${JSON.stringify(SAVED)}); return s.getAttribute('aria-busy') === 'true' && [...s.querySelectorAll('button')].every(b => b.disabled) })()`)
  await savedIdle()
  ok(
    '[L11.4] 느린 응답: 여는 동안 "저장한 취향을 확인하는 중…" · 보내는 동안 버튼 3개 모두 잠김(aria-busy) → 끝나면 저장됨',
    slowOpening.state === '저장한 취향을 확인하는 중…' && slowOpening.load === true && slowSending === true && (await savedView()).msg === '취향을 저장했어요.',
    JSON.stringify({ slowOpening, slowSending }),
  )
  await tasteStart('?mock_taste=stale')
  await savedIdle()
  await savedClick('.pref-saved-load')
  const onlyStale = await savedView()
  ok(
    '[L11.4] 저장값이 지금은 없는 버튼뿐 → "불러올 수 있는 취향이 없어요…" (오류 모양), 고른 것은 그대로 0개',
    onlyStale.msg === '불러올 수 있는 취향이 없어요. 지금은 없는 버튼만 저장돼 있었어요.' && onlyStale.msgError === true && (await modalFooter()).count === '0개 골랐어요',
    JSON.stringify(onlyStale),
  )
  await pickInTab('장르', ['로맨스'])
  await pickInTab('스토리', ['성장·인생'])
  await savedClick('.pref-saved-save')
  await savedIdle()
  await closePrefs()
  await openPrefs()
  await savedIdle()
  await savedClick('.pref-saved-load')
  ok(
    '[L11.4] 없는 버튼 2개가 섞인 옛 저장값 → 그 2개만 빼고 불러옴 + "지금은 없는 버튼 2개는 빼고 불러왔어요…"',
    JSON.stringify(await modalSummary()) === JSON.stringify(['1순위 · 로맨스', '스토리 · 성장·인생']) &&
      (await savedView()).msg === "지금은 없는 버튼 2개는 빼고 불러왔어요. '취향 적용하기'를 눌러야 적용돼요.",
    JSON.stringify({ summary: await modalSummary(), msg: (await savedView()).msg }),
  )
  await closePrefs()

  // ----- 구글 로그인 복귀용 임시 선택(L2 sessionStorage)과 함께 써도 꼬이지 않음 -----
  const TASTE_GOOGLE_KEY = 'readable_google_return' // 아래 구글 구역의 GOOGLE_KEY 와 같은 값 (그 상수는 아직 선언 전이라 따로 둠)
  await go(MOCK)
  await ev(`sessionStorage.setItem(${JSON.stringify(TASTE_GOOGLE_KEY)}, JSON.stringify({ screen: 'results', isbn13: null, query: null, answers: [], preferences: { genres: ['GB01'], moods: [], topics: [] }, savedAt: Date.now() })), true`)
  await go(MOCK + '?mock_delay=0&google=failed')
  await waitFor(`document.querySelector('h1')?.textContent === '로그인' && !!document.querySelector('#login-id')`)
  // 이미 로그인 화면이라 머리말 "로그인"을 다시 누르지 않고 그 자리에서 로그인 (돌아갈 화면 정보를 그대로 둠)
  await setInput('#login-id', 'sample01')
  await setInput('#login-password', 'sample1234')
  await ev(`document.querySelector('.auth-submit').click(), true`)
  await waitFor(headerIs(loggedIn(0)))
  await openPrefsFromHeader()
  await savedIdle()
  const restored = await modalSummary()
  await savedClick('.pref-saved-save')
  await savedIdle()
  await pickInTab('장르', ['에세이'])
  await savedClick('.pref-saved-load')
  await confirmClick('바꾸기')
  const afterLoad = await modalSummary()
  await applyPrefs()
  ok(
    '[L11.4] 구글 복귀로 되살린 취향(로맨스)과 함께: 모달에 그대로 → 저장 → 에세이를 더한 뒤 불러오기 · 바꾸기 → 로맨스만 → 적용, 복귀용 sessionStorage 는 비어 있음',
    JSON.stringify(restored) === JSON.stringify(['1순위 · 로맨스']) && JSON.stringify(afterLoad) === JSON.stringify(['1순위 · 로맨스']) &&
      JSON.stringify(await homeTags()) === JSON.stringify(['1순위 · 로맨스']) && (await ev(`sessionStorage.getItem(${JSON.stringify(TASTE_GOOGLE_KEY)}) === null`)),
    JSON.stringify({ restored, afterLoad }),
  )

  // ----- 375px -----
  await viewport(375, 812)
  await go(MOCK)
  await mockLogin()
  await waitFor(headerIs(loggedIn(0)))
  await waitFor(`!!document.querySelector('#query')`)
  await openPrefs()
  await savedIdle()
  await pickInTab('장르', ['판타지·SF', '로맨스'])
  await savedClick('.pref-saved-save')
  await savedIdle()
  await noHScroll('[L11.4] 취향 모달 + 내 취향 줄', 375)
  const insideModal = `(() => { const d = document.querySelector('${MODAL}').getBoundingClientRect()
    return [...document.querySelectorAll(${JSON.stringify(`${SAVED} button, ${SAVED} p`)})].every(e => { const r = e.getBoundingClientRect(); return r.left >= d.left - 0.5 && r.right <= d.right + 0.5 }) })()`
  ok('[L11.4] 375px: "내 취향" 줄의 버튼 · 글자가 모두 모달 안 (넘치면 다음 줄로)', await ev(insideModal))
  await shot('67_taste_saved_375')
  await savedClick('.pref-saved-delete')
  await sleep(100)
  ok('[L11.4] 375px: "저장한 취향을 지울까요? [취소][지우기]"도 모달 안', (await savedView()).question === '저장한 취향을 지울까요?' && (await ev(insideModal)))
  await shot('68_taste_confirm_375')
  await closePrefs()
  await viewport(1280)

  // ----- 실제(real): 저장한 취향 확인이 401 → 앱이 로그인 전 상태로, 줄은 비회원 안내 (응답만 바꿔치기, DB 에 쓰지 않음) -----
  const tasteFulfill = (requestId, status, data) =>
    send('Fetch.fulfillRequest', {
      requestId,
      responseCode: status,
      responseHeaders: [{ name: 'Content-Type', value: 'application/json' }],
      body: Buffer.from(JSON.stringify(data), 'utf8').toString('base64'),
    })
  const fakeTasteExpired = async (m) => {
    if (m.method !== 'Fetch.requestPaused') return
    const { requestId, request } = m.params
    const path = new URL(request.url).pathname
    if (path === '/api/auth/me') return tasteFulfill(requestId, 200, { user: { login_id: 'taste01', nickname: '취향회원' } })
    if (path === '/api/saved-preferences') return tasteFulfill(requestId, 401, { detail: '로그인이 필요해요' })
    return send('Fetch.continueRequest', { requestId })
  }
  eventHandlers.push(fakeTasteExpired)
  await send('Fetch.enable', { patterns: [{ urlPattern: '*/api/auth/me' }, { urlPattern: '*/api/saved-preferences' }] })
  await go(REAL)
  await waitFor(`[...document.querySelectorAll('.site-header button')].some(b => b.textContent === '취향회원님')`)
  await openPrefs()
  ok(
    '[L11.4][real] 회원으로 모달을 열었는데 저장한 취향 확인이 401 → 헤더는 로그인 전, "내 취향" 줄은 비회원 안내 (모달은 그대로 열림)',
    (await waitFor(`document.querySelector(${JSON.stringify(`${SAVED} .pref-saved-guest`)})?.textContent === '로그인하면 취향을 저장할 수 있어요'`)) &&
      (await ev(`[...document.querySelectorAll('.site-header button')].some(b => b.textContent === '로그인')`)) && (await ev(modalOpen)),
  )
  await closePrefs()
  await send('Fetch.disable')
  eventHandlers.splice(eventHandlers.indexOf(fakeTasteExpired), 1)

  // =====================================================================
  // D4 2단계: 화면 배경 — 홈 · 추천 결과 · 나만의 도서관 (mock, 새로 추가. 위의 기존 점검은 그대로)
  //   - 화면마다 main 클래스 (:has() 대신 클래스, 김경 결정 12/04) · 배경 · 화면 가로 끝까지 칠해짐
  //   - 배경을 넓혀도 내용 폭 · 가운데 위치는 예전 그대로 (홈 928 · 결과 1088 · 서재 928, 375px 은 좌우 14px)
  //   - 범위 밖 화면(상세 · 내 정보)은 main 클래스 "container" 하나 그대로
  // =====================================================================
  /** main 의 클래스 · 배경 · 왼쪽 여백 · 위치 */
  const d4Main = () =>
    ev(`(() => { const m = document.querySelector('main'), s = getComputedStyle(m), r = m.getBoundingClientRect()
      return { cls: m.className, bg: s.backgroundImage, pl: s.paddingLeft, pr: s.paddingRight, left: Math.round(r.left), width: Math.round(r.width), cw: document.documentElement.clientWidth } })()`)
  /** 내용 상자의 폭 · 가운데인지 (좌우 남는 폭 차이 1px 이하) */
  const d4Box = (sel) =>
    ev(`(() => { const e = document.querySelector(${JSON.stringify(sel)}); if (!e) return null; const r = e.getBoundingClientRect(), cw = document.documentElement.clientWidth
      return { width: Math.round(r.width), centered: Math.abs(r.left - (cw - r.right)) <= 1 } })()`)
  const d4Full = (m) => m.left === 0 && m.width === m.cw // 배경이 화면 가로 끝까지
  const d4TopTint = (m) => m.bg.startsWith('linear-gradient') && m.bg.includes('rgb(243, 248, 253)') && m.bg.includes('280px') // 위 280px 연하늘 → 흰색
  const d4HeroPlain = `(() => { const s = getComputedStyle(document.querySelector('.home-hero'))
    return s.backgroundImage === 'none' && s.backgroundColor === 'rgba(0, 0, 0, 0)' && s.borderRadius === '0px' && s.boxShadow === 'none' && s.borderTopWidth === '0px' })()`

  // --- 홈 ---
  await viewport(1280)
  await go(MOCK)
  await waitFor(`!!document.querySelector('#query')`)
  const d4Home = await d4Main()
  ok(
    '[D4] 1280 홈: main 클래스 "container container-home" · 본문 전체(화면 가로 끝까지)에 그라데이션 3겹',
    d4Home.cls === 'container container-home' && d4Full(d4Home) && (d4Home.bg.match(/radial-gradient/g) ?? []).length === 3,
    JSON.stringify(d4Home),
  )
  ok('[D4] 1280 홈: 로고 · 제목 · 검색창을 감싼 큰 둥근 바탕 상자 없음 (.home-hero 바탕 · 모서리 · 그림자 · 테두리 없음)', await ev(d4HeroPlain))
  const d4HomeBox = await d4Box('.home')
  ok('[D4] 1280 홈: 내용 폭 928px 그대로 · 가운데', d4HomeBox?.width === 928 && d4HomeBox.centered, JSON.stringify(d4HomeBox))
  await shot('d4_home_1280')
  await viewport(375)
  await go(MOCK)
  await waitFor(`!!document.querySelector('#query')`)
  const d4Home375 = await d4Main()
  const d4HomeBox375 = await d4Box('.home')
  ok(
    '[D4] 375 홈: 같은 클래스 · 큰 상자 없음 · 좌우 여백 14px (내용 폭 = 화면 - 28)',
    d4Home375.cls === 'container container-home' && d4Full(d4Home375) && (await ev(d4HeroPlain)) && d4Home375.pl === '14px' && d4HomeBox375?.width === d4Home375.cw - 28,
    JSON.stringify([d4Home375, d4HomeBox375]),
  )
  await noHScroll('[D4] 홈 (배경 정리 뒤)', 375)
  await shot('d4_home_375')

  // --- 추천 결과 ---
  await viewport(1280)
  await go(MOCK)
  await search('모험')
  await waitFor(`document.querySelectorAll('.card').length === 3`)
  const d4Results = await d4Main()
  ok(
    '[D4] 1280 결과: main 클래스 "container container-wide" · 화면 가로 끝까지 흰 바탕 + 위 280px 연하늘 그라데이션',
    d4Results.cls === 'container container-wide' && d4Full(d4Results) && d4TopTint(d4Results),
    JSON.stringify(d4Results),
  )
  const d4ResultsBox = await d4Box('.results-layout')
  ok('[D4] 1280 결과: 내용 폭 1088px(1120 - 여백 32) 그대로 · 가운데 · 현재 검색 조건 칸 있음', d4ResultsBox?.width === 1088 && d4ResultsBox.centered && (await ev(`!!document.querySelector('.results-conditions')`)),JSON.stringify(d4ResultsBox))
  await shot('d4_results_1280')
  await viewport(375)
  const d4Results375 = await d4Main()
  ok('[D4] 375 결과: 좌우 여백 14px 그대로 · 배경 그대로', d4Results375.pl === '14px' && d4Results375.pr === '14px' && d4TopTint(d4Results375), JSON.stringify(d4Results375))
  await noHScroll('[D4] 결과 (배경 정리 뒤)', 375)
  await shot('d4_results_375')

  // --- 나만의 도서관: 로그인 전 (안내 상자) ---
  await viewport(1280)
  await clickText('.site-header button', '나만의 도서관')
  await waitFor(`document.querySelector('h1')?.textContent === '내 서재' && !!document.querySelector('main .login-required')`)
  const d4ShelfOut = await d4Main()
  const d4ShelfBox = await d4Box('main > section')
  ok(
    '[D4] 1280 나만의 도서관(로그인 전): main 클래스 "container container-shelf" · 결과와 같은 배경 · 내용 폭 928px 가운데',
    d4ShelfOut.cls === 'container container-shelf' && d4Full(d4ShelfOut) && d4TopTint(d4ShelfOut) && d4ShelfBox?.width === 928 && d4ShelfBox.centered,
    JSON.stringify([d4ShelfOut, d4ShelfBox]),
  )
  await shot('d4_shelf_out_1280')
  await viewport(375)
  const d4ShelfOut375 = await d4Main()
  ok('[D4] 375 나만의 도서관(로그인 전): 좌우 여백 14px · 배경 그대로', d4ShelfOut375.pl === '14px' && d4ShelfOut375.pr === '14px' && d4TopTint(d4ShelfOut375), JSON.stringify(d4ShelfOut375))
  await noHScroll('[D4] 나만의 도서관 로그인 전', 375)
  await shot('d4_shelf_out_375')

  // --- 나만의 도서관: 로그인 후 (빈 서재 → 목록) ---
  await viewport(1280)
  await mockLogin()
  await waitFor(`!!document.querySelector('.shelf-empty')`)
  const d4ShelfEmpty = await d4Main()
  const d4ShelfEmptyBox = await d4Box('main > section')
  ok(
    '[D4] 1280 나만의 도서관(빈 서재): 같은 클래스 · 배경 · 내용 폭 928px 가운데',
    d4ShelfEmpty.cls === 'container container-shelf' && d4TopTint(d4ShelfEmpty) && d4ShelfEmptyBox?.width === 928 && d4ShelfEmptyBox.centered,
    JSON.stringify([d4ShelfEmpty, d4ShelfEmptyBox]),
  )
  await shot('d4_shelf_empty_1280')
  await viewport(375)
  await noHScroll('[D4] 나만의 도서관 빈 서재', 375)
  await shot('d4_shelf_empty_375')
  await viewport(1280)
  await clickText('.site-header button', '책 찾기')
  await search('모험')
  await waitFor(`document.querySelectorAll('.card').length === 3`)
  await ev(`document.querySelectorAll('.card-save')[0].click(), true`)
  await waitFor(`document.querySelectorAll('.card-save')[0]?.textContent === '♥ 내 서재에 담김'`)
  await clickText('.site-header button', '나만의 도서관')
  await waitFor(`document.querySelectorAll('.shelf-row').length === 1`)
  const d4ShelfList = await d4Main()
  const d4ShelfListBox = await d4Box('main > section')
  ok(
    '[D4] 1280 나만의 도서관(목록 1권): 같은 클래스 · 배경 · 내용 폭 928px 가운데',
    d4ShelfList.cls === 'container container-shelf' && d4TopTint(d4ShelfList) && d4ShelfListBox?.width === 928 && d4ShelfListBox.centered,
    JSON.stringify([d4ShelfList, d4ShelfListBox]),
  )
  await shot('d4_shelf_list_1280')
  await viewport(375)
  await noHScroll('[D4] 나만의 도서관 목록', 375)
  await shot('d4_shelf_list_375')
  await viewport(1280)

  // --- 범위 밖 화면은 그대로 (상세 · 내 정보) ---
  await clickShelfButton('상세 보기') // L11.5 허락분(12/06, 표 A6)
  await waitFor(`!!document.querySelector('.detail-title')`)
  const d4DetailCls = await ev(`document.querySelector('main').className`)
  await clickText('.site-header button', '[샘플] 독자님')
  await waitFor(`!!document.querySelector('.myinfo')`)
  const d4MyInfoCls = await ev(`document.querySelector('main').className`)
  ok('[D4] 범위 밖 화면: 상세 · 내 정보의 main 클래스는 "container" 하나 그대로', d4DetailCls === 'container' && d4MyInfoCls === 'container', JSON.stringify([d4DetailCls, d4MyInfoCls]))
  await clickText('.site-header button', '로그아웃')
  await waitFor(headerIs(LOGGED_OUT))

  // =====================================================================
  // D4 3단계: 로그인 · 회원가입 = 머리말 없는 흰 화면 + 로고 버튼 (mock, 새로 추가)
  //   - 머리말은 그리지 않음 (CSS 숨김이 아님) · 내 정보에는 머리말 그대로
  //   - 머리말이 없어도 남아야 할 것: 가짜 데이터 안내 띠 · 화면 위 알림 · 최근 본 책 버튼 · 꼬리말 출처 줄
  // =====================================================================
  const D4_HOME_NAME = '읽어볼래 처음 화면으로'
  /** 로그인 · 회원가입 화면 모양: 머리말 · 클래스 · 흰 바탕 · 카드 모양 없음 · 위 여백 · 폼 폭 · 로고 버튼 · 흰 꼬리말 */
  const d4Auth = () =>
    ev(`(() => { const app = document.querySelector('.app'), main = document.querySelector('main'), card = document.querySelector('.auth-card'), page = document.querySelector('.auth-page')
      const cs = getComputedStyle(card), foot = document.querySelector('.site-footer'), fs = getComputedStyle(foot), btn = document.querySelector('.auth-home-link'), img = btn?.querySelector('img')
      return { header: !!document.querySelector('.site-header'), appCls: app.className, mainCls: main.className,
        appBg: getComputedStyle(app).backgroundColor, mainBg: getComputedStyle(main).backgroundColor,
        card: [cs.backgroundColor, cs.borderTopWidth, cs.borderRadius, cs.boxShadow].join(' | '), cardW: Math.round(card.getBoundingClientRect().width),
        top: getComputedStyle(page).paddingTop,
        btn: !!btn && btn.tagName === 'BUTTON' && btn.type === 'button' && btn.getAttribute('aria-label') === ${JSON.stringify(D4_HOME_NAME)} && !!btn.closest('.auth-card'),
        img: !!img && img.getAttribute('alt') === '' && img.getAttribute('src') === '/readable_logo.svg' && img.classList.contains('auth-logo'),
        footBg: fs.backgroundColor, footColor: getComputedStyle(foot.querySelector('p')).color,
        foot: [...foot.querySelectorAll('p')].map(p => p.textContent) } })()`)
  const WHITE = 'rgb(255, 255, 255)'
  const MUTED = 'rgb(95, 107, 116)' // --muted #5f6b74 (흰 바탕 대비 5.47:1)
  const FONT_LINE = "본 서비스에는 ㈜여기어때컴퍼니가 제공한 '여기어때 잘난체 2'이 적용되어 있습니다."
  const d4AuthLook = (a, cls, top, w) =>
    !a.header && a.appCls === 'app app-auth' && a.mainCls === cls && a.appBg === WHITE && a.mainBg === WHITE &&
    a.card === 'rgba(0, 0, 0, 0) | 0px | 0px | none' && a.cardW === w && a.top === top && a.btn && a.img &&
    a.footBg === WHITE && a.footColor === MUTED && a.foot.includes(FONT_LINE)

  // --- 로그인 1280 ---
  await viewport(1280)
  await go(MOCK)
  await clickText('.site-header button', '로그인')
  await waitFor(`!!document.querySelector('#login-id')`)
  const d4Login = await d4Auth()
  ok(
    '[D4] 1280 로그인: 머리말 없음 · 클래스 app-auth / container-auth · 화면 · 꼬리말 흰색(글자 --muted) · 카드 모양 없음(폼 폭 440) · 위 여백 120px · 출처 줄 있음',
    d4AuthLook(d4Login, 'container container-auth', '120px', 440),
    JSON.stringify(d4Login),
  )
  ok(
    `[D4] 로그인 로고 = <button type="button"> · 낭독기 이름 "${D4_HOME_NAME}" · 그림은 꾸밈(alt="")`,
    d4Login.btn && d4Login.img && JSON.stringify((await axButtons(D4_HOME_NAME)).map((b) => b.name)) === JSON.stringify([D4_HOME_NAME]),
  )
  ok(
    '[D4] 머리말이 없어도 남음: 가짜 데이터 안내 띠(맨 위) · 최근 본 책 버튼 · 로그인 폼 그대로(아이디 · 비밀번호 · 상태 유지 · 로그인 · 회원가입 링크 · 아이디 칸에 커서)',
    await ev(`(() => { const v = (s) => { const e = document.querySelector(s); return !!e && e.offsetHeight > 0 }
      return v('.mode-banner') && document.querySelector('.app').firstElementChild.classList.contains('mode-banner') && v('.recent-fab')
        && v('#login-id') && v('#login-password') && v('.checkbox-line input') && v('.auth-submit') && v('.auth-switch button') && document.activeElement?.id === 'login-id' })()`),
  )
  // 진짜 키보드(CDP 키 입력): 아이디 칸에서 Shift+Tab → 바로 앞의 로고 버튼으로 · 초점 테두리 보임
  await send('Input.dispatchKeyEvent', { type: 'keyDown', key: 'Tab', code: 'Tab', windowsVirtualKeyCode: 9, modifiers: 8 })
  await send('Input.dispatchKeyEvent', { type: 'keyUp', key: 'Tab', code: 'Tab', windowsVirtualKeyCode: 9, modifiers: 8 })
  ok(
    '[D4] 키보드: 아이디 칸에서 Shift+Tab → 로고 버튼 · 초점 테두리가 보임 (3px 실선)',
    await ev(`(() => { const b = document.activeElement; const s = getComputedStyle(b); return b.classList.contains('auth-home-link') && b.matches(':focus-visible') && s.outlineStyle === 'solid' && s.outlineWidth === '3px' })()`),
    await ev(`document.activeElement?.className ?? ''`),
  )
  await shot('d4_login_1280')
  // 로고 버튼 → 처음 화면 (머리말 로고와 같은 goSearch): 검색 화면 · 머리말 다시 보임 · 클래스 원래대로
  await ev(`document.querySelector('.auth-home-link').click(), true`)
  ok(
    '[D4] 로그인 로고 버튼 → 처음 화면(검색) · 머리말 다시 보임 · app-auth 없어짐',
    await waitFor(`!!document.querySelector('#query') && !!document.querySelector('.site-header') && document.querySelector('.app').className === 'app' && document.querySelector('main').className === 'container container-home'`),
  )

  // --- 로그인 375 ---
  await viewport(375)
  await go(MOCK)
  await clickText('.site-header button', '로그인')
  await waitFor(`!!document.querySelector('#login-id')`)
  const d4Login375 = await d4Auth()
  ok('[D4] 375 로그인: 같은 모양 · 위 여백 88px · 폼 폭 = 화면 - 28', d4AuthLook(d4Login375, 'container container-auth', '88px', 375 - 28), JSON.stringify(d4Login375))
  await noHScroll('[D4] 머리말 없는 로그인', 375)
  await shot('d4_login_375')

  // --- 회원가입 375 → 1280 ---
  await clickText('.auth-switch button', '회원가입')
  await waitFor(`document.querySelector('h1')?.textContent === '회원가입'`)
  const d4Signup375 = await d4Auth()
  ok('[D4] 375 회원가입: 머리말 없음 · 클래스 container-signup 더함 · 위 여백 40px · 로고 버튼', d4AuthLook(d4Signup375, 'container container-auth container-signup', '40px', 375 - 28), JSON.stringify(d4Signup375))
  await noHScroll('[D4] 머리말 없는 회원가입', 375)
  await shot('d4_signup_375')
  await viewport(1280)
  const d4Signup = await d4Auth()
  ok(
    '[D4] 1280 회원가입: 머리말 없음 · 흰 화면 · 카드 모양 없음(폼 폭 440) · 위 여백 40px · 개인정보 안내 · 안내 확인 체크 그대로',
    d4AuthLook(d4Signup, 'container container-auth container-signup', '40px', 440) && (await ev(`!!document.querySelector('#signup-notice') && !!document.querySelector('.checkbox-line input[aria-describedby]')`)),
    JSON.stringify(d4Signup),
  )
  await shot('d4_signup_1280')
  await ev(`document.querySelector('.auth-home-link').click(), true`)
  ok('[D4] 회원가입 로고 버튼 → 처음 화면(검색) · 머리말 다시 보임', await waitFor(`!!document.querySelector('#query') && !!document.querySelector('.site-header')`))

  // --- 화면 위 알림: 구글 로그인 실패로 로그인 화면에 왔을 때 (머리말 없이도 보임) ---
  await go(MOCK + '?google=failed')
  ok(
    '[D4] 머리말이 없어도 화면 위 알림이 보임 (구글 로그인 실패 → 로그인 화면 + role=alert 알림, 본문 위)',
    await waitFor(`(() => { const n = document.querySelector('.app-notice[role=alert]'); return !!n && n.offsetHeight > 0 && n.textContent === '구글 로그인에 실패했어요. 다시 시도해 주세요.'
      && !document.querySelector('.site-header') && !!document.querySelector('#login-id') && (n.compareDocumentPosition(document.querySelector('main')) & Node.DOCUMENT_POSITION_FOLLOWING) !== 0 })()`),
  )

  // --- 내 정보는 머리말 그대로 ---
  await go(MOCK)
  await mockLogin()
  await waitFor(headerIs(loggedIn(0)))
  await clickText('.site-header button', '[샘플] 독자님')
  await waitFor(`!!document.querySelector('.myinfo')`)
  ok(
    '[D4] 내 정보 화면에는 머리말 있음 · app-auth 없음 · 카드 모양(테두리) 그대로',
    await ev(`!!document.querySelector('.site-header') && document.querySelector('.app').className === 'app' && getComputedStyle(document.querySelector('.auth-card.myinfo')).borderTopWidth === '1px'`),
  )
  await clickText('.site-header button', '로그아웃')
  await waitFor(headerIs(LOGGED_OUT))

  // =====================================================================
  // D4 4단계: 안내 문구 — AI 추천 안내(홈 · 결과) · 꼬리말 3줄 + 마포중앙도서관 링크 (mock, 새로 추가)
  //   - 문구는 맨 위 PM_* 상수(PM 원문을 따로 적은 것)와 글자 그대로 비교
  //   - 링크색 대비는 화면에서 계산한 색으로 WCAG 식 그대로 (어두운 꼬리말 · 로그인 흰 꼬리말 둘 다 4.5:1 이상)
  // =====================================================================
  /** 꼬리말: 3줄 글자 그대로 · 링크 1개 = 공식 주소 · 새 탭 · noopener noreferrer · 낭독기용 "(새 탭에서 열림)" · 가운데 줄 안 */
  const d4FootOk = `(() => { const t = [...document.querySelectorAll('.site-footer p')].map(p => p.textContent.trim()); const a = [...document.querySelectorAll('.site-footer a')]
    return JSON.stringify(t) === ${JSON.stringify(JSON.stringify([FOOTER_FIRST, PM_FOOTER_LINE, FOOTER_FONT]))} && a.length === 1 && a[0].getAttribute('href') === ${JSON.stringify(MAPO_HOME)}
      && a[0].target === '_blank' && a[0].rel === 'noopener noreferrer' && a[0].querySelector('.visually-hidden')?.textContent === ' (새 탭에서 열림)' && !!a[0].closest('.site-footer-notice') })()`
  /** 꼬리말 링크 글자색 ↔ 꼬리말 바탕 대비 (WCAG 상대 밝기 식) · 밑줄 */
  const d4LinkContrast = `(() => { const a = document.querySelector('.site-footer a'), f = document.querySelector('.site-footer')
    const lum = (c) => { const [r, g, b] = c.match(/\\d+(\\.\\d+)?/g).slice(0, 3).map(Number).map(v => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4 }); return 0.2126 * r + 0.7152 * g + 0.0722 * b }
    const color = getComputedStyle(a).color, bg = getComputedStyle(f).backgroundColor, x = lum(color), y = lum(bg)
    return { ratio: Math.round(((Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05)) * 100) / 100, underline: getComputedStyle(a).textDecorationLine.includes('underline'), color, bg } })()`
  /** 요소들이 화면(375) 안에 있고 넘치지 않는지 */
  const d4Inside375 = (sels) =>
    ev(`${JSON.stringify(sels)}.every(s => { const e = document.querySelector(s); if (!e) return false; const r = e.getBoundingClientRect(); return r.left >= 0 && r.right <= 375 && e.scrollWidth <= e.clientWidth })`)

  // --- 홈 1280 ---
  await viewport(1280)
  await go(MOCK)
  await waitFor(`!!document.querySelector('#query')`)
  const d4HomeNote = await ev(`(() => { const n = [...document.querySelectorAll('main .ai-note')], s = document.querySelector('.home-steps'), r = n[0]?.getBoundingClientRect(), cw = document.documentElement.clientWidth
    return { count: n.length, text: n[0]?.textContent ?? '', home: !!n[0]?.classList.contains('home-ai-note'),
      afterSteps: !!s && !!n[0] && (s.compareDocumentPosition(n[0]) & Node.DOCUMENT_POSITION_FOLLOWING) !== 0 && r.top >= s.getBoundingClientRect().bottom,
      outside: !!n[0] && !n[0].closest('.home-hero, form, .home-steps'), centered: !!r && Math.abs(r.left - (cw - r.right)) <= 1, color: n[0] ? getComputedStyle(n[0]).color : '' } })()`)
  ok('[D4] 홈: AI 추천 안내 한 번 = PM 원문 글자 그대로', d4HomeNote.count === 1 && d4HomeNote.text === PM_AI_NOTE, JSON.stringify(d4HomeNote.text))
  ok(
    '[D4] 홈: 안내 자리 = 3단계 안내 아래 · 가운데 · 회색(--muted) · 검색 상자 · 칩 · 3단계 안내 밖 (김경 결정 12/04)',
    d4HomeNote.home && d4HomeNote.afterSteps && d4HomeNote.outside && d4HomeNote.centered && d4HomeNote.color === 'rgb(95, 107, 116)',
    JSON.stringify(d4HomeNote),
  )
  ok('[D4] 홈: 꼬리말 3줄 글자 그대로(가운데 줄 = PM 원문 + 링크) · 링크 1개(공식 주소 · 새 탭 · noopener noreferrer · 낭독기 "새 탭에서 열림")', await ev(d4FootOk))
  const d4DarkLink = await ev(d4LinkContrast)
  ok('[D4] 어두운 꼬리말(#333): 링크색 대비 4.5:1 이상 · 밑줄 (지금 링크색 #0a5ad4 는 2.06:1 이라 안 씀)', d4DarkLink.ratio >= 4.5 && d4DarkLink.underline && d4DarkLink.bg === 'rgb(51, 51, 51)', JSON.stringify(d4DarkLink))
  await shot('d4_notice_home_1280')

  // --- 결과 1280 ---
  await search('모험')
  await waitFor(`document.querySelectorAll('.card').length === 3`)
  ok(
    '[D4] 결과: 카드 목록 바로 아래 AI 추천 안내 한 번 = PM 원문 글자 그대로 · 옛 대출 안내(.loan-note · "전날 기준") 없음',
    await ev(`(() => { const n = [...document.querySelectorAll('main .ai-note')]; return n.length === 1 && n[0].textContent === ${JSON.stringify(PM_AI_NOTE)}
      && n[0].previousElementSibling?.classList.contains('card-list') && !document.querySelector('.loan-note') && !document.querySelector('main').textContent.includes('전날 기준') })()`),
  )
  await shot('d4_notice_results_1280')

  // --- 모든 화면에 같은 꼬리말 (결과 · 상세 · 나만의 도서관 · 로그인 · 회원가입 · 내 정보. L3.2: 추가 질문 화면은 없어짐) ---
  const d4FootBad = []
  const d4FootAt = async (name) => {
    if (!(await ev(d4FootOk))) d4FootBad.push(name)
  }
  await d4FootAt('결과')
  await openCard(0)
  await d4FootAt('상세')
  await clickText('.site-header button', '나만의 도서관')
  await waitFor(`document.querySelector('h1')?.textContent === '내 서재'`)
  await d4FootAt('나만의 도서관')
  await clickText('.site-header button', '로그인')
  await waitFor(`!!document.querySelector('#login-id')`)
  await d4FootAt('로그인')
  const d4WhiteLink = await ev(d4LinkContrast)
  await clickText('.auth-switch button', '회원가입')
  await waitFor(`document.querySelector('h1')?.textContent === '회원가입'`)
  await d4FootAt('회원가입')
  // L3.2 허락분(12/04, 표 A4): 추가 질문 화면이 없어져 그 화면 확인을 뺌 (7개 화면 → 6개)
  await go(MOCK)
  await mockLogin()
  await waitFor(headerIs(loggedIn(0)))
  await clickText('.site-header button', '[샘플] 독자님')
  await waitFor(`!!document.querySelector('.myinfo')`)
  await d4FootAt('내 정보')
  await clickText('.site-header button', '로그아웃')
  await waitFor(headerIs(LOGGED_OUT))
  ok('[D4] 모든 화면(결과 · 상세 · 나만의 도서관 · 로그인 · 회원가입 · 내 정보)에 같은 꼬리말 3줄 · 링크', d4FootBad.length === 0, JSON.stringify(d4FootBad)) // L3.2 허락분(12/04, 표 A4): 이름에서 "추가 질문" 뺌
  ok(
    '[D4] 로그인 흰 꼬리말: 링크색 대비 4.5:1 이상 · 밑줄 (흰 바탕용 --link)',
    d4WhiteLink.ratio >= 4.5 && d4WhiteLink.underline && d4WhiteLink.bg === 'rgb(255, 255, 255)',
    JSON.stringify(d4WhiteLink),
  )

  // --- 375 (홈 · 로그인): 넘침 없음 · 최근 본 책 버튼이 안내 · 꼬리말을 가리지 않음 ---
  await viewport(375, 812)
  await go(MOCK)
  await waitFor(`!!document.querySelector('#query')`)
  ok('[D4] 375 홈: AI 안내 · 꼬리말 가운데 줄 · 링크가 화면 안 (넘침 없음)', await d4Inside375(['.home-ai-note', '.site-footer-notice', '.site-footer a']))
  await noHScroll('[D4] 안내 문구가 있는 홈', 375)
  ok('[D4] 375 홈 끝: 최근 본 책 버튼이 AI 안내 · 버튼 · 꼬리말 글자를 가리지 않음', (await fabOverlaps()) === '[]', await fabOverlaps())
  await shot('d4_notice_home_375')
  await clickText('.site-header button', '로그인')
  await waitFor(`!!document.querySelector('#login-id')`)
  ok('[D4] 375 로그인: 꼬리말 가운데 줄 · 링크가 화면 안 (넘침 없음)', await d4Inside375(['.site-footer-notice', '.site-footer a']))
  await noHScroll('[D4] 꼬리말 3줄 로그인', 375)
  ok('[D4] 375 로그인 끝: 최근 본 책 버튼이 버튼 · 꼬리말 글자를 가리지 않음', (await fabOverlaps()) === '[]', await fabOverlaps())
  await shot('d4_notice_login_375')
  await viewport(1280)

  // =====================================================================
  // 구글 로그인 L2 (5단계에서 새로 추가. 위의 기존 점검은 그대로)
  //   - 가짜(mock)에서는 구글 사용 여부가 항상 false → 버튼 없음
  //   - 구글에서 돌아온 뒤의 처리(?google=ok|failed)는 주소만 바꿔서 확인 (진짜 구글에 가지 않음)
  // =====================================================================
  const GOOGLE_KEY = 'readable_google_return'
  const GOOGLE_FAILED = '구글 로그인에 실패했어요. 다시 시도해 주세요.'
  const noGoogleButton = `!document.querySelector('.google-button') && !document.querySelector('.auth-divider')`

  await go(MOCK)
  await clickText('.site-header button', '로그인')
  await waitFor(`!!document.querySelector('#login-id')`)
  await sleep(500) // 구글 사용 여부 응답을 기다림
  const noGoogleOnLogin = await ev(noGoogleButton)
  // D4 허락분(12/04, 표 A8): 로그인 화면에 머리말이 없어짐 → 화면 안 "아직 계정이 없으신가요? 회원가입" 버튼으로 (뜻 그대로)
  await clickText('.auth-switch button', '회원가입')
  await waitFor(`document.querySelector('h1')?.textContent === '회원가입'`)
  ok('[구글] mock: 로그인·회원가입 화면 모두 구글 버튼·"또는" 줄 없음 (사용 여부 false)', noGoogleOnLogin && (await ev(noGoogleButton)))

  // 구글로 떠나기 전에 저장해 둔 값이 있다고 치고(내 책장 화면, 책 1권) → 실패로 돌아옴
  await ev(`sessionStorage.setItem(${JSON.stringify(GOOGLE_KEY)}, JSON.stringify({ screen: 'bookshelf', isbn13: '9790000000001', savedAt: Date.now() })), true`)
  await go(MOCK + '?mock_delay=0&google=failed')
  ok(
    '[구글] ?google=failed → 로그인 화면 + 실패 안내(role=alert), 주소의 google= 만 지움, 저장한 값 지움',
    (await waitFor(`document.querySelector('h1')?.textContent === '로그인' && document.querySelector('.app-notice[role=alert]')?.textContent === ${JSON.stringify(GOOGLE_FAILED)}`)) &&
      (await ev(`location.search === '?mock_delay=0' && sessionStorage.getItem(${JSON.stringify(GOOGLE_KEY)}) === null`)),
    await ev(`location.search`),
  )
  await mockLogin()
  ok(
    // D1 허락분(12/02, 표 #2 · #4): 화면 제목 "내 책장" → "내 서재", 헤더 목록 → loggedIn(0)
    '[구글] 실패 뒤 아이디로 로그인 → 저장해 둔 화면(내 서재)으로, 저장해 둔 책은 담지 않음',
    await waitFor(`document.querySelector('h1')?.textContent === '내 서재' && ${headerIs(loggedIn(0))}`), // L3 1단계 허락(11/25): 헤더에 "취향으로 찾기"(6단계) · "○○님"이 버튼(7단계)
  )

  await go(MOCK + '?google=ok')
  ok(
    '[구글] ?google=ok 인데 서버는 로그인 안 됨 → 로그인 화면 + 실패 안내, 주소 정리',
    (await waitFor(`document.querySelector('h1')?.textContent === '로그인' && document.querySelector('.app-notice[role=alert]')?.textContent === ${JSON.stringify(GOOGLE_FAILED)}`)) &&
      (await ev(`location.search === ''`)),
  )

  await go(MOCK + '?google=hello')
  ok(
    '[구글] ?google=이상한값 → 무시하고 검색 화면 (안내 없음), 주소 정리',
    (await waitFor(`!!document.querySelector('#query')`)) && (await ev(`!document.querySelector('.app-notice') && location.search === ''`)),
  )

  // ----- L3 7단계에서 새로 추가 (위의 기존 점검은 그대로): 구글 복귀 저장 값 검사 -----
  //   저장 값을 직접 넣고 → 실패로 돌아옴(?google=failed) → 아이디로 로그인 → 돌아가는 곳을 본다
  //   (성공 복귀도 같은 함수 readGoogleReturn·returnScreenOf 를 쓴다. 성공 흐름은 아래 real 점검에서 따로 확인)
  const setGoogleSaved = (value) => ev(`sessionStorage.setItem(${JSON.stringify(GOOGLE_KEY)}, ${JSON.stringify(JSON.stringify(value))}), true`)
  const whereAmI = `document.querySelector('.results-intro') ? 'results' : document.querySelector('#query') ? 'search' : (document.querySelector('h1')?.textContent ?? '')`
  async function returnAfterFailedGoogle(value) {
    await go(MOCK)
    await setGoogleSaved(value)
    await go(MOCK + '?google=failed')
    await waitFor(`document.querySelector('h1')?.textContent === '로그인'`)
    await mockLogin()
    await waitFor(`!!document.querySelector('.results-intro') || !!document.querySelector('#query')`)
    await sleep(300)
    return ev(whereAmI)
  }
  const savedBase = (extra) => ({ screen: 'results', isbn13: null, query: '모험', answers: [], preferences: null, savedAt: Date.now(), ...extra })
  ok(
    '[L3][구글 복귀] 결과에서 간 저장 값(문장 "모험") → 돌아오면 결과 화면, 문장 그대로 다시 추천',
    (await returnAfterFailedGoogle(savedBase({}))) === 'results' && (await waitFor(`document.querySelectorAll('.card').length === 3`)) && (await texts('.results-query strong'))[0] === '모험',
  )
  ok(
    '[L3][구글 복귀] 상세에서 간 저장 값(추가 질문 답 포함) → 상세가 아니라 결과 화면, 답 요약 그대로',
    // L6 허락분(11/29): 저장된 답의 선택지를 ID 로 (위로와 공감 → warm_comforting, 화면 요약은 표시 글자)
    // L8 허락분(11/30): 스토리 버튼 ID SB07, 요약 "스토리 – 따뜻하고 편안한 분위기"
    (await returnAfterFailedGoogle(savedBase({ screen: 'detail', query: FUNNY, answers: [{ question_id: 'mood', choices: ['SB07'], text: null, skipped: false }] }))) === 'results' &&
      (await waitFor(`document.querySelector('.results-answers')?.textContent === '추가로 고른 취향: 스토리 – 따뜻하고 편안한 분위기'`)),
  )
  // L5 허락분(11/26): 저장 값 { regions: ['한국문학'] } → { genres: ['SF', '로맨스'] } (묶음 일부만 저장한 뜻은 그대로, 순위 순서도 확인)
  // L6 허락분(11/29): 설문 결과는 문장이 없음 → 저장 값 query '취향 선택: SF, 로맨스' → null
  // L8 허락분(11/30): 버튼 ID ['GB03', 'GB01'] → "고른 취향: 판타지·SF, 로맨스" (순위 순)
  ok(
    '[L3][구글 복귀] 설문 결과 저장 값(묶음 일부만) → 결과 화면 "고른 취향: 판타지·SF, 로맨스"',
    (await returnAfterFailedGoogle(savedBase({ query: null, preferences: { genres: ['GB03', 'GB01'] } }))) === 'results' &&
      (await waitFor(`document.querySelector('.results-preferences')?.textContent === '고른 취향: 판타지·SF, 로맨스'`)),
  )
  // L6 새 점검: 장르 없이 분위기만 고른 설문 결과도 돌아오면 결과 화면 (예전에는 버리던 값) — L8 허락분: 스토리 버튼 ID
  ok(
    '[L6][구글 복귀] 장르 없이 스토리 ID 만 저장한 설문 결과 → 결과 화면 "고른 취향: 스토리 · 따뜻하고 편안한 분위기"',
    (await returnAfterFailedGoogle(savedBase({ query: null, preferences: { moods: ['SB07'] } }))) === 'results' &&
      (await waitFor(`document.querySelector('.results-preferences')?.textContent === '고른 취향: 스토리 · 따뜻하고 편안한 분위기'`)),
  )
  // L6-2 3단계 새 점검 (결정기록 L6-2 ④): 문장 + 취향을 저장한 결과에서 돌아오면, "다시 검색"했을 때 검색 상자 문장 · 태그도 그대로
  const backFromGoogle = await returnAfterFailedGoogle(savedBase({ query: '모험', preferences: { genres: ['GB03', 'GB01'], moods: ['SB07'] } }))
  await waitFor(`document.querySelectorAll('.card').length > 0`)
  await clickText('.link-button', '다시 검색')
  ok(
    '[L6-2][구글 복귀] 문장 + 취향 저장 값 → 결과 화면 → "다시 검색" → 검색 상자에 문장 "모험" + 태그 "1순위 · 판타지·SF" · "2순위 · 로맨스" · "스토리 · 따뜻하고 편안한 분위기"',
    backFromGoogle === 'results' && (await waitFor(`document.querySelector('#query')?.value === '모험'`)) &&
      JSON.stringify(await homeTags()) === JSON.stringify(['1순위 · 판타지·SF', '2순위 · 로맨스', '스토리 · 따뜻하고 편안한 분위기']) && (await prefsButton()) === '취향 수정 (3)',
    JSON.stringify([backFromGoogle, await homeTags()]),
  )
  const badSaved = [
    ['빈 문장', savedBase({ query: '' })],
    ['공백만', savedBase({ query: '   ' })],
    ['501자', savedBase({ query: '가'.repeat(501) })],
    ['문장 없음(L2 키 3개)', { screen: 'results', isbn13: null, savedAt: Date.now() }],
    ['모르는 질문 id', savedBase({ answers: [{ question_id: 'genre', choices: [], text: null, skipped: true }] })],
    ['답 3개', savedBase({ answers: ['mood', 'theme', 'mood'].map((q) => ({ question_id: q, choices: [], text: null, skipped: true })) })],
    // L6 허락분(11/29): 옛 '가족'(이야기 선택지) → 새 이야기 ID 'family' 를 분위기 답에 (다른 질문의 선택지라는 뜻 그대로)
    // L8 허락분(11/30): 소재 버튼 MB02 를 스토리 질문(mood) 답에
    ['선택지 밖 답', savedBase({ answers: [{ question_id: 'mood', choices: ['MB02'], text: null, skipped: false }] })],
    ['목록 밖 설문 값', savedBase({ preferences: { genres: ['판타지'] } })], // L5 허락분(11/26): regions 중국문학 → 옛 이야기 유형 이름
    // L6 허락분(11/29): 문장('모험')이 있으면 설문을 안 골라도 맞는 값이 됨 → 문장도 없는 경우로 (아무것도 없는 요청이라는 뜻 그대로)
    ['아무것도 안 고른 설문 (문장도 없음)', savedBase({ query: null, preferences: {} })],
    ['10분 지남', savedBase({ savedAt: Date.now() - 11 * 60 * 1000 })],
    // L5 새로: 옛 모양 · 장르 규칙 (L8 허락분: 장르 값만 버튼 ID)
    ['옛 모양 (regions)', savedBase({ preferences: { regions: ['한국문학'], forms: [], story_types: [], moods: [], topics: [] } })],
    ['옛 모양 (story_types)', savedBase({ preferences: { genres: ['GB01'], story_types: ['성장'] } })],
    ['장르 4개', savedBase({ preferences: { genres: ['GB01', 'GB03', 'GB04', 'GB02'] } })],
    // L6 허락분(11/29): '장르 없이 분위기만'은 이제 맞는 값(위 [L6] 점검) → 옛 분위기 글자로 (이유가 바뀐 통과를 바로잡음, 결정기록 L6 ⑯)
    ['옛 분위기 글자 (L3~L5)', savedBase({ preferences: { moods: ['위로와 공감'] } })],
    ['장르 중복', savedBase({ preferences: { genres: ['GB03', 'GB03'] } })],
    // L6 새로: 분위기 · 주제 개수 · 문장 규칙 (L8 허락분: 스토리 · 소재 버튼 ID 4개)
    ['스토리 4개', savedBase({ preferences: { moods: ['SB01', 'SB02', 'SB03', 'SB04'] } })],
    ['소재 4개', savedBase({ preferences: { topics: ['MB01', 'MB02', 'MB03', 'MB04'] } })],
    ['문장도 설문도 없음', savedBase({ query: null, preferences: null })],
    // L8 새로: L6~L7 에 저장된 옛 값 (14장르 이름 · 분위기 · 주제 ID) — 버리고 검색 화면 (작업지시서 5단계 "L6과 같음")
    ['옛 장르 이름 (L5~L7)', savedBase({ query: null, preferences: { genres: ['SF', '로맨스'] } })],
    ['옛 분위기 · 주제 ID (L6~L7)', savedBase({ query: null, preferences: { moods: ['warm_comforting'], topics: ['family'] } })],
    ['옛 추가 질문 답 ID (L6~L7)', savedBase({ answers: [{ question_id: 'mood', choices: ['warm_comforting'], text: null, skipped: false }] })],
  ]
  const badResults = []
  for (const [label, value] of badSaved) badResults.push([label, await returnAfterFailedGoogle(value)])
  ok(
    '[L3][구글 복귀] 저장 값이 규칙에 안 맞으면 통째로 버리고 검색 화면 (21가지, L5 옛 모양 · 장르 5가지, L6 분위기 · 주제 개수 · 문장 3가지, L8 옛 값 3가지 추가)', // L5 · L6 · L8 허락분: 이름의 개수만 바꿈
    badResults.every(([, where]) => where === 'search'),
    JSON.stringify(badResults.filter(([, where]) => where !== 'search')),
  )
  // L3.2 새 점검: 추가 질문 화면이 없어진 뒤에도 옛 저장 값이 화면을 깨뜨리지 않음 → 검색 화면 (알림 없음 · 추가 질문 화면 없음)
  const l32Clean = `!document.querySelector('.app-notice') && !document.querySelector('.clarify')`
  const l32ClarifyName = await returnAfterFailedGoogle(savedBase({ screen: 'clarify' }))
  ok(
    '[L3.2][구글 복귀] 옛 저장 값 화면 이름 "clarify"(문장 "모험" 포함) → 버리고 검색 화면, 알림 · 추가 질문 화면 없음',
    l32ClarifyName === 'search' && (await ev(l32Clean)),
    String(l32ClarifyName),
  )
  // 예전 코드가 추가 질문 화면에서 구글로 갈 때 실제로 저장하던 모양 = { screen: 'search', 검색 내용 없음 }
  const l32OldClarifySave = await returnAfterFailedGoogle({ screen: 'search', isbn13: null, query: null, answers: null, preferences: null, savedAt: Date.now() })
  ok(
    '[L3.2][구글 복귀] 추가 질문 화면 시절 저장 값 { screen: "search" } → 검색 화면, 알림 · 추가 질문 화면 없음',
    l32OldClarifySave === 'search' && (await ev(l32Clean)),
    String(l32OldClarifySave),
  )

  // ----- 실제 백엔드 (프록시): DB에 쓰지 않는 확인만 -----
  await go(REAL)
  await clickText('.site-header button', '로그인')
  await waitFor(`!!document.querySelector('#login-id')`)
  await setInput('#login-id', 'nobody' + String(Date.now()).slice(-6))
  await setInput('#login-password', 'wrong-pass')
  await ev(`document.querySelector('.auth-submit').click(), true`)
  ok('[real] 없는 아이디 → 서버 401 → "아이디 또는 비밀번호가 틀렸어요"', await waitFor(`document.querySelector('.auth-error')?.textContent === '아이디 또는 비밀번호가 틀렸어요'`))
  ok('[real] 로그인 안 함: document.cookie 에 세션 값 없음', !(await ev(`document.cookie.includes('readable_session')`)))
  // D4 허락분(12/04, 표 A9): 로그인 화면에 머리말이 없어짐 → 머리말 "책 찾기" 대신 화면 안 로고 버튼(처음 화면으로) (검색 화면으로 가는 뜻 그대로)
  await ev(`document.querySelector('.auth-home-link').click(), true`)
  await waitFor(`!!document.querySelector('#query')`)
  await search('모험') // L3.2 허락분(12/04, 표 A1): 추가 질문 없이 바로 결과
  await waitFor(`document.querySelectorAll('.card').length === 3`)
  await ev(`document.querySelectorAll('.card-save')[0].click(), true`)
  ok('[real] 로그인 전 ♡ → 로그인 필요 안내 (검색 결과는 그대로)', await waitFor(`!!document.querySelector('.login-required') && document.querySelectorAll('.card').length === 3`))

  // ----- L7 (real, 새로 추가): 이 점검에서 새로 가입한 계정만 쓰고 끝에 탈퇴로 지운다 -----
  //   sample01 등 기존 시험 계정은 건드리지 않는다 (작업지시서 2장). 중간에 멈춰도 맨 끝 정리 단계가 그 계정을 지운다
  const l7Id = 'l7' + Date.now().toString(36) // 예: l7m3x9k2ab (영어 소문자 · 숫자, 4~20자)
  const l7Pw = ['l7-first-pass', 'l7-second-pass']
  const serverMe = `fetch('/api/auth/me').then(r => r.json()).then(d => d.user)`
  await go(REAL)
  await clickText('.site-header button', '회원가입')
  await waitFor(`document.querySelector('h1')?.textContent === '회원가입'`)
  await setInput('#signup-login-id', l7Id)
  await setInput('#signup-nickname', 'L7 점검')
  await setInput('#signup-password', l7Pw[0])
  await setInput('#signup-confirm', l7Pw[0])
  await ev(`document.querySelector('.checkbox-line input').click(), true`)
  await ev(`document.querySelector('.auth-submit').click(), true`)
  await waitFor(userButtonIs('L7 점검'))
  await clickText('.site-header button', 'L7 점검님')
  await waitFor(`!!document.querySelector('.myinfo-nickname-form')`)
  await setInput('#myinfo-nickname-input', 'L7 바뀐 이름')
  await submitIn('.myinfo-nickname-form')
  const nicknameShown = await waitFor(`${userButtonIs('L7 바뀐 이름')} && document.querySelector('.myinfo-done')?.textContent === '닉네임을 바꿨어요'`)
  ok('[L7][real] 닉네임 변경 → 서버 200, 헤더 "L7 바뀐 이름님", 서버의 내 정보도 바뀜', nicknameShown && (await ev(`${serverMe}.then(u => u?.nickname === 'L7 바뀐 이름')`)))
  await setPasswords('wrong-pass-1', l7Pw[1], l7Pw[1])
  await submitIn('.myinfo-password-form')
  ok(
    '[L7][real] 현재 비밀번호 틀림 → 서버 400 → "현재 비밀번호가 틀렸어요", 로그아웃되지 않음 (401 이 아님)',
    (await waitFor(`document.querySelector('.myinfo-password-form .auth-error')?.textContent === '현재 비밀번호가 틀렸어요'`)) &&
      (await ev(`${serverMe}.then(u => u?.login_id === ${JSON.stringify(l7Id)})`)) && (await ev(userButtonIs('L7 바뀐 이름'))),
  )
  await setInput('#myinfo-current-password', l7Pw[0])
  await submitIn('.myinfo-password-form')
  ok(
    '[L7][real] 비밀번호 변경 성공 → 안내 + 이 기기는 새 세션으로 로그인 유지, 세션 쿠키는 화면 JavaScript 로 읽을 수 없음(HttpOnly)',
    (await waitFor(`document.querySelector('.myinfo-password-form .myinfo-done')?.textContent === '비밀번호를 바꿨어요. 다른 기기에서는 모두 로그아웃됐어요.'`)) &&
      (await ev(`${serverMe}.then(u => u?.login_id === ${JSON.stringify(l7Id)})`)) && !(await ev(`document.cookie.includes('readable_session')`)),
  )
  // ----- L7.1 (real, 새로 추가): 확인 창 → 화면이 보낸 탈퇴 요청 수를 옆에서 세기만 함 (위 · 아래 기존 점검은 그대로) -----
  const withdrawPosts = []
  const countWithdraw = (m) => {
    if (m.method === 'Network.requestWillBeSent' && m.params.request.method === 'POST' && m.params.request.url.endsWith('/api/auth/withdraw')) withdrawPosts.push(m.params.request.url)
  }
  eventHandlers.push(countWithdraw)
  await setInput('#myinfo-withdraw-input', l7Pw[1])
  let l71Opened = 0
  for (const how of ['취소', 'Esc', '×']) {
    await submitIn('.myinfo-withdraw-form')
    if (await waitFor(withdrawDialogOpen)) l71Opened++
    if (how === '취소') await ev(`document.querySelector('.withdraw-confirm-cancel')?.click(), true`)
    if (how === 'Esc') await press('Escape')
    if (how === '×') await ev(`document.querySelector('.withdraw-confirm-close')?.click(), true`)
    await waitFor(`!document.querySelector('dialog.withdraw-confirm')`)
  }
  await sleep(500)
  ok(
    '[L7.1][real] 확인 창을 [취소] · Esc · × 로 닫으면 탈퇴 요청 0번 · 입력값 그대로 · 서버의 계정 그대로',
    l71Opened === 3 && withdrawPosts.length === 0 &&
      (await ev(`document.querySelector('#myinfo-withdraw-input').value === ${JSON.stringify(l7Pw[1])}`)) &&
      (await ev(`${serverMe}.then(u => u?.login_id === ${JSON.stringify(l7Id)})`)),
    `창 ${l71Opened}번 열림, 요청 ${withdrawPosts.length}번`,
  )
  // 같은 순간 두 번 누르기: 틀린 비밀번호로 (서버 400 → 계정은 남음. 실패 1번 더해도 잠금 5번에 못 미침)
  await setInput('#myinfo-withdraw-input', 'wrong-pass-3')
  await submitIn('.myinfo-withdraw-form')
  await waitFor(withdrawDialogOpen)
  await ev(`(() => { const b = document.querySelector('.withdraw-confirm-ok'); b?.click(); b?.click(); return true })()`)
  const l71WrongShown = await waitFor(`document.querySelector('.myinfo-withdraw-form .auth-error[role=alert]')?.textContent === '현재 비밀번호가 틀렸어요' && !document.querySelector('dialog.withdraw-confirm')`)
  await sleep(500)
  ok(
    '[L7.1][real] [탈퇴하기]를 같은 순간 두 번 눌러도 탈퇴 요청 1번 (틀린 비밀번호 → 서버 400 → 창 닫히고 "현재 비밀번호가 틀렸어요", 계정 그대로)',
    l71WrongShown && withdrawPosts.length === 1 && (await ev(`${serverMe}.then(u => u?.login_id === ${JSON.stringify(l7Id)})`)),
    `요청 ${withdrawPosts.length}번`,
  )
  withdrawPosts.length = 0
  await setInput('#myinfo-withdraw-input', l7Pw[1])
  await submitIn('.myinfo-withdraw-form')
  await confirmWithdraw() // L7.1 허락분(12/03, 표 #4)
  const withdrawnShown = (await waitFor(`!!document.querySelector('#query') && document.querySelector('.app-notice[role=status]')?.textContent === '탈퇴했어요. 그동안 읽어볼래를 이용해 주셔서 고마워요.'`)) && (await waitFor(headerIs(LOGGED_OUT)))
  ok(
    '[L7][real] 탈퇴 → 홈 + "탈퇴했어요…" + 로그인 전 헤더, 서버의 내 정보는 null, 그 아이디 · 새 비밀번호로 로그인하면 401',
    withdrawnShown && (await ev(`${serverMe}.then(u => u === null)`)) &&
      (await ev(`fetch('/api/auth/login', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ login_id: ${JSON.stringify(l7Id)}, password: ${JSON.stringify(l7Pw[1])} }) }).then(r => r.status === 401)`)),
  )
  ok('[L7.1][real] 확인 창의 [탈퇴하기]를 한 번 누르면 탈퇴 요청 1번', withdrawPosts.length === 1, `요청 ${withdrawPosts.length}번`)
  eventHandlers.splice(eventHandlers.indexOf(countWithdraw), 1)
  // 정리: 위 점검이 중간에 멈췄어도 이 점검의 계정만 지운다 (이미 탈퇴했으면 401 로 아무 일도 없음). 그다음 로그아웃
  await ev(`(async () => {
    for (const password of ${JSON.stringify(l7Pw)}) {
      await fetch('/api/auth/withdraw', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ password }) })
    }
    await fetch('/api/auth/logout', { method: 'POST' })
    return true
  })()`)

  // ----- 구글 로그인 L2 (real): 버튼은 서버의 사용 여부와 같아야 한다. 누르지는 않음 (구글로 이동하므로) -----
  const googleEnabled = await ev(`fetch('/api/auth/google/enabled').then(r => r.json()).then(d => d.enabled === true)`)
  const googleHref = `document.querySelector('a.google-button')?.getAttribute('href') ?? null`
  await go(REAL)
  await clickText('.site-header button', '로그인')
  await waitFor(`!!document.querySelector('#login-id')`)
  await waitFor(googleEnabled ? `!!document.querySelector('a.google-button')` : 'false', 3000)
  let googleOnLogin
  if (googleEnabled) {
    const before = await ev(googleHref)
    await ev(`document.querySelector('.checkbox-line input').click(), true`)
    const after = await ev(googleHref)
    googleOnLogin = before === '/api/auth/google/start?remember=0' && after === '/api/auth/google/start?remember=1'
  } else {
    googleOnLogin = await ev(noGoogleButton)
  }
  ok(`[real][구글] 로그인 화면: 구글 버튼은 사용 여부(${googleEnabled})와 같음, 있으면 start 주소 링크 + 로그인 상태 유지 반영`, googleOnLogin)
  await clickText('.auth-switch button', '회원가입')
  await waitFor(`document.querySelector('h1')?.textContent === '회원가입'`)
  await waitFor(googleEnabled ? `!!document.querySelector('a.google-button')` : 'false', 3000)
  ok(
    `[real][구글] 회원가입 화면: 구글 버튼은 사용 여부(${googleEnabled})와 같음, 있으면 remember=0`,
    googleEnabled ? (await ev(googleHref)) === '/api/auth/google/start?remember=0' : await ev(noGoogleButton),
  )
  await go(REAL + '?google=failed')
  ok(
    '[real][구글] ?google=failed → 로그인 화면 + 실패 안내, 주소 정리',
    (await waitFor(`document.querySelector('h1')?.textContent === '로그인' && document.querySelector('.app-notice[role=alert]')?.textContent === ${JSON.stringify(GOOGLE_FAILED)}`)) &&
      (await ev(`location.search === ''`)),
  )
  await shot('30_login_google_real_1280')

  // ----- L3 7단계에서 새로 추가: 구글 로그인 "성공"으로 돌아온 뒤 (real) -----
  //   진짜 구글에 가지 않고, 브라우저가 받는 /api/auth/me · /api/bookshelf 응답만 바꿔치기한다 (DB에 쓰지 않음)
  //   위에서 쓴 /api/recommend 가로채기 함수가 남아 있으면 같은 요청을 먼저 처리하므로 목록을 비우고 시작
  eventHandlers.length = 0
  const fakeShelf = []
  const fulfillJson = (requestId, status, data) =>
    send('Fetch.fulfillRequest', {
      requestId,
      responseCode: status,
      responseHeaders: [{ name: 'Content-Type', value: 'application/json' }],
      body: Buffer.from(JSON.stringify(data), 'utf8').toString('base64'),
    })
  eventHandlers.push(async (m) => {
    if (m.method !== 'Fetch.requestPaused') return
    const { requestId, request } = m.params
    const path = new URL(request.url).pathname
    if (path === '/api/auth/me') return fulfillJson(requestId, 200, { user: { login_id: null, nickname: '구글 독자' } })
    if (path === '/api/bookshelf' && request.method === 'GET') return fulfillJson(requestId, 200, { books: fakeShelf })
    if (path === '/api/bookshelf' && request.method === 'POST') {
      const { isbn13 } = JSON.parse(request.postData ?? '{}')
      const book = { isbn13, title: '[샘플] 바다로 간 고양이', authors: '샘플 작가1', publisher: '샘플출판사', added_at: new Date().toISOString() }
      if (!fakeShelf.some((b) => b.isbn13 === isbn13)) fakeShelf.unshift(book)
      return fulfillJson(requestId, 201, book)
    }
    return send('Fetch.continueRequest', { requestId })
  })
  await send('Fetch.enable', { patterns: [{ urlPattern: '*/api/auth/me', requestStage: 'Request' }, { urlPattern: '*/api/bookshelf*', requestStage: 'Request' }] })
  await go(REAL)
  await setGoogleSaved({ screen: 'results', isbn13: '9790000000001', query: '모험', answers: [], preferences: null, savedAt: Date.now() })
  await go(REAL + '?google=ok')
  ok(
    // D1 허락분(12/02, 표 #5): 안내 · ♡ 글자의 "내 책장" → "내 서재"
    '[L3][real][구글 복귀] 결과에서 ♡ → 구글 성공 → 결과 화면으로 다시 추천("모험") + 그 책을 담고 "구글로 로그인했어요. 그 책을 내 서재에 담았어요."',
    (await waitFor(`document.querySelectorAll('.card').length === 3 && document.querySelector('.app-notice[role=status]')?.textContent === '구글로 로그인했어요. 그 책을 내 서재에 담았어요.'`)) &&
      (await ev(`(document.querySelector('.results-query strong')?.textContent === '모험') && [...document.querySelectorAll('.card-save')].filter(b => b.textContent === '♥ 내 서재에 담김').length === 1
        && [...document.querySelectorAll('.site-header button')].some(b => b.textContent === '구글 독자님') && location.search === '' && sessionStorage.getItem(${JSON.stringify(GOOGLE_KEY)}) === null`)),
    String(await ev(`document.querySelector('.app-notice')?.textContent ?? '(안내 없음)'`)),
  )
  await shot('20_google_return_results_1280')
  await clickText('.site-header button', '구글 독자님')
  ok('[L3][real] 구글 회원의 내 정보: 닉네임 "구글 독자" · 로그인 방식 "구글 로그인"', await waitFor(`document.querySelector('.myinfo-nickname')?.textContent === '구글 독자' && document.querySelector('.myinfo-method')?.textContent === '구글 로그인'`))
  // L7 새로: 구글 회원(가짜 /me 응답)의 수정 · 탈퇴 칸. 버튼은 누르지 않음 (진짜 서버 세션이 없는 가짜 로그인이라서)
  ok(
    '[L7][real] 구글 회원의 내 정보: 닉네임 변경 있음 · 비밀번호 변경 칸 없음 · 탈퇴 확인은 글자 칸 + "탈퇴" 입력 안내 + 구글 연결도 지워진다는 경고',
    await ev(`!!document.querySelector('.myinfo-nickname-form') && !document.querySelector('.myinfo-password-form') && !document.querySelector('input[type=password]')
      && document.querySelector('#myinfo-withdraw-input')?.type === 'text' && document.querySelector('label[for=myinfo-withdraw-input]')?.textContent === '확인을 위해 "탈퇴"를 입력해 주세요'
      && document.querySelector('.myinfo-warning')?.textContent.includes('구글 계정 연결도 함께 지워져요')`),
  )
  const googleWithdrawOff = await ev(`document.querySelector('button.myinfo-withdraw').disabled`)
  await setInput('#myinfo-withdraw-input', '탈 퇴')
  const googleTypoOff = await ev(`document.querySelector('button.myinfo-withdraw').disabled`)
  await setInput('#myinfo-withdraw-input', ' 탈퇴 ')
  ok(
    '[L7][real] 구글 회원 탈퇴 버튼: 입력 전 · "탈 퇴"는 막힘, "탈퇴"(앞뒤 공백은 무시)를 입력하면 켜짐',
    googleWithdrawOff === true && googleTypoOff === true && (await ev(`document.querySelector('button.myinfo-withdraw').disabled === false`)),
  )
  // L7.1 새로: 구글 회원도 [회원 탈퇴] → 확인 창 (구글 연결 문장까지). [탈퇴하기]는 누르지 않고 [취소] (가짜 로그인이라서)
  const googleWithdrawPosts = []
  const countGoogleWithdraw = (m) => {
    if (m.method === 'Network.requestWillBeSent' && m.params.request.url.endsWith('/api/auth/withdraw')) googleWithdrawPosts.push(m.params.request.url)
  }
  eventHandlers.push(countGoogleWithdraw)
  await submitIn('.myinfo-withdraw-form')
  const googleDialogOk = (await waitFor(withdrawDialogOpen)) &&
    (await ev(`document.querySelector('#withdraw-confirm-desc')?.textContent === '탈퇴하면 계정과 내 서재, 추천 반응, 저장한 취향이 모두 지워지고 되돌릴 수 없어요. 구글 계정 연결도 함께 지워져요.'`))
  await ev(`document.querySelector('.withdraw-confirm-cancel')?.click(), true`)
  await waitFor(`!document.querySelector('dialog.withdraw-confirm')`)
  await sleep(300)
  eventHandlers.splice(eventHandlers.indexOf(countGoogleWithdraw), 1)
  ok(
    '[L7.1][real] 구글 회원: [회원 탈퇴] → 확인 창 본문에 "구글 계정 연결도 함께 지워져요" · [취소] → 요청 0번 · 입력값 그대로',
    googleDialogOk && googleWithdrawPosts.length === 0 && (await ev(`document.querySelector('#myinfo-withdraw-input').value === ' 탈퇴 '`)),
    `요청 ${googleWithdrawPosts.length}번`,
  )
  // L5 허락분(11/26): 저장 값을 새 3묶음으로, [샘플] 1권(한국문학 거르기) → 3권(거르지 않음)
  // L6 허락분(11/29): 설문 결과는 문장이 없음 → query '취향 선택: 로맨스' → null
  await setGoogleSaved({ screen: 'results', isbn13: null, query: null, answers: [], preferences: { genres: ['GB01'], moods: [], topics: [] }, savedAt: Date.now() }) // L8 허락분: 로맨스 → GB01 (화면 글자는 그대로 "로맨스")
  await go(REAL + '?google=ok')
  ok(
    '[L3][real][구글 복귀] 설문 결과에서 구글 성공 (담을 책 없음) → 결과 "고른 취향: 로맨스" 3권 + "구글로 로그인했어요."',
    await waitFor(`document.querySelectorAll('.card').length === 3 && document.querySelector('.results-preferences')?.textContent === '고른 취향: 로맨스' && document.querySelector('.app-notice[role=status]')?.textContent === '구글로 로그인했어요.'`),
  )
  await send('Fetch.disable')
  eventHandlers.length = 0

  // ----- 구글 버튼이 "보이는" 경우 (real, enabled 응답만 true 로 바꿔치기 — 백엔드 설정은 그대로) -----
  //   버튼을 누르면 서버 start 로 이동한다. 서버에 구글 설정이 없으면 start 는 404 라서 구글에는 가지 않음.
  //   설정이 있으면 진짜 구글로 가 버리므로 이 점검은 건너뛴다 (위의 점검이 진짜 버튼을 확인함)
  if (!googleEnabled) {
    eventHandlers.length = 0 // 위에서 쓴 /api/recommend 가로채기 함수는 빼고 이것만
    await send('Fetch.enable', { patterns: [{ urlPattern: '*/api/auth/google/enabled', requestStage: 'Request' }] })
    eventHandlers.push(async (m) => {
      if (m.method !== 'Fetch.requestPaused') return
      await send('Fetch.fulfillRequest', {
        requestId: m.params.requestId,
        responseCode: 200,
        responseHeaders: [{ name: 'Content-Type', value: 'application/json' }],
        body: Buffer.from(JSON.stringify({ enabled: true }), 'utf8').toString('base64'),
      })
    })
    await go(REAL)
    await search('모험') // L3.2 허락분(12/04, 표 A1): 추가 질문 없이 바로 결과
    await waitFor(`document.querySelectorAll('.card').length === 3`)
    await ev(`document.querySelectorAll('.card-save')[0].click(), true`)
    await waitFor(`!!document.querySelector('.login-required')`)
    await clickText('.login-required button', '로그인')
    await waitFor(`!!document.querySelector('a.google-button')`)
    ok(
      '[real][구글] 사용 여부 true → 로그인 버튼 아래 "또는" 줄 + "구글로 계속하기" 링크 + 안내 문장, G 마크는 낭독기에서 숨김',
      await ev(`(() => {
        const a = document.querySelector('a.google-button')
        const submit = document.querySelector('.auth-submit')
        return !!a && a.textContent.trim() === '구글로 계속하기'
          && a.getAttribute('href') === '/api/auth/google/start?remember=0'
          && !!document.querySelector('.auth-divider') && document.querySelector('.auth-divider').textContent.trim() === '또는'
          && document.querySelector('.google-notice')?.textContent === '구글 계정의 고유 번호와 이름만 받아요. 이메일은 저장하지 않아요.'
          && a.querySelector('svg')?.getAttribute('aria-hidden') === 'true'
          && (submit.compareDocumentPosition(a) & Node.DOCUMENT_POSITION_FOLLOWING) !== 0
      })()`),
    )
    await shot('31_login_google_button_1280')
    await viewport(375)
    await noHScroll('[구글] 구글 버튼이 있는 로그인 화면', 375)
    await viewport(1280)
    // 누르면: 떠나기 직전에 sessionStorage 에 {화면 이름, 책 번호, 시각 + (L3) 결과 화면의 검색 내용}만 저장하고 start 주소로 이동
    const cookieBefore = await ev(`document.cookie`)
    await ev(`document.querySelector('a.google-button').click(), true`)
    await waitFor(`location.pathname === '/api/auth/google/start'`)
    const savedReturn = await ev(`sessionStorage.getItem(${JSON.stringify(GOOGLE_KEY)})`)
    let savedOk = false
    try {
      const v = JSON.parse(savedReturn)
      // L3 1단계 허락(11/25): 키 3개 → 6개 (작업지시서 3-7: 결과 화면으로 돌아오려고 query · answers · preferences 추가)
      savedOk = JSON.stringify(Object.keys(v).sort()) === JSON.stringify(['answers', 'isbn13', 'preferences', 'query', 'savedAt', 'screen'])
        && v.screen === 'results' && /^[0-9]{13}$/.test(v.isbn13) && Math.abs(Date.now() - v.savedAt) < 60_000
        && v.query === '모험' && JSON.stringify(v.answers) === '[]' && v.preferences === null
        // 쿠키·토큰·아이디는 저장하지 않음 (L2부터의 뜻 그대로: 위 키 6개 말고는 없음 + 쿠키 값·토큰 글자가 들어 있지 않음)
        && !/token|cookie|session|password|login_id/i.test(savedReturn) && (!cookieBefore || !savedReturn.includes(cookieBefore))
    } catch {
      /* savedOk = false */
    }
    ok('[real][구글] 누르면 start 주소로 이동, sessionStorage 에는 화면 이름·책 번호·시각 + 결과 화면의 검색 내용만 저장 (쿠키·토큰 없음)', savedOk, String(savedReturn)) // L3 1단계 허락(11/25)
    await send('Fetch.disable')
    eventHandlers.length = 0
  }

  // =====================================================================
  // L11.5 2단계: 나만의 도서관 목록 개선 (real + 응답 바꿔치기, 새로 추가. 위의 기존 점검은 표 A1~A6 줄만 바뀜)
  //   - /api/auth/me · /api/bookshelf · /api/feedback 은 브라우저 안에서 가짜 응답 → 진짜 계정 · DB 에 쓰지 않음
  //   - 서재 12권(6권 이상): /api/availability 는 가짜 응답을 일부러 늦게 돌려줘서
  //     "목록이 먼저 보임 · 5권씩 나눠 차례로(동시에 2개 이상 없음) · 한 번만 · 화면을 떠나면 멈춤"을 확인
  //   - 첫 책만 진짜 [샘플] 책 번호 (상세 화면이 진짜 서버에서 열리게), 나머지는 점검용 번호
  // =====================================================================
  eventHandlers.length = 0
  await viewport(1280)
  const L115_ISBNS = ['9790000000001', ...Array.from({ length: 11 }, (_, i) => `97911${String(99000000 + i)}`)]
  // L11.5 3단계: 끝에 cover_url (2번째 = 그림 있음, 3번째 = 불러오기 실패, 4번째 = http(화면에서도 막음), 나머지 = null)
  //   표지 그림 요청도 브라우저 안에서 가짜로 돌려줌 → 바깥 사이트에 접속하지 않음
  const L115_COVER_OK = 'https://image.aladin.co.kr/uicheck/cover_ok.png'
  const L115_COVERS = [null, L115_COVER_OK, 'https://image.aladin.co.kr/uicheck/cover_broken.png', 'http://image.aladin.co.kr/uicheck/cover_http.png']
  const l115Shelf = L115_ISBNS.map((isbn13, i) => ({ isbn13, title: `점검 책 ${i + 1}`, authors: `점검 작가${i + 1}`, publisher: '점검출판사', added_at: '2026-12-06T00:00:00Z', cover_url: L115_COVERS[i] ?? null }))
  const PNG_1PX = 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII='
  const L115_FIRST = l115Shelf[0].title
  // 묶음 안 순서대로 돌려줄 가짜 상태 (5권 = 한 묶음)
  const L115_FAKES = [
    { status: 'available', checked_at: '2026-12-02T01:05:00Z', stale: false },
    { status: 'unavailable', checked_at: '2026-12-01T14:59:00Z', stale: true },
    { status: 'check_holding', checked_at: '2026-12-02T01:05:00Z', stale: false },
    { status: 'unknown', checked_at: null, stale: false },
    { status: 'available', checked_at: '2026-12-02T01:05:00Z', stale: false },
  ]
  const L115_TEXTS = ['대출 가능', '대출 불가', '소장 확인 필요', '상태 확인 불가', '대출 가능']
  const l115 = { mode: 'states', delay: 300, sent: [], inflight: 0, maxInflight: 0, deletes: [] }
  const l115Reply = (requestId, code, data) =>
    send('Fetch.fulfillRequest', { requestId, responseCode: code, responseHeaders: [{ name: 'Content-Type', value: 'application/json' }], body: Buffer.from(data === null ? '' : JSON.stringify(data), 'utf8').toString('base64') })
  eventHandlers.push(async (m) => {
    if (m.method !== 'Fetch.requestPaused') return
    const { requestId, request } = m.params
    const url = new URL(request.url)
    const path = url.pathname
    if (url.hostname === 'image.aladin.co.kr') {
      if (request.url === L115_COVER_OK) return send('Fetch.fulfillRequest', { requestId, responseCode: 200, responseHeaders: [{ name: 'Content-Type', value: 'image/png' }], body: PNG_1PX })
      return send('Fetch.fulfillRequest', { requestId, responseCode: 404, responseHeaders: [{ name: 'Content-Type', value: 'text/plain' }], body: Buffer.from('not found').toString('base64') })
    }
    if (path === '/api/auth/me') return l115Reply(requestId, 200, { user: { login_id: 'uicheck02', nickname: '서재점검' } })
    if (path === '/api/bookshelf' && request.method === 'GET') return l115Reply(requestId, 200, { books: l115Shelf })
    if (path.startsWith('/api/bookshelf/') && request.method === 'DELETE') {
      const isbn13 = decodeURIComponent(path.slice('/api/bookshelf/'.length))
      l115.deletes.push(isbn13)
      const at = l115Shelf.findIndex((b) => b.isbn13 === isbn13)
      if (at >= 0) l115Shelf.splice(at, 1)
      return l115Reply(requestId, 204, null)
    }
    if (path.startsWith('/api/feedback/')) return l115Reply(requestId, 200, { isbn13: decodeURIComponent(path.slice('/api/feedback/'.length)), reaction: null, displayed_rank: null })
    if (path === '/api/availability') {
      const isbns = (url.searchParams.get('isbn13') ?? '').split(',')
      l115.sent.push(isbns)
      l115.inflight++ // 지금 답을 기다리는 대출 조회 수 (차례로 부르면 늘 1 이하)
      l115.maxInflight = Math.max(l115.maxInflight, l115.inflight)
      await sleep(l115.delay)
      l115.inflight--
      if (l115.mode === 'fail') {
        return send('Fetch.fulfillRequest', { requestId, responseCode: 500, responseHeaders: [{ name: 'Content-Type', value: 'text/plain' }], body: Buffer.from('Internal Server Error').toString('base64') })
      }
      return l115Reply(requestId, 200, { items: isbns.map((isbn13, i) => ({ isbn13, ...L115_FAKES[i % L115_FAKES.length] })) })
    }
    return send('Fetch.continueRequest', { requestId })
  })
  await send('Fetch.enable', {
    patterns: ['*/api/auth/me', '*/api/bookshelf*', '*/api/feedback/*', '*/api/availability*', '*image.aladin.co.kr/*'].map((urlPattern) => ({ urlPattern, requestStage: 'Request' })),
  })
  const shelfBadges = () => texts('.shelf-row .shelf-loan')
  const badgesSettled = `(() => { const t = [...document.querySelectorAll('.shelf-row .shelf-loan')].map(e => e.textContent); return t.length > 0 && t.every(x => x !== '대출 상태 확인 중…') })()`
  /** 탭으로 나만의 도서관 열기 (다른 화면에서 오면 서재가 새로 열림) */
  const openShelfTab = async (rows) => {
    await clickText('.site-header button', '나만의 도서관')
    return waitFor(`document.querySelectorAll('.shelf-row').length === ${rows}`)
  }

  await go(REAL)
  await waitFor(userButtonIs('서재점검'))
  l115.delay = 600
  const l115Rows = await openShelfTab(12)
  const l115First = await shelfBadges()
  ok(
    '[L11.5][real] 서재 12권: 목록이 대출 조회보다 먼저 보임 (처음 배지는 모두 "대출 상태 확인 중…")',
    l115Rows && l115First.length === 12 && l115First.every((t) => t === '대출 상태 확인 중…'),
    JSON.stringify(l115First.slice(0, 3)),
  )
  const l115Settled = await waitFor(badgesSettled, 9000)
  ok(
    '[L11.5][real] 대출 조회는 5권씩 나눠 차례로: 5 · 5 · 2권 3번, 서재 순서 그대로, 동시에 2개 이상 보내지 않음',
    l115Settled && JSON.stringify(l115.sent.map((b) => b.length)) === '[5,5,2]' && JSON.stringify(l115.sent.flat()) === JSON.stringify(L115_ISBNS) && l115.maxInflight === 1,
    JSON.stringify({ sizes: l115.sent.map((b) => b.length), maxInflight: l115.maxInflight }),
  )
  const l115Badges = await shelfBadges()
  const l115Expected = L115_ISBNS.map((_, i) => L115_TEXTS[i % 5])
  ok(
    '[L11.5][real] 배지 글자: "대출 가능" · "대출 불가"는 짧게(조회 기준 · 시각 없음), 소장 확인 필요 · 상태 확인 불가는 결과 카드와 같은 문구',
    JSON.stringify(l115Badges) === JSON.stringify(l115Expected) && !(await ev(`document.querySelector('.shelf-list').innerText.includes('조회 기준')`)),
    JSON.stringify(l115Badges.slice(0, 5)),
  )
  ok(
    '[L11.5][real] 배지 모양: 결과 카드와 같은 알약(.card-loan) · "대출 가능"만 초록 바탕, 대출 불가 · 그 밖은 회색 바탕',
    await ev(`(() => { const b = [...document.querySelectorAll('.shelf-row .shelf-loan')].slice(0, 4); const bg = (e) => getComputedStyle(e).backgroundColor
      return b.every(e => e.classList.contains('card-loan') && getComputedStyle(e).borderRadius === '999px')
        && JSON.stringify(b.map(e => e.dataset.status)) === '["available","unavailable","check_holding","unknown"]'
        && bg(b[0]) !== bg(b[1]) && bg(b[1]) === bg(b[2]) && bg(b[2]) === bg(b[3]) })()`),
  )
  await shot('L11.5_shelf_1280')

  // --- 버튼 이름 · 모양 ---
  const l115Ax = (await axButtons(L115_FIRST + ' ')).map((b) => b.name)
  ok(
    `[L11.5][real] 버튼 이름: "${L115_FIRST} 상세 보기"(표지 그림 · 저자 글자가 이름에 끼지 않음) · "${L115_FIRST} 내 서재에서 빼기"(×)`,
    l115Ax.includes(`${L115_FIRST} 상세 보기`) && l115Ax.includes(`${L115_FIRST} 내 서재에서 빼기`) && !(await ev(`!!document.querySelector('.shelf-row .shelf-buttons')`)),
    JSON.stringify(l115Ax),
  )
  ok(
    '[L11.5][real] 카드 모양: 버튼은 <button> 2개(상세 · ×) · × 는 36px 이상 · 카드 오른쪽 위 · 글자 칸과 겹치지 않음 · 기본 표지는 낭독기에서 숨김',
    await ev(`(() => { const row = document.querySelector('.shelf-row'); const r = (s) => row.querySelector(s).getBoundingClientRect(); const x = r('.shelf-remove'), box = row.getBoundingClientRect(), body = r('.shelf-body'), cover = r('.shelf-cover')
      const apart = (a, b) => a.right <= b.left || b.right <= a.left || a.bottom <= b.top || b.bottom <= a.top
      return row.querySelectorAll('button').length === 2 && row.querySelector('.shelf-open').tagName === 'BUTTON' && row.querySelector('.shelf-remove').tagName === 'BUTTON'
        && x.width >= 32 && x.height >= 32 && x.right <= box.right && box.right - x.right < 20 && x.top - box.top < 20
        && apart(x, body) && apart(cover, body) && cover.left < body.left
        && row.querySelector('.shelf-cover').getAttribute('aria-hidden') === 'true' })()`),
  )

  // --- L11.5 3단계: 표지 그림 (BookCover 그대로: lazy · no-referrer · 실패/http → 기본 표지, 그림은 alt="") ---
  const l115CoverLoaded = await waitFor(`(() => { const img = document.querySelectorAll('.shelf-row')[1]?.querySelector('img.cover-image'); return !!img && img.complete && img.naturalWidth > 0 })()`)
  const l115CoverAx = (await axButtons('점검 책 2 ')).map((b) => b.name)
  ok(
    '[L11.5][real] 표지: cover_url 이 있으면 그림(alt="" · lazy · no-referrer, 상자 크기 그대로), 버튼 이름은 "점검 책 2 상세 보기" 그대로',
    l115CoverLoaded &&
      (await ev(`(() => { const row = document.querySelectorAll('.shelf-row')[1]; const img = row.querySelector('img.cover-image'); const box = row.querySelector('.shelf-cover').getBoundingClientRect()
        return img.getAttribute('src') === ${JSON.stringify(L115_COVER_OK)} && img.getAttribute('alt') === '' && img.getAttribute('loading') === 'lazy' && img.getAttribute('referrerpolicy') === 'no-referrer'
          && row.querySelector('.shelf-cover').classList.contains('cover-has-image') && Math.round(box.width) === 56 && Math.round(box.height) === 80 })()`)) &&
      l115CoverAx.includes('점검 책 2 상세 보기'),
    JSON.stringify(l115CoverAx),
  )
  ok(
    '[L11.5][real] 표지: 불러오기 실패 · http 주소 · null → 기본 표지 (그림 없음, 낭독기에서 숨김)',
    await waitFor(`[0, 2, 3].every(i => { const row = document.querySelectorAll('.shelf-row')[i]; const c = row?.querySelector('.shelf-cover'); return !!c && !c.querySelector('img') && c.getAttribute('aria-hidden') === 'true' })`),
  )

  // --- 표지/제목 버튼 → 상세 (지금 [상세 보기]와 같은 이동) ---
  await clickShelfButton('상세 보기')
  ok(
    '[L11.5][real] 카드(표지 · 제목) 버튼 → 그 책 상세 + "← 내 서재로 돌아가기"',
    (await waitFor(`!!document.querySelector('.detail-title')`, 10000)) && (await texts('.page-top .link-button'))[0] === '← 내 서재로 돌아가기' && ((await texts('.detail-meta'))[0] ?? '').includes('9790000000001'),
  )
  await clickText('.link-button', '내 서재로 돌아가기')
  await waitFor(`document.querySelectorAll('.shelf-row').length === 12`)
  await waitFor(badgesSettled, 9000)

  // --- × → 같은 확인 줄 · 취소 → × 로 초점 · 빼기 → 1권 줄고, 대출 조회는 다시 안 부름 ---
  await clickShelfButton('내 서재에서 빼기')
  const l115Confirm = await waitFor(`document.querySelector('.shelf-confirm')?.textContent.includes('내 서재에서 뺄까요?') && document.activeElement?.textContent === '취소' && !document.querySelector('#shelf-remove-9790000000001')`)
  await clickText('.shelf-confirm button', '취소')
  ok(
    '[L11.5][real] × → 지금과 같은 확인 줄("내 서재에서 뺄까요?" · 초점은 취소) → 취소하면 줄은 그대로, 초점은 그 책의 × 로',
    l115Confirm && (await waitFor(`!document.querySelector('.shelf-confirm') && document.activeElement?.id === 'shelf-remove-9790000000001' && document.querySelectorAll('.shelf-row').length === 12`)),
  )
  const l115SentBefore = l115.sent.length
  await clickShelfButton('내 서재에서 빼기')
  await waitFor(`!!document.querySelector('.shelf-confirm')`)
  await ev(`document.querySelector('.shelf-confirm-yes').click(), true`)
  const l115Removed = await waitFor(`document.querySelectorAll('.shelf-row').length === 11`)
  await sleep(1000)
  ok(
    '[L11.5][real] 빼기 확인 → DELETE 1번 · 11권 · 남은 배지 그대로 · 대출 조회는 다시 부르지 않음',
    l115Removed && JSON.stringify(l115.deletes) === '["9790000000001"]' && l115.sent.length === l115SentBefore && JSON.stringify(await shelfBadges()) === JSON.stringify(l115Expected.slice(1)),
    JSON.stringify({ deletes: l115.deletes, 조회: l115.sent.length - l115SentBefore }),
  )

  // --- 375px: 겹침 · 가로 스크롤 없음 ---
  await viewport(375)
  await noHScroll('[L11.5] 나만의 도서관 카드 (표지 · 글자 · ×)', 375)
  ok(
    '[L11.5] 375px: 모든 카드에서 표지 · 글자 · × 가 카드 안에 있고 서로 겹치지 않음',
    await ev(`[...document.querySelectorAll('.shelf-row')].every(row => { const r = (s) => row.querySelector(s).getBoundingClientRect(); const box = row.getBoundingClientRect(), x = r('.shelf-remove'), body = r('.shelf-body'), cover = r('.shelf-cover')
      const apart = (a, b) => a.right <= b.left || b.right <= a.left || a.bottom <= b.top || b.bottom <= a.top
      const inside = (a) => a.left >= box.left && a.right <= box.right + 0.5
      return inside(x) && inside(body) && inside(cover) && apart(x, body) && apart(cover, body) && apart(x, cover) && x.width >= 32 })`),
  )
  await shot('L11.5_shelf_375')
  await viewport(1280)

  // --- 대출 조회 실패(500) → 목록 · 빼기는 정상, 배지는 "상태 확인 불가" ---
  l115.mode = 'fail'
  l115.delay = 100
  await clickText('.site-header button', '책 찾기')
  await waitFor(`!!document.querySelector('#query')`)
  await openShelfTab(11)
  const l115FailSettled = await waitFor(badgesSettled, 9000)
  await clickShelfButton('내 서재에서 빼기')
  const l115FailConfirm = await waitFor(`!!document.querySelector('.shelf-confirm')`)
  ok(
    '[L11.5][real] 대출 조회 500 → 오류 화면 없이 목록 11권, 배지는 모두 "상태 확인 불가"("대출 불가" 없음), × → 확인 줄은 그대로',
    l115FailSettled && l115FailConfirm && !(await ev(`!!document.querySelector('.status-error')`)) &&
      (await shelfBadges()).every((t) => t === '상태 확인 불가') && !(await ev(`document.querySelector('.shelf-list').innerText.includes('대출 불가')`)),
    JSON.stringify((await shelfBadges()).slice(0, 3)),
  )
  await clickText('.shelf-confirm button', '취소')

  // --- 화면을 떠나면 남은 묶음은 보내지 않음 ---
  l115.mode = 'states'
  l115.delay = 1500
  await clickText('.site-header button', '책 찾기')
  await waitFor(`!!document.querySelector('#query')`)
  const l115LeaveBase = l115.sent.length
  await openShelfTab(11)
  for (let i = 0; i < 20 && l115.sent.length === l115LeaveBase; i++) await sleep(100)
  await clickText('.site-header button', '책 찾기')
  await sleep(2500)
  ok(
    '[L11.5][real] 첫 묶음을 기다리는 중에 다른 화면으로 가면 다음 묶음은 보내지 않음 (11권이라도 조회 1번)',
    l115.sent.length - l115LeaveBase === 1,
    `조회 ${l115.sent.length - l115LeaveBase}번`,
  )
  await send('Fetch.disable')
  eventHandlers.length = 0

  // =====================================================================
  // L12 (12/06, docs/뒤로가기_L12_작업지시.md): 브라우저 뒤로가기 · 앞으로가기 = 앱 안의 이전 화면
  //   history.back() · history.forward() = 사용자가 브라우저의 ← → 를 누른 것과 같은 일
  //   기존 점검은 그대로 두고 새 점검만 추가 (지운 점검 · 바꾼 점검 없음)
  // =====================================================================
  /** 지금 어떤 화면인지 (결과는 로딩 중에도 'results') */
  const L12_WHERE = `(document.querySelector('.results-intro') ? 'results' : document.querySelector('#query') ? 'search' : document.querySelector('.detail-title') ? 'detail' : (document.querySelector('main h1')?.textContent ?? ''))`
  /** 뒤로(back) · 앞으로(forward) 누르고 기대한 화면이 될 때까지 */
  async function l12Nav(dir, expect, timeout = 8000) {
    await ev(`history.${dir}(), true`)
    return waitFor(`${L12_WHERE} === ${JSON.stringify(expect)}`, timeout)
  }
  /** history.state 모양: 번호 하나만 { readableKey: 숫자 } */
  const l12StateNow = () => ev(`JSON.stringify(history.state)`)
  const l12StateOk = (s) => /^\{"readableKey":\d+\}$/.test(s ?? '')
  const l12Cards = (n) => `document.querySelectorAll('.card').length === ${n}`
  const l12NoDialog = `!document.querySelector('dialog[open]') && !document.body.classList.contains('modal-open')`
  const l12LoggedIn = `[...document.querySelectorAll('.site-header button')].some(b => b.textContent.trim() === '로그아웃')`
  // 추천 요청(POST /api/recommend) 세기 · 화면 안 오류(예외) 모으기
  const l12Posts = []
  const l12Errors = []
  const l12Watch = (m) => {
    if (m.method === 'Network.requestWillBeSent' && m.params.request.method === 'POST' && m.params.request.url.endsWith('/api/recommend')) l12Posts.push(m.params.request.url)
    if (m.method === 'Runtime.exceptionThrown') l12Errors.push(m.params.exceptionDetails?.exception?.description ?? m.params.exceptionDetails?.text ?? '예외')
  }
  eventHandlers.push(l12Watch)
  /**
   * 페이지를 열고 화면 제목을 "진짜 마우스"로 한 번 누름 (CDP Input = 사람이 누른 것과 같은 사용자 활성화)
   *   크롬은 사용자가 한 번도 누르지 않은 페이지가 기록을 추가하면 그 칸을 "뒤로가기 때 건너뛸 칸"으로 표시한다
   *   (광고 페이지가 뒤로가기를 막는 것을 막는 브라우저 보호 기능). 이 점검의 다른 클릭은 el.click() 이라 사람 클릭으로 치지 않음
   *   → 실제 사용자는 화면을 눌러 이동하므로, 점검도 처음에 한 번 진짜로 눌러 둔다 (화면 제목은 눌러도 아무 일 없음)
   */
  async function l12Go(url) {
    await go(url)
    await waitFor(`!!document.querySelector('main h1')`)
    const p = await ev(`(() => { const r = document.querySelector('main h1').getBoundingClientRect(); return { x: r.left + 5, y: r.top + r.height / 2 } })()`)
    for (const type of ['mousePressed', 'mouseReleased']) await send('Input.dispatchMouseEvent', { type, x: p.x, y: p.y, button: 'left', clickCount: 1 })
    await sleep(100)
  }
  await viewport(1280)

  // --- 1. (real) 검색 → 결과 → 상세 → 뒤로 = 결과(요청 0번) → 뒤로 = 검색 → 앞으로 = 결과 ---
  await l12Go(REAL)
  const l12States = [await l12StateNow()]
  await search('모험')
  await waitFor(l12Cards(3))
  const l12Titles = await ev(cardTitlesNow)
  const l12PostsAfterSearch = l12Posts.length
  l12States.push(await l12StateNow())
  await ev(`document.querySelectorAll('.card')[0].click(), true`)
  await waitFor(`!!document.querySelector('.detail-title')`, 10000)
  l12States.push(await l12StateNow())
  const l12BackResults = (await l12Nav('back', 'results')) && (await waitFor(l12Cards(3)))
  await sleep(800) // 늦게라도 추천 요청이 나가는지 조금 기다림
  ok(
    '[L12][real] 검색 → 결과 → 상세 → 브라우저 뒤로 = 결과: 같은 책 같은 순서, 추천 요청 0번 추가 (로딩 없이 메모리에서)',
    l12BackResults && (await ev(cardTitlesNow)) === l12Titles && l12Posts.length === l12PostsAfterSearch,
    JSON.stringify({ 추가요청: l12Posts.length - l12PostsAfterSearch }),
  )
  const l12BackSearch = await l12Nav('back', 'search')
  ok(
    '[L12][real] 한 번 더 뒤로 = 검색 화면, 입력칸 문장 "모험" 그대로',
    l12BackSearch && (await waitFor(`document.querySelector('#query')?.value === '모험'`)),
    JSON.stringify(await ev(`({ where: ${L12_WHERE}, query: document.querySelector('#query')?.value ?? null, state: history.state, href: location.href })`)),
  )
  const l12Forward = (await l12Nav('forward', 'results')) && (await waitFor(l12Cards(3)))
  await sleep(800)
  ok(
    '[L12][real] 앞으로 = 결과: 같은 책 같은 순서, 추천 요청 0번 추가',
    l12Forward && (await ev(cardTitlesNow)) === l12Titles && l12Posts.length === l12PostsAfterSearch,
    JSON.stringify({ 추가요청: l12Posts.length - l12PostsAfterSearch }),
  )
  l12States.push(await l12StateNow())
  ok(
    '[L12] history.state 에는 번호 하나만 { readableKey: 숫자 } — 검색 문장 · ISBN · 화면 이름 없음 (검색 · 결과 · 상세 · 다시 결과)',
    // 모양 검사(숫자 번호 하나만)가 ISBN · 문장이 끼는 것을 모두 막는다 (번호 숫자 안에 979 가 우연히 있을 수 있어 글자 찾기는 문장만)
    l12States.every(l12StateOk) && !l12States.some((s) => (s ?? '').includes('모험')),
    JSON.stringify(l12States),
  )
  ok('[L12] 주소는 바뀌지 않음 (검색 · 결과 · 상세를 오가도 처음 주소 그대로)', (await ev(`location.href`)) === REAL, await ev(`location.href`))

  // --- 2. (real) 검색 → 나만의 도서관 → 뒤로 = 검색 / 결과 → 나만의 도서관 → 뒤로 = 결과 ---
  await l12Go(REAL)
  await clickText('.site-tab', '나만의 도서관')
  const l12Shelf1 = await waitFor(`document.querySelector('main h1')?.textContent === '내 서재'`)
  ok('[L12][real] 검색 → 나만의 도서관 → 뒤로 = 검색', l12Shelf1 && (await l12Nav('back', 'search')))
  await search('모험')
  await waitFor(l12Cards(3))
  const l12Posts2 = l12Posts.length
  await clickText('.site-tab', '나만의 도서관')
  const l12Shelf2 = await waitFor(`document.querySelector('main h1')?.textContent === '내 서재'`)
  const l12Back2 = (await l12Nav('back', 'results')) && (await waitFor(l12Cards(3)))
  await sleep(800)
  ok(
    '[L12][real] 결과 → 나만의 도서관 → 뒤로 = 결과 (같은 책, 추천 요청 0번 추가)',
    l12Shelf2 && l12Back2 && (await ev(cardTitlesNow)) === l12Titles && l12Posts.length === l12Posts2,
    JSON.stringify({ 추가요청: l12Posts.length - l12Posts2 }),
  )

  // --- 2-1. (mock) "같은 취향으로 다른 책 보기" 2번째 회차 → 상세 → 뒤로 = 그 회차 · 남은 횟수 그대로 ---
  await l12Go(MOCK + '?mock_more=few')
  await search('모험')
  await waitFor(l12Cards(5))
  await pressMore()
  const l12Round2 = await roundView()
  await ev(`document.querySelectorAll('.card')[0].click(), true`)
  await waitFor(`!!document.querySelector('.detail-title')`, 10000)
  await l12Nav('back', 'results')
  await waitFor(l12Cards(5))
  const l12Round2Back = await roundView()
  ok(
    '[L12][mock] 2번째 회차 → 상세 → 뒤로 = 같은 2번째 회차 5권 · "2번째 추천" · "(남은 2번)" 그대로',
    l12Round2.round === '2번째 추천' && JSON.stringify(l12Round2Back.titles) === JSON.stringify(l12Round2.titles) && l12Round2Back.round === l12Round2.round && l12Round2Back.button === l12Round2.button,
    JSON.stringify({ 전: l12Round2.button, 뒤: l12Round2Back.button }),
  )

  // --- 3. (mock) 로그인 성공 → 뒤로가기로 로그인 폼이 다시 나오지 않음 ---
  await l12Go(MOCK)
  await search('모험')
  await waitFor(l12Cards(3))
  await mockLogin()
  const l12LoginDone = await waitFor(`${l12LoggedIn} && !!document.querySelector('.results-intro')`)
  const l12AfterLoginBack = await l12Nav('back', 'results')
  await sleep(500)
  ok(
    '[L12][mock] 결과 → 로그인 → 성공(결과로) → 뒤로 = 앞의 결과 (로그인 폼 아님, 로그인 상태 그대로)',
    l12LoginDone && l12AfterLoginBack && !(await ev(`!!document.querySelector('#login-id')`)) && (await ev(l12LoggedIn)),
  )
  // 로그인 ⇄ 회원가입을 오간 뒤 성공: [결과, 로그인, 가입, (로그인→결과)] → 뒤로 = 가입 칸이지만 이미 로그인 → 폼 대신 돌아갈 화면
  await l12Go(MOCK)
  await search('모험')
  await waitFor(l12Cards(3))
  await clickText('.site-header button', '로그인')
  await waitFor(`!!document.querySelector('#login-id')`)
  await clickText('.auth-switch button', '회원가입')
  await waitFor(`document.querySelector('h1')?.textContent === '회원가입'`)
  await clickText('.auth-switch button', '로그인')
  await waitFor(`!!document.querySelector('#login-id')`)
  await setInput('#login-id', 'sample01')
  await setInput('#login-password', 'sample1234')
  await ev(`document.querySelector('.auth-submit').click(), true`)
  const l12SwitchDone = await waitFor(`${l12LoggedIn} && !!document.querySelector('.results-intro')`)
  await ev(`history.back(), true`)
  await sleep(1000)
  const l12SwitchWhere = await ev(L12_WHERE)
  ok(
    '[L12][mock] 로그인 ⇄ 회원가입을 오간 뒤 로그인 성공 → 뒤로 눌러도 로그인 · 회원가입 폼이 나오지 않음 (검색 또는 결과)',
    l12SwitchDone && ['search', 'results'].includes(l12SwitchWhere) && !(await ev(`!!document.querySelector('#login-id, #signup-login-id, .auth-card')`)) && (await ev(l12LoggedIn)),
    l12SwitchWhere,
  )

  // --- 4. (mock) 로그아웃 뒤 뒤로가기 → 로그인 상태 화면이 보이지 않음 ---
  //   로그인 → 결과 → 나만의 도서관 → 로그아웃(화면 이동 없음) → 뒤로 = 결과 메모리가 지워져 검색 화면 → 앞으로 = 서재(로그인 안내)
  await l12Go(MOCK)
  await mockLogin()
  await waitFor(l12LoggedIn)
  await search('모험')
  await waitFor(l12Cards(3))
  await clickText('.site-tab', '나만의 도서관')
  await waitFor(`document.querySelector('main h1')?.textContent === '내 서재' && !document.querySelector('.login-required')`)
  await clickText('.site-header button', '로그아웃')
  const l12LoggedOut = await waitFor(`!(${l12LoggedIn}) && !!document.querySelector('.login-required')`)
  const l12LogoutBack = await l12Nav('back', 'search')
  ok('[L12][mock] 로그아웃 뒤 뒤로 → 로그인 때 본 결과가 아니라 검색 화면 (메모리 표를 비움)', l12LoggedOut && l12LogoutBack && !(await ev(`!!document.querySelector('.card')`)))
  const l12LogoutFwd = await l12Nav('forward', '내 서재')
  ok(
    '[L12][mock] 로그아웃 뒤 앞으로 = 나만의 도서관: 책 목록이 아니라 로그인 안내, 머리말도 로그아웃 상태',
    l12LogoutFwd && (await waitFor(`!!document.querySelector('.login-required') && !document.querySelector('.shelf-row') && !(${l12LoggedIn})`)),
  )

  // --- 5. 열린 창이 있을 때 뒤로 → 창을 닫고 화면 이동 ---
  await l12Go(MOCK)
  await search('모험')
  await waitFor(l12Cards(3))
  await clickText('.site-tab', '책 찾기')
  await waitFor(`!!document.querySelector('#query')`)
  const l12ModalOpened = await openPrefs()
  const l12ModalBack = await l12Nav('back', 'results')
  ok('[L12][mock] 취향 모달이 열린 채 뒤로 → 모달 닫히고 결과 화면, 화면 위에 창 없음', l12ModalOpened && l12ModalBack && (await waitFor(l12NoDialog)))
  await ev(`document.querySelector('.recent-fab').click(), true`)
  const l12RecentOpened = await waitFor(`!!document.querySelector('dialog.recent-modal[open]')`)
  const l12RecentBack = await l12Nav('back', 'search')
  ok(
    '[L12][mock] 최근 본 책 창이 열린 채 뒤로 → 창 닫히고 검색 화면, 화면 위에 창 없음, 둥근 버튼은 그대로',
    l12RecentOpened && l12RecentBack && (await waitFor(l12NoDialog)) && (await ev(`!!document.querySelector('.recent-fab')`)),
    JSON.stringify({ l12RecentOpened, l12RecentBack, now: await ev(`({ where: ${L12_WHERE}, dialogs: document.querySelectorAll('dialog[open]').length, modalOpen: document.body.classList.contains('modal-open'), fab: !!document.querySelector('.recent-fab') })`) }),
  )

  // --- 6. (mock) 검색 중(로딩) 뒤로 → 검색 화면, 늦게 온 응답이 화면을 바꾸지 않음 ---
  await l12Go(MOCK + '?mock_delay=2500')
  await setValue('#query', '모험')
  await ev(`document.querySelector('.searchbox button.primary').click(), true`)
  const l12Loading = await waitFor(`!!document.querySelector('.results-intro') && !document.querySelector('.card')`)
  const l12LoadingBack = await l12Nav('back', 'search')
  await sleep(3500) // 늦은 응답(2.5초)이 도착할 때까지
  ok(
    '[L12][mock] 검색 로딩 중 뒤로 → 검색 화면, 늦게 온 추천 응답이 화면을 결과로 바꾸지 않음',
    l12Loading && l12LoadingBack && (await ev(`${L12_WHERE} === 'search' && !document.querySelector('.card')`)),
  )
  const l12LoadingFwd = await l12Nav('forward', 'search', 3000)
  await sleep(500)
  ok('[L12][mock] 그 뒤 앞으로 → 결과를 다 받지 못한 칸이라 검색 화면 (다시 검색하지 않음)', l12LoadingFwd && (await ev(`!document.querySelector('.results-intro')`)))

  // --- 7. 이상한 state · 없는 번호 → 검색 화면, 오류 없음 ---
  //   브라우저가 보내는 popstate 를 직접 만들어 보냄 (state 에 어떤 값이 와도 앱이 깨지지 않는지)
  await l12Go(REAL)
  const l12Odd = [{}, { readableKey: 12345 }, 'readableKey', null, { readableKey: '1' }, [1], { readableKey: 1.5 }]
  const l12OddResults = []
  const l12ErrorsBefore = l12Errors.length
  for (const value of l12Odd) {
    await clickText('.site-tab', '나만의 도서관')
    await waitFor(`document.querySelector('main h1')?.textContent === '내 서재'`)
    await ev(`window.dispatchEvent(new PopStateEvent('popstate', { state: ${JSON.stringify(value)} })), true`)
    l12OddResults.push((await waitFor(`${L12_WHERE} === 'search'`, 3000)) && l12StateOk(await l12StateNow()))
  }
  ok(
    '[L12] 이상한 state({} · 없는 번호 · 문자열 · null · 숫자 아닌 번호 · 배열 · 소수) → 검색 화면, 그 칸은 새 번호로 바꿔 씀, 화면 오류 없음',
    l12OddResults.every(Boolean) && l12Errors.length === l12ErrorsBefore && !(await ev(`!!document.querySelector('.status-error, [role=alert]')`)),
    JSON.stringify({ l12OddResults, errors: l12Errors.slice(l12ErrorsBefore) }),
  )

  // --- 8. 새로고침 뒤 뒤로가기 → 깨지지 않음 ---
  await l12Go(MOCK)
  await search('모험')
  await waitFor(l12Cards(3))
  await send('Page.reload')
  await sleep(500)
  const l12Reloaded = await waitFor(`${L12_WHERE} === 'search'`)
  const l12ErrorsBefore8 = l12Errors.length
  const l12ReloadBack = await l12Nav('back', 'search')
  await sleep(500)
  ok(
    '[L12][mock] 결과에서 새로고침 → 검색 화면(지금처럼) → 뒤로 → 검색 화면, 오류 없음',
    l12Reloaded && l12ReloadBack && l12Errors.length === l12ErrorsBefore8 && !(await ev(`!!document.querySelector('.status-error')`)),
    JSON.stringify(l12Errors.slice(l12ErrorsBefore8)),
  )

  // --- 9. 구글 복귀 흉내 → 기록이 한 칸 늘지 않음 ---
  //   이 점검 전까지 이동이 많아 기록이 브라우저 최대(50칸)에 닿아 있을 수 있음 → 먼저 기록을 비우고(Page.resetNavigationHistory) 센다
  await go(MOCK)
  const l12Reset = await send('Page.resetNavigationHistory')
  await setGoogleSaved(savedBase({}))
  await go(MOCK + '?google=failed') // 구글에서 돌아온 것처럼 새로 열림 (여기서 한 칸 = 페이지 이동)
  await waitFor(`document.querySelector('h1')?.textContent === '로그인'`)
  const l12LenAtReturn = await ev(`history.length`)
  await setInput('#login-id', 'sample01')
  await setInput('#login-password', 'sample1234')
  await ev(`document.querySelector('.auth-submit').click(), true`)
  const l12GoogleRestored = await waitFor(`${l12LoggedIn} && document.querySelectorAll('.card').length === 3`)
  const l12LenAfter = await ev(`history.length`)
  ok(
    '[L12][mock] 구글 복귀 흉내(저장 값 + ?google=failed) → 처음 화면 · 로그인 성공 뒤 결과 복원까지 기록 칸 수 그대로 (2 = 앞 페이지 + 이 페이지)',
    !l12Reset.error && l12GoogleRestored && l12LenAtReturn === 2 && l12LenAfter === 2 && l12StateOk(await l12StateNow()),
    JSON.stringify({ reset: l12Reset.error?.message ?? 'ok', l12LenAtReturn, l12LenAfter }),
  )

  eventHandlers.splice(eventHandlers.indexOf(l12Watch), 1)
} catch (e) {
  ok('점검 스크립트 실행', false, String(e))
} finally {
  writeFileSync(join(OUT, 'results.json'), JSON.stringify(results, null, 2))
  try {
    ws?.close()
  } catch {
    /* 무시 */
  }
  stop(browser)
  stop(vite)
  await sleep(500)
  try {
    rmSync(profileDir, { recursive: true, force: true })
  } catch {
    /* 브라우저가 늦게 꺼지면 남을 수 있음 (임시 폴더라 괜찮음) */
  }
  const fail = results.filter((r) => !r.pass).length
  console.log(`\n합계: ${results.length}개 중 ${results.length - fail}개 통과, ${fail}개 실패`)
  console.log(`결과 파일: ${join(OUT, 'results.json')} (화면 사진도 같은 폴더)`)
  process.exitCode = fail > 0 ? 1 : 0
}
