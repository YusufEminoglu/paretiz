const assert = require('node:assert/strict');
const { chromium } = require('playwright');

const baseUrl = process.env.PARKOPT_SMOKE_URL || 'http://127.0.0.1:8765';

(async () => {
  const browser = await chromium.launch({ headless: true });
  try {
    const page = await browser.newPage({ viewport: { width: 1440, height: 980 } });
    const pageErrors = [];
    page.on('pageerror', error => pageErrors.push(error.message));
    await page.goto(`${baseUrl}/`, { waitUntil: 'domcontentloaded' });
    await page.waitForFunction(() => document.querySelector('#apiStatus')?.textContent.includes('Yerel API bağlı'), { timeout: 15000 });

    assert.equal(await page.locator('#btnMahalleAnalysisMap').isVisible(), true, 'Mahalle should be a standalone top tab');
    assert.equal(await page.locator('#btnGridAnalysisMap').isVisible(), true, 'Grid should be a standalone top tab');
    await page.locator('#btnMahalleAnalysisMap').click();
    await page.locator('#territorialMapWindow').waitFor({ state: 'visible', timeout: 15000 });
    assert.equal(await page.locator('#territorialWindowTitle').innerText(), 'Mahalle Analiz Haritası');
    assert.equal(await page.locator('[data-territorial-scale="mahalle"]').getAttribute('aria-selected'), 'true');
    await page.waitForFunction(() => document.querySelector('#territorialWindowMapStatus')?.textContent.includes('yalnız mahalle'), { timeout: 30000 });
    await page.waitForFunction(() => Number(document.querySelector('#territorialMapCanvas')?.dataset.renderedFeatureCount || 0) > 0, { timeout: 10000 });
    assert.equal(await page.locator('#territorialWindowCount').innerText(), '391');
    assert.equal(await page.locator('#territorialWindowMetric option').count() >= 10, true, 'mahalle window should expose only mahalle metrics');
    await page.screenshot({ path: 'test-results/territorial-mahalle-window.png' });

    await page.locator('#territorialWindowMetric').selectOption('ag_2sfca');
    await page.waitForFunction(() => document.querySelector('#territorialWindowMetricTitle')?.textContent.includes('Gaussian ağ 2SFCA'), { timeout: 30000 });
    await page.locator('#btnTerritorialWindowGini').click();
    await page.locator('#territorialWindowGiniResults').waitFor({ state: 'visible', timeout: 30000 });
    assert.notEqual(await page.locator('#territorialWindowGiniClassic').innerText(), '—');

    await page.locator('[data-territorial-scale="h3"]').click();
    await page.waitForFunction(() => document.querySelector('#territorialWindowMapStatus')?.textContent.includes('gerçek H3 r9 tam kapsama'), { timeout: 30000 });
    await page.waitForFunction(() => Number(document.querySelector('#territorialMapCanvas')?.dataset.renderedFeatureCount || 0) > 0, { timeout: 10000 });
    assert.equal(await page.locator('#territorialWindowTitle').innerText(), 'H3 Grid Analiz Haritası');
    assert.equal(await page.locator('#territorialWindowCount').innerText(), '8.713');
    assert.match(await page.locator('#territorialWindowSourceState').innerText(), /8\.713 H3 hücresi · [\d.]+ değer · [\d.]+ NULL/, 'H3 summary must retain and count NULL cells');
    assert.equal(await page.locator('#territorialWindowMetric option[value="ag_2sfca_800"]').count(), 1, 'H3 window should expose H3 metrics');
    assert.equal(await page.locator('#territorialWindowMetric option[value="acil_yetersizlik"]').count(), 0, 'H3 window must not contain mahalle-only metrics');
    await page.waitForTimeout(500);
    await page.screenshot({ path: 'test-results/territorial-grid-window.png' });

    await page.locator('#btnCloseTerritorialWindow').click();
    assert.equal(await page.locator('#territorialMapWindow').isHidden(), true);
    await page.locator('#btnGridAnalysisMap').click();
    await page.locator('#territorialMapWindow').waitFor({ state: 'visible' });
    assert.equal(await page.locator('[data-territorial-scale="h3"]').getAttribute('aria-selected'), 'true', 'top H3 tab should open the window directly in H3 mode');
    await page.keyboard.press('Escape');
    assert.equal(await page.locator('#territorialMapWindow').isHidden(), true, 'Escape should close the analysis window');

    assert.deepEqual(pageErrors, [], `Unexpected browser errors: ${pageErrors.join('; ')}`);
    console.log('frontend territorial map windows regression: ok');
  } finally {
    await browser.close();
  }
})().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
