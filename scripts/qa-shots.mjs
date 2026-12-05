#!/usr/bin/env node
/**
 * MATIS Lab v6 — Playwright QA & HUD-Sync Verification Script (Section 9.1)
 * Usage: npm run shots (expects preview/dev server at http://127.0.0.1:4321)
 */

import fs from 'node:fs';
import path from 'node:path';

const BASE_URL = process.env.MATIS_QA_URL || 'http://127.0.0.1:4321';
const OUT_DIR = path.join(process.cwd(), 'qa/shots/v6');

async function main() {
  let chromium;
  try {
    ({ chromium } = await import('playwright'));
  } catch {
    console.error('[shots] Playwright not installed. Run: npx playwright install chromium && npm i -D playwright');
    process.exit(1);
  }

  fs.mkdirSync(OUT_DIR, { recursive: true });
  const browser = await chromium.launch();

  const viewports = [
    { name: '360x800', width: 360, height: 800 },
    { name: '768x1024', width: 768, height: 1024 },
    { name: '1440x900', width: 1440, height: 900 },
  ];

  const report = [];

  for (const vp of viewports) {
    for (const theme of ['dark', 'light']) {
      const context = await browser.newContext({ viewport: { width: vp.width, height: vp.height } });
      const page = await context.newPage();

      await page.addInitScript((t) => {
        localStorage.setItem('matis-theme', t);
        localStorage.setItem('matis:intro:v1', '1');
      }, theme);

      await page.goto(BASE_URL, { waitUntil: 'networkidle' });
      await page.waitForTimeout(800);

      const maxScroll = await page.evaluate(() => document.documentElement.scrollHeight - window.innerHeight);
      const stops = [0, 0.15, 0.28, 0.41, 0.54, 0.70, 0.88, 1.0];

      for (let i = 0; i < stops.length; i++) {
        const y = Math.round(maxScroll * stops[i]);
        await page.evaluate((scrollY) => window.scrollTo(0, scrollY), y);
        await page.waitForTimeout(550);

        const dbg = await page.evaluate(() => window.__matis?.debug?.() ?? null);
        const shotPath = path.join(OUT_DIR, `${vp.name}_${theme}_stop${i}.png`);
        await page.screenshot({ path: shotPath });
        report.push({ viewport: vp.name, theme, stop: stops[i], debug: dbg });
      }

      await context.close();
    }
  }

  await browser.close();
  fs.writeFileSync(path.join(OUT_DIR, 'debug-report.json'), JSON.stringify(report, null, 2));
  console.log(`[shots] Captured ${report.length} screenshots + debug-report.json in ${OUT_DIR}`);
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
