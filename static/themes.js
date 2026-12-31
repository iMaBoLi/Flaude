/* Appearance, saved for the user: light or dark, accent colors, message color, text size, motion. */
/* name: [label, swatch colors]. The colors of each theme live in style.css. */
const THEMES = {
  lajvard: ['Lajvard', '#4a2bd4', '#c4127d'], firuze: ['Firuze', '#0a6666', '#52ddcf'], anar: ['Anar', '#a1163a', '#ff94ac'],
  pesteh: ['Pesteh', '#456316', '#b6de5e'], zaferan: ['Zaferan', '#854700', '#ffb42a'], graphite: ['Graphite', '#23272f', '#e7e9ee']};
let look;
const root = document.documentElement;
/* pure:start */
const luminance = hex => [1, 3, 5].reduce((sum, i, k) => {
  const c = parseInt(hex.slice(i, i + 2), 16) / 255;
  return sum + (c <= .04045 ? c / 12.92 : ((c + .055) / 1.055) ** 2.4) * [.2126, .7152, .0722][k];
}, 0);
const ratio = (a, b) => { const [x, y] = [luminance(a), luminance(b)].sort((m, n) => n - m); return (x + .05) / (y + .05); };
/* The chosen color, moved toward black or white until it reads on the surface. */
function readable(color, surface) {
  const to = luminance(surface) > .18 ? 0 : 255;
  let out = color;
  for (let step = 1; ratio(out, surface) < 4.5 && step <= 20; step++)
    out = '#' + [1, 3, 5].map(i => Math.round(parseInt(color.slice(i, i + 2), 16) * (1 - step / 20) + to * step / 20)
      .toString(16).padStart(2, '0')).join('');
  return out;
}
const modeOf = (saved, deviceDark) => saved === 'dark' || (saved === 'system' && deviceDark) ? 'dark' : 'light';
/* pure:end */
/* Black or white, whichever reads better on a color. */
const textOn = hex => ratio(hex, '#000000') > ratio(hex, '#ffffff') ? '#000000' : '#ffffff';
const device = matchMedia('(prefers-color-scheme: dark)');
function loadLook() {
  look = Object.assign({palette: 'lajvard', accent: '', custom: ['#7c3aed', '#06b6d4'], mine: '', size: 14, motion: true},
    JSON.parse(localStorage.look || '{}'));
  if (!THEMES[look.palette]) look.palette = 'lajvard';
  applyLook();
}
function applyLook() {
  localStorage.look = JSON.stringify(look);
  root.dataset.palette = look.palette;
  root.dataset.theme = modeOf(localStorage.theme || 'system', device.matches);
  for (const name of ['--a1', '--a2', '--on']) root.style.removeProperty(name);
  if (look.accent === 'custom') {
    const a = readable(look.custom[0], getComputedStyle(root).getPropertyValue('--card2').trim() || '#ffffff');
    root.style.setProperty('--a1', a);
    root.style.setProperty('--a2', look.custom[1]);
    root.style.setProperty('--on', textOn(a));
  }
  root.style.setProperty('--fsize', look.size + 'px');
  root.dataset.motion = look.motion ? 'on' : 'off';
  if (look.mine) {
    root.style.setProperty('--mine', look.mine);
    root.style.setProperty('--mine-text', textOn(look.mine));
  } else {
    root.style.removeProperty('--mine');
    root.style.removeProperty('--mine-text');
  }
  savePrefs();
}
device.addEventListener('change', () => look && applyLook());

function change(fields) {
  Object.assign(look, fields);
  const redraw = () => { applyLook(); drawThemes(); };
  const still = !look.motion || matchMedia('(prefers-reduced-motion: reduce)').matches;
  if (still || !document.startViewTransition) redraw();
  else document.startViewTransition(redraw);
}
function drawThemes() {
  const input = (type, value) => {
    const node = el('input');
    node.type = type;
    node.value = value;
    return node;
  };
  const size = input('range');
  size.min = 12; size.max = 19; size.value = look.size;
  size.oninput = () => { look.size = Number(size.value); applyLook(); };
  const motion = input('checkbox');
  motion.className = 'switch';
  motion.checked = look.motion;
  motion.onchange = () => change({motion: motion.checked});
  const colors = look.custom.map((value, i) => {
    const node = input('color', value);
    node.onchange = () => { look.custom[i] = node.value; change({accent: 'custom'}); };
    return node;
  });
  const swatches = el('div', 'swatches', ...Object.entries(THEMES).map(([id, [label, a, b]]) => {
    const on = look.palette === id && look.accent !== 'custom';
    const s = btn('', () => change({palette: id, accent: ''}), on ? 'on' : '');
    s.setAttribute('aria-pressed', on);
    const dot = el('i');
    dot.style.background = `linear-gradient(135deg,${a},${b})`;
    s.append(dot, el('span', '', label));
    return s;
  }));
  const mine = input('color', look.mine || '#4f46e5');
  mine.onchange = () => change({mine: mine.value});
  const saved = localStorage.theme || 'system';
  const modes = el('div', 'modes', ...['light', 'dark', 'system'].map(mode => {
    const node = btn('', () => { localStorage.theme = mode; change({}); }, saved === mode ? 'on' : '');
    node.setAttribute('aria-pressed', saved === mode);
    node.append(el('i', 'preview ' + mode), el('span', '', mode[0].toUpperCase() + mode.slice(1)));
    return node;
  }));
  const section = (title, ...rows) => el('section', 'menucard', el('h3', '', title), ...rows);
  // A small copy of the whole desk, so a theme is judged on the spine, the library and the document.
  const mini = el('div', 'mini', el('div', 'mini-spine', el('i', 'on'), el('i'), el('i'), el('i')),
    el('div', 'mini-list', el('b', '', 'Library'), el('span', 'on', 'Failed deployment'), el('span', '', 'Error logs'), el('span', '', 'Monthly spend')),
    el('div', 'mini-doc', el('div', 'bubble', 'Why did my last deployment fail?'),
      el('p', '', 'The build ran out of memory. This is how answers look.'),
      el('pre', '', 'pip install --no-cache-dir'),
      el('div', 'row', el('span', 'primary badge', 'Primary'), el('span', 'badge', 'Badge')),
      el('div', 'mini-box', el('span', 'muted', 'Message Flaude…'), el('i'))));
  mini.setAttribute('aria-hidden', 'true');
  $('themes').replaceChildren(
    el('div', 'studio-controls', section('Mode', modes),
      section('Theme', swatches,
        el('div', 'row', el('span', 'grow', 'My own colors'), ...colors),
        el('div', 'row', el('span', 'grow', 'My message color'), mine, btn('Reset', () => change({mine: ''})))),
      section('Reading', el('label', 'field', 'Text size', size), el('label', 'toggle', 'Animations', motion))),
    el('div', 'themepreview', mini));
}
window.addEventListener('hashchange', () => { if (location.hash === '#style') drawThemes(); });
loadLook();
if (location.hash === '#style') drawThemes();
start().then(() => location.hash === '#style' && drawThemes());
