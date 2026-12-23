import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import { chromium } from 'playwright-core';

const ROOT = '/workspace/poetry-cinema-demo';
const EPISODE = path.join(ROOT, 'episodes/wang-wei-lu-zhai');
const _cliArgs = process.argv.slice(2);
const _outArg = _cliArgs.find((a) => a.startsWith('--out='));
const OUT_BASE = _outArg ? path.resolve(_outArg.split('=')[1]) : path.join(EPISODE, 'renders/v3-92s');
const FONT_PATH = '/usr/share/fonts/opentype/noto/NotoSerifCJK-Regular.ttc';

const MIME = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'application/javascript; charset=utf-8',
  '.mjs': 'application/javascript; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.png': 'image/png',
  '.jpg': 'image/jpeg',
  '.ttc': 'font/collection'
};

function startStaticServer() {
  return new Promise((resolve) => {
    const server = http.createServer((req, res) => {
      const cleanUrl = (req.url || '/').split('?')[0];
      if (cleanUrl === '/fonts/NotoSerifCJK-Regular.ttc') {
        res.writeHead(200, { 'Content-Type': 'font/collection' });
        fs.createReadStream(FONT_PATH).pipe(res);
        return;
      }
      const rel = cleanUrl === '/' ? '/viewer/v3.html' : cleanUrl;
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
  await page.waitForFunction(() => window.__ready === true || window.__initError, { timeout: 45000 });
  const initErr = await page.evaluate(() => window.__initError || null);
  if (initErr) throw new Error('Init error: ' + initErr);
  if (errors.length > 0) console.warn('Console errors during init:', errors);
  return { browser, page };
}

const args = _cliArgs;
const mode = args.includes('--full') ? 'full' : 'contact';
const cleanMode = args.includes('--clean') || args.includes('--nosub');
const workersArg = args.find((a) => a.startsWith('--workers='));
const numWorkers = workersArg ? parseInt(workersArg.split('=')[1], 10) : 6;
const startArg = args.find((a) => a.startsWith('--start='));
const endArg = args.find((a) => a.startsWith('--end='));

const timing = JSON.parse(fs.readFileSync(path.join(EPISODE, 'audio/timing-delta-report.json'), 'utf8'));
const W = 1280, H = 720, FPS = timing.fps || 24, TOTAL_FRAMES = timing.actualAudioTotalFrames || 2216;

fs.mkdirSync(OUT_BASE, { recursive: true });
const { server, port } = await startStaticServer();
const url = `http://127.0.0.1:${port}/viewer/v3.html${cleanMode ? '?clean=1' : ''}`;

try {
  if (mode === 'contact') {
    const midDir = path.join(OUT_BASE, 'midpoints');
    fs.mkdirSync(midDir, { recursive: true });
    const { browser, page } = await launchWorker(url, W, H);
    const t0 = performance.now();
    for (const s of timing.shots) {
      const midF = Math.floor((s.shotStartFrame + s.shotEndFrame) / 2);
      await page.evaluate((f) => window.__renderFrame(f), midF);
      await page.screenshot({ path: path.join(midDir, `${s.shotId}.png`), type: 'png' });
    }
    // Also capture closing end mark frame (F2185) and SHOT-24 VO-21 frame (F2010)
    for (const [name, f] of [['SHOT-24-vo21.png', 2010], ['SHOT-24-endcard.png', 2185]]) {
      await page.evaluate((idx) => window.__renderFrame(idx), f);
      await page.screenshot({ path: path.join(midDir, name), type: 'png' });
    }
    console.log(`Captured 24 shot midpoints + 2 ending checks in ${((performance.now() - t0) / 1000).toFixed(2)}s`);
    await browser.close();
  } else {
    const framesDir = path.join(OUT_BASE, 'frames');
    fs.mkdirSync(framesDir, { recursive: true });
    const rangeStart = startArg ? Math.max(0, parseInt(startArg.split('=')[1], 10)) : 0;
    const rangeEnd = endArg ? Math.min(TOTAL_FRAMES, parseInt(endArg.split('=')[1], 10)) : TOTAL_FRAMES;
    const rangeCount = Math.max(0, rangeEnd - rangeStart);
    console.log(`Rendering ${rangeCount} frames [${rangeStart}..${rangeEnd - 1}] (${W}x${H} @ ${FPS}fps, clean=${cleanMode}) across ${numWorkers} parallel Chromium workers...`);
    const t0 = performance.now();
    const workers = await Promise.all(Array.from({ length: numWorkers }, () => launchWorker(url, W, H)));

    let done = 0;
    const chunkSize = Math.ceil(rangeCount / numWorkers);
    await Promise.all(
      workers.map(async (w, wi) => {
        const start = rangeStart + wi * chunkSize;
        const end = Math.min(rangeEnd, start + chunkSize);
        for (let f = start; f < end; f++) {
          const fname = path.join(framesDir, `frame_${String(f).padStart(4, '0')}.jpg`);
          await w.page.evaluate((idx) => window.__renderFrame(idx), f);
          await w.page.screenshot({ path: fname, type: 'jpeg', quality: 95 });
          done++;
          if (done % 60 === 0 || done === rangeCount) {
            const elapsed = (performance.now() - t0) / 1000;
            const rate = done / elapsed;
            console.log(`Progress: ${done}/${rangeCount} frames (${elapsed.toFixed(1)}s elapsed, ${rate.toFixed(2)} fps)`);
          }
        }
        await w.browser.close();
      })
    );
    console.log(`Full 2,216-frame render completed in ${((performance.now() - t0) / 1000).toFixed(2)}s!`);
  }
} finally {
  server.close();
}
