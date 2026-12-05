const assert = require('node:assert/strict');
const { chromium } = require('playwright');

const baseUrl = process.env.PARKOPT_SMOKE_URL || 'http://127.0.0.1:8765';

function overlapPairs() {
  const selectors = ['.map-bottom-controls', '.legend', '.live-coords-overlay', '.decision-context-hud', '.map-spatial-tools-hub', '.map-basemap-dropdown'];
  const nodes = selectors.map(selector => {
    const node = document.querySelector(selector);
    if (!node || node.hidden || getComputedStyle(node).display === 'none') return null;
    return { selector, rect: node.getBoundingClientRect() };
  }).filter(Boolean);
  const pairs = [];
  for (let i = 0; i < nodes.length; i += 1) {
    for (let j = i + 1; j < nodes.length; j += 1) {
      const a = nodes[i].rect;
      const b = nodes[j].rect;
      if (a.left < b.right && a.right > b.left && a.top < b.bottom && a.bottom > b.top) {
        pairs.push(`${nodes[i].selector} × ${nodes[j].selector}`);
      }
    }
  }
  return pairs;
}

(async () => {
  const browser = await chromium.launch({ headless: true });
  try {
    const page = await browser.newPage({ viewport: { width: 768, height: 900 } });
    const pageErrors = [];
    page.on('pageerror', error => pageErrors.push(error.message));
    await page.goto(`${baseUrl}/`, { waitUntil: 'domcontentloaded' });
    await page.waitForFunction(() => document.querySelector('#apiStatus')?.textContent.includes('Yerel API bağlı'), { timeout: 10000 });

    const order = await page.evaluate(() => ({
      mapTop: document.querySelector('.workspace-main').getBoundingClientRect().top,
      layersTop: document.querySelector('.left-rail').getBoundingClientRect().top,
      width: document.documentElement.scrollWidth,
      viewport: innerWidth,
    }));
    assert(order.mapTop < order.layersTop, 'map should be the first workspace on a narrow screen');
    assert(order.width <= order.viewport + 1, `page should not overflow horizontally: ${order.width} > ${order.viewport}`);
    assert.deepEqual(await page.evaluate(overlapPairs), [], 'narrow map overlays should retain separate safe-zones');

    await page.locator('#btnSpatialToolsHub').click();
    await page.locator('[data-tool="routing3d"]').click();
    assert.equal(await page.locator('#routingDrawer').isVisible(), true, 'contextual map tools must remain reachable on narrow screens');
    assert.equal(await page.locator('#mapToolDock').isVisible(), true, 'active narrow-screen tool dock must not be suppressed by responsive CSS');

    await page.setViewportSize({ width: 430, height: 900 });
    await page.waitForTimeout(250);
    const compact = await page.evaluate(() => ({
      width: document.documentElement.scrollWidth,
      viewport: innerWidth,
      mahalleVisible: getComputedStyle(document.querySelector('#btnMahalleAnalysisMap')).display !== 'none',
      gridVisible: getComputedStyle(document.querySelector('#btnGridAnalysisMap')).display !== 'none',
      compactCountsHidden: [...document.querySelectorAll('.territorial-scale-tab small')].every(node => getComputedStyle(node).display === 'none'),
    }));
    assert(compact.width <= compact.viewport + 1, `compact page should not overflow horizontally: ${compact.width} > ${compact.viewport}`);
    assert.equal(compact.mahalleVisible, true, 'Mahalle tab must remain reachable at 430px');
    assert.equal(compact.gridVisible, true, 'Grid tab must remain reachable at 430px');
    assert.equal(compact.compactCountsHidden, true, 'compact scale tabs should hide their catalogue counts');
    assert.deepEqual(await page.evaluate(overlapPairs), [], '430px map overlays should retain separate safe-zones');
    await page.locator('#btnGridAnalysisMap').click();
    await page.locator('#territorialMapWindow').waitFor({ state: 'visible' });
    const compactWindow = await page.evaluate(() => ({
      width: document.querySelector('#territorialMapWindow').scrollWidth,
      viewport: innerWidth,
      viewportHeight: innerHeight,
      mapHeight: document.querySelector('.territorial-window-map-stage').getBoundingClientRect().height,
      gridSelected: document.querySelector('[data-territorial-scale="h3"]').getAttribute('aria-selected'),
    }));
    assert(compactWindow.width <= compactWindow.viewport + 1, 'compact analysis window should not overflow horizontally');
    assert(compactWindow.mapHeight >= compactWindow.viewportHeight * 0.55, 'compact analysis window should keep the map dominant');
    assert.equal(compactWindow.gridSelected, 'true', 'compact Grid tab should preserve the requested scale');
    await page.locator('#btnCloseTerritorialWindow').click();

    if (process.env.PARKOPT_LAYOUT_SCREENSHOT) {
      await page.screenshot({ path: process.env.PARKOPT_LAYOUT_SCREENSHOT, fullPage: true });
    }
    assert.deepEqual(pageErrors, [], `Unexpected browser errors: ${pageErrors.join('; ')}`);
    console.log('frontend layout regression: ok');
  } finally {
    await browser.close();
  }
})().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
