// Renders full-resolution stills of the Cancel composition (1080 x 1920) at the given frames, bundling once.
//   node stills.mjs <outDir> <frame> [frame ...]
// Run from studio/. Prints the time each still took.
import fs from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';
const require = createRequire(path.resolve('package.json'));
const { bundle } = require('@remotion/bundler');
const { renderStill, selectComposition } = require('@remotion/renderer');
const [outDir, ...frames] = process.argv.slice(2);
fs.mkdirSync(outDir, { recursive: true });
const t0 = Date.now();
const serveUrl = await bundle({ entryPoint: path.resolve('src/index.ts'), publicDir: path.resolve('public') });
const composition = await selectComposition({ serveUrl, id: 'Cancel' });
console.log(`bundled in ${((Date.now() - t0) / 1000).toFixed(1)} s`);
for (const fr of frames.map(Number)) {
  const t1 = Date.now();
  await renderStill({ serveUrl, composition, frame: fr, output: path.join(outDir, `f${String(fr).padStart(4, '0')}.png`), overwrite: true, scale: 1 });
  console.log(`f${fr} ${((Date.now() - t1) / 1000).toFixed(2)} s`);
}
