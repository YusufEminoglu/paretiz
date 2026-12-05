const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require('playwright');

const baseUrl = process.env.PARKOPT_SMOKE_URL || 'http://127.0.0.1:8765';
const artifactDir = path.resolve(__dirname, 'artifacts', 'live-audit');
fs.mkdirSync(artifactDir, { recursive: true });

const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));
const verifiedRoadPoints = {
  origin: [27.1480445859901, 38.43063447249715],
  destination: [27.149488541629832, 38.429181416482315],
};

(async () => {
  const headed = process.env.PARETIZ_HEADED === '1';
  const browser = await chromium.launch({ headless: !headed, slowMo: headed ? 60 : 0 });
  const report = {
    startedAt: new Date().toISOString(),
    baseUrl,
    viewport: { width: 1440, height: 1000 },
    pageErrors: [],
    consoleErrors: [],
    failedResponses: [],
    apiResponses: [],
    dialogs: [],
    mapInteraction: {},
    layers: [],
    tasks: [],
    tools: [],
    analyses: [],
  };
  try {
    const page = await browser.newPage({ viewport: report.viewport });
    page.on('pageerror', error => report.pageErrors.push(error.message));
    page.on('console', message => {
      if (message.type() === 'error') {
        const location = message.location();
        report.consoleErrors.push(`${message.text()}${location.url ? ` @ ${location.url}` : ''}`);
      }
    });
    page.on('response', response => {
      if (response.url().startsWith(`${baseUrl}/api/`)) {
        report.apiResponses.push({ status: response.status(), method: response.request().method(), url: response.url() });
      }
      if (response.url().startsWith(baseUrl) && response.status() >= 400) {
        report.failedResponses.push({ status: response.status(), method: response.request().method(), url: response.url() });
      }
    });
    page.on('dialog', async dialog => {
      report.dialogs.push({ type: dialog.type(), message: dialog.message() });
      await dialog.dismiss();
    });
    await page.addInitScript(() => localStorage.removeItem('paretiz_visible_layers'));
    await page.goto(`${baseUrl}/`, { waitUntil: 'domcontentloaded' });
    await page.waitForFunction(() => document.querySelector('#apiStatus')?.textContent.includes('Yerel API bağlı'), null, { timeout: 15000 });
    await page.waitForFunction(() => document.querySelector('#sceneDataState')?.textContent.includes('3B harita motoru hazır'), null, { timeout: 15000 });
    await page.screenshot({ path: path.join(artifactDir, '01-discovery.png') });

    const scene = await page.locator('#scene').boundingBox();
    assert(scene, 'map scene must be visible');
    const clickLngLat = async lngLat => {
      const point = await page.evaluate(coordinates => window.__paretizTest?.projectLngLat(coordinates), lngLat);
      assert(point && Number.isFinite(point.x) && Number.isFinite(point.y), `Map projection unavailable for ${lngLat}`);
      await page.mouse.click(point.x, point.y);
    };
    const beforeCoords = await page.locator('#coord4326').innerText();
    await page.mouse.move(scene.x + scene.width * 0.5, scene.y + scene.height * 0.5);
    await page.mouse.down();
    await page.mouse.move(scene.x + scene.width * 0.64, scene.y + scene.height * 0.58, { steps: 12 });
    await page.mouse.up();
    await sleep(1200);
    const afterPanCoords = await page.locator('#coord4326').innerText();
    await page.locator('#ctrlZoomIn').click();
    await sleep(800);
    const afterZoomCoords = await page.locator('#coord4326').innerText();
    report.mapInteraction = {
      beforeCoords,
      afterPanCoords,
      afterZoomCoords,
      panChanged: beforeCoords !== afterPanCoords,
      zoomChanged: afterPanCoords !== afterZoomCoords,
    };
    await page.screenshot({ path: path.join(artifactDir, '02-after-mouse-pan-zoom.png') });

    const layerIds = await page.locator('#layerList input[data-layer-id]').evaluateAll(inputs => inputs.map(input => input.dataset.layerId));
    for (const layerId of layerIds) {
      await page.locator('#layerSearch').fill('');
      const input = page.locator(`#layerList input[data-layer-id="${layerId}"]`);
      const row = input.locator('xpath=..');
      const disabled = await input.isDisabled();
      const beforeRequestCount = report.failedResponses.length;
      let error = null;
      if (!disabled) {
        try {
          if (!(await input.isChecked())) await input.check();
          await page.waitForFunction(id => {
            const node = document.querySelector(`#layerList input[data-layer-id="${id}"]`)?.parentElement?.querySelector('.layer-count');
            return node && node.dataset.state !== 'loading';
          }, layerId, { timeout: 60000 });
        } catch (auditError) {
          error = auditError.message;
        }
      }
      const countText = await row.locator('.layer-count').innerText().catch(() => 'missing');
      const state = await row.locator('.layer-count').getAttribute('data-state').catch(() => null);
      report.layers.push({ layerId, disabled, checked: !disabled && await input.isChecked(), countText, state, error, newFailedResponses: report.failedResponses.slice(beforeRequestCount) });
    }
    await page.screenshot({ path: path.join(artifactDir, '03-all-layers-live.png') });
    report.layerRail = await page.locator('#leftRail').evaluate(node => ({ clientWidth: node.clientWidth, scrollWidth: node.scrollWidth, scrollLeft: node.scrollLeft }));
    report.roadWidthExpression = await page.evaluate(() => window.__paretizTest?.getPaintProperty('paretiz-yollar_ibb-line', 'line-width'));

    const taskExpectations = {
      scene: ['readinessPanel'],
      mahalle: ['mahallePanel', 'rankingPanel'],
      pilot: ['pilotPanel'],
      compare: ['pilotPanel', 'mcdaPanel', 'equityPanel'],
      gates: ['gatesPanel', 'exportPanel'],
    };
    for (const [task, panelIds] of Object.entries(taskExpectations)) {
      await page.locator(`[data-module="${task}"]`).click();
      await sleep(400);
      const panels = {};
      for (const panelId of panelIds) panels[panelId] = await page.locator(`#${panelId}`).isVisible();
      const rail = await page.locator('#rightAnalysisDock').evaluate(node => ({ clientWidth: node.clientWidth, scrollWidth: node.scrollWidth, scrollLeft: node.scrollLeft }));
      report.tasks.push({ task, panels, rail, activeTitle: await page.locator('#activeDecisionTask').innerText() });
      await page.screenshot({ path: path.join(artifactDir, `task-${task}.png`) });
    }

    const tools = ['routing3d', 'accessibility', 'spacesyntax', 'flowlines', 'allanalytics'];
    for (const tool of tools) {
      const responseStart = report.apiResponses.length;
      if (tool === 'routing3d' || tool === 'accessibility') {
        await page.locator('#ctrlHome').click();
        await sleep(900);
      }
      await page.locator('#btnSpatialToolsHub').click();
      await page.locator(`[data-tool="${tool}"]`).click();
      let resultVisible = null;
      let interactionError = null;
      try {
        if (tool === 'routing3d') {
          // Project two API-verified points on the same real İBB road component,
          // then exercise the UI with physical mouse clicks. The second click
          // intentionally triggers route calculation itself.
          await clickLngLat(verifiedRoadPoints.origin);
          await clickLngLat(verifiedRoadPoints.destination);
          await page.locator('#routingDrawerResults').waitFor({ state: 'visible', timeout: 60000 });
          resultVisible = true;
        } else if (tool === 'accessibility') {
          await clickLngLat(verifiedRoadPoints.origin);
          await page.locator('#accessDrawerResults').waitFor({ state: 'visible', timeout: 60000 });
          resultVisible = true;
        } else if (tool === 'spacesyntax') {
          await page.locator('#btnRunSyntaxDrawer').click();
          await page.locator('#syntaxDrawerResults').waitFor({ state: 'visible', timeout: 60000 });
          resultVisible = true;
        } else {
          await sleep(tool === 'flowlines' ? 2500 : 500);
        }
      } catch (error) {
        interactionError = error.message;
        resultVisible = false;
      }
      report.tools.push({
        tool,
        resultVisible,
        interactionError,
        apiResponses: report.apiResponses.slice(responseStart).filter(item => item.method === 'POST'),
        routingVisible: await page.locator('#routingDrawer').isVisible(),
        accessibilityVisible: await page.locator('#accessibilityDrawer').isVisible(),
        syntaxVisible: await page.locator('#spaceSyntaxDrawer').isVisible(),
        analyticsVisible: await page.locator('#analyticsPanel').isVisible(),
        toast: await page.locator('#apiErrorToast').isVisible().catch(() => false) ? await page.locator('#apiErrorToast').innerText() : null,
      });
      await page.screenshot({ path: path.join(artifactDir, `tool-${tool}.png`) });
    }
    await page.screenshot({ path: path.join(artifactDir, '04-analysis-workspace.png') });

    await page.locator('[data-open-module="analytics"]').first().click();
    const analysisButtons = await page.locator('#analyticsPanel button[id^="btnRun"], #analyticsPanel button[id^="btnCalculate"]').evaluateAll(buttons => buttons.map(button => ({ id: button.id, label: button.textContent.trim() })));
    for (const item of analysisButtons) {
      const button = page.locator(`#${item.id}`);
      const responseStart = report.failedResponses.length;
      const consoleStart = report.consoleErrors.length;
      let clickError = null;
      let restored = false;
      try {
        await button.scrollIntoViewIfNeeded();
        await button.click({ timeout: 5000 });
        await sleep(250);
        await page.waitForFunction(id => {
          const node = document.getElementById(id);
          return node && !node.disabled;
        }, item.id, { timeout: 20000 }).catch(() => {});
        restored = !(await button.isDisabled());
      } catch (error) {
        clickError = error.message;
      }
      report.analyses.push({
        ...item,
        restored,
        clickError,
        failedResponses: report.failedResponses.slice(responseStart),
        consoleErrors: report.consoleErrors.slice(consoleStart),
        toast: await page.locator('#apiErrorToast').isVisible().catch(() => false) ? await page.locator('#apiErrorToast').innerText() : null,
      });
    }
    await page.screenshot({ path: path.join(artifactDir, '05-analysis-after-live-runs.png') });
    report.finalRail = await page.locator('#rightAnalysisDock').evaluate(node => ({ clientWidth: node.clientWidth, scrollWidth: node.scrollWidth, scrollLeft: node.scrollLeft }));
    report.finishedAt = new Date().toISOString();
    report.acceptanceFailures = [
      ...report.pageErrors.map(message => `pageerror: ${message}`),
      ...report.consoleErrors.map(message => `console: ${message}`),
      ...report.failedResponses.map(item => `http: ${item.status} ${item.method} ${item.url}`),
      ...report.layers.filter(item => item.error || item.state === 'error').map(item => `layer: ${item.layerId} ${item.error || item.state}`),
      ...report.tasks.flatMap(item => Object.entries(item.panels).filter(([, visible]) => !visible).map(([panel]) => `task: ${item.task}/${panel} hidden`)),
      ...report.tasks.filter(item => item.rail.scrollWidth > item.rail.clientWidth + 1 || item.rail.scrollLeft !== 0).map(item => `task: ${item.task} rail overflow ${JSON.stringify(item.rail)}`),
      ...(report.layerRail.scrollWidth > report.layerRail.clientWidth + 1 || report.layerRail.scrollLeft !== 0 ? [`layer rail overflow ${JSON.stringify(report.layerRail)}`] : []),
      ...(!JSON.stringify(report.roadWidthExpression).includes('lanes') ? ['roads: default line width is not lane-count driven'] : []),
      ...report.tools.filter(item => item.interactionError).map(item => `tool: ${item.tool} ${item.interactionError}`),
      ...report.analyses.filter(item => item.clickError || !item.restored).map(item => `analysis: ${item.id} ${item.clickError || 'button remained disabled'}`),
      ...(report.finalRail.scrollWidth > report.finalRail.clientWidth + 1 || report.finalRail.scrollLeft !== 0 ? [`analysis rail overflow ${JSON.stringify(report.finalRail)}`] : []),
      ...(!report.mapInteraction.panChanged || !report.mapInteraction.zoomChanged ? ['map: mouse pan/zoom did not change view'] : []),
    ];
    fs.writeFileSync(path.join(artifactDir, 'report.json'), JSON.stringify(report, null, 2));
    console.log(JSON.stringify({
      mapInteraction: report.mapInteraction,
      layers: report.layers,
      tasks: report.tasks,
      tools: report.tools,
      analysisCount: report.analyses.length,
      failedAnalyses: report.analyses.filter(item => item.clickError || item.failedResponses.length || item.consoleErrors.length),
      pageErrors: report.pageErrors,
      failedResponses: report.failedResponses,
      reportPath: path.join(artifactDir, 'report.json'),
    }, null, 2));
    assert.deepEqual(report.acceptanceFailures, [], `Live acceptance failures:\n${report.acceptanceFailures.join('\n')}`);
  } finally {
    await browser.close();
  }
})().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
