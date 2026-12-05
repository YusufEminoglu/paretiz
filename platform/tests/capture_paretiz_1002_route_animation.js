const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require('playwright');

const outputDir = path.resolve(
  __dirname,
  '..',
  '..',
  '..',
  '12_funding_applications',
  '1002A',
  'figures'
);
const baseUrl = process.env.PARKOPT_SMOKE_URL || 'http://127.0.0.1:8765';

(async () => {
  fs.mkdirSync(outputDir, { recursive: true });
  const browser = await chromium.launch({ headless: true });
  const context = await browser.newContext({
    viewport: { width: 1600, height: 900 },
    recordVideo: { dir: outputDir, size: { width: 1600, height: 900 } },
  });
  const page = await context.newPage();
  const pageErrors = [];
  page.on('pageerror', error => pageErrors.push(error.message));

  try {
    // The live map may keep tile/API requests open; DOM readiness is the
    // meaningful capture gate for this local evidence run.
    await page.goto(`${baseUrl}/`, { waitUntil: 'domcontentloaded', timeout: 45000 });
    await page.waitForTimeout(3000);
    // The current interface exposes routing from the spatial-tools hub.
    await page.locator('#btnSpatialToolsHub').click();
    await page.locator('[data-tool="routing3d"]').click();
    const mapBox = await page.locator('#scene').boundingBox();
    if (!mapBox) throw new Error('map scene is not visible');
    await page.mouse.click(mapBox.x + mapBox.width * 0.49, mapBox.y + mapBox.height * 0.51);
    await page.mouse.click(mapBox.x + mapBox.width * 0.51, mapBox.y + mapBox.height * 0.48);
    // Point selection is separate from calculation in the current UI.
    await page.locator('#btnCalculateRoute').evaluate(button => button.click());
    await page.waitForFunction(
      () => (document.querySelector('#routeStatus')?.textContent || '').startsWith('GERÇEK AĞ ROTASI'),
      null,
      { timeout: 45000 }
    );
    await page.screenshot({ path: path.join(outputDir, 'paretiz_shortest_path_route.png') });
    await page.locator('#btnPlaySimulation').evaluate(button => button.click());
    await page.waitForFunction(
      () => Number((document.querySelector('#simProgress')?.textContent || '').replace('%', '')) >= 8,
      null,
      { timeout: 12000 }
    );
    await page.waitForTimeout(4500);
    await page.screenshot({ path: path.join(outputDir, 'paretiz_shortest_path_animation_frame.png') });
    if (pageErrors.length) throw new Error(`browser errors: ${pageErrors.join('; ')}`);
    console.log(JSON.stringify({
      status: 'ok',
      routeStatus: await page.locator('#routeStatus').innerText(),
      animationProgress: await page.locator('#simProgress').innerText(),
      screenshots: [
        path.join(outputDir, 'paretiz_shortest_path_route.png'),
        path.join(outputDir, 'paretiz_shortest_path_animation_frame.png'),
      ],
    }, null, 2));
  } finally {
    await context.close();
    await browser.close();
  }
})().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
