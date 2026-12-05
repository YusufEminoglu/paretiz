const { chromium } = require('playwright');

const baseUrl = process.env.PARKOPT_SMOKE_URL || 'http://127.0.0.1:8765';

(async () => {
  const browser = await chromium.launch({ headless: true });
  try {
    const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
    await page.goto(`${baseUrl}/`, { waitUntil: 'domcontentloaded' });
    const leftDiagnostic = await page.locator('#leftRail').evaluate(rail => {
      const railRect = rail.getBoundingClientRect();
      const offenders = [...rail.querySelectorAll('*')].map(node => {
        const rect = node.getBoundingClientRect();
        return {
          node: `${node.tagName.toLowerCase()}#${node.id}.${String(node.className || '').replace(/\s+/g, '.')}`,
          right: Math.round(rect.right - railRect.right),
          width: Math.round(rect.width),
          clientWidth: node.clientWidth,
          scrollWidth: node.scrollWidth,
        };
      }).filter(item => item.right > 1 || item.scrollWidth > item.clientWidth + 1)
        .sort((a, b) => Math.max(b.right, b.scrollWidth - b.clientWidth) - Math.max(a.right, a.scrollWidth - a.clientWidth))
        .slice(0, 20);
      return { clientWidth: rail.clientWidth, scrollWidth: rail.scrollWidth, offenders };
    });
    console.log('left', JSON.stringify(leftDiagnostic, null, 2));
    await page.waitForFunction(() => document.querySelector('#apiStatus')?.textContent.includes('Yerel API bağlı'));
    for (const task of ['scene', 'mahalle', 'pilot', 'compare', 'gates', 'analytics']) {
      if (task === 'analytics') await page.locator('[data-open-module="analytics"]').first().click();
      else await page.locator(`[data-module="${task}"]`).click();
      await page.waitForTimeout(200);
      const diagnostic = await page.locator('#rightAnalysisDock').evaluate(rail => {
        const railRect = rail.getBoundingClientRect();
        const offenders = [...rail.querySelectorAll('*')].map(node => {
          const rect = node.getBoundingClientRect();
          return {
            node: `${node.tagName.toLowerCase()}#${node.id}.${String(node.className || '').replace(/\s+/g, '.')}`,
            right: Math.round(rect.right - railRect.right),
            width: Math.round(rect.width),
            clientWidth: node.clientWidth,
            scrollWidth: node.scrollWidth,
          };
        }).filter(item => item.right > 1 || item.scrollWidth > item.clientWidth + 1)
          .sort((a, b) => Math.max(b.right, b.scrollWidth - b.clientWidth) - Math.max(a.right, a.scrollWidth - a.clientWidth))
          .slice(0, 20);
        return { clientWidth: rail.clientWidth, scrollWidth: rail.scrollWidth, offenders };
      });
      console.log(task, JSON.stringify(diagnostic, null, 2));
    }
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
