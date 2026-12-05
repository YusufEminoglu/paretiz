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
    await page.goto(`${baseUrl}/`, { waitUntil: 'domcontentloaded', timeout: 45000 });
    await page.waitForTimeout(2500);

    const sceneBox = await page.locator('#scene').boundingBox();
    assert(sceneBox, '16:9 map scene should be visible');
    assert(sceneBox.width > 600 && sceneBox.height > 500, 'map scene must remain a large visible workspace');
    assert.equal(await page.locator('#layerDrawer').isHidden(), true, 'layer drawer must not cover the map initially');
    assert.equal(await page.locator('#datamgmtPanel').isHidden(), true, 'inactive modules must remain hidden');

    await page.locator('.workspace-main').evaluate(node => { node.scrollTop = 900; });
    await page.waitForTimeout(250);
    const stickyBox = await page.locator('#scene').boundingBox();
    assert(stickyBox && stickyBox.y <= 86, `map must stay pinned while center workspace scrolls (y=${stickyBox?.y})`);
    await page.locator('.workspace-main').evaluate(node => { node.scrollTop = 0; });
    await page.waitForTimeout(250);

    await page.locator('#btnSpatialToolsHub').click();
    await page.locator('[data-tool="routing3d"]').click();
    const mapBox = await page.locator('#scene').boundingBox();
    assert(mapBox, 'map should remain visible after opening route drawer');
    await page.mouse.click(mapBox.x + mapBox.width * 0.49, mapBox.y + mapBox.height * 0.51);
    await page.mouse.click(mapBox.x + mapBox.width * 0.51, mapBox.y + mapBox.height * 0.48);
    await page.locator('#btnCalculateRoute').evaluate(button => button.click());
    await page.waitForFunction(
      () => {
        const text = document.querySelector('#routeStatus')?.textContent || '';
        return text.startsWith('GERÇEK AĞ ROTASI') || document.querySelector('#routeStatus')?.classList.contains('error');
      },
      null,
      { timeout: 45000 }
    );
    assert.match(await page.locator('#routeStatus').innerText(), /^GERÇEK AĞ ROTASI/);
    assert.match(await page.locator('#resNetworkSource').innerText(), /yollar_ibb/);
    assert.equal(await page.locator('#btnPlaySimulation').isEnabled(), true);
    await page.locator('#scene').screenshot({ path: path.join(outputDir, 'after-real-network-route.png') });

    await page.locator('#btnPlaySimulation').evaluate(button => button.click());
    await page.waitForFunction(
      () => Number((document.querySelector('#simProgress')?.textContent || '').replace('%', '')) >= 8,
      null,
      { timeout: 12000 }
    );
    assert.equal(await page.locator('.route-avatar').count(), 1, 'animated route avatar must be visible');
    await page.locator('#routingDrawer').evaluate(node => { node.scrollTop = node.scrollHeight; });
    const animationProgress = await page.locator('#simProgress').innerText();
    const animationBox = await page.locator('#scene').boundingBox();
    assert(animationBox, 'animation map should remain visible');
    await page.screenshot({ path: path.join(outputDir, 'after-3d-animation.png'), clip: animationBox });

    assert.deepEqual(pageErrors, [], `Unexpected browser errors: ${pageErrors.join('; ')}`);
    assert.deepEqual(serverErrors, [], `Unexpected server errors: ${serverErrors.join('; ')}`);
    console.log(JSON.stringify({
      status: 'ok',
      ratio: sceneBox.width / sceneBox.height,
      routeStatus: await page.locator('#routeStatus').innerText(),
      source: await page.locator('#resNetworkSource').innerText(),
      animationProgress,
      screenshots: [
        path.join(outputDir, 'after-real-network-route.png'),
        path.join(outputDir, 'after-3d-animation.png')
      ]
    }, null, 2));
  } finally {
    await browser.close();
  }
})().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
