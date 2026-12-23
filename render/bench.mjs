import { chromium } from 'playwright-core';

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

for (const [w, h] of [[1280, 720], [1920, 1080]]) {
  const page = await browser.newPage({ viewport: { width: w, height: h }, deviceScaleFactor: 1 });
  await page.setContent(`
    <style>body{margin:0;overflow:hidden;background:#000}</style>
    <canvas id="c" width="${w}" height="${h}"></canvas>
    <script>
      const canvas = document.getElementById('c');
      const gl = canvas.getContext('webgl2', { preserveDrawingBuffer: true, antialias: true });
      window.__info = gl ? (gl.getParameter(gl.RENDERER) + ' | ' + gl.getParameter(gl.VERSION)) : 'NO_WEBGL';
      window.__draw = (t) => {
        if (!gl) return;
        gl.viewport(0, 0, canvas.width, canvas.height);
        gl.clearColor(0.1 + 0.1*Math.sin(t), 0.2, 0.25, 1.0);
        gl.clear(gl.COLOR_BUFFER_BIT);
        gl.finish();
      };
    </script>
  `);
  const info = await page.evaluate(() => window.__info);
  const t0 = performance.now();
  for (let i = 0; i < 3; i++) {
    await page.evaluate((t) => window.__draw(t), i);
    await page.screenshot({ type: 'jpeg', quality: 92 });
  }
  const dt = (performance.now() - t0) / 3;
  console.log(`${w}x${h}: ${dt.toFixed(1)} ms/frame | ${info}`);
  await page.close();
}

await browser.close();
