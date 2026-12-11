// Renders video.html to an mp4, frame by frame.
// Usage: node render.mjs [fps] [from_s] [to_s] [out.mp4]
// BLEND=2 with fps 120 averages frame pairs into 60 fps with motion blur.
// Also writes sfx.json (the sound cue list) for mix.py.
import { chromium } from 'playwright-core';
import { execFileSync } from 'node:child_process';
import { mkdtempSync, rmSync, readFileSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, dirname } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const HERE = dirname(fileURLToPath(import.meta.url));
const fps = Number(process.argv[2] || 30), from = Number(process.argv[3] || 0);
const out = process.argv[5] || join(HERE, 'silent.mp4');
const bounces = readFileSync(join(HERE, 'bounces.json'), 'utf8');

const browser = await chromium.launch({ executablePath: process.env.CHROME || '/usr/bin/google-chrome' });
const page = await browser.newPage({ viewport: { width: 1920, height: 1080 } });
await page.addInitScript(`window.BOUNCES = ${bounces};`);
await page.goto(pathToFileURL(join(HERE, 'video.html')).href, { waitUntil: 'networkidle' });
await page.waitForFunction(() => window.READY === true, null, { timeout: 60000 });
const to = Number(process.argv[4] || await page.evaluate(() => window.DURATION));
writeFileSync(join(HERE, 'sfx.json'), JSON.stringify(await page.evaluate(() => window.SFX)));

const frames = mkdtempSync(join(tmpdir(), 'ss-promo-'));
const n = Math.round((to - from) * fps);
for (let i = 0; i < n; i++) {
  await page.evaluate(t => window.render(t), from + i / fps);
  await page.screenshot({ path: join(frames, `${String(i).padStart(5, '0')}.png`) });
  if (i % 240 === 0) console.log(`frame ${i}/${n}`);
}
await browser.close();

const blend = Number(process.env.BLEND || 1);
execFileSync('ffmpeg', ['-y', '-loglevel', 'error', '-framerate', String(fps), '-i', join(frames, '%05d.png'),
  ...(blend > 1 ? ['-vf', `tmix=frames=${blend},fps=${fps / blend}`] : []),
  '-c:v', 'libx264', '-preset', 'slow', '-crf', '18', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', out]);
rmSync(frames, { recursive: true, force: true });
console.log('wrote', out);
