/**
 * 样瓶复测领取单端到端场景（Playwright + 真实 Chromium，移动视口）：
 * 1. 水质采样页有「样瓶复测领取单」入口，并可按行原登记编号定位 07；
 * 2. 离线状态下在领取单登记两份 07 复测请求（低读数先、较高读数后），进入本机队列；
 * 3. 恢复联网，两个复采请求按先后顺序抵达服务端；
 * 4. 领取单显示两份候选与到达次序；
 * 5. 到预警页凭领取单办理 07 告警复核：采纳低读数、结论仍待复查、生成正式回执；
 * 6. 08 无复测，复核被阻断，状态不变；
 * 7. 回查采纳读数+正式回执；另一高读数候选保留为待复查材料；
 * 8. 调整阈值后，07 告警仍保留 v1.0 快照与最初低值/复测人。
 *
 * 运行：node /workspace/e2e/retest-flow.mjs
 * 依赖：/tmp/pw-e2e 中安装的 playwright（通过绝对路径导入）。
 */
import { chromium } from '/tmp/pw-e2e/node_modules/playwright/index.mjs'

const BASE = 'http://127.0.0.1:5173'
const API = 'http://127.0.0.1:8000'
const failures = []
function check(cond, msg) {
  if (cond) {
    console.log(`  ✅ ${msg}`)
  } else {
    failures.push(msg)
    console.error(`  ❌ ${msg}`)
  }
}

const browser = await chromium.launch({
  headless: true,
  args: ['--no-sandbox', '--disable-dev-shm-usage', '--disable-gpu'],
})
const context = await browser.newContext({
  viewport: { width: 390, height: 844 },
  deviceScaleFactor: 3,
  isMobile: true,
  hasTouch: true,
  locale: 'zh-CN',
})
const page = await context.newPage()
const pageErrors = []
page.on('pageerror', (err) => pageErrors.push(String(err)))

const retestRequestBodies = []
page.on('request', (req) => {
  if (req.method() === 'POST' && req.url().includes('/retest-requests')) {
    retestRequestBodies.push(JSON.parse(req.postData() || '{}'))
  }
})

try {
  console.log('\n[1] 水质采样页入口与按登记编号定位 07')
  await page.goto(`${BASE}/water_sample`, { waitUntil: 'networkidle' })
  await page.waitForSelector('[data-testid="goto-retest-pickup"]', { timeout: 15000 })
  check(await page.locator('[data-testid="goto-retest-pickup"]').isVisible(), '水质采样页显示「样瓶复测领取单」入口按钮')
  // 07 原始采样行 id=6（WATE-20261128-07）
  await page.click('[data-testid="locate-retest-6"]')
  await page.waitForURL('**/retest_pickup?registration=WATE-20261128-07', { timeout: 10000 })
  await page.waitForSelector('[data-testid="retest-pickup-page"]')
  await page.waitForSelector('[data-testid="trace-modal"]', { timeout: 10000 })
  const traceText = await page.locator('[data-testid="trace-detail"]').innerText()
  check(traceText.includes('WATE-20261128-07'), '定位后自动打开 07 严格追溯档案')
  check(traceText.includes('WATE-20261201-09'), '追溯档案列出同点位不同日期的 09 号样对照')
  check(traceText.includes('待复测'), '初始追溯状态为待复测')
  await page.click('[data-testid="trace-close"]')
  await page.waitForSelector('[data-testid="trace-modal"]', { state: 'detached' })
  check((await page.inputValue('[data-testid="filter-原登记编号"]')) === 'WATE-20261128-07', '筛选框带入原登记编号')
  // 从定位跳入时筛选只保留 07；重置后查看整个河段的全部领取单（07 与 08）
  await page.click('[data-testid="retest-reset"]')
  await page.waitForFunction(() => document.querySelectorAll('[data-testid^="pickup-card-"]').length === 2)

  console.log('\n[2] 初始领取单状态：07/08 均待现场复采')
  await page.waitForSelector('[data-testid="pickup-card-1"]')
  await page.waitForSelector('[data-testid="pickup-card-2"]')
  const status1 = await page.locator(`[data-testid="pickup-status-1"]`).innerText()
  const status2 = await page.locator(`[data-testid="pickup-status-2"]`).innerText()
  check(status1.includes('待现场复采'), `07 领取单初始可用（${status1}）`)
  check(status2.includes('待现场复采'), `08 领取单初始可用（${status2}）`)
  check(await page.locator('[data-testid="candidates-1"] [data-testid="no-candidate"]').isVisible(), '07 初始无候选，显示去现场登记 CTA')
  check(await page.locator('[data-testid="candidates-2"] [data-testid="no-candidate"]').isVisible(), '08 初始无候选')

  console.log('\n[3] 离线登记两份 07 复测请求（低读数先、较高读数后）')
  await context.setOffline(true)
  await page.waitForSelector('[data-testid="retest-offline-indicator"]', { timeout: 10000 })
  check(await page.locator('[data-testid="retest-offline-indicator"]').isVisible(), '页面进入离线模式提示')

  // 第一份：离线监测员的低读数
  await page.click('[data-testid="open-retest-form-1"]')
  await page.waitForSelector('[data-testid="retest-form-modal"]')
  await page.fill('[data-testid="retest-reading"]', '4.35mg/L')
  await page.fill('[data-testid="retest-person"]', '李监测')
  await page.fill('[data-testid="retest-time"]', '2026-11-30T09:20')
  await page.fill('[data-testid="retest-source"]', '离线监测员07现场复采并记录低读数，断网暂存')
  check(await page.isChecked('[data-testid="retest-compliant"]'), '合规勾选默认选中（两份均符合采样要求）')
  await page.click('[data-testid="submit-retest"]')
  await page.waitForSelector('[data-testid="retest-form-modal"]', { state: 'detached' })
  await page.waitForSelector('[data-testid="retest-sync-now"]', { timeout: 5000 })
  const syncBtn1 = await page.locator('[data-testid="retest-sync-now"]').innerText()
  check(syncBtn1.includes('(1)'), `离线队列显示 1 条（${syncBtn1}）`)

  // 第二份：补采同事迟到的较高读数
  await page.click('[data-testid="register-retest-1"]')
  await page.waitForSelector('[data-testid="retest-form-modal"]')
  await page.fill('[data-testid="retest-reading"]', '5.72mg/L')
  await page.fill('[data-testid="retest-person"]', '张巡护')
  await page.fill('[data-testid="retest-time"]', '2026-11-30T16:05')
  await page.fill('[data-testid="retest-source"]', '补采同事07较高读数迟到回传，仍在时限且符合采样要求')
  await page.click('[data-testid="submit-retest"]')
  await page.waitForSelector('[data-testid="retest-form-modal"]', { state: 'detached' })
  await page.waitForFunction(() => {
    const raw = localStorage.getItem('watershed_patrol_offline_queue') || '[]'
    return JSON.parse(raw).filter((e) => e.kind === 'retest').length === 2
  }, null, { timeout: 5000 })
  const queued = await page.evaluate(() => JSON.parse(localStorage.getItem('watershed_patrol_offline_queue') || '[]'))
  check(queued.length === 2 && queued[0].values['复测读数'] === '4.35mg/L' && queued[1].values['复测读数'] === '5.72mg/L',
    '本机队列按填写顺序保存低读数、高读数两条复测请求')

  console.log('\n[4] 恢复联网，两个复采请求先后抵达')
  // 恢复网络；main.ts 的 online 监听会自动按队列顺序逐条同步
  await context.setOffline(false)
  const deadline = Date.now() + 30000
  while (retestRequestBodies.length < 2 && Date.now() < deadline) {
    await page.waitForTimeout(300)
  }
  // 等待两条请求的响应处理完成、队列清空
  await page.waitForFunction(
    () => JSON.parse(localStorage.getItem('watershed_patrol_offline_queue') || '[]').length === 0,
    null, { timeout: 15000 },
  ).catch(() => {})
  await page.waitForTimeout(800)
  check(retestRequestBodies.length === 2, `服务端收到 2 个复测请求（实际 ${retestRequestBodies.length}）`)
  check(retestRequestBodies[0]?.['复测读数'] === '4.35mg/L', '第 1 个抵达的是离线监测员低读数 4.35mg/L')
  check(retestRequestBodies[1]?.['复测读数'] === '5.72mg/L', '第 2 个抵达的是补采同事较高读数 5.72mg/L')
  const qAfter = await page.evaluate(() => JSON.parse(localStorage.getItem('watershed_patrol_offline_queue') || '[]'))
  check(qAfter.length === 0, '同步成功后本机离线队列已清空')

  // 刷新领取单，查看候选与次序
  await page.click('[data-testid="retest-refresh"]')
  await page.waitForSelector('[data-testid="candidate-card-1"]', { timeout: 15000 })
  await page.waitForSelector('[data-testid="candidate-card-2"]')
  const candBlock1 = await page.locator('[data-testid="candidate-card-1"]').innerText()
  const candBlock2 = await page.locator('[data-testid="candidate-card-2"]').innerText()
  check(candBlock1.includes('4.35mg/L') && candBlock1.includes('第 1 个') && candBlock1.includes('李监测'),
    '07 候选 1：低读数 4.35mg/L / 李监测 / 第1个到达')
  check(candBlock2.includes('5.72mg/L') && candBlock2.includes('第 2 个') && candBlock2.includes('张巡护'),
    '07 候选 2：较高读数 5.72mg/L / 张巡护 / 第2个到达')
  const status1b = await page.locator(`[data-testid="pickup-status-1"]`).innerText()
  check(status1b.includes('候选待采纳'), `07 领取单进入回传待采纳（${status1b}）`)
  check(await page.locator('[data-testid="candidate-card-1"] [data-testid="adopt-candidate-1"]').isVisible(), '低读数候选可手动采纳')

  console.log('\n[5] 返回预警页办理 07 告警复核')
  await page.click('nav .nav-item:has-text("预警阈值")')
  await page.waitForURL('**/warning', { timeout: 10000 })
  await page.waitForSelector('[data-testid="warning-center-page"]')
  await page.waitForSelector('[data-testid="alert-card-1"]')
  await page.waitForSelector('[data-testid="alert-card-2"]')
  check((await page.locator('[data-testid="alert-card-1"]').getAttribute('data-status')) === '待复核', '07 告警初始待复核')
  check((await page.locator('[data-testid="alert-card-2"]').getAttribute('data-status')) === '待复核', '08 告警初始待复核')

  await page.click('[data-testid="review-alert-1"]')
  await page.waitForSelector('[data-testid="review-modal"]')
  await page.waitForSelector('[data-testid="review-candidate-radio-1"]', { timeout: 10000 })
  await page.waitForSelector('[data-testid="review-candidate-radio-2"]')
  const reviewDialog = await page.locator('[data-testid="review-dialog"]').innerText()
  check(reviewDialog.includes('4.35mg/L') && reviewDialog.includes('5.72mg/L'), '复核弹窗列出两份有效候选')
  check(reviewDialog.includes('仍待复查'), '按 v1.0 阈值快照，低读数建议仍待复查')
  // 明确选择低读数候选（第一个，默认已选）与「仍待复查」
  await page.check('[data-testid="review-candidate-radio-1"]')
  await page.check('[data-testid="conclusion-pending"]')
  await page.fill('[data-testid="reviewer-name"]', '王河长')
  await page.fill('[data-testid="review-remark"]', '采纳离线监测员现场低读数；高读数候选保留待复查')
  await page.click('[data-testid="submit-review"]')
  await page.waitForSelector('[data-testid="review-modal"]', { state: 'detached', timeout: 15000 })
  await page.waitForTimeout(800)
  const card1 = await page.locator('[data-testid="alert-card-1"]').innerText()
  check((await page.locator('[data-testid="alert-card-1"]').getAttribute('data-status')) === '待复查', '07 告警办理后状态为待复查')
  check(card1.includes('仍待复查'), '07 复核结论显示仍待复查')
  check(card1.includes('4.35mg/L'), '07 档案回查采纳读数 4.35mg/L')
  check(card1.includes('李监测'), '07 档案回查复测人李监测')
  check(card1.includes('RCPT-0001'), '07 档案关联正式回执 RCPT-0001')
  check(card1.includes('4.12mg/L'), '07 卡片仍对照最初低值读数 4.12mg/L')
  check(card1.includes('v1.0') && card1.includes('5.0mg/L'), '07 卡片保留告警时 v1.0 / 下限 5.0mg/L 快照')

  console.log('\n[6] 08 仍然没有复测，复核被阻断且不被连带完成')
  const card2Status = await page.locator('[data-testid="alert-card-2"]').getAttribute('data-status')
  check(card2Status === '待复核', `08 告警仍为待复核（${card2Status}）`)
  await page.click('[data-testid="review-alert-2"]')
  await page.waitForSelector('[data-testid="review-blocked"]', { timeout: 10000 })
  const blocked = await page.locator('[data-testid="review-blocked"]').innerText()
  check(blocked.includes('尚未回传任何复测读数') && blocked.includes('08'), '08 复核弹窗明确阻断并提示仍需现场复采')
  check(await page.locator('[data-testid="submit-review"]').count() === 0, '08 阻断状态下没有提交复核按钮')
  await page.click('[data-testid="review-cancel-x"]')
  await page.waitForSelector('[data-testid="review-modal"]', { state: 'detached' })

  console.log('\n[7] 领取单回查采纳回执与保留候选')
  await page.click('nav .nav-item:has-text("样瓶复测领取单")')
  await page.waitForURL('**/retest_pickup', { timeout: 10000 })
  await page.waitForSelector('[data-testid="pickup-card-1"]')
  await page.waitForSelector('[data-testid="view-receipt-1"]', { timeout: 15000 })
  const p1status = await page.locator(`[data-testid="pickup-status-1"]`).innerText()
  check(p1status.includes('已使用'), `07 领取单显示已使用、手机能看出手上领取单不可再用（${p1status}）`)
  check(await page.locator('[data-testid="candidate-card-1"]').getAttribute('data-status') === '已采纳', '候选1状态已采纳')
  check(await page.locator('[data-testid="candidate-card-2"]').getAttribute('data-status') === '待复查材料', '候选2（较高读数）状态为待复查材料')
  check(await page.locator('[data-testid="retained-material"]').first().isVisible(), '页面显示另一有效候选保留为待复查材料')
  check(await page.locator(`[data-testid="register-retest-1"]`).isDisabled(), '已办结领取单的登记按钮禁用')
  await page.click('[data-testid="view-receipt-1"]')
  await page.waitForSelector('[data-testid="receipt-modal"]')
  const receipt = await page.locator('[data-testid="receipt-detail"]').innerText()
  check(receipt.includes('RCPT-0001') && receipt.includes('4.35mg/L') && receipt.includes('李监测'), '正式回执可回查：编号/采纳读数/复测人')
  await page.click('[data-testid="receipt-close"]')
  await page.waitForSelector('[data-testid="receipt-modal"]', { state: 'detached' })

  // 从领取单跳到预警页档案（?alert=1 自动打开档案）
  await page.click('[data-testid="goto-review-1"]')
  await page.waitForURL('**/warning?alert=1', { timeout: 10000 })
  await page.waitForSelector('[data-testid="archive-modal"]', { timeout: 15000 })
  const archive = await page.locator('[data-testid="archive-body"]').innerText()
  check(archive.includes('4.12mg/L'), '档案含最初低值 4.12mg/L')
  check(archive.includes('4.35mg/L') && archive.includes('李监测'), '档案含采纳读数与复测人')
  check(archive.includes('RCPT-0001'), '档案含关联正式回执')
  check(archive.includes('仍待复查'), '档案含本次结论仍待复查')
  check(archive.includes('5.72mg/L') && archive.includes('待复查材料'), '档案列出另一高读数候选为待复查材料')
  await page.click('[data-testid="archive-close"]')

  console.log('\n[8] 事后调整阈值，历史告警快照仍可查回')
  await page.click('[data-testid="tab-thresholds"]')
  await page.waitForSelector('[data-testid="adjust-threshold-1"]')
  await page.click('[data-testid="adjust-threshold-1"]')
  await page.waitForSelector('[data-testid="adjust-modal"]')
  await page.fill('[data-testid="adjust-下限"]', '4.2mg/L')
  await page.fill('[data-testid="adjust-版本"]', 'v1.1')
  await page.fill('[data-testid="adjust-说明"]', '事后按新要求调整溶解氧下限')
  await page.click('[data-testid="submit-adjust"]')
  await page.waitForSelector('[data-testid="adjust-modal"]', { state: 'detached' })
  await page.waitForTimeout(600)
  const row1 = await page.locator('[data-testid="threshold-row-1"]').innerText()
  check(row1.includes('4.2mg/L') && row1.includes('v1.1') && row1.includes('1 次'), '阈值已调整为 v1.1 / 下限 4.2 并留 1 次历史')
  await page.click('[data-testid="tab-alerts"]')
  await page.waitForSelector('[data-testid="alert-card-1"]')
  await page.click('[data-testid="view-review-1"]')
  await page.waitForSelector('[data-testid="archive-modal"]')
  const archive2 = await page.locator('[data-testid="archive-body"]').innerText()
  check(archive2.includes('v1.1') && archive2.includes('4.2mg/L'), '档案显示当前阈值已为 v1.1 / 4.2')
  check(archive2.includes('v1.0') && archive2.includes('5.0mg/L'), '档案保留告警时 v1.0 / 5.0mg/L 快照')
  await page.click('[data-testid="archive-close"]')
  const snapshotChip = await page.locator('[data-testid="alert-card-1"] [data-testid="alert-threshold-snapshot"]').innerText()
  check(snapshotChip.includes('WARN-0001 v1.0') && snapshotChip.includes('5.0mg/L'), `告警卡片快照未被阈值调整改写（${snapshotChip}）`)

  console.log('\n[9] 服务端最终状态核对')
  const apiGet = async (path) => (await fetch(`${API}${path}`)).json()
  const alert1 = (await apiGet('/api/water_alert/1'))
  const alert2 = (await apiGet('/api/water_alert/2'))
  const pickup2 = (await apiGet('/api/retest_pickup/2'))
  const trace08 = await apiGet('/api/cross/retest/trace?%E5%8E%9F%E7%99%BB%E8%AE%B0%E7%BC%96%E5%8F%B7=WATE-20261128-08&%E6%B2%B3%E6%AE%B5=%E6%B7%A0%E6%B2%B3%E4%B8%AD%E6%AE%B5')
  check(alert1.status === '待复查' && alert1['正式回执编号'] === 'RCPT-0001', '服务端 07 告警=待复查且回执 RCPT-0001')
  check(alert1['阈值版本'] === 'v1.0' && alert1['阈值下限'] === '5.0mg/L', '服务端 07 告警快照仍为 v1.0/5.0')
  check(alert2.status === '待复核' && !alert2['复核结论'], '服务端 08 告警仍待复核、无结论')
  check(pickup2.status === '待现场复采' && pickup2['候选数'] === 0, '服务端 08 领取单仍待现场复采、0 候选')
  check(trace08.retest_status === '待复测' && trace08.candidates.length === 0, '服务端 08 追溯状态=待复测')
  const wf1 = await apiGet('/api/retest_pickup/1/workflow')
  const adopted = wf1.candidates.find((c) => c.status === '已采纳')
  const retained = wf1.candidates.find((c) => c.status === '待复查材料')
  check(adopted && adopted['复测读数'] === '4.35mg/L' && adopted['正式回执编号'] === 'RCPT-0001', '工作流中采纳的是低读数且关联回执')
  check(retained && retained['复测读数'] === '5.72mg/L', '较高读数候选保留为待复查材料')
  check(wf1.receipts.length === 1 && wf1.receipts[0]['回执编号'] === 'RCPT-0001', '仅生成一份正式回执')

  check(pageErrors.length === 0, `浏览器无未捕获页面错误（${pageErrors.length}）${pageErrors[0] ? '：' + pageErrors[0].slice(0, 200) : ''}`)
} catch (error) {
  failures.push(`E2E 脚本异常：${error instanceof Error ? error.stack || error.message : String(error)}`)
  await page.screenshot({ path: '/tmp/pw-e2e/e2e-failure.png', fullPage: true }).catch(() => {})
} finally {
  await browser.close()
}

console.log(`\n════════ E2E 结果：${failures.length === 0 ? '全部通过 ✅' : `${failures.length} 项失败 ❌`} ════════`)
if (failures.length) {
  for (const msg of failures) console.error(' -', msg)
  process.exit(1)
}
