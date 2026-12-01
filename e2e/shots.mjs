import { chromium } from '/tmp/pw-e2e/node_modules/playwright/index.mjs'

const browser = await chromium.launch({ headless: true, args: ['--no-sandbox', '--disable-dev-shm-usage'] })
const context = await browser.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 2, isMobile: true, locale: 'zh-CN' })
const page = await context.newPage()

await page.goto('http://127.0.0.1:5173/retest_pickup', { waitUntil: 'networkidle' })
await page.waitForSelector('[data-testid="pickup-card-1"]')
await page.waitForTimeout(1200)
await page.screenshot({ path: '/tmp/pw-e2e/shot-pickup.png', fullPage: true })

await page.goto('http://127.0.0.1:5173/warning', { waitUntil: 'networkidle' })
await page.waitForSelector('[data-testid="alert-card-1"]')
await page.waitForTimeout(800)
await page.screenshot({ path: '/tmp/pw-e2e/shot-warning.png', fullPage: true })

await page.click('[data-testid="view-review-1"]')
await page.waitForSelector('[data-testid="archive-modal"]')
await page.waitForTimeout(500)
await page.screenshot({ path: '/tmp/pw-e2e/shot-archive.png' })

await page.click('[data-testid="archive-close"]')
await page.click('[data-testid="tab-thresholds"]')
await page.waitForSelector('[data-testid="threshold-row-1"]')
await page.waitForTimeout(500)
await page.screenshot({ path: '/tmp/pw-e2e/shot-thresholds.png', fullPage: true })

await page.goto('http://127.0.0.1:5173/water_sample', { waitUntil: 'networkidle' })
await page.waitForSelector('[data-testid="goto-retest-pickup"]')
await page.waitForTimeout(800)
await page.screenshot({ path: '/tmp/pw-e2e/shot-water.png', fullPage: true })

await browser.close()
console.log('shots done')
