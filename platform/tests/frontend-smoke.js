const assert = require('node:assert/strict');
const { chromium } = require('playwright');
const baseUrl = process.env.PARKOPT_SMOKE_URL || 'http://127.0.0.1:8765';

(async () => {
  const browser = await chromium.launch({ headless: true });
  try {
    const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
    const pageErrors = [];
    const serverErrors = [];
    page.on('pageerror', error => pageErrors.push(error.message));
    if (process.env.PARKOPT_SMOKE_DEBUG) page.on('console', message => console.log(`browser:${message.type()}: ${message.text()}`));
    page.on('response', response => {
      if (response.url().startsWith(`${baseUrl}/`) && response.status() >= 500) {
        serverErrors.push(`${response.status()} ${response.url()}`);
      }
    });
    await page.route('**/api/v1/runs', async route => {
      if (route.request().method() !== 'POST') {
        await route.continue();
        return;
      }
      await route.fulfill({
        status: 201,
        contentType: 'application/json',
        body: JSON.stringify({
          id: 'frontend-smoke-registration',
          created_at: new Date().toISOString(),
          status: 'registered_not_executed',
          execution_note: 'Browser smoke fixture; backend persistence is covered by Python integration tests.'
        })
      });
    });
    await page.route('**/api/v1/experiment-artifacts', async route => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          total: 1,
          integrity: { verified: true, artifact_count: 1 },
          artifacts: [{
            id: 'frontend-smoke-artifact',
            created_at: new Date().toISOString(),
            status: 'completed_pilot',
            scientific_status: 'pilot_not_final',
            profile_id: 'adult',
            scenario: 'N0_undisrupted',
            outcome_sha256: 'a'.repeat(64),
            record_sha256: 'b'.repeat(64),
            summary: { experiment_id: 'exp_frontend_smoke' },
            execution_manifest: { manifest_sha256: 'c'.repeat(64) }
          }]
        })
      });
    });
    await page.goto(`${baseUrl}/`, { waitUntil: 'domcontentloaded' });
    await page.waitForFunction(() => document.querySelector('#apiStatus')?.textContent.includes('Yerel API bağlı'), { timeout: 10000 });
    assert.match(await page.locator('#apiStatus').innerText(), /Yerel API bağlı/);
    assert.match(await page.locator('#routeProfileDrawer option').first().innerText(), /Yetişkin/);
    assert.equal(await page.locator('.scenario-mini-card').count(), 0, 'redundant scenario card should be removed');
    assert.equal(await page.locator('#btnAddRouteStopDrawer').count(), 1, 'route drawer should expose an intermediate-stop action');
    assert.equal(await page.locator('#btnClearRouteDrawer').count(), 1, 'route drawer should expose a clear action');
    assert.equal(await page.locator('#osmBuildings').count(), 0, 'live OSM building controls should be removed');
    assert.equal(await page.locator('#osmRoads').count(), 0, 'live OSM road controls should be removed');
    assert.equal(await page.locator('#tool3dTerrain').isChecked(), false, 'terrain should start disabled');
    assert.equal(await page.locator('#tool3dBuildings').isChecked(), false, 'building extrusion should start disabled');
    assert.equal(await page.locator('input[name=basemap][value=satellite]').isChecked(), true, 'Esri satellite should be the default basemap');
    assert.equal(await page.locator('#liveCoordsHud.live-coords-overlay').count(), 1, 'coordinates should sit inside the map overlay');
    const objectiveText = await page.locator('.objective-legend-sidebar').innerText();
    assert(!objectiveText.includes('$') && !objectiveText.includes('\\min'), 'objective legend should use readable native mathematical notation');
    await page.waitForFunction(() => {
      const text = document.querySelector('#catalogTableBody')?.textContent || '';
      return text.length > 0 && !text.includes('Katman kataloğu yükleniyor');
    }, { timeout: 10000 });
    assert.equal(await page.locator('#prototypeEvidence').count(), 1);
    assert.notEqual(await page.locator('#stabilityMetric').innerText(), '');
    assert.equal(await page.locator('#evidenceVault').getAttribute('open'), null, 'evidence vault should start collapsed');
    await page.locator('#evidenceVault summary').click();
    assert.equal(await page.locator('#evidenceVault').getAttribute('open'), '', 'evidence vault should be expandable');
    await page.waitForSelector('#experimentArtifacts li', { timeout: 10000 });
    assert.equal(await page.locator('#experimentArtifactsCount').innerText(), '1 paket');
    await page.locator('#experimentArtifacts li').click();
    assert.match(await page.locator('#prototypeEvidence').innerText(), /frontend-smoke-artifact/);
    await page.locator('#evidenceVault summary').click();
    assert.equal(await page.locator('#evidenceVault').getAttribute('open'), null, 'evidence vault should collapse again');

    // Map-first shell: inactive modules stay hidden and the viewport is classic 16:9.
    const sceneBox = await page.locator('#scene').boundingBox();
    assert(sceneBox, '3D scene should be visible');
    assert(sceneBox.width > 320 && sceneBox.height > 180, '3D scene should retain a usable viewport');
    assert.equal(await page.locator('#mapToolDock').count(), 1, 'contextual map tool dock should exist');
    assert.equal(await page.locator('#mapToolDock').isHidden(), true, 'empty contextual tool dock should not reserve blank rail space');
    assert.equal(await page.locator('#rightAnalysisDock').count(), 1, 'decision task dock should exist');
    assert.equal(await page.locator('.top-nav button').count(), 5, 'decision workflow should expose five primary tasks');
    assert.match(await page.locator('#activeDecisionTask').innerText(), /Çalışma alanını keşfet/);
    const expandedSceneWidth = sceneBox.width;
    await page.locator('#toggleLayerPanel').click();
    await page.waitForTimeout(300);
    const collapsedSceneBox = await page.locator('#scene').boundingBox();
    assert.equal(await page.locator('#leftRail').getAttribute('class'), 'left-rail is-collapsed', 'layer rail should expose its collapsed state');
    assert(collapsedSceneBox.width > expandedSceneWidth + 140, 'collapsing the layer rail should return meaningful width to the map');
    await page.locator('#toggleLayerPanel').click();
    await page.waitForTimeout(300);
    const overlayCollisions = await page.evaluate(() => {
      const selectors = ['.map-bottom-controls', '.legend', '.live-coords-overlay', '.decision-context-hud', '.map-spatial-tools-hub', '.map-basemap-dropdown'];
      const items = selectors.map(selector => {
        const node = document.querySelector(selector);
        if (!node || node.hidden || getComputedStyle(node).display === 'none') return null;
        return { selector, rect: node.getBoundingClientRect().toJSON() };
      }).filter(Boolean);
      const collisions = [];
      for (let i = 0; i < items.length; i += 1) {
        for (let j = i + 1; j < items.length; j += 1) {
          const a = items[i].rect;
          const b = items[j].rect;
          const overlaps = a.left < b.right && a.right > b.left && a.top < b.bottom && a.bottom > b.top;
          if (overlaps) collisions.push(`${items[i].selector} × ${items[j].selector}`);
        }
      }
      return collisions;
    });
    assert.deepEqual(overlayCollisions, [], `map overlays should have separate safe-zones: ${overlayCollisions.join(', ')}`);
    if (process.env.PARKOPT_SMOKE_DEBUG) {
      console.log(await page.evaluate(() => JSON.stringify({
        nav: document.querySelector('.subnav')?.getBoundingClientRect().toJSON(),
        navDisplay: getComputedStyle(document.querySelector('.subnav')).display,
        dockChildren: [...document.querySelector('#rightAnalysisDock').children].map(node => `${node.tagName}#${node.id}.${node.className}`),
        heading: document.querySelector('.panel-heading')?.getBoundingClientRect().toJSON(),
        headingDisplay: getComputedStyle(document.querySelector('.panel-heading')).display
      })));
    }
    if (process.env.PARKOPT_SMOKE_SCREENSHOT) {
      await page.screenshot({ path: process.env.PARKOPT_SMOKE_SCREENSHOT, fullPage: true });
    }
    await page.locator('[data-module="mahalle"]').click();
    assert.equal(await page.locator('#mahallePanel').isVisible(), true, 'diagnosis task should expose neighborhood analysis');
    assert.equal(await page.locator('#metricStrip').isHidden(), true, 'optimization KPIs should not crowd diagnosis');
    assert.equal(await page.locator('#readinessPanel').isHidden(), true, 'service readiness should stay in discovery');
    assert.match(await page.locator('#activeDecisionTask').innerText(), /Erişim açığını teşhis et/);
    await page.locator('[data-module="compare"]').click();
    assert.equal(await page.locator('#pilotPanel').isVisible(), true, 'comparison task should expose Pareto alternatives');
    assert.equal(await page.locator('#equityPanel').isVisible(), true, 'comparison task should expose spatial equity');
    if (await page.locator('#toolLayers').count()) {
      assert.equal(await page.locator('#layerDrawer').isHidden(), true, 'layer drawer should start closed');
      await page.locator('#toolLayers').click();
      assert.equal(await page.locator('#layerDrawer').isVisible(), true, 'layer button should open the drawer');
      assert.equal(await page.locator('#mapToolDock').isVisible(), true, 'tool dock should appear with an active drawer');
      await page.locator('#toggleLayers').click();
      assert.equal(await page.locator('#layerDrawer').isHidden(), true, 'drawer close button should work');
      assert.equal(await page.locator('#mapToolDock').isHidden(), true, 'tool dock should collapse after its drawer closes');
    }

    // Optional controls can vary with the active map-first workspace layout.
    if (await page.locator('#runButton').isVisible()) {
      await page.locator('#runButton').click();
      await page.waitForFunction(() => document.querySelector('#nextTitle')?.textContent.length > 0);
    }
    await page.setViewportSize({ width: 768, height: 900 });
    assert.equal(await page.locator('.right-module-nav .top-nav').isVisible(), true, 'task navigation should remain available on narrow screens');
    const narrowScene = await page.locator('#scene').boundingBox();
    assert(narrowScene && narrowScene.width > 500, 'map should remain usable on a narrow viewport');
    assert.deepEqual(pageErrors, [], `Unexpected browser errors: ${pageErrors.join('; ')}`);
    assert.deepEqual(serverErrors, [], `Unexpected server errors: ${serverErrors.join('; ')}`);
    console.log('frontend smoke: ok');
  } finally {
    await browser.close();
  }
})().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
