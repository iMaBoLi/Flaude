/* Appearance, saved for the user: light or dark, accent colors, message color, text size, motion. */
const ACCENTS = {flaude: ['#ffb224', '#ffd27a'], lime: ['#c8ff4d', '#3dffc5'], nebula: ['#b69cff', '#5ce1ff'], ocean: ['#5aa8ff', '#57f2e0'], emerald: ['#3ee48f', '#d6ff5c'],
  rose: ['#ff6b9a', '#ffb45c']};
let look;
const root = document.documentElement;
function loadLook() {
  look = Object.assign({accent: 'flaude', custom: ['#7c3aed', '#06b6d4'], mine: '', size: 14, motion: true},
    JSON.parse(localStorage.look || '{}'));
  root.dataset.theme = localStorage.theme === 'light' ? 'light' : 'dark';
  applyLook();
}
/* Black or white, whichever reads better on a color. */
const textOn = hex => [1, 3, 5].reduce((n, i, k) => n + parseInt(hex.substr(i, 2), 16) * [.299, .587, .114][k], 0) > 150 ? '#111' : '#fff';
function applyLook() {
  localStorage.look = JSON.stringify(look);
  const [a, b] = look.accent === 'custom' ? look.custom : ACCENTS[look.accent] || ACCENTS.flaude;
  root.style.setProperty('--a1', a);
  root.style.setProperty('--a2', b);
  root.style.setProperty('--on', textOn(a));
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

function change(fields) { Object.assign(look, fields); applyLook(); drawThemes(); }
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
  const swatches = el('div', 'swatches', ...Object.entries(ACCENTS).map(([id, [a, b]]) => {
    const s = btn('', () => change({accent: id}), look.accent === id ? 'on' : '');
    const dot = el('i');
    dot.style.background = `linear-gradient(135deg,${a},${b})`;
    s.append(dot, el('span', '', id));
    return s;
  }));
  const mine = input('color', look.mine || '#4f46e5');
  mine.onchange = () => change({mine: mine.value});
  const modes = el('div', 'modes', ...['dark', 'light'].map(mode => {
    const node = btn('', () => { root.dataset.theme = localStorage.theme = mode; change({}); },
      root.dataset.theme === mode ? 'on' : '');
    node.append(el('i', 'preview ' + mode), el('span', '', mode === 'dark' ? 'Dark' : 'Light'));
    return node;
  }));
  const section = (title, ...rows) => el('section', 'menucard', el('h3', '', title), ...rows);
  $('themes').replaceChildren(
    el('div', 'drawerhead', el('b', 'grow sheettitle', 'Appearance'), btn('✕', () => $('themes').hidden = true, 'ghost icon')),
    section('Mode', modes),
    section('Color', swatches,
      el('div', 'row', el('span', 'grow', 'My own colors'), ...colors),
      el('div', 'row', el('span', 'grow', 'My message color'), mine, btn('Reset', () => change({mine: ''})))),
    section('Reading', el('label', 'field', 'Text size', size), el('label', 'toggle', 'Animations', motion)));
}
$('theme').onclick = () => { $('themes').hidden = !$('themes').hidden; drawThemes(); };
loadLook();
start();
