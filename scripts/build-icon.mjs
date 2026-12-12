// SVG is the sole source of the mark, including for the macOS icon family.
import { execFileSync } from 'node:child_process';
import { readFileSync, writeFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
process.chdir(fileURLToPath(new URL('../', import.meta.url)));
const mark = readFileSync('app/static/studio-mark.svg', 'utf8');
const contents = mark.slice(mark.indexOf('<path'), mark.lastIndexOf('</svg>')).trim();
const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1024 1024" width="1024" height="1024" role="img" aria-label="MLX Studio">
  <defs>
    <path id="tile" d="M512 100C690 100 779 100 846 160C924 229 924 322 924 512S924 795 846 864C779 924 690 924 512 924S245 924 178 864C100 795 100 702 100 512S100 229 178 160C245 100 334 100 512 100Z"/>
    <filter id="shadow" x="-.25" y="-.25" width="1.5" height="1.5"><feGaussianBlur stdDeviation="13"/></filter>
  </defs>
  <use href="#tile" transform="translate(0 13)" opacity=".21" filter="url(#shadow)"/>
  <use href="#tile" fill="white" stroke="#000" stroke-opacity=".10" stroke-width="3"/>
  <g transform="translate(162.4 247.04) scale(.92)">
    ${contents}
  </g>
</svg>\n`;
writeFileSync('app/static/studio-icon.svg', svg);
const renditions = new Map();
for (const size of [16,32,64,128,256,512,1024]) {
  const png = execFileSync('rsvg-convert', ['-w',String(size)], {input:svg});
  if (png.readUInt32BE(16) !== size || png.readUInt32BE(20) !== size) throw Error('Wrong icon dimensions');
  renditions.set(size,png);
}
function chunk(type, contents) {
  const header = Buffer.alloc(8);
  header.write(type, 0, 'ascii');
  header.writeUInt32BE(contents.length + 8, 4);
  return Buffer.concat([header,contents]);
}
const sizes = {icp4:16,icp5:32,icp6:64,ic07:128,ic08:256,ic09:512,ic10:1024,ic11:32,ic12:64,ic13:256,ic14:512};
const icons = Object.entries(sizes).map(([type,size]) => chunk(type,renditions.get(size)));
writeFileSync('src-tauri/icons/icon.icns', chunk('icns',Buffer.concat(icons)));
writeFileSync('src-tauri/icons/icon.png',renditions.get(1024));
writeFileSync('app/logo.png',renditions.get(1024));
writeFileSync('app/static/studio-icon.png',renditions.get(256));
