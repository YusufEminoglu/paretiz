const assert = require('node:assert/strict');
const { chromium } = require('playwright');

const baseUrl = process.env.PARKOPT_SMOKE_URL || 'http://127.0.0.1:8765';

(async () => {
  const browser = await chromium.launch({ headless: true });
  try {
    const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
    const pageErrors = [];
    page.on('pageerror', error => pageErrors.push(error.message));
    await page.route('**/api/v1/accessibility/e2sfca', route => route.fulfill({
      status: 503,
      contentType: 'application/json',
      body: JSON.stringify({ detail: 'Test analiz servisi kullanılamıyor' }),
    }));
    await page.goto(`${baseUrl}/`, { waitUntil: 'domcontentloaded' });
    await page.waitForFunction(() => document.querySelector('#apiStatus')?.textContent.includes('Yerel API bağlı'), { timeout: 10000 });

    const duplicateIds = await page.evaluate(() => {
      const ids = [...document.querySelectorAll('[id]')].map(node => node.id);
      return [...new Set(ids.filter((id, index) => ids.indexOf(id) !== index))];
    });
    assert.deepEqual(duplicateIds, [], `DOM should not contain duplicate IDs: ${duplicateIds.join(', ')}`);

    const unnamedButtons = await page.evaluate(() => [...document.querySelectorAll('button')]
      .filter(button => !button.hidden && getComputedStyle(button).display !== 'none')
      .filter(button => !(button.textContent || '').trim() && !button.getAttribute('aria-label') && !button.title)
      .map(button => button.id || button.outerHTML.slice(0, 80)));
    assert.deepEqual(unnamedButtons, [], `visible buttons need an accessible name: ${unnamedButtons.join(', ')}`);

    assert.equal(await page.locator('#btnMahalleAnalysisMap').isVisible(), true, 'Mahalle should have a persistent map-level tab');
    assert.equal(await page.locator('#btnGridAnalysisMap').isVisible(), true, 'Grid should have a separate persistent map-level tab');
    await page.locator('#btnMahalleAnalysisMap').click();
    assert.equal(await page.locator('#territorialMapWindow').isVisible(), true, 'Mahalle tab should open a dedicated analysis map window');
    await page.locator('#btnCloseTerritorialWindow').click();

    const tasks = [
      ['scene', 'readinessPanel'],
      ['mahalle', 'mahallePanel'],
      ['pilot', 'pilotPanel'],
      ['compare', 'mcdaPanel'],
      ['gates', 'gatesPanel'],
    ];
    for (const [task, panel] of tasks) {
      await page.locator(`[data-module="${task}"]`).click();
      assert.equal(await page.locator(`#${panel}`).isVisible(), true, `${task} should expose ${panel}`);
    }

    await page.locator('#btnSpatialToolsHub').click();
    assert.equal(await page.locator('#spatialToolsHubMenu').isVisible(), true, 'spatial hub should open');
    // 2026-11 scope cut: the LEGACY hub section keeps only route, service area and allocation flows.
    // Extension tools (static/ext, PARETIZ.ext.register) live in their own grouped .ext-hub-group lists.
    const legacyHubItems = '#spatialToolsHubMenu .hub-tool-item:not([data-ext-tool])';
    assert.equal(await page.locator(legacyHubItems).count(), 3, 'legacy hub keeps only in-scope exploratory tools: route, service area, allocation flows (2026-11 scope cut)');
    assert.equal(await page.locator(`${legacyHubItems}`).evaluateAll(els => els.filter(el => el.closest('.ext-hub-group')).length), 0, 'legacy hub items stay outside the extension groups');
    await page.waitForFunction(() => document.querySelectorAll('#spatialToolsHubMenu .ext-hub-group .hub-tool-item[data-ext-tool]').length > 0, null, { timeout: 15000 });
    assert(await page.locator('#spatialToolsHubMenu .ext-hub-group').count() > 0, 'extension tool groups exist in the hub');
    assert.equal(await page.locator('#spatialToolsHubMenu .hub-tool-item[data-ext-tool]').evaluateAll(els => els.filter(el => !el.closest('.ext-hub-group')).length), 0, 'every extension tool sits inside an extension group');
    assert.equal(await page.locator('[data-tool="spacesyntax"], [data-tool="allanalytics"]').count(), 0, 'archived tools must not return');
    await page.locator('[data-tool="routing3d"]').click();
    assert.equal(await page.locator('#routingDrawer').isVisible(), true, 'routing tool should open in the contextual dock');
    assert.equal(await page.locator('#mapToolDock').isVisible(), true, 'contextual dock should follow the active tool');
    await page.locator('#closeRoutingDrawer').click();
    assert.equal(await page.locator('#mapToolDock').isHidden(), true, 'closing the last tool should release rail space');

    // Exploratory tools live in the analytics workspace (opened from the task card); a failing
    // analysis call must still give visible, accessible feedback.
    await page.locator('[data-module="scene"]').click();
    await page.locator("[data-open-module='analytics']").first().click();
    assert.equal(await page.locator('#analyticsPanel').isVisible(), true, 'exploratory tools should open the analysis workspace');
    await page.selectOption('#accessibilityType', 'e2sfca');
    await page.locator('#btnRunAccessibility').click();
    await page.locator('#apiErrorToast').waitFor({ state: 'visible' });
    assert.match(await page.locator('#apiErrorToast').innerText(), /Test analiz servisi kullanılamıyor/, 'failed analysis calls should provide visible feedback');
    assert.deepEqual(pageErrors, [], `Unexpected browser errors: ${pageErrors.join('; ')}`);
    console.log('frontend workflow regression: ok');
  } finally {
    await browser.close();
  }
})().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
