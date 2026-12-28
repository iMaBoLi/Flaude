/* The Claude Code page: gateway keys, setup text, which AI answers, recent requests. */
let gwData = null, gwKey = ''; // the key made last in this page

async function loadGateway() {
  const data = await call('gateway');
  if (data) { gwData = data; drawGateway(); }
}
const copyText = text => navigator.clipboard.writeText(text).then(() => note('Copied.'));
function codeBlock(title, text) {
  return el('div', '', el('div', 'row', el('b', 'grow', title), btn('Copy', () => copyText(text), 'ghost')), el('pre', 'code', text));
}

function drawSetup() {
  const key = gwKey || gwData.keys.filter(k => k.key).at(-1)?.key || 'YOUR_KEY';
  const env = {ANTHROPIC_BASE_URL: gwData.url, ANTHROPIC_AUTH_TOKEN: key};
  $('gwsetup').replaceChildren(
    key === 'YOUR_KEY' ? el('small', 'muted', 'Replace YOUR_KEY with a key from step 1.') : null,
    codeBlock('Linux / macOS', Object.entries(env).map(([k, v]) => `export ${k}="${v}"`).join('\n') + '\nclaude'),
    codeBlock('Windows PowerShell', Object.entries(env).map(([k, v]) => `$env:${k}="${v}"`).join('\n') + '\nclaude'),
    codeBlock('Or permanently, in ~/.claude/settings.json', JSON.stringify({env}, null, 2)),
    el('small', 'muted', 'To pick one AI for a session: claude --model openrouter/openrouter/free (the form is provider/model).'),
    el('small', 'muted', 'Free and no-key models are much weaker than Claude at coding, and their limits are low: Claude Code sends large requests.'));
}

function drawRoutes() {
  const s = gwData.settings;
  const row = (name, title, first) => {
    const select = el('select'), model = el('input');
    select.append(...[...first, ...gwData.providers.map(p => [p.id, p.name])].map(([id, label]) => new Option(label, id)));
    if (![...select.options].some(o => o.value === s[name].pid)) select.append(new Option(s[name].pid + ' (not available)', s[name].pid));
    select.value = s[name].pid;
    model.value = s[name].model;
    model.dir = 'ltr';
    model.placeholder = gwData.providers.find(p => p.id === s[name].pid)?.model || 'model: automatic';
    model.disabled = ['', 'auto'].includes(s[name].pid);
    model.setAttribute('list', 'gw-' + name);
    const list = el('datalist');
    list.id = 'gw-' + name;
    const save = async value => { if (await call('gateway', {settings: {[name]: value}})) loadGateway(); };
    select.onchange = () => save({pid: select.value, model: ''});
    model.onchange = () => save({pid: select.value, model: model.value});
    model.onfocus = async () => {
      model.onfocus = null;
      const data = await call('ai-models?' + query({id: s[name].pid}));
      if (data) list.replaceChildren(...data.models.map(m => new Option(m)));
    };
    return el('div', '', el('b', '', title), el('div', 'row', select, model, list,
      btn('Test', async () => {
        note('Testing…');
        const data = await call('gateway', {test: name});
        if (data) { note(data.note); loadGateway(); }
      })));
  };
  const fallback = el('input', 'switch');
  fallback.type = 'checkbox';
  fallback.checked = s.fallback;
  fallback.onchange = () => call('gateway', {settings: {fallback: fallback.checked}});
  $('gwroutes').replaceChildren(
    row('main', 'Main model', [['auto', '✨ Auto (moves on when a key is blocked)']]),
    row('small', 'Small background tasks (haiku)', [['', 'Same as main'], ['auto', '✨ Auto']]),
    el('label', 'check', fallback, 'If the chosen AI fails, use any other'));
}

function drawGateway() {
  $('gwkeys').replaceChildren(...gwData.keys.map(k => el('div', 'keyrow',
    el('span', 'grow', el('b', '', k.name), el('code', 'fullkey', k.key || 'wr-••••' + k.tail),
      k.key ? null : el('small', 'muted', 'Made before keys were saved: it still works, but cannot be shown.'),
      el('small', 'muted ltr', 'created ' + moment(k.created) + ' · last used ' + moment(k.used))),
    k.key ? btn('Copy', () => copyText(k.key), 'ghost') : null,
    btn('❌', async () => { if (sure('Delete this key? Claude Code using it stops working.') && await call('gateway', {revoke: k.id})) loadGateway(); }, 'danger'))));
  drawSetup();
  drawRoutes();
  $('gwlog').replaceChildren(...gwData.log.length ? gwData.log.map(r => el('div', 'keyrow',
    el('span', 'grow', el('b', 'ltr', r.provider + ' · ' + r.model),
      el('small', 'muted ltr', moment(r.ts) + ' · asked for ' + r.asked + ' · ' + r.input + ' in / ' + r.output + ' out'))))
    : [el('small', 'muted', 'No request yet.')]);
}

$('gwcreate').onsubmit = async e => {
  e.preventDefault();
  const data = await call('gateway', {create: $('gwname').value});
  if (!data) return;
  gwKey = data.key;
  e.target.reset();
  note(data.note);
  loadGateway();
};
$('gwrefresh').onclick = loadGateway;
