// 화면 자동 점검 (디자인 v2 최종 점검에서 만든 것)
//
// 하는 일: 화면 없는(headless) 브라우저를 띄워, 사람 대신 클릭·입력하며
//          "바뀌면 안 되는 동작"(docs/디자인v2_작업지시.md 2장·5장) 48개를 확인하고 화면 사진을 남긴다.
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
//   - 점수(0.90 · 0.82 · 0.58), "종교" → 결과 없음 같은 기대값은 [샘플] 데이터 기준이다. 실제 데이터를 넣으면 고쳐야 한다.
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
const noHScroll = async (label, w) => {
  const sw = await ev(`document.documentElement.scrollWidth`)
  ok(`${label}: 가로 스크롤 없음 (${w}px)`, sw <= w, `scrollWidth=${sw}`)
}
async function search(query, genre = '') {
  await setValue('#query', query)
  await setValue('#genre', genre)
  await ev(`document.querySelector('.searchbox button.primary').click(), true`)
}
const hasRetry = `[...document.querySelectorAll('.status-error button')].some(b => b.textContent === '다시 시도')`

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
  ok('헤더(로그인 전): 로고 + 책 찾기 · ♡ 내 책장 · 로그인 · 회원가입', JSON.stringify(headerButtons) === JSON.stringify(['▤읽어볼래', '책 찾기', '♡ 내 책장', '로그인', '회원가입']), JSON.stringify(headerButtons))
  ok('푸터 문구', (await texts('.site-footer'))[0] === '© 읽어볼래 · 취향으로 발견하는 도서 추천')
  ok('장르 선택지 11개', (await ev(`document.querySelectorAll('#genre option').length`)) === 11)
  ok('입력칸 최대 500자', (await ev(`document.querySelector('#query').maxLength`)) === 500)
  ok('빈 문장 → 버튼 비활성', await ev(`document.querySelector('.searchbox button.primary').disabled`))
  await setValue('#query', '   ')
  ok('공백만 → 버튼 비활성', await ev(`document.querySelector('.searchbox button.primary').disabled`))
  await clickText('.chip', '잔잔하고')
  ok('예시 칩 → 입력칸에 채워짐 + 커서 이동', await ev(`document.querySelector('#query').value === '잔잔하고 따뜻한 분위기의 이야기' && document.activeElement.id === 'query'`))
  ok('예시 칩은 검색을 시작하지 않음', await ev(`!!document.querySelector('.home-hero')`))
  ok('3단계 안내 03 = 도서관에서 확인하기', (await texts('.home-step strong'))[2] === '도서관에서 확인하기')
  await shot('01_search_1280')

  await search('  모험  ')
  ok('"모험" 검색 → 카드 표시', await waitFor(`document.querySelectorAll('.card').length > 0`))
  const metas = await texts('.card-meta')
  ok('[샘플] 카드 3장, 점수 0.90 · 0.82 · 0.58', metas.length === 3 && metas[0].includes('0.90') && metas[1].includes('0.82') && metas[2].includes('0.58'), JSON.stringify(metas))
  ok('검색 문장 앞뒤 공백 제거되어 표시', (await texts('.results-query strong'))[0] === '모험')
  ok('"자세히 보기"는 버튼이 아님 (카드 안에 버튼 없음)', await ev(`document.querySelectorAll('.card button').length === 0 && !!document.querySelector('.card .card-more')`))
  await shot('02_results_1280')

  const firstReason = (await texts('.card-reason'))[0]
  await ev(`document.querySelector('.card').click(), true`)
  ok('카드 → 상세 화면', await waitFor(`!!document.querySelector('.detail-title')`))
  ok('상세: 추천 이유 상자 = 카드의 이유', (await texts('.detail-reason p'))[0] === firstReason)
  ok('상세: 저자 · 출판사 · ISBN 줄', /ISBN \d{13}/.test((await texts('.detail-meta'))[0] ?? ''))
  const links = await ev(`[...document.querySelectorAll('.holding-list a')].map(a => ({ href: a.href, target: a.target, rel: a.rel }))`)
  ok('상세: 도서관 링크는 https + 새 탭 + noopener noreferrer', links.length > 0 && links.every((l) => l.href.startsWith('https://') && l.target === '_blank' && l.rel === 'noopener noreferrer'), JSON.stringify(links))
  await shot('03_detail_1280')
  await clickText('.link-button', '결과로 돌아가기')
  ok('"← 결과로 돌아가기" → 결과 화면', await waitFor(`document.querySelectorAll('.card').length === 3`))
  await clickText('.link-button', '다시 검색')
  ok('"← 다시 검색" → 검색 화면, 문장 유지', await waitFor(`document.querySelector('#query')?.value === '모험'`))

  await search('모험', '2')
  ok('[샘플] 장르 "종교" → 결과 없음 화면', await waitFor(`!!document.querySelector('.status-empty')`))
  ok('결과 없음 문구', (await texts('.status-empty .status-title'))[0] === '조건에 맞는 숨은 책을 찾지 못했어요')
  await shot('04_empty_1280')
  await clickText('.status-empty button', '장르 상관없이')
  ok('"장르 상관없이 다시 찾기" → 카드 3장', await waitFor(`document.querySelectorAll('.card').length === 3`))
  await clickText('.site-nav-button', '책 찾기')
  ok('헤더 "책 찾기" → 검색 화면, 장르 전체로 남음', await waitFor(`document.querySelector('#query')?.value === '모험' && document.querySelector('#genre').value === ''`))

  // 서버 연결 실패: 백엔드는 끄지 않고 브라우저만 오프라인으로
  const net = (offline) => send('Network.emulateNetworkConditions', { offline, latency: 0, downloadThroughput: -1, uploadThroughput: -1 })
  await net(true)
  await search('모험')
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
  await search('모험')
  await waitFor(`document.querySelectorAll('.card').length === 3`)
  await noHScroll('결과', 375)
  await shot('07_results_375')
  await ev(`document.querySelector('.card').click(), true`)
  await waitFor(`!!document.querySelector('.detail-title')`)
  await noHScroll('상세', 375)
  ok('375px: 상세 표지가 정보 위에', await ev(`document.querySelector('.detail-cover').getBoundingClientRect().bottom <= document.querySelector('.detail-title').getBoundingClientRect().top`))
  await shot('08_detail_375')
  await go(REAL)
  await search('https://example.com/a-very-long-url-without-any-spaces-' + 'x'.repeat(120))
  await waitFor(`!!document.querySelector('.results-query')`)
  await noHScroll('긴 URL 검색 문장', 375)
  await shot('09_long_url_375')

  // ===== 가짜 데이터 (mock) =====
  await viewport(1280)
  for (let i = 0; i < 60 && !(await reachable(MOCK)); i++) await sleep(300)
  await go(MOCK + '?mock_delay=3000')
  ok('mock 모드: 노란 안내 띠가 머리말 위에', await ev(`(() => { const b = document.querySelector('.mode-banner'); return !!b && b.getBoundingClientRect().bottom <= document.querySelector('.site-header').getBoundingClientRect().top + 1 })()`))
  await search('모험')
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

  await go(MOCK + '?mock_fail=validation')
  await search('모험')
  ok('?mock_fail=validation → "입력한 내용을 확인해 주세요"', await waitFor(`document.querySelector('.status-error .status-title')?.textContent === '입력한 내용을 확인해 주세요'`))
  ok('입력 오류에는 "다시 시도" 없음', !(await ev(hasRetry)))
  await shot('12_error_validation_1280')

  await go(MOCK + '?mock_fail=not_found')
  await search('모험')
  await waitFor(`document.querySelectorAll('.card').length > 0`)
  await ev(`document.querySelector('.card').click(), true`)
  const notFound = await waitFor(`document.querySelector('.status-error .status-title')?.textContent === '책 정보를 찾을 수 없어요'`)
  ok('?mock_fail=not_found → "책 정보를 찾을 수 없어요", 다시 시도 없음', notFound && !(await ev(hasRetry)))

  await go(MOCK + '?mock_fail=server')
  await search('모험')
  const serverErr = await waitFor(`document.querySelector('.status-error .status-title')?.textContent === '일시적인 오류가 생겼어요'`)
  ok('?mock_fail=server → "일시적인 오류가 생겼어요" + 다시 시도', serverErr && (await ev(hasRetry)))
  ok('오류 화면에 서버 내부 내용 없음 (Error, Traceback, 500, stack)', await ev(`!/Error|Traceback|500|stack/i.test(document.querySelector('.status-error').textContent)`))

  // ===== 추천 이유가 빈 글자 / 공백뿐일 때 (real, 응답만 바꿔치기 — 백엔드는 그대로) =====
  // 브라우저가 받은 /api/recommend 응답에서 1번 책 reason 을 "", 2번 책을 "   " 로 바꿔 화면에 넘긴다
  await send('Fetch.enable', { patterns: [{ urlPattern: '*/api/recommend', requestStage: 'Response' }] })
  eventHandlers.push(async (m) => {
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
  })
  await go(REAL)
  await search('모험')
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
