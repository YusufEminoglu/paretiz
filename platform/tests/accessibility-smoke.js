const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require('playwright');

const outputDir = path.resolve(__dirname, '..', '.local', 'visual-qa');
const baseUrl = process.env.PARKOPT_SMOKE_URL || 'http://127.0.0.1:8765';

(async () => {
  fs.mkdirSync(outputDir, { recursive: true });
  const browser = await chromium.launch({ headless: true });
  try {
    const page = await browser.newPage({ viewport: { width: 1920, height: 1080 } });
    const pageErrors = [];
    const serverErrors = [];
    page.on('pageerror', error => pageErrors.push(error.message));
    page.on('response', response => {
      if (response.url().startsWith(`${baseUrl}/`) && response.status() >= 500) {
        serverErrors.push(`${response.status()} ${response.url()}`);
      }
    });
    await page.goto(`${baseUrl}/`, { waitUntil: 'networkidle' });
    await page.locator('#btnSpatialToolsHub').click();
    await page.locator('[data-tool="accessibility"]').click();
    assert.equal(await page.locator('#accessibilityDrawer').isVisible(), true);

    const mapBox = await page.locator('#scene').boundingBox();
    assert(mapBox, 'persistent map canvas must be visible');
    assert(mapBox.width > 700 && mapBox.height > 500, 'map must remain the dominant workspace');
    await page.mouse.click(mapBox.x + mapBox.width * 0.50, mapBox.y + mapBox.height * 0.52);
    await page.waitForFunction(
      () => document.querySelector('#accessibilityStatus')?.textContent.startsWith('AĞ ZAMANI İZOKRONU'),
      null,
      { timeout: 45000 }
    );
    assert.match(await page.locator('#accessKpi1').innerText(), /Dijkstra/);
    const serviceAreaMethod = await page.locator('#accessKpi1').innerText();
    await page.locator('#scene').screenshot({ path: path.join(outputDir, 'access-service-area.png') });
    await page.locator('#scene').hover();
    await page.mouse.wheel(0, -1500);
    await page.waitForTimeout(900);

    if (await page.locator('#accessibilityDrawer').isHidden()) {
      await page.locator('#btnSpatialToolsHub').click();
      await page.locator('[data-tool="accessibility"]').click();
    }
    await page.locator('#accessibilityTypeDrawer').selectOption('e2sfca');
    await page.locator('#btnRunAccessDrawer').click();
    await page.waitForFunction(
      () => document.querySelector('#accessibilityStatus')?.textContent.startsWith('DİRİ PARK ARZLI AĞ 2SFCA'),
      null,
      { timeout: 45000 }
    );
    assert.match(await page.locator('#accessKpi1').innerText(), /800 m/);
    await page.locator('#scene').screenshot({ path: path.join(outputDir, 'access-network-2sfca.png') });

    if (await page.locator('#accessibilityDrawer').isHidden()) {
      await page.locator('#btnSpatialToolsHub').click();
      await page.locator('[data-tool="accessibility"]').click();
    }
    await page.locator('#accessibilityTypeDrawer').selectOption('h3');
    await page.locator('#btnRunAccessDrawer').click();
    await page.waitForFunction(
      () => document.querySelector('#accessibilityStatus')?.textContent.startsWith('GERÇEK H3'),
      null,
      { timeout: 45000 }
    );
    assert.equal(await page.locator('#accessKpi1').innerText(), 'H3 r9');
    assert(Number(await page.locator('#accessKpi2').innerText()) > 0);
    await page.locator('#scene').screenshot({ path: path.join(outputDir, 'access-h3.png') });

    assert.deepEqual(pageErrors, [], `Unexpected browser errors: ${pageErrors.join('; ')}`);
    assert.deepEqual(serverErrors, [], `Unexpected server errors: ${serverErrors.join('; ')}`);
    console.log(JSON.stringify({
      status: 'ok',
      serviceArea: serviceAreaMethod,
      h3Cells: await page.locator('#accessKpi2').innerText(),
      screenshots: ['access-service-area.png', 'access-network-2sfca.png', 'access-h3.png']
    }, null, 2));
  } finally {
    await browser.close();
  }
})().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
