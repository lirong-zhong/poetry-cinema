import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import { chromium } from 'playwright-core';

const ROOT = '/workspace/poetry-cinema-demo';
const EPISODE = path.join(ROOT, 'episodes/wang-wei-lu-zhai');
const MIME = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'application/javascript; charset=utf-8',
  '.mjs': 'application/javascript; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.png': 'image/png',
  '.jpg': 'image/jpeg'
};

function startStaticServer() {
  return new Promise((resolve) => {
    const server = http.createServer((req, res) => {
      const cleanUrl = (req.url || '/').split('?')[0];
      const rel = cleanUrl === '/' ? '/viewer/index.html' : cleanUrl;
      const fullPath = path.join(ROOT, rel);
      if (!fullPath.startsWith(ROOT) || !fs.existsSync(fullPath) || fs.statSync(fullPath).isDirectory()) {
        res.writeHead(404);
        res.end('Not found');
        return;
      }
      const ext = path.extname(fullPath);
      res.writeHead(200, { 'Content-Type': MIME[ext] || 'application/octet-stream' });
      fs.createReadStream(fullPath).pipe(res);
    });
    server.listen(0, '127.0.0.1', () => {
      resolve({ server, port: server.address().port });
    });
  });
}

async function launchWorker(url, width, height) {
  const browser = await chromium.launch({
    executablePath: '/usr/bin/google-chrome',
    headless: true,
    args: [
      '--no-sandbox',
      '--disable-setuid-sandbox',
      '--disable-dev-shm-usage',
      '--use-gl=angle',
      '--use-angle=swiftshader',
      '--enable-webgl',
      '--enable-unsafe-swiftshader',
      '--ignore-gpu-blocklist'
    ]
  });
  const page = await browser.newPage({ viewport: { width, height }, deviceScaleFactor: 1 });
  const errors = [];
  page.on('pageerror', (e) => errors.push(String(e)));
  page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });

  await page.goto(url, { waitUntil: 'networkidle' });
  await page.waitForFunction(() => window.__ready === true || window.__initError, { timeout: 30000 });
  const initErr = await page.evaluate(() => window.__initError || null);
  if (initErr) {
    throw new Error('Init error: ' + initErr);
  }
  if (errors.length > 0) {
    console.warn('Console errors during init:', errors);
  }
  return { browser, page };
}

const args = process.argv.slice(2);
const mode = args.includes('--full') ? 'full' : 'keyframes';
const workersArg = args.find((a) => a.startsWith('--workers='));
const numWorkers = workersArg ? parseInt(workersArg.split('=')[1], 10) : 4;

const storyboard = JSON.parse(fs.readFileSync(path.join(EPISODE, 'storyboard.json'), 'utf8'));
const { width, height, fps, totalFrames } = storyboard.video;

const { server, port } = await startStaticServer();
const url = `http://127.0.0.1:${port}/viewer/index.html`;

try {
  if (mode === 'keyframes') {
    const keyTimes = [
      { name: 'kf-01-opening-2.5s.png', frame: Math.round(2.5 * fps) },
      { name: 'kf-02-forest-9.5s.png',  frame: Math.round(9.5 * fps) },
      { name: 'kf-03-godrays-16.0s.png', frame: Math.round(16.0 * fps) },
      { name: 'kf-04-moss-21.5s.png',   frame: Math.round(21.5 * fps) },
      { name: 'kf-05-closing-24.5s.png', frame: Math.round(24.5 * fps) }
    ];
    const outDir = path.join(EPISODE, 'keyframes');
    fs.mkdirSync(outDir, { recursive: true });

    const { browser, page } = await launchWorker(url, width, height);
    const t0 = performance.now();
    for (const kf of keyTimes) {
      const ft0 = performance.now();
      const info = await page.evaluate((f) => window.__renderFrame(f), kf.frame);
      await page.screenshot({ path: path.join(outDir, kf.name), type: 'png' });
      console.log(`Captured ${kf.name} (frame ${kf.frame}, shot=${info.shot}) in ${(performance.now() - ft0).toFixed(0)} ms`);
    }
    console.log(`Total 5 keyframes: ${((performance.now() - t0) / 1000).toFixed(2)}s`);
    await browser.close();
  } else {
    const outDir = path.join(EPISODE, 'frames');
    fs.mkdirSync(outDir, { recursive: true });
    console.log(`Rendering ${totalFrames} frames (${width}x${height} @ ${fps}fps) across ${numWorkers} parallel Chromium workers...`);

    const t0 = performance.now();
    const workers = await Promise.all(
      Array.from({ length: numWorkers }, () => launchWorker(url, width, height))
    );

    let done = 0;
    const chunkSize = Math.ceil(totalFrames / numWorkers);
    await Promise.all(
      workers.map(async (w, wi) => {
        const start = wi * chunkSize;
        const end = Math.min(totalFrames, start + chunkSize);
        for (let f = start; f < end; f++) {
          const fname = path.join(outDir, `frame_${String(f).padStart(4, '0')}.jpg`);
          await w.page.evaluate((idx) => window.__renderFrame(idx), f);
          await w.page.screenshot({ path: fname, type: 'jpeg', quality: 94 });
          done++;
          if (done % 60 === 0 || done === totalFrames) {
            const elapsed = (performance.now() - t0) / 1000;
            const rate = done / elapsed;
            console.log(`Progress: ${done}/${totalFrames} frames (${elapsed.toFixed(1)}s elapsed, ${rate.toFixed(2)} fps)`);
          }
        }
        await w.browser.close();
      })
    );
    console.log(`Full render completed in ${((performance.now() - t0) / 1000).toFixed(2)}s!`);
  }
} finally {
  server.close();
}
