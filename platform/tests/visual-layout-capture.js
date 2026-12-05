const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require('playwright');

const outputName = process.argv[2] || 'layout.png';
const outputDir = path.resolve(__dirname, '..', '.local', 'visual-qa');
const outputPath = path.join(outputDir, outputName);

(async () => {
  fs.mkdirSync(outputDir, { recursive: true });
  const browser = await chromium.launch({ headless: true });
  try {
    const page = await browser.newPage({ viewport: { width: 1920, height: 1080 } });
    const pageErrors = [];
    page.on('pageerror', error => pageErrors.push(error.message));
    await page.goto('http://127.0.0.1:8765/', { waitUntil: 'networkidle' });
    await page.waitForTimeout(1500);
    const layout = await page.evaluate(() => {
      const rect = selector => {
        const box = document.querySelector(selector)?.getBoundingClientRect();
        return box ? { x: box.x, y: box.y, width: box.width, height: box.height } : null;
      };
      return {
        viewport: { width: innerWidth, height: innerHeight },
        scene: rect('#scene'),
        workspace: rect('.workspace-main'),
        leftRail: rect('.decision-rail'),
        rightRail: rect('.evidence-panel'),
      };
    });
    await page.screenshot({ path: outputPath, fullPage: false });
    console.log(JSON.stringify({ outputPath, layout, pageErrors }, null, 2));
  } finally {
    await browser.close();
  }
})().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
