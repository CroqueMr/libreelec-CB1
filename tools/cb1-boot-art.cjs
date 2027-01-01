// SPDX-License-Identifier: GPL-2.0-only
// Build the static boot surfaces ahead of packaging. Both stages display the
// existing CB1 lockup on the Ink background. No renderer is needed on the box.
const path = require('node:path');
const sharp = require('sharp');
const root = path.resolve(__dirname, '..');
const mark = path.join(root, 'packages/mediacenter/kodi-theme-Estuary/abyss/media/abyss/libreelec-cb1-white.png');
const sizes = [[1024, 768], [1280, 720], [1920, 1080], [1920, 1200], [3840, 2160]];
async function build(w, h) {
  const bg = Buffer.from(`<svg xmlns="http://www.w3.org/2000/svg" width="${w}" height="${h}">
    <defs>
      <radialGradient id="top" cx=".77" cy="-.06" r=".65" gradientTransform="translate(0.35 0) scale(.55 1)">
        <stop stop-color="#12263c"/><stop offset="1" stop-color="#040c1b"/>
      </radialGradient>
      <radialGradient id="low" cx=".13" cy="1.11" r=".52">
        <stop stop-color="#08172c"/><stop offset="1" stop-color="#08172c" stop-opacity="0"/>
      </radialGradient>
    </defs>
    <rect width="100%" height="100%" fill="url(#top)"/>
    <rect width="100%" height="100%" fill="url(#low)"/>
  </svg>`);
  const width = Math.round(Math.min(w * .47, h * .74));
  const lockup = await sharp(mark).resize({width}).png().toBuffer();
  const file = path.join(root, 'projects/Generic/splash', 'splash-' + h + '.png');
  await sharp(bg).composite([{input: lockup, gravity: 'center'}]).flatten().png({compressionLevel:9}).toFile(file);
}
(async () => { for (const [w,h] of sizes) await build(w,h); })();
