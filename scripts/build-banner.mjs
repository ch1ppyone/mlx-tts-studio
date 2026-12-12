// Draw an interference pattern from offset Bézier curves. The app and banner
// share the same SVG mark. Render to PNG for consistent GitHub typography.
import { readFileSync, writeFileSync } from 'node:fs';
import { execFileSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
process.chdir(fileURLToPath(new URL('../', import.meta.url)));
const mark = readFileSync('app/static/studio-mark.svg', 'utf8').match(/<path[^>]+\/>/s)[0];
const waves = [];
for (let i=0; i<=68; i++) {
  const t = i/68;
  const a = Math.sin(t*Math.PI);
  const c = n => n.toFixed(1);
  waves.push(`<path d="M732 227 C845 ${c(225+28*t)} 885 ${c(-130+670*t)} 1020 ${c(162+62*t)} S1190 ${c(550-710*t)} 1350 ${c(182+74*t)} S1520 ${c(-90+600*t)} 1690 ${c(210+190*t)}" stroke-width="${c(1.3+a*1.1)}"/>`);
}
const banner = `<svg xmlns="http://www.w3.org/2000/svg" width="1600" height="416" viewBox="0 0 1600 416" role="img" aria-label="MLX Studio. Local speech synthesis for Apple Silicon.">
  <rect width="1600" height="416" fill="#f7f7f5"/>
  <g transform="translate(88 72) scale(.128)">${mark}</g>
  <g font-family="Helvetica Neue, Helvetica, Arial, sans-serif" fill="#111">
    <text x="84" y="254" font-size="114" letter-spacing="-5" font-weight="bold">MLX&#160;Studio</text>
    <text x="91" y="322" font-size="33" letter-spacing="-.6">Local speech synthesis for Apple Silicon</text>
  </g>
  <g fill="none" stroke="#111" stroke-linecap="round">
    ${waves.join('\n    ')}
  </g>
</svg>\n`;
writeFileSync('assets/banner.png',execFileSync('rsvg-convert',['-w','1920'],{input:banner,maxBuffer:4e6}));
