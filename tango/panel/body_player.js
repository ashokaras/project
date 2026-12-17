// Shows her picture on a canvas by asking the app for one frame after another (/frame?after=N: the app answers
// as soon as a newer frame exists). Ordinary requests only, so Safari, Chrome and Firefox behave the same.
// The last picture stays on screen if the app is away; it carries on by itself when the app is back.
function tangoPlayer(canvas, url) {
  const ctx = canvas.getContext('2d');
  const stats = { shown: 0, skipped: 0, errors: 0, maxGapMs: 0, last: 0, gaps: [] };
  let seq = -1, stopped = false;
  const decode = blob => window.createImageBitmap ? createImageBitmap(blob) : new Promise((ok, no) => {
    const im = new Image(), u = URL.createObjectURL(blob);
    im.onload = () => { URL.revokeObjectURL(u); ok(im); }; im.onerror = e => { URL.revokeObjectURL(u); no(e); }; im.src = u;
  });
  async function loop() {
    while (!stopped) {
      try {
        const res = await fetch(url + '?after=' + seq, { cache: 'no-store' });
        if (!res.ok) throw new Error('status ' + res.status);
        const n = +res.headers.get('X-Seq');
        const bmp = await decode(await res.blob());
        if (n === seq) { if (bmp.close) bmp.close(); continue; }          // nothing new within a second
        if (seq >= 0 && n > seq + 1) stats.skipped += n - seq - 1;
        seq = n;
        const w = bmp.width || bmp.naturalWidth, h = bmp.height || bmp.naturalHeight;
        if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; }
        ctx.drawImage(bmp, 0, 0); if (bmp.close) bmp.close();
        const t = performance.now();
        if (stats.last) { const g = t - stats.last; stats.gaps.push(g); if (stats.gaps.length > 3000) stats.gaps.shift(); if (g > stats.maxGapMs) stats.maxGapMs = g; }
        stats.last = t; stats.shown++;
      } catch (e) {
        stats.errors++;
        await new Promise(r => setTimeout(r, 400));
      }
    }
  }
  loop();
  return { stats, stop: () => { stopped = true; } };
}
