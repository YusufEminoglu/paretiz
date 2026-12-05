const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require('playwright');

const baseUrl = process.env.PARKOPT_SMOKE_URL || 'http://127.0.0.1:8765';
const artifactDir = path.resolve(__dirname, 'artifacts', 'live-audit');
const screenshotPath = path.join(artifactDir, 'road-lane-widths.png');
const reportPath = path.join(artifactDir, 'road-lane-widths.json');
fs.mkdirSync(artifactDir, { recursive: true });

const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));

(async () => {
  const headed = process.env.PARETIZ_HEADED === '1';
  const browser = await chromium.launch({ headless: !headed, slowMo: headed ? 80 : 0 });
  const report = { baseUrl, headed, errors: [], failedResponses: [] };
  try {
    const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
    page.on('pageerror', error => report.errors.push(error.message));
    page.on('response', response => {
      if (response.url().startsWith(baseUrl) && response.status() >= 400) {
        report.failedResponses.push({ status: response.status(), url: response.url() });
      }
    });
    await page.addInitScript(() => localStorage.removeItem('paretiz_visible_layers'));
    await page.goto(`${baseUrl}/`, { waitUntil: 'domcontentloaded' });
    await page.waitForFunction(() => window.__paretizTest && document.querySelector('#sceneDataState')?.textContent.includes('hazır'), null, { timeout: 20000 });

    const inputs = page.locator('#layerList input[data-layer-id]');
    for (let index = 0; index < await inputs.count(); index += 1) {
      const input = inputs.nth(index);
      const layerId = await input.getAttribute('data-layer-id');
      if (await input.isDisabled()) continue;
      if (layerId === 'yollar_ibb') {
        if (!(await input.isChecked())) await input.check();
      } else if (await input.isChecked()) {
        await input.uncheck();
      }
    }
    await page.waitForFunction(() => {
      const count = document.querySelector('#layerList input[data-layer-id="yollar_ibb"]')?.parentElement?.querySelector('.layer-count');
      return count?.dataset.state === 'ready';
    }, null, { timeout: 60000 });

    await page.evaluate(() => window.__paretizTest.setView({ center: [27.1487, 38.4300], zoom: 15.4, pitch: 0, bearing: 0 }));
    await sleep(2200);

    // Exercise the real map canvas with the mouse as part of the visual run.
    const scene = await page.locator('#scene').boundingBox();
    assert(scene, 'map scene must be visible');
    await page.mouse.move(scene.x + scene.width * 0.54, scene.y + scene.height * 0.52);
    await page.mouse.wheel(0, -180);
    await sleep(1600);

    const widthExpression = await page.evaluate(() => window.__paretizTest.getPaintProperty('paretiz-yollar_ibb-line', 'line-width'));
    const laneValues = await page.evaluate(() => window.__paretizTest.getRenderedRoadLaneCounts());
    const laneHistogram = laneValues.reduce((result, rawValue) => {
      const lane = String(Math.max(1, Math.min(8, Math.round(rawValue))));
      result[lane] = (result[lane] || 0) + 1;
      return result;
    }, {});
    report.widthExpression = widthExpression;
    report.laneHistogram = laneHistogram;
    report.roadCount = await page.locator('#layerList input[data-layer-id="yollar_ibb"]').locator('xpath=..').locator('.layer-count').innerText();
    report.coordinates = await page.locator('#coord4326').innerText();
    report.acceptanceFailures = [
      ...report.errors.map(error => `pageerror: ${error}`),
      ...report.failedResponses.map(item => `http ${item.status}: ${item.url}`),
      ...(!JSON.stringify(widthExpression).includes('lanes') ? ['line width does not use lane count'] : []),
      ...(laneValues.length === 0 ? ['no rendered road features found'] : []),
      ...(Object.keys(laneHistogram).length < 2 ? ['visible extent does not demonstrate multiple lane counts'] : []),
    ];

    await page.screenshot({ path: screenshotPath });
    fs.writeFileSync(reportPath, `${JSON.stringify(report, null, 2)}\n`);
    assert.deepEqual(report.acceptanceFailures, []);
    console.log(JSON.stringify(report, null, 2));
  } finally {
    await browser.close();
  }
})().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
