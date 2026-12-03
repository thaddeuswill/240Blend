// Node helper driven by tools/get_photos.py. Headless Chromium via the pre-installed Playwright.
// Polite: sequential, 3 s pause, stops on 429/403 (no retry loops).
const { chromium } = require('playwright');
const fs = require('fs'), path = require('path');
const UA = 'volvo-240-reference-fetch/1.0 (personal 3D-modelling reference; low volume)';
const sleep = ms => new Promise(r => setTimeout(r, ms));
const strip = s => (s || '').replace(/<[^>]+>/g, '');
async function api(ctx, params) {
  const u = 'https://commons.wikimedia.org/w/api.php?' + new URLSearchParams({ ...params, format: 'json' });
  const r = await ctx.request.get(u);
  if ([429, 403].includes(r.status())) { console.error('STOP: HTTP ' + r.status() + ' from Commons. Not retrying.'); process.exit(3); }
  await sleep(3000); return r.json();
}
(async () => {
  const [cmd, a1, ...rest] = process.argv.slice(2);
  const width = +(rest[rest.indexOf('--width') + 1] || 1600), max = +(rest[rest.indexOf('--max') + 1] || 40);
  const px = process.env.HTTPS_PROXY || process.env.https_proxy;
  const browser = await chromium.launch(px ? { proxy: { server: px } } : {}); const ctx = await browser.newContext({ userAgent: UA });
  if (cmd === 'list') {
    const d = await api(ctx, { action: 'query', list: 'categorymembers', cmtitle: a1, cmtype: 'file', cmlimit: max });
    const titles = d.query.categorymembers.map(m => m.title);
    for (let i = 0; i < titles.length; i += 25) {
      const e = await api(ctx, { action: 'query', titles: titles.slice(i, i + 25).join('|'), prop: 'imageinfo', iiprop: 'size' });
      for (const p of Object.values(e.query.pages)) { const ii = (p.imageinfo || [{}])[0]; console.log(`${ii.width}x${ii.height}\t${p.title}`); }
    }
  } else if (cmd === 'get') {
    fs.mkdirSync(a1, { recursive: true });
    for (const t of rest.filter(x => x.startsWith('File:'))) {
      const d = await api(ctx, { action: 'query', titles: t, prop: 'imageinfo', iiprop: 'url|extmetadata|size', iiurlwidth: width });
      const p = Object.values(d.query.pages)[0];
      if (!p.imageinfo) { console.log('MISSING', t); continue; }
      const ii = p.imageinfo[0], md = ii.extmetadata || {};
      const r = await ctx.request.get(ii.thumburl || ii.url);
      if ([429, 403].includes(r.status())) { console.error('STOP: HTTP ' + r.status() + ' on image. Not retrying.'); process.exit(3); }
      const slug = t.replace('File:', '').replace(/[^A-Za-z0-9]+/g, '_').slice(0, 80).replace(/^_|_$/g, '');
      fs.writeFileSync(path.join(a1, slug + '.jpg'), await r.body());
      fs.writeFileSync(path.join(a1, slug + '.json'), JSON.stringify({ title: t, page: ii.descriptionurl, orig_px: [ii.width, ii.height],
        author: strip((md.Artist || {}).value), licence: strip((md.LicenseShortName || {}).value) }, null, 1));
      console.log('OK', slug, ii.width + 'x' + ii.height, strip((md.LicenseShortName || {}).value));
      await sleep(3000);
    }
  }
  await browser.close();
})();
