// First Contentful Paint of the built frontend under Lighthouse "Slow 4G" (RTT 150 ms, 1.6 Mbps down, 750 kbps up).
// Usage: cd frontend && npm run build && npx vite preview --port 4173 &
//        node scripts/measure_fcp.cjs [base_url] [paths] [cpu_slowdown]
// shortcut: uses the Playwright bundled with the global @playwright/cli and a cached Chromium, add playwright to devDependencies if this becomes CI.
const { execSync } = require('child_process');
const fs = require('fs');
const path = require('path');
const os = require('os');

const pw = path.join(execSync('npm root -g').toString().trim(), '@playwright/cli/node_modules/playwright');
const { chromium } = require(pw);
const cache = path.join(os.homedir(), 'Library/Caches/ms-playwright');
const shell = fs.existsSync(cache) && fs.readdirSync(cache).filter(d => d.startsWith('chromium_headless_shell-')).sort().pop();
const executablePath = shell && path.join(cache, shell, 'chrome-headless-shell-mac-arm64/chrome-headless-shell');

const base = process.argv[2] || 'http://localhost:4173';
const paths = (process.argv[3] || '/,/login').split(',');
const cpu = Number(process.argv[4] || 1);
const LIMIT_MS = 1200;

(async () => {
  const browser = await chromium.launch(executablePath && fs.existsSync(executablePath) ? { executablePath } : {});
  for (const p of paths) {
    const runs = [];
    for (let i = 0; i < 5; i++) {
      const ctx = await browser.newContext(); // fresh context = empty cache = first visit
      const page = await ctx.newPage();
      const cdp = await ctx.newCDPSession(page);
      await cdp.send('Network.enable');
      await cdp.send('Network.emulateNetworkConditions', {
        offline: false, latency: 150, downloadThroughput: 1.6e6 / 8, uploadThroughput: 750e3 / 8,
      });
      if (cpu > 1) await cdp.send('Emulation.setCPUThrottlingRate', { rate: cpu });
      await page.goto(base + p, { waitUntil: 'load' });
      await page.waitForTimeout(300);
      const fcp = await page.evaluate(() => performance.getEntriesByName('first-contentful-paint')[0]?.startTime);
      const kb = await page.evaluate(() =>
        performance.getEntriesByType('resource').reduce((s, r) => s + (r.transferSize || 0), 0) / 1024);
      runs.push({ fcp: Math.round(fcp), kb: Math.round(kb), landed: page.url().replace(base, '') });
      await ctx.close();
    }
    const sorted = runs.map(r => r.fcp).sort((a, b) => a - b);
    const median = sorted[Math.floor(sorted.length / 2)];
    console.log(`${p.padEnd(10)} FCP median ${median} ms  runs=${sorted.join('/')}  ` +
      `downloaded≈${runs[0].kb} KB  landed=${runs[0].landed}  ${median < LIMIT_MS ? 'PASS' : 'FAIL'} (<${LIMIT_MS} ms)`);
  }
  await browser.close();
})();
