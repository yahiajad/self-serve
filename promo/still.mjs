// Screenshots one page state to a png.
// Video frames: node still.mjs video.html out_dir 2.2 5.4 9.8   (one png per time)
// Hero image:   node still.mjs hero.html ../docs/hero.png
import { chromium } from 'playwright-core';
import { readFileSync, mkdirSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const HERE = dirname(fileURLToPath(import.meta.url));
const [file, out, ...times] = process.argv.slice(2);
const hero = file.startsWith('hero');
const bounces = readFileSync(join(HERE, 'bounces.json'), 'utf8');

const browser = await chromium.launch({ executablePath: process.env.CHROME || '/usr/bin/google-chrome' });
const page = await browser.newPage({ viewport: hero ? { width: 1280, height: 640 } : { width: 1920, height: 1080 } });
await page.addInitScript(`window.BOUNCES = ${bounces};`);
await page.goto(pathToFileURL(join(HERE, file)).href, { waitUntil: 'networkidle' });
await page.waitForFunction(() => window.READY === true, null, { timeout: 60000 });
if (hero) {
  await page.screenshot({ path: out });
  console.log('wrote', out);
} else {
  mkdirSync(out, { recursive: true });
  for (const t of times) {
    await page.evaluate(x => window.render(x), Number(t));
    const p = join(out, `t${Number(t).toFixed(2).padStart(5, '0')}.png`);
    await page.screenshot({ path: p });
    console.log('wrote', p);
  }
}
await browser.close();
